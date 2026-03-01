from fastapi import APIRouter, Depends, HTTPException, Body, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, extract, and_
from typing import List, Dict, Any, Optional
import os
import httpx
import json
from datetime import datetime

from .. import models, schemas, database

router = APIRouter(prefix="/api/qa", tags=["qa"])

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "sk-678b009a41a4435e9c543e239d6ca035")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com")

@router.get("/context")
async def get_qa_context(
    task_id: int,
    batch_id: Optional[int] = None,
    db: Session = Depends(database.get_db)
):
    """加载或创建问答上下文 Scope"""
    # 1. Check if scope exists
    scope = db.query(models.QAScope).filter(
        models.QAScope.task_id == task_id,
        models.QAScope.batch_id == batch_id
    ).first()
    
    if not scope:
        # Create new scope
        task = db.query(models.AnalysisTask).filter(models.AnalysisTask.id == task_id).first()
        if not task: raise HTTPException(status_code=404, detail="Task not found")
        
        accounts = db.query(models.TaskAccount).filter(models.TaskAccount.task_id == task_id).all()
        main_accounts = [a.account_no for a in accounts]
        
        report = db.query(models.Report).filter(
            models.Report.task_id == task_id,
            models.Report.status == "success"
        ).order_by(models.Report.created_at.desc()).first()
        
        scope = models.QAScope(
            task_id=task_id,
            batch_id=batch_id or task.source_batch_id,
            scope_name=f"Scope for {task.name}",
            main_accounts=main_accounts,
            allowed_accounts=main_accounts, # For now same as main
            report_id=report.id if report else None,
            kb_status="ready"
        )
        db.add(scope)
        db.commit()
        db.refresh(scope)
        
    # Get stats for display
    batch_name = "全部批次"
    if scope.batch_id:
        batch = db.query(models.ImportBatch).filter(models.ImportBatch.id == scope.batch_id).first()
        batch_name = batch.batch_name if batch else "未知批次"
        
    return {
        "scope_id": scope.id,
        "kb_ready": scope.kb_status == "ready",
        "lock_info": {
            "batch_name": batch_name,
            "account_count": len(scope.main_accounts or []),
            "has_report": scope.report_id is not None,
            "time_range": [scope.time_start.isoformat() if scope.time_start else None, 
                          scope.time_end.isoformat() if scope.time_end else None]
        }
    }

@router.get("/sessions")
async def list_sessions(scope_id: int, db: Session = Depends(database.get_db)):
    return db.query(models.QASession).filter(models.QASession.scope_id == scope_id).order_by(models.QASession.updated_at.desc()).all()

@router.post("/sessions")
async def create_session(scope_id: int = Body(..., embed=True), title: Optional[str] = Body(None, embed=True), db: Session = Depends(database.get_db)):
    session = models.QASession(scope_id=scope_id, title=title or f"新会话 {datetime.now().strftime('%m-%d %H:%M')}")
    db.add(session)
    db.commit()
    db.refresh(session)
    return session

@router.get("/sessions/{session_id}/messages")
async def get_messages(session_id: int, db: Session = Depends(database.get_db)):
    return db.query(models.QAMessage).filter(models.QAMessage.session_id == session_id).order_by(models.QAMessage.created_at.asc()).all()

@router.post("/ask")
async def ask_question(
    scope_id: int = Body(..., embed=True),
    session_id: int = Body(..., embed=True),
    question: str = Body(..., embed=True),
    override_time_range: Optional[List[str]] = Body(None, embed=True),
    db: Session = Depends(database.get_db)
):
    """基于知识库范围的智能问答"""
    if not DEEPSEEK_API_KEY:
        raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY not configured")
        
    scope = db.query(models.QAScope).filter(models.QAScope.id == scope_id).first()
    if not scope: raise HTTPException(status_code=404, detail="Scope not found")

    # 1. Intent Extraction
    system_prompt = f"""你是一名资金流水研判辅助分析模型，当前仅允许基于【指定研判任务范围】内的数据进行回答。
【你的可用知识范围仅包括】：资金流水结构化数据字段：交易时间(tx_time)、金额(amount)、方向(direction)、本方账号(account_id)、本方户名(account_name)、对方账号(counterparty_id)、对方名(counterparty_name)、摘要(summary)、余额(balance)；以及当前研判任务的异常分析与研判报告（如有）。
【严格限制】不得使用外部知识，不得臆造。若数据无法得出结论，必须输出“在当前研判任务数据范围内无法得出结论”。
请将用户问题转化为结构化检索意图，仅输出 JSON：
{{
  "metric": "sum" | "count" | "list",
  "direction": "IN" | "OUT" | "BOTH",
  "target_field": "account_id" | "counterparty_id" | "counterparty_name" | null,
  "target_value": "string" | null,
  "time_range": ["YYYY-MM-DD", "YYYY-MM-DD"] | null,
  "top_n": int | null
}}
检索锁定范围提示：
- 主账号集合: {', '.join(scope.main_accounts or [])}
- 批次ID: {scope.batch_id}"""

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{DEEPSEEK_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"},
                json={
                    "model": "deepseek-chat",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": f"问题: {question}"}
                    ],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.0
                }
            )
            intent = json.loads(response.json()["choices"][0]["message"]["content"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Intent Extraction failed: {str(e)}")

    # 2. Evidence Retrieval (SQL)
    query = db.query(models.CanonicalTransaction).filter(
        models.CanonicalTransaction.batch_id == scope.batch_id,
        models.CanonicalTransaction.account_id.in_(scope.allowed_accounts or [])
    )
    
    # Target filtering: support counterparty or account fields
    target_field = intent.get("target_field")
    target_value = intent.get("target_value")
    if target_field and target_value:
        if target_field == "account_id":
            query = query.filter(models.CanonicalTransaction.account_id == target_value)
        elif target_field == "counterparty_id":
            query = query.filter(models.CanonicalTransaction.counterparty_id == target_value)
        elif target_field == "counterparty_name":
            # 模糊匹配以适配姓名/商户名查询
            query = query.filter(models.CanonicalTransaction.counterparty_name.like(f"%{target_value}%"))
    
    if intent.get("direction") and intent["direction"] != "BOTH":
        query = query.filter(models.CanonicalTransaction.direction == intent["direction"])
        
    time_range = override_time_range or intent.get("time_range")
    if time_range:
        start, end = time_range
        if start: query = query.filter(models.CanonicalTransaction.tx_time >= start)
        if end: query = query.filter(models.CanonicalTransaction.tx_time <= end)

    # Aggregate Evidence
    count = query.count()
    total_amount = db.query(func.sum(models.CanonicalTransaction.amount)).filter(query.whereclause).scalar() or 0
    
    # List Evidence
    top_results = query.order_by(models.CanonicalTransaction.amount.desc()).limit(10).all()
    evidence_tx_ids = [r.id for r in top_results]
    
    # 3. LLM Synthesis
    report_context = ""
    if scope.report_id:
        report = db.query(models.Report).filter(models.Report.id == scope.report_id).first()
        if report: report_context = f"\n研判报告参考:\n{report.report_markdown[:1000]}"

    evidence_text = f"""查询统计: 总笔数 {count}, 总金额 ¥{total_amount:,.2f}
前10笔大额交易:
{json.dumps([{'time': r.tx_time.isoformat(), 'amount': r.amount, 'opp': r.counterparty_name} for r in top_results], ensure_ascii=False)}
{report_context}"""

    synthesis_prompt = f"""你是资金流水研判助手。严格按照下述要求作答：
- 仅基于当前研判任务范围内的证据回答
- 不使用外部知识，不臆造
- 若证据无法支持结论，直接输出：在当前研判任务数据范围内无法得出结论
- 语言简洁、客观、偏执法/审查风格
- 涉及金额、笔数、时间范围时需明确统计条件
用户问题：{question}
证据：
{evidence_text}"""

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{DEEPSEEK_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"},
                json={
                    "model": "deepseek-chat",
                    "messages": [
                        {"role": "system", "content": "你是一个专业的资金研判分析师。"},
                        {"role": "user", "content": synthesis_prompt}
                    ],
                    "temperature": 0.3
                }
            )
            answer_text = response.json()["choices"][0]["message"]["content"]
    except Exception as e:
        answer_text = f"生成回答失败: {str(e)}"

    # 4. Save and Return
    # Save user message
    db.add(models.QAMessage(session_id=session_id, role="user", content=question))
    
    # Save AI message
    # 如果没有命中，按规范输出统一结论
    if count == 0:
        answer_text = "在当前研判任务数据范围内无法得出结论"
    stat_scope_desc = {
        "批次ID": scope.batch_id,
        "主账号数": len(scope.main_accounts or []),
        "方向": intent.get("direction", "BOTH"),
        "时间范围": time_range or [None, None],
        "检索对象": {"字段": target_field, "值": target_value} if target_field and target_value else None
    }
    result_payload = {
        "answer_summary": answer_text,
        "tables": [{
            "title": "统计摘要",
            "columns": ["统计维度", "数值"],
            "rows": [["总笔数", count], ["总金额", f"¥{total_amount:,.2f}"]]
        }],
        "evidence_tx_ids": evidence_tx_ids,
        "metric_scope": {
            "task_id": scope.task_id,
            "batch_id": scope.batch_id,
            "accounts": scope.main_accounts,
            "time_range": time_range
        },
        "stat_conditions": stat_scope_desc
    }
    ai_msg = models.QAMessage(
        session_id=session_id,
        role="ai",
        content=answer_text,
        result_payload=result_payload
    )
    db.add(ai_msg)
    
    # Update session time
    session = db.query(models.QASession).filter(models.QASession.id == session_id).first()
    if session: session.updated_at = datetime.now()
    
    db.commit()
    
    return result_payload

@router.get("/evidence/transactions")
async def get_evidence_transactions(ids: str = Query(...), db: Session = Depends(database.get_db)):
    tx_ids = [int(i) for i in ids.split(",")]
    results = db.query(models.CanonicalTransaction).filter(models.CanonicalTransaction.id.in_(tx_ids)).all()
    return results
