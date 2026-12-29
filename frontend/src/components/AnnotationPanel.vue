<script setup>
import { computed, ref } from 'vue'
import { HIGHLIGHT_COLORS, getHighlightColor, formatMarkTime } from '../constants/readerMarks'

const props = defineProps({
  annotations: { type: Array, default: () => [] },
  activeId: { type: [String, Number], default: null },
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['jump', 'update', 'delete'])

const colorFilter = ref('all')
const editingId = ref(null)
const editContent = ref('')
const editColor = ref('yellow')

const colorCounts = computed(() => {
  const counts = {}
  for (const item of props.annotations) {
    const c = item.color || 'yellow'
    counts[c] = (counts[c] || 0) + 1
  }
  return counts
})

const filteredAnnotations = computed(() => {
  if (colorFilter.value === 'all') return props.annotations
  return props.annotations.filter((item) => (item.color || 'yellow') === colorFilter.value)
})

function startEdit(item) {
  editingId.value = item.id
  editContent.value = item.content || ''
  editColor.value = item.color || 'yellow'
}

function cancelEdit() {
  editingId.value = null
  editContent.value = ''
}

function saveEdit(item) {
  emit('update', {
    id: item.id,
    content: editContent.value.trim(),
    color: editColor.value,
  })
  editingId.value = null
}
</script>

<template>
  <div class="ann-panel">
    <!-- 颜色筛选条 -->
    <div class="ann-toolbar">
      <div class="ann-filters" role="group" aria-label="按高亮颜色筛选批注">
        <button
          type="button"
          class="ann-filter-chip"
          :class="{ 'is-active': colorFilter === 'all' }"
          @click="colorFilter = 'all'"
        >
          全部 <span>{{ annotations.length }}</span>
        </button>
        <button
          v-for="c in HIGHLIGHT_COLORS"
          :key="c.id"
          type="button"
          class="ann-color-chip"
          :class="{ 'is-active': colorFilter === c.id, 'is-empty': !colorCounts[c.id] }"
          :title="`${c.label}（${colorCounts[c.id] || 0}）`"
          :aria-label="`筛选${c.label}批注`"
          @click="colorFilter = colorFilter === c.id ? 'all' : c.id"
        >
          <i class="ann-color-dot" :style="{ background: c.swatch, borderColor: c.border }"></i>
          <span v-if="colorCounts[c.id]">{{ colorCounts[c.id] }}</span>
        </button>
      </div>
    </div>

    <!-- 加载态 -->
    <div v-if="loading && annotations.length === 0" class="ann-empty">
      <p class="ann-empty-sub">正在加载批注…</p>
    </div>

    <!-- 批注列表 -->
    <div v-else-if="filteredAnnotations.length > 0" class="ann-list">
      <article
        v-for="item in filteredAnnotations"
        :key="item.id"
        :data-annotation-id="item.id"
        class="ann-card"
        :class="{ 'is-active': String(item.id) === String(activeId) }"
      >
        <header class="ann-card-head">
          <button
            type="button"
            class="ann-page-badge"
            :style="{
              '--ann-border': getHighlightColor(item.color).border,
              '--ann-bg': getHighlightColor(item.color).quoteBg,
            }"
            :title="`跳转到第 ${item.page} 页`"
            @click="$emit('jump', item)"
          >
            <i class="ann-badge-dot" :style="{ background: getHighlightColor(item.color).swatch }"></i>
            第 {{ item.page }} 页
          </button>
          <span v-if="item.createdAt" class="ann-time">{{ formatMarkTime(item.createdAt) }}</span>
          <div class="ann-card-ops">
            <button
              type="button"
              class="ann-op"
              title="编辑批注"
              aria-label="编辑批注"
              @click="startEdit(item)"
            >编辑</button>
            <button
              type="button"
              class="ann-op is-danger"
              title="删除批注"
              aria-label="删除批注"
              @click="$emit('delete', item.id)"
            >删除</button>
          </div>
        </header>

        <!-- 原句：点击直接跳转到 PDF 原文位置 -->
        <button
          type="button"
          class="ann-quote"
          :style="{
            borderLeftColor: getHighlightColor(item.color).border,
            background: getHighlightColor(item.color).quoteBg,
          }"
          title="点击跳转到原文位置"
          @click="$emit('jump', item)"
        >
          <span class="ann-quote-text">{{ item.quote }}</span>
          <span class="ann-quote-jump" aria-hidden="true">定位原文 ↗</span>
        </button>

        <!-- 编辑态 -->
        <div v-if="editingId === item.id" class="ann-editor">
          <div class="ann-edit-colors">
            <button
              v-for="c in HIGHLIGHT_COLORS"
              :key="c.id"
              type="button"
              class="ann-edit-swatch"
              :class="{ 'is-selected': editColor === c.id }"
              :style="{ background: c.swatch, borderColor: editColor === c.id ? c.border : 'transparent' }"
              :title="c.label"
              @click="editColor = c.id"
            ></button>
          </div>
          <textarea
            v-model="editContent"
            class="ann-edit-textarea"
            rows="3"
            maxlength="4000"
            placeholder="补充批注内容…"
            @keydown.ctrl.enter.prevent="saveEdit(item)"
            @keydown.meta.enter.prevent="saveEdit(item)"
            @keydown.esc.stop="cancelEdit"
          ></textarea>
          <div class="ann-edit-actions">
            <button type="button" class="ann-edit-btn" @click="cancelEdit">取消</button>
            <button type="button" class="ann-edit-btn is-primary" @click="saveEdit(item)">保存</button>
          </div>
        </div>

        <!-- 批注内容展示 -->
        <div v-else class="ann-content-wrap">
          <p v-if="item.content" class="ann-content">{{ item.content }}</p>
          <p v-else class="ann-content is-empty" @click="startEdit(item)">
            仅高亮标记，点击添加批注内容…
          </p>
        </div>
      </article>
    </div>

    <!-- 空态 -->
    <div v-else class="ann-empty">
      <p class="ann-empty-title">
        {{ annotations.length === 0 ? '暂无批注' : '该颜色下暂无批注' }}
      </p>
      <p class="ann-empty-sub">
        {{
          annotations.length === 0
            ? '在左侧论文中滑动选中文字，点击「批注」即可选择高亮颜色并写下笔记。'
            : '切换其他高亮颜色或点击「全部」查看全部批注。'
        }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.ann-panel {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.ann-toolbar {
  flex: none;
  padding: 9px 14px;
  border-bottom: 1px solid var(--line);
  background: var(--paper);
}

.ann-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
}

.ann-filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 24px;
  padding: 0 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface);
  color: var(--ink-2);
  font-size: 11px;
  transition: border-color var(--dur-1), background var(--dur-1), color var(--dur-1);
}

.ann-filter-chip span {
  font-family: var(--mono);
  font-size: 10px;
  opacity: 0.7;
}

.ann-filter-chip.is-active {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent-2);
  font-weight: 500;
}

.ann-color-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 24px;
  padding: 0 7px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface);
  font-family: var(--mono);
  font-size: 10px;
  color: var(--ink-2);
  transition: border-color var(--dur-1), opacity var(--dur-1), transform var(--dur-1);
}

.ann-color-chip.is-empty {
  opacity: 0.52;
}

.ann-color-chip:hover {
  opacity: 1;
  border-color: var(--line-2);
}

.ann-color-chip.is-active {
  opacity: 1;
  border-color: var(--ink);
  background: var(--paper-deep);
}

.ann-color-dot {
  width: 10px;
  height: 10px;
  border: 1px solid;
  border-radius: 50%;
}

/* 列表 */
.ann-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 10px;
  min-height: 0;
  padding: 12px 14px 16px;
  overflow-y: auto;
}

.ann-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 11px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--paper);
  transition: border-color var(--dur-1), box-shadow var(--dur-1), background var(--dur-1);
}

.ann-card:hover {
  border-color: var(--line-2);
  background: var(--surface);
}

.ann-card.is-active {
  border-color: var(--accent);
  background: var(--surface);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.ann-card-head {
  display: flex;
  align-items: center;
  gap: 6px;
}

.ann-page-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 7px;
  border: 1px solid var(--ann-border);
  border-radius: 999px;
  background: var(--ann-bg);
  color: var(--ink);
  font-family: var(--mono);
  font-size: 9.5px;
  line-height: 1.4;
}

.ann-page-badge:hover {
  filter: brightness(0.96);
}

.ann-badge-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.ann-time {
  font-family: var(--mono);
  font-size: 9.5px;
  color: var(--ink-3);
}

.ann-card-ops {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
}

.ann-op {
  padding: 2px 5px;
  border-radius: 4px;
  font-size: 10.5px;
  color: var(--ink-3);
}

.ann-op:hover {
  background: var(--paper-deep);
  color: var(--ink);
}

.ann-op.is-danger:hover {
  background: var(--danger-soft);
  color: var(--danger);
}

/* 原句块（可点击跳转） */
.ann-quote {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  padding: 7px 9px;
  border-left: 3px solid;
  border-radius: 0 6px 6px 0;
  text-align: left;
  transition: filter var(--dur-1), transform var(--dur-1);
}

.ann-quote:hover {
  filter: brightness(0.96);
}

.ann-quote-text {
  font-family: var(--serif);
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--ink);
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.ann-quote-jump {
  align-self: flex-end;
  font-family: var(--mono);
  font-size: 9.5px;
  color: var(--ink-3);
  opacity: 0.78;
}

.ann-quote:hover .ann-quote-jump {
  color: var(--accent-2);
  opacity: 1;
}

/* 批注正文 */
.ann-content-wrap {
  padding: 0 2px;
}

.ann-content {
  margin: 0;
  font-size: 12px;
  line-height: 1.65;
  color: var(--ink-2);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.ann-content.is-empty {
  color: var(--ink-3);
  font-size: 11px;
  font-style: italic;
  cursor: pointer;
}

.ann-content.is-empty:hover {
  color: var(--accent);
}

/* 行内编辑 */
.ann-editor {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.ann-edit-colors {
  display: flex;
  align-items: center;
  gap: 6px;
}

.ann-edit-swatch {
  width: 18px;
  height: 18px;
  border: 2px solid transparent;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1px rgb(0 0 0 / 12%);
}

.ann-edit-swatch.is-selected {
  transform: scale(1.12);
}

.ann-edit-textarea {
  width: 100%;
  padding: 7px 9px;
  border: 1px solid var(--line-2);
  border-radius: 6px;
  background: var(--surface);
  color: var(--ink);
  font-size: 12px;
  line-height: 1.55;
  resize: vertical;
  outline: none;
}

.ann-edit-textarea:focus {
  border-color: var(--accent);
}

.ann-edit-actions {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
}

.ann-edit-btn {
  height: 26px;
  padding: 0 10px;
  border-radius: 4px;
  font-size: 11px;
  color: var(--ink-3);
}

.ann-edit-btn:hover {
  background: var(--paper-deep);
  color: var(--ink);
}

.ann-edit-btn.is-primary {
  background: var(--accent);
  color: #fff;
}

.ann-edit-btn.is-primary:hover {
  background: var(--accent-2);
}

/* 空态 */
.ann-empty {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 24px;
  text-align: center;
}

.ann-empty-title {
  font-family: var(--serif);
  font-size: 15px;
  color: var(--ink-2);
}

.ann-empty-sub {
  font-size: 11px;
  line-height: 1.65;
  color: var(--ink-3);
}
</style>
