-- Migration SQL for Import Workflow Upgrade

-- 1. Create mapping_config table
CREATE TABLE IF NOT EXISTS mapping_config (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    schema_fingerprint VARCHAR(255) NOT NULL,
    header_raw JSON NULL,
    mapping_json JSON NOT NULL,
    confidence_json JSON NULL,
    mapping_source ENUM('history_hit', 'auto_infer', 'manual_adjusted') DEFAULT 'auto_infer',
    created_by VARCHAR(64) DEFAULT 'system',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_mapping_fingerprint ON mapping_config(schema_fingerprint);

-- 2. Update import_batches table (assuming it exists as per current models.py)
ALTER TABLE import_batches ADD COLUMN schema_fingerprint VARCHAR(255) NULL;
ALTER TABLE import_batches ADD COLUMN mapping_config_id BIGINT NULL;
ALTER TABLE import_batches ADD COLUMN quality_status ENUM('pending', 'failed', 'passed') DEFAULT 'pending';
ALTER TABLE import_batches ADD COLUMN quality_report JSON NULL;
ALTER TABLE import_batches ADD COLUMN validated_at DATETIME NULL;
-- status, success_rows, fail_rows already exist in current models.py but let's ensure types
-- ALTER TABLE import_batches MODIFY COLUMN status ENUM('uploaded', 'validated', 'completed', 'failed') DEFAULT 'uploaded';

CREATE INDEX idx_batch_fingerprint ON import_batches(schema_fingerprint);
CREATE INDEX idx_batch_mapping_id ON import_batches(mapping_config_id);

-- 3. Create canonical_transactions table
CREATE TABLE IF NOT EXISTS canonical_transactions (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    batch_id BIGINT NOT NULL,
    tx_id VARCHAR(64) NOT NULL,
    tx_time DATETIME NOT NULL,
    amount DECIMAL(18,2) NOT NULL,
    direction ENUM('IN', 'OUT') NOT NULL,
    account_id VARCHAR(128) NULL,
    counterparty_id VARCHAR(128) NULL,
    counterparty_name VARCHAR(255) NULL,
    summary TEXT NULL,
    channel VARCHAR(64) NULL,
    balance DECIMAL(18,2) NULL,
    currency VARCHAR(16) DEFAULT 'CNY',
    raw_row JSON NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_tx_id (tx_id),
    INDEX idx_batch (batch_id),
    INDEX idx_account_time (account_id, tx_time),
    INDEX idx_counterparty_time (counterparty_id, tx_time),
    INDEX idx_time (tx_time)
);
