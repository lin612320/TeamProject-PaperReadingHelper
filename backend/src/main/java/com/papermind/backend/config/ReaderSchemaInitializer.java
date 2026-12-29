package com.papermind.backend.config;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * 书签与批注表幂等初始化：保证存量库无需手动重建也能直接使用书签与批注功能。
 * 若数据库暂不可用（如单测或启动检查阶段），只记警告，不阻断服务启动。
 */
@Component
public class ReaderSchemaInitializer {

    private static final Logger log = LoggerFactory.getLogger(ReaderSchemaInitializer.class);

    private final JdbcTemplate jdbcTemplate;

    public ReaderSchemaInitializer(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    @EventListener(ApplicationReadyEvent.class)
    public void ensureSchema() {
        try {
            jdbcTemplate.execute(
                "CREATE TABLE IF NOT EXISTS annotation ("
                    + "id BIGSERIAL PRIMARY KEY,"
                    + "user_id BIGINT NOT NULL DEFAULT 1,"
                    + "paper_id BIGINT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,"
                    + "page INT NOT NULL CHECK (page >= 1),"
                    + "quote TEXT NOT NULL DEFAULT '',"
                    + "content TEXT NOT NULL DEFAULT '',"
                    + "color VARCHAR(16) NOT NULL DEFAULT 'yellow',"
                    + "bbox_x0 DOUBLE PRECISION CHECK (bbox_x0 BETWEEN 0 AND 1),"
                    + "bbox_y0 DOUBLE PRECISION CHECK (bbox_y0 BETWEEN 0 AND 1),"
                    + "bbox_x1 DOUBLE PRECISION CHECK (bbox_x1 BETWEEN 0 AND 1),"
                    + "bbox_y1 DOUBLE PRECISION CHECK (bbox_y1 BETWEEN 0 AND 1),"
                    + "rects JSONB,"
                    + "created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
                    + "updated_at TIMESTAMPTZ NOT NULL DEFAULT now()"
                    + ")");

            jdbcTemplate.execute("ALTER TABLE annotation ADD COLUMN IF NOT EXISTS quote TEXT NOT NULL DEFAULT ''");
            jdbcTemplate.execute("ALTER TABLE annotation ADD COLUMN IF NOT EXISTS rects JSONB");
            jdbcTemplate.execute(
                "CREATE INDEX IF NOT EXISTS idx_annotation_user_paper_page ON annotation (user_id, paper_id, page)");

            jdbcTemplate.execute(
                "CREATE TABLE IF NOT EXISTS bookmark ("
                    + "id BIGSERIAL PRIMARY KEY,"
                    + "user_id BIGINT NOT NULL DEFAULT 1 REFERENCES users(id) ON DELETE CASCADE,"
                    + "paper_id BIGINT NOT NULL REFERENCES papers(id) ON DELETE CASCADE,"
                    + "page INT NOT NULL CHECK (page >= 1),"
                    + "scroll_ratio DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (scroll_ratio BETWEEN 0 AND 1),"
                    + "title TEXT NOT NULL,"
                    + "style VARCHAR(32) NOT NULL DEFAULT 'ribbon' "
                    + "CHECK (style IN ('ribbon', 'star', 'flag', 'pin', 'tag')),"
                    + "created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
                    + "updated_at TIMESTAMPTZ NOT NULL DEFAULT now()"
                    + ")");

            jdbcTemplate.execute(
                "CREATE INDEX IF NOT EXISTS idx_bookmark_user_paper_page "
                    + "ON bookmark (user_id, paper_id, page, scroll_ratio)");

            log.info("[SCHEMA] bookmark / annotation tables ensured");
        } catch (Exception e) {
            log.warn("[SCHEMA] 书签/批注表自动迁移跳过（数据库未就绪或非 PostgreSQL）：{}", e.getMessage());
        }
    }
}
