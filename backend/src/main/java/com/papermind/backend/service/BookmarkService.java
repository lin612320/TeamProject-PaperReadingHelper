package com.papermind.backend.service;

import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * 论文书签业务服务：支持按文献增删改查、样式选择、自定义命名与页内偏移定位。
 * 多用户隔离与全项目一致：访问他人文献或书签返回 2001 + 404。
 */
@Service
public class BookmarkService {

    public static final int MAX_TITLE_LENGTH = 60;
    public static final Set<String> ALLOWED_STYLES = Set.of("ribbon", "star", "flag", "pin", "tag");

    private static final String SELECT_COLUMNS =
        "SELECT id, paper_id AS \"paperId\", page, scroll_ratio AS \"scrollRatio\", "
            + "title, style, "
            + "to_char(created_at AT TIME ZONE 'Asia/Shanghai', 'YYYY-MM-DD\"T\"HH24:MI:SS') AS \"createdAt\", "
            + "to_char(updated_at AT TIME ZONE 'Asia/Shanghai', 'YYYY-MM-DD\"T\"HH24:MI:SS') AS \"updatedAt\" "
            + "FROM bookmark ";

    private final JdbcTemplate jdbc;

    public BookmarkService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public List<Map<String, Object>> list(long userId, long paperId) {
        requireOwnedPaper(userId, paperId);
        return jdbc.queryForList(
            SELECT_COLUMNS
                + "WHERE user_id = ? AND paper_id = ? "
                + "ORDER BY page ASC, scroll_ratio ASC, id ASC",
            userId, paperId);
    }

    public Map<String, Object> create(long userId, long paperId, Integer page,
                                      Double scrollRatio, String title, String style) {
        requireOwnedPaper(userId, paperId);
        if (page == null || page < 1) {
            throw new BizException(ErrorCode.INVALID_PARAM, "页码必须为正整数");
        }
        double safeRatio = normalizeRatio(scrollRatio);
        String safeTitle = normalizeTitle(title, page);
        String safeStyle = normalizeStyle(style);

        Long id = jdbc.queryForObject(
            "INSERT INTO bookmark (user_id, paper_id, page, scroll_ratio, title, style) "
                + "VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
            Long.class, userId, paperId, page, safeRatio, safeTitle, safeStyle);

        return requireOwnedBookmark(userId, paperId, id);
    }

    public Map<String, Object> update(long userId, long paperId, long bookmarkId,
                                      String title, String style) {
        requireOwnedPaper(userId, paperId);
        Map<String, Object> existing = requireOwnedBookmark(userId, paperId, bookmarkId);

        int existingPage = ((Number) existing.get("page")).intValue();
        String nextTitle = title == null
            ? String.valueOf(existing.get("title"))
            : normalizeTitle(title, existingPage);
        String nextStyle = style == null
            ? String.valueOf(existing.get("style"))
            : normalizeStyle(style);

        jdbc.update(
            "UPDATE bookmark SET title = ?, style = ?, updated_at = now() "
                + "WHERE id = ? AND user_id = ? AND paper_id = ?",
            nextTitle, nextStyle, bookmarkId, userId, paperId);

        return requireOwnedBookmark(userId, paperId, bookmarkId);
    }

    public void delete(long userId, long paperId, long bookmarkId) {
        requireOwnedPaper(userId, paperId);
        int affected = jdbc.update(
            "DELETE FROM bookmark WHERE id = ? AND user_id = ? AND paper_id = ?",
            bookmarkId, userId, paperId);
        if (affected == 0) {
            throw new BizException(ErrorCode.BOOKMARK_NOT_FOUND);
        }
    }

    private void requireOwnedPaper(long userId, long paperId) {
        Integer count = jdbc.queryForObject(
            "SELECT count(*) FROM papers WHERE id = ? AND user_id = ?",
            Integer.class, paperId, userId);
        if (count == null || count == 0) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }
    }

    private Map<String, Object> requireOwnedBookmark(long userId, long paperId, long bookmarkId) {
        try {
            return jdbc.queryForMap(
                SELECT_COLUMNS + "WHERE id = ? AND user_id = ? AND paper_id = ?",
                bookmarkId, userId, paperId);
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.BOOKMARK_NOT_FOUND);
        }
    }

    private double normalizeRatio(Double ratio) {
        if (ratio == null || !Double.isFinite(ratio)) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, ratio));
    }

    private String normalizeTitle(String title, int page) {
        String trimmed = title == null ? "" : title.trim();
        if (trimmed.isEmpty()) {
            return "第 " + page + " 页";
        }
        if (trimmed.length() > MAX_TITLE_LENGTH) {
            throw new BizException(ErrorCode.INVALID_PARAM, "书签名称不能超过 " + MAX_TITLE_LENGTH + " 字");
        }
        return trimmed;
    }

    private String normalizeStyle(String style) {
        if (style == null || style.isBlank()) {
            return "ribbon";
        }
        String normalized = style.trim().toLowerCase();
        if (!ALLOWED_STYLES.contains(normalized)) {
            throw new BizException(ErrorCode.INVALID_PARAM, "不支持的书签样式");
        }
        return normalized;
    }
}
