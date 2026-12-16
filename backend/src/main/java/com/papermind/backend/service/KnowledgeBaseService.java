package com.papermind.backend.service;

import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 知识库（#113）。只做骨架：建/改名/删/列，不做 @ 与跨文献问答。
 *
 * 口径约定：papers.kb_id 为空表示「尚未归类」，按迁移脚本 migrate-rc-1.4.0.sql
 * 第 12 行的约定，这类文献归属该用户的「未分类」库，因此统计与筛选都要把
 * kb_id IS NULL 一起算进默认库。
 */
@Service
public class KnowledgeBaseService {

    public static final String DEFAULT_NAME = "未分类";
    private static final int MAX_NAME_LENGTH = 32;

    private final JdbcTemplate jdbc;

    public KnowledgeBaseService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    /**
     * 保证该用户有「未分类」库，返回其 id。
     * 惰性创建：注册接口不动，第一次访问 /kb 或写入时自动建出来。
     * 这样即使老用户（迁移前注册）也不会缺库。
     */
    public long ensureDefault(long userId) {
        List<Long> ids = jdbc.queryForList(
            "SELECT id FROM knowledge_base WHERE user_id = ? AND is_default = TRUE LIMIT 1",
            Long.class, userId);
        if (!ids.isEmpty()) {
            return ids.get(0);
        }
        try {
            return jdbc.queryForObject(
                "INSERT INTO knowledge_base (user_id, name, is_default) VALUES (?, ?, TRUE) RETURNING id",
                Long.class, userId, DEFAULT_NAME);
        } catch (DuplicateKeyException e) {
            return jdbc.queryForObject(
                "SELECT id FROM knowledge_base WHERE user_id = ? AND name = ?",
                Long.class, userId, DEFAULT_NAME);
        }
    }

    public List<Map<String, Object>> list(long userId) {
        ensureDefault(userId);
        return jdbc.queryForList(
            "SELECT kb.id AS \"id\", kb.name AS \"name\", kb.is_default AS \"isDefault\", "
                + "count(p.id) AS \"paperCount\" "
                + "FROM knowledge_base kb "
                + "LEFT JOIN papers p ON p.user_id = kb.user_id "
                + "  AND (p.kb_id = kb.id OR (kb.is_default = TRUE AND p.kb_id IS NULL)) "
                + "WHERE kb.user_id = ? "
                + "GROUP BY kb.id, kb.name, kb.is_default "
                + "ORDER BY kb.is_default DESC, kb.id ASC", userId);
    }

    public Map<String, Object> create(long userId, String name) {
        String n = normalizeName(name);
        ensureDefault(userId);
        try {
            Long id = jdbc.queryForObject(
                "INSERT INTO knowledge_base (user_id, name) VALUES (?, ?) RETURNING id",
                Long.class, userId, n);
            Map<String, Object> created = new HashMap<>(require(userId, id));
            created.put("paperCount", 0);
            return created;
        } catch (DuplicateKeyException e) {
            throw new BizException(ErrorCode.INVALID_PARAM, "已存在同名知识库");
        }
    }

    public void rename(long userId, long kbId, String name) {
        String n = normalizeName(name);
        Map<String, Object> kb = require(userId, kbId);
        if (Boolean.TRUE.equals(kb.get("isDefault"))) {
            throw new BizException(ErrorCode.INVALID_PARAM, "「未分类」不可改名");
        }
        try {
            jdbc.update("UPDATE knowledge_base SET name = ? WHERE id = ? AND user_id = ?",
                n, kbId, userId);
        } catch (DuplicateKeyException e) {
            throw new BizException(ErrorCode.INVALID_PARAM, "已存在同名知识库");
        }
    }

    /**
     * 删除知识库（契约 1.4.1 / #157 R2 口径）：
     * 非「未分类」的库都可以删（空库、非空库均可）；库内文献先移入「未分类」
     * （kb_id 置 NULL，与历史数据同口径），再删库记录。
     *
     * 两步必须在同一事务内，避免出现「库已删、文献还指向旧 kb_id」。
     * 不删文献、不清 chunks / 记录表。越权或不存在 → KB_NOT_FOUND（2001 + 404）。
     */
    @Transactional
    public void delete(long userId, long kbId) {
        Map<String, Object> kb = require(userId, kbId);
        if (Boolean.TRUE.equals(kb.get("isDefault"))) {
            throw new BizException(ErrorCode.INVALID_PARAM, "「未分类」不可删除");
        }
        jdbc.update("UPDATE papers SET kb_id = NULL WHERE kb_id = ? AND user_id = ?", kbId, userId);
        jdbc.update("DELETE FROM knowledge_base WHERE id = ? AND user_id = ?", kbId, userId);
    }

    /** 写入时解析目标库：不传 → 未分类；传了就必须属于本人，否则 2001 */
    public long resolveForWrite(long userId, Long kbId) {
        if (kbId == null) {
            return ensureDefault(userId);
        }
        require(userId, kbId);
        return kbId;
    }

    /** 该库是否为当前用户的「未分类」（历史数据 kb_id 为空时归此库） */
    public boolean isDefault(long userId, long kbId) {
        Integer c = jdbc.queryForObject(
            "SELECT count(*) FROM knowledge_base WHERE id = ? AND user_id = ? AND is_default = TRUE",
            Integer.class, kbId, userId);
        return c != null && c > 0;
    }

    private Map<String, Object> require(long userId, long kbId) {
        try {
            return jdbc.queryForMap(
                "SELECT id, name, is_default AS \"isDefault\" "
                    + "FROM knowledge_base WHERE id = ? AND user_id = ?", kbId, userId);
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.KB_NOT_FOUND);
        }
    }

    private String normalizeName(String name) {
        String n = name == null ? "" : name.trim();
        if (n.isEmpty() || n.length() > MAX_NAME_LENGTH) {
            throw new BizException(ErrorCode.INVALID_PARAM, "库名需 1-" + MAX_NAME_LENGTH + " 字");
        }
        return n;
    }
}
