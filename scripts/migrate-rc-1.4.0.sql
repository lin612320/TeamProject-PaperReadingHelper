-- ============================================================================
-- PaperMind · 存量库迁移脚本 · RC 1.4.0（#111：三类使用记录 + 知识库）
-- ============================================================================
-- 谁执行：P6 刘征（数据/部署）
-- 适用：**已经建好的老库**（全新库直接走 docs/契约/03-数据库表结构.sql，无需本脚本）
-- 幂等：可重复执行，不报错、不产生脏数据
--
-- 执行方式（在项目根目录）：
--   docker compose exec -T postgres psql -U papermind -d papermind < scripts/migrate-rc-1.4.0.sql
-- ============================================================================

-- 1) papers 加可空列 kb_id（RC 知识库归属；为空 = 未分类，历史数据不回填）
ALTER TABLE papers ADD COLUMN IF NOT EXISTS kb_id BIGINT;

-- 2) 知识库表（用户自建库 + 「未分类」）
CREATE TABLE IF NOT EXISTS knowledge_base (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name              TEXT         NOT NULL,
    is_default        BOOLEAN      NOT NULL DEFAULT false,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    UNIQUE (user_id, name)
);

-- 3) 阅读心跳表（一条 = 某论文某页的停留）
CREATE TABLE IF NOT EXISTS reading_event (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT       NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    page              INT          NOT NULL CHECK (page >= 1),
    duration_ms       BIGINT       NOT NULL,
    occurred_at       TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 4) 问答记录表
CREATE TABLE IF NOT EXISTS qa_record (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT       REFERENCES papers(id) ON DELETE SET NULL,
    question          TEXT         NOT NULL,
    answer            TEXT         NOT NULL,
    citations         JSONB,
    keywords          JSONB,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 5) 划词记录表
CREATE TABLE IF NOT EXISTS explain_record (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT       REFERENCES papers(id) ON DELETE SET NULL,
    text              TEXT         NOT NULL,
    mode              TEXT         NOT NULL,
    result            TEXT         NOT NULL,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 6) 索引（幂等）
CREATE INDEX IF NOT EXISTS idx_reading_event_user_time ON reading_event (user_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_qa_record_user_time ON qa_record (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_explain_record_user_time ON explain_record (user_id, created_at DESC);

-- 7) papers.kb_id 外键（幂等：PostgreSQL 没有 ADD CONSTRAINT IF NOT EXISTS，用 DO 块兜底）
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_papers_kb') THEN
        ALTER TABLE papers ADD CONSTRAINT fk_papers_kb
            FOREIGN KEY (kb_id) REFERENCES knowledge_base(id);
    END IF;
END $$;

-- 8) chunk_block（1.4.0 契约冻结形状；#161/R8 起填数据，未填时 /chunks 返回空数组）
--    一个 chunk 可能由多个块拼成（跨栏/跨页），框不是一个而是多个，故下沉为子表。
CREATE TABLE IF NOT EXISTS chunk_block (
    id                BIGSERIAL    PRIMARY KEY,
    chunk_id          BIGINT       NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    block_index       INT          NOT NULL,
    page              INT          NOT NULL CHECK (page >= 1),
    reading_order     INT,
    bbox_x0           DOUBLE PRECISION CHECK (bbox_x0 BETWEEN 0 AND 1),
    bbox_y0           DOUBLE PRECISION CHECK (bbox_y0 BETWEEN 0 AND 1),
    bbox_x1           DOUBLE PRECISION CHECK (bbox_x1 BETWEEN 0 AND 1),
    bbox_y1           DOUBLE PRECISION CHECK (bbox_y1 BETWEEN 0 AND 1),
    bbox_mode         TEXT CHECK (bbox_mode IN ('precise', 'block')),
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    UNIQUE (chunk_id, block_index)
);

CREATE INDEX IF NOT EXISTS idx_chunk_block_chunk ON chunk_block (chunk_id, block_index);

-- 9) weekly_report（1.4.3 补建：1.4.0 只写了 /api/weekly 接口，漏了表；#154 周报接口的落库载体）
--    幂等：CREATE TABLE IF NOT EXISTS；UNIQUE (user_id, week_start) 是「同一周只生成一份」的兜底。
CREATE TABLE IF NOT EXISTS weekly_report (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    week_start        DATE         NOT NULL,
    stats             JSONB        NOT NULL DEFAULT '{}'::jsonb,
    compare           JSONB,
    summary           TEXT         NOT NULL DEFAULT '',
    empty             BOOLEAN      NOT NULL DEFAULT false,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    UNIQUE (user_id, week_start)
);

COMMENT ON TABLE  weekly_report            IS '学习周报（1.4.3 补建）；每周日 22:00 定时生成 + 读取时幂等补生成；零记录周也生成 empty=true';
COMMENT ON COLUMN weekly_report.week_start IS '自然周周一日期（Asia/Shanghai）；同一 user_id 下唯一';
COMMENT ON COLUMN weekly_report.stats      IS 'JSONB：{papers,pages,durationMs,qaCount,explainCount,keywords[]}，口径见 01 契约 WeekReportStats';
COMMENT ON COLUMN weekly_report.compare    IS 'JSONB：与上一周同指标百分比变化 {papers,pages,durationMs}；上周无数据为空';
COMMENT ON COLUMN weekly_report.empty      IS '零记录周仍生成，true；正文固定「本周没有学习记录」';
