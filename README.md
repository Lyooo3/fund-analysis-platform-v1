# 流水研判智能平台 v1

## 项目简介
支持批量导入银行流水、标准化清洗、研判任务管理及智能问答核查的分析平台。

## 技术栈
- **前端**: Vue3 + TypeScript + Vite + Element Plus + TailwindCSS
- **后端**: FastAPI (Python 3.12+) + Pandas + SQLAlchemy
- **数据库**: MySQL 8.0

## 目录结构
- `src/`: 前端源代码
- `api/`: 后端源代码
- `alembic/`: 数据库迁移脚本
- `uploads/`: 上传文件临时存储

## 快速开始

### 1. 后端环境配置
```bash
# 安装依赖
pip install -r requirements.txt

# 数据库迁移 (初始化表结构)
alembic upgrade head

# 初始化种子数据 (银行模板)
python seed_data.py

# 启动服务
uvicorn api.main:app --reload
```
后端服务地址: `http://localhost:8000`
API文档: `http://localhost:8000/docs`

### 2. 前端环境配置
```bash
# 安装依赖
pnpm install

# 启动开发服务器
pnpm run dev
```
前端访问地址: `http://localhost:5173`

## 模块一：智能批量导入与标准化 (v2 升级)
平台已升级为全自动智能导入流程，不再强制要求用户预先创建或选择模板：

1. **智能识别**: 系统自动提取 Excel 表头并利用别名库及内容推断算法（Time/Amount/Direction）自动生成映射关系。
2. **三步向导**:
   - **Step 1 上传流水数据**: 拖拽上传 Excel，系统后台自动计算表头指纹并识别字段。
   - **Step 2 校验预览**:
     - **字段映射确认**: 用户可核对系统自动识别的列（如：将“交易日期”映射到标准字段 `tx_time`）。
     - **质量强校验**: 检查日期/金额解析率。系统会自动跳过 Excel 中的重复表头行，不再将其视为错误数据。
     - **抽样对照预览**: 实时查看标准化后的数据与原始列的对比。
   - **Step 3 确认入库**: 将清洗后的数据批量写入 `canonical_transactions` 表。
3. **指纹复用**: 相同的 Excel 结构（表头指纹一致）在人工确认一次后，后续上传将自动复用映射关系。

## 核心数据结构与接口契约

### 1. 标准字段定义 (Canonical Fields)
导入系统会将各种银行格式统一映射为以下标准字段：
- `tx_time`: 交易时间 (Datetime)
- `amount`: 交易金额 (Float, 绝对值)
- `direction`: 借贷标志 (ENUM: IN/OUT)
- `account_id`: 本方账号
- `account_name`: 本方户名
- `counterparty_id`: 对方账号
- `counterparty_name`: 对方户名
- `summary`: 摘要/用途
- `balance`: 余额
- `channel`: 交易渠道
- `currency`: 币种

### 2. 数据库表结构 (MySQL)

#### mapping_config
存储字段映射关系，实现“一次确认，永久识别”。
```sql
CREATE TABLE mapping_config (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    schema_fingerprint VARCHAR(255), -- 表头MD5指纹
    header_raw JSON,                 -- 原始表头数组
    mapping_json JSON,               -- 映射关系 {标准字段: Excel列名}
    confidence_json JSON,            -- 识别置信度
    mapping_source VARCHAR(50),      -- auto_infer / manual_adjusted
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

#### canonical_transactions
标准化后的核心交易明细表。
```sql
CREATE TABLE canonical_transactions (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    batch_id BIGINT,
    tx_id VARCHAR(64) UNIQUE,        -- 唯一哈希(账号+户名+时间+金额+方向+对手+摘要)
    tx_time DATETIME,
    amount DECIMAL(18,2),
    direction ENUM('IN', 'OUT'),
    account_id VARCHAR(128),
    account_name VARCHAR(255),
    counterparty_id VARCHAR(128),
    counterparty_name VARCHAR(255),
    summary TEXT,
    balance DECIMAL(18,2),
    channel VARCHAR(64),
    currency VARCHAR(20),
    raw_row JSON,                    -- 存储原始 Excel 行数据，方便回溯
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### 3. 后端关键逻辑
- **字段推断**: 优先匹配 `ALIAS_MAP` 中的关键字，其次抽样 10 行数据尝试日期和数值解析。
- **异常过滤**: 自动识别并跳过 Excel 数据体中重复出现的表头行（`is_row_header` 逻辑）。
- **幂等入库**: 基于 `tx_id` 哈希值，防止同一批次或跨批次重复导入相同流水。

#### task_config_versions (研判规则配置)
存储研判模型的参数配置版本。
| 字段名 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | Integer | 主键 |
| version_name | String(100) | 版本名称 |
| config_json | JSON | 具体规则配置 |
| is_active | Boolean | 是否激活 (1=激活) |
| created_at | DateTime | 创建时间 |

#### analysis_tasks (研判任务)
| 字段名 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | Integer | 主键 |
| name | String(200) | 任务名称 |
| source_batch_id | Integer | 关联的数据源批次ID |
| config_version_id | Integer | 使用的规则配置ID |
| status | Enum | 状态 (PENDING/RUNNING/COMPLETED/FAILED) |
| created_at | DateTime | 创建时间 |
| completed_at | DateTime | 完成时间 |

#### task_accounts (研判结果-账号维度)
每个任务中被识别出的重点关注账号。
| 字段名 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | Integer | 主键 |
| task_id | Integer | 关联任务ID |
| account_no | String(100) | 账号 |
| total_score | Float | 研判总分 |
| feature_tags | JSON | 命中的特征标签列表 |
| hit_summary | Text | 命中摘要 |
| created_at | DateTime | 创建时间 |

#### feature_hits (研判结果-特征明细)
具体的特征命中记录。
| 字段名 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | Integer | 主键 |
| task_account_id | Integer | 关联结果账号ID |
| feature_code | String(50) | 特征代码 |
| feature_name | String(100) | 特征名称 |
| severity | String(20) | 严重等级 (HIGH/MEDIUM/LOW) |
| hit_reason | Text | 命中原因描述 |
| evidence_tx_ids | JSON | 佐证交易ID列表 |
| score | Float | 得分 |
| created_at | DateTime | 创建时间 |

### 3. 问答与报告 (QA & Report)

#### qa_sessions (智能问答会话)
| 字段名 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | Integer | 主键 |
| task_id | Integer | 关联任务ID |
| account_no | String(100) | 关联账号 (可选) |
| title | String(200) | 会话标题 |
| created_at | DateTime | 创建时间 |

#### qa_messages (问答消息)
| 字段名 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | Integer | 主键 |
| session_id | Integer | 关联会话ID |
| role | String(20) | 角色 (user/ai/system) |
| content | Text | 消息内容 |
| meta_info | JSON | 元数据 (如引用的交易) |
| created_at | DateTime | 创建时间 |

#### reports (研判报告)
| 字段名 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | Integer | 主键 |
| task_id | Integer | 关联任务ID |
| title | String(200) | 报告标题 |
| content_json | JSON | 报告结构化内容 |
| file_path | String(255) | 生成的文件路径 |
| created_at | DateTime | 创建时间 |

#### audit_logs (系统审计)
| 字段名 | 类型 | 说明 |
| :--- | :--- | :--- |
| id | Integer | 主键 |
| action | String(50) | 操作动作 |
| target_type | String(50) | 操作对象类型 |
| target_id | String(100) | 操作对象ID |
| user_id | String(50) | 操作用户 |
| details | JSON | 详情 |
| created_at | DateTime | 时间 |
