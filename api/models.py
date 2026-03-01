from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Text, JSON, func, Enum as SQLEnum
from sqlalchemy.orm import relationship, declarative_base
import enum

Base = declarative_base()

# --- Module 1: Import & Standardization ---

class MappingConfig(Base):
    __tablename__ = "mapping_config"
    
    id = Column(Integer, primary_key=True, index=True)
    schema_fingerprint = Column(String(255), nullable=False, index=True)
    header_raw = Column(JSON, nullable=True)
    mapping_json = Column(JSON, nullable=False)
    confidence_json = Column(JSON, nullable=True)
    mapping_source = Column(String(50), default="auto_infer") # history_hit, auto_infer, manual_adjusted
    created_by = Column(String(64), default="system")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class BankTemplate(Base):
    __tablename__ = "bank_templates"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, index=True)
    template_json = Column(JSON, nullable=False) # Mapping rules
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class ImportBatch(Base):
    __tablename__ = "import_batches"
    
    id = Column(Integer, primary_key=True, index=True)
    batch_name = Column(String(200), index=True) # or filename
    filename = Column(String(255), nullable=True)
    template_id = Column(Integer, ForeignKey("bank_templates.id"), nullable=True)
    
    # New fields for v2
    schema_fingerprint = Column(String(255), nullable=True, index=True)
    mapping_config_id = Column(Integer, ForeignKey("mapping_config.id"), nullable=True)
    quality_status = Column(String(20), default="pending") # pending, failed, passed
    quality_report = Column(JSON, nullable=True)
    validated_at = Column(DateTime(timezone=True), nullable=True)
    
    status = Column(String(50), default="uploaded")
    total_rows = Column(Integer, default=0)
    success_rows = Column(Integer, default=0)
    fail_rows = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    transactions = relationship("Transaction", back_populates="batch", cascade="all, delete-orphan")
    canonical_transactions = relationship("CanonicalTransaction", back_populates="batch", cascade="all, delete-orphan")
    logs = relationship("ImportLog", back_populates="batch", cascade="all, delete-orphan")
    analysis_tasks = relationship("AnalysisTask", back_populates="source_batch", cascade="all, delete-orphan")

class CanonicalTransaction(Base):
    __tablename__ = "canonical_transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("import_batches.id"), nullable=False)
    tx_id = Column(String(64), unique=True, index=True) # tx_hash
    tx_time = Column(DateTime, index=True)
    amount = Column(Float, nullable=False)
    direction = Column(String(10)) # IN/OUT
    account_id = Column(String(128), index=True)
    account_name = Column(String(255), nullable=True)
    counterparty_id = Column(String(128), index=True)
    counterparty_name = Column(String(255), nullable=True)
    summary = Column(Text, nullable=True)
    channel = Column(String(64), nullable=True)
    balance = Column(Float, nullable=True)
    currency = Column(String(16), default="CNY")
    raw_row = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    batch = relationship("ImportBatch", back_populates="canonical_transactions")

class ImportLog(Base):
    __tablename__ = "import_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("import_batches.id"), nullable=False)
    
    row_index = Column(Integer, nullable=True)
    status = Column(String(50)) # ERROR, DUPLICATE
    message = Column(Text, nullable=True)
    raw_data = Column(JSON, nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    batch = relationship("ImportBatch", back_populates="logs")

class Transaction(Base):
    __tablename__ = "transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("import_batches.id"), nullable=False)
    
    account_no = Column(String(100), index=True)
    account_name = Column(String(100), nullable=True)
    trans_time = Column(DateTime, index=True)
    amount = Column(Float, nullable=False)
    loan_flag = Column(String(10)) # IN/OUT or 借/贷. Using loan_flag as seen in router
    balance = Column(Float, nullable=True)
    opponent_account_no = Column(String(100), index=True)
    opponent_name = Column(String(100), nullable=True)
    summary = Column(Text, nullable=True)
    tx_hash = Column(String(64), unique=True, index=True) # sha256
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    batch = relationship("ImportBatch", back_populates="transactions")

# --- Module 2: Analysis Tasks ---

class TaskStatus(str, enum.Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class ReportStatus(str, enum.Enum):
    PENDING = "pending"
    GENERATED = "generated"
    FAILED = "failed"

class TaskConfigVersion(Base):
    __tablename__ = "task_config_versions"
    
    id = Column(Integer, primary_key=True, index=True)
    version_name = Column(String(100), unique=True)
    config_json = Column(JSON, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class AnalysisTask(Base):
    __tablename__ = "analysis_tasks"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), index=True)
    source_batch_id = Column(Integer, ForeignKey("import_batches.id"), nullable=False)
    config_version_id = Column(Integer, ForeignKey("task_config_versions.id"), nullable=True)
    
    status = Column(SQLEnum(TaskStatus), default=TaskStatus.PENDING)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    source_batch = relationship("ImportBatch", back_populates="analysis_tasks")
    accounts = relationship("TaskAccount", back_populates="task", cascade="all, delete-orphan")
    reports = relationship("Report", back_populates="task", cascade="all, delete-orphan")
    # qa_sessions = relationship("QASession", back_populates="task", cascade="all, delete-orphan")

class TaskAccount(Base):
    __tablename__ = "task_accounts"
    
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("analysis_tasks.id"), nullable=False)
    account_no = Column(String(100), index=True)
    
    total_score = Column(Float, default=0.0)
    feature_tags = Column(JSON, nullable=True) # List of strings
    hit_summary = Column(Text, nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    task = relationship("AnalysisTask", back_populates="accounts")
    hits = relationship("FeatureHit", back_populates="task_account", cascade="all, delete-orphan")

class FeatureHit(Base):
    __tablename__ = "feature_hits"
    
    id = Column(Integer, primary_key=True, index=True)
    task_account_id = Column(Integer, ForeignKey("task_accounts.id"), nullable=False)
    
    feature_code = Column(String(50))
    feature_name = Column(String(100))
    severity = Column(String(20)) # HIGH, MEDIUM, LOW
    hit_reason = Column(Text)
    evidence_tx_ids = Column(JSON, nullable=True) # List of transaction IDs
    score = Column(Float, default=0.0)
    evidence_detail = Column(JSON, nullable=True) # Full structured evidence
    hit_count = Column(Integer, default=1)
    tx_count = Column(Integer, default=0)
    total_amount = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    task_account = relationship("TaskAccount", back_populates="hits")

# --- Module 3: QA & Reports ---

class QAScope(Base):
    __tablename__ = "qa_scopes"
    
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("analysis_tasks.id"), nullable=False)
    batch_id = Column(Integer, ForeignKey("import_batches.id"), nullable=True)
    scope_name = Column(String(200), nullable=True)
    
    main_accounts = Column(JSON, nullable=True)
    allowed_accounts = Column(JSON, nullable=True)
    
    time_start = Column(DateTime, nullable=True)
    time_end = Column(DateTime, nullable=True)
    
    report_id = Column(Integer, ForeignKey("reports.id"), nullable=True)
    
    kb_status = Column(String(20), default="ready") # building, ready, failed
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())
    
    sessions = relationship("QASession", back_populates="scope", cascade="all, delete-orphan")

class QASession(Base):
    __tablename__ = "qa_sessions"

    id = Column(Integer, primary_key=True, index=True)
    scope_id = Column(Integer, ForeignKey("qa_scopes.id"), nullable=False)
    title = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    scope = relationship("QAScope", back_populates="sessions")
    messages = relationship("QAMessage", back_populates="session", cascade="all, delete-orphan")

class QAMessage(Base):
    __tablename__ = "qa_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("qa_sessions.id"), nullable=False)
    role = Column(String(20), nullable=False) # user, ai, system
    content = Column(Text, nullable=False)
    result_payload = Column(JSON, nullable=True) 
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    session = relationship("QASession", back_populates="messages")

class ReportStatus(str, enum.Enum):
    PENDING = "pending"
    GENERATING = "generating"
    SUCCESS = "success"
    FAILED = "failed"

class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("analysis_tasks.id"), nullable=False)
    batch_id = Column(Integer, ForeignKey("import_batches.id"), nullable=True)
    
    title = Column(String(255), nullable=False)
    target_account = Column(String(128), nullable=True)
    status = Column(SQLEnum(ReportStatus), default=ReportStatus.PENDING)
    progress = Column(Integer, default=0)
    stage = Column(String(32), nullable=True) # analyze/write/render
    
    anomaly_json = Column(JSON, nullable=True) 
    report_markdown = Column(Text, nullable=True)
    report_html = Column(Text, nullable=True)
    pdf_path = Column(String(500), nullable=True)
    error_msg = Column(Text, nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())
    
    task = relationship("AnalysisTask", back_populates="reports")

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    action = Column(String(50), nullable=False) 
    target_type = Column(String(50), nullable=True) 
    target_id = Column(String(100), nullable=True)
    user_id = Column(String(50), default="admin") 
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
