// 书签与批注逻辑单测（纯 Node，不启浏览器）
// 用法：cd frontend && node tests/test-reader-marks.mjs
import { pathToFileURL } from 'url'
import path from 'path'
import { fileURLToPath } from 'url'

const here = path.dirname(fileURLToPath(import.meta.url))
const SRC = path.join(here, '..', 'src')

// ---- 浏览器环境替身 ----
const store = new Map()
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
}
globalThis.window = {
  addEventListener: () => {},
  removeEventListener: () => {},
}

const {
  BOOKMARK_STYLES,
  HIGHLIGHT_COLORS,
  getBookmarkStyle,
  getHighlightColor,
  normalizeSelectionRects,
} = await import(pathToFileURL(path.join(SRC, 'constants/readerMarks.js')).href)

const { useBookmarks } = await import(
  pathToFileURL(path.join(SRC, 'composables/useBookmarks.js')).href
)
const { useAnnotations } = await import(
  pathToFileURL(path.join(SRC, 'composables/useAnnotations.js')).href
)

const results = []
function rec(id, name, pass, detail) {
  results.push({ id, name, pass, detail })
  console.log(`${pass ? 'PASS' : 'FAIL'}  ${id}  ${name}  — ${detail}`)
}

// M1 样式与颜色常量校验
{
  const okStyles = BOOKMARK_STYLES.length === 5 && getBookmarkStyle('unknown').id === 'ribbon'
  const okColors = HIGHLIGHT_COLORS.length === 5 && getHighlightColor('unknown').id === 'yellow'
  rec('M1', '书签 5 种样式 & 批注 5 种高亮色 + 缺省兜底', okStyles && okColors,
    `styles=${BOOKMARK_STYLES.length} colors=${HIGHLIGHT_COLORS.length}`)
}

// M2 选区坐标归一化：同行碎片合并、跨行保留、双栏不误合并
{
  const canvasRect = { left: 100, top: 200, width: 1002, height: 1002 }
  const domRects = [
    // 第 1 行左栏两个相邻词（gap=5px / 1000 = 0.005 <= 0.014 -> 合并）
    { left: 151, top: 301, right: 251, bottom: 321, width: 100, height: 20 },
    { left: 256, top: 302, right: 351, bottom: 321, width: 95, height: 19 },
    // 第 1 行右栏（gap=150px / 1000 = 0.15 > 0.014 -> 不应合并）
    { left: 501, top: 301, right: 701, bottom: 321, width: 200, height: 20 },
    // 第 2 行
    { left: 151, top: 341, right: 301, bottom: 361, width: 150, height: 20 },
  ]
  const { rects, bbox } = normalizeSelectionRects(domRects, canvasRect, 1, 1, 1000, 1000)
  const pass =
    rects.length === 3 &&
    rects[0].x0 === 0.05 &&
    rects[0].x1 === 0.25 &&
    rects[1].x0 === 0.4 &&
    bbox.bboxX0 === 0.05 &&
    bbox.bboxY0 === 0.1 &&
    bbox.bboxX1 === 0.6 &&
    bbox.bboxY1 === 0.16
  rec('M2', '选区坐标归一化：同行合并、双栏分离、生成整体 bbox', pass,
    `rects=${rects.length} bbox=${JSON.stringify(bbox)}`)
}

// M3 书签增删改查 + 排序 + 跨会话持久化恢复（离线/本地模式）
{
  store.clear()
  const bm1 = useBookmarks(42, () => ({ id: 7 }), () => true)
  await bm1.load()
  const a = await bm1.add({ page: 5, scrollRatio: 0.4, title: '实验结论', style: 'star' })
  const b = await bm1.add({ page: 2, scrollRatio: 0.1, title: '', style: 'flag' })
  await bm1.update(b.id, { title: '模型架构', style: 'pin' })

  // 模拟下次打开同一篇文章：新建 composable 实例重新 load()
  const bm2 = useBookmarks(42, () => ({ id: 7 }), () => true)
  await bm2.load()
  const ordered = bm2.bookmarks.value.map((x) => `${x.page}:${x.title}:${x.style}`).join(' | ')
  await bm2.remove(a.id)
  const pass =
    bm2.bookmarks.value.length === 1 &&
    ordered === '2:模型架构:pin | 5:实验结论:star' &&
    bm2.bookmarksByPage.value.get(2)?.length === 1
  rec('M3', '书签添加/样式命名/改名/排序/下次阅读恢复/删除', pass, ordered)
}

// M4 批注增删改查 + 颜色切换 + 跨会话持久化恢复（离线/本地模式）
{
  store.clear()
  const an1 = useAnnotations(42, () => ({ id: 7 }), () => true)
  await an1.load()
  const created = await an1.add({
    page: 3,
    quote: 'Self-attention connects all positions with constant operations.',
    content: '复杂度相比 RNN 的关键优势',
    color: 'green',
    bbox: { bboxX0: 0.1, bboxY0: 0.3, bboxX1: 0.7, bboxY1: 0.35 },
    rects: [{ x0: 0.1, y0: 0.3, x1: 0.7, y1: 0.35 }],
  })
  await an1.update(created.id, { color: 'purple', content: '核心创新点' })

  const an2 = useAnnotations(42, () => ({ id: 7 }), () => true)
  await an2.load()
  const item = an2.annotations.value[0]
  const pass =
    an2.annotations.value.length === 1 &&
    item.quote.includes('Self-attention') &&
    item.content === '核心创新点' &&
    item.color === 'purple' &&
    item.rects.length === 1 &&
    an2.annotationsByPage.value.get(3)?.length === 1
  await an2.remove(item.id)
  rec('M4', '批注创建/原句与高亮色/编辑/持久化恢复/删除', pass && an2.annotations.value.length === 0,
    `${item.page}p color=${item.color} content=${item.content}`)
}

const passed = results.filter((r) => r.pass).length
console.log(`\nSUMMARY ${passed}/${results.length} passed`)
if (passed !== results.length) process.exitCode = 1
