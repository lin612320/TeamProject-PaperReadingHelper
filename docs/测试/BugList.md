# Bug List（Alpha + Beta）

> P7 李义朋 · [#25](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/25) · **v1.21 · 2026-12-20** · 测试版本 `master`（容器化）
> 版式：概览表（5 列，一屏可读）+ 每条明细分块。
> **状态：38 条 · 已修复 36 · 不修复 2（BUG-012、BUG-030）· 待修复 0**
> 分区：BUG-001～019 为 Alpha 段；**BUG-020～023 为 Beta 段**（2026-11-18 起，来自 P1 契约对账与用户视角自查）；**BUG-024~034 为 Beta 代码审查/实测项**（2026-11-23 起，Docker 起来后逐条实跑复核）

## 概览

| 编号      | 级别  | 归属        | 状态         | 一句话                                                                   |
| ------- | --- | --------- | ---------- | --------------------------------------------------------------------- |
| BUG-001 | S0  | P3        | 已修复        | 上传页没有上传动作                                                             |
| BUG-002 | S1  | P4        | 已修复        | 响应泄露磁盘绝对路径                                                            |
| BUG-003 | S1  | P4        | 已修复        | 上传响应字段不符契约                                                            |
| BUG-004 | S1  | P4        | 已修复        | `.pdf` 后缀 + docx 内容被入库（回归）                                            |
| BUG-005 | S2  | P4        | 已修复        | 超 50MB 返回 5000 而非 1003                                                |
| BUG-006 | S1  | P4        | 已修复        | 页数/切片数写死 15/128                                                       |
| BUG-007 | S1  | P4        | 已修复        | 无访问日志                                                                 |
| BUG-008 | S1  | P4        | 已修复        | 解析失败原因只写 `unknown error`                                              |
| BUG-009 | S2  | P4 + P7   | 已修复        | `.docx` 后缀被接口接受                                                       |
| BUG-010 | S0  | P4        | 已修复        | 解析超时（25s 上限 vs 实际 60s+）                                               |
| BUG-011 | S2  | P4        | 已修复        | 上传时间早 8 小时                                                            |
| BUG-012 | S1  | P6（主）/ P5 | 不修复（接受风险）  | 容器无模型，解析必失败（且假健康）                                                     |
| BUG-013 | S1  | P6        | 已修复        | nginx 不认 `.mjs`，阅读页白屏                                                 |
| BUG-015 | S2  | P4        | 已修复        | `file_path` 存绝对路径，换环境读不到                                              |
| BUG-016 | S1  | P4        | 已修复        | `apiKey` 未转发，用户 Key 不生效                                               |
| BUG-017 | S1  | P4        | 已修复        | `/api/search` 降级时缺 `degraded` / `cached` 标记，前端无法区分“没结果”与“网断了”         |
| BUG-018 | S2  | P6        | 已修复        | 检索命中缓存时 `message` 里的更新时间用 UTC，比北京时间慢 8 小时                             |
| BUG-019 | S0  | P6        | 已修复        | `chunks.bbox_mode` 列未创建，`RAG.py` 查询报错 → `/api/qa/ask` 全部 3001，问答主链不可用 |
| BUG-020 | S2  | P4        | 已修复 | `papers` 列表/详情返回字段与契约不一致（缺 3、多 2）→ 契约 1.3.5 按实现校正 |
| BUG-021 | S1  | P4        | 已修复 | 检索超时 10s 与实测 9.19s 冲突 → 代码已修、契约 1.3.5 改 30 秒 |
| BUG-022 | S2  | P5        | 已修复        | `citations` 缺 `readingOrder`（契约 1.3.0 已冻结）                            |
| BUG-023 | S2  | P1（契约）    | 已修复        | `bboxMode` 按版面类型定值，与 B03 验收互斥（文档矛盾）                                   |
| BUG-024 | S1  | P4        | 已修复        | `/api/explain` 不校验论文归属，跨用户读到他人标题与正文片段                                 |
| BUG-025 | S1  | P6        | 已修复        | `ai-service:8000` 对外发布且 `/internal/*` 无鉴权，绕过 backend 校验               |
| BUG-026 | S2  | P4        | 已修复        | `UserContext` 未设置时静默回退 user 1，开 enforce 后变越权                          |
| BUG-027 | S1  | P6        | 已修复        | `chunks.reading_order` 无建列语句，#81 写入永不落库                               |
| BUG-028 | S0  | P6        | 已修复        | 存量库没跑 1.1.0 迁移，`users` 表不存在，注册/登录全 500                                |
| BUG-029 | S2  | P4        | 已修复        | 数据库异常被错报成 4001 `STORAGE_ERROR`（文件存储失败）                                |
| BUG-030 | S1  | P4        | 不修复        | 检索只有 arXiv 一源且无兜底，arXiv 一限流整条检索变空列表                                   |
| BUG-031 | S2  | P4 / P2   | 已修复        | 超时预算与文案不一致：前端划词 15s<后端25s；3002 文案写>30s 实际25s                          |
| BUG-032 | S2  | P4        | 已修复 | 检索 `total` 语义不一致 → 契约 1.3.5 写清单源/双源两种语义 |
| BUG-033 | S2  | P3        | 已修复 | 检索页来源下拉只有 arXiv：后端已支持 `openalex`/`all`，前端无入口，多源能力用户不可达 |
| BUG-034 | S1  | P5        | 已修复 | 检索对概括类问题召回不足：多篇论文提问拿不到引用；2026-12-20 扩展复测按多数口径通过 |
| BUG-035 | S1  | P2        | 已修复 | UI 重构后阅读页引用高亮消失：点击引用只跳页，不画 bbox 框 |
| BUG-036 | S1  | P2        | 已修复 | 阅读器 PDF 文件请求未携带 Authorization，非 user1 论文空白/404 |
| BUG-037 | S2  | P2        | 已修复 | 启用减少动画（prefers-reduced-motion: reduce）时引用高亮不可见，普通用户正常 |
| BUG-038 | S1  | P2 / P4   | 已修复 | 旋转页 90°/270° 引用框跨栏，180° 正常（B03-03） |
| BUG-039 | S1  | P2        | 已修复 | 阅读页放大后 PDF 左侧内容不可见，横向滚动条无法回到左侧 |

**统计**：38 条 · 已修复 36 · 不修复 2（BUG-012、BUG-030）· 待修复 0

级别：**S0** 主链断（演示走不通）· **S1** 验收不达标 · **S2** 体验或契约一致性
（S = Severity，与分工编号 P1–P7 区分；归属列的 P3/P4 才是人）

状态：待修复 / 已修复 / **不修复（接受风险）**。（不修复 = 例会已决定承担该风险，需写明前提与后果；原「待确定」的 BUG-015 经组长核实属实，已转「待修复」并已复测通过）

---

## 明细

### BUG-001 · 上传页没有上传动作（S0 · P3 · 已修复）

- **版本**：`8ecb98c`
- **现象**：选完 PDF 只显示绿字「文件格式正确」，没有上传按钮，也不发请求。
- **复现**：选 `demo-10p.pdf` → 看页面 + F12 Network。
- **影响**：演示第 2 步走不通；F1-01 界面层无法验证。

---

### BUG-002 · 响应泄露磁盘绝对路径（S1 · P4 · 已修复）

- **版本**：`8ecb98c`
- **现象**：上传响应带出 `data.path`（服务器盘符路径）。
- **复现**：`curl -X POST /api/papers -F "file=@demo-10p.pdf"`。
- **影响**：泄露目录结构；违反建表 SQL「禁止对外暴露」。

---

### BUG-003 · 上传响应字段不符契约（S1 · P4 · 已修复）

- **版本**：`8ecb98c`
- **现象**：`POST /api/papers` 响应缺 `pageCount`、`createdAt`，多 `size`、`path`（列表接口字段正确，仅上传接口不符）。
- **复现**：上传任意 PDF 后看响应体，对照契约 `PaperDetail`。
- **影响**：前端按契约取值会拿到 `undefined`。

---

### BUG-004 · `.pdf` 后缀 + docx 内容被入库（回归）（S1 · P4 · 已修复）

- **版本**：`8ecb98c`／复现于 `410ed69`，修复于 `03ca4b8`
- **现象**：`upload()` 只做后缀校验，已有的 `isPdf()` 定义后未被调用；`03ca4b8` 恢复文件头校验后已修。
- **复现**：上传 `2026数据结构基础实验.pdf`（前 8 字节 `50 4B 03 04` 即 `PK`）→ 修复前 200 入库；**修复后复测 400 / `1002`**，正常 PDF 仍 200。
- **影响**：脏数据入库；该文件必然解析失败；F1-04 曾由通过回退为不通过。

---

### BUG-005 · 超 50MB 返回 5000 而非 1003（S2 · P4 · 已修复）

- **版本**：`8ecb98c`
- **现象**：上传 51MB PDF 返回 `5000 服务器内部错误`，而非契约规定的 `1003 文件超过 50MB`。
- **复现**：`curl -i -X POST /api/papers -F "file=@big.pdf"`。对照：同内容的 48MB 文件返回 `code=0`，证明与内容无关，只取决于大小。
- **影响**：无法区分「文件太大」和「服务崩了」，用户不知道该改什么。

---

### BUG-006 · 页数/切片数写死 15/128（S1 · P4 · 已修复）

- **版本**：`8ecb98c`
- **现象**：解析完成后 `pageCount` 恒为 15、`chunkCount` 恒为 128，与文件无关。
- **复现**：上传 10 页的 `demo-10p.pdf`，4 秒后 `GET /api/papers/4`，返回 `pageCount:15`、`chunkCount:128`。
- **影响**：列表页数全部错误；F1「10 页 PDF」验收无法证明；切片数失真。

---

### BUG-007 · 无访问日志（S1 · P4 · 已修复）

- **版本**：`8ecb98c`
- **现象**：发请求后控制台只有启动日志和首次请求的懒加载初始化，没有路径、文件名、状态码。
- **复现**：启动后上传任意 PDF，翻控制台日志，找不到这次请求的任何记录。
- **影响**：出问题无法定位请求/文件/错误；`#23`「运行日志可查」不达标。

---

### BUG-008 · 解析失败原因只写 `unknown error`（S1 · P4 · 已修复）

- **版本**：`7d39ee8`
- **现象**：`parseError` 只有 `unknown error`，看不出是连不上 AI 还是超时；`410ed69` 起按异常类型分别写入「连接超时 / 解析超时：AI 服务未在 N 秒内响应 / 连接被拒」。
- **复现**：停掉 AI 服务（8000 无监听）后上传任意 PDF，`GET /api/papers/{id}` → 修复前 `parseError:"unknown error"`，修复后为可读中文原因。
- **影响**：用户与测试无法定位故障；`#13` 失败路径不可观测。

---

### BUG-009 · `.docx` 后缀被接口接受（S2 · P4 + P7 · 已修复）

- **版本**：`7d39ee8`
- **现象**：后缀 `.docx`、内容却是合法 PDF 的文件被接受并入库（HTTP 200，`id=6`）；`410ed69` 起按后缀校验，非 `.pdf` 一律拒。
- **复现**：`curl -F "file=@not-a-pdf.docx" /api/papers` → 修复前 200；修复后 400 / `1002`。
- **影响**：前端按后缀拦、接口按内容放行，两层不一致；口径已定：**接口按后缀拒**（与 F1-02 判据一致）。

---

### BUG-010 · 解析超时（25s 上限 vs 实际 60s+）（S0 · P4 · 已修复）

- **版本**：`7d39ee8`
- **现象**：上传后解析必然失败，`parseError=request timed out`、`chunkCount=0`，文献不可提问（DB `created_at`→`updated_at` 实测 **25.0 秒**）。
- **复现**：上传 20 页中文论文（1.88 MB），轮询 `GET /api/papers/{id}` 直至 `failed`。
- **影响**：同一文件 AI 直连解析需 60 秒以上（65 片），后端上限 25 秒（`ParseService.java:64`）→ 必然超时；F1-10 与 F3 正例全部不可测。`410ed69` 起超时可配（默认 180 秒），复测通过。
- **说明**：本条曾与「无头浏览器渲染卡住」混淆，后者经真机复核为误判并撤回，编号腾出后用于本条。

---

### BUG-011 · 上传时间早 8 小时（S2 · P4 · 已修复）

- **版本**：`master`（容器化）
- **现象**：后端 `to_char(created_at, ...)`（`PaperController.java:60`／`:194`）按**数据库会话时区**渲染，容器 JVM 为 UTC，故渲染成 UTC 且**返回字符串不带时区偏移**，前端只能原样显示。
- **复现**：容器化启动后上传任意 PDF。DB `created_at` 为 `2026-11-06 16:05:58+08`（存得对），接口返回 `2026-11-06T08:05:58`；同一行 `session=UTC` 下渲染即 08:05:58；`backend` 容器 `date` 为 UTC、`postgres` 为 CST。
- **影响**：列表时间全部偏差 8 小时；跨时区部署更混乱。
- **修法**：`to_char(created_at AT TIME ZONE 'Asia/Shanghai', ...)` 或返回带 `Z` 的完整 ISO 交前端转换；**禁止前端硬加 8 小时**。
- **复测**：`PaperController.java:36` 已改为 `to_char(created_at AT TIME ZONE 'Asia/Shanghai', ...)`；接口返回与库内时间一致、带时区语义，2026-11-07 复测通过。

---

### BUG-012 · 容器无模型，解析必失败（且假健康）（S1 · P6（主）/ P5 · 不修复）

- **版本**：`master`（容器化）
- **现象**：`EMBEDDING_FAILED — couldn't connect to hf-mirror.com ... not in cached files`。成因：`ai-service/Dockerfile` 无模型预下载 + `hf-cache` 命名卷新建为空 + `embedder.py:15` 先试本地缓存、`:18` 回落联网。
- **复现**：`docker compose up -d` 后上传 PDF，`GET /api/papers/{id}` → `failed`；`docker compose exec ai-service ls /root/.cache/huggingface` 为空；本机能跑只因卷里已有 4.3G 模型。
- **影响**：主链断在解析，演示第 3 步之后不可用。
- **附加风险**：`main.py:32` 预热失败不阻塞启动，容器恒定显示 healthy 而模型不可用——**`docker compose ps` 全绿不代表能用**；需给 `/internal/health` 增加 `model_ready` 字段并以其判 healthcheck。
- **处置（D13 站会，2026-11-08）**：**接受风险、不修**。理由：答辩与测试统一使用 P1 笔记本，其 `hf-cache` 卷内已含 4.3 GB 模型。
- **前提（必须遵守）**：**不清卷、不换目录**——compose 项目名随目录变化会新建空卷，届时模型又会缺失；`docker compose down -v` 同样会删卷。
- **后果**：干净环境（新机器 / 新目录 / 清卷后）首次上传必失败；换机演示前需先拷模型或预热。

---

### BUG-013 · nginx 不认 `.mjs`，阅读页白屏（S1 · P6 · 已修复）

- **版本**：`master`（容器化）
- **现象**：`pdf_worker_min-*.mjs` 被 nginx 以 `application/octet-stream` 返回，浏览器按 ES 模块规范拒绝执行，pdf.js 降级 fake worker 后渲染失败。nginx 1.31.8 的 `mime.types` 只有 `js`、没有 `mjs`，落到 `default_type`。
- **复现**：容器起全栈后打开任意论文阅读页；`curl -I http://localhost:8081/assets/pdf.worker.min-*.mjs` → `200 / application/octet-stream`；F12 Console 报 `Expected a JavaScript module script but the server responded with a MIME type of "application/octet-stream"`；同一 id 的 `/file` 接口返回 200 / `application/pdf`。
- **影响**：容器环境阅读链路整体不可用（F2 组不可演示）；前端提示误报「无法连接到服务器」（文案问题并入本条）。
- **修法**：`frontend/nginx.conf` 加 `include mime.types` + `types { application/javascript mjs; }`，**前端代码零改动**（`50fa38e`，合并提交 `e451dd9`）。
- **复测（2026-11-08）**：`frontend/nginx.conf` 已含 `mjs`；8081 打开论文阅读页正常渲染，Console 无 `non-JavaScript MIME type` 报错。

---

### BUG-015 · `file_path` 存绝对路径，换环境读不到（S2 · P4 · 已修复）

- **版本**：`master`（容器化）
- **现象**：`papers.file_path` 存的是绝对路径（`PaperController.java:174` 写入 `target.getAbsolutePath()`），切换运行方式后旧记录文件不可读：宿主机为 `C:\...\backend\uploads\...`，容器内为 `/app/uploads/...`。
- **复现**：手工运行后端时上传若干论文 → 切到容器运行（共用同一 postgres 卷）→ 点开这些论文报「打不开这份文献」。
- **影响**：同一数据库切换运行环境后旧数据不可用。
- **修法**：只存文件名 `savedName`，读取时 `Paths.get(uploadDir, savedName)`；老数据迁移 `UPDATE papers SET file_path = regexp_replace(file_path, '^.*[\\/]', '');`。
- **复测**：`PaperController.java:173` 入库改写 `savedName`，读取走 `resolveFile()`；新上传记录为文件名形式、`/file` 返回 200，2026-11-07 复测通过。旧记录需跑迁移 SQL。

---

### BUG-016 · `apiKey` 未转发，用户 Key 不生效（S1 · P4 · 已修复）

- **版本**：`master`（本地 + 容器）
- **现象**：`QaController.java:79-82` 组装转发请求时只带 `paperId/question/topK/maxCitations`，把 `apiKey` / `baseUrl` / `model` 丢了，实际用的是服务端 `.env`。
- **复现**：传假 Key 仍正常作答：`-d '{"paperId":13,"question":"…","apiKey":"sk-fake"}'` → 修复前 HTTP 200；**修复后应为 400 / `3003 AI_SERVICE_AUTH_ERROR`**，`message` 能看出是 Key 问题。
- **影响**：用户自己填的 Key 永远不生效，会认为功能是假的；契约 1.0.2 已定义该字段。
- **验收**：假 Key → 400/3003；真 Key 生效；密钥不落库/不写日志/不回显；不传 Key 走 `.env` 兜底；前端提示「API Key 无效，请到设置页检查」，不得显示成网络错误或解析中。
- **复测（2026-11-07）**：假 Key `sk-fake` → `HTTP 400` + `{"code":3003,"message":"API Key 无效，请到设置页检查"}`；真 Key 正常作答；`QaController.java:84-86` 已 `putIfPresent` 三个字段；`ErrorCode.java:15` 已定义 3003（http 400）。

---

### BUG-017 · `/api/search` 降级时缺 `degraded` / `cached` 标记（S1 · P4 · 已修复）

- **发现**：2026-11-10 · P7 李义朋 · F5-06（断网降级）实测
- **现象**：断网后 `GET /api/search?keyword=attention&source=arxiv` 返回 `HTTP 200`、`{"code":0,"data":{"total":0,"items":[]}}`，**无 `degraded` 字段**。
- **契约要求**（`01-api-contract.yaml` 1.1.0，第 166–169 行）：
  - 外部请求超时 → 返回已拿到结果 + `data.degraded=true`，不得 500
  - 无结果且外部不可达 → 空列表 + `data.degraded=true`
  - 命中 Redis 缓存 → `data.cached=true`
- **根因**：`SearchController.java:57-64` 的两个 catch 分支只塞了 `total=0`、`items=[]`，未写 `degraded`；`cached` 字段全文件不存在（缓存属 #43，未交付）。
- **影响**：前端无法区分「该关键词确实没结果」与「网络不可达/上游超时」，只能统一提示“没找到”，用户会误以为搜错了词；也无法提示“已使用缓存”。
- **修法**：两个 catch 分支加 `data.put("degraded", true)`；成功路径加 `data.put("degraded", false)`；#43 交付后补 `cached`。
- **关联用例**：F5-06（已通过）、F5-07（已通过）
- **修复**：`8dd04db`（11-10 13:05，P4）检索降级返回 `degraded`/`cached` 标记，arXiv 连接超时重试一次。
- **复测（2026-11-11）**：清空 Redis 缓存 + 断网 + 未搜过的关键词 `quantum error correction survey` → `HTTP 200`、0.04s、`{"total":0,"items":[],"degraded":true,"cached":false,"message":"外部数据源不可用"}`；不 500、不挂起，通过。

---

### BUG-018 · 检索缓存提示时间为 UTC，比北京时间慢 8 小时（S2 · P6 · 已修复）

- **发现**：2026-11-11 · P7 李义朋 · F5-07（检索缓存）实测
- **现象**：第二次搜索命中缓存，返回 `message": "离线缓存（更新时间 2026-11-11 08:02:43）"`，而实测时刻为北京时间 **16:02**，正好差 8 小时。
- **根因**：`SearchController.writeCache()` 用 `LocalDateTime.now()` 取 JVM 默认时区，容器内为 UTC；与 BUG-011（上传时间差 8 小时）同类。
- **影响**：用户看到“更新于 08:02”，会误以为缓存是 8 小时前的旧数据，从而反复刷新，抵消缓存的意义。
- **修法**：改用 `LocalDateTime.now(ZoneId.of("Asia/Shanghai"))`，或统一在容器注入 `TZ=Asia/Shanghai`。
- **修复**：`510a874`（11-11 11:53，P4）缓存时间改用 `ZonedDateTime.now(ZoneId.of("Asia/Shanghai"))`，提示从 `data.message` 移到**顶层 `message`**，缓存 key 按分页隔离。
- **复测（2026-11-12）**：搜两次同词，第二次顶层 `message` = 「离线缓存（更新时间 2026-11-12 18:58:18）」，与本机时间 18:58:18 **偏差 0 分钟**；`cached=true`、`degraded=false`，通过。
- **关联用例**：F5-07

---

### BUG-019 · `chunks.bbox_mode` 列未创建，问答全部 3001（S0 · P6 · 已修复）

- **发现**：2026-11-11 · P7 李义朋 · F6-01 实测（对 paperId=54 提问）
- **现象**：`POST /api/qa/ask` 返回 `{"code":3001,"message":"AI 服务调用失败","data":null}`；ai-service 日志：
  `psycopg.errors.UndefinedColumn: column "bbox_mode" does not exist`，SQL 中含 `SELECT ... bbox_x0, bbox_y0, bbox_x1, bbox_y1, bbox_mode, ...`。
- **根因**：`docs/契约/03-数据库表结构.sql` 第 110 行定义了 `bbox_mode TEXT CHECK (bbox_mode IN ('precise','block'))`，但存量库迁移语句在第 133 行是**注释状态**，未执行；实际 `chunks` 表只有 13 列，无 `bbox_mode`。
- **为什么没早发现**：写入侧 `ai-service/app/db/chunks.py` 有 `_has_bbox_mode_column()` 兜底（列不存在时只写 bbox_*），因此**解析一直正常**；读取侧 `RAG.py:38` 无兜底，一旦提问即整条 SQL 报错。
- **影响**：**问答主链路完全不可用**（所有论文、所有问题均 3001），且前端只显示“AI 服务调用失败”，难以定位。
- **修法**：执行迁移 `ALTER TABLE chunks ADD COLUMN IF NOT EXISTS bbox_mode TEXT CHECK (bbox_mode IN ('precise','block'));`；并把 `docs/03` 中的迁移语句从注释改为正式部署步骤，启动自检增加列检查。
- **关联用例**：F6-01/02/03/05（全部测不了）、F5-10（复测受影响）
- **修复**：`e7b8203`（11-11 12:22，P6）将 `docs/03:133` 的迁移语句从注释转正；测试环境执行 `ALTER TABLE chunks ADD COLUMN IF NOT EXISTS bbox_mode TEXT CHECK (bbox_mode IN ('precise','block'));` 后列已存在。
- **复测（2026-11-12）**：对 paperId=53 提问返回 `code=0`，`citations[].bboxX0~Y1` 有 0–1 归一化数值，ai-service 日志无 `UndefinedColumn`；`bboxMode` 为 null（该论文解析于补列前，属预期，需重新解析后才能验证 mode）。

---

---

### BUG-020 · papers 列表与详情返回字段与契约不一致（S2 · P4 · 已修复）

- **发现**：2026-11-18 · P1 契约逐字段对账（#54）
- **现象**：
  - `GET /api/papers` 列表项实测只有 `id/title/filename/pageCount/parseStatus/source/createdAt`，**缺契约声明的 `doi` / `arxivId` / `externalUrl`**；同时**多返回 `parseStatus`**（契约的 `Paper` 未定义该字段）
  - `GET /api/papers/{id}` 详情**多返回 `fileSize` / `parseError`**，契约的 `PaperDetail` 未定义
- **影响**：前端只能靠"猜"字段；契约与实现对不上，交接和后续改字段都会踩坑（Alpha 的 BUG-003 同类问题）
- **修法**：二选一，别两头改
  1. 契约 1.3.1 补 `parseStatus`（列表项）、`fileSize`、`parseError`，同时明确 `doi/arxivId/externalUrl` 列表项不返回
  2. 或让实现补齐三个来源字段
- **建议**：走第 1 条（列表页确实不需要 doi/arxivId，契约应当描述现实）

---


- **修复（2026-12-01）**：契约升 **1.3.5-frozen** 按实现校正，代码不改：
  · `Paper`（列表项）新增 `parseStatus` 并进 required
  · `Paper` 移出 `doi` / `arxivId` / `externalUrl`，下移到 `PaperDetail`
  · `PaperDetail` 新增 `fileSize`、`parseError`

### BUG-021 · 检索超时 10 秒与实际链路冲突，导致检索必然降级（S1 · P4 · 已修复）

- **发现**：2026-11-18 · 用户反馈"只有缓存过的关键词有结果"
- **现象**：`curl` 实测直连 arXiv 一次 **9.19 秒**；后端 `app.search.timeout-seconds=10` 且拆成 **两次各 5 秒**，两次都超时 → 全部返回 `degraded=true` + 空列表；只有命中 Redis 缓存的关键词才出结果（如 attention）
- **根因**：超时预算按"境外接口 <5 秒"估的，与校园网实际链路不符
- **修法**：`docker-compose.yml` 增 `APP_SEARCH_TIMEOUT_SECONDS: 30`（每次尝试 15 秒），实测 science 3.4s / agriculture 0.6s / remote sensing 1.1s 恢复
- **待办**：契约 1.3.1 补「检索外部源超时 30 秒、单次尝试 15 秒」，并写明依据
- **修复**：`c7c95af`（11-18）

---


- **修复（2026-12-01）**：代码侧 `c7c95af` 已把超时改 30 秒；契约 1.3.5 把「单次外部请求 10 秒」改为**整体 30 秒 / 单次 15 秒**，并写明依据（arXiv 单次实测 9.19 秒，原 10 秒预算拆两次各 5 秒必然降级）。本单关闭。

### BUG-022 · citations 缺 readingOrder，契约 1.3.0 新增字段未实现（S2 · P5 · 已修复 · 2026-11-27 回归）

> **回归（2026-11-27）**：`citations[]` 已含 `readingOrder` 字段（paper 70 响应验证，值可为 `null`）；B13-02 ① 通过。

- **发现**：2026-11-18 · P1 契约逐字段对账（#54）
- **现象**：实测 `citations[]` 只有 8 个字段：`page/snippet/chunkId/bboxX0~Y1/bboxMode`，**没有 `readingOrder`**
- **根因**：契约 1.3.0 已冻结该字段（`#52`），但实现侧在 `#86`（引用片段与 reading_order 落库）尚未开工，属排期未到
- **影响**：契约声明了但实现没有 → 若前端此时依赖该字段会拿到 undefined
- **修法**：随 `#86` 落地；在此之前前端**不得**依赖 `readingOrder`（契约已写明可空）
- **状态更新（2026-11-23）**：`#81`（`afdcba6`）已把 `RAG._build_citations` 的 `readingOrder` 补上，**代码侧已修**；但 `chunks.reading_order` 这一列全仓没人建（见 **BUG-027**），所以实际取值恒为 `null`。等 BUG-027 补列并重解析后，本单才真正关闭

---

### BUG-023 · `bboxMode` 按版面类型定值，与 B03 验收互斥（S2 · P1（契约） · 已修复）

- **发现**：2026-11-20 · P1 林子航 · 需求卡交叉复核（B01 vs B03）
- **现象**：同一套文档里两条互斥的验收：
  - 契约 1.3.0 的 `bboxMode` 描述 + B01 验收第 4 条：**双栏页一律 `block`，不得冒充 `precise`**
  - B03 验收第 1 条：**双栏论文 10 题 `bboxMode=precise` 命中 ≥7**
  - 按 1.3.0 口径实现，B03 命中率**恒为 0**——这条验收不可达
- **根因**：`bboxMode` 一开始按**版面类型**（单栏/双栏）定值，而 B03 要的是**框精度**（是否框住那一段、是否跨栏）。维度选错了，不是实现出错
- **影响**：若不改，P2 做 B03 时要么违反契约，要么交不出验收；Review 时两边都能"有理"
- **修法**：契约升 **1.3.1-frozen**，把 `bboxMode` 定义从版面类型改为精度：`precise` = 框覆盖目标段落且不跨栏；`block` = 多块并集 / 跨栏；`null` = 无坐标。单栏双栏不再直接决定取值
- **连带**：B01 验收第 4 条改为精度口径（重排后给不出栏内段落框就如实标 `block`）；`docs/契约/01-api-contract.yaml`、`契约1.3.0-评审要点.md` 第七节同步；**前端不改**（本来就只按三态切样式）
- **复核结论**：Alpha 的「双栏 65/65 全 `block`」在 1.3.0 口径下**合规**，不算缺陷，不单列 Bug
- **修复**：P1 契约 `1.3.1-frozen`（2026-11-20），例会通报，不等回执

---

### BUG-024 · `/api/explain` 不校验论文归属，跨用户可读到他人标题与正文片段（S1 · P4 · 已修复 · 2026-11-27 回归）

> **回归（2026-11-27）**：重建 backend 后，A 用 B 的 `paperId=69` 调 `/api/explain` → **HTTP 404 + 2001**；A 用自己的论文仍 200 正常；I-06 通过。

- **发现**：2026-11-23 · P1 林子航 · 拉取 #74/#75 提交后代码审查

- **现象**：`#75`（qa + explain + import 三处过滤）已提交 `098b4fc`，但**实际只做了 qa 与 import**：

  - `ExplainController.java` 全文**没有任何 `JdbcTemplate` / `UserContext` 引用**（逐行核对，零命中）
  - 它把前端传来的 `paperId` **原样转发**给 ai-service
  - `ai-service/app/routers/explain.py:38` → `select title from papers where id = %s`
  - `ai-service/app/routers/explain.py:53` → `select content from chunks where paper_id = %s` —— **两处都无 user 维度**

- **可复现路径**：登录用户 A 在划词浮层里传 B 的 `paperId` → 走 `/api/explain` → ai-service 取 B 的标题与匹配到的 chunk 正文拼成上下文 → 译文/释义里带出 B 的论文内容

- **违约点**：契约 1.3.0 `x-conventions.authz` 把**划词解释**明确列为 6 处之一，要求越权一律 **2001 / HTTP 404**，且「越权响应不得携带他人任何业务字段，连标题都不许回显」。当前实现把标题直接喂进模型，泄露面比回显更大

- **根因**：`#75` 的验收是「三处过滤」，但 explain 这一处在 backend 侧没有库访问，容易被当成"无需过滤"跳过；真正的库访问在 ai-service，跨进程后没人认领

- **修法（二选一，建议第 1 条）**：

  1. `ExplainController` 拿到 `paperId` 后先 `SELECT 1 FROM papers WHERE id = ? AND user_id = ?`，查不到直接抛 `PAPER_NOT_FOUND`（2001），再转发
  2. 或把 `userId` 一并传给 ai-service，由 `_load_context` 带 user 条件查

- **附带**：不传 `paperId` 的划词（纯文本翻译）不受影响，**该路径不要一刀切成 401**

- **实测确证（2026-11-24，容器内跑通）**：起 Docker 后建了一个探针账号 `probe_check_01`（id=2，名下 0 篇文献），拿它的令牌做两个对照：

  | 请求                                       | 结果                                                                      | 是否符合契约   |
  | ---------------------------------------- | ----------------------------------------------------------------------- | -------- |
  | `GET /api/papers`（用户 2）                  | `total=0`                                                               | ✅ 隔离生效   |
  | `GET /api/papers/50`（用户 2 读用户 1 的论文）     | **2001 / HTTP 404**                                                     | ✅ 隔离生效   |
  | `POST /api/explain` + `paperId=50`（用户 2） | **code=0 / HTTP 200**，返回的释义里写着「在**本文语境中**，它可能作为融合地理矢量与遥感影像的特征提取或决策模型组件」 | ❌ **越权** |

  第三行是关键：`id=50` 是用户 1 的《开放地理矢量与遥感影像的决策级融合……》，用户 2 名下没有任何文献，却拿到了由**别人的论文标题与正文**推出来的释义。**不是理论风险，是当场复现**。而同一批改造里 `papers` 三处都做对了，唯独 explain 漏掉——说明漏的原因是"忘了"，不是"不会"。

- **关联**：`#75`、BUG-025

---

### BUG-025 · `ai-service:8000` 对外发布且 `/internal/*` 无鉴权，可绕过 backend 全部校验（S1 · P6 · 已修复 · 2026-11-29 回归）

> **回归（2026-11-29）**：`docker-compose.yml` 只发布 `8081:80`，`8000` 映射已注释、`5432`/`6379`/`8080` 已移除；实测四端口全部拒绝，`8081` 返回 200 且 `/api/papers` 经 nginx 反代可达。

- **发现**：2026-11-23 · P1 林子航 · 审查多用户隔离时顺带核对部署面
- **现象**：`docker-compose.yml` 里 `ai-service` 有 `ports: "8000:8000"`，而 `/internal/*`（parse / qa / explain / papers）**没有任何鉴权**，契约 02 也未约定内部令牌
- **影响**：宿主机（含同网段）直接 `POST http://<host>:8000/internal/explain {"paperId": <别人的>}`，即可绕过 backend 的全部校验（文本长度、mode、越权 2001）读他人标题与 chunk 正文。Beta 加了多用户隔离后，这条从"调试方便"升级成**隔离的旁路**
- **性质**：Alpha 就存在，非本次提交引入，但本次提交让它的后果变严重
- **修法（二选一，建议第 1 条）**：
  1. 去掉 `8000:8000` 发布，只让 compose 网络内可达（backend 走 `http://ai-service:8000` 不受影响）；调试需要时临时 `docker compose port`
  2. 或内部加共享令牌：compose 注入 `INTERNAL_TOKEN`，两边比对，缺失/不符回 3003
- **顺带**：若保留发布，至少在 `docs/部署` 里写明"8000 不得暴露到公网"

---

### BUG-026 · `UserContext` 未设置时静默回退 user 1，登录态切换后会变成越权而非报错（S2 · P4 · 已修复 · 代码已改；默认未启用）

> **注**：代码已修（`134d0e3`），但 compose 未设 `AUTH_ENFORCE`，默认仍不启用；I-08 实测无 token 仍 200，待部署开启后复测。

- **发现**：2026-11-23 · P1 林子航 · 同上

- **现象**：`UserContext.currentUserId()` 在 ThreadLocal 为空时**返回 `1L`**（`UserContext.java:16`），不抛异常、不打日志

- **当前为何不出事**：`app.auth.enforce=${AUTH_ENFORCE:false}` 默认 false，未登录请求本来就该按用户 1 走，Alpha 存量的 12 篇也都在 user_id=1 名下，行为与改造前一致，**无回归**

- **风险**：一旦把 `AUTH_ENFORCE` 打开（#72 注册登录落地后必然要开），任何漏过 JwtFilter 的请求（白名单 URI 精确匹配、加 context-path、`@Async` 线程、将来新增的路径）都会**静默变成用户 1**——不报错、不拦截，直接把别人的数据当自己的读

- **附带**：`JwtFilter.shouldNotFilter` 用 `request.getRequestURI()` 精确比对 `/api/auth/register`、`/api/auth/login`，末尾带斜杠或前面有 context-path 时白名单失效，会把注册/登录也 401 掉

- **修法**：

  1. 回退值改成"按配置"：`enforce=false` 时回退 1（保持兼容并 WARN 一行）；`enforce=true` 时直接抛 `AUTH_TOKEN_INVALID`（6002）
  2. 白名单改用 `endsWith` 或 `AntPathMatcher`

- **判据**：`AUTH_ENFORCE=true` 后，不带 `Authorization` 头请求 `/api/papers` 必须回 **401 / 6002**，而不是返回用户 1 的列表

- **修复**：`134d0e3`（11-24，P4）两条都照修法做了，逐行核对如下：

  - `UserContext.currentUserId()` 改为 ThreadLocal 为空时**抛 `BizException(AUTH_TOKEN_INVALID)`**，不再静默返回 1
  - `JwtFilter` 在 `enforce=false` 且无令牌时**显式** `UserContext.set(1L)` 并打一条 `WARN`（日志里能看见"按 legacy 用户 1 处理"），把隐式兜底摊到明面上
  - `shouldNotFilter` 改用 `getServletPath()` 并剥掉末尾斜杠，白名单不再被 `/api/auth/login/` 或 context-path 打穿

- **实测核验（2026-11-24，Docker 起后补做）**：临时注入 `AUTH_ENFORCE=true` 重启 backend，逐条对判据：

  | 请求                            | 实测                      | 契约要求       | 结论   |
  | ----------------------------- | ----------------------- | ---------- | ---- |
  | 无令牌 `GET /api/papers`         | **6002 / HTTP 401**     | 6002 / 401 | ✅ 通过 |
  | 无令牌 `GET /api/auth/me`        | **6002 / HTTP 401**     | 6002 / 401 | ✅ 通过 |
  | `POST /api/auth/login`（白名单）   | 400（参数问题），**未被 401 挡**  | 不应 401     | ✅ 通过 |
  | `POST /api/auth/login/`（带尾斜杠） | 404「接口不存在」，**未被 401 挡** | 不应 401     | ✅ 通过 |

  即：`AUTH_ENFORCE=true` 后，不再有任何请求会静默落到用户 1。**本单实测关闭。**（测完已把 `AUTH_ENFORCE` 恢复默认 false）

---

### BUG-027 · `chunks.reading_order` 全仓没有建列语句，#81 的写入永远落不了库（S1 · P6 （S1 · P6 · 已修复 · 2026-11-27 回归）

> **回归（2026-11-27）**：补齐 `reading_order` 列并重建 ai-service 后，paper 71 的 `reading_order` 有值、0 起、同页单调不减；**B01-03 / B05-01 / B13-02 全部回归通过**。

- **发现**：2026-11-23 · P1 林子航 · 查看 `#81`/`#87`/`#88` 提交
- **现象**：`#81`（`afdcba6`）把 `reading_order` 的写法做齐了——`chunker.py` 产出、`chunks.py` 按列存在与否动态拼 INSERT、`RAG.py` 探测列后 `as reading_order` 输出、`_build_citations` 回填 `readingOrder`。**独独缺列**：
  - `docs/契约/03-数据库表结构.sql` 的 `chunks` 建表里**没有** `reading_order`（全仓 grep，只命中代码与 `01-api-contract.yaml:867` 的那句 DDL 注释）
  - `scripts/migrate-users-1.1.0.sql` 只补了 `users` 表与 `papers` 外键，**没补** `chunks.reading_order`
  - 因此 `_has_column(cur, "reading_order")` 恒为 False → 每次解析都走「列不存在，跳过」分支 → 入库恒 NULL → `citations[].readingOrder` 恒为 `null`
- **为什么又踩一次**：与 BUG-019（`bbox_mode` 缺列）**同一型**。这次代码侧学乖了（探测列、没列就跳，不会像 BUG-019 那样整条 SQL 炸），但**列本身仍没人建**，于是从"报错"变成"静默为空"——更难发现
- **影响**：① 契约 1.3.0 声明的 `chunks.reading_order` 与 `citations[].readingOrder` 实际永远拿不到值（BUG-022 从"没实现"变成"实现了但恒 null"）；② **B02 的「当前栏判定」按验收要看阅读顺序里最后可见的块**，没数据就退化成按页判定，等于 B02 白做；③ `#82`（`check_reading_order.py` 基线回归）无从验收
- **修法（两处都要，缺一不可）**：
  1. `docs/契约/03-数据库表结构.sql` 的 `chunks` 建表加 `reading_order INT`（契约 01 的口径：页内从 0 起、可空）
  2. `scripts/migrate-users-1.1.0.sql`（或另起 `migrate-reading-order-1.3.0.sql`）加 `ALTER TABLE chunks ADD COLUMN IF NOT EXISTS reading_order INT;`
- **实测确证（2026-11-24，容器内 `\d chunks`）**：`chunks` 现有 13 列——`id / paper_id / chunk_index / page / content / char_count / token_count / bbox_x0~y1 / embedding / created_at / bbox_mode`，**确实没有 `reading_order`**。BUG-027 由「静态推断」升级为「运行环境确证」
- **关联**：`#81` `#87` `#88` `#82`、BUG-019、BUG-022

---

### BUG-028 · 存量库从未执行 1.1.0 迁移，`users` 表不存在 → 注册/登录全部 500（S0 · P6 · 已修复）

- **发现**：2026-11-24 · P1 林子航 · 起 Docker 后实测 auth 链路

- **现象**：

  - `docker compose exec postgres psql -c "\d users"` → **`relation "users" does not exist`**
  - `pg_constraint` 里查不到 `fk_papers_user` → 外键也没建
  - `POST /api/auth/register` → **HTTP 500，`{"code":4001,"message":"数据库访问异常"}`**
  - `POST /api/auth/login` → 同样 500 / 4001

- **根因**：`docs/契约/03-数据库表结构.sql` 只挂载为 `docker-entrypoint-initdb.d/01-schema.sql`，**仅在数据目录为空时执行**；存量库（`papermind_pgdata` 卷）永远走不到。P6 另写了 `scripts/migrate-users-1.1.0.sql`，但**这个环境里没人跑过**——`#88`「存量库实测」关单了，实测的显然不是这台开发库

- **影响**：**注册/登录完全不可用**（S0 级：Beta 出口条件「登录多用户」直接卡死）。而且前端 `#70` 路由守卫上线后会一片空白

- **修复（2026-11-24 已执行）**：`Get-Content scripts/migrate-users-1.1.0.sql -Raw | docker compose exec -T postgres psql -U papermind -d papermind`，输出 `CREATE TABLE / INSERT 0 1 / setval 1 / UPDATE 0 / DO`，全部成功。迁移后实测：

  | 步骤                        | 结果                                                                  |
  | ------------------------- | ------------------------------------------------------------------- |
  | `users` 表                 | ✅ 建成，只有 `id=1 legacy`（`password_hash='!disabled'`，不可登录）             |
  | `fk_papers_user`          | ✅ 外键存在（`contype=f`）                                                 |
  | `POST /api/auth/register` | ✅ code=0，返回 token，`expiresAt=2026-11-25T07:41:35+08:00`，`user.id=2` |
  | `GET /api/auth/me` 带令牌    | ✅ 200，返回 `id=2 / username / createdAt`                              |
  | 重复注册同名                    | ✅ **6003 / HTTP 400**                                               |
  | 正确密码登录                    | ✅ 200 + token                                                       |
  | 错误密码登录                    | ✅ **6001 / HTTP 401**                                               |
  | 不存在用户登录                   | ✅ **6001 / HTTP 401**（与密码错同一个码，防探测）                                 |

  `setval` 那步验证到位：legacy 占 id=1，新注册拿到 **id=2**，没有撞号。

- **仍需做的事（流程，不是代码）**：

  1. 把「存量库要单独跑迁移」写进部署手册与出口条件检查单，**新环境起完必须核一次 `\d users`**
  2. 探针账号 `probe_check_01` 已删，`users` 里只剩 `legacy` 一行
  3. 建议在 `StartupChecker` 里加一条：启动时若 `users` 表缺失就 WARN 打印迁移命令（跟 BUG-019 的教训一致——缺列/缺表要能自检出来）

---

### BUG-029 · 数据库异常被错报成 4001 `STORAGE_ERROR`（文件存储失败），文案与码位语义不符（S2 · P4 · 已修复 · 2026-11-27 回归）

> **回归（2026-11-27）**：空库 + 临时后端（`SPRING_DATASOURCE_URL` 指向 `pm_migtest`），`POST /api/auth/register` → `{"code":5001,"message":"服务暂时不可用，请稍后重试"}` + **HTTP 500**；不再返回 4001。

- **发现**：2026-11-24 · P1 林子航 · 上面那条 500 的响应
- **现象**：`GlobalExceptionHandler.handleDb()` 把 `DataAccessException` 统一映射成 `ErrorCode.STORAGE_ERROR`，返回 **4001 /「数据库访问异常」/ HTTP 500**
- **违约点**：契约 1.0.0 里 **4001 = `STORAGE_ERROR` =「文件存储失败」**，是给上传落盘用的。数据库异常复用它，会有两个后果：
  1. **前端按契约做映射时会把"数据库挂了"显示成"文件存储失败"**，用户以为是自己 PDF 的问题，排查方向直接被带偏
  2. 4001 从此一码两义，日志与告警没法区分「磁盘/卷挂了」和「SQL 报错」
- **实测证据**：`POST /api/auth/register` 在 `users` 表缺失时返回 `{"code":4001,"message":"数据库访问异常"}` —— 一个"注册失败"却报"存储错误"
- **修法（建议第 1 条）**：
  1. 契约升版，新增 **`5001 DATABASE_ERROR` / HTTP 500 /「数据库访问异常」**（500 段原本只有 5000 INTERNAL，正是为此留的），实现里 `DataAccessException → 5001`
  2. 退而求其次：复用 `5000 INTERNAL_ERROR`，但把 message 说清是数据库侧；**4001 只留给文件存储**
- **注意**：别把这条和 BUG-020/021 那批「契约落后于实现」混在一起改，它是「实现用错码位」，改契约的同时必须改代码
- **关联**：BUG-028（正是它暴露了这条）


---

### BUG-030 · 检索只有 arXiv 一个源且无兜底：arXiv 一限流，整条检索就废成空列表（S1 · P4 · 不修复（2026-12-01 决定））

> **不修复原因（2026-12-01，组长确认）**：
> 1. 自动回落会让用户不知道结果来自哪个源，来源不可控；
> 2. 产品方向改为「用户选择搜索源」（BUG-033），把来源选择权交给用户；
> 3. 11-29 站会已决定**取消兜底**，改为从源头提性能（加速服务 + 校内库）。
>
> **接受的风险**：该功能上线前，arXiv 429 时用户仍会看到空列表 + `degraded=true`；若「用户选择源」长期不落地，需回滚重评。

- **发现/现象**：2026-11-24，`/api/search?keyword=attention` 27.96s 后返回 `total=0, degraded=true, items=[]`；arXiv 429，OpenAlex 正常。
- **根因**：默认 `source=arxiv` 只查 arXiv，失败直接返回空，不换源；429 未识别、单次预算 30s 也放大了等待。
- **已修复（11-28/29）**：
  1. 429/403 识别为限流，快速失败（实测 0.39s）；
  2. 单次请求封顶 8s；
  3. `source=all` 并发双查 arXiv + OpenAlex，合并返回（`6e62084`）。
- **未修复**：`source=arxiv`（前端默认）仍**不回落**，arXiv 429 时依旧空列表 + `degraded=true`。
- **处置留档**：11-24 P1 曾擅自改 `ArxivClient/SearchController`（`5037cc6`），已整体回退。
- **关联**：BUG-021、BUG-032、BUG-033、#76。

### BUG-031 · 超时预算与错误码文案不一致：前端划词 15s < 后端 25s，`3002` 文案写「>30s」但 25s 触发（S2 · P4 / P2 · 已修复 · 契约 1.3.4）

> **回归（2026-11-29）**：`app.explain.timeout-seconds` 默认 12；`docker pause ai-service` 后 `/api/explain` 实测 **12.07 秒**返回 `3002`，前端 15 秒缓冲不再先撤。

> **进展**：契约 1.3.3 修正 `qa_ask_seconds` 25、`3002` 文案 >25s；1.3.4 定 `explain_seconds` 12s。11-28 `8b3f963` 代码对齐 12s；11-29 复测 **12.07s → 3002**，**已修复**。

- **发现**：2026-11-26 · P7 李义朋 · 超时专项测试（故障注入）
- **现象 1（前端预算偏小）**：`/reader` 划词翻译时，前端 `papers.js` 用 `AbortController` **15 秒**取消；后端 `ExplainController` 上限 **25 秒**。实测页面约 15s 弹「解释服务响应超时（>15s）」，而后端仍在跑，curl 25.04s 才返回 `3002`。
- **现象 2（文案与阈值不符）**：契约错误码表中 `3002` 的 message 为「AI 服务超时（>30s）」，但 `QaController`/`ExplainController` 实际在 **25 秒**抛 `3002`；用户会以为要等 30 秒。
- **根因**：
  1. 前端超时值是各自硬编码（问答 25000ms、划词 15000ms），未与后端预算对齐；
  2. 契约 `3002` 的文案仍按早期 30 秒描述，未随 25 秒上限更新。
- **影响**：
  - 划词场景前端先取消、后端白跑约 10 秒（浪费一次 LLM 调用）；
  - 用户看到的「>15s / >30s」与实际阈值不一致，排错和预期管理受影响；
  - 不涉及数据正确性，属体验与一致性问题。
- **期望**：
  1. 前端超时统一 ≥ 后端 + 缓冲（建议划词 28s、问答 28–30s）；
  2. 契约 `3002` 文案改为「AI 服务超时（>25s）」，或把实现上限调到文案一致（二选一，别两头不一致）。
- **参考**：`frontend/src/api/papers.js`（15000/25000）、`ExplainController`（25s）、`QaController`（25s）、契约 `x-conventions.timeout`（`qa_ask_seconds: 30` / `upstream_ai_seconds: 25`）。
- **证据**：`docs/beta/测试/超时专项测试汇总.md` §三.4 / §三.7、`docs/beta/测试/证据/补充-前端划词15s-2026-11-26.txt`。

### BUG-032 · 检索 `total` 语义在单源与合并/回落路径不一致（S2 · P4 · 已修复）

- **发现**：2026-11-29 · P7 李义朋 · 复测 BUG-030 时顺带发现
- **现象**：`GET /api/search?keyword=attention&size=10`
  - `source=arxiv` → `total=104302`、`items=10`
  - `source=openalex` → `total=17479634`、`items=10`
  - `source=all` → `total=20`、`items=10`
- **根因**：`SearchController` 单源路径 `data.put("total", fetch.total)` 用的是**上游全库匹配数**；合并/回落路径 `int total = pool.size()` 用的是**本次拿到条数**。契约里 `total` 只写了 `{ type: integer }`，未定义口径。
- **影响**：
  - 前端「共找到 {{ total }} 条结果（当前显示前 10 条）」会显示 10 万/1700 万，但无分页，数字不可用于翻页；
  - 当前前端只能选 `arxiv`，故 **openalex 的 17479634 用户暂时看不到**，属接口层隐患；一旦开放多源/全部，分页与总数都会不可信。
- **期望**：契约定义 `total` 语义（建议统一为「本次可翻页总数」）；单源与合并路径对齐；或拆成 `total_matches` 与 `returned` 两个字段。
- **证据**：2026-11-29 复测数据（`arxiv=104302` / `openalex=17479634` / `all=20`，`items` 均为 10）。
- **归属依据**：两段代码均由 `6e62084`（2026-11-28，Linyuue / P4，`feat: 检索双源并发合并… #76`）引入，故**单一归属 P4**；契约 `total` 定义建议 P1 补，但不算共同负责人。


- **修复（2026-12-01）**：契约 1.3.5 写清 `total` 语义——单源 = 该源命中总数；双源合并 = 候选集大小（受 `size` 限制，两源口径不可比、不加总）。前端不得用它算精确页数，展示写「约 N 条」，翻页看「返回条数是否等于 `size`」。实现无需改动。

### BUG-033 · 检索页来源下拉只有 arXiv，后端多源能力用户不可达（S2 · P3 · 已修复）

> 2026-12-09 更新：#110 已合 master（PR #130，`9de30c8`）；`SearchView.vue` 下拉为 arXiv / OpenAlex / 全部，默认与切换均复测通过，**已修复**。

- **发现**：2026-11-29 · P7 李义朋 · 复测 BUG-030 时确认
- **归属**：2026-12-03 已立 **#110**，主责 **P3 杨绎平**；本条由 #110 修复，P2 不再挂。
- **现象**：
  - 前端 `SearchView.vue` 的来源下拉**只有 arXiv**，`source = ref('arxiv')`，且不读 URL 参数；
  - 后端 `GET /api/search` 已支持 `source=openalex`（返回 10 条）与 `source=all`（双源合并/回落，返回 20 条）；
  - 用户在界面上没有任何入口切到 OpenAlex 或“全部”。
- **依据/定性**：
  - 契约 `01-api-contract.yaml` 只定义了 **API 参数** `source` 枚举（`arxiv/openalex/semanticscholar/crossref`，默认 arxiv），**未规定前端 UI**；
  - GitHub #50–#101 中**没有**“前端来源选择”任务；#78（已关）正文只有一句备注「Alpha 没暴露：前端只开了 arXiv 选项」；
  - 因此本条属**需求缺口/功能未实现**，不是契约偏差，也不是回归。
- **影响**：
  - arXiv 429/超时时，用户无法在界面切 OpenAlex，后端兜底在 UI 不可达（BUG-030 的用户侧表现）；
  - #76 的双源能力实际不可用。
- **期望**：来源下拉支持「全部 / arXiv / OpenAlex」（默认“全部”），或明确 Beta 不开放并在文档写“已知限制”。
- **关联**：BUG-030、#76、#78、#110。

### BUG-034 · 检索对概括类问题召回不足：多篇论文提问拿不到引用（S1 · P5 · 已修复）

> 2026-12-09 复测：B10-01 用 paper 87/94/102 各问 5 题，三篇均只有 3/5 有效；「作者为什么做这个研究」「方法的核心思想」三篇均返回「本文未涉及」；B10-02 9/10、B10-03 3/3，说明不是全坏，但概括/动机类仍未修好。
>
> 2026-12-20 复测：B10-01 20 篇扩展样本 80/100 有效，17/20 篇达到 4/5；按用户“多数达到 4/5 即通过”口径记通过。原样本 87/94/102 仍为 11/15（102/98/75 为 3/5），残余问题保留说明；BUG-034 记已修复。

- **发现**：2026-12-01 · P7 李义朋 · B10-01 执行
- **现象**（同一套 5 题，每篇各跑 1–2 次）：

  | 问题             | 双栏/未知版面 p63/73/74/75 | 单栏 p76/77/78      |
  | -------------- | -------------------- | ----------------- |
  | 这篇文献讲了什么       | 多数 3 条               | **全部 3 条**        |
  | 本文的主要贡献是什么     | 混合                   | 混合（p76 为 0）       |
  | **作者为什么做这个研究** | **全部 0**             | **全部 0**          |
  | **方法的核心思想是什么** | 多数 0                 | **2/3 为 0**       |
  | 结论对领域有什么意义     | 混合                   | 混合（p77 出现 0/3 交替） |
- **影响**：B10-01 六篇论文均达不到「每篇 ≥4/5 有效答案」；「动机/方法」类问题用户几乎拿不到引用。
- **已排除**：不是双栏导致——单栏 Adam/VAE/DDPM 同样漏检；双栏未完成（#83/#56）只影响 bbox/阅读顺序，不能解释单栏失败。
- **根因待查**：检索 top-k、相似度阈值、或切片未覆盖「动机/方法」段落；p73/p77 的 0/3 交替说明还存在不稳定性。
- **期望**：同类问题稳定返回 ≥1 条引用；若确实未涉及才拒答。
- **关联**：#84/#85（已关）、B10-01、B10-02/03。

### BUG-035 · UI 重构后阅读页引用高亮消失（S1 · P2 · 已修复）

> 2026-12-06 更新：#107 修复后普通用户已恢复；**减少动画用户仍不可见，另见 BUG-037**。

- **复测（2026-12-06）**：普通动画真机 `matchMedia('(prefers-reduced-motion: reduce)').matches = false`，点「第 X 页」后高亮框正常出现，约 2.8s 淡出；减少动画用户仍不可见，见 BUG-037。

- **发现**：2026-12-03 · P7 李义朋 · UI 重构（#105）后回归
- **现象**：点击问答引用能跳到对应页，但页面上**不再绘制 bbox 高亮框**，也没有 2.8s 淡出；重构前 R-04 可见高亮。
- **影响**：引用定位的可见性回退，用户不知道答案对应原文哪一段；R-04/B13-02 相关。
- **初步定位**：`ReaderView.vue` 仍保留 `citationHighlight` 状态（436 行）、模板（1081–1089）和 CSS（1666–1691），但重构后可能被 canvas 遮挡（z-index/层叠）、page 匹配失败，或引用点击链路未触发；需 P2 查。
- **期望**：点击引用跳页并画框，约 2.8s 淡出；block/precise 样式正常。
- **关联**：#105 UI 重构、R-04。

### BUG-036 · 阅读器 PDF 文件请求未携带 Authorization，非 user1 论文空白/404（S1 · P2 · 已修复）

> 2026-12-06 更新：PR **#121** 已合并 master（`ReaderView` 已带 `httpHeaders`）；master 重建后复测 paper 94：`/api/papers/94/file` 返回 **200**、PDF 正常显示，**复测后通过**。

- **发现**：2026-12-06 · P7 李义朋 · 阅读页排障
- **现象**：登录 `beta_a` 打开 paper 94（`user_id=2`），PDF 区域空白；DevTools Network 显示 `GET /api/papers/94/file → 404`，发起者 `ReaderView-*.js`。同一接口用 beta_a token 手动请求返回 **200、1,881,727 B**。
- **根因**：`ReaderView.vue` 用 `pdfjsLib.getDocument({ url })` 加载 PDF，**未传 `httpHeaders`**；PDF.js 自己发 fetch，不带 `Authorization`。后端 `AUTH_ENFORCE=false` 时匿名回退 user1，paper 94 属 user2 → 404。
- **为什么以前没暴露**：12-02 前前端所有请求都不带 token，上传/列表/PDF 全是 user1，身份一致；#69 让列表/上传带 token 后，PDF 文件仍匿名，身份分裂才暴露。
- **影响**：任何非 user1 论文打开为空白；user1 老论文正常，掩盖问题。
- **期望**：阅读器加载 PDF 时带 `Authorization`（`httpHeaders` 或 fetch blob），与列表/问答同一身份。
- **关联**：#69、#70、R-02/BUG-035。

### BUG-037 · 启用减少动画（prefers-reduced-motion: reduce）时引用高亮不可见（S2 · P2 · 已修复）

> 2026-12-09 更新：#129 已合 master；`.citation-highlight` 默认 `opacity:1`，`prefers-reduced-motion: reduce` 下 `animation:none` + `opacity:1 !important`；B02-02 减少动画复测可见，**已修复**。

- **发现**：2026-12-06 · P7 李义朋 · 引用高亮排查
- **现象**：同一篇 paper 94、同一条引用，普通用户能看到高亮；开启“减少动态效果”的浏览器中，`.citation-highlight` 元素存在、rect 约 575×523、坐标正确，但 `getComputedStyle(el).opacity` 在整个 2.8 秒内始终为 **0**，`animationName=citation-highlight-fade`；强制 `opacity:1` 后红框立即出现。
- **根因**：`.citation-highlight` 使用 `animation: citation-highlight-fade 2.8s ease-out forwards`，关键帧 `100% { opacity: 0 }`；当 `prefers-reduced-motion: reduce` 生效时，动画被跳过/直接落到终帧，`forwards` 把元素固定在透明状态。默认样式又没有 `opacity: 1`。
- **影响**：开启减少动画/无障碍设置的用户**完全看不到引用高亮**；普通用户正常。属于可访问性兼容缺陷。
- **期望**：
  ```css
  .citation-highlight { opacity: 1; }
  @keyframes citation-highlight-fade { 0%, 80% { opacity: 1; } 100% { opacity: 0; } }
  @media (prefers-reduced-motion: reduce) {
    .citation-highlight { animation: none !important; opacity: 1 !important; }
  }
  ```
- **关联**：BUG-035、#107、R-04。


### BUG-038 · 旋转页 90°/270° 引用框跨栏，180° 正常（B03-03）（S1 · P2 / P4 · 已修复）

- **发现**：2026-12-08 · P7 李义朋 · B03-03 执行
- **修复与复测**：`#158` 已关闭；修复提交 `afac78c` / `e46774e`（PR #186）。2026-12-17 P7 使用 paperId 103/104/105 三个 16 页旋转样本复测：90°/180°/270° 引用框均对齐、不跨栏、不偏转；正立页行为正常；**BUG-038 已修复**。
- **样本**：以 16 页中文论文为基准，整本分别旋转 90°/180°/270°（同一论文的三个副本）。
- **现象**：180° 旋转页引用框位置正确；**90° 与 270° 点击引用后框跨栏**，不满足“框左右边界落在同一栏区间”的要求。
- **违反要求**：B03 功能卡验收第 3 条「旋转页 90° / 180° / 270° 仍对齐（沿用 F6-08 样本）」；契约 `x-conventions.coordinate.rotated_page` 要求旋转后建系不变、分母使用旋转后可视页宽高。
- **影响**：旋转页（扫描件/横向页）引用定位不可信，B03-03 判不通过；用户会看到框横跨两栏或偏到另一栏。
- **责任归属**：**P2 杨靖 + P4 刘万礼（双挂，2026-12-10 组长调整；12-09 曾定为 P2 单责）**。P2 查前端的 `page.getViewport` 与 bbox 百分比映射（90°/270° 视口旋转、页面宽高是否用了未旋转尺寸）；**P4 负责后端这一侧**：核对 `bbox_x0..y1` 落库与接口返回的归一化分母是否为「旋转后可视页宽高」，以及接口是否缺 `pageRotate` 字段。契约 `x-conventions.coordinate.rotated_page` 写死「分母使用旋转后可视页宽高」——**若后端用的是未旋转尺寸，属后端违反契约，前端改不好**。P5 吴啸天按需提供切块侧数据说明。
- **初步定位**：对比接口返回的 `bboxX0/X1` 与旋转后可视栏位；检查 `pdf_extractor.py` 的 `visible_rect`、`page_width/page_height` 是否在 90°/270° 发生 x/y 互换错误。
- **期望**：90°/180°/270° 三个角度框均落在同一栏、不偏转、不越界（`0≤x0<x1≤1`、`0≤y0<y1≤1`）。
- **关联**：B03-03、#64、契约 `rotated_page`、`docs/契约/bbox坐标约定.md`。


### BUG-039 · 阅读页放大后 PDF 左侧内容不可见，横向滚动条无法回到左侧（S1 · P2 · 已修复）

> 2026-12-10 更新：PR #148 已合 master；阅读页「+」放大后横向滚动可到最左/最右，缩回 100% 正常，P7 复测通过，**已修复**。

- **发现**：2026-12-09 · P7 李义朋 · 阅读页缩放排查
- **现象**：在 PDF 阅读页点击「+」放大后，页面**左侧部分不可见**；底部横向滚动条只能展示/停留在靠右的部分，无法滚回左侧。
- **影响**：放大后无法阅读 PDF 左半页，缩放功能在阅读主链上不可用；影响长论文/双栏论文的局部阅读与引用核对。
- **初步定位**：优先查 `.page` / `.page-list` 的居中方式与 overflow：flex `justify-content: center` 在内容超宽时会把左侧推到负坐标并被裁掉；同时查「+」缩放后是否重算滚动容器宽度、是否把 `scrollLeft` 重置/保持锚点。
- **期望**：放大后横向滚动范围覆盖整页宽度，能从最左滚到最右；左侧内容可见，缩放锚点不丢。
- **关联**：B02-04（缩放定位）、`ReaderView.vue`、P2 前端。


## 编号说明

- BUG-008 / BUG-009 沿用 P1 端到端走查（`docs/验收走查/走查表-2026-11-04.md`）的编号。
- 原 BUG-010（无头浏览器渲染卡住）经真机复核为**误判并撤回**，编号腾出后用于「解析超时」。
- BUG-014（前端把 worker 加载失败显示成「无法连接到服务器」）与 BUG-013 同源，已并入 BUG-013 的影响，不单列，故跳过 014。
- BUG-016 为 API Key 未转发（由 P1 并入本表）。
- BUG-017 为 `/api/search` 降级缺 `degraded` 标记（2026-11-10 发现，`8dd04db` 修复，11-11 复测通过）。
- BUG-018 为检索缓存提示时间用 UTC（2026-11-11 发现，待修复）。
- BUG-019 为 `chunks.bbox_mode` 列未创建导致问答全 3001（2026-11-11 发现，S0，待修复）。
- BUG-020/021/022 为 Beta 首轮（2026-11-18）P1 对账与用户反馈产生：字段与契约不一致、检索超时预算错误、readingOrder 未实现。
- BUG-023 为 Beta 次轮（2026-11-20）P1 复核需求卡时发现：契约 `bboxMode` 语义与 B03 验收互斥，改契约不改代码，已随 1.3.1 关闭。
- BUG-024/025/026 为 Beta 代码审查项（2026-11-23）：拉取 `#74`/`#75` 提交后逐行核对多用户隔离，审出 explain 漏过滤、内部服务无鉴权、登录态静默回退三个漏洞。**均为审查产出，不是跑测产出**。
- BUG-027 为同日查看 `#81`/`#87`/`#88` 时发现：`chunks.reading_order` 全仓无建列语句，代码侧探测列后静默跳过——**BUG-019 的同型复发，只是从"报错"变成"静默为空"**。
- BUG-028/029 为 2026-11-24 起 Docker 后实跑 auth 链路暴露：`users` 表根本没建（迁移没在本环境执行过），以及 DB 异常被映射成 4001 文件存储错误。**这两条只有真跑才会露出来，读代码读不出来**。
- BUG-030 为 2026-11-24 用户报「检索又坏了」后定位：arXiv 把本机出口限流成 429，而系统只有一个源、没有兜底。**同一时间 OpenAlex 是好的**——所以问题不在网络，在"只押一个源"这个设计。**P1 曾擅自改代码，已回退，本条仍待 P4 修。**
- BUG-031 为 Beta 执行期发现（2026-11-26）：前端划词 15s < 后端 25s、`3002` 文案 >30s 与实际 25s 不符；属超时一致性问题（S2）。
- BUG-032 为 Beta 复测期发现（2026-11-29）：`total` 单源=上游匹配数、合并=本次条数，契约未定义；当前前端只用 arxiv，故列为接口隐患（S2）。
- BUG-033 为 Beta 复测期发现（2026-11-29）：前端只有 arXiv、后端有 OpenAlex/all；属需求缺口（契约未规定 UI），非契约偏差。
- BUG-034 为 Beta 复测期发现（2026-12-01）：B10-01 六篇论文（含 3 篇单栏）部分概括类问题拿不到引用，属检索召回缺陷（S1 · P5）。
- BUG-035 为 UI 重构后回归（2026-12-03）：引用跳页正常但高亮框不再显示（S1 · P2）。
- BUG-036 为 #69 合并后暴露（2026-12-06）：列表/上传带 token，PDF 文件请求仍匿名，非 user1 论文 404（S1 · P2）。
- BUG-037 为 2026-12-06 发现、2026-12-09 修复：减少动画用户高亮 opacity 恒 0；#129 加 `opacity:1` + media 覆盖后复测可见（S2 · P2）。
- BUG-038 为 2026-12-08 发现：90°/270° 旋转页引用框跨栏，180° 正常（S1 · P2/P4/P5，2026-12-10 组长把 P4 挂为共同负责人）。
- BUG-039 为 2026-12-09 发现、2026-12-10 修复：阅读页点「+」放大后 PDF 左侧不可见；PR #148（`6902cdd`）修复，P7 复测最左/最右均可滚动、缩回 100% 正常，**已修复**。
