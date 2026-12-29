package com.papermind.backend.service;

import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class BookmarkServiceTest {

    private JdbcTemplate jdbc;
    private BookmarkService service;

    @BeforeEach
    void setUp() {
        jdbc = mock(JdbcTemplate.class);
        service = new BookmarkService(jdbc);
    }

    @Test
    void createUsesDefaultTitleAndClampsRatio() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(10L), eq(1L)))
            .thenReturn(1);
        when(jdbc.queryForObject(contains("INSERT INTO bookmark"), eq(Long.class),
            eq(1L), eq(10L), eq(3), eq(1.0), eq("第 3 页"), eq("star")))
            .thenReturn(99L);
        when(jdbc.queryForMap(contains("FROM bookmark"), eq(99L), eq(1L), eq(10L)))
            .thenReturn(Map.of(
                "id", 99L,
                "paperId", 10L,
                "page", 3,
                "scrollRatio", 1.0,
                "title", "第 3 页",
                "style", "star"
            ));

        Map<String, Object> created = service.create(1L, 10L, 3, 1.8, "   ", "STAR");
        assertEquals(99L, created.get("id"));
        assertEquals("第 3 页", created.get("title"));
        assertEquals("star", created.get("style"));
    }

    @Test
    void rejectsInvalidStyle() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(10L), eq(1L)))
            .thenReturn(1);

        BizException ex = assertThrows(BizException.class,
            () -> service.create(1L, 10L, 2, 0.2, "方法", "neon"));
        assertEquals(ErrorCode.INVALID_PARAM, ex.getErrorCode());
    }

    @Test
    void rejectsForeignPaperWithNotFound() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(10L), eq(2L)))
            .thenReturn(0);

        BizException ex = assertThrows(BizException.class, () -> service.list(2L, 10L));
        assertEquals(ErrorCode.PAPER_NOT_FOUND, ex.getErrorCode());
    }

    @Test
    void deleteThrowsNotFoundWhenNothingDeleted() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(10L), eq(1L)))
            .thenReturn(1);
        when(jdbc.update(contains("DELETE FROM bookmark"), eq(77L), eq(1L), eq(10L)))
            .thenReturn(0);

        BizException ex = assertThrows(BizException.class, () -> service.delete(1L, 10L, 77L));
        assertEquals(ErrorCode.BOOKMARK_NOT_FOUND, ex.getErrorCode());
    }

    @Test
    void listOrdersByPageAndRatio() {
        when(jdbc.queryForObject(contains("FROM papers"), eq(Integer.class), eq(10L), eq(1L)))
            .thenReturn(1);
        when(jdbc.queryForList(anyString(), eq(1L), eq(10L)))
            .thenReturn(List.of(Map.of("id", 1L, "page", 2, "title", "摘要", "style", "ribbon")));

        List<Map<String, Object>> items = service.list(1L, 10L);
        assertEquals(1, items.size());
        verify(jdbc).queryForList(contains("ORDER BY page ASC, scroll_ratio ASC"), eq(1L), eq(10L));
    }
}
