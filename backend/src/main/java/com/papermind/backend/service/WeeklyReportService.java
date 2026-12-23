package com.papermind.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.Date;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.temporal.TemporalAdjusters;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 学习周报（#154）：生成与查询。
 *
 * 一周 = Asia/Shanghai 下的自然周（周一 00:00 至周日 23:59:59）。
 * 生成时机按契约 1.4.0：定时（每周日 22:00 生成上一周）+ 读取时惰性幂等补生成。
 * 幂等靠 weekly_report 的 UNIQUE (user_id, week_start)，重复生成不会产生第二份。
 * compare 不落库：读取详情时用上一周那一行实时算，避免上周报告未生成时 compare 恒为空。
 * 本周（进行中）只做实时计算（#198 临时单 / 契约 1.4.7）：current(userId) 只读、不落库，
 * weekly_report 不产生本周行；落库报告仍只覆盖已结束的自然周。
 */
@Service
public class WeeklyReportService {

    private static final Logger log = LoggerFactory.getLogger(WeeklyReportService.class);

    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");
    /** 单篇当周累计停留达到该值才算“读过” */
    private static final long READ_THRESHOLD_MS = 60_000L;
    private static final int KEYWORD_LIMIT = 10;
    /** 列表接口惰性补生成的回看周数 */
    private static final int BACKFILL_WEEKS = 12;

    private static final Pattern ASCII_WORD = Pattern.compile("[A-Za-z][A-Za-z0-9+.#_-]{1,}");
    private static final Pattern CJK_RUN = Pattern.compile("[\\u4e00-\\u9fa5]{2,}");
    private static final Set<String> STOP_WORDS = Set.of(
        "the", "and", "for", "are", "was", "were", "with", "this", "that", "from",
        "what", "how", "why", "does", "did", "can", "could", "should", "would",
        "you", "your", "its", "it", "is", "be", "not", "but", "has", "have",
        "which", "when", "where", "who", "whom", "about", "into", "than", "then",
        "there", "their", "them", "they", "will", "may", "might", "must", "any",
        "all", "some", "more", "most", "such", "only", "also", "we");

    private final JdbcTemplate jdbc;
    private final ObjectMapper mapper;

    public WeeklyReportService(JdbcTemplate jdbc, ObjectMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    /** 定时任务入口：每周日 22:00 生成所有用户的上一周周报 */
    @Scheduled(cron = "0 0 22 * * SUN", zone = "Asia/Shanghai")
    public void scheduledGenerateLastWeek() {
        LocalDate weekStart = lastCompletedWeekStart();
        try {
            generateForAllUsers(weekStart);
        } catch (Exception e) {
            log.warn("周报定时生成失败 weekStart={}", weekStart, e);
        }
    }

    public LocalDate currentWeekStart() {
        return LocalDate.now(ZONE).with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY));
    }

    public LocalDate lastCompletedWeekStart() {
        return currentWeekStart().minusWeeks(1);
    }

    public void generateForAllUsers(LocalDate weekStart) {
        List<Long> userIds = jdbc.queryForList("SELECT id FROM users", Long.class);
        int created = 0;
        for (Long userId : userIds) {
            try {
                if (ensureWeekReport(userId, weekStart)) {
                    created++;
                }
            } catch (Exception e) {
                log.warn("周报生成失败 userId={} weekStart={}", userId, weekStart, e);
            }
        }
        log.info("周报批量生成完成 weekStart={} users={} created={}", weekStart, userIds.size(), created);
    }

    /** 列表接口的惰性补生成：始终确保上一周存在，近 12 周有阅读记录但缺报告的也补上 */
    public void ensureRecentReports(long userId) {
        LocalDate lastWeek = lastCompletedWeekStart();
        try {
            ensureWeekReport(userId, lastWeek);
        } catch (Exception e) {
            log.warn("补生成上周周报失败 userId={} weekStart={}", userId, lastWeek, e);
        }
        LocalDate oldest = lastWeek.minusWeeks(BACKFILL_WEEKS - 1L);
        List<LocalDate> activeWeeks = jdbc.query(
            "SELECT DISTINCT date_trunc('week', (occurred_at AT TIME ZONE 'Asia/Shanghai'))::date AS week_start " +
                "FROM reading_event WHERE user_id = ? AND occurred_at >= ? " +
                "GROUP BY week_start ORDER BY week_start DESC",
            (rs, n) -> rs.getObject("week_start", LocalDate.class),
            userId, startOfDay(oldest));
        for (LocalDate weekStart : activeWeeks) {
            if (weekStart.isAfter(lastWeek)) {
                continue;
            }
            try {
                ensureWeekReport(userId, weekStart);
            } catch (Exception e) {
                log.warn("补生成历史周报失败 userId={} weekStart={}", userId, weekStart, e);
            }
        }
    }

    /** 生成一份周报；已存在则直接返回 false（幂等） */
    public boolean ensureWeekReport(long userId, LocalDate weekStart) {
        Integer exists = jdbc.queryForObject(
            "SELECT COUNT(*) FROM weekly_report WHERE user_id = ? AND week_start = ?",
            Integer.class, userId, Date.valueOf(weekStart));
        if (exists != null && exists > 0) {
            return false;
        }
        Map<String, Object> stats = computeStats(userId, weekStart);
        boolean empty = isEmptyStats(stats);
        String summary = empty ? "本周没有学习记录" : buildSummary(stats);
        try {
            int inserted = jdbc.update(
                "INSERT INTO weekly_report (user_id, week_start, stats, summary, empty) " +
                    "VALUES (?, ?, ?::jsonb, ?, ?) ON CONFLICT (user_id, week_start) DO NOTHING",
                userId, Date.valueOf(weekStart), mapper.writeValueAsString(stats), summary, empty);
            return inserted > 0;
        } catch (Exception e) {
            log.warn("周报落库失败 userId={} weekStart={}", userId, weekStart, e);
            return false;
        }
    }

    private Map<String, Object> computeStats(long userId, LocalDate weekStart) {
        Timestamp start = startOfDay(weekStart);
        Timestamp end = startOfDay(weekStart.plusWeeks(1));

        Map<String, Object> row = jdbc.queryForMap(
            "SELECT COUNT(DISTINCT (paper_id, page)) AS pages, " +
                "       COALESCE(SUM(duration_ms), 0) AS duration_ms " +
                "FROM reading_event WHERE user_id = ? AND occurred_at >= ? AND occurred_at < ?",
            userId, start, end);
        long pages = ((Number) row.get("pages")).longValue();
        long durationMs = ((Number) row.get("duration_ms")).longValue();

        Long papers = jdbc.queryForObject(
            "SELECT COUNT(*) FROM (SELECT paper_id FROM reading_event " +
                "WHERE user_id = ? AND occurred_at >= ? AND occurred_at < ? " +
                "GROUP BY paper_id HAVING SUM(duration_ms) >= ?) t",
            Long.class, userId, start, end, READ_THRESHOLD_MS);

        Long qaCount = jdbc.queryForObject(
            "SELECT COUNT(*) FROM qa_record WHERE user_id = ? AND created_at >= ? AND created_at < ?",
            Long.class, userId, start, end);

        Long explainCount = jdbc.queryForObject(
            "SELECT COUNT(*) FROM explain_record WHERE user_id = ? AND created_at >= ? AND created_at < ?",
            Long.class, userId, start, end);

        List<String> questions = jdbc.queryForList(
            "SELECT question FROM qa_record WHERE user_id = ? AND created_at >= ? AND created_at < ?",
            String.class, userId, start, end);

        Map<String, Object> stats = new LinkedHashMap<>();
        stats.put("papers", papers == null ? 0L : papers);
        stats.put("pages", pages);
        stats.put("durationMs", durationMs);
        stats.put("qaCount", qaCount == null ? 0L : qaCount);
        stats.put("explainCount", explainCount == null ? 0L : explainCount);
        stats.put("keywords", extractKeywords(questions));
        return stats;
    }

    public List<Map<String, Object>> list(long userId, int limit) {
        ensureRecentReports(userId);
        return jdbc.query(
            "SELECT id, week_start, stats, summary, empty, created_at FROM weekly_report " +
                "WHERE user_id = ? ORDER BY week_start DESC LIMIT ?",
            (rs, n) -> summaryItem(rs), userId, limit);
    }

    public Map<String, Object> detail(long userId, long id) {
        List<Map<String, Object>> rows = jdbc.query(
            "SELECT id, week_start, stats, summary, empty, created_at FROM weekly_report " +
                "WHERE id = ? AND user_id = ?",
            (rs, n) -> {
                Map<String, Object> item = summaryItem(rs);
                item.put("weekStart", rs.getObject("week_start", LocalDate.class).toString());
                return item;
            }, id, userId);
        if (rows.isEmpty()) {
            throw new BizException(ErrorCode.WEEKLY_NOT_FOUND);
        }
        Map<String, Object> data = rows.get(0);
        LocalDate weekStart = LocalDate.parse((String) data.get("weekStart"));
        data.put("compare", compareWithPrevious(userId, weekStart, asStats(data.get("stats"))));
        return data;
    }

    /**
     * 本周（进行中）实时周报：与落库报告同一套统计口径，但**不落库、不写 weekly_report、不产生本周行**。
     * 只读：不调用 ensureRecentReports（那会补生成上周/历史周）。
     * compare 沿用详情口径（与上一周同指标比较），上周报告行尚未落库时按上周实时统计兜底（同样只读），
     * 上周确实无数据时为 null。
     */
    public Map<String, Object> current(long userId) {
        LocalDate weekStart = currentWeekStart();
        Map<String, Object> stats = computeStats(userId, weekStart);
        boolean empty = isEmptyStats(stats);
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("weekStart", weekStart.toString());
        data.put("ongoing", true);
        data.put("stats", stats);
        data.put("empty", empty);
        data.put("summary", empty ? "本周没有学习记录" : buildSummary(stats));
        data.put("compare", compareForCurrent(userId, weekStart, stats));
        return data;
    }

    /** 落库报告与本周实时报告共用的「零记录」判定 */
    private boolean isEmptyStats(Map<String, Object> stats) {
        return num(stats, "papers") == 0 && num(stats, "pages") == 0
            && num(stats, "durationMs") == 0 && num(stats, "qaCount") == 0
            && num(stats, "explainCount") == 0;
    }

    private Map<String, Object> summaryItem(ResultSet rs) throws SQLException {
        Map<String, Object> item = new LinkedHashMap<>();
        item.put("id", rs.getLong("id"));
        item.put("weekStart", rs.getObject("week_start", LocalDate.class).toString());
        item.put("createdAt", rs.getTimestamp("created_at").toInstant().toString());
        item.put("empty", rs.getBoolean("empty"));
        item.put("summary", rs.getString("summary"));
        item.put("stats", readStats(rs.getString("stats")));
        return item;
    }

    private Map<String, Object> compareWithPrevious(long userId, LocalDate weekStart,
                                                    Map<String, Object> stats) {
        List<Map<String, Object>> prev = jdbc.query(
            "SELECT stats, empty FROM weekly_report WHERE user_id = ? AND week_start = ?",
            (rs, n) -> {
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("empty", rs.getBoolean("empty"));
                row.put("stats", readStats(rs.getString("stats")));
                return row;
            }, userId, Date.valueOf(weekStart.minusWeeks(1)));
        if (prev.isEmpty() || Boolean.TRUE.equals(prev.get(0).get("empty"))) {
            return null;
        }
        return compareStats(asStats(prev.get(0).get("stats")), stats);
    }

    /** 本周实时接口的 compare：优先读上周已落库行；尚未落库时按上周实时统计兜底（只读、不写库） */
    private Map<String, Object> compareForCurrent(long userId, LocalDate weekStart,
                                                  Map<String, Object> stats) {
        Map<String, Object> compare = compareWithPrevious(userId, weekStart, stats);
        if (compare != null) {
            return compare;
        }
        Map<String, Object> prevStats = computeStats(userId, weekStart.minusWeeks(1));
        return isEmptyStats(prevStats) ? null : compareStats(prevStats, stats);
    }

    private Map<String, Object> compareStats(Map<String, Object> prevStats, Map<String, Object> stats) {
        Map<String, Object> compare = new LinkedHashMap<>();
        for (String key : List.of("papers", "pages", "durationMs")) {
            double before = num(prevStats, key);
            double now = num(stats, key);
            if (before > 0) {
                double pct = (now - before) / before * 100.0;
                compare.put(key, BigDecimal.valueOf(pct).setScale(1, RoundingMode.HALF_UP).doubleValue());
            }
        }
        return compare.isEmpty() ? null : compare;
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> asStats(Object value) {
        return value instanceof Map ? (Map<String, Object>) value : Map.of();
    }

    private Map<String, Object> readStats(String json) {
        if (json == null || json.isBlank()) {
            return Map.of();
        }
        try {
            return mapper.readValue(json, new TypeReference<Map<String, Object>>() { });
        } catch (Exception e) {
            log.warn("周报 stats 解析失败", e);
            return Map.of();
        }
    }

    private double num(Map<String, Object> stats, String key) {
        Object value = stats.get(key);
        return value instanceof Number ? ((Number) value).doubleValue() : 0D;
    }

    private String buildSummary(Map<String, Object> stats) {
        return String.format("本周阅读 %d 篇论文、%d 页，累计停留 %s，问答 %d 次",
            (long) num(stats, "papers"), (long) num(stats, "pages"),
            formatDuration((long) num(stats, "durationMs")), (long) num(stats, "qaCount"));
    }

    private String formatDuration(long durationMs) {
        long minutes = Math.round(durationMs / 60_000.0);
        if (minutes < 60) {
            return minutes + " 分钟";
        }
        return BigDecimal.valueOf(minutes / 60.0).setScale(1, RoundingMode.HALF_UP) + " 小时";
    }

    /**
     * 无中文分词依赖的近似关键词：英文词（≥2 字符）+ 中文二元组，去停用词与单字，取 Top 10。
     */
    private List<String> extractKeywords(List<String> questions) {
        Map<String, Integer> freq = new HashMap<>();
        for (String question : questions) {
            if (question == null) {
                continue;
            }
            Matcher english = ASCII_WORD.matcher(question);
            while (english.find()) {
                addWord(freq, english.group().toLowerCase(Locale.ROOT));
            }
            Matcher chinese = CJK_RUN.matcher(question);
            while (chinese.find()) {
                String run = chinese.group();
                for (int i = 0; i + 2 <= run.length(); i++) {
                    addWord(freq, run.substring(i, i + 2));
                }
            }
        }
        return freq.entrySet().stream()
            .filter(e -> !STOP_WORDS.contains(e.getKey()))
            .sorted((a, b) -> b.getValue().equals(a.getValue())
                ? a.getKey().compareTo(b.getKey()) : b.getValue() - a.getValue())
            .limit(KEYWORD_LIMIT)
            .map(Map.Entry::getKey)
            .toList();
    }

    private void addWord(Map<String, Integer> freq, String word) {
        if (word.length() < 2) {
            return;
        }
        freq.merge(word, 1, Integer::sum);
    }

    private Timestamp startOfDay(LocalDate date) {
        return Timestamp.from(date.atStartOfDay(ZONE).toInstant());
    }
}
