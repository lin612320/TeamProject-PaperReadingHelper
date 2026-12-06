package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import com.papermind.backend.common.UserContext;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import com.papermind.backend.service.AiServiceClient;
import org.springframework.beans.factory.annotation.Autowired;
import com.papermind.backend.service.RecordService;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;


@RestController
@RequestMapping("/api/explain")
public class ExplainController {

    private static final Logger log = LoggerFactory.getLogger(ExplainController.class);

    private static final int MAX_TEXT = 1000;

    private static final int MAX_CONTEXT = 600;

    private final JdbcTemplate jdbcTemplate;

    public ExplainController(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    @Value("${app.ai-service.url:http://localhost:8000}")
    private String aiServiceUrl;

    @Value("${app.explain.timeout-seconds:12}")
    private long explainTimeoutSeconds;

    @Autowired
    private AiServiceClient aiServiceClient;

    @Autowired
    private RecordService recordService;

    @PostMapping
    public ApiResponse<Map<String, Object>> explain(@RequestBody Map<String, Object> body) {

        String text = text(body.get("text"));
        if (text.isEmpty()) {
            throw new BizException(ErrorCode.INVALID_PARAM, "选中文本不能为空");
        }

        int textLength = text.length();
        boolean truncatedByBackend = textLength > MAX_TEXT;
        if (truncatedByBackend) {
            text = text.substring(0, MAX_TEXT);
        }

        String mode = text(body.get("mode"));
        if (mode.isEmpty()) {
            mode = "translate";
        }
        if (!"translate".equals(mode) && !"term".equals(mode)) {
            throw new BizException(ErrorCode.INVALID_PARAM, "mode 只能是 translate 或 term");
        }

        Map<String, Object> req = new HashMap<>();
        req.put("text", text);
        req.put("mode", mode);

        Object paperIdRaw = body.get("paperId");
        if (paperIdRaw != null && !String.valueOf(paperIdRaw).trim().isEmpty()) {
            long paperId;
            try {
                paperId = Long.parseLong(String.valueOf(paperIdRaw).trim());
            } catch (NumberFormatException e) {
                throw new BizException(ErrorCode.INVALID_PARAM, "paperId 必须是数字");
            }

            // BUG-024：传了 paperId 就必须属于当前用户，否则按「不存在」处理
            // 契约 x-conventions.authz：越权一律 2001 + HTTP 404，响应不得带他人任何字段
            try {
                jdbcTemplate.queryForObject(
                    "SELECT 1 FROM papers WHERE id = ? AND user_id = ?",
                    Integer.class, paperId, UserContext.currentUserId());
            } catch (EmptyResultDataAccessException e) {
                throw new BizException(ErrorCode.PAPER_NOT_FOUND);
            }

            req.put("paperId", paperId);
        }

        String context = text(body.get("context"));
        if (context.length() > MAX_CONTEXT) {
            context = context.substring(0, MAX_CONTEXT);
        }
        if (!context.isEmpty()) {
            req.put("context", context);
        }

        putIfPresent(req, "apiKey", body.get("apiKey"));
        putIfPresent(req, "baseUrl", body.get("baseUrl"));
        putIfPresent(req, "model", body.get("model"));

        Map<?, ?> aiResp = callAiService(req);

        boolean truncated = truncatedByBackend
            || Boolean.TRUE.equals(aiResp.get("truncated"));

        Map<String, Object> data = new HashMap<>();
        data.put("translation", aiResp.get("translation") == null ? "" : aiResp.get("translation"));
        data.put("explanation", aiResp.get("explanation") == null ? "" : aiResp.get("explanation"));
        data.put("mode", aiResp.get("mode") == null ? mode : aiResp.get("mode"));
        data.put("truncated", truncated);

        // #112：划词成功后落库；AI 调用失败会抛异常，走不到这里，不会写脏记录
        Object resultObj = "term".equals(mode) ? data.get("explanation") : data.get("translation");
        String resultText = resultObj == null ? "" : String.valueOf(resultObj);
        if (!resultText.isEmpty()) {
            Object pid = req.get("paperId");
            recordService.recordExplain(
                UserContext.currentUserId(),
                pid instanceof Number ? ((Number) pid).longValue() : null,
                text, mode, resultText);
        }

        log.info("explain done textLen={} mode={} truncated={} paperId={}",
            textLength, mode, truncated, req.get("paperId"));

        return ApiResponse.ok(data);
    }

    private Map<?, ?> callAiService(Map<String, Object> req) {
        AiServiceClient.AiResponse r = aiServiceClient.post(
            "/internal/explain", req, explainTimeoutSeconds, "explain");

        if (r.status() != 200) {
            throw new BizException(mapError(r.json(), r.status()));
        }
        if (r.json() == null) {
            throw new BizException(ErrorCode.AI_SERVICE_ERROR);
        }
        return r.json();
    }

    private ErrorCode mapError(Map<?, ?> body, int status) {
        Object codeObj = body == null ? null : body.get("code");
        String code = codeObj == null ? "" : String.valueOf(codeObj);

        if ("INVALID_MODE".equals(code) || "EMPTY_TEXT".equals(code)) {
            return ErrorCode.INVALID_PARAM;
        }
        if ("LLM_TIMEOUT".equals(code)) {
            return ErrorCode.AI_SERVICE_TIMEOUT;
        }
        if ("LLM_AUTH_ERROR".equals(code)) {
            return ErrorCode.AI_SERVICE_AUTH_ERROR;
        }
        if (status == 401 || status == 403) {
            return ErrorCode.AI_SERVICE_AUTH_ERROR;
        }
        if (status == 422) {
            return ErrorCode.INVALID_PARAM;
        }
        if (status == 504) {
            return ErrorCode.AI_SERVICE_TIMEOUT;
        }
        return ErrorCode.AI_SERVICE_ERROR;
    }

    private void putIfPresent(Map<String, Object> req, String key, Object value) {
        if (value == null) {
            return;
        }
        String s = String.valueOf(value).trim();
        if (!s.isEmpty()) {
            req.put(key, s);
        }
    }

    private String text(Object value) {
        return value == null ? "" : String.valueOf(value).trim();
    }
}
