package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.UserContext;
import com.papermind.backend.service.KnowledgeBaseService;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.HashMap;
import java.util.Map;

@RestController
@RequestMapping("/api/kb")
public class KnowledgeBaseController {

    private final KnowledgeBaseService kbService;

    public KnowledgeBaseController(KnowledgeBaseService kbService) {
        this.kbService = kbService;
    }

    @GetMapping
    public ApiResponse<Map<String, Object>> list() {
        Map<String, Object> data = new HashMap<>();
        data.put("items", kbService.list(UserContext.currentUserId()));
        return ApiResponse.ok(data);
    }

    @PostMapping
    public ApiResponse<Map<String, Object>> create(@RequestBody Map<String, Object> body) {
        return ApiResponse.ok(
            kbService.create(UserContext.currentUserId(), str(body.get("name"))));
    }

    @PatchMapping("/{kbId}")
    public ApiResponse<Void> rename(@PathVariable Long kbId, @RequestBody Map<String, Object> body) {
        kbService.rename(UserContext.currentUserId(), kbId, str(body.get("name")));
        return ApiResponse.ok(null);
    }

    @DeleteMapping("/{kbId}")
    public ApiResponse<Void> delete(@PathVariable Long kbId) {
        kbService.delete(UserContext.currentUserId(), kbId);
        return ApiResponse.ok(null);
    }

    private String str(Object v) {
        return v == null ? null : String.valueOf(v);
    }
}
