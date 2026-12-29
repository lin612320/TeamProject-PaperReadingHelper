package com.papermind.backend.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class AnnotationServiceTest {

    private JdbcTemplate jdbc;
    private AnnotationService service;

    @BeforeEach
    void setUp() {
        jdbc = mock(JdbcTemplate.class);
        service = new AnnotationService(jdbc, new ObjectMapper());
    }

    @Test
    void createDerivesUnionBboxFromRectsAndParsesRects() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(5L), eq(1L)))
            .thenReturn(1);
        when(jdbc.queryForObject(contains("INSERT INTO annotation"), eq(Long.class),
            eq(1L), eq(5L), eq(2), eq("Attention is all you need"), eq("核心观点"), eq("blue"),
            eq(0.1), eq(0.2), eq(0.8), eq(0.35), anyString()))
            .thenReturn(42L);

        Map<String, Object> row = new HashMap<>();
        row.put("id", 42L);
        row.put("paperId", 5L);
        row.put("page", 2);
        row.put("quote", "Attention is all you need");
        row.put("content", "核心观点");
        row.put("color", "blue");
        row.put("bboxX0", 0.1);
        row.put("bboxY0", 0.2);
        row.put("bboxX1", 0.8);
        row.put("bboxY1", 0.35);
        row.put("rectsJson", "[{\"x0\":0.1,\"y0\":0.2,\"x1\":0.8,\"y1\":0.25},{\"x0\":0.1,\"y0\":0.3,\"x1\":0.5,\"y1\":0.35}]");
        row.put("createdAt", "2026-12-29T19:00:00");
        row.put("updatedAt", "2026-12-29T19:00:00");

        when(jdbc.queryForMap(contains("FROM annotation"), eq(42L), eq(1L), eq(5L)))
            .thenReturn(row);

        List<Map<String, Object>> rects = List.of(
            Map.of("x0", 0.1, "y0", 0.2, "x1", 0.8, "y1", 0.25),
            Map.of("x0", 0.1, "y0", 0.3, "x1", 0.5, "y1", 0.35)
        );
        Map<String, Object> created = service.create(
            1L, 5L, 2, "  Attention is all you need  ", "  核心观点 ", "BLUE",
            null, null, null, null, rects);

        assertEquals(42L, created.get("id"));
        assertEquals("blue", created.get("color"));
        assertEquals(2, ((List<?>) created.get("rects")).size());
    }

    @Test
    void rejectsBlankQuote() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(5L), eq(1L)))
            .thenReturn(1);

        BizException ex = assertThrows(BizException.class,
            () -> service.create(1L, 5L, 1, "   ", "批注", "yellow", null, null, null, null, List.of()));
        assertEquals(ErrorCode.INVALID_PARAM, ex.getErrorCode());
    }

    @Test
    void rejectsUnsupportedColor() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(5L), eq(1L)))
            .thenReturn(1);

        BizException ex = assertThrows(BizException.class,
            () -> service.create(1L, 5L, 1, "Some quote", "批注", "black", null, null, null, null, List.of()));
        assertEquals(ErrorCode.INVALID_PARAM, ex.getErrorCode());
    }

    @Test
    void deleteThrowsNotFoundWhenMissing() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(5L), eq(1L)))
            .thenReturn(1);
        when(jdbc.update(contains("DELETE FROM annotation"), eq(88L), eq(1L), eq(5L)))
            .thenReturn(0);

        BizException ex = assertThrows(BizException.class, () -> service.delete(1L, 5L, 88L));
        assertEquals(ErrorCode.ANNOTATION_NOT_FOUND, ex.getErrorCode());
    }
}
