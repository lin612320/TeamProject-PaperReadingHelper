import { computed, ref } from 'vue'
import {
  listAnnotations,
  createAnnotation,
  updateAnnotation,
  deleteAnnotation,
} from '../api/papers.js'
import { getHighlightColor } from '../constants/readerMarks.js'

function sortAnnotations(items) {
  return [...items].sort((a, b) => {
    const pageDiff = (Number(a.page) || 1) - (Number(b.page) || 1)
    if (pageDiff !== 0) return pageDiff
    const yDiff = (Number(a.bboxY0) || 0) - (Number(b.bboxY0) || 0)
    if (Math.abs(yDiff) > 1e-4) return yDiff
    return String(a.id).localeCompare(String(b.id))
  })
}

function shouldFallbackLocal(error) {
  if (!error) return false
  if (error.isNetworkError) return true
  if (error.status === 404 && error.message === '接口不存在') return true
  if (error.status === 502 || error.status === 503 || error.status === 504) return true
  return false
}

function nowIsoLocal() {
  return new Date().toISOString()
}

export function useAnnotations(paperId, userGetter, sampleGetter = () => false) {
  const annotations = ref([])
  const loading = ref(false)
  const localOnly = ref(false)

  function storageKey() {
    const user = typeof userGetter === 'function' ? userGetter() : userGetter
    const owner = user?.id ?? user?.userId ?? user?.username ?? 'local'
    return `papermind:annotations:${owner}:${paperId}`
  }

  function readLocal() {
    try {
      const raw = localStorage.getItem(storageKey())
      if (!raw) return []
      const parsed = JSON.parse(raw)
      return Array.isArray(parsed) ? sortAnnotations(parsed) : []
    } catch {
      return []
    }
  }

  function writeLocal(items) {
    try {
      localStorage.setItem(storageKey(), JSON.stringify(items))
    } catch {
      // 禁用本地存储时仅保内存态
    }
  }

  const annotationsByPage = computed(() => {
    const map = new Map()
    for (const item of annotations.value) {
      const p = Number(item.page) || 1
      if (!map.has(p)) map.set(p, [])
      map.get(p).push(item)
    }
    return map
  })

  async function load() {
    loading.value = true
    try {
      if (sampleGetter() || localOnly.value) {
        localOnly.value = true
        annotations.value = readLocal()
        return annotations.value
      }
      const items = await listAnnotations(paperId)
      annotations.value = sortAnnotations(items)
      return annotations.value
    } catch (error) {
      if (shouldFallbackLocal(error)) {
        localOnly.value = true
        annotations.value = readLocal()
        return annotations.value
      }
      throw error
    } finally {
      loading.value = false
    }
  }

  async function add({ page, quote, content = '', color = 'yellow', bbox = null, rects = [] }) {
    const safePage = Math.max(1, Math.floor(Number(page) || 1))
    const safeQuote = String(quote || '').trim().slice(0, 4000)
    if (!safeQuote) {
      throw new Error('请先选中要批注的原文')
    }
    const safeContent = String(content || '').trim().slice(0, 4000)
    const safeColor = getHighlightColor(color).id
    const safeRects = Array.isArray(rects) ? rects : []
    const payload = {
      page: safePage,
      quote: safeQuote,
      content: safeContent,
      color: safeColor,
      bboxX0: bbox?.bboxX0 ?? null,
      bboxY0: bbox?.bboxY0 ?? null,
      bboxX1: bbox?.bboxX1 ?? null,
      bboxY1: bbox?.bboxY1 ?? null,
      rects: safeRects,
    }

    const saveLocal = () => {
      const now = nowIsoLocal()
      const created = {
        id: `local-an-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        paperId,
        ...payload,
        createdAt: now,
        updatedAt: now,
      }
      annotations.value = sortAnnotations([...annotations.value, created])
      writeLocal(annotations.value)
      return created
    }

    if (sampleGetter() || localOnly.value) {
      localOnly.value = true
      return saveLocal()
    }

    try {
      const created = await createAnnotation(paperId, payload)
      annotations.value = sortAnnotations([...annotations.value, created])
      return created
    } catch (error) {
      if (shouldFallbackLocal(error)) {
        localOnly.value = true
        return saveLocal()
      }
      throw error
    }
  }

  async function update(annotationId, { content, color }) {
    const target = annotations.value.find((item) => String(item.id) === String(annotationId))
    if (!target) return null
    const nextContent = content !== undefined ? String(content || '').trim().slice(0, 4000) : target.content
    const nextColor = color !== undefined ? getHighlightColor(color).id : target.color
    const payload = { content: nextContent, color: nextColor }

    const applyLocal = () => {
      const updated = { ...target, ...payload, updatedAt: nowIsoLocal() }
      annotations.value = sortAnnotations(
        annotations.value.map((item) => (String(item.id) === String(annotationId) ? updated : item))
      )
      writeLocal(annotations.value)
      return updated
    }

    if (sampleGetter() || localOnly.value || String(annotationId).startsWith('local-')) {
      return applyLocal()
    }

    try {
      const updated = await updateAnnotation(paperId, annotationId, payload)
      annotations.value = sortAnnotations(
        annotations.value.map((item) => (String(item.id) === String(annotationId) ? updated : item))
      )
      return updated
    } catch (error) {
      if (shouldFallbackLocal(error)) {
        localOnly.value = true
        return applyLocal()
      }
      throw error
    }
  }

  async function remove(annotationId) {
    const applyLocal = () => {
      annotations.value = annotations.value.filter((item) => String(item.id) !== String(annotationId))
      writeLocal(annotations.value)
    }

    if (sampleGetter() || localOnly.value || String(annotationId).startsWith('local-')) {
      applyLocal()
      return
    }

    try {
      await deleteAnnotation(paperId, annotationId)
      annotations.value = annotations.value.filter((item) => String(item.id) !== String(annotationId))
    } catch (error) {
      if (shouldFallbackLocal(error)) {
        localOnly.value = true
        applyLocal()
        return
      }
      throw error
    }
  }

  return {
    annotations,
    annotationsByPage,
    loading,
    localOnly,
    load,
    add,
    update,
    remove,
  }
}
