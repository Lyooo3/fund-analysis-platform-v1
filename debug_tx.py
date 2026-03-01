from api.database import SessionLocal
from api import models, schemas
from pydantic import TypeAdapter

def test_transactions():
    db = SessionLocal()
    try:
        txs = db.query(models.Transaction).limit(10).all()
        print(f"Found {len(txs)} transactions.")
        
        for tx in txs:
            print(f"Checking tx id={tx.id}, loan_flag={tx.loan_flag}, amount={tx.amount}")
            try:
                # Manually validate against schema
                s = schemas.Transaction.model_validate(tx)
                print("  Valid")
            except Exception as e:
                print(f"  Invalid: {e}")
                
    except Exception as e:
        print(f"DB Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    test_transactions()
