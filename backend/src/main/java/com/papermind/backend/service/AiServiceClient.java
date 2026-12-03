package com.papermind.backend.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Map;

/**
 * 调 ai-service 的统一出口。
 *
 * <p>只负责传输层：建请求、发出去、解析 body、把传输异常翻译成 3002/3001。
 * 业务错误码映射（哪个 code 对应哪个 ErrorCode）留在各 controller，
 * 因为 explain 与 qa 的映射规则本来就不一样。
 */
@Component
public class AiServiceClient {

    private static final Logger log = LoggerFactory.getLogger(AiServiceClient.class);

    private final HttpClient httpClient;
    private final ObjectMapper objectMapper;
    private final String aiServiceUrl;

    public AiServiceClient(@Qualifier("strictHttpClient") HttpClient httpClient,
                           ObjectMapper objectMapper,
                           @Value("${app.ai-service.url}") String aiServiceUrl) {
        this.httpClient = httpClient;
        this.objectMapper = objectMapper;
        this.aiServiceUrl = aiServiceUrl;
    }

    @SuppressWarnings("unchecked")
    public AiResponse post(String path, Map<String, Object> body, long timeoutSeconds, String tag) {
        try {
            String json = objectMapper.writeValueAsString(body);

            HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create(aiServiceUrl + path))
                .timeout(Duration.ofSeconds(timeoutSeconds))
                .header("Content-Type", "application/json; charset=utf-8")
                .POST(HttpRequest.BodyPublishers.ofString(json, StandardCharsets.UTF_8))
                .build();

            HttpResponse<String> response =
                httpClient.send(request, HttpResponse.BodyHandlers.ofString());

            Map<?, ?> parsed = null;
            try {
                parsed = objectMapper.readValue(response.body(), Map.class);
            } catch (Exception ignored) {
                // 非 JSON 响应，交给调用方按 status 判错
            }

            if (response.statusCode() != 200) {
                Object code = parsed == null ? null : parsed.get("code");
                log.error("ai {} failed status={} code={}", tag, response.statusCode(), code);
            }
            return new AiResponse(response.statusCode(), parsed);

        } catch (HttpTimeoutException e) {
            log.error("ai {} timeout", tag, e);
            throw new BizException(ErrorCode.AI_SERVICE_TIMEOUT);
        } catch (Exception e) {
            log.error("ai {} error", tag, e);
            throw new BizException(ErrorCode.AI_SERVICE_ERROR);
        }
    }

    /** status 与已解析的 body；body 解析失败时为 null */
    public record AiResponse(int status, Map<?, ?> json) {
    }
}
