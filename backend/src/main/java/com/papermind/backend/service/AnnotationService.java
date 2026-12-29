package com.papermind.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * 论文划词批注业务服务：保存原句、高亮颜色、批注正文及归一化高亮坐标（bbox + 多行 rects）。
 * 多用户隔离与全项目一致：访问他人文献或批注返回 2001 + 404。
 */
@Service
public class AnnotationService {

    public static final int MAX_QUOTE_LENGTH = 4000;
    public static final int MAX_CONTENT_LENGTH = 4000;
    public static final Set<String> ALLOWED_COLORS = Set.of("yellow", "green", "blue", "pink", "purple");

    private static final String SELECT_COLUMNS =
        "SELECT id, paper_id AS \"paperId\", page, quote, content, color, "
            + "bbox_x0 AS \"bboxX0\", bbox_y0 AS \"bboxY0\", "
            + "bbox_x1 AS \"bboxX1\", bbox_y1 AS \"bboxY1\", "
            + "rects::text AS \"rectsJson\", "
            + "to_char(created_at AT TIME ZONE 'Asia/Shanghai', 'YYYY-MM-DD\"T\"HH24:MI:SS') AS \"createdAt\", "
            + "to_char(updated_at AT TIME ZONE 'Asia/Shanghai', 'YYYY-MM-DD\"T\"HH24:MI:SS') AS \"updatedAt\" "
            + "FROM annotation ";

    private final JdbcTemplate jdbc;
    private final ObjectMapper mapper;

    public AnnotationService(JdbcTemplate jdbc, ObjectMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    public List<Map<String, Object>> list(long userId, long paperId) {
        requireOwnedPaper(userId, paperId);
        List<Map<String, Object>> rows = jdbc.queryForList(
            SELECT_COLUMNS
                + "WHERE user_id = ? AND paper_id = ? "
                + "ORDER BY page ASC, COALESCE(bbox_y0, 0) ASC, id ASC",
            userId, paperId);
        List<Map<String, Object>> result = new ArrayList<>(rows.size());
        for (Map<String, Object> row : rows) {
            result.add(formatRow(row));
        }
        return result;
    }

    public Map<String, Object> create(long userId, long paperId, Integer page, String quote,
                                      String content, String color,
                                      Double bboxX0, Double bboxY0, Double bboxX1, Double bboxY1,
                                      List<Map<String, Object>> rawRects) {
        requireOwnedPaper(userId, paperId);
        if (page == null || page < 1) {
            throw new BizException(ErrorCode.INVALID_PARAM, "页码必须为正整数");
        }
        String safeQuote = normalizeQuote(quote);
        String safeContent = normalizeContent(content);
        String safeColor = normalizeColor(color);
        List<Map<String, Double>> normalizedRects = normalizeRects(rawRects);

        Double x0 = clampCoord(bboxX0);
        Double y0 = clampCoord(bboxY0);
        Double x1 = clampCoord(bboxX1);
        Double y1 = clampCoord(bboxY1);

        if ((x0 == null || y0 == null || x1 == null || y1 == null) && !normalizedRects.isEmpty()) {
            double minX = 1.0;
            double minY = 1.0;
            double maxX = 0.0;
            double maxY = 0.0;
            for (Map<String, Double> r : normalizedRects) {
                minX = Math.min(minX, r.get("x0"));
                minY = Math.min(minY, r.get("y0"));
                maxX = Math.max(maxX, r.get("x1"));
                maxY = Math.max(maxY, r.get("y1"));
            }
            x0 = minX;
            y0 = minY;
            x1 = maxX;
            y1 = maxY;
        }
        if (x0 != null && x1 != null && x0 > x1) {
            double tmp = x0;
            x0 = x1;
            x1 = tmp;
        }
        if (y0 != null && y1 != null && y0 > y1) {
            double tmp = y0;
            y0 = y1;
            y1 = tmp;
        }

        String rectsJson = serializeRects(normalizedRects);

        Long id = jdbc.queryForObject(
            "INSERT INTO annotation (user_id, paper_id, page, quote, content, color, "
                + "bbox_x0, bbox_y0, bbox_x1, bbox_y1, rects) "
                + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb) RETURNING id",
            Long.class,
            userId, paperId, page, safeQuote, safeContent, safeColor,
            x0, y0, x1, y1, rectsJson);

        return requireOwnedAnnotation(userId, paperId, id);
    }

    public Map<String, Object> update(long userId, long paperId, long annotationId,
                                      String content, String color) {
        requireOwnedPaper(userId, paperId);
        Map<String, Object> existing = requireOwnedAnnotation(userId, paperId, annotationId);

        String nextContent = content == null
            ? String.valueOf(existing.get("content"))
            : normalizeContent(content);
        String nextColor = color == null
            ? String.valueOf(existing.get("color"))
            : normalizeColor(color);

        jdbc.update(
            "UPDATE annotation SET content = ?, color = ?, updated_at = now() "
                + "WHERE id = ? AND user_id = ? AND paper_id = ?",
            nextContent, nextColor, annotationId, userId, paperId);

        return requireOwnedAnnotation(userId, paperId, annotationId);
    }

    public void delete(long userId, long paperId, long annotationId) {
        requireOwnedPaper(userId, paperId);
        int affected = jdbc.update(
            "DELETE FROM annotation WHERE id = ? AND user_id = ? AND paper_id = ?",
            annotationId, userId, paperId);
        if (affected == 0) {
            throw new BizException(ErrorCode.ANNOTATION_NOT_FOUND);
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

    private Map<String, Object> requireOwnedAnnotation(long userId, long paperId, long annotationId) {
        try {
            Map<String, Object> row = jdbc.queryForMap(
                SELECT_COLUMNS + "WHERE id = ? AND user_id = ? AND paper_id = ?",
                annotationId, userId, paperId);
            return formatRow(row);
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.ANNOTATION_NOT_FOUND);
        }
    }

    private Map<String, Object> formatRow(Map<String, Object> row) {
        Map<String, Object> item = new LinkedHashMap<>();
        item.put("id", row.get("id"));
        item.put("paperId", row.get("paperId"));
        item.put("page", row.get("page"));
        item.put("quote", row.get("quote") == null ? "" : row.get("quote"));
        item.put("content", row.get("content") == null ? "" : row.get("content"));
        item.put("color", row.get("color") == null ? "yellow" : row.get("color"));
        item.put("bboxX0", row.get("bboxX0"));
        item.put("bboxY0", row.get("bboxY0"));
        item.put("bboxX1", row.get("bboxX1"));
        item.put("bboxY1", row.get("bboxY1"));
        item.put("rects", parseRects(row.get("rectsJson")));
        item.put("createdAt", row.get("createdAt"));
        item.put("updatedAt", row.get("updatedAt"));
        return item;
    }

    private List<Map<String, Double>> parseRects(Object raw) {
        if (raw == null) {
            return List.of();
        }
        String text = String.valueOf(raw).trim();
        if (text.isEmpty() || "null".equals(text)) {
            return List.of();
        }
        try {
            return mapper.readValue(text, new TypeReference<List<Map<String, Double>>>() {});
        } catch (Exception e) {
            return List.of();
        }
    }

    private List<Map<String, Double>> normalizeRects(List<Map<String, Object>> rawRects) {
        if (rawRects == null || rawRects.isEmpty()) {
            return List.of();
        }
        List<Map<String, Double>> cleaned = new ArrayList<>();
        int limit = Math.min(rawRects.size(), 120);
        for (int i = 0; i < limit; i++) {
            Map<String, Object> r = rawRects.get(i);
            if (r == null) {
                continue;
            }
            Double x0 = clampCoord(toDouble(r.get("x0")));
            Double y0 = clampCoord(toDouble(r.get("y0")));
            Double x1 = clampCoord(toDouble(r.get("x1")));
            Double y1 = clampCoord(toDouble(r.get("y1")));
            if (x0 == null || y0 == null || x1 == null || y1 == null) {
                continue;
            }
            double left = Math.min(x0, x1);
            double right = Math.max(x0, x1);
            double top = Math.min(y0, y1);
            double bottom = Math.max(y0, y1);
            if (right - left < 0.001 || bottom - top < 0.001) {
                continue;
            }
            Map<String, Double> rect = new HashMap<>();
            rect.put("x0", left);
            rect.put("y0", top);
            rect.put("x1", right);
            rect.put("y1", bottom);
            cleaned.add(rect);
        }
        return cleaned;
    }

    private String serializeRects(List<Map<String, Double>> rects) {
        if (rects == null || rects.isEmpty()) {
            return "[]";
        }
        try {
            return mapper.writeValueAsString(rects);
        } catch (Exception e) {
            return "[]";
        }
    }

    private Double toDouble(Object v) {
        if (v == null) {
            return null;
        }
        if (v instanceof Number n) {
            return n.doubleValue();
        }
        try {
            return Double.parseDouble(String.valueOf(v).trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private Double clampCoord(Double v) {
        if (v == null || !Double.isFinite(v)) {
            return null;
        }
        return Math.max(0.0, Math.min(1.0, v));
    }

    private String normalizeQuote(String quote) {
        String trimmed = quote == null ? "" : quote.trim();
        if (trimmed.isEmpty()) {
            throw new BizException(ErrorCode.INVALID_PARAM, "请先选中要批注的原文");
        }
        if (trimmed.length() > MAX_QUOTE_LENGTH) {
            return trimmed.substring(0, MAX_QUOTE_LENGTH);
        }
        return trimmed;
    }

    private String normalizeContent(String content) {
        String trimmed = content == null ? "" : content.trim();
        if (trimmed.length() > MAX_CONTENT_LENGTH) {
            throw new BizException(ErrorCode.INVALID_PARAM, "批注内容不能超过 " + MAX_CONTENT_LENGTH + " 字");
        }
        return trimmed;
    }

    private String normalizeColor(String color) {
        if (color == null || color.isBlank()) {
            return "yellow";
        }
        String normalized = color.trim().toLowerCase();
        if (!ALLOWED_COLORS.contains(normalized)) {
            throw new BizException(ErrorCode.INVALID_PARAM, "不支持的高亮颜色");
        }
        return normalized;
    }
}
