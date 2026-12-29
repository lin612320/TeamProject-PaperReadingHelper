package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import com.papermind.backend.common.UserContext;
import com.papermind.backend.service.AnnotationService;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/papers/{paperId}/annotations")
public class AnnotationController {

    private final AnnotationService annotationService;

    public AnnotationController(AnnotationService annotationService) {
        this.annotationService = annotationService;
    }

    @GetMapping
    public ApiResponse<Map<String, Object>> list(@PathVariable Long paperId) {
        Map<String, Object> data = new HashMap<>();
        data.put("items", annotationService.list(UserContext.currentUserId(), paperId));
        return ApiResponse.ok(data);
    }

    @PostMapping
    public ApiResponse<Map<String, Object>> create(@PathVariable Long paperId,
                                                   @RequestBody Map<String, Object> body) {
        Integer page = toInt(body.get("page"));
        String quote = str(body.get("quote"));
        String content = str(body.get("content"));
        String color = str(body.get("color"));
        Double bboxX0 = toDouble(body.get("bboxX0"));
        Double bboxY0 = toDouble(body.get("bboxY0"));
        Double bboxX1 = toDouble(body.get("bboxX1"));
        Double bboxY1 = toDouble(body.get("bboxY1"));
        List<Map<String, Object>> rects = toRects(body.get("rects"));

        return ApiResponse.ok(
            annotationService.create(
                UserContext.currentUserId(), paperId, page, quote, content, color,
                bboxX0, bboxY0, bboxX1, bboxY1, rects));
    }

    @PatchMapping("/{annotationId}")
    public ApiResponse<Map<String, Object>> update(@PathVariable Long paperId,
                                                   @PathVariable Long annotationId,
                                                   @RequestBody Map<String, Object> body) {
        String content = body.containsKey("content") ? str(body.get("content")) : null;
        String color = body.containsKey("color") ? str(body.get("color")) : null;
        return ApiResponse.ok(
            annotationService.update(UserContext.currentUserId(), paperId, annotationId, content, color));
    }

    @DeleteMapping("/{annotationId}")
    public ApiResponse<Void> delete(@PathVariable Long paperId, @PathVariable Long annotationId) {
        annotationService.delete(UserContext.currentUserId(), paperId, annotationId);
        return ApiResponse.ok(null);
    }

    private String str(Object v) {
        return v == null ? null : String.valueOf(v);
    }

    private Integer toInt(Object v) {
        if (v == null) {
            return null;
        }
        if (v instanceof Number n) {
            return n.intValue();
        }
        try {
            return Integer.parseInt(String.valueOf(v).trim());
        } catch (NumberFormatException e) {
            throw new BizException(ErrorCode.INVALID_PARAM, "页码格式错误");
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
            throw new BizException(ErrorCode.INVALID_PARAM, "坐标格式错误");
        }
    }

    @SuppressWarnings("unchecked")
    private List<Map<String, Object>> toRects(Object raw) {
        if (!(raw instanceof List<?> list)) {
            return List.of();
        }
        List<Map<String, Object>> result = new ArrayList<>();
        for (Object item : list) {
            if (item instanceof Map<?, ?> map) {
                Map<String, Object> entry = new HashMap<>();
                for (Map.Entry<?, ?> e : map.entrySet()) {
                    if (e.getKey() != null) {
                        entry.put(String.valueOf(e.getKey()), e.getValue());
                    }
                }
                result.add(entry);
            }
        }
        return result;
    }
}
