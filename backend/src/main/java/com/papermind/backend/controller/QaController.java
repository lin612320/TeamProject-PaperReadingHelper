package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import com.papermind.backend.common.UserContext;
import com.papermind.backend.service.AiServiceClient;
import com.papermind.backend.service.RecordService;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/qa")
public class QaController {

    private static final Logger log = LoggerFactory.getLogger(QaController.class);

    private final JdbcTemplate jdbcTemplate;

    @Value("${app.ai-service.url:http://localhost:8000}")
    private String aiServiceUrl;

    public QaController(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    @Autowired
    private AiServiceClient aiServiceClient;

    @Autowired
    private RecordService recordService;

    @Value("${app.qa.timeout-seconds:25}")
    private long qaTimeoutSeconds;

    @PostMapping("/ask")
    public ApiResponse<Map<String, Object>> ask(@RequestBody Map<String, Object> body) {

        // #176：paperIds 与 paperId 二选一；两个都给以 paperIds 为准（paperId 忽略）
        List<Long> paperIds = parsePaperIds(body.get("paperIds"));

        Long paperId = null;
        if (paperIds == null) {
            Object paperIdRaw = body.get("paperId");
            if (paperIdRaw == null) {
                throw new BizException(ErrorCode.INVALID_PARAM);
            }
            try {
                paperId = Long.parseLong(String.valueOf(paperIdRaw));
            } catch (NumberFormatException e) {
                throw new BizException(ErrorCode.INVALID_PARAM);
            }
        }

        Object questionRaw = body.get("question");
        if (questionRaw == null) {
            throw new BizException(ErrorCode.INVALID_PARAM);
        }

        String question = String.valueOf(questionRaw).trim();
        if (question.isEmpty()) {
            throw new BizException(ErrorCode.EMPTY_QUESTION);
        }
        if (question.length() > 500) {
            throw new BizException(ErrorCode.INVALID_PARAM);
        }

        if (paperIds != null) {
            checkPapersReady(paperIds);
        } else {
            checkPapersReady(Collections.singletonList(paperId));
        }

        Map<String, Object> req = new HashMap<>();
        req.put("question", question);
        req.put("topK", 3);
        req.put("maxCitations", 3);
        if (paperIds != null) {
            // 多文献：转发 paperIds；R20 落地前 ai-service 仍要求 paperId，故同时带首篇，
            // R20 上线后以 paperIds 为准
            req.put("paperIds", paperIds);
            req.put("paperId", paperIds.get(0));
        } else {
            req.put("paperId", paperId);
        }

        putIfPresent(req, "apiKey", body.get("apiKey"));
        putIfPresent(req, "baseUrl", body.get("baseUrl"));
        putIfPresent(req, "model", body.get("model"));

        Map<?, ?> aiResp = callAiService(req, paperId, paperIds);

        Object tokenUsage = aiResp.get("tokenUsage");
        if (tokenUsage != null) {
            log.info("qa tokenUsage {} usage={}",
                paperIds != null ? "paperIds=" + paperIds : "paperId=" + paperId, tokenUsage);
        }

        Map<String, Object> data = new HashMap<>();
        data.put("answer", aiResp.get("answer"));
        data.put("citations", aiResp.get("citations"));
        data.put("elapsedMs", aiResp.get("elapsedMs"));
        data.put("model", aiResp.get("model"));
        // #112：问答成功后落库，失败路径不会走到这里
        String answerText = data.get("answer") == null ? "" : String.valueOf(data.get("answer"));
        if (!answerText.isEmpty()) {
            // #176：多文献无单一来源，qa_record.paper_id 置 NULL（表已允许）
            recordService.recordQa(
                UserContext.currentUserId(), paperId, question, answerText,
                data.get("citations"), null);
        }
        return ApiResponse.ok(data);
    }

    private List<Long> parsePaperIds(Object raw) {
        if (raw == null) {
            return null;
        }
        if (!(raw instanceof List<?>)) {
            throw new BizException(ErrorCode.INVALID_PARAM);
        }
        List<?> rawList = (List<?>) raw;
        if (rawList.isEmpty() || rawList.size() > 5) {
            throw new BizException(ErrorCode.INVALID_PARAM);
        }
        List<Long> ids = new ArrayList<>(rawList.size());
        for (Object item : rawList) {
            long id;
            try {
                id = Long.parseLong(String.valueOf(item));
            } catch (NumberFormatException e) {
                throw new BizException(ErrorCode.INVALID_PARAM);
            }
            if (id <= 0) {
                throw new BizException(ErrorCode.INVALID_PARAM);
            }
            ids.add(id);
        }
        return ids;
    }

    private void checkPapersReady(List<Long> paperIds) {
        for (Long paperId : paperIds) {
            String status;
            try {
                status = jdbcTemplate.queryForObject(
                    "SELECT parse_status FROM papers WHERE id = ? AND user_id = ?",
                    String.class, paperId, UserContext.currentUserId());
            } catch (EmptyResultDataAccessException e) {
                throw new BizException(ErrorCode.PAPER_NOT_FOUND);
            }

            if (!"ready".equals(status)) {
                throw new BizException(ErrorCode.PAPER_NOT_READY);
            }
        }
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

    private Map<?, ?> callAiService(Map<String, Object> req, Long paperId, List<Long> paperIds) {
        String tag = paperIds != null ? "qa paperIds=" + paperIds : "qa paperId=" + paperId;
        AiServiceClient.AiResponse r = aiServiceClient.post("/internal/qa/ask", req, qaTimeoutSeconds, tag);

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

        if ("PAPER_NOT_FOUND".equals(code)) {
            return ErrorCode.PAPER_NOT_FOUND;
        }
        if ("PAPER_NOT_READY".equals(code)) {
            return ErrorCode.PAPER_NOT_READY;
        }
        if ("EMPTY_QUESTION".equals(code)) {
            return ErrorCode.EMPTY_QUESTION;
        }
        if ("LLM_TIMEOUT".equals(code)) {
            return ErrorCode.AI_SERVICE_TIMEOUT;
        }
        if ("LLM_AUTH_ERROR".equals(code)) {
            return ErrorCode.AI_SERVICE_AUTH_ERROR;
        }

        if (status == 401) return ErrorCode.AI_SERVICE_AUTH_ERROR;
        if (status == 403) return ErrorCode.AI_SERVICE_AUTH_ERROR;
        if (status == 404) return ErrorCode.PAPER_NOT_FOUND;
        if (status == 409) return ErrorCode.PAPER_NOT_READY;
        if (status == 422) return ErrorCode.EMPTY_QUESTION;
        if (status == 504) return ErrorCode.AI_SERVICE_TIMEOUT;
        return ErrorCode.AI_SERVICE_ERROR;
    }
}
