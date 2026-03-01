from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from .. import models, database
from typing import List, Dict

router = APIRouter(prefix="/api/audit", tags=["audit"])

@router.get("/logs", response_model=List[Dict])
async def get_audit_logs(skip: int = 0, limit: int = 50, db: Session = Depends(database.get_db)):
    logs = db.query(models.AuditLog).order_by(models.AuditLog.created_at.desc()).offset(skip).limit(limit).all()
    return [{
        "id": l.id,
        "action": l.action,
        "target_type": l.target_type,
        "target_id": l.target_id,
        "user_id": l.user_id,
        "details": l.details,
        "created_at": l.created_at
    } for l in logs]
