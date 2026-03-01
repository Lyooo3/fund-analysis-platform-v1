from sqlalchemy.orm import Session
from api.database import SessionLocal, engine
from api import models
import json

def seed_templates():
    db = SessionLocal()
    try:
        templates = [
            {
                "name": "中国银行(BOC)",
                "mapping_rules": {
                    "account_no": "联行号", # Just an example
                    "trans_time": "交易日期",
                    "amount": "交易金额",
                    "loan_flag": "借贷",
                    "summary": "摘要",
                    "opponent_account_no": "对方账号",
                    "opponent_account_name": "对方户名",
                    "balance": "余额"
                }
            },
            {
                "name": "农业银行(ABC)",
                "mapping_rules": {
                    "account_no": "账号",
                    "trans_time": "交易时间",
                    "amount": "发生额",
                    "loan_flag": "借贷标志",
                    "summary": "交易摘要",
                    "opponent_account_no": "对方账号",
                    "opponent_account_name": "对方名称",
                    "balance": "本次余额"
                }
            },
            {
                "name": "通用模板(Standard)",
                "mapping_rules": {
                    "account_no": "主账号",
                    "trans_time": "交易日期时间",
                    "amount": "原币金额",
                    "loan_flag": "借贷标志",
                    "summary": "交易摘要",
                    "opponent_account_no": "对手账号",
                    "opponent_account_name": "对手户名",
                    "balance": "交易后余额"
                }
            }
        ]

        for t in templates:
            existing = db.query(models.BankTemplate).filter(models.BankTemplate.name == t["name"]).first()
            if not existing:
                print(f"Creating template: {t['name']}")
                db_template = models.BankTemplate(name=t["name"], mapping_rules=t["mapping_rules"])
                db.add(db_template)
            else:
                print(f"Template exists: {t['name']}")
        
        db.commit()
    finally:
        db.close()

if __name__ == "__main__":
    seed_templates()
