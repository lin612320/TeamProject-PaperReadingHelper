package com.papermind.backend.controller;

import com.papermind.backend.common.ApiResponse;
import com.papermind.backend.common.BizException;
import com.papermind.backend.common.ErrorCode;
import com.papermind.backend.service.KnowledgeBaseService;
import com.papermind.backend.service.PaperImportService;
import com.papermind.backend.service.ParseService;
import org.apache.pdfbox.Loader;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.common.PDRectangle;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import com.papermind.backend.common.UserContext;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.util.HashMap;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

@RestController
@RequestMapping("/api/papers")
public class PaperController {

    private static final String CREATED_AT_SQL =
        "to_char(created_at AT TIME ZONE 'Asia/Shanghai', 'YYYY-MM-DD\"T\"HH24:MI:SS') AS \"createdAt\" ";

    @Value("${app.upload-dir}")
    private String uploadDir;

    private final JdbcTemplate jdbcTemplate;
    private final ParseService parseService;
    private final PaperImportService paperImportService;
    private final KnowledgeBaseService knowledgeBaseService;

    public PaperController(JdbcTemplate jdbcTemplate,
                           ParseService parseService,
                           PaperImportService paperImportService,
                           KnowledgeBaseService knowledgeBaseService) {
        this.jdbcTemplate = jdbcTemplate;
        this.parseService = parseService;
        this.paperImportService = paperImportService;
        this.knowledgeBaseService = knowledgeBaseService;
    }

    @GetMapping
    public ApiResponse<Map<String, Object>> list(
        @RequestParam(defaultValue = "1") int page,
        @RequestParam(defaultValue = "20") int size,
        @RequestParam(required = false) Long kbId) {

        if (page < 1 || size < 1 || size > 100) {
            throw new BizException(ErrorCode.INVALID_PARAM);
        }

        long userId = UserContext.currentUserId();
        int offset = (page - 1) * size;

        List<Map<String, Object>> items;
        Integer total;

        if (kbId == null) {
            items = jdbcTemplate.queryForList(
                "SELECT id, title, filename, "
                    + "page_count AS \"pageCount\", "
                    + "parse_status AS \"parseStatus\", "
                    + "source, "
                    + CREATED_AT_SQL
                    + "FROM papers WHERE user_id = ? "
                    + "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                userId, size, offset);
            total = jdbcTemplate.queryForObject(
                "SELECT count(*) FROM papers WHERE user_id = ?", Integer.class, userId);
        } else {
            long targetKb = knowledgeBaseService.resolveForWrite(userId, kbId);
            // 历史文献 kb_id 为空，按约定归入「未分类」，所以默认库要连 NULL 一起算
            String filter = knowledgeBaseService.isDefault(userId, targetKb)
                ? " AND (kb_id = ? OR kb_id IS NULL)"
                : " AND kb_id = ?";

            items = jdbcTemplate.queryForList(
                "SELECT id, title, filename, "
                    + "page_count AS \"pageCount\", "
                    + "parse_status AS \"parseStatus\", "
                    + "source, "
                    + CREATED_AT_SQL
                    + "FROM papers WHERE user_id = ?" + filter
                    + " ORDER BY created_at DESC LIMIT ? OFFSET ?",
                userId, targetKb, size, offset);
            total = jdbcTemplate.queryForObject(
                "SELECT count(*) FROM papers WHERE user_id = ?" + filter,
                Integer.class, userId, targetKb);
        }

        Map<String, Object> data = new HashMap<>();
        data.put("total", total);
        data.put("items", items);
        return ApiResponse.ok(data);
    }

    @GetMapping("/{paperId}")
    public ApiResponse<Map<String, Object>> detail(@PathVariable Long paperId) {
        return ApiResponse.ok(loadDetail(paperId));
    }

    @GetMapping("/{paperId}/file")
    public ResponseEntity<byte[]> file(@PathVariable Long paperId) {

        String storedPath;
        try {
            storedPath = jdbcTemplate.queryForObject(
                "SELECT file_path FROM papers WHERE id = ? AND user_id = ?",
                String.class, paperId, UserContext.currentUserId());
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }

        File pdf = resolveFile(storedPath);
        if (!pdf.exists()) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }

        byte[] bytes;
        try {
            bytes = Files.readAllBytes(pdf.toPath());
        } catch (IOException e) {
            throw new BizException(ErrorCode.STORAGE_ERROR);
        }

        return ResponseEntity.ok()
            .contentType(MediaType.APPLICATION_PDF)
            .header(HttpHeaders.CONTENT_DISPOSITION, "inline; filename=\"" + paperId + ".pdf\"")
            .body(bytes);
    }

    /**
     * 返回每页的旋转角与「旋转后可视宽高」（BUG-038）。
     *
     * 口径与契约 x-conventions.coordinate.rotated_page 一致：
     * 分母必须是用户实际看到的当页宽高，90°/270° 时与 CropBox 的宽高互换。
     * 前端拿到 pageRotate 后：pageRotate % 180 != 0 表示该页横倒，
     * 用 pageWidth/pageHeight 乘以 0~1 的百分比即可落在正确像素位置。
     */
    @GetMapping("/{paperId}/pages")
    public ApiResponse<Map<String, Object>> pages(@PathVariable Long paperId) {

        String storedPath;
        try {
            storedPath = jdbcTemplate.queryForObject(
                "SELECT file_path FROM papers WHERE id = ? AND user_id = ?",
                String.class, paperId, UserContext.currentUserId());
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }

        File pdf = resolveFile(storedPath);
        if (!pdf.isFile()) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }

        List<Map<String, Object>> items = new ArrayList<>();
        try (PDDocument doc = Loader.loadPDF(pdf)) {
            for (int i = 0; i < doc.getNumberOfPages(); i++) {
                PDPage page = doc.getPage(i);
                int pageRotate = ((page.getRotation() % 360) + 360) % 360;

                // 扫描件常缺 CropBox，缺省时退回 MediaBox，避免 NPE
                PDRectangle box = page.getCropBox();
                if (box == null) {
                    box = page.getMediaBox();
                }
                float rawWidth = box.getWidth();
                float rawHeight = box.getHeight();
                boolean turned = pageRotate == 90 || pageRotate == 270;

                Map<String, Object> one = new HashMap<>();
                one.put("page", i + 1);
                one.put("pageRotate", pageRotate);
                one.put("pageWidth", turned ? rawHeight : rawWidth);
                one.put("pageHeight", turned ? rawWidth : rawHeight);
                items.add(one);
            }
        } catch (IOException e) {
            throw new BizException(ErrorCode.STORAGE_ERROR);
        }

        Map<String, Object> data = new HashMap<>();
        data.put("items", items);
        return ApiResponse.ok(data);
    }

    /**
     * 同库其它文献（契约 1.4.0 / #153，operationId: listSiblings）。
     *
     * 问答栏 @ 二级下拉的数据源：同库、不含自己、不分页。
     * kb_id 为空的历史文献按约定归入「未分类」，故默认库要连 NULL 一起算（与列表口径一致）。
     * 越权与不存在都返回 2001 + 404，响应里不含他人文献。
     */
    @GetMapping("/{paperId}/siblings")
    public ApiResponse<Map<String, Object>> siblings(@PathVariable Long paperId) {

        long userId = UserContext.currentUserId();

        // 1) 先确认这篇属于本人；查不到 = 不存在或别人的 → 2001 + 404
        Long ownKbId;
        try {
            ownKbId = jdbcTemplate.queryForObject(
                "SELECT kb_id FROM papers WHERE id = ? AND user_id = ?",
                Long.class, paperId, userId);
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }

        // 2) 解析目标库：NULL → 该用户的「未分类」库
        long targetKb = knowledgeBaseService.resolveForWrite(userId, ownKbId);
        String filter = knowledgeBaseService.isDefault(userId, targetKb)
            ? " AND (kb_id = ? OR kb_id IS NULL)"
            : " AND kb_id = ?";

        // 3) 同库其它文献，字段与列表项一致，按 created_at DESC
        List<Map<String, Object>> items = jdbcTemplate.queryForList(
            "SELECT id, title, filename, "
                + "page_count AS \"pageCount\", "
                + "parse_status AS \"parseStatus\", "
                + "source, "
                + CREATED_AT_SQL
                + "FROM papers WHERE user_id = ? AND id <> ?" + filter
                + " ORDER BY created_at DESC",
            userId, paperId, targetKb);

        Map<String, Object> data = new HashMap<>();
        data.put("total", items.size());
        data.put("items", items);
        return ApiResponse.ok(data);
    }

    /**
     * chunk 元数据（契约 1.4.0 #155，operationId: listPaperChunks）。
     *
     * 只返元数据，不返 content；page 不传=全部页，size 默认 200、上限 500；
     * 按 (page, chunkIndex) 升序取前 size 条，total 是过滤条件下的总数。
     * 他人论文与不存在同口径：2001 + 404，响应里不含任何 chunk 字段。
     */
    @GetMapping("/{paperId}/chunks")
    public ApiResponse<Map<String, Object>> chunks(
        @PathVariable Long paperId,
        @RequestParam(required = false) Integer page,
        @RequestParam(defaultValue = "200") int size) {

        if (page != null && page < 1) {
            throw new BizException(ErrorCode.INVALID_PARAM, "页码从 1 开始");
        }
        if (size < 1 || size > 500) {
            throw new BizException(ErrorCode.INVALID_PARAM, "size 取值范围 1-500");
        }

        long userId = UserContext.currentUserId();
        Integer owned = jdbcTemplate.queryForObject(
            "SELECT count(*) FROM papers WHERE id = ? AND user_id = ?",
            Integer.class, paperId, userId);
        if (owned == null || owned == 0) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }

        String where = (page == null) ? " WHERE paper_id = ? " : " WHERE paper_id = ? AND page = ? ";
        Object[] filterArgs = (page == null)
            ? new Object[]{paperId}
            : new Object[]{paperId, page};

        Integer total = jdbcTemplate.queryForObject(
            "SELECT count(*) FROM chunks" + where, Integer.class, filterArgs);

        Object[] pageArgs = (page == null)
            ? new Object[]{paperId, size}
            : new Object[]{paperId, page, size};

        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
            "SELECT id, chunk_index, page, reading_order, "
                + "bbox_x0, bbox_y0, bbox_x1, bbox_y1, bbox_mode "
                + "FROM chunks" + where + " ORDER BY page, chunk_index LIMIT ?",
            pageArgs);

        List<Long> chunkIds = new ArrayList<>();
        List<Map<String, Object>> items = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            chunkIds.add(((Number) row.get("id")).longValue());
            Map<String, Object> item = new HashMap<>();
            item.put("chunkIndex", ((Number) row.get("chunk_index")).intValue());
            item.put("page", ((Number) row.get("page")).intValue());
            item.put("readingOrder", row.get("reading_order"));
            item.put("bboxX0", row.get("bbox_x0"));
            item.put("bboxY0", row.get("bbox_y0"));
            item.put("bboxX1", row.get("bbox_x1"));
            item.put("bboxY1", row.get("bbox_y1"));
            item.put("bboxMode", row.get("bbox_mode"));
            // 契约要求 blocks 字段必须存在，R8 未填充时给空数组
            item.put("blocks", new ArrayList<Map<String, Object>>());
            items.add(item);
        }

        if (!chunkIds.isEmpty()) {
            StringBuilder placeholders = new StringBuilder();
            for (int i = 0; i < chunkIds.size(); i++) {
                if (i > 0) {
                    placeholders.append(',');
                }
                placeholders.append('?');
            }
            List<Map<String, Object>> blockRows = jdbcTemplate.queryForList(
                "SELECT chunk_id, block_index, page, reading_order, "
                    + "bbox_x0, bbox_y0, bbox_x1, bbox_y1, bbox_mode "
                    + "FROM chunk_block WHERE chunk_id IN (" + placeholders + ") "
                    + "ORDER BY chunk_id, block_index",
                chunkIds.toArray());

            Map<Long, List<Map<String, Object>>> blocksByChunk = new HashMap<>();
            for (Map<String, Object> row : blockRows) {
                Map<String, Object> block = new HashMap<>();
                block.put("blockIndex", ((Number) row.get("block_index")).intValue());
                block.put("page", ((Number) row.get("page")).intValue());
                block.put("readingOrder", row.get("reading_order"));
                block.put("bboxX0", row.get("bbox_x0"));
                block.put("bboxY0", row.get("bbox_y0"));
                block.put("bboxX1", row.get("bbox_x1"));
                block.put("bboxY1", row.get("bbox_y1"));
                block.put("bboxMode", row.get("bbox_mode"));
                Long chunkId = ((Number) row.get("chunk_id")).longValue();
                blocksByChunk.computeIfAbsent(chunkId, key -> new ArrayList<>()).add(block);
            }
            for (int i = 0; i < items.size(); i++) {
                List<Map<String, Object>> blocks = blocksByChunk.get(chunkIds.get(i));
                if (blocks != null) {
                    items.get(i).put("blocks", blocks);
                }
            }
        }

        Map<String, Object> result = new HashMap<>();
        result.put("total", total == null ? 0 : total);
        result.put("items", items);
        return ApiResponse.ok(result);
    }

    @DeleteMapping("/{paperId}")
    public ApiResponse<Void> delete(@PathVariable Long paperId) {

        String storedPath;
        try {
            storedPath = jdbcTemplate.queryForObject(
                "SELECT file_path FROM papers WHERE id = ? AND user_id = ?",
                String.class, paperId, UserContext.currentUserId());
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }

        jdbcTemplate.update("DELETE FROM papers WHERE id = ? AND user_id = ?",
            paperId, UserContext.currentUserId());

        try {
            Files.deleteIfExists(resolveFile(storedPath).toPath());
        } catch (IOException ignored) {
        }

        return ApiResponse.ok(null);
    }

    @PostMapping("/import")
    public ApiResponse<Map<String, Object>> importPaper(@RequestBody Map<String, Object> body) {
        long paperId = paperImportService.importFromMeta(body);
        Map<String, Object> data = new HashMap<>();
        data.put("paperId", paperId);
        return ApiResponse.ok(data);
    }

    @PostMapping
    public ApiResponse<Map<String, Object>> upload(
        @RequestParam("file") MultipartFile file,
        @RequestParam(value = "kbId", required = false) Long kbId) {

        if (file.isEmpty()) {
            throw new BizException(ErrorCode.INVALID_PARAM);
        }

        String originalName = file.getOriginalFilename();
        if (originalName == null || !originalName.toLowerCase().endsWith(".pdf")) {
            throw new BizException(ErrorCode.FILE_NOT_PDF);
        }

        if (!isPdf(file)) {
            throw new BizException(ErrorCode.FILE_NOT_PDF);
        }

        File dir = new File(uploadDir).getAbsoluteFile();
        if (!dir.exists() && !dir.mkdirs()) {
            throw new BizException(ErrorCode.STORAGE_ERROR);
        }

        String savedName = UUID.randomUUID() + ".pdf";
        File target = new File(dir, savedName);
        try {
            file.transferTo(target);
        } catch (IOException e) {
            throw new BizException(ErrorCode.STORAGE_ERROR);
        }

        String title = originalName.substring(0, originalName.length() - 4);
        if (title.isBlank()) {
            title = originalName;
        }

        long userId = UserContext.currentUserId();
        long targetKb = knowledgeBaseService.resolveForWrite(userId, kbId);

        Long newId = jdbcTemplate.queryForObject(
            "INSERT INTO papers (user_id, kb_id, title, filename, file_path, file_size_bytes, parse_status) "
                + "VALUES (?, ?, ?, ?, ?, ?, 'pending') RETURNING id",
            Long.class,
            userId, targetKb, title, originalName, savedName, file.getSize());

        parseService.parseAsync(newId, target.getAbsolutePath());

        return ApiResponse.ok(loadDetail(newId));
    }


    private File resolveFile(String storedPath) {
        File f = new File(storedPath);
        if (f.isAbsolute()) {
            return f;
        }
        return new File(new File(uploadDir).getAbsoluteFile(), storedPath);
    }

    private Map<String, Object> loadDetail(Long paperId) {
        try {
            return jdbcTemplate.queryForMap(
                "SELECT id, title, filename, "
                    + "page_count AS \"pageCount\", "
                    + "chunk_count AS \"chunkCount\", "
                    + "parse_status AS \"parseStatus\", "
                    + "parse_error AS \"parseError\", "
                    + "source, doi, "
                    + "arxiv_id AS \"arxivId\", "
                    + "external_url AS \"externalUrl\", "
                    + "file_size_bytes AS \"fileSize\", "
                    + "kb_id AS \"kbId\", "
                    + CREATED_AT_SQL
                    + "FROM papers WHERE id = ? AND user_id = ?",
                paperId, UserContext.currentUserId());
        } catch (EmptyResultDataAccessException e) {
            throw new BizException(ErrorCode.PAPER_NOT_FOUND);
        }
    }

    private boolean isPdf(MultipartFile file) {
        try (InputStream in = file.getInputStream()) {
            byte[] head = new byte[5];
            int n = in.read(head);
            return n >= 4
                && head[0] == 0x25   // %
                && head[1] == 0x50   // P
                && head[2] == 0x44   // D
                && head[3] == 0x46;  // F
        } catch (IOException e) {
            return false;
        }
    }
}
