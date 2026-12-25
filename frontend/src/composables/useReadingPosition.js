import { computed, shallowRef } from 'vue'
import { getPaperChunks } from '../api/papers'

function hasBox(box) {
  return [box.bboxX0, box.bboxX1, box.bboxY0, box.bboxY1].every(Number.isFinite)
    && box.bboxX0 >= 0 && box.bboxX0 < box.bboxX1 && box.bboxX1 <= 1
    && box.bboxY0 >= 0 && box.bboxY0 < box.bboxY1 && box.bboxY1 <= 1
}

function column(box) {
  if (box.bboxX1 <= 0.52 && box.bboxX0 < 0.4) return '左栏'
  if (box.bboxX0 >= 0.48 && box.bboxX1 > 0.6) return '右栏'
  return ''
}

export function useReadingPosition(paperId, user, container, canvases) {
  const owner = user?.id ?? user?.userId ?? user?.username
  const key = owner == null ? null : `papermind:position:${owner}:${paperId}`
  const current = shallowRef(null)
  const pages = new Map()
  const requested = new Set()
  let total = 0
  let complete = false
  let lastScroll = null
  let lastLeft = null
  let pinned = null

  const progress = computed(() => current.value && total
    ? Math.min(100, Math.floor((current.value.chunkIndex + 1) * 100 / total))
    : null)

  function index(items) {
    for (const chunk of items) {
      if (!Number.isInteger(chunk.chunkIndex) || chunk.chunkIndex < 0) continue
      const blocks = chunk.blocks?.filter(hasBox) ?? []
      for (const box of blocks.length ? blocks : [chunk]) {
        if (!hasBox(box)) continue
        const page = box.page ?? chunk.page
        if (!pages.has(page)) pages.set(page, new Map())
        const id = `${chunk.chunkIndex}:${box.blockIndex ?? 0}`
        pages.get(page).set(id, { ...box, page, chunkIndex: chunk.chunkIndex })
      }
    }
  }

  // 全文接口最多返回 500 条。遇到截断才按物理页补取，不用单页 total 覆盖全文总数。
  function fetchPage(page) {
    if (complete || !total || requested.has(page)) return
    requested.add(page)
    return getPaperChunks(paperId, page).then(data => {
      index(data.items)
      return true
    }).catch(() => {
      requested.delete(page)
      return false
    })
  }

  async function load() {
    const data = await getPaperChunks(paperId)
    total = data.total
    complete = data.items.length >= total
    index(data.items)
    const cutoff = data.items.at(-1)?.page
    for (const page of pages.keys()) {
      if (page < cutoff) requested.add(page)
    }
    if (!key) return
    const saved = JSON.parse(localStorage.getItem(key))
    if (!saved || !canvases.has(saved.page)) return
    await fetchPage(saved.page)
    return pages.get(saved.page)?.get(`${saved.chunkIndex}:${saved.blockIndex ?? 0}`)
  }

  function select(box) {
    if (current.value === box) return
    current.value = box
    if (!key || !box) return
    const { page, chunkIndex, blockIndex } = box
    try {
      localStorage.setItem(key, JSON.stringify({ page, chunkIndex, blockIndex }))
    } catch {
      // 浏览器禁用本地存储时仍可在当前阅读器中回跳。
    }
  }

  function columnLabel() {
    const box = current.value
    if (!box) return ''
    const side = column(box)
    if (!side) return ''
    for (const other of pages.get(box.page).values()) {
      if (column(other) && column(other) !== side) return side
    }
    return ''
  }

  // 引用中的 chunkId 是数据库主键，不能当作本文的 chunkIndex。
  function matchingBox(target) {
    let best = null
    let score = 0
    for (const box of pages.get(target.page)?.values() ?? []) {
      const width = Math.min(box.bboxX1, target.bboxX1) - Math.max(box.bboxX0, target.bboxX0)
      const height = Math.min(box.bboxY1, target.bboxY1) - Math.max(box.bboxY0, target.bboxY0)
      if (width <= 0 || height <= 0) continue
      const area = (box.bboxX1 - box.bboxX0) * (box.bboxY1 - box.bboxY0)
      const overlap = width * height / area
      if (overlap > score) {
        best = box
        score = overlap
      }
    }
    return best
  }

  function scrollToBox(box, left) {
    const el = container.value
    const canvas = canvases.get(box.page)
    if (!el || !canvas) return
    const viewport = el.getBoundingClientRect()
    const rect = canvas.getBoundingClientRect()
    const center = (box.bboxX0 + box.bboxX1) / 2
    el.scrollTo({
      top: el.scrollTop + rect.top + canvas.clientTop - viewport.top + box.bboxY0 * canvas.clientHeight - 40,
      left: left ?? (el.scrollLeft + rect.left + canvas.clientLeft - viewport.left + center * canvas.clientWidth - el.clientWidth / 2),
      behavior: 'instant',
    })
    // 主动回跳时同一高度可能看见另一栏，等用户滚动再恢复可见块判定。
    pinned = { top: el.scrollTop, left: el.scrollLeft, box }
    lastScroll = el.scrollTop
    lastLeft = el.scrollLeft
    select(Number.isInteger(box.chunkIndex) ? box : matchingBox(box))
  }

  function pinnedBox() {
    const el = container.value
    if (pinned && el && pinned.top === el.scrollTop && pinned.left === el.scrollLeft) {
      return pinned.box
    }
    return null
  }

  function update(visiblePages) {
    const el = container.value
    if (!el || !total) return null
    if (pinnedBox()) {
      if (!current.value) select(matchingBox(pinned.box))
      return current.value
    }
    pinned = null
    const viewport = el.getBoundingClientRect()
    let last = null
    for (const page of visiblePages) {
      const canvas = canvases.get(page)
      const rect = canvas.getBoundingClientRect()
      const x = rect.left + canvas.clientLeft
      const y = rect.top + canvas.clientTop
      for (const box of pages.get(page)?.values() ?? []) {
        if (x + box.bboxX1 * canvas.clientWidth <= viewport.left ||
            x + box.bboxX0 * canvas.clientWidth >= viewport.left + el.clientWidth ||
            y + box.bboxY1 * canvas.clientHeight <= viewport.top ||
            y + box.bboxY0 * canvas.clientHeight >= viewport.top + el.clientHeight) continue
        if (!last || box.chunkIndex > last.chunkIndex ||
            (box.chunkIndex === last.chunkIndex && box.blockIndex > last.blockIndex)) last = box
      }
    }
    // 右栏较短时继续下滚可能只剩左栏可见，不能把阅读进度倒退到左栏。
    const prev = current.value
    if (prev && lastScroll != null && lastLeft === el.scrollLeft && el.scrollTop >= lastScroll && visiblePages.includes(prev.page)
        && (!last || last.chunkIndex < prev.chunkIndex)) last = prev
    lastScroll = el.scrollTop
    lastLeft = el.scrollLeft
    select(last)
    return last
  }

  return { current, progress, load, fetchPage, update, columnLabel, scrollToBox, pinnedBox }
}
