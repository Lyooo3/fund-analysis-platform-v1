from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any
from datetime import datetime
from decimal import Decimal
import enum

# Define Enums here or use string
class BatchStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    VALIDATING = "VALIDATING"
    VALIDATED = "VALIDATED"
    COMMITTING = "COMMITTING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class LoanFlag(str, enum.Enum):
    IN = "IN"
    OUT = "OUT"

class MappingSource(str, enum.Enum):
    HISTORY_HIT = "history_hit"
    AUTO_INFER = "auto_infer"
    MANUAL_ADJUSTED = "manual_adjusted"

class QualityStatus(str, enum.Enum):
    PENDING = "pending"
    FAILED = "failed"
    PASSED = "passed"

# --- Module 1 ---

class MappingConfigBase(BaseModel):
    schema_fingerprint: str
    header_raw: Optional[List[str]] = None
    mapping_json: Dict[str, str]
    confidence_json: Optional[Dict[str, float]] = None
    mapping_source: MappingSource = MappingSource.AUTO_INFER

class MappingConfig(MappingConfigBase):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True

class BankTemplateBase(BaseModel):
    name: str
    template_json: Optional[Dict[str, Any]] = None

class BankTemplateCreate(BankTemplateBase):
    pass

class BankTemplate(BankTemplateBase):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True

class ImportLogBase(BaseModel):
    row_index: int
    status: str
    message: Optional[str] = None
    raw_data: Optional[Dict] = None

class ImportLog(ImportLogBase):
    id: int
    batch_id: int
    class Config:
        from_attributes = True

class TransactionBase(BaseModel):
    account_no: str
    account_name: Optional[str] = None
    trans_time: datetime
    amount: float
    balance: Optional[float] = None
    loan_flag: Optional[str] = None
    opponent_account_no: Optional[str] = None
    opponent_name: Optional[str] = None
    summary: Optional[str] = None
    tx_hash: str

class ImportBatchBase(BaseModel):
    batch_name: str
    filename: str

class ImportBatch(ImportBatchBase):
    id: int
    status: str
    schema_fingerprint: Optional[str] = None
    mapping_config_id: Optional[int] = None
    quality_status: str
    quality_report: Optional[Dict[str, Any]] = None
    validated_at: Optional[datetime] = None
    total_rows: int
    success_rows: int
    fail_rows: int
    created_at: datetime
    
    class Config:
        from_attributes = True

class QualityReport(BaseModel):
    quality_status: QualityStatus
    tx_time_parse_rate: float
    amount_parse_rate: float
    direction_determined: bool
    required_fields_ok: bool
    errors: List[Dict[str, Any]]
    errors_summary: str
    warnings: List[str]

class PreviewSample(BaseModel):
    standardized: Dict[str, Any]
    raw: Dict[str, Any]

class ImportPreviewResponse(BaseModel):
    batch: ImportBatch
    excel_headers: List[str]
    mapping: Dict[str, Any] # { mapping_json, confidence_json, mapping_source }
    quality_report: QualityReport
    preview_samples: List[PreviewSample]

class MappingConfirmRequest(BaseModel):
    batch_id: int
    mapping_json: Dict[str, str]

class Transaction(TransactionBase):
    id: int
    batch_id: int
    created_at: datetime
    class Config:
        from_attributes = True

class TransactionPagination(BaseModel):
    items: List[Transaction]
    total: int
    page: int
    page_size: int
    total_pages: int

class CanonicalTransactionBase(BaseModel):
    tx_id: str
    tx_time: datetime
    amount: float
    direction: LoanFlag
    account_id: Optional[str] = None
    account_name: Optional[str] = None
    counterparty_id: Optional[str] = None
    counterparty_name: Optional[str] = None
    summary: Optional[str] = None
    channel: Optional[str] = None
    balance: Optional[float] = None
    currency: str = "CNY"
    raw_row: Optional[Dict] = None

class CanonicalTransaction(CanonicalTransactionBase):
    id: int
    batch_id: int
    created_at: datetime
    class Config:
        from_attributes = True

class CommitResult(BaseModel):
    batch_id: int
    status: str
    message: str
    success_count: int
    fail_count: int
    mapping_source: str

class FeatureHit(BaseModel):
    id: int
    feature_code: str
    feature_name: str
    severity: str
    hit_reason: str
    evidence_tx_ids: Optional[List[str]] = None
    score: float
    evidence_detail: Optional[Dict[str, Any]] = None
    hit_count: int = 1
    tx_count: int = 0
    total_amount: float = 0.0
    created_at: datetime
    class Config:
        from_attributes = True

class TaskAccount(BaseModel):
    id: int
    account_no: str
    total_score: float
    feature_tags: Optional[List[str]] = None
    hit_summary: Optional[str] = None
    hits: List[FeatureHit] = []
    class Config:
        from_attributes = True

class AnalysisTask(BaseModel):
    id: int
    name: str
    status: str
    created_at: datetime
    completed_at: Optional[datetime] = None
    accounts: List[TaskAccount] = []
    class Config:
        from_attributes = True

class AnalysisTaskCreate(BaseModel):
    name: str
    batch_id: int
    params: Optional[Dict[str, Any]] = None

# --- Module 3: QA & Reports ---

class QASessionCreate(BaseModel):
    task_id: Optional[int] = None
    account_no: Optional[str] = None
    title: str = "New Chat"

class QAMessageBase(BaseModel):
    role: str
    content: str
    meta_info: Optional[Dict] = None

class QAMessage(QAMessageBase):
    id: int
    created_at: datetime
    class Config:
        from_attributes = True

class QASession(BaseModel):
    id: int
    title: Optional[str]
    created_at: datetime
    messages: List[QAMessage] = []
    class Config:
        from_attributes = True

class QARequest(BaseModel):
    session_id: int
    query: str

class ReportStatus(str, enum.Enum):
    PENDING = "pending"
    GENERATING = "generating"
    SUCCESS = "success"
    FAILED = "failed"

class ReportCreate(BaseModel):
    task_id: int
    title: str
    target_account: Optional[str] = None

class Report(BaseModel):
    id: int
    task_id: int
    batch_id: Optional[int] = None
    title: str
    target_account: Optional[str] = None
    status: ReportStatus
    progress: int = 0
    stage: Optional[str] = None
    anomaly_json: Optional[Dict[str, Any]] = None
    report_markdown: Optional[str] = None
    report_html: Optional[str] = None
    pdf_path: Optional[str] = None
    error_msg: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    class Config:
        from_attributes = True
