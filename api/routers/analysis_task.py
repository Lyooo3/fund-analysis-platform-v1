from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from .. import crud, crud_task, models, schemas, database, engine
from typing import List, Dict, Any
import pandas as pd
from datetime import datetime
import json
import os
from fastapi.responses import FileResponse
import openpyxl

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

def run_analysis_task(task_id: int, db_session_maker):
    # Separate session for background task
    db = db_session_maker()
    try:
        task = crud_task.get_task(db, task_id)
        if not task:
            return
        
        crud_task.update_task_status(db, task_id, models.TaskStatus.RUNNING)
        
        # Load Config
        config_version = db.query(models.TaskConfigVersion).filter(models.TaskConfigVersion.id == task.config_version_id).first()
        if not config_version:
            config = engine.get_default_config()
        else:
            config = config_version.config_json
            
        feature_engine = engine.FeatureEngine(config)
        
        # Load Data
        batch_id = task.source_batch_id
        
        # Get list of accounts
        accounts_query = db.query(models.CanonicalTransaction.account_id).filter(models.CanonicalTransaction.batch_id == batch_id).distinct()
        accounts = [r[0] for r in accounts_query.all()]
        
        results = []
        
        for acc in accounts:
            # Get txs for account
            query = db.query(models.CanonicalTransaction).filter(
                models.CanonicalTransaction.batch_id == batch_id,
                models.CanonicalTransaction.account_id == acc
            )
            # Use pandas read_sql is convenient but requires connection string or engine.
            # Using ORM objects to dict list:
            txs = query.all()
            if not txs:
                continue
                
            data = [{
                "id": t.id,
                "trans_time": t.tx_time,
                "amount": t.amount,
                "loan_flag": t.direction,
                "balance": t.balance,
                "opponent_account_no": t.counterparty_id,
                "summary": t.summary
            } for t in txs]
            
            df = pd.DataFrame(data)
            
            # Analyze
            analysis_result = feature_engine.analyze_account(acc, df)
            
            if analysis_result['total_score'] > 0 or analysis_result['feature_tags']:
                results.append({
                    "account_no": acc,
                    "analysis": analysis_result
                })
        
        # Save results
        crud_task.save_task_results(db, task_id, results)
        
        # Update status
        task.status = models.TaskStatus.COMPLETED
        task.completed_at = datetime.now()
        db.commit()
        
    except Exception as e:
        print(f"Task failed: {e}")
        crud_task.update_task_status(db, task_id, models.TaskStatus.FAILED)
    finally:
        db.close()

@router.post("/", response_model=Dict)
async def create_analysis_task(
    req: schemas.AnalysisTaskCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(database.get_db)
):
    # 1. Always create a NEW active config version for now to pick up engine changes
    # In prod, we would version this properly.
    default_cfg = engine.get_default_config()
    
    # Merge user params if provided
    if req.params:
        # Shallow merge
        default_cfg["params"].update(req.params)
        
    version_name = f"v{datetime.now().strftime('%Y%m%d%H%M%S')}-{'custom' if req.params else 'default'}"
    config_v = crud_task.create_config_version(db, version_name, default_cfg)
    
    # 2. Create Task
    task = crud_task.create_task(db, req.name, req.batch_id, config_v.id)
    
    # 3. Run in background
    background_tasks.add_task(run_analysis_task, task.id, database.SessionLocal)
    
    return {"id": task.id, "message": "Task created and started."}

@router.get("/", response_model=List[Dict])
async def list_tasks(skip: int = 0, limit: int = 20, db: Session = Depends(database.get_db)):
    tasks = crud_task.get_tasks(db, skip, limit)
    # Simple mapping
    return [{
        "id": t.id,
        "name": t.name,
        "status": t.status,
        "created_at": t.created_at,
        "completed_at": t.completed_at,
        "batch_filename": t.source_batch.filename if t.source_batch else "Unknown"
    } for t in tasks]

@router.get("/{task_id}", response_model=Dict)
async def get_task_detail(task_id: int, db: Session = Depends(database.get_db)):
    task = crud_task.get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return {
        "id": task.id,
        "name": task.name,
        "status": task.status,
        "created_at": task.created_at,
        "completed_at": task.completed_at,
        "batch_filename": task.source_batch.filename if task.source_batch else "Unknown",
        "batch_id": task.source_batch_id
    }

@router.get("/{task_id}/results")
async def get_task_results(task_id: int, page: int = 1, page_size: int = 20, db: Session = Depends(database.get_db)):
    # Add filtering params later (tags, score min/max)
    skip = (page - 1) * page_size
    accounts = crud_task.get_task_accounts(db, task_id, skip, page_size)
    total = db.query(models.TaskAccount).filter(models.TaskAccount.task_id == task_id).count()
    
    return {
        "items": accounts,
        "total": total,
        "page": page,
        "page_size": page_size
    }

@router.get("/{task_id}/anomalies")
async def get_task_anomalies(task_id: int, db: Session = Depends(database.get_db)):
    # Fetch all feature hits for the task
    hits = db.query(models.FeatureHit).join(models.TaskAccount).filter(models.TaskAccount.task_id == task_id).all()
    
    # Define metadata for mapping (Fixed List)
    meta = {
        "risk_fast_in_out": "快进快出模式",
        "risk_whole_in_scatter_out": "整进散出模式",
        "risk_scatter_in_whole_out": "散进整出模式",
        "risk_allday_trading": "全天候/夜间交易",
        "risk_test_tx": "大额交易前小额测试",
        "risk_sleep_active": "睡眠账户突发活跃",
        "risk_special_amount": "特殊金额交易"
    }
    
    # Initialize grouped with ALL keys to ensure they all appear
    grouped = {
        key: {
            "key": key,
            "name": name,
            "count": 0,
            "items": []
        } for key, name in meta.items()
    }
    
    for h in hits:
        code = h.feature_code
        # Normalize special amount codes
        if code.startswith("risk_special_amount"):
            cat_key = "risk_special_amount"
        else:
            cat_key = code
            
        if cat_key in grouped:
            grouped[cat_key]["count"] += 1
            grouped[cat_key]["items"].append({
                "account_no": h.task_account.account_no,
                "hit_reason": h.hit_reason,
                "score": h.score,
                "severity": h.severity,
                "evidence_detail": h.evidence_detail,
                "hit_count": h.hit_count,
                "tx_count": h.tx_count,
                "total_amount": float(h.total_amount) if h.total_amount else 0.0,
                "created_at": h.created_at
            })
        
    # Convert to list
    return list(grouped.values())

@router.get("/{task_id}/accounts/{account_no}")
async def get_account_detail(task_id: int, account_no: str, db: Session = Depends(database.get_db)):
    account = crud_task.get_task_account_detail(db, task_id, account_no)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found in task results")
    return account

@router.get("/config/features")
async def get_available_features():
    # Return list of supported features for UI selection
    # Ideally scan Engine class or predefined list
    return engine.get_default_config() # Returns default structure

@router.get("/{task_id}/export")
async def export_results(task_id: int, db: Session = Depends(database.get_db)):
    # Export to Excel
    accounts = db.query(models.TaskAccount).filter(models.TaskAccount.task_id == task_id).all()
    
    data = []
    for acc in accounts:
        # Aggregate metrics from hits
        total_hits = sum([h.hit_count for h in acc.hits])
        total_txs = sum([h.tx_count for h in acc.hits])
        total_amt = sum([float(h.total_amount) for h in acc.hits])
        
        tags = ", ".join(acc.feature_tags) if acc.feature_tags else ""
        data.append({
            "账号": acc.account_no,
            "风险评估": tags,
            "累计命中次数": total_hits,
            "涉及交易总笔数": total_txs,
            "涉及资金总量": total_amt,
            "风险总分": acc.total_score,
            "研判摘要": acc.hit_summary
        })
    
    df = pd.DataFrame(data)
    filename = f"研判结果_{task_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.xlsx"
    # Ensure uploads dir exists
    if not os.path.exists("uploads"):
        os.makedirs("uploads")
    filepath = os.path.join("uploads", filename)
    df.to_excel(filepath, index=False)
    
    return FileResponse(filepath, filename=filename)

@router.get("/{task_id}/qa/context")
async def get_task_qa_context(task_id: int, db: Session = Depends(database.get_db)):
    task = db.query(models.AnalysisTask).filter(models.AnalysisTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
        
    accounts = db.query(models.TaskAccount).filter(models.TaskAccount.task_id == task_id).all()
    main_accounts = [a.account_no for a in accounts]
    
    # Get latest report
    report = db.query(models.Report).filter(
        models.Report.task_id == task_id,
        models.Report.status == "success"
    ).order_by(models.Report.created_at.desc()).first()
    
    # Get batch info
    batch = db.query(models.ImportBatch).filter(models.ImportBatch.id == task.source_batch_id).first()
    
    return {
        "task_id": task_id,
        "batch_ids": [task.source_batch_id],
        "main_accounts": main_accounts,
        "batch_name": batch.batch_name if batch else "未知批次",
        "report": {
            "title": report.title if report else None,
            "markdown": report.report_markdown if report else None,
            "anomaly_json": report.anomaly_json if report else None
        } if report else None
    }

@router.delete("/{task_id}", response_model=Dict)
async def delete_task(task_id: int, db: Session = Depends(database.get_db)):
    task = crud_task.delete_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Check if table is empty, if so, reset auto-increment to 1
    from sqlalchemy import text
    count = db.query(models.AnalysisTask).count()
    if count == 0:
        db.execute(text("ALTER TABLE analysis_tasks AUTO_INCREMENT = 1"))
        db.commit()
        
    return {"id": task_id, "message": "Task deleted"}
