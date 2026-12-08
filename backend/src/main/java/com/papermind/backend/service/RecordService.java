package com.papermind.backend.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/**
 * RC 1.4.0 三类使用记录埋点（#112）。
 * 所有写入都吞掉异常：埋点失败绝不能影响主流程。
 */
@Service
public class RecordService {

    /** 单页停留上限：超过按 5 分钟计，防挂机刷时长 */
    public static final long MAX_DURATION_MS = 300_000L;

    /** 低于此值视为噪声（用户只是滑过），不落库 */
    public static final long MIN_DURATION_MS = 1_000L;

    private static final Logger log = LoggerFactory.getLogger(RecordService.class);

    private final JdbcTemplate jdbc;
    private final ObjectMapper mapper;

    public RecordService(JdbcTemplate jdbc, ObjectMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    public void recordHeartbeat(long userId, long paperId, int page, long durationMs) {
        try {
            jdbc.update(
                "INSERT INTO reading_event (user_id, paper_id, page, duration_ms) VALUES (?, ?, ?, ?)",
                userId, paperId, page, durationMs);
        } catch (Exception e) {
            log.warn("心跳写入失败 userId={} paperId={} page={}", userId, paperId, page, e);
        }
    }

    public void recordQa(long userId, Long paperId, String question, String answer,
                         Object citations, Object keywords) {
        try {
            jdbc.update(
                "INSERT INTO qa_record (user_id, paper_id, question, answer, citations, keywords) "
                    + "VALUES (?, ?, ?, ?, ?::jsonb, ?::jsonb)",
                userId, paperId, question, answer, toJson(citations), toJson(keywords));
        } catch (Exception e) {
            log.warn("问答记录写入失败 userId={} paperId={}", userId, paperId, e);
        }
    }

    public void recordExplain(long userId, Long paperId, String text, String mode, String result) {
        try {
            jdbc.update(
                "INSERT INTO explain_record (user_id, paper_id, text, mode, result) VALUES (?, ?, ?, ?, ?)",
                userId, paperId, text, mode, result);
        } catch (Exception e) {
            log.warn("划词记录写入失败 userId={} paperId={}", userId, paperId, e);
        }
    }

    private String toJson(Object value) {
        if (value == null) {
            return null;
        }
        try {
            return mapper.writeValueAsString(value);
        } catch (Exception e) {
            log.warn("埋点 JSON 序列化失败 type={}", value.getClass().getSimpleName(), e);
            return null;
        }
    }
}
