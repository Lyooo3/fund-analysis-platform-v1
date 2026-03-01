from sqlalchemy.orm import Session
from . import models, schemas
from typing import List

def get_bank_template(db: Session, template_id: int):
    return db.query(models.BankTemplate).filter(models.BankTemplate.id == template_id).first()

def get_bank_templates(db: Session, skip: int = 0, limit: int = 100):
    return db.query(models.BankTemplate).offset(skip).limit(limit).all()

def create_bank_template(db: Session, template: schemas.BankTemplateCreate):
    db_template = models.BankTemplate(**template.model_dump())
    db.add(db_template)
    db.commit()
    db.refresh(db_template)
    return db_template

def create_import_batch(db: Session, filename: str):
    db_batch = models.ImportBatch(filename=filename)
    db.add(db_batch)
    db.commit()
    db.refresh(db_batch)
    return db_batch

def get_import_batch(db: Session, batch_id: int):
    return db.query(models.ImportBatch).filter(models.ImportBatch.id == batch_id).first()

def update_batch_status(db: Session, batch_id: int, status: str, **kwargs):
    batch = get_import_batch(db, batch_id)
    if batch:
        batch.status = status
        for key, value in kwargs.items():
            setattr(batch, key, value)
        db.commit()
        db.refresh(batch)
    return batch

def create_import_logs(db: Session, logs: List[schemas.ImportLogBase], batch_id: int):
    db_logs = [models.ImportLog(**log.model_dump(), batch_id=batch_id) for log in logs]
    db.add_all(db_logs)
    db.commit()
    return db_logs

def get_batch_logs(db: Session, batch_id: int):
    return db.query(models.ImportLog).filter(models.ImportLog.batch_id == batch_id).all()

def create_transactions(db: Session, transactions: List[dict], batch_id: int):
    # Check for existing hashes to avoid unique constraint errors if not handled before
    # But validation step should handle duplicates. 
    # Here we assume transactions are unique and valid.
    db_txs = [models.Transaction(**tx, batch_id=batch_id) for tx in transactions]
    db.add_all(db_txs)
    db.commit()
    return db_txs

def get_transaction_by_hash(db: Session, tx_hash: str):
    return db.query(models.Transaction).filter(models.Transaction.tx_hash == tx_hash).first()
