// 阅读器书签样式与批注高亮色常量 + 选区坐标归一化工具

export const BOOKMARK_STYLES = [
  {
    id: 'ribbon',
    label: '朱砂折角',
    color: '#b23a2a',
    softBg: '#f3e2dc',
    path: 'M6 3h12a1 1 0 0 1 1 1v17l-7-4.2L5 21V4a1 1 0 0 1 1-1z',
  },
  {
    id: 'star',
    label: '星标重点',
    color: '#c48615',
    softBg: '#f8edd6',
    path: 'M12 2.8l2.85 5.77 6.37.93-4.61 4.49 1.09 6.34L12 17.34 6.3 20.33l1.09-6.34L2.78 9.5l6.37-.93L12 2.8z',
  },
  {
    id: 'flag',
    label: '松墨旗标',
    color: '#2f6b4f',
    softBg: '#e3efe8',
    path: 'M5 3v18M5 4h12.5l-2.6 4.5 2.6 4.5H5',
    strokeOnly: true,
  },
  {
    id: 'pin',
    label: '靛青图钉',
    color: '#2d5f8f',
    softBg: '#e2ecf5',
    path: 'M12 21v-7m-5-1h10l-1.5-3V5h1.5V3H7v2h1.5v5L7 13z',
  },
  {
    id: 'tag',
    label: '紫檀标签',
    color: '#7e4a7b',
    softBg: '#f1e6f0',
    path: 'M4 6a2 2 0 0 1 2-2h5.2a2 2 0 0 1 1.41.59l7.2 7.2a2 2 0 0 1 0 2.82l-5.2 5.2a2 2 0 0 1-2.82 0l-7.2-7.2A2 2 0 0 1 4 11.2V6z',
  },
]

export const HIGHLIGHT_COLORS = [
  {
    id: 'yellow',
    label: '暖黄',
    swatch: '#f2c94c',
    fill: 'rgba(246, 213, 92, 0.48)',
    border: '#c99b18',
    quoteBg: 'rgba(246, 213, 92, 0.20)',
  },
  {
    id: 'green',
    label: '青竹',
    swatch: '#58b37c',
    fill: 'rgba(104, 194, 138, 0.40)',
    border: '#2f8552',
    quoteBg: 'rgba(104, 194, 138, 0.17)',
  },
  {
    id: 'blue',
    label: '晴蓝',
    swatch: '#5ea7e3',
    fill: 'rgba(106, 179, 238, 0.40)',
    border: '#2a73b0',
    quoteBg: 'rgba(106, 179, 238, 0.17)',
  },
  {
    id: 'pink',
    label: '绯红',
    swatch: '#e87e75',
    fill: 'rgba(240, 136, 128, 0.42)',
    border: '#c2463c',
    quoteBg: 'rgba(240, 136, 128, 0.18)',
  },
  {
    id: 'purple',
    label: '丁香紫',
    swatch: '#a680e6',
    fill: 'rgba(182, 144, 240, 0.40)',
    border: '#7246b8',
    quoteBg: 'rgba(182, 144, 240, 0.17)',
  },
]

export function getBookmarkStyle(styleId) {
  return BOOKMARK_STYLES.find((s) => s.id === styleId) || BOOKMARK_STYLES[0]
}

export function getHighlightColor(colorId) {
  return HIGHLIGHT_COLORS.find((c) => c.id === colorId) || HIGHLIGHT_COLORS[0]
}

function clamp01(value) {
  return Math.max(0, Math.min(1, value))
}

function round4(value) {
  return Math.round(value * 10000) / 10000
}

/**
 * 将选区的 DOMRect 列表归一化为相对 PDF 画布内框（0~1）的矩形集合，
 * 并合并同一行内紧邻/重叠的碎片矩形，同时避免跨双栏中缝误合并。
 */
export function normalizeSelectionRects(
  domRects,
  canvasRect,
  clientLeft = 0,
  clientTop = 0,
  clientWidth = 0,
  clientHeight = 0
) {
  const width = clientWidth || canvasRect?.width || 0
  const height = clientHeight || canvasRect?.height || 0
  if (!domRects || !canvasRect || width <= 0 || height <= 0) {
    return { rects: [], bbox: null }
  }

  const originX = canvasRect.left + clientLeft
  const originY = canvasRect.top + clientTop
  const raw = []

  for (const r of Array.from(domRects)) {
    if (!r || r.width < 1 || r.height < 1) continue
    // 跳过完全落在当前页外的矩形（跨页选择时只取当前锚点页）
    if (r.right <= originX || r.left >= originX + width || r.bottom <= originY || r.top >= originY + height) {
      continue
    }
    const x0 = clamp01((r.left - originX) / width)
    const y0 = clamp01((r.top - originY) / height)
    const x1 = clamp01((r.right - originX) / width)
    const y1 = clamp01((r.bottom - originY) / height)
    if (x1 - x0 < 0.001 || y1 - y0 < 0.001) continue
    raw.push({ x0, y0, x1, y1 })
  }

  if (!raw.length) {
    return { rects: [], bbox: null }
  }

  // 按行（y0）及横向（x0）排序
  raw.sort((a, b) => (Math.abs(a.y0 - b.y0) > 0.006 ? a.y0 - b.y0 : a.x0 - b.x0))

  // 合并同一行内垂直高度高度重合、且水平间距小于双栏中缝阈值的碎片
  const merged = []
  for (const rect of raw) {
    let absorbed = false
    for (const target of merged) {
      const overlapY = Math.min(target.y1, rect.y1) - Math.max(target.y0, rect.y0)
      const minH = Math.min(target.y1 - target.y0, rect.y1 - rect.y0)
      const sameLine = minH > 0 && overlapY / minH >= 0.55
      const horizontalGap = Math.max(rect.x0 - target.x1, target.x0 - rect.x1)
      if (sameLine && horizontalGap <= 0.014) {
        target.x0 = Math.min(target.x0, rect.x0)
        target.y0 = Math.min(target.y0, rect.y0)
        target.x1 = Math.max(target.x1, rect.x1)
        target.y1 = Math.max(target.y1, rect.y1)
        absorbed = true
        break
      }
    }
    if (!absorbed) {
      merged.push({ ...rect })
    }
  }

  const rects = merged.map((r) => ({
    x0: round4(r.x0),
    y0: round4(r.y0),
    x1: round4(r.x1),
    y1: round4(r.y1),
  }))

  let minX = 1
  let minY = 1
  let maxX = 0
  let maxY = 0
  for (const r of rects) {
    if (r.x0 < minX) minX = r.x0
    if (r.y0 < minY) minY = r.y0
    if (r.x1 > maxX) maxX = r.x1
    if (r.y1 > maxY) maxY = r.y1
  }

  return {
    rects,
    bbox: {
      bboxX0: minX,
      bboxY0: minY,
      bboxX1: maxX,
      bboxY1: maxY,
    },
  }
}

export function formatMarkTime(isoString) {
  if (!isoString) return ''
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return ''
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  const hh = String(date.getHours()).padStart(2, '0')
  const mm = String(date.getMinutes()).padStart(2, '0')
  return `${m}-${d} ${hh}:${mm}`
}
