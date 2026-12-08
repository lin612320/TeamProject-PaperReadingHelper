package com.papermind.backend.service;

import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import com.papermind.backend.common.UserContext;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.time.Duration;
import java.util.Map;
import java.util.UUID;
import java.util.Set;

@Service
public class PaperImportService {

    private static final Logger log = LoggerFactory.getLogger(PaperImportService.class);

    private static final Set<String> ALLOWED_SOURCES =
        Set.of("upload", "arxiv", "openalex", "semanticscholar", "crossref");

    private static final long MAX_IMPORT_BYTES = 50L * 1024 * 1024;
    private static final int MAX_REDIRECTS = 3;

    private final JdbcTemplate jdbcTemplate;
    private final ParseService parseService;

    @Value("${app.upload-dir}")
    private String uploadDir;

    @Value("${app.import.timeout-seconds:60}")
    private long importTimeoutSeconds;

    @Autowired
    @Qualifier("strictHttpClient")
    private HttpClient httpClient;

    @Autowired
    private KnowledgeBaseService knowledgeBaseService;

    public PaperImportService(JdbcTemplate jdbcTemplate, ParseService parseService) {
        this.jdbcTemplate = jdbcTemplate;
        this.parseService = parseService;
    }

    public long importFromMeta(Map<String, Object> meta) {
        String title = text(meta.get("title"));
        String arxivId = normalizeArxivId(text(meta.get("arxivId")));
        String doi = text(meta.get("doi"));
        String landingUrl = text(meta.get("landingUrl"));
        String pdfUrl = text(meta.get("pdfUrl"));

        if (title.isEmpty()) {
            throw new BizException(ErrorCode.INVALID_PARAM, "缺少 title，无法导入");
        }
        if (arxivId.isEmpty() && doi.isEmpty() && pdfUrl.isEmpty()) {
            throw new BizException(ErrorCode.INVALID_PARAM, "缺少 arxivId / doi / pdfUrl，无法定位全文");
        }

        if (!arxivId.isEmpty()) {   //幂等查重
            Long existing = findExistingByArxivId(arxivId);
            if (existing != null) {
                log.info("import skipped, already exists arxivId={} paperId={}", arxivId, existing);
                return existing;
            }
            pdfUrl = "https://arxiv.org/pdf/" + arxivId;
            if (landingUrl.isEmpty()) {
                landingUrl = "https://arxiv.org/abs/" + arxivId;
            }
        }

        if (pdfUrl.isEmpty()) {
            throw new BizException(ErrorCode.AI_SERVICE_ERROR,
                "该论文非开放获取，仅提供原文链接：" + (landingUrl.isEmpty() ? "无" : landingUrl));
        }

        byte[] pdf = download(pdfUrl);
        if (pdf == null || pdf.length < 4
            || pdf[0] != 0x25 || pdf[1] != 0x50 || pdf[2] != 0x44 || pdf[3] != 0x46) {
            throw new BizException(ErrorCode.AI_SERVICE_ERROR,
                "全文下载失败或不是 PDF：" + pdfUrl);
        }

        File dir = new File(uploadDir).getAbsoluteFile();
        if (!dir.exists() && !dir.mkdirs()) {
            throw new BizException(ErrorCode.STORAGE_ERROR);
        }
        String savedName = UUID.randomUUID() + ".pdf";
        File target = new File(dir, savedName);
        try {
            Files.write(target.toPath(), pdf);
        } catch (Exception e) {
            log.error("import save failed path={}", target, e);
            throw new BizException(ErrorCode.STORAGE_ERROR);
        }

        String filename = (arxivId.isEmpty() ? "imported" : arxivId) + ".pdf";
        String source = resolveSource(text(meta.get("source")), arxivId);

        long userId = UserContext.currentUserId();
        long targetKb = knowledgeBaseService.resolveForWrite(userId, parseLongOrNull(meta.get("kbId")));

        Long newId = jdbcTemplate.queryForObject(
            "INSERT INTO papers "
                + "(user_id, kb_id, title, filename, file_path, file_size_bytes, parse_status, source, arxiv_id, external_url, doi) "
                + "VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?) RETURNING id",
            Long.class,
            userId, targetKb,
            title, filename, savedName, pdf.length,
            source,
            arxivId.isEmpty() ? null : arxivId,
            landingUrl.isEmpty() ? null : landingUrl,
            doi.isEmpty() ? null : doi);

        log.info("import ok arxivId={} paperId={} size={} source={} kbId={}",
            arxivId, newId, pdf.length, source, targetKb);

        parseService.parseAsync(newId, target.getAbsolutePath());
        return newId;
    }

    private Long findExistingByArxivId(String arxivId) {
        try {
            return jdbcTemplate.queryForObject(
                "SELECT id FROM papers WHERE arxiv_id = ? AND user_id = ? ORDER BY id DESC LIMIT 1",
                Long.class, arxivId, UserContext.currentUserId());
        } catch (EmptyResultDataAccessException e) {
            return null;
        }
    }

    private void ensureSafeAddress(URI uri) {
        String scheme = uri.getScheme();
        if (scheme == null
            || !(scheme.equalsIgnoreCase("http") || scheme.equalsIgnoreCase("https"))) {
            throw new BizException(ErrorCode.INVALID_PARAM, "pdfUrl 仅支持 http/https");
        }
        String host = uri.getHost();
        if (host == null) {
            throw new BizException(ErrorCode.INVALID_PARAM, "pdfUrl 缺少主机名");
        }
        InetAddress[] addrs;
        try {
            addrs = InetAddress.getAllByName(host);
        } catch (Exception e) {
            throw new BizException(ErrorCode.INVALID_PARAM, "pdfUrl 域名无法解析");
        }
        for (InetAddress a : addrs) {
            if (a.isLoopbackAddress() || a.isSiteLocalAddress() || a.isLinkLocalAddress()
                || a.isAnyLocalAddress() || a.isMulticastAddress()) {
                throw new BizException(ErrorCode.INVALID_PARAM, "pdfUrl 不允许指向内网地址");
            }
            byte[] b = a.getAddress();
            if (b.length == 16 && (b[0] & 0xfe) == 0xfc) {
                throw new BizException(ErrorCode.INVALID_PARAM, "pdfUrl 不允许指向内网地址");
            }
        }
    }

    private byte[] download(String url) {
        try {

            String current = url;
            for (int hop = 0; hop <= MAX_REDIRECTS; hop++) {
                URI uri = URI.create(current);
                ensureSafeAddress(uri);

                HttpRequest request = HttpRequest.newBuilder()
                    .uri(uri)
                    .timeout(Duration.ofSeconds(importTimeoutSeconds))
                    .header("User-Agent", "PaperMind-Alpha/1.0 (course project)")
                    .GET()
                    .build();

                HttpResponse<InputStream> response =
                    httpClient.send(request, HttpResponse.BodyHandlers.ofInputStream());

                int status = response.statusCode();
                if (status >= 300 && status < 400) {
                    String location = response.headers().firstValue("Location").orElse(null);
                    response.body().close();
                    if (location == null) {
                        return null;
                    }
                    current = uri.resolve(location).toString();
                    continue;
                }
                if (status != 200) {
                    log.warn("import download status={} url={}", status, current);
                    response.body().close();
                    return null;
                }

                try (InputStream in = response.body()) {
                    ByteArrayOutputStream buffer = new ByteArrayOutputStream();
                    byte[] chunk = new byte[8192];
                    long total = 0;
                    int n;
                    while ((n = in.read(chunk)) > 0) {
                        total += n;
                        if (total > MAX_IMPORT_BYTES) {
                            throw new BizException(ErrorCode.FILE_TOO_LARGE);
                        }
                        buffer.write(chunk, 0, n);
                    }
                    return buffer.toByteArray();
                }
            }
            log.warn("import download too many redirects url={}", url);
            return null;
        } catch (BizException e) {
            throw e;
        } catch (Exception e) {
            log.warn("import download failed url={} err={}", url, e.toString());
            return null;
        }
    }

    private String resolveSource(String raw, String arxivId) {
        String s = raw == null ? "" : raw.toLowerCase();
        if (ALLOWED_SOURCES.contains(s)) {
            return s;
        }
        return arxivId.isEmpty() ? "openalex" : "arxiv";
    }

    private String text(Object value) {
        return value == null ? "" : String.valueOf(value).trim();
    }

    private Long parseLongOrNull(Object value) {
        if (value == null) {
            return null;
        }
        String s = String.valueOf(value).trim();
        if (s.isEmpty()) {
            return null;
        }
        try {
            return Long.parseLong(s);
        } catch (NumberFormatException e) {
            throw new BizException(ErrorCode.INVALID_PARAM, "kbId 必须是数字");
        }
    }

    private String normalizeArxivId(String raw) {
        if (raw.isEmpty()) {
            return "";
        }
        String id = raw;
        int slash = id.lastIndexOf('/');
        if (slash >= 0) {
            id = id.substring(slash + 1);
        }
        return id.replaceAll("v\\d+$", "");
    }
}
