package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import com.papermind.backend.common.UserContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.sql.Timestamp;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoUnit;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 学习统计（#154）：日历与单日明细。数据源 reading_event，只读。
 */
@RestController
@RequestMapping("/api/stats")
public class StatsController {

    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");
    private static final int MAX_SPAN_DAYS = 365;

    private final JdbcTemplate jdbc;

    public StatsController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @GetMapping("/calendar")
    public ApiResponse<Map<String, Object>> calendar(
        @RequestParam(value = "from", required = false) String fromRaw,
        @RequestParam(value = "to", required = false) String toRaw) {

        LocalDate to = toRaw == null ? LocalDate.now(ZONE) : parseDate(toRaw);
        LocalDate from = fromRaw == null ? to.minusDays(364) : parseDate(fromRaw);

        if (from.isAfter(to)) {
            throw new BizException(ErrorCode.INVALID_PARAM, "from 不能晚于 to");
        }
        if (ChronoUnit.DAYS.between(from, to) > MAX_SPAN_DAYS) {
            throw new BizException(ErrorCode.INVALID_PARAM, "跨度不能超过 366 天");
        }

        List<Map<String, Object>> items = jdbc.query(
            "SELECT (occurred_at AT TIME ZONE 'Asia/Shanghai')::date AS day, " +
                "       COUNT(DISTINCT (paper_id, page)) AS pages, " +
                "       COALESCE(SUM(duration_ms), 0) AS duration_ms " +
                "FROM reading_event " +
                "WHERE user_id = ? AND occurred_at >= ? AND occurred_at < ? " +
                "GROUP BY day ORDER BY day",
            (rs, n) -> {
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("date", rs.getObject("day", LocalDate.class).toString());
                item.put("pages", rs.getInt("pages"));
                item.put("durationMs", rs.getLong("duration_ms"));
                return item;
            },
            UserContext.currentUserId(), startOfDay(from), startOfDay(to.plusDays(1)));

        Map<String, Object> data = new LinkedHashMap<>();
        data.put("items", items);
        return ApiResponse.ok(data);
    }

    @GetMapping("/day")
    public ApiResponse<Map<String, Object>> day(
        @RequestParam(value = "date", required = false) String dateRaw) {

        if (dateRaw == null || dateRaw.trim().isEmpty()) {
            throw new BizException(ErrorCode.INVALID_PARAM, "date 必填");
        }
        LocalDate date = parseDate(dateRaw);

        List<Map<String, Object>> items = jdbc.query(
            "SELECT e.paper_id, p.title, " +
                "       COUNT(DISTINCT e.page) AS pages, " +
                "       SUM(e.duration_ms) AS duration_ms " +
                "FROM reading_event e " +
                "JOIN papers p ON p.id = e.paper_id " +
                "WHERE e.user_id = ? AND e.occurred_at >= ? AND e.occurred_at < ? " +
                "GROUP BY e.paper_id, p.title " +
                "ORDER BY duration_ms DESC, e.paper_id",
            (rs, n) -> {
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("paperId", rs.getLong("paper_id"));
                item.put("title", rs.getString("title"));
                item.put("pages", rs.getInt("pages"));
                item.put("durationMs", rs.getLong("duration_ms"));
                return item;
            },
            UserContext.currentUserId(), startOfDay(date), startOfDay(date.plusDays(1)));

        Map<String, Object> data = new LinkedHashMap<>();
        data.put("date", date.toString());
        data.put("items", items);
        return ApiResponse.ok(data);
    }

    private LocalDate parseDate(String raw) {
        try {
            return LocalDate.parse(raw.trim());
        } catch (DateTimeParseException e) {
            throw new BizException(ErrorCode.INVALID_PARAM, "日期格式应为 YYYY-MM-DD");
        }
    }

    private Timestamp startOfDay(LocalDate date) {
        return Timestamp.from(date.atStartOfDay(ZONE).toInstant());
    }
}
