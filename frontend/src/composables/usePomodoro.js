import { computed, onUnmounted, ref } from 'vue'

// 番茄钟计时逻辑（纯前端，无后端依赖）
// 计时按「结束时间戳」算剩余毫秒，不靠每秒累减：
// 页面切到后台被浏览器限流、或刷新标签页回来时，剩余时间依然准确。

const STORAGE_KEY = 'papermind.pomodoro.v1'
const DEFAULT_FOCUS_MIN = 25
const DEFAULT_BREAK_MIN = 5
const MIN_MINUTES = 1
const MAX_MINUTES = 180
const TICK_MS = 250

function clampMinutes(value, fallback) {
  const n = Math.round(Number(value))
  if (!Number.isFinite(n)) return fallback
  return Math.min(MAX_MINUTES, Math.max(MIN_MINUTES, n))
}

function loadConfig() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { focusMin: DEFAULT_FOCUS_MIN, breakMin: DEFAULT_BREAK_MIN }
    const parsed = JSON.parse(raw)
    return {
      focusMin: clampMinutes(parsed?.focusMin, DEFAULT_FOCUS_MIN),
      breakMin: clampMinutes(parsed?.breakMin, DEFAULT_BREAK_MIN),
    }
  } catch {
    return { focusMin: DEFAULT_FOCUS_MIN, breakMin: DEFAULT_BREAK_MIN }
  }
}

function saveConfig(focusMin, breakMin) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ focusMin, breakMin }))
  } catch {
    // localStorage 不可用（无痕模式等）时静默降级，不影响计时
  }
}

export function usePomodoro(options = {}) {
  const config = loadConfig()

  const mode = ref('focus') // 'focus' 学习 | 'break' 休息
  const focusMin = ref(config.focusMin)
  const breakMin = ref(config.breakMin)
  const running = ref(false)
  const remainingMs = ref(focusMin.value * 60_000)

  let endAt = 0
  let timerId = null

  function durationMs(forMode = mode.value) {
    return (forMode === 'focus' ? focusMin.value : breakMin.value) * 60_000
  }

  const formatted = computed(() => {
    const totalSeconds = Math.max(0, Math.ceil(remainingMs.value / 1000))
    const mm = String(Math.floor(totalSeconds / 60)).padStart(2, '0')
    const ss = String(totalSeconds % 60).padStart(2, '0')
    return `${mm}:${ss}`
  })

  function syncFromClock() {
    if (!running.value) return
    const left = endAt - Date.now()
    if (left <= 0) completeSession()
    else remainingMs.value = left
  }

  function ensureTimer() {
    if (timerId !== null) return
    timerId = window.setInterval(syncFromClock, TICK_MS)
  }

  function clearTimer() {
    if (timerId !== null) {
      window.clearInterval(timerId)
      timerId = null
    }
  }

  function completeSession() {
    const finishedMode = mode.value
    running.value = false
    clearTimer()

    // 一轮结束：切到另一个模式，停在起点等用户再按开始
    const nextMode = finishedMode === 'focus' ? 'break' : 'focus'
    mode.value = nextMode
    remainingMs.value = durationMs(nextMode)

    if (typeof options.onFinish === 'function') options.onFinish(finishedMode)
  }

  function start() {
    if (running.value) return
    if (remainingMs.value <= 0) remainingMs.value = durationMs()
    endAt = Date.now() + remainingMs.value
    running.value = true
    ensureTimer()
    syncFromClock()
  }

  function pause() {
    if (!running.value) return
    syncFromClock()
    running.value = false
    clearTimer()
  }

  function reset() {
    running.value = false
    clearTimer()
    remainingMs.value = durationMs()
  }

  function toggle() {
    if (running.value) pause()
    else start()
  }

  function setDurations(focus, rest) {
    focusMin.value = clampMinutes(focus, focusMin.value)
    breakMin.value = clampMinutes(rest, breakMin.value)
    saveConfig(focusMin.value, breakMin.value)
    // 没在计时就直接按新时长刷新显示；计时中不打断当前这一轮
    if (!running.value) remainingMs.value = durationMs()
  }

  function onVisibilityChange() {
    if (document.visibilityState === 'visible') syncFromClock()
  }

  document.addEventListener('visibilitychange', onVisibilityChange)

  onUnmounted(() => {
    clearTimer()
    document.removeEventListener('visibilitychange', onVisibilityChange)
  })

  return {
    mode,
    focusMin,
    breakMin,
    running,
    remainingMs,
    formatted,
    start,
    pause,
    reset,
    toggle,
    setDurations,
  }
}
