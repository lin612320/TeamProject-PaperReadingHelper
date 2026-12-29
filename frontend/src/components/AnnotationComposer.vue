<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { HIGHLIGHT_COLORS, getHighlightColor } from '../constants/readerMarks'

const props = defineProps({
  visible: { type: Boolean, default: false },
  quote: { type: String, default: '' },
  page: { type: Number, default: 1 },
  color: { type: String, default: 'yellow' },
  position: { type: Object, default: () => ({ top: '0px', left: '0px' }) },
  saving: { type: Boolean, default: false },
})

const emit = defineEmits(['update:color', 'submit', 'cancel'])

const noteInput = ref(null)
const content = ref('')

const activeColor = computed(() => getHighlightColor(props.color))

watch(
  () => props.visible,
  (isVisible) => {
    if (isVisible) {
      content.value = ''
      nextTick(() => noteInput.value?.focus())
    }
  }
)

function handleSubmit() {
  if (props.saving) return
  emit('submit', {
    color: props.color,
    content: content.value.trim(),
  })
}

function handleKeydown(event) {
  if (event.key === 'Escape') {
    event.stopPropagation()
    emit('cancel')
    return
  }
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
    event.preventDefault()
    handleSubmit()
  }
}
</script>

<template>
  <div
    v-if="visible"
    class="annotation-composer"
    :style="position"
    role="dialog"
    aria-label="新建批注"
    @click.stop
    @pointerdown.stop
    @keydown="handleKeydown"
  >
    <div class="composer-head">
      <span class="composer-tag">新建批注 · 第 {{ page }} 页</span>
      <button
        type="button"
        class="composer-close"
        aria-label="关闭批注编辑框"
        @click="$emit('cancel')"
      >×</button>
    </div>

    <blockquote
      class="composer-quote"
      :style="{
        borderLeftColor: activeColor.border,
        background: activeColor.quoteBg,
      }"
      :title="quote"
    >
      {{ quote }}
    </blockquote>

    <div class="composer-colors">
      <span class="composer-colors-label">高亮颜色</span>
      <div class="composer-swatches" role="radiogroup" aria-label="选择高亮颜色">
        <button
          v-for="item in HIGHLIGHT_COLORS"
          :key="item.id"
          type="button"
          class="swatch-btn"
          :class="{ 'is-selected': color === item.id }"
          :style="{ '--swatch': item.swatch, '--swatch-border': item.border }"
          :title="item.label"
          :aria-label="item.label"
          :aria-checked="color === item.id"
          role="radio"
          @click="$emit('update:color', item.id)"
        >
          <svg v-if="color === item.id" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M3.5 8.5 6.5 11.5 12.5 4.5" />
          </svg>
        </button>
      </div>
      <span class="composer-color-name">{{ activeColor.label }}</span>
    </div>

    <textarea
      ref="noteInput"
      v-model="content"
      class="composer-textarea"
      rows="3"
      maxlength="4000"
      placeholder="输入批注内容、思考或疑问…（Ctrl+Enter 快速保存）"
    ></textarea>

    <div class="composer-foot">
      <span class="composer-tip">可留空仅保留高亮</span>
      <div class="composer-actions">
        <button type="button" class="composer-btn is-ghost" @click="$emit('cancel')">取消</button>
        <button
          type="button"
          class="composer-btn is-primary"
          :disabled="saving"
          @click="handleSubmit"
        >
          {{ saving ? '保存中…' : '保存批注' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.annotation-composer {
  position: absolute;
  z-index: 65;
  width: min(352px, calc(100% - 24px));
  padding: 12px 13px;
  border: 1px solid var(--line-2);
  border-radius: 10px;
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-2);
  text-align: left;
}

.composer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.composer-tag {
  font-family: var(--mono);
  font-size: 9.5px;
  letter-spacing: 0.08em;
  color: var(--accent);
}

.composer-close {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  color: var(--ink-3);
  font-size: 16px;
  line-height: 1;
}

.composer-close:hover {
  background: var(--paper);
  color: var(--ink);
}

.composer-quote {
  display: -webkit-box;
  overflow: hidden;
  margin: 0 0 10px;
  padding: 6px 9px;
  border-left: 3px solid;
  border-radius: 0 5px 5px 0;
  font-family: var(--serif);
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--ink-2);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.composer-colors {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}

.composer-colors-label {
  font-size: 11px;
  color: var(--ink-3);
}

.composer-swatches {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.swatch-btn {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border: 2px solid transparent;
  border-radius: 50%;
  background: var(--swatch);
  box-shadow: inset 0 0 0 1px rgb(0 0 0 / 12%);
  transition: transform var(--dur-1), border-color var(--dur-1);
}

.swatch-btn:hover {
  transform: scale(1.1);
}

.swatch-btn.is-selected {
  border-color: var(--swatch-border);
  transform: scale(1.12);
}

.swatch-btn svg {
  width: 11px;
  height: 11px;
  fill: none;
  stroke: #1b1814;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.composer-color-name {
  margin-left: auto;
  font-size: 11px;
  color: var(--ink-3);
}

.composer-textarea {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--paper);
  color: var(--ink);
  font-size: 12px;
  line-height: 1.55;
  resize: vertical;
  min-height: 66px;
  max-height: 160px;
  outline: none;
  transition: border-color var(--dur-1), background var(--dur-1);
}

.composer-textarea:focus {
  border-color: var(--accent);
  background: var(--surface);
}

.composer-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 9px;
}

.composer-tip {
  font-size: 10.5px;
  color: var(--ink-3);
}

.composer-actions {
  display: flex;
  gap: 6px;
}

.composer-btn {
  height: 28px;
  padding: 0 12px;
  border-radius: 5px;
  font-size: 11.5px;
  font-weight: 500;
  transition: background var(--dur-1), color var(--dur-1), border-color var(--dur-1);
}

.composer-btn.is-ghost {
  border: 1px solid var(--line);
  color: var(--ink-2);
}

.composer-btn.is-ghost:hover {
  border-color: var(--line-2);
  color: var(--ink);
}

.composer-btn.is-primary {
  background: var(--accent);
  color: #fff;
}

.composer-btn.is-primary:hover:not(:disabled) {
  background: var(--accent-2);
}

.composer-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
