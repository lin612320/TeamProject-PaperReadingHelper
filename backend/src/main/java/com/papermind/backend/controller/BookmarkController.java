package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import com.papermind.backend.common.UserContext;
import com.papermind.backend.service.BookmarkService;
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
@RequestMapping("/api/papers/{paperId}/bookmarks")
public class BookmarkController {

    private final BookmarkService bookmarkService;

    public BookmarkController(BookmarkService bookmarkService) {
        this.bookmarkService = bookmarkService;
    }

    @GetMapping
    public ApiResponse<Map<String, Object>> list(@PathVariable Long paperId) {
        Map<String, Object> data = new HashMap<>();
        data.put("items", bookmarkService.list(UserContext.currentUserId(), paperId));
        return ApiResponse.ok(data);
    }

    @PostMapping
    public ApiResponse<Map<String, Object>> create(@PathVariable Long paperId,
                                                   @RequestBody Map<String, Object> body) {
        Integer page = toInt(body.get("page"));
        Double scrollRatio = toDouble(body.get("scrollRatio"));
        String title = str(body.get("title"));
        String style = str(body.get("style"));
        return ApiResponse.ok(
            bookmarkService.create(UserContext.currentUserId(), paperId, page, scrollRatio, title, style));
    }

    @PatchMapping("/{bookmarkId}")
    public ApiResponse<Map<String, Object>> update(@PathVariable Long paperId,
                                                   @PathVariable Long bookmarkId,
                                                   @RequestBody Map<String, Object> body) {
        String title = body.containsKey("title") ? str(body.get("title")) : null;
        String style = body.containsKey("style") ? str(body.get("style")) : null;
        return ApiResponse.ok(
            bookmarkService.update(UserContext.currentUserId(), paperId, bookmarkId, title, style));
    }

    @DeleteMapping("/{bookmarkId}")
    public ApiResponse<Void> delete(@PathVariable Long paperId, @PathVariable Long bookmarkId) {
        bookmarkService.delete(UserContext.currentUserId(), paperId, bookmarkId);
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
            throw new BizException(ErrorCode.INVALID_PARAM, "偏移比例格式错误");
        }
    }
}
