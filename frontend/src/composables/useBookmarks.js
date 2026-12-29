import { computed, ref } from 'vue'
import {
  listBookmarks,
  createBookmark,
  updateBookmark,
  deleteBookmark,
} from '../api/papers.js'
import { getBookmarkStyle } from '../constants/readerMarks.js'

function sortBookmarks(items) {
  return [...items].sort((a, b) => {
    const pageDiff = (Number(a.page) || 1) - (Number(b.page) || 1)
    if (pageDiff !== 0) return pageDiff
    const ratioDiff = (Number(a.scrollRatio) || 0) - (Number(b.scrollRatio) || 0)
    if (Math.abs(ratioDiff) > 1e-4) return ratioDiff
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

export function useBookmarks(paperId, userGetter, sampleGetter = () => false) {
  const bookmarks = ref([])
  const loading = ref(false)
  const localOnly = ref(false)

  function storageKey() {
    const user = typeof userGetter === 'function' ? userGetter() : userGetter
    const owner = user?.id ?? user?.userId ?? user?.username ?? 'local'
    return `papermind:bookmarks:${owner}:${paperId}`
  }

  function readLocal() {
    try {
      const raw = localStorage.getItem(storageKey())
      if (!raw) return []
      const parsed = JSON.parse(raw)
      return Array.isArray(parsed) ? sortBookmarks(parsed) : []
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

  const bookmarksByPage = computed(() => {
    const map = new Map()
    for (const item of bookmarks.value) {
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
        bookmarks.value = readLocal()
        return bookmarks.value
      }
      const items = await listBookmarks(paperId)
      bookmarks.value = sortBookmarks(items)
      return bookmarks.value
    } catch (error) {
      if (shouldFallbackLocal(error)) {
        localOnly.value = true
        bookmarks.value = readLocal()
        return bookmarks.value
      }
      throw error
    } finally {
      loading.value = false
    }
  }

  async function add({ page, scrollRatio = 0, title = '', style = 'ribbon' }) {
    const safePage = Math.max(1, Math.floor(Number(page) || 1))
    const safeRatio = Math.max(0, Math.min(1, Number.isFinite(Number(scrollRatio)) ? Number(scrollRatio) : 0))
    const trimmedTitle = String(title || '').trim() || `第 ${safePage} 页`
    const safeStyle = getBookmarkStyle(style).id
    const payload = {
      page: safePage,
      scrollRatio: Math.round(safeRatio * 10000) / 10000,
      title: trimmedTitle.slice(0, 60),
      style: safeStyle,
    }

    const saveLocal = () => {
      const now = nowIsoLocal()
      const created = {
        id: `local-bm-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        paperId,
        ...payload,
        createdAt: now,
        updatedAt: now,
      }
      bookmarks.value = sortBookmarks([...bookmarks.value, created])
      writeLocal(bookmarks.value)
      return created
    }

    if (sampleGetter() || localOnly.value) {
      localOnly.value = true
      return saveLocal()
    }

    try {
      const created = await createBookmark(paperId, payload)
      bookmarks.value = sortBookmarks([...bookmarks.value, created])
      return created
    } catch (error) {
      if (shouldFallbackLocal(error)) {
        localOnly.value = true
        return saveLocal()
      }
      throw error
    }
  }

  async function update(bookmarkId, { title, style }) {
    const target = bookmarks.value.find((item) => String(item.id) === String(bookmarkId))
    if (!target) return null
    const nextTitle = title !== undefined
      ? (String(title || '').trim() || `第 ${target.page} 页`).slice(0, 60)
      : target.title
    const nextStyle = style !== undefined ? getBookmarkStyle(style).id : target.style
    const payload = { title: nextTitle, style: nextStyle }

    const applyLocal = () => {
      const updated = { ...target, ...payload, updatedAt: nowIsoLocal() }
      bookmarks.value = sortBookmarks(
        bookmarks.value.map((item) => (String(item.id) === String(bookmarkId) ? updated : item))
      )
      writeLocal(bookmarks.value)
      return updated
    }

    if (sampleGetter() || localOnly.value || String(bookmarkId).startsWith('local-')) {
      return applyLocal()
    }

    try {
      const updated = await updateBookmark(paperId, bookmarkId, payload)
      bookmarks.value = sortBookmarks(
        bookmarks.value.map((item) => (String(item.id) === String(bookmarkId) ? updated : item))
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

  async function remove(bookmarkId) {
    const applyLocal = () => {
      bookmarks.value = bookmarks.value.filter((item) => String(item.id) !== String(bookmarkId))
      writeLocal(bookmarks.value)
    }

    if (sampleGetter() || localOnly.value || String(bookmarkId).startsWith('local-')) {
      applyLocal()
      return
    }

    try {
      await deleteBookmark(paperId, bookmarkId)
      bookmarks.value = bookmarks.value.filter((item) => String(item.id) !== String(bookmarkId))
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
    bookmarks,
    bookmarksByPage,
    loading,
    localOnly,
    load,
    add,
    update,
    remove,
  }
}
