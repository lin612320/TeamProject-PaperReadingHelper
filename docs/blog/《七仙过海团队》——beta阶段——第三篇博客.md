# 七仙过海 · Beta 阶段交付博客

> 团队：七仙过海 · 项目：PaperMind 论文阅读助手 · 中国海洋大学 软件工程
> 迭代：Beta（D21 2026-11-16 → D48 2026-12-13，共 28 天）
> 仓库：https://github.com/lin612320/TeamProject-PaperReadingHelper
> 发布地址：https://www.cnblogs.com/7ICS/p/23959765
> 本文含三部分：**一、Scrum Meeting（第 10–12 周）** · **二、测试报告** · **三、习得的软件工程原理、方法与技能**

---

# 一、Scrum Meeting（第 10–12 周）

> 本节数据来自仓库一手记录：`docs/例会/` 12 份站会记录、`docs/燃尽图/燃尽图-Beta模板.csv`、`git log --since=2026-11-23 --until=2026-12-14`（共 179 条提交）。

## 1.1 三周概览

| 周次 | 日期 | 例会 | 提交数 | 剩余 Issue（起 → 止） | 本周主线 |
|---|---|---|---|---|---|
| 第 10 周 | 11-23 → 11-29 | 4 次（11-24、11-26、11-27、11-28） | 73 | 40 → 27（基线 51） | 数据迁移、认证隔离、测试体系；11-28 收敛出口口径 |
| 第 11 周 | 11-30 → 12-06 | 4 次（12-01、12-02、12-03、12-06） | 60 | 20 → 16（12-03 基线 51→58） | 收尾验证、登录/引用修复、RC 地基 |
| 第 12 周 | 12-07 → 12-13 | 4 次（12-08、12-09、12-10、12-13） | 46 | 10 → 0（基线 58） | 双栏走查、10 条功能/工程关单、3 条文档清账、BUG-039 |

> Beta 三周共 12 次站会。第 10、11 周有记录的 8 次均为 7/7；12-08 记录为 8 人（含一个 `Null` 未署名设备，核对为匿名入会），12-09、12-10、12-13 为 7/7。

---

## 1.2 燃尽图

![Beta 燃尽图（截至 B23；12-13 收官后 Issue 清零）](../燃尽图/燃尽图-Beta-当前.png)

| 节点 | 日期 | 实际剩余 | 理想 | 偏差 | 说明 |
|---|---|---|---|---|---|
| B6 | 11-23 | 40 | 38 | +2 | 连关 5 单 |
| B7 | 11-24 | 37 | 36 | +1 | 关 #71 #59 #65 |
| B10 | 11-27 | 29 | 30 | −1 | 首次领先 |
| B11 | 11-28 | 27 | 28 | −1 | 关 #85，定出口口径 |
| B13 | 11-30 | 20 | 27 | −7 | #83 已提交未关 |
| B15 | 12-02 | 15 | 22 | −7 | 关 #93 #86 #94 |
| B16 | 12-03 | 20 | 19 | +1 | 基线 51→58，新增 #109–#115 |
| B18 | 12-05 | 20 | 14 | +6 | 连续零关单 |
| B19 | 12-06 | 16 | 12 | +4 | 关 #69 #70 #98 #99 |
| B20 | 12-07 | 10 | 10 | 0 | 关 #55 #56 #58，首次追平 |
| B21 | 12-08 | 8 | 7 | +1 | 关 #112 #111 |
| B22 | 12-09 | 3 | 5 | −2 | 关 #113 #61 #110 #115 #114 |
| B23 | 12-10 | 3 | 2 | +1 | 零关单；BUG-039 修复不计燃尽 |

> 12-13 收官会关闭 `#57` `#100` `#101`，Beta 燃尽 Issue 清零；B24 燃尽行由 P1 回填（当前 CSV 仍是 12-11 计划行）。

> 口径：燃尽只统计未关闭 Issue，不统计 BugList；`#50`、`#149` 按组内决定不计入，分母保持 58。“代码已合、单没关”会体现为曲线不动。

---

## 1.3 第 10 周（2026-11-23 → 11-29）

> 第 10 周独立博客：https://www.cnblogs.com/7ICS/p/23814216

**每人已完成的工作**

| 成员 | 已完成的工作 | Issue |
|---|---|---|
| **P1 林子航** | 推动数据线 #87/#88/#89 关单；契约 1.3.2/1.3.3/1.3.4 三次升版；Docker 实跑复核 auth（BUG-026 通过、BUG-024 复现、新增 BUG-028/029）；11-28 主持 B11，定出口口径；燃尽 B6–B11 更新 | [#87](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/87) [#88](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/88) [#89](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/89) |
| **P2 杨靖** | 引用框三态样式与图例（#59）；长论文首屏：只重绘当前页、取消过期渲染（#60）；11-28 提出“功能点太散、缺全局视角” | [#59](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/59) [#60](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/60) |
| **P3 杨绎平** | 登录/注册页静态稿与表单校验（`e8d84f3`），等接口联调 | [#66](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/66) |
| **P4 刘万礼** | 注册/登录/me + bcrypt（#72），修 BUG-026；explain 归属校验、DB 异常 5001；BUG-031 超时 25s→12s；BUG-030 429/403 限流 8s；#76 双源合并 | [#72](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/72) [#76](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/76) |
| **P5 吴啸天** | #81 写 `reading_order`、#82 基线回归、#84 概览识别与召回、#85 修正概览引用 | [#81](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/81) [#82](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/82) [#84](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/84) [#85](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/85) |
| **P6 刘征** | users 表 + 外键 + 幂等迁移（#87/#88）；BUG-027 补 `reading_order` 列；#90 三端 CI；#92 PR 模板；BUG-025 收尾（移除 8000 映射） | [#87](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/87) [#88](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/88) [#90](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/90) |
| **P7 李义朋** | 用例表 v1.1 首日回填（20 通过/6 不通过）；#96 超时 30.1s、#97 缓存过期/429 通过；BUG-022/024/027/029 回归；用例表升 v1.4、BugList v1.11；第 10 周博客 | [#95](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/95) [#96](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/96) [#97](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/97) |

**例会照片**（本周 4 次，均为 7/7）

![11-24 站会](../例会/2026-11-24/附件/meeting-attendance.png)

![11-26 站会](../例会/2026-11-26/附件/meeting-attendance.png)

![11-27 站会](../例会/2026-11-27/附件/meeting-attendance.png)

![11-28 站会](../例会/2026-11-28/附件/meeting-attendance.png)

**签入记录**（节选，经 `git log` 核对）

| 成员 | 代表提交 | 说明 | Issue |
|---|---|---|---|
| P1 | `8b05231` `a1841ae` `1cadc9a` `8c0bd72` `d044498` `0943b64` | 燃尽 B6、Docker auth、契约 1.3.2/1.3.3/1.3.4、11-28 站会 | #87 #88 #89 |
| P2 | `1a5f18d` `ac17a96` | 引用框三态、长论文首屏只重绘当前页 | #59 #60 |
| P3 | `e8d84f3` | 登录/注册静态稿 + 表单校验 | #66 |
| P4 | `134d0e3` `8970daf` `8b3f963` `b6aeb04` `6e62084` | 注册登录、explain 归属/5001、超时 12s、429 限流、双源合并 | #72 #76 |
| P5 | `afdcba6` `8cfe532` `8174c90` `f520ffd` | `reading_order`、基线回归、概览召回/引用修正 | #81 #82 #84 #85 |
| P6 | `2de677d` `ef406cd` `ca084aa` `c78de0a` | users 表/迁移、补列、三端 CI、PR 模板 | #87 #88 #90 |
| P7 | `0fde6f0` `ff017c7` `1458d64` | 用例表 v1.1/v1.4、BugList v1.11、#96/#97 | #95 #96 #97 |

---

## 1.4 第 11 周（2026-11-30 → 12-06）

> 第 11 周独立博客：https://www.cnblogs.com/7ICS/p/23887547

**每人已完成的工作**

| 成员 | 已完成的工作 | Issue |
|---|---|---|
| **P1 林子航** | 契约 1.3.5 落地（`total` 语义、papers 字段、检索 30s）；燃尽 B13–B19 连续更新；12-01/02/03/06 站会记录；启动脚本 8081 自检/502 自愈；#57 出口条件多版修订；#58 演示脚本 + 接口层彩排 | [#57](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/57) [#58](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/58) |
| **P2 杨靖** | 纸张/墨色/朱砂视觉体系重构（#105）；修复 PDF 选中文字重影；引用块级跳转与高亮恢复（#62，PR #107）；PDF 请求携带登录令牌（PR #121，修 BUG-036） | [#62](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/62) [#105](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/105) |
| **P3 杨绎平** | 路由守卫 + 登录后回原页（#68）；token 持久化与多标签共享（#69，PR #116）；401 自动登出 + 统一错误提示（#70）；划词低质输入拦截（#67） | [#68](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/68) [#69](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/69) [#70](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/70) |
| **P4 刘万礼** | 后端重构：`HttpClient` 单例、`AiServiceClient`、429 退避、traceId（#106）；导入安全加固；三类记录埋点后端（#112，PR #125） | [#106](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/106) [#112](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/112) |
| **P5 吴啸天** | 按主栏占比确定双栏 `precise`/`block`（#83）；引用按句末截取并过滤碎片（#86）；#109 拒答修正已实现，按 B19 记录待推送 | [#83](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/83) [#86](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/86) |
| **P6 刘征** | `backup.ps1`（#93）；`restore.ps1` + 实测还原（#94）；RC 四表 + `papers.kb_id` + 幂等迁移（#111，代码已交付、单未关） | [#93](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/93) [#94](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/94) [#111](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/111) |
| **P7 李义朋** | 用例表 v1.5→v1.9（32/4→55/2/14）；BugList 补到 36 条（BUG-034/035/036/037）；#98 多用户隔离 9 条交叉用例、#99 入表；B08/B12/I-09/R-04 通过；B13-03 改判通过；第 11 周博客 | [#98](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/98) [#99](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/99) [#101](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/101) |

**例会照片**（本周 4 次，均为 7/7）

![12-01 站会](../例会/2026-12-01/附件/meeting-attendance.png)

![12-02 站会](../例会/2026-12-02/附件/meeting-attendance.png)

![12-03 站会](../例会/2026-12-03/附件/meeting-attendance.png)

![12-06 站会](../例会/2026-12-06/附件/meeting-attendance.png)

**签入记录**（节选）

| 成员 | 代表提交 | 说明 | Issue |
|---|---|---|---|
| P1 | `9046610` `61c9cf8` `5db9b53` `28ea255` `444ee3f` | 契约 1.3.5、B16 站会、出口条件、演示脚本 | #57 #58 |
| P2 | `3a95b0e` `7b0310b` `32ad21a` | 视觉重构、引用块级跳转、PDF token | #62 #105 |
| P3 | `03d94e2` `2c6ffa1` `23c16df` | 路由守卫、token 持久化、401 自动登出 | #68 #69 #70 |
| P4 | `18df6e0` `db51799` `4a0db6c` | 后端重构、导入安全、埋点后端 | #106 #112 |
| P5 | `b4fe33d` `3fbb3cb` `01d15c7` | 双栏框判定、`precise`/`block`、引用截断 | #83 #86 |
| P6 | `ed5d797` `e2715e9` `d57e72b` | 备份、还原、RC 四表 | #93 #94 #111 |
| P7 | `621c6b6` `d880270` `654e09e` `c516862` `2d045ae` | 用例表 v1.5–v1.9 | #98 #99 #101 |

---

## 1.5 第 12 周（2026-12-07 → 12-13）

**每人已完成的工作**

| 成员 | 已完成的工作 | Issue |
|---|---|---|
| **P1 林子航** | 12-07 关 #55/#56/#58（双栏走查、单栏回归、彩排）；启动脚本补 `reading_order` 与 RC 四表自检；12-08/09/10/13 站会记录；燃尽 B20–B23（B24 待回填）；12-09 定 RC 计划；#57 出口条件定稿并交 P7 复核（PR #150）；12-13 收官会记录（`e8c494b`）+ 清账 #57/#100/#101 | [#55](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/55) [#56](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/56) [#57](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/57) [#58](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/58) [#100](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/100) [#101](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/101) |
| **P2 杨靖** | 12-09 #61 双栏当前栏几何判定 + reduced-motion 下引用框可见（PR #129）；12-10 BUG-039 放大后左侧不可见修复（PR #148）；BUG-038 前端侧排查 | [#61](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/61) |
| **P3 杨绎平** | 检索页来源选择 arXiv/OpenAlex/全部（#110，PR #130）；学习记录页版式骨架（#114，PR #132，假数据） | [#110](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/110) [#114](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/114) |
| **P4 刘万礼** | 知识库后端骨架：建/改名/删/列 + 上传/导入支持 `kbId`（#113，PR #127）；新增 `GET /api/papers/{paperId}/pages` 返回旋转角/可视尺寸（#151，BUG-038） | [#113](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/113) |
| **P5 吴啸天** | #109 拒答修正合入（PR #126，12-08）；12-13 优化有依据问题的回答策略（PR #152）；切片诊断/问答对照工具（`c04408f`） | [#109](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/109) |
| **P6 刘征** | 内网穿透文档 + `AUTH_ENFORCE` 环境变量传参（#115，PR #131） | [#115](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/115) |
| **P7 李义朋** | 12-07 配合 #55/#56 走查留证；12-08 B01-01、B04、R-06、B02-03/04、B03-02/04、R-03，用例表 v1.10；12-09 B02-02、B03-01、B10-02/03，v1.11；12-10 复核出口条件、BUG-039 复测；12-13 收官会 + #149 反思 | [#100](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/100) [#101](https://github.com/lin612320/TeamProject-PaperReadingHelper/issues/101) |


> 12-13 B24 收官会（7/7）：确认关闭 `#57` `#100` `#101`；RC 按“先契约、后开发”推进；`BUG-038` 后端 `/pages` 已完成、前端尚未消费；拒答按“有依据 / 部分有依据 / 完全无依据 / 超单篇”四类处理。

**例会照片**（本周 4 次；12-08 记录 8 人含匿名设备，12-09/12-10/12-13 为 7/7）

![12-08 站会](../例会/2026-12-08/附件/meeting-attendance.png)

![12-09 站会](../例会/2026-12-09/附件/meeting-attendance.png)

![12-10 站会](../例会/2026-12-10/附件/meeting-attendance.png)

![12-13 站会](../例会/2026-12-13/附件/meeting-attendance.png)

**签入记录**（节选）

| 成员 | 代表提交 | 说明 | Issue |
|---|---|---|---|
| P1 | `725dd1b` `c1ae7a1` `785e283` `3da03c2` `11b1753` `e8c494b` | 关 #55/#56/#58、B23/B24 站会、燃尽、RC 计划、出口条件复核 | #55 #56 #57 #58 #100 #101 |
| P2 | `753b654` `6902cdd` | #61 当前栏 + reduced-motion、BUG-039 修复 | #61 |
| P3 | `9de30c8` `9c26165` | #110 来源选择、#114 学习记录页骨架 | #110 #114 |
| P4 | `9fdfc30` `e492b5d` | #113 知识库骨架、#151 `/pages` 接口 | #113 |
| P5 | `cbc95e7` `ddca6f3` `c04408f` | #109 合入、回答策略优化、切片/问答诊断工具 | #109 |
| P6 | `4a3dd39` | #115 内网穿透 + `AUTH_ENFORCE` | #115 |
| P7 | `37460eb` `b15bfb6` `78b67c0` `11b1753` | 用例表 v1.10/v1.11、BugList、B02-01 不适用、出口条件复核 | #100 #101 |

> 12-10 起不再派新功能 Issue（#149 反思单除外）；12-13 收官会关闭 `#57` `#100` `#101`，Beta 燃尽 Issue 清零。`#100` 的报告内容由本文件第二部分承担；`#149` Beta 反思仍开、不计入燃尽。

---

## 1.6 三周里遇到的困难

**① 双栏“当前栏”不是坏了，是本来没做。** B02-01 要求滚动时判断当前栏，但后端没有 chunk 列表接口，`#61` 只能按可视区 x 坐标做几何近似；12-09 与 P1/P2 确认后记“不适用”，留 RC 补接口，而不是硬判通过或失败。

**② 减少动画下引用框全透明。** `animation-fill-mode: forwards` + 末帧 `opacity: 0`，在 `prefers-reduced-motion: reduce` 下动画直接落到终帧，框在 DOM 里但 opacity 恒 0。BUG-037 由 P2 在 #129 修复，12-09 复测可见。

**③ PDF 请求不带 token，非 user1 论文整页空白。** #69 让列表/上传带登录态后，阅读器仍用 `pdfjsLib.getDocument({ url })`；PDF.js 自己发请求不带 `Authorization`，beta_a 的 paper 94 直接 404。BUG-036 由 P2 在 PR #121 修复，12-06 复测通过。

**④ 代码进了仓库，库里没有列。** `chunks.reading_order`、RC 四表迁移曾经“代码已合、库未执行”，导致双栏顺序/详情查询异常；12-07 启动脚本补自检后恢复。BUG-027、R-06 的 5001 都属这一类。

**⑤ 旋转页 90°/270° 的框跨栏。** B03-03 用 16 页论文整本旋转样本（F6-08 原件的替代样本）：180° 正常，90°/270° 跨栏，新挂 BUG-038（S1）。12-11 后端补 `GET /pages` 返回旋转角/可视尺寸，但前端还没接，BUG-038 仍待修。

**⑥ 拒答只修了一半。** #109 于 12-08 合入后，B10-02 9/10、B10-03 3/3 通过，但 B10-01 三篇仍只有 3/5，“作者为什么做这个研究”“方法的核心思想”仍返回“本文未涉及”；BUG-034 不能关。12-13 PR #152 继续优化回答策略，仍需复测。

**⑦ “代码已合、单没关”反复出现。** #69、#111、#112、#113 都出现过代码先合、Issue 后关；#109 反过来，单关了但修复只在分支。燃尽曲线因此多次“平走”或账实不符，站会改为先对单、再开新活。

**⑧ 测试样本不齐。** B02-03 缺 >50 页 PDF，B10-02 缺 Alpha 的 A/B/C 三篇样本，B03-03 缺 90/180/270 旋转样本；分别用 60 页占位 PDF、arXiv 原论文、整本旋转副本补齐，才具备可测条件。

**⑨ 放大后 PDF 左侧不可见。** 12-09 复测发现点「+」放大后左半页被裁、横向滚动条回不到最左，新挂 BUG-039（S1）；12-10 PR #148 修复，复测最左/最右可滚、缩回 100% 正常。

---

# 二、测试报告

> 数字以 `docs/测试/冒烟用例表-Beta.md` v1.11 与 `docs/测试/BugList.md` v1.19 为准，不另起一套；测试基准为 2026-12-13 master。
> **本部分即 #100 测试报告交付物（本文件）**；71 条逐条结论与证据索引见上述两份文件，博客不再另起一套。

## 2.1 测试范围与环境

### 2.1.1 测试范围

| 轮次 | 范围 | 用例数 | 说明 |
|---|---|---|---|
| Beta 主体（11-24 → 12-10） | 双栏阅读 / 引用定位 / 用户隔离 / 问答 / 契约 / 工程化 | **71** | `docs/测试/冒烟用例表-Beta.md` v1.11 |
| 合计 | — | **71** | 全部取得结论 |

不含范围：性能压测、并发、长稳、扫描件 OCR、跨文献跳转（留 RC / 最终阶段）。

### 2.1.2 测试环境

| 项 | 值 |
|---|---|
| 宿主 | Windows 11 · Docker Desktop（Linux 容器） |
| 编排 | `docker compose`，五服务：postgres / redis / backend / ai-service / frontend |
| 数据库 | `pgvector/pgvector:pg16`（PostgreSQL 16 + pgvector） |
| 缓存 | `redis:7-alpine` |
| 后端 | Spring Boot **3.5.6** · Java **17** · 端口 8080 |
| AI 服务 | FastAPI + uvicorn · PyMuPDF · sentence-transformers（`BAAI/bge-m3`，1024 维） |
| 前端 | Vue **3.5.44** + Element Plus 2.14.7 + pdf.js 6.4.299 · nginx 8081 |
| 访问入口 | `http://localhost:8081`（与交付形态一致） |

> 所有结论以容器环境（8081）为准；开发期 5173 走 Vite 代理，行为可能不同。

### 2.1.3 测试方法与纪律

| 层 | 含义 | 手段 |
|---|---|---|
| **L1 主链冒烟** | 用户必经路径 | 浏览器操作 |
| **L2 功能验收** | 单功能行为 | 浏览器 + 肉眼判定 |
| **L3 接口异常** | 参数/错误码/边界 | `curl` + 数据库对照 |

**两条纪律**：

1. 状态跟着实测走，不跟着 fix 提交走；
2. 不通过必须带 Bug 编号；测不了必须写依赖；不适用必须写原因。

---

## 2.2 用例与结果汇总

### 2.2.1 总体

| 用例集 | 条数 | 通过 | 不通过 | 不适用 | 未执行 |
|---|---:|---:|---:|---:|---:|
| Beta 71 条 | 71 | **68** | **2** | **1** | **0** |

**100% 有结论，0 条无原因空白。**

### 2.2.2 分模块明细

| 模块 | 条数 | 通过 | 不通过 | 不适用 | 关键结论 |
|---|---:|---:|---:|---:|---|
| B01 双栏列序 | 4 | 4 | 0 | 0 | 3 篇×5 段共 15 段连贯，无跨栏拼接 |
| B02 双栏滚动 / 缩放 | 4 | 3 | 0 | 1 | B02-03 60 页首屏 ≤3s；B02-04 50%/200% 同栏；B02-01 记不适用 |
| B03 引用框精确 | 4 | 3 | 1 | 0 | B03-01 16 precise/0 跨栏；B03-02 5 条同栏；B03-04 三态；B03-03 90°/270° 跨栏 |
| B04 双栏联调 | 2 | 2 | 0 | 0 | 双栏/单栏六步走查 |
| B05–B08 用户 / 登录 | 14 | 14 | 0 | 0 | 注册、JWT、隔离、路由守卫、token 持久化 |
| B10 概括召回 | 3 | 2 | 1 | 0 | B10-02 9/10、B10-03 3/3；B10-01 3/5 |
| B11–B12 引用句 / 划词 | 6 | 6 | 0 | 0 | 整句截取、低质输入拦截 |
| B13–B18 契约 / 检索 / 工程 | 16 | 16 | 0 | 0 | 契约字段、双源、CI、备份还原、外部降级 |
| I 多用户隔离 | 9 | 9 | 0 | 0 | 9 条交叉用例全部通过 |
| R 主链回归 | 9 | 9 | 0 | 0 | 上传、阅读、问答、检索、翻译 |

### 2.2.3 三条非通过项

| 用例 | 结论 | 原因 |
|---|---|---|
| **B02-01** | **不适用** | 后端无 chunk 列表接口，`#61` 当前栏判定为几何 demo；前半段正常，后半段待 RC |
| **B03-03** | **不通过** | 180° 正常；90°/270° 引用框跨栏，违反 B03 卡第 3 条，挂 BUG-038；样本为 16 页论文自建旋转副本（非 F6-08 原件） |
| **B10-01** | **不通过** | paper 87/94/102 各 3/5；“作者为什么做这个研究”“方法的核心思想”三篇均返回“本文未涉及”，挂 BUG-034 |

---

## 2.3 答案质量与引用质量

### 2.3.1 F3 抽样（B10-02）

**口径**：命中 = 答案不编造 + 至少一条引用页码正确 + snippet 能在该页找到。

| 指标 | 结果 | 标准 |
|---|---|---|
| 引用页码命中 | **9 / 10（90%）** | ≥ 9/10 |
| 未涉及问题识别 | **3 / 3（100%）** | 100% |

**唯一不命中**：A1 答案正确，但引用页 8，标准页 p5；按 F3 合取判据不命中。**无编造案例。**

### 2.3.2 双栏引用框（B03）

| 用例 | 结果 |
|---|---|
| B03-01 | paper 87 VAN 10 题：16 条 `precise`、0 条跨栏；7/10 有引用 |
| B03-02 | 5 条 `precise` 均同栏，无跨栏/整行框 |
| B03-04 | `precise` 实线、`block` 虚线、`null` 只闪页，三种均跳页 |
| B03-03 | 180° 正常，90°/270° 跨栏（BUG-038） |

### 2.3.3 长论文与缩放（B02）

| 用例 | 结果 |
|---|---|
| B02-03 | 60 页占位 PDF（113 KB）上传→ready；首屏 ≤3 秒；滚动 10–15 秒无卡死/白屏 |
| B02-04 | 100%→50%→200% 各点同一引用，框均同栏同段；100↔200 两次仍准 |
| B02-01 | 无 chunk 接口，记不适用；RC 补接口后再验 |

---

## 2.4 缺陷清单（引用 BugList v1.19）

### 2.4.1 总体

| 项 | 数量 |
|---|---:|
| 缺陷总数 | **38** |
| 已修复 | **34** |
| 不修复（接受风险） | **2**（BUG-012、BUG-030） |
| 待修复 | **2**（BUG-034、BUG-038） |
| S1 待修 | **2** |

### 2.4.2 未修复项

| 编号 | 级别 | 问题 | 责任人 | 状态 |
|---|---|---|---|---|
| BUG-034 | S1 | 概括/动机类问题仍拒答；B10-01 3/5 | P5 吴啸天 | 待修复（#152 后待复测） |
| BUG-038 | S1 | 90°/270° 旋转页引用框跨栏，180° 正常 | P2 杨靖 + P4 刘万礼 | 待修复（后端 `/pages` 已合，前端未接） |

### 2.4.3 已修复（本轮关键）

| 编号 | 问题 | 修复 |
|---|---|---|
| BUG-033 | 检索页只有 arXiv | #130，arXiv/OpenAlex/全部 |
| BUG-037 | 减少动画下高亮不可见 | #129，`opacity:1` + media 覆盖 |
| BUG-039 | 放大后 PDF 左侧不可见 | #148，横向滚动可到最左/最右 |
| BUG-036 | PDF 请求不带 token | #121，`httpHeaders` |
| BUG-035 | UI 重构后高亮消失 | #62，引用块级跳转 + 高亮恢复 |

### 2.4.4 不修复（接受风险）

| 编号 | 问题 | 处置 |
|---|---|---|
| BUG-012 | 干净环境首次解析失败（模型未随镜像缓存） | 不清 `hf-cache`、不换运行目录；交付他人部署须重开 |
| BUG-030 | 双源检索 429/403 不自动兜底 | 来源改为用户可选项，不承诺自动兜底 |

---

## 2.5 未测项与已知限制

### 2.5.1 未测项

| 项 | 原因 |
|---|---|
| B02-01 当前栏判定 | 后端无 chunk 列表接口，`#61` 为几何近似；本阶段记不适用，RC 补接口后验 |
| 性能压测 / 并发 / 长稳 | 单机演示规模，未做 |
| 扫描件 OCR | 无文字层，需 OCR，留最终阶段 |
| 跨文献跳转 | 本阶段未做 |

### 2.5.2 已知限制

| 限制 | 表现 | 处置 |
|---|---|---|
| **BUG-034 概括/动机类拒答** | B10-01 三篇均 3/5；“作者为什么”“方法核心”返回“本文未涉及” | 报告写明影响面；最终阶段继续优化 Prompt/汇总 |
| **BUG-038 旋转页框跨栏** | 90°/270° 跨页，180° 正常 | 演示只用正立页；前端接 `/pages` 后复测 |
| **契约正文滞后于表结构** | RC 四表已建，`01` 仍 1.3.5，`04` 仍 draft | RC 冻结时补 changelog |

---

## 2.6 出口条件对照

引用 `docs/Beta出口条件.md`（P1 起草，P7 2026-12-10 复核）。

| 判定项 | 标准 | 实测 | 结论 |
|---|---|---|---|
| **主链六步** | 容器环境不退化，双栏改动后复测 | #55/#56/#58 已关；B02-02 通过；B02-01 不适用 | ✅ |
| **S1 处置** | 所有 S1 有修复或降级/影响面 | BUG-034 部分修复（B10-01 3/5）；BUG-038 90°/270° 跨栏；均已写降级/影响面；BUG-039 已修复 | ✅（降级口径） |
| **用例结论** | 71 条逐条有结论 | 用例表 68/2/1/0，0 空白 | ✅（表） |
| **测试报告** | 报告逐条落结论 | #100 已于 12-13 关单，由本文件第二部分承担 | ✅（本文件） |
| **缺陷** | 无 S1 未处置 | 2 条 S1（BUG-034、BUG-038）均未真正修复 | ⚠️ |
| **燃尽** | 分母只增不减、改动公开 | B22 剩 3、B23 剩 3；#50/#149 不计，分母 58 | ✅ |

**结论**：用例表全部有结论，主链与降级处置成立；**测试报告 #100 由本文件第二部分承担**，出口条件 ③ 记 ✅。仍未修复的是 BUG-034/038，报告不能写成“功能全部修复”。

---

# 三、习得的软件工程原理、方法与技能

## 3.1 七条原理

> 以下 7 条从 #149 的组内反思中提炼（P7、P2、P3、P4、P5、P6 评论），保留“现象 → 原理 → 动作”，不重复测试报告。

1. **先定位，再优化**（拒答不一定靠调阈值）
   → 2026-12-11 排查拒答：检索片段已写明“绿色基础设施属于 HUE”，模型仍返回“本文未涉及”；固定问题和片段后，原提示词 3 次都拒答，换提示词 3 次都答对。先记录候选片段、相似度、模型原始回答，再决定改检索还是改 Prompt。证据：#149 评论、BUG-034。

2. **交付物 = 代码 + 迁移 + 运行镜像**
   → 2026-12-08 复测 R-06 出现 `5001`，实际是本地库缺 `papers.kb_id`、`chunks.reading_order`，跑迁移后恢复；#81 写 `reading_order` 时也撞过 `column does not exist`。另一头，BUG-039 的 PR #148 已合但 frontend 镜像没重建，仍能复现左侧被裁；本地 `npm run dev` 正常，容器 8081 却可能因 `.mjs` MIME 白屏。改表要三件套：文档 + 幂等迁移 + 存量库跑两遍；原始字节备份用 `cmd /c`，不用 PowerShell `>`。证据：#149 评论、BUG-027、R-06、BUG-039。

3. **动画只能做增强，不能承担可见性**
   → 同一篇 paper 94，一台机器高亮正常，另一台整个 2.8 秒 `opacity=0`；排查三天才发现后者开了“减少动画”。`forwards` 停在终帧 `opacity:0`，元素又没有默认 `opacity:1`，减少动画时浏览器直接落到终帧，框就被藏了。修复：补默认 `opacity:1`，并在 `prefers-reduced-motion: reduce` 下关闭动画（#129）。证据：#149 评论、BUG-037。

4. **一个字段只能有一个语义**
   → 检索 `total` 在 `source=arxiv` 时返回 104302（上游命中总数），双源合并时返回 20（去重后结果池），前端却复用“共找到 N 条”。字段名进入接口后，下游会默认它可比较；同语义只留一个字段，两种口径用不同字段并在契约写死。证据：#149 评论、契约 1.3.5、BUG-032。

5. **测试要隔离变量，也要覆盖边界路径**
   → B03-01 第一次用“这篇文献讲了什么”“主要贡献是什么”这类泛问题，多题 `citations=0`，差点把 bbox 判失败；改成 VAN 具体题后 10 题拿到 16 条 `precise`、0 条跨栏。BUG-039 则是另一类：`align-items: center` 在内容超宽时把 `.page-list` 推成负坐标，放大到约 140% 左侧被裁；换成 `align-self: flex-start` 后，50%/100%/150%/200% 两端都能滚。证据：B03-01、BUG-039、#149 评论。

6. **局部改善要放回整体验证**
   → 12-13 对照提示词时，12 个模拟问题的固定拒答从 4 次降到 0 次；但其中 2 题仍没答到核心，1 题把“会增加计算开销”说成“不能这样做”。同时记录拒答次数、是否切题、是否有依据、响应时间，不能只看一个指标。证据：#149 评论、B10-01。

7. **风险要分层：失败分性质，内部服务默认不暴露**
   → arXiv 429 被当普通网络异常重试两次、共 16 秒仍失败；OpenAlex 同样是 429，属突发限流，等 1 秒再试就能取到。配额型失败重试只会拖长响应，突发型才值得退避；按状态码和 `Retry-After` 分类处理。另一层是暴露面：11-27 ai-service 的 8000 仍映射宿主机，`/internal/*` 无鉴权；以后新增服务默认不映射端口，只保留前端 8081，对外演示 `AUTH_ENFORCE=true`。证据：#149 评论、BUG-025、BUG-030。

## 3.2 用到的技术与方法

| 领域 | 技术 | 用到 / 学到 |
|---|---|---|
| 前端 | Vue 3 + Element Plus | 阅读器、检索页、登录守卫、引用三态 |
| 前端 | PDF.js | canvas 渲染、viewport、bbox 百分比定位、缩放重算 |
| 后端 | Spring Boot 3.5.6 | JWT、`JdbcTemplate`、统一响应、异步解析、文件流 |
| AI | FastAPI + PyMuPDF + bge-m3 | 双栏块顺序、`reading_order`、`precise`/`block`、问答引用 |
| 数据 | PostgreSQL 16 + pgvector | 9 张表、`vector(1024)`、RC 四表、幂等迁移 |
| 部署 | Docker Compose | 五服务、healthcheck、nginx、环境变量、端口收敛 |
| 测试 | curl / psql / git | 接口直测、字段对账、用例表/BugList、燃尽与提交复核 |
