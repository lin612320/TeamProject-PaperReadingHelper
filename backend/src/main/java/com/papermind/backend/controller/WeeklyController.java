package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import com.papermind.backend.common.UserContext;
import com.papermind.backend.service.WeeklyReportService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.Map;

/** 学习周报（#154）：列表与详情，只读。 */
@RestController
@RequestMapping("/api/weekly")
public class WeeklyController {

    private final WeeklyReportService weeklyReportService;

    public WeeklyController(WeeklyReportService weeklyReportService) {
        this.weeklyReportService = weeklyReportService;
    }

    @GetMapping
    public ApiResponse<Map<String, Object>> list(
        @RequestParam(value = "limit", required = false, defaultValue = "12") Integer limit) {
        if (limit == null || limit < 1 || limit > 52) {
            throw new BizException(ErrorCode.INVALID_PARAM, "limit 取值范围 1-52");
        }
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("items", weeklyReportService.list(UserContext.currentUserId(), limit));
        return ApiResponse.ok(data);
    }

    @GetMapping("/{id}")
    public ApiResponse<Map<String, Object>> detail(@PathVariable("id") Long id) {
        if (id == null || id <= 0) {
            throw new BizException(ErrorCode.INVALID_PARAM, "周报 id 必须为正整数");
        }
        return ApiResponse.ok(weeklyReportService.detail(UserContext.currentUserId(), id));
    }
}
