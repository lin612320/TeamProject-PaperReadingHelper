-- ============================================================================
-- PaperMind · 存量库迁移脚本 · 书签与批注功能
-- 幂等：可重复执行，不破坏已有数据（切勿使用 docker compose down -v）
--
-- 执行方式（在项目根目录）：
--   docker compose exec -T postgres psql -U papermind -d papermind < scripts/migrate-bookmarks-annotations.sql
-- ============================================================================

-- 1) 批注表补列与索引
CREATE TABLE IF NOT EXISTS annotation (
    id                BIGSERIAL    PRIMARY KEY,
    user_id           BIGINT       NOT NULL DEFAULT 1,
    paper_id          BIGINT       NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    page              INT          NOT NULL CHECK (page >= 1),
    quote             TEXT         NOT NULL DEFAULT '',
    content           TEXT         NOT NULL DEFAULT '',
    color             VARCHAR(16)  NOT NULL DEFAULT 'yellow',
    bbox_x0           DOUBLE PRECISION CHECK (bbox_x0 BETWEEN 0 AND 1),
    bbox_y0           DOUBLE PRECISION CHECK (bbox_y0 BETWEEN 0 AND 1),
    bbox_x1           DOUBLE PRECISION CHECK (bbox_x1 BETWEEN 0 AND 1),
    bbox_y1           DOUBLE PRECISION CHECK (bbox_y1 BETWEEN 0 AND 1),
    rects             JSONB,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

ALTER TABLE annotation ADD COLUMN IF NOT EXISTS quote TEXT NOT NULL DEFAULT '';
ALTER TABLE annotation ADD COLUMN IF NOT EXISTS rects JSONB;

CREATE INDEX IF NOT EXISTS idx_annotation_paper_page
    ON annotation (paper_id, page);

CREATE INDEX IF NOT EXISTS idx_annotation_user_paper_page
    ON annotation (user_id, paper_id, page);

-- 2) 书签表
CREATE TABLE IF NOT EXISTS bookmark (
    id                BIGSERIAL        PRIMARY KEY,
    user_id           BIGINT           NOT NULL DEFAULT 1 REFERENCES users(id) ON DELETE CASCADE,
    paper_id          BIGINT           NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    page              INT              NOT NULL CHECK (page >= 1),
    scroll_ratio      DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (scroll_ratio BETWEEN 0 AND 1),
    title             TEXT             NOT NULL,
    style             VARCHAR(32)      NOT NULL DEFAULT 'ribbon'
                      CHECK (style IN ('ribbon', 'star', 'flag', 'pin', 'tag')),
    created_at        TIMESTAMPTZ      NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ      NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_bookmark_user_paper_page
    ON bookmark (user_id, paper_id, page, scroll_ratio);

-- 3) updated_at 自动触发器
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_annotation_updated_at ON annotation;
CREATE TRIGGER trg_annotation_updated_at
    BEFORE UPDATE ON annotation
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_bookmark_updated_at ON bookmark;
CREATE TRIGGER trg_bookmark_updated_at
    BEFORE UPDATE ON bookmark
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
