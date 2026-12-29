package com.papermind.backend.common;

public enum ErrorCode {

    OK(0, 200, "成功"),
    INVALID_PARAM(1001, 400, "参数缺失或格式错误"),
    FILE_NOT_PDF(1002, 400, "仅支持 PDF 文件"),
    FILE_TOO_LARGE(1003, 400, "文件超过 50MB"),
    PAGE_OUT_OF_RANGE(1004, 400, "页码从 1 开始，超出文档页数"),
    PAPER_NOT_FOUND(2001, 404, "文献不存在"),
    KB_NOT_FOUND(2001, 404, "知识库不存在"),
    WEEKLY_NOT_FOUND(2001, 404, "周报不存在或不属于当前用户"),
    BOOKMARK_NOT_FOUND(2001, 404, "书签不存在"),
    ANNOTATION_NOT_FOUND(2001, 404, "批注不存在"),
    PAPER_NOT_READY(2002, 409, "文献尚未解析完成，暂时无法提问"),
    EMPTY_QUESTION(2003, 422, "问题不能为空"),
    AI_SERVICE_ERROR(3001, 502, "AI 服务调用失败"),
    AI_SERVICE_TIMEOUT(3002, 504, "AI 服务超时"),
    AI_SERVICE_AUTH_ERROR(3003, 400, "API Key 无效，请到设置页检查"),
    STORAGE_ERROR(4001, 500, "文件存储失败"),
    INTERNAL_ERROR(5000, 500, "服务器内部错误"),
    DATABASE_ERROR(5001, 500, "服务暂时不可用，请稍后重试"),
    AUTH_INVALID_CREDENTIALS(6001, 401, "用户名或密码不正确"),
    AUTH_TOKEN_INVALID(6002, 401, "登录已失效，请重新登录"),
    AUTH_USERNAME_TAKEN(6003, 400, "该用户名已被占用");

    private final int code;
    private final int httpStatus;
    private final String message;

    ErrorCode(int code, int httpStatus, String message) {
        this.code = code;
        this.httpStatus = httpStatus;
        this.message = message;
    }

    public int getCode() {
        return code;
    }

    public int getHttpStatus() {
        return httpStatus;
    }

    public String getMessage() {
        return message;
    }
}
