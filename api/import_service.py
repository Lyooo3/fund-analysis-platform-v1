import pandas as pd
import numpy as np
import hashlib
import json
import os
from datetime import datetime
from typing import Dict, List, Any, Tuple
from sqlalchemy.orm import Session
from . import models, schemas

# Canonical schema fields
CANONICAL_FIELDS = {
    "tx_time": "交易时间",
    "amount": "金额",
    "direction": "方向",
    "account_id": "本方账号",
    "account_name": "本方户名",
    "counterparty_id": "对方账号",
    "counterparty_name": "对方户名",
    "summary": "摘要",
    "balance": "余额",
    "channel": "渠道",
    "currency": "币种"
}

REQUIRED_FIELDS = ["tx_time", "amount", "direction"]

# Common alias mapping
ALIAS_MAP = {
    "tx_time": ["交易时间", "记账时间", "交易日期", "发生日期", "时间", "日期"],
    "amount": ["发生额", "交易金额", "金额", "发生额(元)", "交易金额(元)"],
    "direction": ["借贷标志", "收付标志", "借贷方向", "交易方向", "收支", "借贷", "出入账标识", "收支类型", "收付方向", "借贷标志位"],
    "account_id": ["本方账号", "账号", "卡号", "我的账号", "本方卡号"],
    "account_name": ["本方户名", "户名", "姓名", "我的姓名", "本方名称"],
    "counterparty_id": ["对方账号", "对手账号", "对手支付账号", "收款方的支付帐号", "付款方的支付帐号"],
    "counterparty_name": ["对方户名", "对手户名", "对手姓名", "对方姓名", "收款方的商户名称"],
    "summary": ["摘要", "用途", "备注", "附言", "交易描述"],
    "balance": ["余额", "当前余额"],
    "channel": ["渠道", "交易渠道", "业务类型"],
    "currency": ["币种", "交易币种", "货币"]
}

def get_schema_fingerprint(headers: List[str]) -> str:
    """Generate a fingerprint for the Excel headers."""
    sorted_headers = sorted([str(h).strip().lower() for h in headers])
    return hashlib.md5("|".join(sorted_headers).encode()).hexdigest()

def infer_mapping(df: pd.DataFrame) -> Tuple[Dict[str, str], Dict[str, float]]:
    """Infer mapping from headers and sample content."""
    mapping = {}
    confidence = {}
    headers = [str(c).strip() for c in df.columns]
    
    for field, aliases in ALIAS_MAP.items():
        best_match = None
        best_score = 0.0
        
        for h in headers:
            h_lower = h.lower()
            # 1. Exact or partial alias match
            for alias in aliases:
                if alias.lower() == h_lower:
                    best_match = h
                    best_score = 1.0
                    break
                elif alias.lower() in h_lower:
                    score = len(alias) / len(h)
                    if score > best_score:
                        best_match = h
                        best_score = score
            
            if best_score == 1.0:
                break
        
        # 2. Content inference if no strong header match
        if best_score < 0.5:
            for h in headers:
                sample = df[h].dropna().head(10)
                if sample.empty: continue
                
                if field == "tx_time":
                    try:
                        pd.to_datetime(sample, errors='coerce').dropna()
                        if len(pd.to_datetime(sample, errors='coerce').dropna()) / len(sample) > 0.8:
                            if 0.6 > best_score:
                                best_match = h
                                best_score = 0.6
                    except: pass
                elif field == "amount":
                    try:
                        pd.to_numeric(sample, errors='coerce').dropna()
                        if len(pd.to_numeric(sample, errors='coerce').dropna()) / len(sample) > 0.8:
                            if 0.5 > best_score:
                                best_match = h
                                best_score = 0.5
                    except: pass

        if best_match:
            mapping[field] = best_match
            confidence[field] = round(best_score, 2)
            
    return mapping, confidence

def sanitize_dict(d: Dict[str, Any]) -> Dict[str, Any]:
    """Convert non-JSON serializable objects (like pandas Timestamps) to strings."""
    sanitized = {}
    for k, v in d.items():
        if pd.isna(v):
            sanitized[k] = None
        elif isinstance(v, (pd.Timestamp, datetime)):
            sanitized[k] = v.isoformat()
        elif isinstance(v, (np.integer, np.floating)):
            sanitized[k] = v.item()
        elif isinstance(v, np.ndarray):
            sanitized[k] = v.tolist()
        else:
            sanitized[k] = v
    return sanitized

def is_row_header(row: pd.Series, mapping: Dict[str, str]) -> bool:
    """Check if the row content looks like a duplicate header."""
    # If more than 50% of the values in the row match their column names, it's a header
    match_count = 0
    cols_to_check = [c for c in row.index if str(c) in row.values]
    for col in row.index:
        if str(row[col]).strip() == str(col).strip():
            match_count += 1
    return match_count > (len(row) / 2)

def validate_data(df: pd.DataFrame, mapping: Dict[str, str]) -> Dict[str, Any]:
    """Perform data validation based on mapping."""
    total_rows = len(df)
    errors = []
    warnings = []
    
    # 1. Structural/Mapping Errors (Reporting as row 0 placeholder)
    missing_required = [f for f in REQUIRED_FIELDS if f not in mapping or mapping[f] not in df.columns]
    
    if missing_required:
        return {
            "quality_status": "failed",
            "tx_time_parse_rate": 0.0,
            "amount_parse_rate": 0.0,
            "direction_determined": False,
            "required_fields_ok": False,
            "errors": [{"row": 0, "reason": f"配置错误: 缺失必要映射字段: {', '.join([CANONICAL_FIELDS[f] for f in missing_required])}", "raw_row": {}}],
            "errors_summary": f"映射不完整: 请在上方表格中选择对应的 Excel 列",
            "warnings": []
        }

    # 2. Data Content Validation
    tx_time_col = mapping["tx_time"]
    amount_col = mapping["amount"]
    direction_col = mapping["direction"]
    
    # Direction check
    direction_sample = df[direction_col].dropna().unique()
    direction_determined = False
    valid_directions = ["借", "贷", "IN", "OUT", "出", "入", "支出", "收入", "出账", "入账", "付", "收", "进", "转出", "转入"]
    if any(str(d).strip() in valid_directions for d in direction_sample):
        direction_determined = True

    # Parse rates & Detailed errors
    error_count = 0
    valid_row_count = 0
    
    for idx, row in df.iterrows():
        # Skip if row looks like a duplicate header
        if is_row_header(row, mapping):
            continue
            
        valid_row_count += 1
        row_errors = []
        
        # Parse Time
        try:
            p_time = pd.to_datetime(row[tx_time_col], errors='coerce')
            if pd.isna(p_time):
                row_errors.append(f"无法解析交易时间: {row[tx_time_col]}")
        except:
            row_errors.append(f"时间格式异常: {row[tx_time_col]}")
            
        # Parse Amount
        try:
            p_amt = pd.to_numeric(row[amount_col], errors='coerce')
            if pd.isna(p_amt):
                row_errors.append(f"无法解析金额: {row[amount_col]}")
        except:
            row_errors.append(f"金额格式异常: {row[amount_col]}")
            
        if row_errors:
            error_count += 1
            if len(errors) < 100:
                errors.append({
                    "row": idx + 2,
                    "reason": "; ".join(row_errors),
                    "raw_row": sanitize_dict(row.to_dict())
                })

    # Recalculate rates based on non-header rows
    effective_total = valid_row_count if valid_row_count > 0 else 1
    tx_time_parse_rate = (valid_row_count - error_count) / effective_total # Simplified for MVP
    amount_parse_rate = (valid_row_count - error_count) / effective_total
    
    # Final status
    quality_status = "passed"
    errors_summary = ""
    
    if tx_time_parse_rate < 0.90:
        quality_status = "failed"
        errors_summary += f"数据质量差: 有效行数比例过低; "
    if not direction_determined:
        quality_status = "failed"
        errors_summary += "未识别到借贷方向标志列的内容（借/贷/入/出）; "
    if error_count > 0 and quality_status == "passed":
        warnings.append(f"发现 {error_count} 行异常数据将被跳过")

    return {
        "quality_status": quality_status,
        "tx_time_parse_rate": round(tx_time_parse_rate, 4),
        "amount_parse_rate": round(amount_parse_rate, 4),
        "direction_determined": direction_determined,
        "required_fields_ok": True,
        "errors": errors,
        "errors_summary": errors_summary.strip("; "),
        "warnings": warnings,
        "effective_total_rows": valid_row_count
    }

def get_preview_samples(df: pd.DataFrame, mapping: Dict[str, str], limit: int = 20) -> List[Dict[str, Any]]:
    """Generate standardized preview samples."""
    samples = []
    df_sample = df.head(limit)
    
    for idx, row in df_sample.iterrows():
        std = {}
        for std_field, excel_col in mapping.items():
            val = row.get(excel_col)
            if pd.isna(val): val = None
            
            # Basic standardization for preview
            if std_field == "tx_time" and val:
                try: val = str(pd.to_datetime(val))
                except: pass
            elif std_field == "amount" and val:
                try: val = float(val)
                except: pass
                
            std[std_field] = val
            
        samples.append({
            "standardized": std,
            "raw": sanitize_dict(row.to_dict())
        })
    return samples

def standardize_row(row: pd.Series, mapping: Dict[str, str]) -> Dict[str, Any]:
    """Convert a raw row to canonical format."""
    # Skip if it's a header row
    if is_row_header(row, mapping):
        return None
        
    data = {}
    
    # 1. Map fields
    for std_field, excel_col in mapping.items():
        val = row.get(excel_col)
        if pd.isna(val): val = None
        data[std_field] = val
        
    # 2. Refine values
    # Time
    try:
        data["tx_time"] = pd.to_datetime(data.get("tx_time"))
        if pd.isna(data["tx_time"]): data["tx_time"] = None
    except:
        data["tx_time"] = None
        
    # Amount
    try:
        amt = float(data.get("amount", 0))
        data["amount"] = abs(amt)
    except:
        data["amount"] = 0.0
        
    # Direction
    flag = str(data.get("direction", "")).strip()
    if flag in ["借", "OUT", "出", "出账", "支出", "付", "转出"]:
        data["direction"] = "OUT"
    elif flag in ["贷", "IN", "入", "入账", "收入", "收", "进", "转入"]:
        data["direction"] = "IN"
    else:
        data["direction"] = "OUT" # Default
        
    # Hash for tx_id
    raw_str = f"{data.get('account_id')}{data.get('account_name')}{data.get('tx_time')}{data.get('amount')}{data.get('direction')}{data.get('counterparty_id')}{data.get('summary')}"
    data["tx_id"] = hashlib.sha256(raw_str.encode()).hexdigest()
    
    return data
