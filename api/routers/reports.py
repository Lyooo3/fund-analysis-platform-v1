from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Response
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Dict, Any, Optional
import os
import json
import httpx
import markdown
import asyncio
from datetime import datetime
from xhtml2pdf import pisa
from io import BytesIO
import time
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
import re

from .. import models, schemas, database

router = APIRouter(prefix="/api/reports", tags=["reports"])

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com")

async def call_deepseek_with_retry(model: str, messages: List[Dict[str, str]], temperature: float = 0.0, max_tokens: int = 4096):
    if not DEEPSEEK_API_KEY:
        raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY not configured")
    
    # Simple retry logic with exponential backoff
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=150.0) as client:
                payload = {
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                }
                # Reasoner doesn't support max_tokens for reasoning, but chat does. 
                # To be safe, we only add it for non-reasoner or let it be.
                if "reasoner" not in model:
                    payload["max_tokens"] = max_tokens
                    
                response = await client.post(
                    f"{DEEPSEEK_BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"},
                    json=payload
                )
                
                if response.status_code == 200:
                    return response.json()["choices"][0]["message"]["content"]
                elif response.status_code >= 500 and attempt == 0:
                    await asyncio.sleep(2 ** attempt)
                    continue
                else:
                    raise Exception(f"DeepSeek API error ({response.status_code}): {response.text}")
        except Exception as e:
            if attempt == 0:
                await asyncio.sleep(2 ** attempt)
                continue
            raise e

async def generate_report_job(report_id: int, db_session_factory):
    print(f"Starting Background Job for Report {report_id}")
    db_session = db_session_factory()
    try:
        report = db_session.query(models.Report).filter(models.Report.id == report_id).first()
        if not report:
            print(f"Report {report_id} not found in DB")
            return

        # Start Analysis
        report.status = models.ReportStatus.GENERATING
        report.stage = "analyze"
        report.progress = 10
        db_session.commit()
        print(f"Report {report_id} status updated to GENERATING")

        task = db_session.query(models.AnalysisTask).filter(models.AnalysisTask.id == report.task_id).first()
        batch = db_session.query(models.ImportBatch).filter(models.ImportBatch.id == task.source_batch_id).first()
        
        # 1. Prepare data for Call #1 (Aggregation + Top Accounts)
        print("Preparing analysis data...")
        analysis_data = []
        # Sort by total_score and take top 20 to avoid token limit
        top_accounts = sorted(task.accounts, key=lambda x: x.total_score, reverse=True)[:20]
        
        for acc in top_accounts:
            hits = []
            for h in acc.hits:
                hits.append({
                    "feature_code": h.feature_code,
                    "feature_name": h.feature_name,
                    "severity": h.severity,
                    "hit_count": h.hit_count,
                    "tx_count": h.tx_count,
                    "total_amount": float(h.total_amount) if h.total_amount else 0,
                    "evidence_detail": h.evidence_detail
                })
            analysis_data.append({
                "account_no": acc.account_no,
                "total_score": acc.total_score,
                "hits": hits
            })
            
        global_stats = {
            "batch_name": batch.batch_name,
            "total_rows": batch.total_rows,
            "success_rows": batch.success_rows,
            "account_count": len(task.accounts),
            "anomaly_account_count": len([a for a in task.accounts if a.total_score > 0]),
            "created_at": task.created_at.strftime('%Y-%m-%d %H:%M:%S')
        }

        # Call #1: deepseek-reasoner for structured JSON
        print("Calling DeepSeek Call #1 (Reasoner)...")
        system_prompt_1 = "你是资金流水研判专家与审计员。只输出合法 JSON。"
        user_prompt_1 = f"""请基于输入数据生成“异常资金行为结构化总结”，必须严格输出 JSON，禁止输出任何解释性文字。
JSON 根对象必须包含 "anomalies" 键（列表类型）。
每个 anomaly 对象必须包含：rule、hit_accounts、cases 列表。
每个 case 必须包含 hit_count、tx_count、amount_total、time_window、evidence。

输入数据：{json.dumps({"analysis_results": analysis_data, "global_stats": global_stats}, ensure_ascii=False)}"""

        anomaly_json_str = await call_deepseek_with_retry(
            model="deepseek-reasoner", 
            messages=[
                {"role": "system", "content": system_prompt_1},
                {"role": "user", "content": user_prompt_1}
            ],
            temperature=0.0,
            max_tokens=4096
        )
        print("DeepSeek Call #1 finished.")
        
        # Parse JSON safely
        try:
            if "```json" in anomaly_json_str:
                anomaly_json_str = anomaly_json_str.split("```json")[1].split("```")[0].strip()
            elif "```" in anomaly_json_str:
                anomaly_json_str = anomaly_json_str.split("```")[1].split("```")[0].strip()
            
            anomaly_json = json.loads(anomaly_json_str)
            
            # Robust key checking
            if "anomalies" not in anomaly_json:
                # Fallback: maybe model used a different key
                for alt_key in ["abnormal_behaviors", "abnormal_activities", "hits"]:
                    if alt_key in anomaly_json:
                        anomaly_json["anomalies"] = anomaly_json.pop(alt_key)
                        break
                
                if "anomalies" not in anomaly_json:
                    raise Exception("JSON missing 'anomalies' field and no fallback found")
        except Exception as e:
            raise Exception(f"JSON Parsing failed: {str(e)}. Raw: {anomaly_json_str[:300]}")

        report.anomaly_json = anomaly_json
        report.progress = 40
        report.stage = "write"
        db_session.commit()

        # 2. Call #2: deepseek-chat for Markdown report
        system_prompt_2 = f"你是研判报告撰写员。必须基于提供的 JSON 和统计数据写报告，不得编造事实。凡涉及数量、金额、比例必须引用输入字段。报告的主标题必须是：{report.title}"
        user_prompt_2 = f"""生成《{report.title}》，按以下章节输出 Markdown：
一、数据说明（写清数据来源：导入批次、时间范围、总行数、字段口径、分析阈值）
二、总体资金概况（总笔数、总入、总出、净流入、账户数、对手数、夜间占比等，来自统计）
三、异常资金行为描述（必须逐类写：快进快出/整进散出/散进整出/全天候交易/大额前小额测试/睡眠账户活跃/特殊金额交易；每类至少包含：命中账号数、代表性账号示例、命中次数、涉及笔数与金额总量、时间窗口；内容只能来自 anomaly_json）
四、重点关注对象（从 focus_objects 写，给出关注理由 tags）
五、后续工作建议（如：补充更多流水范围、交叉核验对手、核查资金用途等）
六、免责声明（说明：仅基于当前导入流水的初步研判，非定性结论）

anomaly_json：{json.dumps(anomaly_json, ensure_ascii=False)}
global_stats：{json.dumps(global_stats, ensure_ascii=False)}"""

        report_md = await call_deepseek_with_retry(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt_2},
                {"role": "user", "content": user_prompt_2}
            ],
            temperature=0.2,
            max_tokens=8192
        )
        
        report.report_markdown = report_md
        report.progress = 75
        report.stage = "render"
        db_session.commit()

        # 3. Render HTML
        html_content = markdown.markdown(report_md, extensions=['extra', 'tables', 'toc'])
        styled_html = f"""
        <html>
        <head>
            <meta charset="UTF-8">
            <style>
                body {{ font-family: "Microsoft YaHei", "SimSun", "STHeiti", sans-serif; line-height: 1.6; color: #333; padding: 20px; }}
                h1 {{ color: #2c3e50; text-align: center; border-bottom: 2px solid #3498db; padding-bottom: 10px; font-size: 24px; }}
                h2 {{ color: #2980b9; border-left: 5px solid #3498db; padding-left: 10px; margin-top: 30px; font-size: 20px; }}
                h3 {{ color: #34495e; margin-top: 20px; font-size: 18px; }}
                table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
                th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
                th {{ background-color: #f8f9fa; font-weight: bold; }}
                li {{ margin-bottom: 8px; }}
                .report-container {{ max-width: 900px; margin: 0 auto; }}
            </style>
        </head>
        <body>
            <div class="report-container">
                {html_content}
            </div>
        </body>
        </html>
        """
        report.report_html = styled_html
        
        # 4. Generate PDF
        if not os.path.exists("uploads/reports"):
            os.makedirs("uploads/reports")
        pdf_filename = f"report_{report.id}_{int(time.time())}.pdf"
        pdf_path = os.path.join("uploads/reports", pdf_filename)
        
        with open(pdf_path, "wb") as f:
            pisa_status = pisa.CreatePDF(styled_html, dest=f)
            if pisa_status.err:
                raise Exception("PDF rendering failed")
        
        report.pdf_path = pdf_path
        report.status = models.ReportStatus.SUCCESS
        report.progress = 100
        report.stage = None
        db_session.commit()

    except Exception as e:
        print(f"REPORT GENERATION ERROR: {str(e)}")
        import traceback
        traceback.print_exc()
        db_session.rollback()
        report = db_session.query(models.Report).filter(models.Report.id == report_id).first()
        if report:
            report.status = models.ReportStatus.FAILED
            report.error_msg = str(e)
            report.stage = None
            db_session.commit()
        print(f"Background Job Failed: {str(e)}")
    finally:
        db_session.close()

@router.post("/generate", response_model=schemas.Report)
async def create_report(request: schemas.ReportCreate, background_tasks: BackgroundTasks, db: Session = Depends(database.get_db)):
    task = db.query(models.AnalysisTask).filter(models.AnalysisTask.id == request.task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
        
    report = models.Report(
        task_id=request.task_id,
        batch_id=task.source_batch_id,
        title=request.title,
        target_account=request.target_account,
        status=models.ReportStatus.PENDING,
        progress=0,
        stage="analyze"
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    
    background_tasks.add_task(generate_report_job, report.id, database.SessionLocal)
    
    return report

@router.get("/{report_id}", response_model=schemas.Report)
async def get_report_status(report_id: int, db: Session = Depends(database.get_db)):
    report = db.query(models.Report).filter(models.Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report

@router.get("/{report_id}/preview", response_class=HTMLResponse)
async def preview_report(report_id: int, db: Session = Depends(database.get_db)):
    report = db.query(models.Report).filter(models.Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if not report.report_html:
        status_cn = {
            "pending": "等待中",
            "generating": "生成中",
            "success": "已完成",
            "failed": "生成失败"
        }.get(report.status.value if hasattr(report.status, "value") else str(report.status), str(report.status))
        
        stage_cn = {
            "analyze": "正在进行智能异常研判",
            "write": "正在撰写研判报告正文",
            "render": "正在进行报告排版与PDF生成"
        }.get(report.stage, "准备中")

        if report.status == models.ReportStatus.FAILED:
            return f"""
            <html>
            <head><meta charset="UTF-8"></head>
            <body style="font-family: sans-serif; padding: 20px; color: #f56c6c; background: #fef0f0; border: 1px solid #fde2e2; border-radius: 4px;">
                <h3 style="margin-top: 0;">报告生成失败</h3>
                <p style="font-size: 0.9em; line-height: 1.5;">原因：{report.error_msg}</p>
                <p style="font-size: 0.8em; color: #999;">请尝试重新点击“生成报告”按钮。</p>
            </body>
            </html>
            """

        return f"""
        <html>
        <head>
            <meta charset="UTF-8">
            <style>
                body {{ font-family: sans-serif; display: flex; flex-direction: column; align-items: center; justify-content: center; height: 100vh; margin: 0; color: #666; }}
                .loader {{ border: 4px solid #f3f3f3; border-top: 4px solid #3498db; border-radius: 50%; width: 40px; height: 40px; animation: spin 2s linear infinite; margin-bottom: 20px; }}
                @keyframes spin {{ 0% {{ transform: rotate(0deg); }} 100% {{ transform: rotate(360deg); }} }}
                .status {{ font-weight: bold; color: #3498db; font-size: 1.2em; margin-bottom: 10px; }}
                .progress {{ color: #999; font-size: 0.9em; }}
            </style>
        </head>
        <body>
            <div class="loader"></div>
            <div class="status">报告状态：{status_cn}</div>
            <div class="stage">{stage_cn}...</div>
            <div class="progress">当前进度：{report.progress}%</div>
            <p style="margin-top: 20px; font-size: 0.8em; color: #ccc;">报告生成完成后将自动在此显示</p>
            <script>setTimeout(function() {{ location.reload(); }}, 5000);</script>
        </body>
        </html>
        """
    return report.report_html

@router.get("/{report_id}/download/pdf")
async def download_pdf(report_id: int, db: Session = Depends(database.get_db)):
    report = db.query(models.Report).filter(models.Report.id == report_id).first()
    if not report or not report.pdf_path or not os.path.exists(report.pdf_path):
        raise HTTPException(status_code=404, detail="PDF not found or not yet generated")
    
    filename = f"{report.title}.pdf".encode('utf-8').decode('latin-1')
    return Response(
        content=open(report.pdf_path, "rb").read(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("/{report_id}/download/word")
async def download_word(report_id: int, db: Session = Depends(database.get_db)):
    report = db.query(models.Report).filter(models.Report.id == report_id).first()
    if not report or not report.report_markdown:
        raise HTTPException(status_code=404, detail="Report not found or not yet generated")
    
    doc = Document()
    
    # Simple Markdown to Docx converter
    lines = report.report_markdown.split('\n')
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        # Headers
        if line.startswith('# '):
            p = doc.add_heading(line[2:], level=0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif line.startswith('## '):
            doc.add_heading(line[3:], level=1)
        elif line.startswith('### '):
            doc.add_heading(line[4:], level=2)
        # Lists (Remove the markdown bullet points)
        elif line.startswith('- ') or line.startswith('* ') or re.match(r'^\d+\. ', line):
            # Clean the line from markdown bold markers
            clean_text = line.replace('**', '')
            # Remove the bullet/number from the start for the docx list style
            if line.startswith('- ') or line.startswith('* '):
                clean_text = clean_text[2:]
            else:
                clean_text = re.sub(r'^\d+\. ', '', clean_text)
            doc.add_paragraph(clean_text, style='List Bullet')
        # Bold text and normal text
        else:
            p = doc.add_paragraph()
            # Basic bold parsing: **text** -> remove ** but make bold
            parts = re.split(r'(\*\*.*?\*\*)', line)
            for part in parts:
                if part.startswith('**') and part.endswith('**'):
                    run = p.add_run(part[2:-2])
                    run.bold = True
                else:
                    p.add_run(part)
    
    target_stream = BytesIO()
    doc.save(target_stream)
    target_stream.seek(0)
    
    filename = f"{report.title}.docx".encode('utf-8').decode('latin-1')
    return Response(
        content=target_stream.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.delete("/{report_id}")
async def delete_report(report_id: int, db: Session = Depends(database.get_db)):
    report = db.query(models.Report).filter(models.Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    
    # Delete physical files if they exist
    if report.pdf_path and os.path.exists(report.pdf_path):
        try:
            os.remove(report.pdf_path)
        except:
            pass
            
    db.delete(report)
    db.commit()
    return {"message": "Report deleted successfully"}

@router.get("/task/{task_id}", response_model=List[schemas.Report])
async def list_task_reports(task_id: int, db: Session = Depends(database.get_db)):
    return db.query(models.Report).filter(models.Report.task_id == task_id).order_by(models.Report.created_at.desc()).all()
