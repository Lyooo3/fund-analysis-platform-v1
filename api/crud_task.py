from sqlalchemy.orm import Session
from . import models, schemas
from typing import List, Dict, Any
import json

def get_tasks(db: Session, skip: int = 0, limit: int = 100):
    return db.query(models.AnalysisTask).offset(skip).limit(limit).all()

def get_task(db: Session, task_id: int):
    return db.query(models.AnalysisTask).filter(models.AnalysisTask.id == task_id).first()

def create_task(db: Session, name: str, batch_id: int, config_version_id: int):
    task = models.AnalysisTask(
        name=name,
        source_batch_id=batch_id,
        config_version_id=config_version_id,
        status=models.TaskStatus.PENDING
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task

def update_task_status(db: Session, task_id: int, status: models.TaskStatus):
    task = get_task(db, task_id)
    if task:
        task.status = status
        db.commit()
    return task

def get_active_config_version(db: Session):
    return db.query(models.TaskConfigVersion).filter(models.TaskConfigVersion.is_active == 1).order_by(models.TaskConfigVersion.id.desc()).first()

def create_config_version(db: Session, name: str, config: Dict):
    # Deactivate old ones? Or just add new one.
    version = models.TaskConfigVersion(
        version_name=name,
        config_json=config,
        is_active=1
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version

def save_task_results(db: Session, task_id: int, results: List[Dict]):
    # results: List of account analysis result dicts
    for res in results:
        account_no = res['account_no']
        analysis = res['analysis'] # from engine.analyze_account
        
        # Create TaskAccount
        task_account = models.TaskAccount(
            task_id=task_id,
            account_no=account_no,
            total_score=analysis['total_score'],
            feature_tags=analysis['feature_tags'],
            hit_summary=analysis['hit_summary']
        )
        db.add(task_account)
        db.flush() # get ID
        
        # Create FeatureHits
        for hit in analysis['feature_hits']:
            db_hit = models.FeatureHit(
                task_account_id=task_account.id,
                feature_code=hit['feature_code'],
                feature_name=hit['feature_name'],
                hit_reason=hit['hit_reason'],
                severity=hit['severity'],
                score=hit['score'],
                evidence_tx_ids=hit['evidence_tx_ids'],
                evidence_detail=hit.get('evidence_detail'),
                hit_count=hit.get('hit_count', 1),
                tx_count=hit.get('tx_count', 0),
                total_amount=hit.get('total_amount', 0)
            )
            db.add(db_hit)
            
    db.commit()

def get_task_accounts(db: Session, task_id: int, skip: int = 0, limit: int = 100):
    return db.query(models.TaskAccount).filter(models.TaskAccount.task_id == task_id).offset(skip).limit(limit).all()

def get_task_account_detail(db: Session, task_id: int, account_no: str):
    return db.query(models.TaskAccount).filter(
        models.TaskAccount.task_id == task_id,
        models.TaskAccount.account_no == account_no
    ).first()

def delete_task(db: Session, task_id: int):
    task = get_task(db, task_id)
    if task:
        db.delete(task)
        db.commit()
    return task
