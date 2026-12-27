<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { usePomodoro } from '../composables/usePomodoro'
import { pickPomodoroQuote } from '../constants/pomodoroQuotes'

defineProps({ compact: Boolean })

const open = ref(false)
const bubble = ref(null)
let bubbleTimer = null

const { mode, focusMin, breakMin, running, formatted, toggle, reset, setDurations } = usePomodoro({
  onFinish(finishedMode) {
    const quote = pickPomodoroQuote()
    bubble.value = {
      kind: finishedMode,
      title: finishedMode === 'focus' ? '专注辛苦了，该休息一下了' : '休息结束，继续专注吧',
      text: quote.text,
      source: quote.source,
    }
    if (bubbleTimer !== null) window.clearTimeout(bubbleTimer)
    bubbleTimer = window.setTimeout(() => {
      bubble.value = null
      bubbleTimer = null
    }, 9000)
  },
})

const isBreak = computed(() => mode.value === 'break')
const modeLabel = computed(() => (isBreak.value ? '休息' : '专注'))
const statusText = computed(() => {
  if (!running.value) return '已暂停'
  return isBreak.value ? '正在休息' : '正在专注'
})

function adjust(target, delta) {
  if (target === 'focus') setDurations(focusMin.value + delta, breakMin.value)
  else setDurations(focusMin.value, breakMin.value + delta)
}

function onDurationChange(target, event) {
  const value = Number(event.target.value)
  if (target === 'focus') setDurations(value, breakMin.value)
  else setDurations(focusMin.value, value)
  // 回显被 clamp 后的合法值
  event.target.value = target === 'focus' ? focusMin.value : breakMin.value
}

function dismissBubble() {
  bubble.value = null
  if (bubbleTimer !== null) {
    window.clearTimeout(bubbleTimer)
    bubbleTimer = null
  }
}

onBeforeUnmount(() => {
  if (bubbleTimer !== null) window.clearTimeout(bubbleTimer)
})
</script>

<template>
  <div class="pomodoro" :class="{ 'is-break': isBreak, 'is-running': running, compact }">
    <!-- 结束提醒气泡 -->
    <transition name="pomodoro-pop">
      <div v-if="bubble" class="pomodoro-bubble" role="status" aria-live="polite">
        <button
          class="pomodoro-bubble-close"
          type="button"
          aria-label="关闭提醒"
          @click="dismissBubble"
        >
          ×
        </button>
        <p class="pomodoro-bubble-title">{{ bubble.title }}</p>
        <p class="pomodoro-bubble-quote">「{{ bubble.text }}」</p>
        <p class="pomodoro-bubble-source">—— {{ bubble.source }}</p>
      </div>
    </transition>

    <!-- 展开的小面板 -->
    <transition name="pomodoro-pop">
      <section v-if="open" class="pomodoro-panel" aria-label="番茄钟设置">
        <header class="pomodoro-head">
          <span class="pomodoro-title">番茄钟</span>
          <span class="pomodoro-mode">{{ modeLabel }}</span>
          <button
            class="pomodoro-close"
            type="button"
            aria-label="收起番茄钟"
            @click="open = false"
          >
            ×
          </button>
        </header>

        <div class="pomodoro-time">{{ formatted }}</div>
        <p class="pomodoro-status">{{ statusText }}</p>

        <div class="pomodoro-row">
          <span class="pomodoro-row-label">学习时长</span>
          <div class="pomodoro-stepper">
            <button type="button" aria-label="学习时长减一分钟" @click="adjust('focus', -1)">−</button>
            <input
              :value="focusMin"
              type="number"
              min="1"
              max="180"
              aria-label="学习时长（分钟）"
              @change="onDurationChange('focus', $event)"
            />
            <button type="button" aria-label="学习时长加一分钟" @click="adjust('focus', 1)">+</button>
          </div>
          <span class="pomodoro-unit">分钟</span>
        </div>

        <div class="pomodoro-row">
          <span class="pomodoro-row-label">休息时长</span>
          <div class="pomodoro-stepper">
            <button type="button" aria-label="休息时长减一分钟" @click="adjust('break', -1)">−</button>
            <input
              :value="breakMin"
              type="number"
              min="1"
              max="180"
              aria-label="休息时长（分钟）"
              @change="onDurationChange('break', $event)"
            />
            <button type="button" aria-label="休息时长加一分钟" @click="adjust('break', 1)">+</button>
          </div>
          <span class="pomodoro-unit">分钟</span>
        </div>

        <div class="pomodoro-actions">
          <button class="btn btn-primary" type="button" @click="toggle">
            {{ running ? '暂停' : '开始' }}
          </button>
          <button class="btn btn-ghost" type="button" @click="reset">重置</button>
        </div>
      </section>
    </transition>

    <!-- 悬浮番茄按钮：收起时在图标上显示倒计时 -->
    <button
      class="pomodoro-fab"
      aria-label="番茄钟"
      type="button"
      :aria-expanded="open"
      :title="open ? '收起番茄钟' : '打开番茄钟'"
      @click="open = !open"
    >
      <svg class="pomodoro-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path
          d="M12 7.6c3.9 0 6.8 2.4 6.8 5.8 0 3.9-3 6.6-6.8 6.6s-6.8-2.7-6.8-6.6c0-3.4 2.9-5.8 6.8-5.8Z"
          fill="currentColor"
        />
        <path
          d="M12 7.6c-.7-1.9-.4-3.4.6-4.5M12 7.6c1.3-1.5 2.9-2 4.7-1.7M12 7.6c-1.7-1.2-3.1-1.6-4.6-1.3"
          stroke="currentColor"
          stroke-width="1.4"
          stroke-linecap="round"
        />
      </svg>
      <span class="pomodoro-fab-time">{{ formatted }}</span>
    </button>
  </div>
</template>

<style scoped>
/* 悬浮容器：贴阅读框左下角、页号导轨（44px 窄栏）内，不遮挡 PDF 正文。
   阅读框 .reader-frame 设为 position: relative。 */
.pomodoro {
  position: absolute;
  left: 4px;
  bottom: 14px;
  z-index: 30;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
  font-family: var(--sans);
}

@media (max-width: 1180px) {
  .pomodoro {
    left: 2px; /* 导轨缩到 40px */
  }
}

@media (max-width: 1024px) {
  .pomodoro {
    /* 页号导轨隐藏，落到画面左下角留白处 */
    left: 10px;
    bottom: 12px;
  }
}

@media (max-width: 860px) {
  .pomodoro {
    left: 10px;
    bottom: 12px;
  }
}

/* ---------------- 悬浮番茄按钮 ---------------- */
/* 竖排小卡片：宽 36px，放进 40~44px 的页号导轨不越栏、不压正文 */
.pomodoro-fab {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  width: 36px;
  height: 42px;
  padding: 3px 0 2px;
  border: 1px solid var(--line-2);
  border-radius: 8px;
  background: var(--surface);
  color: var(--ink-2);
  box-shadow: var(--shadow-1);
  cursor: pointer;
  transition: border-color var(--dur-1) var(--ease), color var(--dur-1) var(--ease),
    box-shadow var(--dur-2) var(--ease);
}

.pomodoro-fab:hover {
  border-color: var(--accent);
  color: var(--ink);
  box-shadow: var(--shadow-2);
}

.pomodoro-icon {
  flex: none;
  width: 16px;
  height: 16px;
  color: var(--accent);
}

.pomodoro-fab-time {
  font-family: var(--mono);
  font-size: 10px;
  letter-spacing: 0.02em;
  color: var(--ink-2);
  font-variant-numeric: tabular-nums;
}

.is-running .pomodoro-fab-time {
  color: var(--accent-2);
}

.is-break .pomodoro-icon {
  color: var(--green);
}

.is-break.is-running .pomodoro-fab-time {
  color: var(--green);
}

/* ---------------- 小面板 ---------------- */
.pomodoro-panel {
  width: 236px;
  padding: 14px;
  border: 1px solid var(--line-2);
  border-radius: var(--radius-lg);
  background: var(--surface);
  box-shadow: var(--shadow-2);
  text-align: left;
}

.pomodoro-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.pomodoro-title {
  font-family: var(--serif);
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--ink);
}

.pomodoro-mode {
  padding: 2px 6px;
  border-radius: 3px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-family: var(--mono);
  font-size: 9.5px;
  letter-spacing: 0.08em;
}

.is-break .pomodoro-mode {
  background: var(--green-soft);
  color: var(--green);
}

.pomodoro-close {
  margin-left: auto;
  padding: 2px 4px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: var(--ink-3);
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}

.pomodoro-close:hover {
  color: var(--ink);
}

.pomodoro-time {
  margin-top: 10px;
  font-family: var(--mono);
  font-size: 30px;
  font-weight: 500;
  line-height: 1.1;
  letter-spacing: 0.04em;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.pomodoro-status {
  margin: 4px 0 12px;
  font-size: 11px;
  color: var(--ink-3);
}

.pomodoro-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.pomodoro-row-label {
  flex: 1;
  font-size: 12px;
  color: var(--ink-2);
}

.pomodoro-stepper {
  display: inline-flex;
  align-items: center;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 4px;
  background: var(--paper);
}

.pomodoro-stepper button {
  width: 24px;
  height: 24px;
  border: 0;
  background: transparent;
  color: var(--ink-2);
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
  transition: background var(--dur-1) var(--ease), color var(--dur-1) var(--ease);
}

.pomodoro-stepper button:hover {
  background: var(--paper-deep);
  color: var(--accent);
}

.pomodoro-stepper input {
  width: 34px;
  height: 24px;
  padding: 0;
  border: 0;
  border-right: 1px solid var(--line);
  border-left: 1px solid var(--line);
  background: var(--surface);
  color: var(--ink);
  font-family: var(--mono);
  font-size: 11.5px;
  text-align: center;
  outline: none;
  appearance: textfield;
  -moz-appearance: textfield;
}

.pomodoro-stepper input::-webkit-outer-spin-button,
.pomodoro-stepper input::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.pomodoro-stepper input:focus {
  border-color: var(--accent);
  box-shadow: inset 0 0 0 1px var(--accent);
}

.pomodoro-unit {
  font-size: 10.5px;
  color: var(--ink-3);
}

.pomodoro-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.pomodoro-actions .btn {
  flex: 1;
  height: 30px;
  padding: 0 10px;
  font-size: 11.5px;
}

/* ---------------- 结束提醒气泡 ---------------- */
.pomodoro-bubble {
  position: relative;
  width: 256px;
  padding: 12px 14px;
  border: 1px solid var(--line-2);
  border-left: 3px solid var(--accent);
  border-radius: var(--radius-lg);
  background: var(--surface);
  box-shadow: var(--shadow-2);
  text-align: left;
}

.pomodoro-bubble::after {
  content: '';
  position: absolute;
  left: 14px;
  bottom: -6px;
  width: 10px;
  height: 10px;
  border-right: 1px solid var(--line-2);
  border-bottom: 1px solid var(--line-2);
  background: var(--surface);
  transform: rotate(45deg);
}

.pomodoro-bubble-close {
  position: absolute;
  top: 8px;
  right: 8px;
  padding: 2px 4px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: var(--ink-3);
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
}

.pomodoro-bubble-close:hover {
  color: var(--ink);
}

.pomodoro-bubble-title {
  margin: 0 18px 0 0;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink);
}

.pomodoro-bubble-quote {
  margin: 6px 0 4px;
  font-family: var(--serif);
  font-size: 13px;
  line-height: 1.65;
  color: var(--ink-2);
}

.pomodoro-bubble-source {
  margin: 0;
  font-size: 10px;
  color: var(--ink-3);
  text-align: right;
}

/* ---------------- 进出场过渡（尊重减少动画偏好） ---------------- */
.pomodoro-pop-enter-active,
.pomodoro-pop-leave-active {
  transform-origin: bottom left;
  transition: opacity var(--dur-2) var(--ease), transform var(--dur-2) var(--ease);
}

.pomodoro-pop-enter-from,
.pomodoro-pop-leave-to {
  opacity: 0;
  transform: translateY(6px);
}

.pomodoro.compact {
  position: static;
  color: var(--ink);
}
.compact .pomodoro-fab {
  flex-direction: row;
  gap: 5px;
  width: auto;
  height: 32px;
  padding: 0 9px;
  border: 0;
  border-radius: 18px;
  box-shadow: none;
  background: #ffffff14;
}
.compact .pomodoro-fab:hover { background: #ffffff28; }
.compact .pomodoro-fab-time { font-size: 12px; color: white; }
.compact .pomodoro-icon, .compact.is-running .pomodoro-fab-time { color: #ffaf99; }
.compact.is-break .pomodoro-icon, .compact.is-break .pomodoro-fab-time { color: #9ed7b8; }
.compact .pomodoro-panel, .compact .pomodoro-bubble {
  position: absolute;
  right: 12px;
  bottom: calc(100% + 12px);
  max-height: calc(100dvh - 138px);
  overflow: auto;
}
.compact .pomodoro-bubble { z-index: 1; }
.compact .pomodoro-bubble::after { display: none; }

@media (prefers-reduced-motion: reduce) {
  .pomodoro-pop-enter-active,
  .pomodoro-pop-leave-active {
    transition: none;
  }
  .pomodoro-fab,
  .pomodoro-stepper button {
    transition: none;
  }
}
</style>
