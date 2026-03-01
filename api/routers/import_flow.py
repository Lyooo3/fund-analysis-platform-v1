from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query, Body
from sqlalchemy.orm import Session
from .. import models, schemas, database, import_service
import shutil
import os
import pandas as pd
from datetime import datetime
import json

router = APIRouter(prefix="/api/import", tags=["import"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/upload")
async def upload_file(file: UploadFile = File(...), db: Session = Depends(database.get_db)):
    # 1. Save file
    file_path = os.path.join(UPLOAD_DIR, f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # 2. Read headers and generate fingerprint
    try:
        engine = 'openpyxl' if file.filename.endswith('.xlsx') else None
        df_sample = pd.read_excel(file_path, nrows=50, engine=engine)
        headers = [str(c).strip() for c in df_sample.columns]
        fingerprint = import_service.get_schema_fingerprint(headers)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read Excel: {str(e)}")

    # 3. Create batch record
    batch = models.ImportBatch(
        batch_name=file.filename,
        filename=file_path,
        status="uploaded",
        schema_fingerprint=fingerprint,
        quality_status="pending"
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    
    # 4. Try to find existing mapping or infer new one
    mapping_config = db.query(models.MappingConfig).filter(
        models.MappingConfig.schema_fingerprint == fingerprint
    ).order_by(models.MappingConfig.created_at.desc()).first()
    
    if not mapping_config:
        mapping_json, confidence_json = import_service.infer_mapping(df_sample)
        mapping_config = models.MappingConfig(
            schema_fingerprint=fingerprint,
            header_raw=headers,
            mapping_json=mapping_json,
            confidence_json=confidence_json,
            mapping_source="auto_infer"
        )
        db.add(mapping_config)
        db.commit()
        db.refresh(mapping_config)
    
    batch.mapping_config_id = mapping_config.id
    db.commit()
    
    return {"batch_id": batch.id, "next_step": "preview"}

@router.get("/preview", response_model=schemas.ImportPreviewResponse)
async def get_preview(batch_id: int = Query(...), db: Session = Depends(database.get_db)):
    batch = db.query(models.ImportBatch).filter(models.ImportBatch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
        
    mapping_config = db.query(models.MappingConfig).filter(models.MappingConfig.id == batch.mapping_config_id).first()
    if not mapping_config:
        raise HTTPException(status_code=404, detail="Mapping configuration not found")
        
    # Load data for validation and preview
    try:
        engine = 'openpyxl' if batch.filename.endswith('.xlsx') else None
        df = pd.read_excel(batch.filename, engine=engine)
        df.columns = df.columns.astype(str).str.strip()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read file: {str(e)}")

    # Validate
    report_data = import_service.validate_data(df, mapping_config.mapping_json)
    
    # Update batch status
    batch.quality_status = report_data["quality_status"]
    batch.quality_report = report_data
    batch.total_rows = len(df)
    batch.validated_at = datetime.now()
    batch.status = "validated"
    db.commit()
    
    # Samples
    samples = import_service.get_preview_samples(df, mapping_config.mapping_json)
    
    return {
        "batch": batch,
        "excel_headers": mapping_config.header_raw or [str(c) for c in df.columns],
        "mapping": {
            "mapping_json": mapping_config.mapping_json,
            "confidence_json": mapping_config.confidence_json,
            "mapping_source": mapping_config.mapping_source
        },
        "quality_report": report_data,
        "preview_samples": samples
    }

@router.post("/mapping/confirm")
async def confirm_mapping(
    request: schemas.MappingConfirmRequest,
    db: Session = Depends(database.get_db)
):
    batch = db.query(models.ImportBatch).filter(models.ImportBatch.id == request.batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
        
    # Create a new manual mapping config
    new_config = models.MappingConfig(
        schema_fingerprint=batch.schema_fingerprint,
        mapping_json=request.mapping_json,
        mapping_source="manual_adjusted",
        created_by="user"
    )
    db.add(new_config)
    db.commit()
    db.refresh(new_config)
    
    batch.mapping_config_id = new_config.id
    db.commit()
    
    # Re-run preview/validate logic
    return await get_preview(batch_id=batch.id, db=db)

@router.post("/commit", response_model=schemas.CommitResult)
async def commit_batch(
    batch_id: int = Body(..., embed=True),
    db: Session = Depends(database.get_db)
):
    batch = db.query(models.ImportBatch).filter(models.ImportBatch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
        
    if batch.quality_status != "passed":
        raise HTTPException(status_code=400, detail=f"Cannot commit: {batch.quality_report.get('errors_summary', 'Quality check failed')}")
        
    mapping_config = db.query(models.MappingConfig).filter(models.MappingConfig.id == batch.mapping_config_id).first()
    
    batch.status = "committing"
    db.commit()
    
    try:
        engine = 'openpyxl' if batch.filename.endswith('.xlsx') else None
        df = pd.read_excel(batch.filename, engine=engine)
        df.columns = df.columns.astype(str).str.strip()
        
        success_count = 0
        fail_count = 0
        canonical_objs = []
        
        for idx, row in df.iterrows():
            try:
                data = import_service.standardize_row(row, mapping_config.mapping_json)
                if not data:
                    continue
                
                # Check for existing tx_id to avoid duplicates
                existing = db.query(models.CanonicalTransaction).filter(
                    models.CanonicalTransaction.tx_id == data["tx_id"]
                ).first()
                
                if existing:
                    fail_count += 1
                    continue
                
                tx = models.CanonicalTransaction(
                    batch_id=batch.id,
                    **data,
                    raw_row=import_service.sanitize_dict(row.to_dict())
                )
                canonical_objs.append(tx)
                success_count += 1
            except Exception as e:
                fail_count += 1
                continue
                
        # Bulk save
        if canonical_objs:
            db.bulk_save_objects(canonical_objs)
            
        batch.status = "completed"
        batch.success_rows = success_count
        batch.fail_rows = fail_count
        db.commit()
        
        return {
            "batch_id": batch.id,
            "status": "completed",
            "message": f"Successfully imported {success_count} transactions",
            "success_count": success_count,
            "fail_count": fail_count,
            "mapping_source": mapping_config.mapping_source
        }
        
    except Exception as e:
        db.rollback()
        batch.status = "failed"
        db.commit()
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/templates", response_model=list[schemas.BankTemplate])
async def get_templates(db: Session = Depends(database.get_db)):
    # Legacy support if needed
    return db.query(models.BankTemplate).all()

@router.get("/batches", response_model=list[schemas.ImportBatch])
async def get_batches(db: Session = Depends(database.get_db)):
    return db.query(models.ImportBatch).order_by(models.ImportBatch.created_at.desc()).all()

@router.delete("/batches/{batch_id}")
async def delete_batch(batch_id: int, db: Session = Depends(database.get_db)):
    batch = db.query(models.ImportBatch).filter(models.ImportBatch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    db.delete(batch)
    db.commit()
    return {"message": "Batch deleted successfully"}
