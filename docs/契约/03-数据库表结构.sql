-- ============================================================================
-- PaperMind · 数据库表结构契约（PostgreSQL 16 + pgvector）
-- ============================================================================
-- 谁和谁的约定：P6 刘征（建表） ↔ P4 刘万礼（读写 papers） ↔ P5 吴啸天（读写 chunks）
-- 版本：1.4.3-frozen   冻结日期：2026-12-16（RC，补 weekly_report 表：1.4.0 漏写，导致 /api/weekly 无表可落）
--
-- 【它管什么】
--   三个人的代码都往这几张表读写，字段名错一个字母就查不出来。
--   本文件就是唯一标准：名字、类型、能不能空、默认值、约束、索引，全在这里。
--
-- 【五条全局约定】
--   1. 命名一律 snake_case（parse_status，不是 parseStatus）
--   2. 主键统一 BIGSERIAL；外键统一 BIGINT
--   3. 时间统一 TIMESTAMPTZ，默认 now()，不要用不带时区的 TIMESTAMP
--   4. 页码 page 一律从 1 开始
--   5. 枚举值用 CHECK 约束锁死，不许写文档外的值
--
-- 【启动方式】
--   docker compose up -d 后，本文件由 postgres 容器首次启动自动执行
--   （compose 里挂载到 /docker-entrypoint-initdb.d/01-schema.sql）
--   手动执行：psql -U papermind -d papermind -f 03-数据库表结构.sql
-- ============================================================================

-- ────────────────────────────────────────────────────────────
-- 版本变更记录（changelog）
--   1.0.0  2026-10-24  四张表基线（papers / chunks / reading_session / annotation）
--   1.1.0  2026-11-23  Beta 多用户隔离：新增 users 表；papers.user_id 加外键；
--                       存量 papers 归 legacy 账号（user_id = 1）
--   1.4.0  2026-12-14  RC（#166 冻结）：
--                       ① 新增 knowledge_base / reading_event / qa_record / explain_record 四表，
--                          papers 加 kb_id（为空 = 未分类，历史数据不回填）
--                       ② 新增 chunk_block 子表（#161/R8 的 block 级粒度与多框来源）
--                       ③ 按实现校正三处注释：knowledge_base「注册时自动建」→ 惰性创建；
--                          explain_record.mode 取值 translate / explain → **translate / term**；
--                          chunks.bbox_mode 注释仍是 1.3.1 之前的老语义（precise=单栏、block=双栏），
--                          改为 1.3.1 的按精度判据
--                       ④ 未启用的 reading_session / annotation 明确标注「RC 不做」
--   1.4.3  2026-12-16  补漏：新增 weekly_report 表（/api/weekly 的落库载体）
--                       · 1.4.0 只写了 /api/weekly 接口与 WeekReport 结构，没建对应的表
--                         → #154 周报接口没有表可落、无法实现（12-16 站会刘万礼提出）
--                       · UNIQUE (user_id, week_start) 作为「同一周只生成一份」的幂等兜底
--                       · stats / compare 用 JSONB，empty / summary 与 01 契约 WeekReport 对齐
-- ────────────────────────────────────────────────────────────

-- pgvector 扩展：向量检索靠它，必须最先建
CREATE EXTENSION IF NOT EXISTS vector;


-- ============================================================================
-- 表 0：users —— 用户账号（Beta 多用户隔离的基础，先于 papers 建）
-- 谁写：P4（注册时插入）
-- 谁读：P4（登录校验）、JwtFilter（验签后取 user_id）
-- ============================================================================
CREATE TABLE IF NOT EXISTS users (
    id                BIGSERIAL    PRIMARY KEY,
    username          TEXT         NOT NULL UNIQUE,          -- 登录名，全库唯一
    password_hash     TEXT         NOT NULL,                 -- bcrypt 哈希，不存明文、不写日志
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

COMMENT ON TABLE  users             IS '用户账号，Beta 多用户隔离的依据';
COMMENT ON COLUMN users.password_hash IS 'bcrypt 哈希；绝不明文存储、绝不写日志';

-- legacy 账号：Alpha 所有 papers 都挂在 user_id=1 下，先落一个占位账号保证外键成立；
-- 该账号不用于登录（password_hash 为占位符）。显式插 id=1 后要把序列拨到 1，
-- 否则下一个注册用户会从序列拿 1，撞上 legacy 的 id。
INSERT INTO users (id, username, password_hash)
VALUES (1, 'legacy', '!disabled')
ON CONFLICT (id) DO NOTHING;

SELECT setval('users_id_seq', (SELECT MAX(id) FROM users));


-- ============================================================================
-- 表 1：papers —— 论文元数据（一篇 PDF 一行）
-- 谁写：P4（上传时插入、解析后更新状态）
-- 谁读：P4（列表、详情）、P5（解析时取 file_path）
-- ============================================================================
CREATE TABLE IF NOT EXISTS papers (
    id                BIGSERIAL    PRIMARY KEY,

    -- 归属用户；Beta 起通过外键关联 users(id)，legacy 数据归 user_id=1
    user_id           BIGINT       NOT NULL DEFAULT 1
                      CONSTRAINT fk_papers_user REFERENCES users(id),

    title             TEXT         NOT NULL,                 -- 默认取文件名，P4 可后续支持手动改
    filename          TEXT         NOT NULL,                 -- 原始文件名，用于前端显示
    file_path         TEXT         NOT NULL,                 -- 磁盘绝对路径，**不对外暴露**
    file_size_bytes   BIGINT       NOT NULL DEFAULT 0,       -- 文件大小，前端做展示

    page_count        INT          NOT NULL DEFAULT 0,       -- 总页数，解析完成后回写
    chunk_count       INT          NOT NULL DEFAULT 0,       -- 段落数，解析完成后回写

    -- 解析状态：这条是「前端能不能提问」的唯一依据
    -- pending 已入库未开始 / parsing 解析中 / ready 可提问 / failed 解析失败
    parse_status      TEXT         NOT NULL DEFAULT 'pending'
                      CHECK (parse_status IN ('pending', 'parsing', 'ready', 'failed')),
    parse_error       TEXT,                                  -- failed 时记录原因，排查用

    -- 来源：本地上传 or Beta 阶段从学术库检索导入
    source            TEXT         NOT NULL DEFAULT 'upload'
                      CHECK (source IN ('upload', 'arxiv', 'openalex', 'semanticscholar', 'crossref')),

    -- ↓ 以下三个为 Beta「关键词检索导入」预留，Alpha 一律为空
    doi               TEXT,
    arxiv_id          TEXT,
    external_url      TEXT,                                  -- 原文落地页；非 OA 时只给这个链接

    -- ↓ RC（1.4.0）知识库归属；可空，为空一律视为「未分类」，历史数据不回填
    kb_id             BIGINT,

    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

COMMENT ON TABLE  papers               IS '论文元数据，一篇 PDF 一行';
COMMENT ON COLUMN papers.file_path     IS '磁盘绝对路径，禁止通过接口直接暴露，取文件必须走 /api/papers/{id}/file';
COMMENT ON COLUMN papers.parse_status  IS 'pending=待解析, parsing=解析中, ready=可提问, failed=解析失败';
COMMENT ON COLUMN papers.source        IS 'upload=本地上传；其余为 Beta 检索导入来源';
COMMENT ON COLUMN papers.external_url  IS '外部来源原文链接，非开放获取时前端只展示该链接，不下载全文';

-- 列表页按「新建的在上」排序，这条索引直接服务该查询
CREATE INDEX IF NOT EXISTS idx_papers_user_created
    ON papers (user_id, created_at DESC);

-- 前端轮询解析状态时按 id 查，主键已覆盖；这里给状态过滤留一条
CREATE INDEX IF NOT EXISTS idx_papers_parse_status
    ON papers (parse_status);


-- ────────────────────────────────────────────────────────────
-- 存量库迁移（2026-11-23，契约 1.1.0 起 users 表 + papers 外键启用）
--   ⚠️ 只改本文件不会影响已经建好的库，必须在存量库上单独执行一次
--   幂等：可重复执行。users 表与 legacy 账号已在上方建好（IF NOT EXISTS / ON CONFLICT 兜底），
--         这里只补「papers 外键」这一件必须 ALTER 的事。
-- ────────────────────────────────────────────────────────────
-- 兜底：把无主论文（user_id 不是合法用户）统一归 legacy，保证外键能建上
UPDATE papers SET user_id = 1 WHERE user_id NOT IN (SELECT id FROM users);

-- 加外键（幂等：PostgreSQL 没有 ADD CONSTRAINT IF NOT EXISTS，用 DO 块兜底）
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_papers_user'
    ) THEN
        ALTER TABLE papers
            ADD CONSTRAINT fk_papers_user
            FOREIGN KEY (user_id) REFERENCES users(id);
    END IF;
END $$;


-- ============================================================================
-- 表 2：chunks —— 论文切片与向量（供 RAG 检索）
-- 谁写：P5（解析时批量插入）
-- 谁读：P5（向量检索）
-- ============================================================================
CREATE TABLE IF NOT EXISTS chunks (
    id                BIGSERIAL    PRIMARY KEY,

    -- 论文删除时级联删掉它的段落，避免孤儿数据
    paper_id          BIGINT       NOT NULL
                      REFERENCES papers(id) ON DELETE CASCADE,

    chunk_index       INT          NOT NULL,                 -- 在本文中的顺序，从 0 开始
    reading_order     INT,                                   -- 页内阅读顺序（#81 双栏重排），从 0 起；单栏/未重排时为空
    page              INT          NOT NULL CHECK (page >= 1), -- 所在页，**从 1 开始**
    content           TEXT         NOT NULL,                 -- 原文片段
    char_count        INT,                                   -- 字数，便于调试切片效果
    token_count       INT,                                   -- token 数，便于估算成本

    -- ↓ 引用高亮框：Alpha 阶段全部为 NULL，Beta 阶段由 P5 填充
    --   归一化 0~1，相对单页宽高，左上原点，x 向右、y 向下
    bbox_x0           DOUBLE PRECISION CHECK (bbox_x0 BETWEEN 0 AND 1),
    bbox_y0           DOUBLE PRECISION CHECK (bbox_y0 BETWEEN 0 AND 1),
    bbox_x1           DOUBLE PRECISION CHECK (bbox_x1 BETWEEN 0 AND 1),
    bbox_y1           DOUBLE PRECISION CHECK (bbox_y1 BETWEEN 0 AND 1),

    -- ↓ 2026-11-08 新增（契约 1.1.0 / #40 #41）：bbox 的精度来源
    --   ⚠️ 取值判据以 1.3.1 为准（旧注释「precise=单栏、block=双栏」已作废，BUG-023）：
    --   precise = 框不跨栏，且只覆盖目标段落 —— 单栏、双栏都可能命中
    --   block   = 框跨栏，或只能给整段并集 —— 前端不得当作逐句精确定位（画虚线）
    --   NULL    = 无坐标，前端退回「只跳页不画框」
    bbox_mode         TEXT CHECK (bbox_mode IN ('precise', 'block')),

    -- 向量列：**维度必须与 embedding 模型一致**
    -- 当前约定 1024 维（bge-m3）。换模型必须重建整列 + 重新解析所有论文。
    embedding         vector(1024),

    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),

    -- 同一篇论文里 chunk_index 不能重复，防止重复解析产生脏数据
    UNIQUE (paper_id, chunk_index)
);

COMMENT ON TABLE  chunks            IS '论文切片与向量，RAG 检索的数据源';
COMMENT ON COLUMN chunks.page       IS '所在页码，从 1 开始，前端据此跳转';
COMMENT ON COLUMN chunks.bbox_x0    IS '引用框左上 x，归一化 0~1；相对当页旋转后可视宽高';
COMMENT ON COLUMN chunks.bbox_mode  IS 'bbox 精度（1.3.1 语义）：框不跨栏且只覆盖目标段落=precise；跨栏或只给整段并集=block；无坐标=NULL。与单栏/双栏无关';
COMMENT ON COLUMN chunks.embedding  IS '向量，维度必须等于 1024（与 bge-m3 一致），换模型需重建';

-- ────────────────────────────────────────────────────────────
-- 存量库迁移（2026-11-08，契约 1.1.0 起 bbox_mode 启用）
--   ⚠️ 只改本文件不会影响已经建好的库，必须在存量库上单独执行一次
--   取值由应用层（chunker）保证，约束仅为兜底，故迁移时不搬 CHECK
-- ────────────────────────────────────────────────────────────
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS bbox_mode TEXT;

-- 存量库迁移（2026-11-25，契约 1.3.0 起 chunks.reading_order 启用，BUG-027）
--   页内阅读顺序，双栏重排后由 P5 写入；单栏/未重排为 NULL
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS reading_order INT;

-- 按论文过滤后再做向量检索，这条是必备索引
CREATE INDEX IF NOT EXISTS idx_chunks_paper
    ON chunks (paper_id);

-- 向量索引：先不建，原因如下
--   1. Alpha 数据量小（几篇论文、几百片段），顺序扫描比建索引更快
--   2. ivfflat / hnsw 需要先有数据再建才能保证效果
--   3. 建错索引反而拖慢，Beta 阶段数据量上来后再按下面这条建：
--
-- CREATE INDEX idx_chunks_embedding ON chunks
--     USING hnsw (embedding vector_cosine_ops)
--     WITH (m = 16, ef_construction = 64);
--
-- 检索时必须用同一个距离算子：向量用 cosine，
-- SQL 写法：ORDER BY embedding <=> $1 LIMIT 3


-- ============================================================================
-- 表 2b：chunk_block —— chunk 内的版面块（1.4.0 新增，#161 / R8）
-- 谁写：P5（切片阶段保留每个 block 的边界与 reading_order，重解析幂等）
-- 谁读：P5（生成 Citation.spans 多框）／ P4（/chunks 接口的 blocks[]）
-- ============================================================================
-- 为什么要有这张表（而不是在 chunks 上再加几个列）：
--   一个 chunk 可能由多个块拼成（跨栏、跨页），框不是一个而是多个；
--   列存只能存一个框，所以必须下沉成子表。前端拿 blocks[] 就能一段画一个框。
--
-- 与 chunks 的关系：chunk 是检索单位（向量、content），block 是显示单位（框）。
-- 跨页 chunk 的每个 block 自带 page，因此天然给出「每页一个框」。
CREATE TABLE IF NOT EXISTS chunk_block (
    id                BIGSERIAL    PRIMARY KEY,
    chunk_id          BIGINT       NOT NULL
                      REFERENCES chunks(id) ON DELETE CASCADE,

    block_index       INT          NOT NULL,                 -- chunk 内的块序号，从 0 起
    page              INT          NOT NULL CHECK (page >= 1), -- 所在页，1 起
    reading_order     INT,                                   -- 页内阅读顺序，与 chunks.reading_order 同口径

    bbox_x0           DOUBLE PRECISION CHECK (bbox_x0 BETWEEN 0 AND 1),
    bbox_y0           DOUBLE PRECISION CHECK (bbox_y0 BETWEEN 0 AND 1),
    bbox_x1           DOUBLE PRECISION CHECK (bbox_x1 BETWEEN 0 AND 1),
    bbox_y1           DOUBLE PRECISION CHECK (bbox_y1 BETWEEN 0 AND 1),
    bbox_mode         TEXT CHECK (bbox_mode IN ('precise', 'block')),

    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),

    -- 重解析幂等：同一 chunk 下 block_index 不重复（照 chunks 的 UNIQUE (paper_id, chunk_index) 做法）
    UNIQUE (chunk_id, block_index)
);

COMMENT ON TABLE  chunk_block            IS 'chunk 内的版面块；用于 Citation.spans 多框与 /chunks 的 blocks[]（1.4.0 冻结形状，#161/R8 起填充）';
COMMENT ON COLUMN chunk_block.block_index IS 'chunk 内块序号，从 0 起；与上传解析顺序一致';
COMMENT ON COLUMN chunk_block.bbox_mode   IS '口径同 chunks.bbox_mode（1.3.1：按精度，与单双栏无关）';

CREATE INDEX IF NOT EXISTS idx_chunk_block_chunk
    ON chunk_block (chunk_id, block_index);


-- ============================================================================
-- 表 3：reading_session —— 阅读行为（**未启用**，保留位置）
-- Alpha 阶段只建空表；RC 的心跳改落 reading_event（表 6），**本表不写**
-- ============================================================================
CREATE TABLE IF NOT EXISTS reading_session (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL DEFAULT 1,
    paper_id          BIGINT       NOT NULL
                      REFERENCES papers(id) ON DELETE CASCADE,

    started_at        TIMESTAMPTZ  NOT NULL,                 -- 开始阅读时间
    ended_at          TIMESTAMPTZ,                           -- 结束时间，可为空（异常退出）
    duration_sec      INT          NOT NULL DEFAULT 0,       -- 阅读时长（秒）
    pages_viewed      INT          NOT NULL DEFAULT 0,       -- 本次浏览页数

    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

COMMENT ON TABLE reading_session IS '阅读行为记录；Alpha 只建表不写入，RC 阶段做阅读周报看板用';

CREATE INDEX IF NOT EXISTS idx_reading_session_paper
    ON reading_session (paper_id, started_at DESC);


-- ============================================================================
-- 表 4：annotation —— 论文划词批注（支持原句、多行高亮坐标、颜色与批注正文）
-- ============================================================================
CREATE TABLE IF NOT EXISTS annotation (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL DEFAULT 1
                      REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT       NOT NULL
                      REFERENCES papers(id) ON DELETE CASCADE,

    page              INT          NOT NULL CHECK (page >= 1),
    quote             TEXT         NOT NULL DEFAULT '',      -- 划选原句
    content           TEXT         NOT NULL DEFAULT '',      -- 批注内容
    color             VARCHAR(16)  NOT NULL DEFAULT 'yellow',-- 高亮颜色（yellow/green/blue/pink/purple）

    -- 批注整体包围盒：与 chunks 同坐标系（归一化 0~1），用于跳转定位
    bbox_x0           DOUBLE PRECISION CHECK (bbox_x0 BETWEEN 0 AND 1),
    bbox_y0           DOUBLE PRECISION CHECK (bbox_y0 BETWEEN 0 AND 1),
    bbox_x1           DOUBLE PRECISION CHECK (bbox_x1 BETWEEN 0 AND 1),
    bbox_y1           DOUBLE PRECISION CHECK (bbox_y1 BETWEEN 0 AND 1),

    -- 跨行高亮矩形数组（JSONB）：[{x0, y0, x1, y1}, ...]，归一化 0~1
    rects             JSONB,

    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

COMMENT ON TABLE  annotation       IS '论文划词批注（原句 + 高亮颜色 + 批注内容 + 归一化定位框）';
COMMENT ON COLUMN annotation.quote IS '用户在 PDF 正文中划选的原句';
COMMENT ON COLUMN annotation.rects IS '跨行高亮矩形数组 JSONB：[{x0,y0,x1,y1},...]，归一化 0~1';

-- 存量库补列（幂等）
ALTER TABLE annotation ADD COLUMN IF NOT EXISTS quote TEXT NOT NULL DEFAULT '';
ALTER TABLE annotation ADD COLUMN IF NOT EXISTS rects JSONB;

CREATE INDEX IF NOT EXISTS idx_annotation_paper_page
    ON annotation (paper_id, page);

CREATE INDEX IF NOT EXISTS idx_annotation_user_paper_page
    ON annotation (user_id, paper_id, page);


-- ============================================================================
-- 表 4b：bookmark —— 论文阅读书签（支持样式选择、自定义命名与页内偏移跳转）
-- ============================================================================
CREATE TABLE IF NOT EXISTS bookmark (
    id                BIGSERIAL        PRIMARY KEY,
    user_id           BIGINT           NOT NULL DEFAULT 1
                      REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT           NOT NULL
                      REFERENCES papers(id) ON DELETE CASCADE,

    page              INT              NOT NULL CHECK (page >= 1),
    scroll_ratio      DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (scroll_ratio BETWEEN 0 AND 1),
    title             TEXT             NOT NULL,
    style             VARCHAR(32)      NOT NULL DEFAULT 'ribbon'
                      CHECK (style IN ('ribbon', 'star', 'flag', 'pin', 'tag')),

    created_at        TIMESTAMPTZ      NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ      NOT NULL DEFAULT now()
);

COMMENT ON TABLE  bookmark              IS '论文阅读书签（自定义样式、名称、页码与页内位置）';
COMMENT ON COLUMN bookmark.scroll_ratio IS '书签在目标页内的纵向偏移比例（0~1）';
COMMENT ON COLUMN bookmark.style        IS '书签样式：ribbon/star/flag/pin/tag';

CREATE INDEX IF NOT EXISTS idx_bookmark_user_paper_page
    ON bookmark (user_id, paper_id, page, scroll_ratio);


-- ============================================================================
-- 表 5：knowledge_base —— 知识库（RC「个性化知识库」）
-- 谁写：P4（建库/改名/删除）
-- 谁读：P4（列表/浏览）、P3（前端展示）
-- ============================================================================
CREATE TABLE IF NOT EXISTS knowledge_base (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL
                      REFERENCES users(id) ON DELETE CASCADE,
    name              TEXT         NOT NULL,                 -- 库名，去首尾空白后 1-32 字
    is_default        BOOLEAN      NOT NULL DEFAULT false,   -- true = 未分类，不可删不可改名
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),

    UNIQUE (user_id, name)                                  -- 同一用户下库名唯一
);

COMMENT ON TABLE  knowledge_base           IS '知识库。「未分类」为惰性创建：首次访问 /api/kb、首次上传/导入、首次带 kbId 查列表时由 KnowledgeBaseService.ensureDefault 建出，不在注册链路里';
COMMENT ON COLUMN knowledge_base.is_default IS 'true = 未分类（不可删、不可改名）；false = 用户自建库';

-- papers.kb_id 外键（papers 表建在前，这里补外键；幂等）
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_papers_kb') THEN
        ALTER TABLE papers ADD CONSTRAINT fk_papers_kb
            FOREIGN KEY (kb_id) REFERENCES knowledge_base(id);
    END IF;
END $$;


-- ============================================================================
-- 表 6：reading_event —— 阅读心跳（RC「学习记录反馈」）
-- 谁写：P4（/reading/heartbeat 落库）
-- 谁读：P4（日历/周报统计）
-- ============================================================================
CREATE TABLE IF NOT EXISTS reading_event (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL
                      REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT       NOT NULL
                      REFERENCES papers(id) ON DELETE CASCADE,
    page              INT          NOT NULL CHECK (page >= 1),   -- 物理页码，1 起
    duration_ms       BIGINT       NOT NULL,                     -- 本页停留毫秒
    occurred_at       TIMESTAMPTZ  NOT NULL DEFAULT now()
);

COMMENT ON TABLE reading_event IS '阅读心跳：一条 = 某论文某页的停留；duration_ms 由服务端做 5 分钟封顶、<1000ms 丢弃';

CREATE INDEX IF NOT EXISTS idx_reading_event_user_time
    ON reading_event (user_id, occurred_at DESC);


-- ============================================================================
-- 表 7：qa_record —— 问答记录（RC 周报数据源；词云接口不做，关键词仍取自本表）
-- 谁写：P4（问答落库）
-- 谁读：P4（词云/周报统计）
-- ============================================================================
CREATE TABLE IF NOT EXISTS qa_record (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL
                      REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT
                      REFERENCES papers(id) ON DELETE SET NULL,   -- 可空（多文献问答无单一来源）
    question          TEXT         NOT NULL,                 -- 问题原文
    answer            TEXT         NOT NULL,                 -- 答案
    citations         JSONB,                                 -- 引用（Citation 数组）
    keywords          JSONB,                                 -- 问题分词关键词
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

COMMENT ON TABLE qa_record IS '问答记录；周报 Top10 关键词取自 question 分词（词云接口 1.4.0 明确不做，见 01 契约 not_in_rc）';

CREATE INDEX IF NOT EXISTS idx_qa_record_user_time
    ON qa_record (user_id, created_at DESC);


-- ============================================================================
-- 表 8：explain_record —— 划词记录（RC 词云/周报数据源）
-- 谁写：P4（划词翻译/解释落库）
-- 谁读：P4（词云/周报统计）
-- ============================================================================
CREATE TABLE IF NOT EXISTS explain_record (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL
                      REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT
                      REFERENCES papers(id) ON DELETE SET NULL,
    text              TEXT         NOT NULL,                 -- 划词原文
    mode              TEXT         NOT NULL,                 -- translate / term（1.4.0 校正：原写 explain，实现为 term）
    result            TEXT         NOT NULL,                 -- 译文 / 解释
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

COMMENT ON TABLE explain_record IS '划词记录；词云术语取自 text';

CREATE INDEX IF NOT EXISTS idx_explain_record_user_time
    ON explain_record (user_id, created_at DESC);


-- ============================================================================
-- 表 9：weekly_report —— 学习周报（1.4.3 新增；1.4.0 漏写的表）
-- 谁写：P4（/api/weekly 定时生成 + 读取时幂等补生成）
-- 谁读：P4（/api/weekly 列表、/api/weekly/{id} 详情）
-- 契约：01-api-contract.yaml 的 WeekReport / WeekReportSummaryItem
-- ============================================================================
CREATE TABLE IF NOT EXISTS weekly_report (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL
                      REFERENCES users(id) ON DELETE CASCADE,
    week_start        DATE         NOT NULL,                 -- 该周周一（Asia/Shanghai 自然周）
    stats             JSONB        NOT NULL DEFAULT '{}'::jsonb,
    -- stats 形如 {papers, pages, durationMs, qaCount, explainCount, keywords[]}
    compare           JSONB,                                 -- 与上一周比较的百分比变化；上周无数据时为空
    summary           TEXT         NOT NULL DEFAULT '',      -- 一句话摘要（列表页直接展示）
    empty             BOOLEAN      NOT NULL DEFAULT false,   -- 零记录周仍生成，true 且正文固定「本周没有学习记录」
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),

    -- 幂等兜底：同一 user_id + week_start 只生成一份（定时/补生成并发也不会重复）
    UNIQUE (user_id, week_start)
);

COMMENT ON TABLE  weekly_report              IS '学习周报（1.4.3 补建）；每周日 22:00 定时生成 + 读取时幂等补生成；零记录周也生成 empty=true';
COMMENT ON COLUMN weekly_report.week_start   IS '自然周周一日期（Asia/Shanghai）；同一 user_id 下唯一';
COMMENT ON COLUMN weekly_report.stats        IS 'JSONB：{papers,pages,durationMs,qaCount,explainCount,keywords[]}，口径见 01 契约 WeekReportStats';
COMMENT ON COLUMN weekly_report.compare      IS 'JSONB：与上一周同指标百分比变化 {papers,pages,durationMs}；上周无数据为空';
COMMENT ON COLUMN weekly_report.empty        IS '零记录周仍生成，true；正文固定「本周没有学习记录」';


-- ============================================================================
-- updated_at 自动维护（papers / annotation 各一个触发器）
-- 避免每个人 UPDATE 时忘了写 updated_at
-- ============================================================================
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_papers_updated_at ON papers;
CREATE TRIGGER trg_papers_updated_at
    BEFORE UPDATE ON papers
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_annotation_updated_at ON annotation;
CREATE TRIGGER trg_annotation_updated_at
    BEFORE UPDATE ON annotation
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_bookmark_updated_at ON bookmark;
CREATE TRIGGER trg_bookmark_updated_at
    BEFORE UPDATE ON bookmark
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();


-- ============================================================================
-- P6 建表后的验收自查
-- ============================================================================
-- 1) 四张表都在
--    \dt
--
-- 2) pgvector 装了、维度对
--    SELECT extname FROM pg_extension WHERE extname = 'vector';
--    SELECT attname, atttypid::regtype FROM pg_attribute
--     WHERE attrelid = 'chunks'::regclass AND attname = 'embedding';
--
-- 3) 级联删除有效（插一条假数据再删论文）
--    INSERT INTO papers (title, filename, file_path) VALUES ('t','t.pdf','/tmp/t.pdf');
--    INSERT INTO chunks (paper_id, chunk_index, page, content)
--      VALUES (currval('papers_id_seq'), 0, 1, 'x');
--    DELETE FROM papers WHERE id = currval('papers_id_seq');
--    SELECT count(*) FROM chunks;   -- 应为 0
--
-- 4) 状态约束生效
--    UPDATE papers SET parse_status = 'done' WHERE id = 1;
--    -- 预期：violates check constraint "papers_parse_status_check"
--
-- 5) 1.4.0（RC）新增的表与列都在
--    SELECT tablename FROM pg_tables
--     WHERE tablename IN ('knowledge_base','reading_event','qa_record','explain_record','chunk_block','weekly_report');
--    SELECT column_name FROM information_schema.columns
--     WHERE table_name = 'papers' AND column_name = 'kb_id';
--    SELECT column_name FROM information_schema.columns
--     WHERE table_name = 'chunks' AND column_name IN ('reading_order','bbox_mode');
--
-- 6) 存量库补列（幂等，别用 down -v）
--    docker compose exec -T postgres psql -U papermind -d papermind < scripts/migrate-rc-1.4.0.sql
--    该脚本已含 1.4.0 全部新增：四表 + papers.kb_id + chunk_block（#166 冻结当天补上最后一节）
--    + 1.4.3 新增的 weekly_report（第 9 节；1.4.0 漏写的周报表）
