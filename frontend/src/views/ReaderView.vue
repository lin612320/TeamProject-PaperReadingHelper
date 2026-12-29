<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { getPaper, getPaperPages, askQuestion, explainText } from '../api/papers'
import { useSettings } from '../composables/useSettings'
import { useAuth } from '../composables/useAuth'
import { useReadingHeartbeat } from '../composables/useReadingHeartbeat'
import { useReadingPosition } from '../composables/useReadingPosition'
import { useBookmarks } from '../composables/useBookmarks'
import { useAnnotations } from '../composables/useAnnotations'
import { useToast } from '../composables/useToast'
import { getBookmarkStyle, getHighlightColor, normalizeSelectionRects } from '../constants/readerMarks'
import * as pdfjsLib from 'pdfjs-dist'
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import PomodoroTimer from '../components/PomodoroTimer.vue'
import ReaderPages from '../components/ReaderPages.vue'
import QaPaperPicker from '../components/QaPaperPicker.vue'
import BookmarkPopover from '../components/BookmarkPopover.vue'
import AnnotationComposer from '../components/AnnotationComposer.vue'
import AnnotationPanel from '../components/AnnotationPanel.vue'

const toast = useToast()

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl

const route = useRoute()
const { settings, isConfigured } = useSettings()
const { auth } = useAuth()
const paperId = Number(route.params.paperId)
const heartbeat = useReadingHeartbeat()

const PDF_API_BASE = import.meta.env.VITE_API_BASE || ''
const FALLBACK_SAMPLE = '/sample.pdf'

function formatPdfError(error) {
  const msg = error?.message || ''

  if (/[\u4e00-\u9fa5]/.test(msg)) return msg
  if (
    msg.includes('fake worker') ||
    msg.includes('Failed to load module script') ||
    msg.includes('MIME type') ||
    msg.includes('workerSrc') ||
    msg.includes('Cannot use the specified')
  ) {
    return 'PDF 渲染组件加载失败，请刷新页面重试；若持续出现，请联系管理员检查静态资源配置'
  }
  if (msg.includes('Failed to fetch') || msg.includes('NetworkError') || msg.includes('server response')) {
    return '无法连接到服务器，请检查网络或后端服务是否启动'
  }
  if (msg.includes('Invalid PDF') || msg.includes('Invalid structure') || msg.includes('corrupt')) {
    return '这份 PDF 文件已损坏或格式不支持，无法打开'
  }
  if (msg.includes('password') || msg.includes('Password')) {
    return '这份 PDF 已加密，请提供密码后再试'
  }
  if (msg.includes('RenderingCancelled')) {
    return ''
  }
  return 'PDF 加载失败，请稍后重试'
}

const canvasEls = new Map()
const textLayerEls = new Map()
const textLayerTasks = new Map()
const pdfLoading = ref(true)
const pdfErrorMessage = ref('')
const usingSample = ref(false)
const pageCount = ref(0)
const renderedPages = ref(0)
const DEFAULT_SCALE = 1.15
const scale = ref(DEFAULT_SCALE)
const pdfDoc = shallowRef(null)
const pageGeometry = new Map()

// #158：接口和 PDF.js 都以旋转后的可视页为准。旧服务或样本缺少元数据时使用 PDF 自身尺寸。
function pageViewport(page) {
  const meta = pageGeometry.get(page.pageNumber)
  const viewport = page.getViewport({ scale: scale.value })
  if (meta && (meta.pageRotate !== viewport.rotation ||
      Math.abs(meta.pageWidth - viewport.width / viewport.scale) > 0.01 ||
      Math.abs(meta.pageHeight - viewport.height / viewport.scale) > 0.01)) {
    pageGeometry.delete(page.pageNumber)
  }
  return viewport
}
let renderTasks = []

// ===== #60 渲染调度 =====
let renderEpoch = 0
let disposed = false
let zoomDebounceTimer = 0
let pendingZoomDelta = 0
let lazyRenderTimer = 0
const bitmapScale = new Map()
const pageRenderedScale = new Map()
const pageTextLayerScale = new Map()
const renderingPages = new Set()

function cancelRenderTasks() {
  renderTasks.forEach((task) => {
    try {
      task.cancel()
    } catch {
      // 任务可能已结束，忽略
    }
  })
  renderTasks = []
}

function markPageRendered(pageNumber) {
  pageRenderedScale.set(pageNumber, scale.value)
  bitmapScale.set(pageNumber, scale.value)
  if (pageNumber > renderedPages.value) renderedPages.value = pageNumber
}

function isPageStale(pageNumber) {
  return pageRenderedScale.get(pageNumber) !== scale.value
}

/** 缩放时先撑开未重绘页的显示尺寸：布局立刻正确，旧位图当临时预览 */
function applyStaleLayout(nextScale) {
  canvasEls.forEach((canvas, pageNumber) => {
    if (!canvas || !canvas.width) return
    const from = bitmapScale.get(pageNumber) || scale.value
    const ratio = nextScale / from
    canvas.style.width = `${Math.round(canvas.width * ratio)}px`
    canvas.style.height = `${Math.round(canvas.height * ratio)}px`
  })
}

function clearStaleLayout(canvas) {
  if (!canvas) return
  canvas.style.width = ''
  canvas.style.height = ''
}

function clearTextLayers() {
  textLayerTasks.forEach((t) => {
    try {
      t.cancel?.()
    } catch {
    }
  })
  textLayerTasks.clear()
  textLayerEls.forEach((el) => {
    if (!el) return
    el.textContent = ''
    // 旧文字层的绝对定位尺寸会撑大滚动区域，导致缩小后页面偏离中心。
    el.style.removeProperty('width')
    el.style.removeProperty('height')
    el.style.removeProperty('--total-scale-factor')
    el.removeAttribute('data-main-rotation')
  })
  pageTextLayerScale.clear()
}

/** 渲染单页：缩放后只画当前页，滚动后补画可视页 */
async function renderPage(pageNumber, epoch = renderEpoch) {
  const canvas = canvasEls.get(pageNumber)
  if (!pdfDoc.value || !canvas) return false
  // 同一张 canvas 不能并发 render，否则 pdf.js 会抛错
  if (renderingPages.has(pageNumber)) return false
  renderingPages.add(pageNumber)

  try {
    const page = await pdfDoc.value.getPage(pageNumber)
    if (epoch !== renderEpoch) return false

    const viewport = pageViewport(page)
    canvas.width = Math.floor(viewport.width)
    canvas.height = Math.floor(viewport.height)
    clearStaleLayout(canvas)

    const task = page.render({
      canvas,
      canvasContext: canvas.getContext('2d'),
      viewport,
    })
    renderTasks.push(task)
    await task.promise
    if (epoch !== renderEpoch) return false

    markPageRendered(pageNumber)
    return true
  } finally {
    renderingPages.delete(pageNumber)
  }
}

async function ensureTextLayer(pageNumber, epoch = renderEpoch) {
  const textLayerEl = textLayerEls.get(pageNumber)
  const canvas = canvasEls.get(pageNumber)
  if (!pdfDoc.value || !textLayerEl || !canvas) return
  if (pageTextLayerScale.get(pageNumber) === scale.value) return

  const prev = textLayerTasks.get(pageNumber)
  if (prev) {
    try {
      prev.cancel?.()
    } catch {
      // 忽略
    }
    textLayerTasks.delete(pageNumber)
  }

  const page = await pdfDoc.value.getPage(pageNumber)
  if (epoch !== renderEpoch) return
  const viewport = pageViewport(page)
  const textContent = await page.getTextContent()
  if (epoch !== renderEpoch) return

  textLayerEl.textContent = ''

  const textLayer = new pdfjsLib.TextLayer({
    textContentSource: textContent,
    container: textLayerEl,
    viewport,
  })
  textLayerTasks.set(pageNumber, textLayer)
  await textLayer.render()
  if (epoch !== renderEpoch) return
  pageTextLayerScale.set(pageNumber, scale.value)

  // canvas 可能被 max-width:100% 缩放，让 text layer 跟随显示尺寸
  const meta = pageGeometry.get(pageNumber)
  const pageWidth = meta?.pageWidth ?? viewport.width / viewport.scale
  textLayerEl.style.setProperty('--total-scale-factor', canvas.clientWidth / pageWidth)
  alignRotatedCitation(pageNumber)
}

// ===== #6 翻页 / 缩放 =====
const ZOOM_MIN = 0.5 //更改缩放倍率使与#59中的50% 100% 200%档相适应
const ZOOM_MAX = 2.5
const ZOOM_STEP = 0.25

const scrollContainer = ref(null)
const readerFrame = ref(null)
const stageInner = ref(null)
const fullscreen = ref(false)
const expandInWindow = ref(false)
const immersive = computed(() => fullscreen.value || expandInWindow.value)
const railMode = ref(window.innerWidth <= 1024 ? 'hidden' : 'numbers')
const lastRail = ref('numbers')
const qaOpen = ref(window.innerWidth > 860 || route.query.focus === 'qa')
const sideTab = ref('qa')
const timerSlot = ref(null)
const toolbarIdle = ref(false)
let hideTimer
let normalLayout
let resizeTimer
const READING_WIDTH = 940

function resizeImmersive() {
  clearTimeout(resizeTimer)
  if (!immersive.value) return
  resizeTimer = setTimeout(() => {
    if (immersive.value) fitWidth(READING_WIDTH, true)
  }, 180)
}

function wakeToolbar() {
  if (!immersive.value) return
  toolbarIdle.value = false
  clearTimeout(hideTimer)
  hideTimer = setTimeout(() => { toolbarIdle.value = true }, 3000)
}

function toggleRail() {
  if (railMode.value === 'hidden') {
    railMode.value = lastRail.value
    if (window.innerWidth <= 860) qaOpen.value = false
  } else {
    lastRail.value = railMode.value
    railMode.value = 'hidden'
  }
}

function jumpFromRail(page) {
  if (immersive.value || window.innerWidth <= 860) toggleRail()
  goToPage(page)
}

function toggleQa() {
  qaOpen.value = !qaOpen.value
  if (qaOpen.value && window.innerWidth <= 860 && railMode.value !== 'hidden') toggleRail()
}

function syncFullscreen() {
  fullscreen.value = document.fullscreenElement === readerFrame.value
}

function exitWindowMode(event) {
  if (event.key === 'Escape') {
    if (bookmarkOpen.value) {
      bookmarkOpen.value = false
      return
    }
    if (annotationComposerVisible.value) {
      cancelAnnotationComposer()
      return
    }
    expandInWindow.value = false
  }
}

async function toggleFullscreen() {
  if (expandInWindow.value) {
    expandInWindow.value = false
    return
  }
  try {
    if (fullscreen.value) await document.exitFullscreen()
    else await readerFrame.value.requestFullscreen()
  } catch {
    // 嵌入窗口等环境可能禁用浏览器全屏，仍可铺满当前标签页。
    expandInWindow.value = !document.fullscreenElement
  }
}
const pageEls = new Map()
const currentPage = ref(1)
const pageInput = ref(1)
const editingPage = ref(false)
const zooming = ref(false)

const position = useReadingPosition(paperId, auth.value.user, scrollContainer, canvasEls)
const { progress } = position
const returnAnchor = shallowRef(null)

// ===== 书签与批注状态 =====
const bookmarkStore = useBookmarks(paperId, () => auth.value.user, () => usingSample.value)
const annotationStore = useAnnotations(paperId, () => auth.value.user, () => usingSample.value)
const { bookmarks, bookmarksByPage } = bookmarkStore
const { annotations, annotationsByPage } = annotationStore

const bookmarkOpen = ref(false)
const bookmarkSaving = ref(false)
const annotationComposerVisible = ref(false)
const annotationComposerPos = ref({ top: '0px', left: '0px' })
const annotationSaving = ref(false)
const draftAnnotationColor = ref('yellow')
const draftAnnotation = ref(null)
const pendingSelectionMeta = ref(null)
const activeAnnotationId = ref(null)
const focusedAnnotation = ref(null)
let annotationPulseTimer = 0
let annotationPulseSeq = 0

function captureCurrentPageScrollRatio(page) {
  const container = scrollContainer.value
  const el = pageEls.get(page)
  if (!container || !el || !el.offsetHeight) return 0
  const top = pageOffsetTop(el, container)
  return Math.min(1, Math.max(0, (container.scrollTop - top) / el.offsetHeight))
}

async function handleAddBookmark({ title, style, onDone }) {
  if (bookmarkSaving.value) return
  bookmarkSaving.value = true
  try {
    const scrollRatio = captureCurrentPageScrollRatio(currentPage.value)
    const created = await bookmarkStore.add({
      page: currentPage.value,
      scrollRatio,
      title,
      style,
    })
    onDone?.(true)
    toast.info(`已添加书签「${created.title}」`)
  } catch (error) {
    onDone?.(false)
    toast.error(error.message || '添加书签失败')
  } finally {
    bookmarkSaving.value = false
  }
}

async function handleUpdateBookmark({ id, title, style }) {
  try {
    await bookmarkStore.update(id, { title, style })
    toast.info('书签已更新')
  } catch (error) {
    toast.error(error.message || '更新书签失败')
  }
}

async function handleDeleteBookmark(id) {
  try {
    await bookmarkStore.remove(id)
    toast.info('已删除书签')
  } catch (error) {
    toast.error(error.message || '删除书签失败')
  }
}

function ensurePageReady(target) {
  if (!pdfLoading.value && !zooming.value) {
    const epoch = renderEpoch
    const ready = isPageStale(target) ? renderPage(target, epoch) : Promise.resolve()
    ready.then(() => ensureTextLayer(target, epoch)).catch(() => {})
  }
}

function jumpToBookmark(bm) {
  if (!bm || !isValidPage(bm.page)) return
  const container = scrollContainer.value
  const target = Number(bm.page)
  const el = pageEls.get(target)
  if (!container || !el) return

  if (!returnAnchor.value) returnAnchor.value = captureAnchor(container)
  const ratio = Math.min(1, Math.max(0, Number(bm.scrollRatio) || 0))
  const top = Math.max(0, pageOffsetTop(el, container) + ratio * (el.offsetHeight || 0) - 4)

  currentPage.value = target
  pageInput.value = target
  container.scrollTo({ top, behavior: 'smooth' })
  flashPage(target)
  ensurePageReady(target)
}

function getAnnotationRects(ann) {
  if (!ann) return []
  if (Array.isArray(ann.rects) && ann.rects.length > 0) {
    return ann.rects.filter(
      (r) =>
        r &&
        Number.isFinite(Number(r.x0)) &&
        Number.isFinite(Number(r.y0)) &&
        Number.isFinite(Number(r.x1)) &&
        Number.isFinite(Number(r.y1)) &&
        Number(r.x1) > Number(r.x0) &&
        Number(r.y1) > Number(r.y0)
    )
  }
  if (
    ann.bboxX0 != null &&
    ann.bboxY0 != null &&
    ann.bboxX1 != null &&
    ann.bboxY1 != null
  ) {
    return [{ x0: ann.bboxX0, y0: ann.bboxY0, x1: ann.bboxX1, y1: ann.bboxY1 }]
  }
  return []
}

function annotationRectStyle(rect, colorId) {
  const palette = getHighlightColor(colorId)
  return {
    left: `${Number(rect.x0) * 100}%`,
    top: `${Number(rect.y0) * 100}%`,
    width: `${(Number(rect.x1) - Number(rect.x0)) * 100}%`,
    height: `${(Number(rect.y1) - Number(rect.y0)) * 100}%`,
    '--hl-fill': palette.fill,
    '--hl-border': palette.border,
  }
}

function clearAnnotationPulse() {
  clearTimeout(annotationPulseTimer)
  annotationPulseTimer = 0
  focusedAnnotation.value = null
}

function openAnnotationComposer() {
  const meta = pendingSelectionMeta.value
  if (!meta || !meta.quote) return

  explainBubbleVisible.value = false
  explainPanelVisible.value = false

  draftAnnotation.value = {
    page: meta.page,
    quote: meta.quote,
    rects: meta.rects,
    bbox: meta.bbox,
  }

  const container = scrollContainer.value
  if (container && meta.anchorRect) {
    const scrollRect = container.getBoundingClientRect()
    const rawLeft = meta.anchorRect.left - scrollRect.left + container.scrollLeft
    const maxLeft = Math.max(12, container.scrollWidth - 368)
    const left = Math.min(maxLeft, Math.max(12, rawLeft))
    const estHeight = 250
    const spaceBelow = scrollRect.bottom - meta.anchorRect.bottom
    const belowTop = meta.anchorRect.bottom - scrollRect.top + container.scrollTop + 10
    const aboveTop = meta.anchorRect.top - scrollRect.top + container.scrollTop - estHeight - 10
    const top = spaceBelow < estHeight && aboveTop >= 12 ? aboveTop : belowTop
    annotationComposerPos.value = {
      top: `${Math.max(12, top)}px`,
      left: `${left}px`,
    }
  }
  annotationComposerVisible.value = true
}

function cancelAnnotationComposer() {
  annotationComposerVisible.value = false
  draftAnnotation.value = null
  window.getSelection()?.removeAllRanges()
}

async function saveNewAnnotation({ color, content }) {
  const draft = draftAnnotation.value
  if (!draft || annotationSaving.value) return
  annotationSaving.value = true
  try {
    const created = await annotationStore.add({
      page: draft.page,
      quote: draft.quote,
      content,
      color,
      bbox: draft.bbox,
      rects: draft.rects,
    })
    draftAnnotationColor.value = color
    annotationComposerVisible.value = false
    draftAnnotation.value = null
    window.getSelection()?.removeAllRanges()

    qaOpen.value = true
    sideTab.value = 'annotations'
    activeAnnotationId.value = created.id
    if (window.innerWidth <= 860 && railMode.value !== 'hidden') toggleRail()

    await nextTick()
    const card = document.querySelector(`[data-annotation-id="${created.id}"]`)
    card?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    toast.info('已保存批注')
  } catch (error) {
    toast.error(error.message || '保存批注失败')
  } finally {
    annotationSaving.value = false
  }
}

async function handleUpdateAnnotation({ id, content, color }) {
  try {
    await annotationStore.update(id, { content, color })
    toast.info('批注已更新')
  } catch (error) {
    toast.error(error.message || '更新批注失败')
  }
}

async function handleDeleteAnnotation(id) {
  try {
    await annotationStore.remove(id)
    if (String(activeAnnotationId.value) === String(id)) activeAnnotationId.value = null
    if (String(focusedAnnotation.value?.id) === String(id)) clearAnnotationPulse()
    toast.info('已删除批注')
  } catch (error) {
    toast.error(error.message || '删除批注失败')
  }
}

function jumpToAnnotation(ann) {
  if (!ann || !isValidPage(ann.page)) return
  if (immersive.value || window.innerWidth <= 860) qaOpen.value = false

  const container = scrollContainer.value
  if (!container) return
  if (!returnAnchor.value) returnAnchor.value = captureAnchor(container)

  const target = Number(ann.page)
  const rects = getAnnotationRects(ann)
  activeAnnotationId.value = ann.id

  clearAnnotationPulse()
  if (rects.length > 0) {
    focusedAnnotation.value = {
      id: ann.id,
      page: target,
      rects,
      color: ann.color || 'yellow',
      key: ++annotationPulseSeq,
    }
    annotationPulseTimer = setTimeout(() => {
      focusedAnnotation.value = null
    }, 2600)
  }

  const canvas = canvasEls.get(target)
  const hasBbox = ann.bboxY0 != null && Number.isFinite(Number(ann.bboxY0))
  if (canvas && hasBbox) {
    const viewport = container.getBoundingClientRect()
    const rect = canvas.getBoundingClientRect()
    const x0 = Number.isFinite(Number(ann.bboxX0)) ? Number(ann.bboxX0) : 0
    const x1 = Number.isFinite(Number(ann.bboxX1)) ? Number(ann.bboxX1) : 1
    const y0 = Number(ann.bboxY0)
    const centerX = (x0 + x1) / 2
    const top = Math.max(
      0,
      container.scrollTop + rect.top + canvas.clientTop - viewport.top + y0 * canvas.clientHeight - 120
    )
    const left = Math.max(
      0,
      container.scrollLeft + rect.left + canvas.clientLeft - viewport.left + centerX * canvas.clientWidth - container.clientWidth / 2
    )
    currentPage.value = target
    pageInput.value = target
    container.scrollTo({ top, left, behavior: 'smooth' })
  } else {
    goToPage(target)
    flashPage(target)
  }

  ensurePageReady(target)
}

let scrollRafId = 0

const zoomLevels = computed(() =>
  [...new Set([0.5, 0.75, 1, DEFAULT_SCALE, 1.25, 1.4, 1.5, 1.75, 2, 2.25, 2.5, scale.value])].sort((a, b) => a - b)
)
const canPrev = computed(() => !pdfLoading.value && currentPage.value > 1)
const canNext = computed(() => !pdfLoading.value && currentPage.value < pageCount.value)
const canZoomIn = computed(
  () => !pdfLoading.value && !zooming.value && scale.value < ZOOM_MAX - 1e-6
)
const canZoomOut = computed(
  () => !pdfLoading.value && !zooming.value && scale.value > ZOOM_MIN + 1e-6
)

function setCanvasEl(pageNumber, el) {
  if (el) canvasEls.set(pageNumber, el)
  else canvasEls.delete(pageNumber)
}

function setTextLayerEl(pageNumber, el) {
  if (el) textLayerEls.set(pageNumber, el)
  else textLayerEls.delete(pageNumber)
}

function setPageEl(pageNumber, el) {
  if (el) pageEls.set(pageNumber, el)
  else pageEls.delete(pageNumber)
}

async function openDocument() {
  const url = `${PDF_API_BASE}/api/papers/${encodeURIComponent(paperId)}/file`

  // pdf.js 走自己的网络层拉 PDF，不经过 api 的 fetch 封装，不会自动带令牌；
  // 多用户隔离后不带令牌会被当成 legacy 用户，别人的论文直接 404（阅读页空白）
  const token = auth.value?.token
  const httpHeaders = token ? { Authorization: `Bearer ${token}` } : {}

  try {
    return await pdfjsLib.getDocument({ url, httpHeaders }).promise
  } catch (error) {
    if (!import.meta.env.DEV) throw error

    usingSample.value = true
    try {
      return await pdfjsLib.getDocument({ url: FALLBACK_SAMPLE }).promise
    } catch {
      throw new Error('且本地样本缺失：请把任意 PDF 放到 frontend/public/sample.pdf 后刷新')
    }
  }
}

async function renderAllPages({ resetProgress = true } = {}) {
  if (!pdfDoc.value) return

  // 开启新代次，并把上一轮（可能是缩放触发的）任务全部取消
  const epoch = ++renderEpoch
  cancelRenderTasks()

  pdfLoading.value = true
  pdfErrorMessage.value = ''
  // 缩放重绘时不重置，避免整片画布闪白
  if (resetProgress) renderedPages.value = 0
  pageRenderedScale.clear()
  clearTextLayers()

  try {
    for (let pageNumber = 1; pageNumber <= pdfDoc.value.numPages; pageNumber++) {
      // A：被新的渲染接管时立刻退出，不和新任务抢主线程
      if (epoch !== renderEpoch) return

      const canvas = canvasEls.get(pageNumber)
      if (!canvas) {
        console.warn(`第 ${pageNumber} 页的 canvas 还没挂载，已跳过`)
        continue
      }

      const page = await pdfDoc.value.getPage(pageNumber)
      if (epoch !== renderEpoch) return

      const viewport = pageViewport(page)
      const context = canvas.getContext('2d')
      canvas.width = Math.floor(viewport.width)
      canvas.height = Math.floor(viewport.height)
      clearStaleLayout(canvas)

      const task = page.render({ canvas, canvasContext: context, viewport })
      renderTasks.push(task)
      await task.promise
      if (epoch !== renderEpoch) return

      markPageRendered(pageNumber)
      renderedPages.value = pageNumber
    }

    // 文字层只给当前页补，其余页等滚过去再补
    ensureTextLayer(currentPage.value, epoch)
  } catch (error) {
    if (epoch !== renderEpoch) return
    const friendly = formatPdfError(error)
    if (friendly) pdfErrorMessage.value = friendly
  } finally {
    // A：只在仍是当前代次时收尾，避免把新任务的 loading 关掉
    if (epoch === renderEpoch) pdfLoading.value = false
  }
}

async function loadDocument() {
  // 切换文档时作废一切在跑的渲染任务
  renderEpoch += 1
  cancelRenderTasks()
  clearTimeout(zoomDebounceTimer)
  clearTimeout(lazyRenderTimer)
  pendingZoomDelta = 0

  pdfLoading.value = true
  pdfErrorMessage.value = ''
  usingSample.value = false
  pageCount.value = 0
  renderedPages.value = 0
  pageRenderedScale.clear()
  bitmapScale.clear()
  clearTextLayers()
  currentPage.value = 1
  pageInput.value = 1
  clearCitationHighlight()
  clearAnnotationPulse()
  bookmarkOpen.value = false
  annotationComposerVisible.value = false
  draftAnnotation.value = null

  pageGeometry.clear()
  const epoch = renderEpoch
  try {
    const [doc, pages] = await Promise.all([
      openDocument(),
      getPaperPages(paperId).catch(() => []),
    ])
    if (epoch !== renderEpoch) {
      doc.destroy()
      return
    }
    if (!usingSample.value && Array.isArray(pages)) {
      for (const item of pages) {
        if ([0, 90, 180, 270].includes(item?.pageRotate) &&
            item.pageWidth > 0 && item.pageHeight > 0) {
          pageGeometry.set(item.page, item)
        }
      }
    }
    pdfDoc.value = doc
    pageCount.value = pdfDoc.value.numPages
    bookmarkStore.load().catch(() => {})
    annotationStore.load().catch(() => {})
    await nextTick()
    const saved = usingSample.value ? null : position.load().catch(() => null)
    await renderAllPages()
    const anchor = await saved
    if (doc !== pdfDoc.value) return
    await nextTick()
    const container = scrollContainer.value
    if (!container) return
    // 首次打开时横向居中，纵向仍恢复阅读进度。加载期间已滚动则保留用户位置。
    if (!container.scrollTop && !container.scrollLeft) {
      const centerLeft = Math.max(0, (container.scrollWidth - container.clientWidth) / 2)
      if (anchor) restoreAnchor(container, anchor, centerLeft)
      else container.scrollLeft = centerLeft
    }
    if (!position.pinnedBox()) updateCurrentPage()
    scheduleVisibleRender()
  } catch (error) {
    const friendly = formatPdfError(error)
    pdfErrorMessage.value = friendly || '无法打开这份 PDF，请稍后重试'
    pdfLoading.value = false
  }
}

// ===== #6 翻页 / 缩放 =====

// 元素相对滚动容器顶部的位置（不依赖 offsetParent，兼容横向滚动） 
function pageOffsetTop(el, container) {
  return el.getBoundingClientRect().top - container.getBoundingClientRect().top + container.scrollTop
}

// 无坐标页沿用原来的 30% 锚点。只对实际可见的页面计算段落交集。
function updateCurrentPage() {
  const container = scrollContainer.value
  const total = pageCount.value
  if (disposed || !container || !total || pdfLoading.value || zooming.value) return

  const anchorY = container.scrollTop + Math.min(container.clientHeight * 0.3, 240)
  let page = 1
  const visible = []

  for (let n = 1; n <= total; n++) {
    const el = pageEls.get(n)
    if (!el) continue
    const top = pageOffsetTop(el, container)
    if (top >= container.scrollTop + container.clientHeight) break
    if (top <= anchorY) page = n
    if (top + el.offsetHeight > container.scrollTop) visible.push(n)
  }

  // 长文档一进入视口就补齐元数据，不等滚动停止后才发请求。
  const epoch = renderEpoch
  for (const n of visible) {
    position.fetchPage(n)?.then(loaded => {
      if (loaded && epoch === renderEpoch) updateCurrentPage()
    })
  }
  const box = position.update(visible)
  currentPage.value = box?.page ?? position.pinnedBox()?.page ?? page
}

function handleScroll() {
  if (scrollRafId) return
  scrollRafId = requestAnimationFrame(() => {
    scrollRafId = 0
    updateCurrentPage()
    scheduleVisibleRender()
  })
}

// 滚动停止后再补画，避免滚动过程中每帧都触发重绘
function scheduleVisibleRender() {
  clearTimeout(lazyRenderTimer)
  lazyRenderTimer = setTimeout(renderVisiblePages, 120)
}

async function renderVisiblePages() {
  if (!pdfDoc.value || pdfLoading.value || zooming.value || !pageCount.value) return

  const epoch = renderEpoch
  // 当前页 ±1，滚动时能提前看到相邻页
  const targets = [currentPage.value - 1, currentPage.value, currentPage.value + 1]

  for (const pageNumber of targets) {
    if (epoch !== renderEpoch) return
    if (pageNumber < 1 || pageNumber > pageCount.value) continue
    if (isPageStale(pageNumber)) {
      await renderPage(pageNumber, epoch)
    }
    await ensureTextLayer(pageNumber, epoch)
  }
}

// 滚动到指定页，页码会被夹到 1..pageCount
function goToPage(target, smooth = true) {
  const container = scrollContainer.value
  const total = pageCount.value
  if (!container || !total) return

  const page = Math.min(total, Math.max(1, Math.floor(Number(target)) || 1))
  const el = pageEls.get(page)
  if (!el) return

  currentPage.value = page
  pageInput.value = page
  container.scrollTo({
    top: Math.max(0, pageOffsetTop(el, container) - 4),
    behavior: smooth ? 'smooth' : 'auto',
  })
}

// 页码输入框：回车、失焦时跳转，非法值回退 
function commitPageInput() {
  editingPage.value = false
  const target = Number(pageInput.value)
  if (!Number.isFinite(target)) {
    pageInput.value = currentPage.value
    return
  }
  goToPage(target)
}

// ===== #8 引用页码跳页 =====

const flashPageNumber = ref(0)
let flashTimer = 0

// ===== #41 引用 bbox 高亮层 =====
const citationHighlight = ref(null)
let citationHighlightTimer = 0
let citationHighlightSeq = 0

/** 页码是否有效（1..pageCount），防止后端脏数据导致跳转异常 */
function isValidPage(page) {
  const n = Number(page)
  return Number.isFinite(n) && n >= 1 && n <= pageCount.value
}

// #179 多文献引用：cite.paperId 有值且不等于当前篇 → 跨篇，不支持跳转（不新增跨篇跳转）
function isCitationCrossPaper(cite) {
  if (!cite || cite.paperId == null) return false
  return String(cite.paperId) !== String(paperId)
}

// 引用页码按钮的 tooltip：跨篇提示不支持跳转，其余保持原「跳转到第 N 页」
function citeSourceTip(cite) {
  if (isCitationCrossPaper(cite)) {
    return `来自《${cite.paperTitle || '其他文献'}》，暂不支持跨篇跳转`
  }
  return `跳转到第 ${cite.page} 页`
}

/**
 * 把 citation 的归一化 bbox 转成相对页面的 CSS 百分比。
 * 无效 / 四字段为 null / 面积过小 → 返回 null，调用方退回“只跳页不画框”。
 */
function citationBoxStyle(cite) {
  if (!cite) return null

  const raw = [cite.bboxX0, cite.bboxY0, cite.bboxX1, cite.bboxY1]
  if (raw.some((v) => v === null || v === undefined || v === '')) return null

  const values = raw.map(Number)
  if (!values.every(Number.isFinite)) return null

  const left = Math.max(0, Math.min(1, Math.min(values[0], values[2])))
  const top = Math.max(0, Math.min(1, Math.min(values[1], values[3])))
  const right = Math.max(0, Math.min(1, Math.max(values[0], values[2])))
  const bottom = Math.max(0, Math.min(1, Math.max(values[1], values[3])))

  if (right - left < 0.002 || bottom - top < 0.002) return null

  return {
    left: `${left * 100}%`,
    top: `${top * 100}%`,
    width: `${(right - left) * 100}%`,
    height: `${(bottom - top) * 100}%`,
  }
}

// 旋转后的双栏可能沿 X 或 Y 分隔。仅在原框跨中线且原文唯一命中时收窄，
// 不对已经归一化的可视坐标再次旋转，也不按中线硬裁剪。
function alignRotatedCitation(pageNumber) {
  const highlight = citationHighlight.value
  if (highlight?.page !== pageNumber || pageTextLayerScale.get(pageNumber) !== scale.value) return
  if (highlight.boxes.length > 1) return
  const layer = textLayerEls.get(pageNumber)
  if (!layer || !['90', '270'].includes(layer.dataset.mainRotation)) return

  const cite = highlight.cite
  const crossesX = cite.bboxX0 < 0.5 && cite.bboxX1 > 0.5
  const crossesY = cite.bboxY0 < 0.5 && cite.bboxY1 > 0.5
  const snippet = cite.snippet?.replace(/\s/g, '')
  if ((!crossesX && !crossesY) || !snippet) return

  const spans = Array.from(layer.querySelectorAll('span:not(.markedContent)'))
  const lines = spans.map(span => span.textContent.replace(/\s/g, ''))
  const text = lines.join('')
  let start = text.indexOf(snippet)
  if (start < 0) return
  if (start !== text.lastIndexOf(snippet)) {
    // 两栏有相同句子时，保留原文换行信息再匹配一次。
    const wrapped = spans.map((span, i) =>
      lines[i] + (span.nextElementSibling?.tagName === 'BR' ? '\n' : '')
    ).join('')
    const original = cite.snippet.trim().split(/\r?\n/).map(line => line.replace(/\s/g, '')).join('\n')
    const index = wrapped.indexOf(original)
    if (index < 0 || index !== wrapped.lastIndexOf(original)) return
    start = wrapped.slice(0, index).replace(/\n/g, '').length
  }

  const page = layer.getBoundingClientRect()
  if (!page.width || !page.height) return
  const bounds = { bboxX0: 1, bboxY0: 1, bboxX1: 0, bboxY1: 0 }
  let offset = 0
  for (const [i, line] of lines.entries()) {
    if (offset >= start + snippet.length) break
    offset += line.length
    if (!line || offset <= start) continue
    const rect = spans[i].getBoundingClientRect()
    bounds.bboxX0 = Math.min(bounds.bboxX0, (rect.left - page.left) / page.width)
    bounds.bboxY0 = Math.min(bounds.bboxY0, (rect.top - page.top) / page.height)
    bounds.bboxX1 = Math.max(bounds.bboxX1, (rect.right - page.left) / page.width)
    bounds.bboxY1 = Math.max(bounds.bboxY1, (rect.bottom - page.top) / page.height)
  }
  const withinColumn = (crossesX && (bounds.bboxX1 <= 0.5 || bounds.bboxX0 >= 0.5)) ||
    (crossesY && (bounds.bboxY1 <= 0.5 || bounds.bboxY0 >= 0.5))
  if (withinColumn) highlight.boxes[0].style = citationBoxStyle(bounds) ?? highlight.boxes[0].style
}

function clearCitationHighlight() {
  clearTimeout(citationHighlightTimer)
  citationHighlightTimer = 0
  citationHighlight.value = null
}

/** bboxMode=null 时的降级：只闪一下目标页，不画框 */
function flashPage(page) {
  flashPageNumber.value = page
  clearTimeout(flashTimer)
  flashTimer = setTimeout(() => {
    flashPageNumber.value = 0
  }, 1200)
}

/** 点击引用：先画框（保证一定有反馈），再滚动到块位置；目标页没画就异步补画 */
function jumpToCitation(cite) {
  if (!cite || !isValidPage(cite.page)) return
  if (immersive.value || window.innerWidth <= 860) qaOpen.value = false

  if (!returnAnchor.value) returnAnchor.value = captureAnchor(scrollContainer.value)
  const boxes = (cite.spans ?? [])
    .map(span => ({ ...span, style: citationBoxStyle(span) }))
    .filter(span => isValidPage(span.page) && span.style)
  const style = citationBoxStyle(cite)
  if (!boxes.length && style) boxes.push({ ...cite, page: Number(cite.page), style })
  const first = boxes[0]
  const target = Number(first?.page ?? cite.page)

  // 1) 先落框：不依赖任何异步渲染，点击必有反馈
  clearCitationHighlight()
  if (first) {
    citationHighlight.value = {
      page: target,
      cite,
      boxes,
      key: ++citationHighlightSeq,
    }
    alignRotatedCitation(target)
    citationHighlightTimer = setTimeout(() => {
      citationHighlight.value = null
    }, 2800)
  }

  if (!first) {
    goToPage(target)
    // 后端没给坐标：契约要求只跳页 + 闪一下
    flashPage(target)
    return
  }
  restoreAnchor(scrollContainer.value, first)

  // 3) 目标页可能还没画/处于待重绘：异步补画，不阻塞已画出的框
  if (!pdfLoading.value && !zooming.value) {
    const epoch = renderEpoch
    const ready = isPageStale(target) ? renderPage(target, epoch) : Promise.resolve()
    ready.then(() => ensureTextLayer(target, epoch)).catch(() => {
      // 补画失败不影响已显示的高亮框
    })
  }
}

// 优先保留当前段落和栏位；旧文献没有坐标时使用页内偏移。
function captureAnchor(container, useBlock = true) {
  if (!container) return null
  if (useBlock && position.current.value) return position.current.value
  const el = pageEls.get(currentPage.value)
  if (!el) return null

  const top = pageOffsetTop(el, container)
  const height = el.offsetHeight || 1
  return {
    page: currentPage.value,
    left: container.scrollLeft,
    ratio: Math.min(1, Math.max(0, (container.scrollTop - top) / height)),
  }
}

function restoreAnchor(container, anchor, left) {
  if (!container || !anchor) return
  currentPage.value = anchor.page
  if (anchor.bboxY0 != null) {
    position.scrollToBox(anchor, left)
    scheduleVisibleRender()
    return
  }
  const el = pageEls.get(anchor.page)
  if (!el) return
  container.scrollTop = Math.max(0, pageOffsetTop(el, container) + anchor.ratio * (el.offsetHeight || 1))
  container.scrollLeft = left ?? anchor.left
}

function returnToReading() {
  clearCitationHighlight()
  restoreAnchor(scrollContainer.value, returnAnchor.value)
  returnAnchor.value = null
}

// 连续点击合并成一次缩放，避免每点一下就全量重绘
function changeZoom(delta) {
  if (pdfLoading.value || !pdfDoc.value) return

  pendingZoomDelta = Math.round((pendingZoomDelta + delta) * 100) / 100
  clearTimeout(zoomDebounceTimer)
  zoomDebounceTimer = setTimeout(flushZoom, 180)
}

// 按当前页旋转后的宽度计算。混排文档中更宽的其他页面仍可横向滚动。
function fitWidth(maxWidth = Infinity, preserveOffset = false) {
  const canvas = canvasEls.get(currentPage.value)
  const width = Math.min(stageInner.value?.clientWidth ?? 0, maxWidth)
  const renderedScale = bitmapScale.get(currentPage.value)
  if (!canvas?.width || !width || !renderedScale || zooming.value || pdfLoading.value) return
  clearTimeout(zoomDebounceTimer)
  const target = Math.floor((width - 2 * canvas.clientLeft) * renderedScale * 100 / canvas.width) / 100
  pendingZoomDelta = target - scale.value
  return flushZoom(true, preserveOffset)
}

// 退出时只还原布局与倍率，阅读位置沿用沉浸期间最后读到的段落。
watch(immersive, async active => {
  clearTimeout(resizeTimer)
  clearTimeout(hideTimer)
  toolbarIdle.value = false
  clearTimeout(zoomDebounceTimer)
  pendingZoomDelta = 0
  if (active) {
    normalLayout = { rail: railMode.value, lastRail: lastRail.value, qa: qaOpen.value, scale: scale.value }
    lastRail.value = railMode.value === 'hidden' ? lastRail.value : railMode.value
    railMode.value = 'hidden'
    qaOpen.value = false
    wakeToolbar()
  } else {
    railMode.value = normalLayout.rail
    lastRail.value = normalLayout.lastRail
    qaOpen.value = normalLayout.qa
  }
  await nextTick()
  if (disposed || active !== immersive.value) return
  if (active) {
    await fitWidth(READING_WIDTH, true)
  } else {
    pendingZoomDelta = normalLayout.scale - scale.value
    await flushZoom(true, true)
  }
})

// 普通模式下侧栏改变可用宽度，保持原先视野的水平中心。
watch([railMode, qaOpen], async () => {
  const el = scrollContainer.value
  if (!el || immersive.value || pdfLoading.value) return
  const offset = el.scrollLeft - (el.scrollWidth - el.clientWidth) / 2
  await nextTick()
  if (!zooming.value) el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2 + offset
})

async function flushZoom(centerPage = false, preserveOffset = false) {
  const delta = pendingZoomDelta
  pendingZoomDelta = 0
  if (pdfLoading.value || !pdfDoc.value) return

  const next = Math.min(
    ZOOM_MAX,
    Math.max(centerPage ? 0.1 : ZOOM_MIN, Math.round((scale.value + delta) * 100) / 100)
  )
  const container = scrollContainer.value
  if (!container) return
  if (next === scale.value) {
    if (centerPage) container.scrollLeft = (container.scrollWidth - container.clientWidth) / 2
    return
  }
  // 切换模式时保留视口顶部，避免跳到屏幕下方最后一个可见段落。
  const anchor = preserveOffset ? captureAnchor(container, false) : position.pinnedBox() ?? captureAnchor(container)

  const epoch = ++renderEpoch
  cancelRenderTasks()

  zooming.value = true
  scale.value = next
  pageRenderedScale.clear()
  clearTextLayers()
  // 其余页先把显示尺寸撑到新比例，布局与滚动位置不跳，旧位图当临时预览
  applyStaleLayout(next)

  try {
    await renderPage(currentPage.value, epoch)
    await nextTick()
    restoreAnchor(container, anchor, centerPage ? (container.scrollWidth - container.clientWidth) / 2 : undefined)
    // 当前页文字层延后补
    ensureTextLayer(currentPage.value, epoch)
  } catch (error) {
    if (epoch === renderEpoch) {
      const friendly = formatPdfError(error)
      if (friendly) pdfErrorMessage.value = friendly
    }
  } finally {
    if (epoch === renderEpoch) {
      zooming.value = false
      updateCurrentPage()
      scheduleVisibleRender()
    }
  }
}

watch(currentPage, (page) => {
  if (!editingPage.value) pageInput.value = page
  // #156 翻页 / 滚出该页：结算上一页停留时长，并开始计当前页
  heartbeat.onPage(page, Number(route.params.paperId))
})

// P3: Q&A 侧栏
const paper = ref(null)
const pageLoading = ref(true)
const pageError = ref('')

const question = ref('')
const sending = ref(false)
const questionInput = ref(null)

const chatItems = ref([])

let nextId = 1

const canSend = computed(() => question.value.trim().length > 0 && !sending.value)

// #178 多文献选择：已选文献（同库，最多 5 篇）；为空时行为与原单篇一致
const MAX_PAPERS = 5
const selectedPapers = ref([])
const pickerOpen = ref(false)

const selectedPaperIds = computed(() => selectedPapers.value.map((p) => p.id))

function openPicker() {
  if (pickerOpen.value) return
  pickerOpen.value = true
}
function closePicker() {
  pickerOpen.value = false
}
function removeSelectedPaper(id) {
  selectedPapers.value = selectedPapers.value.filter((p) => String(p.id) !== String(id))
}
function clearSelectedPapers() {
  selectedPapers.value = []
}

// 输入框里 @ 触发多文献选择：仅在词边界（行首或空白后）识别，避免误伤邮箱等文本
function onQuestionKeydown(e) {
  if (e.isComposing) return
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    handleSend()
    return
  }
  if (e.key === '@') {
    const el = e.target
    const pos = typeof el.selectionStart === 'number' ? el.selectionStart : el.value.length
    const before = el.value.slice(0, pos)
    const atBoundary = pos === 0 || /\s$/.test(before)
    if (atBoundary) {
      e.preventDefault()
      openPicker()
    }
  }
}

function scrollToBottom() {
  nextTick(() => {
    const el = document.querySelector('.qa-messages')
    if (el) el.scrollTop = el.scrollHeight
  })
}

async function loadPaper() {
  pageLoading.value = true
  pageError.value = ''
  try {
    paper.value = await getPaper(paperId)
  } catch (error) {
    // 后端未就绪时不阻塞页面，仅记录错误并继续
    pageError.value = error.message || '文献加载失败'
    paper.value = null
  } finally {
    pageLoading.value = false
  }
}

async function handleSend() {
  const q = question.value.trim()
  if (!q || sending.value) return

  const qId = nextId++
  const aId = nextId++

  chatItems.value.push({ id: qId, type: 'question', text: q })
  chatItems.value.push({
    id: aId,
    type: 'answer',
    text: '',
    citations: [],
    status: 'loading',
    errorMessage: '',
    questionText: q,
  })

  question.value = ''
  sending.value = true
  scrollToBottom()

  try {
    const aiConfig = isConfigured() ? settings.value : null
    const data = await askQuestion(paperId, q, aiConfig, selectedPaperIds.value)
    const idx = chatItems.value.findIndex((item) => item.id === aId)
    if (idx !== -1) {
      chatItems.value[idx] = {
        ...chatItems.value[idx],
        text: data.answer,
        citations: data.citations || [],
        status: 'done',
      }
    }
  } catch (error) {
    const idx = chatItems.value.findIndex((item) => item.id === aId)
    if (idx !== -1) {
      chatItems.value[idx] = {
        ...chatItems.value[idx],
        status: 'error',
        errorMessage: error.message || '问答请求失败',
      }
    }
  } finally {
    sending.value = false
    scrollToBottom()
  }
}

async function handleRetry(questionText) {
  if (sending.value) return

  const aId = nextId++

  chatItems.value.push({
    id: aId,
    type: 'answer',
    text: '',
    citations: [],
    status: 'loading',
    errorMessage: '',
    questionText,
  })

  sending.value = true
  scrollToBottom()

  try {
    const aiConfig = isConfigured() ? settings.value : null
    const data = await askQuestion(paperId, questionText, aiConfig)
    const idx = chatItems.value.findIndex((item) => item.id === aId)
    if (idx !== -1) {
      chatItems.value[idx] = {
        ...chatItems.value[idx],
        text: data.answer,
        citations: data.citations || [],
        status: 'done',
      }
    }
  } catch (error) {
    const idx = chatItems.value.findIndex((item) => item.id === aId)
    if (idx !== -1) {
      chatItems.value[idx] = {
        ...chatItems.value[idx],
        status: 'error',
        errorMessage: error.message || '问答请求失败',
      }
    }
  } finally {
    sending.value = false
    scrollToBottom()
  }
}

// ===== #42 划词翻译 / 术语解释 =====
const MAX_CONTEXT = 600

const selectedText = ref('')
const selectionRange = ref(null)
const explainBubbleVisible = ref(false)
const explainBubbleStyle = ref({ top: '0px', left: '0px' })
const canExplainSelection = computed(() => !isLowQualitySelection(selectedText.value))
const explainPanelVisible = ref(false)
const explainPanelStyle = ref({ top: '0px', left: '0px' })
const explainLoading = ref(false)
const explainMode = ref('translate')
const explainResult = ref(null)
const explainError = ref('')
const explainTruncated = ref(false)
const explainCopied = ref(false)

function getSelectionContext() {
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0 || !selectedText.value) return null

  const range = sel.getRangeAt(0)
  const container = range.commonAncestorContainer
  const textLayerEl = container.nodeType === 1 ? container.closest('.text-layer') : container.parentElement?.closest('.text-layer')
  if (!textLayerEl) return null

  const fullText = textLayerEl.textContent || ''
  const selText = selectedText.value
  const idx = fullText.indexOf(selText)
  if (idx === -1) return null

  const half = Math.floor(MAX_CONTEXT / 2)
  const start = Math.max(0, idx - half)
  const end = Math.min(fullText.length, idx + selText.length + half)
  return fullText.slice(start, end)
}

// 契约 1.3.0 x-conventions.explain_guard：空 / 长度 < 2 / 全是数字（含数字与标点）→ 不弹浮层、不发请求
function isLowQualitySelection(text) {
  const t = (text || '').trim()
  if (!t) return true
  if (t.length < 2) return true
  return !/\p{L}/u.test(t)
}

function handleSelection() {
  if (explainLoading.value || annotationComposerVisible.value) return

  const sel = window.getSelection()
  const text = sel?.toString().trim() || ''

  if (!text) {
    explainBubbleVisible.value = false
    pendingSelectionMeta.value = null
    return
  }

  // 只在 PDF 区域内的选区显示气泡
  const anchorNode = sel.anchorNode
  if (!anchorNode) return
  const el = anchorNode.nodeType === 1 ? anchorNode : anchorNode.parentElement
  const textLayer = el?.closest('.text-layer')
  if (!textLayer) return

  const pageEl = textLayer.closest('.page')
  const pageNum = Number(pageEl?.dataset?.page) || currentPage.value
  const range = sel.getRangeAt(0).cloneRange()
  const rect = range.getBoundingClientRect()
  const scrollRect = scrollContainer.value?.getBoundingClientRect()
  if (!scrollRect || (rect.width === 0 && rect.height === 0)) return

  const canvas = canvasEls.get(pageNum)
  const { rects, bbox } = canvas
    ? normalizeSelectionRects(
        range.getClientRects(),
        canvas.getBoundingClientRect(),
        canvas.clientLeft,
        canvas.clientTop,
        canvas.clientWidth,
        canvas.clientHeight
      )
    : { rects: [], bbox: null }

  selectedText.value = text
  selectionRange.value = range
  pendingSelectionMeta.value = {
    page: pageNum,
    quote: text,
    rects,
    bbox,
    anchorRect: rect,
  }

  // 计算气泡位置（选区上方居中，防溢出）
  const centerX = rect.left - scrollRect.left + scrollContainer.value.scrollLeft + rect.width / 2
  const clampedLeft = Math.min(
    Math.max(96, centerX),
    Math.max(96, scrollContainer.value.scrollWidth - 96)
  )
  const rawTop = rect.top - scrollRect.top + scrollContainer.value.scrollTop - 42

  explainBubbleStyle.value = {
    top: `${Math.max(8, rawTop)}px`,
    left: `${clampedLeft}px`,
  }
  explainBubbleVisible.value = true
}

async function runExplain(mode) {
  if (isLowQualitySelection(selectedText.value)) {
    explainPanelVisible.value = false
    return
  }
  explainMode.value = mode
  explainLoading.value = true
  explainError.value = ''
  explainResult.value = null
  explainTruncated.value = false
  explainBubbleVisible.value = false

  // 浮层位置：选区下方
  if (selectionRange.value) {
    const rect = selectionRange.value.getBoundingClientRect()
    const scrollRect = scrollContainer.value?.getBoundingClientRect()
    if (scrollRect) {
      explainPanelStyle.value = {
        top: `${rect.bottom - scrollRect.top + scrollContainer.value.scrollTop + 8}px`,
        left: `${Math.max(8, rect.left - scrollRect.left + scrollContainer.value.scrollLeft)}px`,
      }
    }
  }
  explainPanelVisible.value = true

  try {
    const aiConfig = isConfigured() ? settings.value : null
    const context = getSelectionContext()
    const data = await explainText(selectedText.value, mode, {
      paperId: paperId || null,
      context,
      aiConfig,
    })
    explainResult.value = data
    explainTruncated.value = data?.truncated === true
  } catch (error) {
    explainError.value = error.message || '解释请求失败'
  } finally {
    explainLoading.value = false
  }
}

function retryExplain() {
  runExplain(explainMode.value)
}

function copyExplainResult() {
  if (!explainResult.value) return
  const content = explainMode.value === 'translate'
    ? explainResult.value.translation
    : explainResult.value.explanation
  if (!content) return
  navigator.clipboard?.writeText(content).then(() => {
    explainCopied.value = true
    setTimeout(() => {
      explainCopied.value = false
    }, 1500)
  })
}

function closeExplainPanel() {
  explainPanelVisible.value = false
  explainResult.value = null
  explainError.value = ''
  explainLoading.value = false
  explainTruncated.value = false
  explainCopied.value = false
  window.getSelection()?.removeAllRanges()
  selectedText.value = ''
}

function handleDocumentMouseUp(e) {
  // 点击浮层/气泡/批注编辑框/书签面板内不处理
  if (
    e.target.closest('.explain-bubble') ||
    e.target.closest('.explain-panel') ||
    e.target.closest('.annotation-composer') ||
    e.target.closest('.bookmark-popover')
  ) {
    return
  }
  nextTick(() => handleSelection())
}

// #156 页面隐藏：结算当前页并重置计时起点（隐藏期不计入停留）
function handleVisibilityChange() {
  if (document.visibilityState === 'hidden') {
    heartbeat.onHide()
  }
}

onMounted(async () => {
  window.addEventListener('resize', resizeImmersive)
  document.addEventListener('fullscreenchange', syncFullscreen)
  document.addEventListener('keydown', exitWindowMode)
  await loadPaper()
  if (disposed) return
  await loadDocument()
  if (disposed) return
  document.addEventListener('mouseup', handleDocumentMouseUp)
  document.addEventListener('visibilitychange', handleVisibilityChange)
  // #156 文档就绪后开始计当前页停留（watch 非 immediate，初始页需手动启动）
  heartbeat.onPage(currentPage.value, Number(route.params.paperId))
  if (route.query.focus === 'qa') {
    nextTick(() => {
      questionInput.value?.focus()
    })
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeImmersive)
  clearTimeout(resizeTimer)
  clearTimeout(hideTimer)
  document.removeEventListener('fullscreenchange', syncFullscreen)
  document.removeEventListener('keydown', exitWindowMode)
  disposed = true
  renderEpoch++
  document.removeEventListener('mouseup', handleDocumentMouseUp)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  // #156 离开阅读页：结算最后一页
  heartbeat.onUnmount()
  if (scrollRafId) {
    cancelAnimationFrame(scrollRafId)
    scrollRafId = 0
  }
  clearTimeout(flashTimer)
  clearTimeout(zoomDebounceTimer)
  clearTimeout(lazyRenderTimer)
  pendingZoomDelta = 0
  clearCitationHighlight()
  clearAnnotationPulse()
  renderTasks.forEach((task) => {
    try {
      task.cancel()
    } catch {
      // 渲染任务可能已自行结束，忽略取消异常
    }
  })
  renderTasks = []
  textLayerTasks.forEach((t) => {
    try {
      t.cancel?.()
    } catch {
      // 忽略
    }
  })
  textLayerTasks.clear()
  if (typeof pdfDoc.value?.destroy === 'function') {
    pdfDoc.value.destroy()
  }
  pdfDoc.value = null
  canvasEls.clear()
  textLayerEls.clear()
})
</script>

<template>
  <div class="reader-page" :class="{ 'window-mode': expandInWindow }">
    <div class="container reader-container">
      <div ref="readerFrame" class="reader-frame" :class="{ immersive }"
        @pointermove="wakeToolbar" @pointerdown="wakeToolbar" @keydown="wakeToolbar">
        <!-- 顶部工具条 -->
        <div class="reader-chrome" :class="{ idle: toolbarIdle }" role="group" aria-label="PDF 阅读工具">
          <div class="doc-info">
            <button class="tool" type="button" title="页面导航" aria-label="页面导航"
              :aria-expanded="railMode !== 'hidden'" :disabled="!pageCount" @click="toggleRail">
              <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M6 8v1m0 3v1"/></svg>
            </button>
            <RouterLink v-if="!immersive" class="tool back-library" to="/library" title="返回文献库" aria-label="返回文献库">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12H4m7-7-7 7 7 7"/></svg>
            </RouterLink>
            <span v-if="!immersive" class="chrome-title" :title="paper?.title">{{ paper?.title || '未命名文献' }}</span>
          </div>

          <div v-if="pageCount" class="chrome-tools">
            <button class="tool" type="button" title="上一页" aria-label="上一页"
              :disabled="!canPrev" @click="goToPage(currentPage - 1)">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 6-6 6 6 6"/></svg>
            </button>
            <input v-model.number="pageInput" class="page-pill" type="number" min="1" :max="pageCount"
              inputmode="numeric" title="输入页码后按回车跳转" aria-label="跳转页码"
              @focus="editingPage = true; $event.target.select()" @blur="commitPageInput"
              @keydown.enter.prevent="commitPageInput" />
            <span class="page-total">/ {{ pageCount }}</span>
            <button class="tool" type="button" title="下一页" aria-label="下一页"
              :disabled="!canNext" @click="goToPage(currentPage + 1)">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>
            </button>
            <span class="chrome-divider"></span>
            <button class="tool" type="button" title="缩小" aria-label="缩小"
              :disabled="!canZoomOut" @click="changeZoom(-ZOOM_STEP)">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/></svg>
            </button>
            <label class="zoom-field">
              <select class="zoom-txt" aria-label="缩放比例" :value="scale"
                :disabled="pdfLoading || zooming" @change="changeZoom(Number($event.target.value) - scale); $event.target.blur()">
                <option v-for="level in zoomLevels" :key="level" :value="level">{{ Math.round(level * 100) }}%</option>
              </select>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
            </label>
            <button class="tool" type="button" title="放大" aria-label="放大"
              :disabled="!canZoomIn" @click="changeZoom(ZOOM_STEP)">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M12 5v14"/></svg>
            </button>
          </div>

          <div class="chrome-actions">
            <button v-if="returnAnchor" type="button" class="reading-return" @click="returnToReading">返回原段</button>
            <button class="tool fit-width" type="button" title="适应当前页宽度" aria-label="适应宽度"
              :disabled="pdfLoading || zooming || !pageCount" @click="fitWidth()">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 4v16M22 4v16M5 12h14m-10-4-4 4 4 4m6-8 4 4-4 4"/></svg>
              <span>适应宽度</span>
            </button>
            <span class="chrome-divider"></span>
            <BookmarkPopover
              v-model:open="bookmarkOpen"
              :bookmarks="bookmarks"
              :current-page="currentPage"
              :disabled="!pageCount || pdfLoading"
              :saving="bookmarkSaving"
              :immersive="immersive"
              @add="handleAddBookmark"
              @update="handleUpdateBookmark"
              @delete="handleDeleteBookmark"
              @jump="jumpToBookmark"
            />
            <div ref="timerSlot" v-show="immersive"></div>
            <button class="tool ai-toggle" type="button" :aria-expanded="qaOpen"
              :title="qaOpen ? '收起问答与批注栏' : '展开问答与批注栏'" aria-label="AI 问答与批注" @click="toggleQa">
              <span>AI</span>
              <span v-if="annotations.length > 0 && !qaOpen" class="ai-ann-dot" :title="`${annotations.length} 条批注`"></span>
            </button>
            <button class="tool" type="button" :title="immersive ? '退出沉浸阅读 (Esc)' : '沉浸式阅读'"
              :disabled="!immersive && (pdfLoading || zooming || !pageCount)"
              :aria-label="immersive ? '退出全屏' : '沉浸式阅读'" @click="toggleFullscreen">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path v-if="immersive" d="M9 3v6H3m18 0h-6V3M3 15h6v6m6 0v-6h6"/>
                <path v-else d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/>
              </svg>
            </button>
          </div>
        </div>
        <div v-if="progress != null" class="reading-progress" role="progressbar" aria-label="阅读进度"
          :aria-valuenow="progress" :title="`阅读进度 ${progress}%`">
          <span :style="{ width: progress + '%' }"></span>
        </div>
        <div class="reader-body">
          <ReaderPages v-if="pageCount && railMode !== 'hidden'" :count="pageCount" :current="currentPage"
            :rendered="renderedPages" :canvases="canvasEls" :thumbnails="railMode === 'thumbnails'"
            :bookmarked-pages="bookmarksByPage"
            @toggle="railMode = railMode === 'numbers' ? 'thumbnails' : 'numbers'"
            @close="toggleRail" @jump="jumpFromRail" />

          <!-- 中：PDF 画面 -->
          <div ref="scrollContainer" class="page-stage" @scroll="handleScroll">
            <p v-if="usingSample" class="stage-hint">
              后端接口暂不可用，当前显示的是本地示例 PDF。
            </p>
            <p v-if="pageError && !pageLoading" class="stage-hint">
              文献元数据加载失败：{{ pageError }}
            </p>

            <div v-if="pdfErrorMessage" class="stage-state is-error" role="alert">
              <h2>打不开这份文献</h2>
              <p>{{ pdfErrorMessage }}</p>
              <button class="btn-retry" @click="loadDocument">重试</button>
            </div>

            <div v-else-if="pageLoading" class="stage-state">
              <p>正在加载文献信息…</p>
            </div>

            <div v-else ref="stageInner" class="stage-inner">
              <p v-if="pdfLoading" class="loading-tip" role="status">
                {{
                  zooming
                    ? '正在调整缩放…'
                    : pageCount
                      ? `正在渲染 ${renderedPages} / ${pageCount} 页…`
                      : '正在加载文档…'
                }}
              </p>

              <div class="page-list">
                <div
                  v-for="n in pageCount"
                  :key="n"
                  :ref="(el) => setPageEl(n, el)"
                  :data-page="n"
                  class="page"
                  :class="{ 'page-flash': n === flashPageNumber }"
                >
                  <canvas
                    :ref="(el) => setCanvasEl(n, el)"
                    class="pdf-canvas"
                    :class="{ 'is-rendered': n <= renderedPages }"
                  ></canvas>
                  <!-- 持久化批注高亮层 + 新建批注实时预览层（置于文字层下方、采用正片叠底保留原文清晰度） -->
                  <div
                    v-if="annotationsByPage.get(n)?.length || (draftAnnotation && draftAnnotation.page === n)"
                    class="annotation-highlight-layer"
                    aria-hidden="true"
                  >
                    <template v-for="ann in annotationsByPage.get(n) || []" :key="ann.id">
                      <div
                        v-for="(rect, ri) in getAnnotationRects(ann)"
                        :key="`${ann.id}-${ri}`"
                        class="annotation-highlight"
                        :style="annotationRectStyle(rect, ann.color)"
                      ></div>
                    </template>
                    <template v-if="draftAnnotation && draftAnnotation.page === n">
                      <div
                        v-for="(rect, di) in draftAnnotation.rects || []"
                        :key="`draft-${di}`"
                        class="annotation-highlight is-draft"
                        :style="annotationRectStyle(rect, draftAnnotationColor)"
                      ></div>
                    </template>
                  </div>
                  <div :ref="(el) => setTextLayerEl(n, el)" class="text-layer"></div>
                  <!-- 页角书签视觉标记 -->
                  <div v-if="bookmarksByPage.get(n)?.length" class="page-bookmark-tabs">
                    <button
                      v-for="bm in bookmarksByPage.get(n).slice(0, 3)"
                      :key="bm.id"
                      type="button"
                      class="page-bookmark-tab"
                      :style="{
                        color: getBookmarkStyle(bm.style).color,
                        background: getBookmarkStyle(bm.style).softBg,
                        borderColor: getBookmarkStyle(bm.style).color,
                      }"
                      :title="`书签：${bm.title}`"
                      :aria-label="`书签：${bm.title}`"
                      @click.stop="bookmarkOpen = true"
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path
                          :d="getBookmarkStyle(bm.style).path"
                          :fill="getBookmarkStyle(bm.style).strokeOnly ? 'none' : 'currentColor'"
                          stroke="currentColor"
                          stroke-width="1.8"
                          stroke-linecap="round"
                          stroke-linejoin="round"
                        />
                      </svg>
                    </button>
                  </div>
                  <!-- 批注跳转时的定位脉冲框 -->
                  <div
                    v-if="focusedAnnotation && focusedAnnotation.page === n"
                    :key="focusedAnnotation.key"
                    class="annotation-pulse-layer"
                    aria-hidden="true"
                  >
                    <div
                      v-for="(rect, fi) in focusedAnnotation.rects"
                      :key="fi"
                      class="annotation-pulse"
                      :style="annotationRectStyle(rect, focusedAnnotation.color)"
                    ></div>
                  </div>
                  <!-- #41 引用 bbox 高亮层：百分比定位，随缩放/旋转页自动对齐 -->
                  <div
                    v-if="citationHighlight?.boxes.some(box => box.page === n)"
                    :key="citationHighlight.key"
                    class="citation-highlight-layer"
                    aria-hidden="true"
                  >
                    <div
                      v-for="(box, i) in citationHighlight.boxes.filter(box => box.page === n)"
                      :key="i"
                      class="citation-highlight"
                      :class="{ 'is-block': box.bboxMode === 'block' }"
                      :style="box.style"
                    ></div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 划词操作气泡 -->
            <div
              v-if="explainBubbleVisible"
              class="explain-bubble"
              :style="explainBubbleStyle"
            >
              <template v-if="canExplainSelection">
                <button class="explain-bubble-btn" @click.stop="runExplain('translate')">翻译</button>
                <span class="explain-bubble-sep"></span>
                <button class="explain-bubble-btn" @click.stop="runExplain('term')">解释</button>
                <span class="explain-bubble-sep"></span>
              </template>
              <button class="explain-bubble-btn is-annotate" @click.stop="openAnnotationComposer">批注</button>
            </div>

            <!-- 新建批注编辑浮层 -->
            <AnnotationComposer
              :visible="annotationComposerVisible"
              :quote="draftAnnotation?.quote || ''"
              :page="draftAnnotation?.page || currentPage"
              v-model:color="draftAnnotationColor"
              :position="annotationComposerPos"
              :saving="annotationSaving"
              @submit="saveNewAnnotation"
              @cancel="cancelAnnotationComposer"
            />

            <!-- 解释结果浮层 -->
            <div
              v-if="explainPanelVisible"
              class="explain-panel"
              :style="explainPanelStyle"
              @click.stop
            >
              <div class="explain-panel-header">
                <span class="explain-mode-tag">
                  {{ explainMode === 'translate' ? '翻译' : '术语解释' }}
                </span>
                <button class="explain-close-btn" @click.stop="closeExplainPanel" aria-label="关闭">×</button>
              </div>

              <p v-if="explainTruncated" class="explain-truncated-hint">
                选中文本超过 1000 字，已截断处理
              </p>

              <div v-if="explainLoading" class="explain-loading">
                <span class="spinner"></span>
                <span>正在{{ explainMode === 'translate' ? '翻译' : '解释' }}…</span>
              </div>

              <div v-else-if="explainError" class="explain-error">
                <p class="explain-error-text">{{ explainError }}</p>
                <button class="btn-retry" @click.stop="retryExplain">重试</button>
              </div>

              <div v-else-if="explainResult" class="explain-result">
                <p v-if="explainMode === 'translate'" class="explain-content">
                  {{ explainResult.translation }}
                </p>
                <p v-else class="explain-content">
                  {{ explainResult.explanation }}
                </p>
                <div class="explain-actions">
                  <button class="explain-copy-btn" @click.stop="copyExplainResult">
                    {{ explainCopied ? '已复制' : '复制' }}
                  </button>
                </div>
              </div>
            </div>
          </div>

          <!-- 右：问答 / 批注切换栏 -->
          <aside v-show="qaOpen" class="qa-panel" aria-label="问答与批注侧栏">
            <div class="qa-top side-tabs-bar">
              <div class="side-tabs" role="tablist" aria-label="切换问答与批注">
                <button
                  type="button"
                  role="tab"
                  class="side-tab"
                  :class="{ 'is-active': sideTab === 'qa' }"
                  :aria-selected="sideTab === 'qa'"
                  @click="sideTab = 'qa'"
                >
                  <span class="side-tab-badge" aria-hidden="true">AI</span>
                  <span>问答</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  class="side-tab"
                  :class="{ 'is-active': sideTab === 'annotations' }"
                  :aria-selected="sideTab === 'annotations'"
                  @click="sideTab = 'annotations'"
                >
                  <svg class="side-tab-icon" viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
                  </svg>
                  <span>批注</span>
                  <span v-if="annotations.length > 0" class="side-tab-count">{{ annotations.length }}</span>
                </button>
              </div>
              <button type="button" class="close-qa" aria-label="收起侧栏" title="收起侧栏" @click="toggleQa">×</button>
            </div>

            <template v-if="sideTab === 'qa'">
              <div class="qa-legend" aria-label="引用框图例">
              <span class="cite-legend-item" title="bboxMode=precise：实线框，标出逐句精确范围">
                <i class="cite-legend-swatch is-precise" aria-hidden="true"></i>
                实线：精确引用
              </span>
              <span class="cite-legend-item" title="bboxMode=block：虚线框，标出整段范围">
                <i class="cite-legend-swatch is-block" aria-hidden="true"></i>
                虚线：整段范围
              </span>
              <span class="cite-legend-item" title="bboxMode=null：没有坐标，只跳到目标页并闪烁">
                <i class="cite-legend-swatch is-flash" aria-hidden="true"></i>
                闪烁：仅跳页
              </span>
            </div>

            <div v-if="chatItems.length > 0" class="qa-body qa-messages" role="log" aria-live="polite">
              <div
                v-for="item in chatItems"
                :key="item.id"
                class="qa-message"
                :class="`msg-${item.type}`"
              >
                <template v-if="item.type === 'question'">
                  <div class="bubble bubble-user">
                    <p>{{ item.text }}</p>
                  </div>
                </template>

                <template v-else-if="item.status === 'loading'">
                  <div class="bubble bubble-ai is-loading">
                    <span class="typing" aria-hidden="true"><i></i><i></i><i></i></span>
                    <span>正在思考中…</span>
                  </div>
                </template>

                <template v-else-if="item.status === 'error'">
                  <div class="bubble bubble-ai is-error">
                    <p class="error-text">请求失败</p>
                    <p class="error-detail">{{ item.errorMessage }}</p>
                    <button
                      class="btn-retry"
                      :disabled="sending"
                      @click="handleRetry(item.questionText)"
                    >
                      重试
                    </button>
                  </div>
                </template>

                <template v-else>
                  <div class="bubble bubble-ai">
                    <span class="ai-label">PAPERMIND AI</span>
                    <p class="answer-text">{{ item.text }}</p>

                    <div v-if="item.citations && item.citations.length > 0" class="citations">
                      <div
                        v-for="(cite, ci) in item.citations"
                        :key="ci"
                        class="cite"
                      >
                        <div v-if="cite.paperTitle" class="cite-source" :title="cite.paperTitle">
                          <span class="cite-source-dot" aria-hidden="true"></span>
                          <span class="cite-source-name">{{ cite.paperTitle }}</span>
                        </div>
                        <button
                          type="button"
                          class="cite-page"
                          :class="{ 'is-cross': isCitationCrossPaper(cite) }"
                          :disabled="!pageCount || pdfLoading || !isValidPage(cite.page) || isCitationCrossPaper(cite)"
                          :title="citeSourceTip(cite)"
                          @click="jumpToCitation(cite)"
                        >
                          第 {{ cite.page }} 页
                        </button>
                        <p class="cite-snippet">{{ cite.snippet }}</p>
                      </div>
                    </div>
                  </div>
                </template>
              </div>
            </div>

            <div v-else class="qa-empty">
              <p class="qa-empty-title">直接问这篇论文</p>
              <p class="qa-empty-sub">答案会带上页码，点一下就能跳回原文。</p>
            </div>

            <div v-if="!isConfigured()" class="qa-notice">
              尚未配置 API Key，
              <RouterLink to="/settings">前往设置</RouterLink>
            </div>

            <QaPaperPicker
              :selected="selectedPapers"
              :open="pickerOpen"
              :current-paper-id="paperId"
              :max="MAX_PAPERS"
              @update:selected="selectedPapers = $event"
              @close="pickerOpen = false"
            />

            <div v-if="selectedPapers.length > 0" class="qa-selected">
              <span class="qa-selected-label">已选 {{ selectedPapers.length }}/{{ MAX_PAPERS }}</span>
              <div class="qa-selected-tags">
                <span
                  v-for="p in selectedPapers"
                  :key="p.id"
                  class="qa-sel-tag"
                  :title="p.title"
                >
                  <span class="qa-sel-tag-name">{{ p.title }}</span>
                  <button
                    class="qa-sel-tag-x"
                    type="button"
                    aria-label="移除"
                    @click="removeSelectedPaper(p.id)"
                  >×</button>
                </span>
                <button class="qa-sel-clear" type="button" @click="clearSelectedPapers">清空</button>
              </div>
            </div>

            <div class="qa-form">
              <button
                class="qa-at"
                type="button"
                :class="{ 'is-on': pickerOpen }"
                :disabled="sending"
                title="选择参考文献（同一知识库内最多 5 篇）"
                @click="pickerOpen = !pickerOpen"
              >@</button>
              <textarea
                ref="questionInput"
                v-model="question"
                class="qa-textarea"
                rows="2"
                placeholder="继续追问…（输入 @ 可多选参考文献）"
                :disabled="sending"
                @keydown="onQuestionKeydown"
              ></textarea>
              <button class="qa-send" type="button" :disabled="!canSend" @click="handleSend">
                <span>{{ sending ? '发送中' : '发送' }}</span>
                <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path
                    d="M2.5 8h10M9 4.5 12.5 8 9 11.5"
                    stroke="currentColor"
                    stroke-width="1.4"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </div>
            </template>

            <AnnotationPanel
              v-else
              :annotations="annotations"
              :active-id="activeAnnotationId"
              :loading="annotationStore.loading.value"
              @jump="jumpToAnnotation"
              @update="handleUpdateAnnotation"
              @delete="handleDeleteAnnotation"
            />
          </aside>
        </div>

        <Teleport :to="timerSlot" :disabled="!immersive">
          <PomodoroTimer :compact="immersive" />
        </Teleport>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* ============================================================
   阅读器：深色机框 + 纸张页面 + 浅色问答栏
   结构：chrome 工具条 / 页号导轨 / 画面 / 问答
   ============================================================ */

.reader-page {
  /* 关键：把阅读器锁在导航下方，滚动只发生在中间的 page-stage；
     否则内容会把 body 撑高，scrollContainer.scrollTo 失效、问答栏被拉长 */
  position: fixed;
  top: var(--nav-h);
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  padding: 16px 0 18px;
}

.reader-container {
  display: flex;
  flex: 1;
  height: 100%;
  min-height: 0;
}

.reader-frame {
  position: relative;
  display: flex;
  flex: 1;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--line-2);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--shadow-2);
}

/* ---------------- 顶部工具条 ---------------- */
.reader-page.window-mode {
  top: 0;
  z-index: 60;
  padding: 0;
}

.window-mode .reader-container { width: 100%; }

.window-mode .reader-frame, .reader-frame:fullscreen {
  border: 0;
  border-radius: 0;
}

.reader-chrome {
  position: relative;
  z-index: 35;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  align-items: center;
  gap: 12px;
  flex: none;
  min-height: 50px;
  padding: 7px 14px;
  border-bottom: 1px solid var(--line);
  background: var(--surface);
  color: var(--ink-2);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.doc-info, .chrome-tools, .chrome-actions, .reader-chrome .tool {
  display: flex;
  align-items: center;
  gap: 6px;
}

.chrome-tools { gap: 3px; }
.chrome-actions { grid-column: 3; justify-content: flex-end; }

.reader-chrome svg {
  flex: none;
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
}


.chrome-title {
  overflow: hidden;
  font-weight: 500;
  color: var(--ink);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.reader-chrome .tool, .reading-return {
  justify-content: center;
  flex: none;
  min-width: 32px;
  height: 32px;
  border-radius: 6px;
  white-space: nowrap;
  transition: background var(--dur-1), color var(--dur-1);
}

.reading-return, .fit-width {
  padding: 0 7px;
  font-size: 12px;
}

.reading-return { color: var(--accent); }

.reader-chrome .tool:hover:not(:disabled), .reading-return:hover, .zoom-txt:hover {
  background: var(--paper-deep);
  color: var(--ink);
}

.reader-chrome :focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.reader-chrome :disabled { cursor: not-allowed; opacity: 0.4; }

.page-pill, .zoom-txt {
  height: 28px;
  border-radius: 5px;
  text-align: center;
  color: var(--ink);
  background: var(--surface);
}

.page-pill {
  width: 44px;
  padding: 0 2px;
  border: 1px solid var(--line);
  appearance: textfield;
}

.page-pill::-webkit-outer-spin-button,
.page-pill::-webkit-inner-spin-button {
  margin: 0;
  appearance: none;
}

.page-total { margin: 0 3px; white-space: nowrap; color: var(--ink-3); }

.zoom-field { position: relative; }
.zoom-txt {
  appearance: none;
  width: 72px;
  padding: 0 20px 0 5px;
  border: 0;
  cursor: pointer;
}

.zoom-field svg {
  position: absolute;
  right: 5px;
  top: 50%;
  width: 14px;
  height: 14px;
  transform: translateY(-50%);
  pointer-events: none;
}

.chrome-divider {
  width: 1px;
  height: 18px;
  margin: 0 5px;
  background: var(--line);
}

.reading-progress {
  position: relative;
  z-index: 6;
  flex: none;
  margin-top: -6px;
  height: 6px;
  display: flex;
  align-items: end;
}

.reading-progress span {
  height: 2px;
  background: var(--accent);
  transition: width var(--dur-2) var(--ease);
}

@media (max-width: 1024px) {
  .fit-width span, .chrome-actions .chrome-divider { display: none; }
  .reader-chrome { padding-inline: 8px; gap: 6px; }
  .chrome-actions { gap: 2px; }
}

@media (max-width: 740px) {
  .reader-chrome { grid-template-columns: minmax(0, 1fr) auto; }
  .chrome-actions { grid-column: 2; grid-row: 1; }
  .chrome-tools { grid-column: 1 / -1; grid-row: 2; justify-content: center; gap: 1px; }
  .chrome-tools .tool { min-width: 28px; }
  .chrome-tools .chrome-divider { margin-inline: 2px; }
}

/* 两侧栏按需显示，正文占据剩余空间。 */
.reader-body {
  position: relative;
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.page-stage { flex: 1; min-width: 0; isolation: isolate; }
.reader-frame:not(.immersive) .page-rail { --timer-space: 62px; }
.qa-panel { flex: none; width: 340px; }
.close-qa { flex: none; margin-left: auto; font-size: 20px; width: 28px; color: var(--ink-3); }
.close-qa:hover { color: var(--accent); }
.back-library { order: -1; }
.ai-toggle { position: relative; font-weight: 650; font-size: 12px; }
.ai-ann-dot {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
}
.tool[aria-expanded="true"] { color: var(--accent-2); background: var(--accent-soft); }

/* 画面 */
.page-stage {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  height: 100%;
  min-height: 0;
  padding: 22px 24px 30px;
  overflow: auto;
  overscroll-behavior: contain;
  background: radial-gradient(600px 300px at 50% -10%, #fbf6ea, var(--paper-deep) 72%);
}

.stage-inner {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 100%;
}

.stage-hint {
  margin-bottom: 12px;
  padding: 7px 12px;
  border: 1px solid var(--line);
  border-radius: 4px;
  background: var(--surface);
  color: var(--ink-3);
  font-size: 11.5px;
  line-height: 1.5;
}

.stage-state {
  margin: auto;
  padding: 24px;
  text-align: center;
  color: var(--ink-3);
}

.stage-state h2 {
  margin-bottom: 8px;
  color: var(--ink);
  font-family: var(--serif);
  font-size: 20px;
  font-weight: 500;
}

.stage-state p {
  margin-bottom: 14px;
  font-size: 12.5px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.stage-state.is-error h2,
.stage-state.is-error p {
  color: var(--danger);
}

.loading-tip {
  margin-bottom: 12px;
  color: var(--ink-3);
  font-size: 12px;
  text-align: center;
}

.page-list {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
  /* 宽页面从左侧开始滚动，保证缩放后左右两栏都可达。 */
  align-self: flex-start;
  width: max-content;
  min-width: 100%;
}

.page {
  position: relative;
  isolation: isolate;
  line-height: 0;
}

.pdf-canvas {
  display: block;
  max-width: none;
  height: auto;
  /* 保留 1px 边框：text-layer / 高亮层都按「让开 1px」定位，去掉会错位 */
  border: 1px solid var(--line);
  background: #fff;
  box-shadow: 0 18px 44px -18px rgb(0 0 0 / 60%);
  opacity: 0;
  transition: opacity 0.15s ease-out;
}

.pdf-canvas.is-rendered {
  opacity: 1;
}

/* text layer：覆盖在 canvas 上，文字透明可选 */
.text-layer {
  position: absolute;
  top: 1px;
  left: 1px;
  z-index: 5;
  overflow: hidden;
  line-height: 1;
  pointer-events: auto;
  --total-scale-factor: 1;
  --scale-round-x: 1px;
  --scale-round-y: 1px;
  transform-origin: top left;
}

/* 批注持久化高亮层：位于画布上方、文字层下方，正片叠底保持黑字锐利 */
.annotation-highlight-layer {
  position: absolute;
  top: 1px;
  left: 1px;
  z-index: 2;
  width: calc(100% - 2px);
  height: calc(100% - 2px);
  mix-blend-mode: multiply;
  pointer-events: none;
}

.annotation-highlight {
  position: absolute;
  border-radius: 2px;
  background: var(--hl-fill);
}

.annotation-highlight.is-draft {
  outline: 1px dashed var(--hl-border);
}

.annotation-pulse-layer {
  position: absolute;
  top: 1px;
  left: 1px;
  z-index: 16;
  width: calc(100% - 2px);
  height: calc(100% - 2px);
  pointer-events: none;
}

.annotation-pulse {
  position: absolute;
  box-sizing: border-box;
  border: 2px solid var(--hl-border);
  border-radius: 3px;
  box-shadow: 0 0 0 3px var(--hl-fill);
  animation: annotation-pulse-fade 2.5s ease-out forwards;
}

@keyframes annotation-pulse-fade {
  0%,
  75% {
    opacity: 1;
  }
  100% {
    opacity: 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .annotation-pulse {
    animation: none !important;
    opacity: 1 !important;
  }
}

/* 页角书签视觉标记 */
.page-bookmark-tabs {
  position: absolute;
  top: 10px;
  right: -4px;
  z-index: 12;
  display: flex;
  flex-direction: column;
  gap: 5px;
  pointer-events: none;
}

.page-bookmark-tab {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border: 1px solid;
  border-right-width: 3px;
  border-radius: 5px 2px 2px 5px;
  box-shadow: var(--shadow-1);
  pointer-events: auto;
  transition: transform var(--dur-1) var(--ease);
}

.page-bookmark-tab:hover {
  transform: translateX(-2px);
}

.page-bookmark-tab svg {
  width: 13px;
  height: 13px;
}

/* PDF.js 文字层内部仍以原始页为坐标系，旋转后与画布的左上角对齐。 */
.text-layer[data-main-rotation="90"] {
  transform: rotate(90deg) translateY(-100%);
}

.text-layer[data-main-rotation="180"] {
  transform: rotate(180deg) translate(-100%, -100%);
}

.text-layer[data-main-rotation="270"] {
  transform: rotate(270deg) translateX(-100%);
}

.text-layer :deep(span) {
  position: absolute;
  color: transparent !important;
  -webkit-text-fill-color: transparent !important;
  white-space: pre;
  cursor: text;
  transform-origin: 0% 0%;
  font-size: calc(var(--font-height, 0) * var(--total-scale-factor));
  transform: scaleX(var(--scale-x, 1)) rotate(var(--rotate, 0deg));
}

.text-layer :deep(.markedContent) {
  position: absolute;
  inset: 0;
}

.text-layer :deep(::selection) {
  background: rgb(178 58 42 / 28%);
  /* PDF 文字层只负责选区，选中时不能把字形显出来，否则会和 canvas 叠成重影 */
  color: transparent !important;
  -webkit-text-fill-color: transparent !important;
  text-shadow: none;
}

/* ---------------- #41 / #59 引用高亮 ---------------- */
.citation-highlight-layer {
  position: absolute;
  top: 1px;
  left: 1px;
  z-index: 15;
  width: calc(100% - 2px);
  height: calc(100% - 2px);
  pointer-events: none;
}

/* 三态只靠线型区分，不换颜色：precise 实线 / block 虚线 / null 闪页 */
.citation-highlight {
  position: absolute;
  box-sizing: border-box;
  border: 2px solid var(--accent);
  border-radius: 2px;
  background: rgb(178 58 42 / 14%);
  opacity: 1;
  animation: citation-highlight-fade 2.8s ease-out forwards;
}

.citation-highlight.is-block {
  border-style: dashed;
  background: rgb(178 58 42 / 9%);
}

@keyframes citation-highlight-fade {
  0%,
  80% {
    opacity: 1;
  }
  100% {
    opacity: 0;
  }
}

/* BUG-037：开启「减少动态效果」时动画会被压成 0.01ms 并停在 100% 的 opacity:0，
   高亮框会完全看不见；这里直接关掉动画并固定为可见，保留 2.8s 后的移除逻辑。 */
@media (prefers-reduced-motion: reduce) {
  .citation-highlight {
    animation: none !important;
    opacity: 1 !important;
  }
}

/* bboxMode=null：契约要求「只跳页不画框」，这里只闪一下目标页 */
.page-flash::after {
  content: "";
  position: absolute;
  inset: 0;
  z-index: 14;
  border: 2px solid rgb(178 58 42 / 60%);
  border-radius: 2px;
  pointer-events: none;
  animation: page-flash-fade 1.1s ease-out forwards;
}

@keyframes page-flash-fade {
  0% {
    opacity: 0;
  }
  15% {
    opacity: 1;
  }
  100% {
    opacity: 0;
  }
}

/* ---------------- 划词气泡 / 解释浮层 ---------------- */
.explain-bubble {
  position: absolute;
  z-index: 50;
  display: flex;
  align-items: center;
  padding: 2px;
  border-radius: 8px;
  background: #1e2127;
  box-shadow: 0 10px 26px -10px rgb(0 0 0 / 60%);
  transform: translateX(-50%);
  white-space: nowrap;
}

.explain-bubble-btn {
  padding: 6px 13px;
  border-radius: 6px;
  color: #f0eadc;
  font-size: 12px;
  line-height: 1.2;
  transition: background var(--dur-1) var(--ease), color var(--dur-1) var(--ease);
}

.explain-bubble-btn.is-annotate {
  color: #ffd88a;
  font-weight: 500;
}

.explain-bubble-btn:hover {
  background: rgb(255 255 255 / 10%);
}

.explain-bubble-sep {
  width: 1px;
  height: 14px;
  background: rgb(255 255 255 / 18%);
}

.explain-panel {
  position: absolute;
  z-index: 60;
  width: min(340px, calc(100% - 24px));
  padding: 12px 13px;
  border: 1px solid var(--line-2);
  border-radius: 8px;
  background: var(--surface);
  box-shadow: var(--shadow-2);
}

.explain-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}

.explain-mode-tag {
  font-family: var(--mono);
  font-size: 8.5px;
  letter-spacing: 0.12em;
  color: var(--accent);
  text-transform: uppercase;
}

.explain-close-btn {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  color: var(--ink-3);
  font-size: 14px;
  line-height: 1;
}

.explain-close-btn:hover {
  background: var(--paper);
  color: var(--ink);
}

.explain-truncated-hint {
  margin-bottom: 8px;
  font-size: 10.5px;
  color: var(--amber);
}

.explain-loading {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--ink-3);
}

.explain-error-text {
  margin-bottom: 8px;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--danger);
}

.explain-content {
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--ink-2);
  white-space: pre-wrap;
}

.explain-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}

.explain-copy-btn {
  padding: 4px 10px;
  border: 1px solid var(--line);
  border-radius: 4px;
  font-size: 10.5px;
  color: var(--ink-3);
}

.explain-copy-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}

/* ---------------- 右侧问答栏 ---------------- */
.qa-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border-left: 1px solid var(--line);
  background: var(--surface);
}

.qa-top {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
  padding: 10px 12px;
  border-bottom: 1px solid var(--line);
}

.side-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px;
  flex: 1;
  min-width: 0;
  padding: 3px;
  border-radius: 8px;
  background: var(--paper-deep);
}

.side-tab {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 30px;
  padding: 0 8px;
  border-radius: 6px;
  color: var(--ink-3);
  font-size: 12.5px;
  font-weight: 500;
  white-space: nowrap;
  transition: background var(--dur-1) var(--ease), color var(--dur-1) var(--ease),
    box-shadow var(--dur-1) var(--ease);
}

.side-tab:hover {
  color: var(--ink);
}

.side-tab.is-active {
  background: var(--surface);
  color: var(--ink);
  font-weight: 600;
  box-shadow: 0 1px 3px rgb(27 24 20 / 10%);
}

.side-tab-badge {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border-radius: 4px;
  background: var(--ink);
  color: var(--paper);
  font-family: var(--serif);
  font-size: 9px;
}

.side-tab-icon {
  width: 14px;
  height: 14px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.side-tab.is-active .side-tab-icon {
  color: var(--accent);
}

.side-tab-count {
  min-width: 17px;
  height: 17px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-family: var(--mono);
  font-size: 10px;
  line-height: 17px;
  text-align: center;
}

.qa-badge {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: 6px;
  background: var(--ink);
  color: var(--paper);
  font-family: var(--serif);
  font-size: 11px;
}

.qa-meta {
  min-width: 0;
}

.qa-meta strong {
  display: block;
  font-size: 12.5px;
  line-height: 1.2;
}

.qa-meta span {
  display: block;
  overflow: hidden;
  margin-top: 2px;
  font-size: 10px;
  color: var(--ink-3);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.qa-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  flex: none;
  padding: 8px 15px 10px;
  border-bottom: 1px solid var(--line);
  background: var(--paper);
}

.cite-legend-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 9.5px;
  color: var(--ink-3);
  white-space: nowrap;
}

.cite-legend-swatch {
  width: 14px;
  height: 7px;
  border: 2px solid var(--accent);
  border-radius: 1px;
  background: rgb(178 58 42 / 14%);
}

.cite-legend-swatch.is-block {
  border-style: dashed;
  background: rgb(178 58 42 / 8%);
}

.cite-legend-swatch.is-flash {
  border: 0;
  border-radius: 0;
  background: linear-gradient(90deg, transparent, var(--accent), transparent);
  animation: legend-blink 1.6s ease-in-out infinite;
}

@keyframes legend-blink {
  0%,
  100% {
    opacity: 0.35;
  }
  50% {
    opacity: 1;
  }
}

.qa-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
  padding: 14px 15px;
  overflow-y: auto;
}

.qa-message {
  display: flex;
}

.msg-question {
  justify-content: flex-end;
}

.msg-answer {
  justify-content: flex-start;
}

.bubble {
  max-width: 92%;
  padding: 9px 12px;
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.65;
}

.bubble-user {
  border-radius: 8px 8px 2px 8px;
  background: var(--ink);
  color: #f6f1e7;
}

.bubble-user p {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.bubble-ai {
  border: 1px solid var(--line);
  border-radius: 8px 8px 8px 2px;
  background: var(--paper);
  color: var(--ink-2);
}

.bubble-ai.is-loading {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ink-3);
}

.bubble-ai.is-error {
  border-color: rgb(161 43 34 / 30%);
  background: var(--danger-soft);
}

.ai-label {
  display: block;
  margin-bottom: 5px;
  font-family: var(--mono);
  font-size: 7px;
  letter-spacing: 0.14em;
  color: var(--accent);
}

.answer-text {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.typing {
  display: inline-flex;
  gap: 3px;
}

.typing i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--ink-3);
  animation: typing-blink 1.2s infinite;
}

.typing i:nth-child(2) {
  animation-delay: 0.2s;
}

.typing i:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing-blink {
  0%,
  100% {
    opacity: 0.25;
  }
  50% {
    opacity: 1;
  }
}

.citations {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 9px;
}

.cite {
  padding: 7px 9px;
  border: 1px solid var(--line);
  border-left: 2px solid var(--accent);
  border-radius: 2px;
  background: var(--surface);
}

.cite-page {
  display: inline-block;
  margin-bottom: 4px;
  padding: 2px 6px;
  border-radius: 2px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-family: var(--mono);
  font-size: 8px;
  letter-spacing: 0.06em;
  transition: background var(--dur-1) var(--ease);
}

.cite-page:hover:not(:disabled) {
  background: #ebd0c7;
}

.cite-page:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.cite-page.is-cross {
  background: var(--line);
  color: var(--ink-3);
}

.cite-source {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 5px;
  max-width: 100%;
}

.cite-source-dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
}

.cite-source-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 10px;
  font-weight: 600;
  color: var(--ink-2);
}

.cite-snippet {
  margin: 0;
  font-family: var(--serif);
  font-size: 10.5px;
  font-style: italic;
  line-height: 1.55;
  color: var(--ink-3);
}

.error-text {
  margin: 0 0 3px;
  color: var(--danger);
  font-weight: 600;
}

.error-detail {
  margin: 0 0 8px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--ink-3);
  overflow-wrap: anywhere;
}

.qa-empty {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 24px;
  text-align: center;
}

.qa-empty-title {
  font-family: var(--serif);
  font-size: 15px;
  color: var(--ink-2);
}

.qa-empty-sub {
  font-size: 11px;
  line-height: 1.6;
  color: var(--ink-3);
}

.qa-notice {
  flex: none;
  margin: 0 15px 8px;
  padding: 8px 10px;
  border: 1px solid rgb(138 90 0 / 25%);
  border-radius: 4px;
  background: var(--amber-soft);
  font-size: 10.5px;
  color: var(--amber);
}

.qa-notice a {
  color: inherit;
  text-decoration: underline;
  text-underline-offset: 3px;
}

.qa-form {
  display: flex;
  align-items: flex-end;
  gap: 7px;
  flex: none;
  padding: 10px 12px;
  border-top: 1px solid var(--line);
  background: var(--surface);
}

.qa-textarea {
  flex: 1;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--paper);
  font-size: 12px;
  line-height: 1.5;
  resize: none;
  outline: none;
  transition: border-color var(--dur-1) var(--ease);
}

.qa-textarea:focus {
  border-color: var(--accent);
}

.qa-at {
  flex: none;
  width: 32px;
  height: 32px;
  align-self: flex-end;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--paper);
  color: var(--ink-2);
  font-family: var(--mono);
  font-size: 16px;
  font-weight: 600;
  line-height: 1;
  cursor: pointer;
  transition: border-color var(--dur-1) var(--ease), color var(--dur-1) var(--ease),
    background var(--dur-1) var(--ease);
}

.qa-at:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent-2);
}

.qa-at.is-on {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent-2);
}

.qa-at:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.qa-selected {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  flex: none;
  padding: 7px 12px;
  border-top: 1px solid var(--line);
  background: var(--surface);
}

.qa-selected-label {
  flex: none;
  margin-top: 2px;
  font-size: 10px;
  color: var(--ink-3);
}

.qa-selected-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  flex: 1;
  min-width: 0;
}

.qa-sel-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  max-width: 100%;
  height: 21px;
  padding: 0 4px 0 7px;
  border: 1px solid var(--accent);
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-size: 10.5px;
}

.qa-sel-tag-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 140px;
}

.qa-sel-tag-x {
  border: 0;
  background: transparent;
  color: inherit;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
  opacity: 0.75;
}

.qa-sel-tag-x:hover {
  opacity: 1;
}

.qa-sel-clear {
  border: 0;
  background: transparent;
  color: var(--ink-3);
  font-size: 10.5px;
  text-decoration: underline;
  cursor: pointer;
}

.qa-sel-clear:hover {
  color: var(--accent-2);
}

.qa-send {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 34px;
  padding: 0 12px;
  flex: none;
  border-radius: 4px;
  background: var(--accent);
  color: #fff;
  font-size: 11.5px;
  font-weight: 500;
  transition: background var(--dur-1) var(--ease);
}

.qa-send svg {
  width: 12px;
  height: 12px;
}

.qa-send:hover:not(:disabled) {
  background: var(--accent-2);
}

.qa-send:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

/* ---------------- 通用小件 ---------------- */
.btn-retry {
  display: inline-block;
  padding: 6px 14px;
  border-radius: 4px;
  background: var(--accent);
  color: #fff;
  font-size: 11.5px;
  cursor: pointer;
}

.btn-retry:hover {
  background: var(--accent-2);
}

.btn-retry:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.spinner {
  width: 13px;
  height: 13px;
  flex: none;
  border: 2px solid var(--line-2);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

/* 窄屏和沉浸模式用覆盖侧栏，不挤压文档。 */
@media (max-width: 1180px) {
  .qa-panel { width: 300px; }
  .fit-width span { display: none; }
}

@media (max-width: 860px) {
  .reader-page { padding: 10px 0 14px; }
  .reader-container { width: calc(100% - 20px); }
  .page-stage { padding: 14px; }
  .reader-body .page-rail, .reader-body .qa-panel { position: absolute; top: 0; box-shadow: var(--shadow-2); }
  .qa-panel { z-index: 32; right: 0; max-width: 100%; }
}

.immersive .reader-body .page-rail,
.immersive .qa-panel {
  position: absolute;
  top: 0;
  height: calc(100% - 90px);
  box-shadow: 0 8px 28px #0004;
  overflow: visible;
}
.immersive .page-rail { border-radius: 0 0 10px 0; }
.immersive .qa-panel { z-index: 5; right: 0; border-radius: 0 0 0 12px; overflow: hidden; }
.immersive .page-stage { background: #292b2f; padding-bottom: 110px; }
.immersive .pdf-canvas { border-color: transparent; box-shadow: 0 6px 24px #0004; }
.immersive .reader-chrome {
  position: absolute;
  z-index: 40;
  left: 50%;
  bottom: 23px;
  transform: translateX(-50%);
  display: flex;
  justify-content: center;
  width: max-content;
  max-width: calc(100% - 16px);
  gap: 8px;
  padding: 8px 12px;
  border-radius: 26px;
  border: 1px solid #ffffff30;
  background: #22252af5;
  color: #faf8f3;
  box-shadow: 0 6px 24px #0004;
  transition: opacity .2s, transform .2s;
}
.immersive .reader-chrome.idle:not(:hover, :has(:focus-visible, input:focus, select:focus, .pomodoro-panel, .pomodoro-bubble, .bookmark-popover)) {
  opacity: 0;
  pointer-events: none;
  transform: translate(-50%, 10px);
}
.immersive .chrome-actions { gap: 4px; }
.immersive .fit-width span { display: none; }
.immersive .tool:hover:not(:disabled), .immersive .tool[aria-expanded="true"],
.immersive .reading-return:hover { background: #ffffff26; color: white; }
.immersive .page-total { color: #dedede; }
.immersive .reading-return { color: #ffc7b7; }
.immersive .chrome-divider { background: #ffffff35; }
.immersive .page-pill, .immersive .zoom-txt {
  color: white;
  background: #ffffff12;
  border-color: #ffffff30;
  color-scheme: dark;
}
.immersive .zoom-txt option { background: #282a2e; }
.immersive .reading-progress { position: absolute; inset: auto 0 0; }
.immersive .reading-progress span { background: #ec8d76; }

@media (max-width: 740px) {
  .immersive .reader-chrome { flex-wrap: wrap; width: min(390px, calc(100% - 10px)); gap: 4px; padding: 6px; border-radius: 18px; }
  .immersive .chrome-tools { order: -1; width: 100%; }
  .immersive .reader-body .page-rail, .immersive .qa-panel { height: calc(100% - 115px); }
}
@media (prefers-reduced-motion: reduce) {
  .immersive .reader-chrome { transition: none; }
}
</style>
