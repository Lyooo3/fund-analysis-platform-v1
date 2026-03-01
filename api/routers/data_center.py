from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, desc
from .. import models, schemas, database
from typing import Optional, List

router = APIRouter(prefix="/api/datacenter", tags=["datacenter"])

@router.get("/transactions", response_model=schemas.TransactionPagination)
async def get_transactions(
    page: int = 1, 
    page_size: int = 20,
    account_no: Optional[str] = None,
    opponent_account_no: Optional[str] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    keyword: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    query = db.query(models.Transaction)
    
    if account_no:
        query = query.filter(models.Transaction.account_no.like(f"%{account_no}%"))
    
    if opponent_account_no:
        query = query.filter(models.Transaction.opponent_account_no.like(f"%{opponent_account_no}%"))
        
    if min_amount is not None:
        query = query.filter(models.Transaction.amount >= min_amount)
        
    if max_amount is not None:
        query = query.filter(models.Transaction.amount <= max_amount)
        
    if start_date:
        query = query.filter(models.Transaction.trans_time >= start_date)
        
    if end_date:
        query = query.filter(models.Transaction.trans_time <= end_date)
        
    if keyword:
        # Search in summary or account names
        search = f"%{keyword}%"
        query = query.filter(
            or_(
                models.Transaction.summary.like(search),
                models.Transaction.account_name.like(search),
                models.Transaction.opponent_name.like(search)
            )
        )
        
    total = query.count()
    
    # Sort by time desc
    query = query.order_by(desc(models.Transaction.trans_time))
    
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size
    }
