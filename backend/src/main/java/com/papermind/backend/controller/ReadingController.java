package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import com.papermind.backend.common.UserContext;
import com.papermind.backend.service.RecordService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/**
 * 阅读心跳（#112）。一条记录 = 某论文某页的一次停留。
 */
@RestController
@RequestMapping("/api/reading")
public class ReadingController {

    private static final Logger log = LoggerFactory.getLogger(ReadingController.class);

    private final JdbcTemplate jdbc;
    private final RecordService recordService;

    public ReadingController(JdbcTemplate jdbc, RecordService recordService) {
        this.jdbc = jdbc;
        this.recordService = recordService;
    }

    @PostMapping("/heartbeat")
    public ApiResponse<Void> heartbeat(@RequestBody Map<String, Object> body) {
        long paperId = longOf(body.get("paperId"));
        int page = (int) longOf(body.get("page"));
        long durationMs = longOf(body.get("durationMs"));

        if (paperId <= 0) {
            throw new BizException(ErrorCode.INVALID_PARAM, "paperId 必须是正整数");
        }
        if (page < 1) {
            throw new BizException(ErrorCode.INVALID_PARAM, "page 从 1 开始");
        }
        if (durationMs < 0) {
            throw new BizException(ErrorCode.INVALID_PARAM, "durationMs 不能为负数");
        }

        // 噪声：用户只是滑过，不落库但也不报错
        if (durationMs < RecordService.MIN_DURATION_MS) {
            log.debug("心跳丢弃噪声 paperId={} page={} durationMs={}", paperId, page, durationMs);
            return ApiResponse.ok(null);
        }

        long userId = UserContext.currentUserId();

        // 越权口径与全项目一致：不属于自己的论文按「不存在」处理
        try {
            jdbc.queryForObject(
                "SELECT 1 FROM papers WHERE id = ? AND user_id = ?",
                Integer.class, paperId, userId);
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }

        // 防挂机：超过 5 分钟按 5 分钟记
        long clamped = Math.min(durationMs, RecordService.MAX_DURATION_MS);
        if (clamped != durationMs) {
            log.info("心跳时长截断 paperId={} page={} {} -> {}", paperId, page, durationMs, clamped);
        }

        recordService.recordHeartbeat(userId, paperId, page, clamped);
        return ApiResponse.ok(null);
    }

    private long longOf(Object value) {
        if (value == null) {
            throw new BizException(ErrorCode.INVALID_PARAM);
        }
        try {
            return Long.parseLong(String.valueOf(value).trim());
        } catch (NumberFormatException e) {
            throw new BizException(ErrorCode.INVALID_PARAM);
        }
    }
}
