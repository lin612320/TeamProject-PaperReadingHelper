<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { BOOKMARK_STYLES, getBookmarkStyle } from '../constants/readerMarks'

const props = defineProps({
  bookmarks: { type: Array, default: () => [] },
  currentPage: { type: Number, default: 1 },
  disabled: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
  immersive: { type: Boolean, default: false },
  open: { type: Boolean, default: false },
})

const emit = defineEmits(['update:open', 'add', 'update', 'delete', 'jump'])

const rootEl = ref(null)
const nameInput = ref(null)
const draftTitle = ref('')
const draftStyle = ref('ribbon')

const editingId = ref(null)
const editTitle = ref('')
const editStyle = ref('ribbon')

const currentPageBookmarks = computed(() =>
  props.bookmarks.filter((b) => Number(b.page) === Number(props.currentPage))
)
const activePageStyle = computed(() =>
  currentPageBookmarks.value.length > 0
    ? getBookmarkStyle(currentPageBookmarks.value[0].style)
    : null
)

function setOpen(next) {
  emit('update:open', next)
}

function toggleOpen() {
  if (props.disabled) return
  setOpen(!props.open)
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      editingId.value = null
      nextTick(() => nameInput.value?.focus())
    }
  }
)

function submitAdd() {
  if (props.saving || props.disabled) return
  emit('add', {
    title: draftTitle.value.trim(),
    style: draftStyle.value,
    onDone: (ok) => {
      if (ok) draftTitle.value = ''
    },
  })
}

function startEdit(bm) {
  editingId.value = bm.id
  editTitle.value = bm.title || ''
  editStyle.value = bm.style || 'ribbon'
}

function cancelEdit() {
  editingId.value = null
  editTitle.value = ''
}

function saveEdit(bm) {
  emit('update', {
    id: bm.id,
    title: editTitle.value.trim() || `第 ${bm.page} 页`,
    style: editStyle.value,
  })
  editingId.value = null
}

function handleJump(bm) {
  emit('jump', bm)
  setOpen(false)
}

function handleOutsidePointerDown(event) {
  if (!props.open) return
  if (rootEl.value && !rootEl.value.contains(event.target)) {
    setOpen(false)
  }
}

function handleKeydown(event) {
  if (event.key === 'Escape' && props.open) {
    event.stopPropagation()
    setOpen(false)
  }
}

onMounted(() => {
  document.addEventListener('pointerdown', handleOutsidePointerDown)
  document.addEventListener('keydown', handleKeydown, true)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleOutsidePointerDown)
  document.removeEventListener('keydown', handleKeydown, true)
})
</script>

<template>
  <div ref="rootEl" class="bookmark-wrap" :class="{ 'is-immersive': immersive }">
    <button
      class="bm-trigger"
      type="button"
      :class="{ 'is-open': open, 'has-current': !!activePageStyle }"
      :disabled="disabled"
      :aria-expanded="open"
      :title="activePageStyle ? `本页已有书签（共 ${bookmarks.length} 个）` : '添加或跳转书签'"
      aria-label="书签"
      @click="toggleOpen"
    >
      <svg
        viewBox="0 0 24 24"
        class="bm-trigger-icon"
        :style="activePageStyle ? { color: activePageStyle.color } : undefined"
        aria-hidden="true"
      >
        <path
          :d="activePageStyle ? activePageStyle.path : BOOKMARK_STYLES[0].path"
          :fill="activePageStyle && !activePageStyle.strokeOnly ? 'currentColor' : 'none'"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
      <span class="bm-trigger-label">书签</span>
      <span v-if="bookmarks.length > 0" class="bm-count">{{ bookmarks.length }}</span>
    </button>

    <transition name="bm-pop">
      <section
        v-if="open"
        class="bookmark-popover"
        role="dialog"
        aria-label="书签管理"
        @click.stop
      >
        <header class="bm-head">
          <div class="bm-head-left">
            <strong class="bm-title">书签</strong>
            <span class="bm-cur-page">第 {{ currentPage }} 页</span>
          </div>
          <button
            type="button"
            class="bm-close"
            aria-label="关闭书签面板"
            @click="setOpen(false)"
          >×</button>
        </header>

        <!-- 添加书签 -->
        <form class="bm-creator" @submit.prevent="submitAdd">
          <span class="bm-label">选择样式</span>
          <div class="bm-styles" role="radiogroup" aria-label="书签样式">
            <button
              v-for="style in BOOKMARK_STYLES"
              :key="style.id"
              type="button"
              class="bm-style-btn"
              :class="{ 'is-selected': draftStyle === style.id }"
              :style="{
                '--bm-color': style.color,
                '--bm-soft': style.softBg,
              }"
              :aria-checked="draftStyle === style.id"
              role="radio"
              :title="style.label"
              @click="draftStyle = style.id"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path
                  :d="style.path"
                  :fill="style.strokeOnly ? 'none' : 'currentColor'"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
              <span>{{ style.label.slice(0, 2) }}</span>
            </button>
          </div>

          <div class="bm-input-row">
            <input
              ref="nameInput"
              v-model="draftTitle"
              type="text"
              class="bm-name-input"
              maxlength="60"
              :placeholder="`命名书签（留空默认「第 ${currentPage} 页」）`"
              aria-label="书签名称"
            />
            <button type="submit" class="bm-add-btn" :disabled="saving">
              {{ saving ? '添加中' : '添加' }}
            </button>
          </div>
        </form>

        <!-- 已有书签列表 -->
        <div class="bm-list-wrap">
          <div class="bm-list-head">
            <span>本文书签</span>
            <span class="bm-list-num">{{ bookmarks.length }} 条</span>
          </div>

          <div v-if="bookmarks.length === 0" class="bm-empty">
            暂无书签，选择样式并命名即可记录当前位置，下次阅读可一键跳转。
          </div>

          <ul v-else class="bm-list">
            <li
              v-for="bm in bookmarks"
              :key="bm.id"
              class="bm-item"
              :class="{ 'is-current': Number(bm.page) === Number(currentPage) }"
            >
              <template v-if="editingId === bm.id">
                <div class="bm-edit-box">
                  <div class="bm-edit-styles">
                    <button
                      v-for="style in BOOKMARK_STYLES"
                      :key="style.id"
                      type="button"
                      class="bm-mini-style"
                      :class="{ 'is-selected': editStyle === style.id }"
                      :style="{ '--bm-color': style.color, '--bm-soft': style.softBg }"
                      :title="style.label"
                      @click="editStyle = style.id"
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path
                          :d="style.path"
                          :fill="style.strokeOnly ? 'none' : 'currentColor'"
                          stroke="currentColor"
                          stroke-width="1.8"
                          stroke-linecap="round"
                          stroke-linejoin="round"
                        />
                      </svg>
                    </button>
                  </div>
                  <input
                    v-model="editTitle"
                    type="text"
                    class="bm-edit-input"
                    maxlength="60"
                    @keydown.enter.prevent="saveEdit(bm)"
                    @keydown.esc.stop="cancelEdit"
                  />
                  <div class="bm-edit-actions">
                    <button type="button" class="bm-txt-btn" @click="cancelEdit">取消</button>
                    <button type="button" class="bm-txt-btn is-primary" @click="saveEdit(bm)">保存</button>
                  </div>
                </div>
              </template>

              <template v-else>
                <button
                  type="button"
                  class="bm-jump-btn"
                  :title="`跳转到第 ${bm.page} 页：${bm.title}`"
                  @click="handleJump(bm)"
                >
                  <span
                    class="bm-item-icon"
                    :style="{
                      color: getBookmarkStyle(bm.style).color,
                      background: getBookmarkStyle(bm.style).softBg,
                    }"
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
                  </span>
                  <span class="bm-item-info">
                    <span class="bm-item-title">{{ bm.title }}</span>
                    <span class="bm-item-meta">
                      第 {{ bm.page }} 页
                      <template v-if="Number(bm.page) === Number(currentPage)"> · 当前页</template>
                    </span>
                  </span>
                </button>
                <div class="bm-item-ops">
                  <button
                    type="button"
                    class="bm-op-btn"
                    title="编辑书签"
                    aria-label="编辑书签"
                    @click.stop="startEdit(bm)"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
                    </svg>
                  </button>
                  <button
                    type="button"
                    class="bm-op-btn is-danger"
                    title="删除书签"
                    aria-label="删除书签"
                    @click.stop="$emit('delete', bm.id)"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M6 6l12 12M18 6L6 18" />
                    </svg>
                  </button>
                </div>
              </template>
            </li>
          </ul>
        </div>
      </section>
    </transition>
  </div>
</template>

<style scoped>
.bookmark-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.bm-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-width: 32px;
  height: 32px;
  padding: 0 8px;
  border-radius: 6px;
  font-size: 12px;
  color: inherit;
  white-space: nowrap;
  transition: background var(--dur-1), color var(--dur-1);
}

.bm-trigger:hover:not(:disabled) {
  background: var(--paper-deep);
  color: var(--ink);
}

.bm-trigger.is-open {
  background: var(--accent-soft);
  color: var(--accent-2);
}

.bm-trigger:disabled {
  cursor: not-allowed;
  opacity: 0.4;
}

.bm-trigger-icon {
  width: 16px;
  height: 16px;
  flex: none;
}

.bm-count {
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-family: var(--mono);
  font-size: 10px;
  line-height: 16px;
  text-align: center;
}

.is-immersive .bm-trigger:hover:not(:disabled),
.is-immersive .bm-trigger.is-open {
  background: #ffffff26;
  color: #fff;
}

.is-immersive .bm-trigger-label {
  display: none;
}

.is-immersive .bm-count {
  background: #ffffff24;
  color: #fff;
}

@media (max-width: 1180px) {
  .bm-trigger-label {
    display: none;
  }
}

/* ---------------- 弹出面板 ---------------- */
.bookmark-popover {
  position: absolute;
  top: calc(100% + 10px);
  right: 0;
  z-index: 80;
  width: min(326px, calc(100vw - 24px));
  border: 1px solid var(--line-2);
  border-radius: var(--radius-lg);
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-2);
  text-align: left;
  overflow: hidden;
}

.is-immersive .bookmark-popover {
  top: auto;
  bottom: calc(100% + 12px);
}

.bm-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 11px 14px;
  border-bottom: 1px solid var(--line);
  background: var(--paper);
}

.bm-head-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.bm-title {
  font-family: var(--serif);
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
}

.bm-cur-page {
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-family: var(--mono);
  font-size: 10px;
}

.bm-close {
  width: 24px;
  height: 24px;
  border-radius: 5px;
  color: var(--ink-3);
  font-size: 18px;
  line-height: 1;
}

.bm-close:hover {
  background: var(--paper-deep);
  color: var(--ink);
}

/* 添加区 */
.bm-creator {
  padding: 12px 14px;
  border-bottom: 1px solid var(--line);
}

.bm-label {
  display: block;
  margin-bottom: 7px;
  font-family: var(--mono);
  font-size: 10px;
  letter-spacing: 0.08em;
  color: var(--ink-3);
}

.bm-styles {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 6px;
  margin-bottom: 10px;
}

.bm-style-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  padding: 6px 2px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--paper);
  color: var(--bm-color);
  font-size: 10px;
  transition: border-color var(--dur-1), background var(--dur-1), transform var(--dur-1);
}

.bm-style-btn svg {
  width: 15px;
  height: 15px;
}

.bm-style-btn span {
  color: var(--ink-2);
  font-size: 10px;
}

.bm-style-btn:hover {
  border-color: var(--bm-color);
  background: var(--bm-soft);
}

.bm-style-btn.is-selected {
  border-color: var(--bm-color);
  background: var(--bm-soft);
  box-shadow: 0 0 0 1px var(--bm-color);
}

.bm-style-btn.is-selected span {
  color: var(--bm-color);
  font-weight: 600;
}

.bm-input-row {
  display: flex;
  gap: 7px;
}

.bm-name-input {
  flex: 1;
  min-width: 0;
  height: 32px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--paper);
  color: var(--ink);
  font-size: 12px;
  outline: none;
  transition: border-color var(--dur-1);
}

.bm-name-input:focus {
  border-color: var(--accent);
  background: var(--surface);
}

.bm-add-btn {
  flex: none;
  height: 32px;
  padding: 0 13px;
  border-radius: 6px;
  background: var(--accent);
  color: #fff;
  font-size: 12px;
  font-weight: 500;
  transition: background var(--dur-1);
}

.bm-add-btn:hover:not(:disabled) {
  background: var(--accent-2);
}

.bm-add-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* 列表区 */
.bm-list-wrap {
  padding: 10px 14px 12px;
}

.bm-list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 11px;
  color: var(--ink-3);
}

.bm-list-num {
  font-family: var(--mono);
  font-size: 10px;
}

.bm-empty {
  padding: 16px 8px;
  border: 1px dashed var(--line);
  border-radius: 6px;
  color: var(--ink-3);
  font-size: 11.5px;
  line-height: 1.6;
  text-align: center;
}

.bm-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
  max-height: 250px;
  overflow-y: auto;
}

.bm-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 6px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: var(--paper);
  transition: border-color var(--dur-1), background var(--dur-1);
}

.bm-item:hover {
  border-color: var(--line);
  background: var(--surface);
}

.bm-item.is-current {
  border-color: var(--line-2);
  background: var(--surface);
}

.bm-jump-btn {
  display: flex;
  align-items: center;
  gap: 9px;
  flex: 1;
  min-width: 0;
  text-align: left;
}

.bm-item-icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: 6px;
}

.bm-item-icon svg {
  width: 15px;
  height: 15px;
}

.bm-item-info {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.bm-item-title {
  overflow: hidden;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--ink);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bm-item-meta {
  font-family: var(--mono);
  font-size: 10px;
  color: var(--ink-3);
}

.bm-item-ops {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  flex: none;
}

.bm-op-btn {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 5px;
  color: var(--ink-3);
}

.bm-op-btn svg {
  width: 13px;
  height: 13px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.bm-op-btn:hover {
  background: var(--paper-deep);
  color: var(--ink);
}

.bm-op-btn.is-danger:hover {
  background: var(--danger-soft);
  color: var(--danger);
}

/* 行内编辑 */
.bm-edit-box {
  display: flex;
  flex-direction: column;
  gap: 7px;
  width: 100%;
  padding: 4px 2px;
}

.bm-edit-styles {
  display: flex;
  gap: 5px;
}

.bm-mini-style {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border: 1px solid var(--line);
  border-radius: 5px;
  background: var(--surface);
  color: var(--bm-color);
}

.bm-mini-style svg {
  width: 14px;
  height: 14px;
}

.bm-mini-style.is-selected {
  border-color: var(--bm-color);
  background: var(--bm-soft);
  box-shadow: 0 0 0 1px var(--bm-color);
}

.bm-edit-input {
  width: 100%;
  height: 28px;
  padding: 0 8px;
  border: 1px solid var(--line-2);
  border-radius: 5px;
  background: var(--surface);
  color: var(--ink);
  font-size: 12px;
  outline: none;
}

.bm-edit-input:focus {
  border-color: var(--accent);
}

.bm-edit-actions {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
}

.bm-txt-btn {
  padding: 3px 9px;
  border-radius: 4px;
  font-size: 11px;
  color: var(--ink-3);
}

.bm-txt-btn:hover {
  background: var(--paper-deep);
  color: var(--ink);
}

.bm-txt-btn.is-primary {
  background: var(--accent);
  color: #fff;
}

.bm-txt-btn.is-primary:hover {
  background: var(--accent-2);
}

.bm-pop-enter-active,
.bm-pop-leave-active {
  transition: opacity var(--dur-1) var(--ease), transform var(--dur-1) var(--ease);
}

.bm-pop-enter-from,
.bm-pop-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

.is-immersive .bm-pop-enter-from,
.is-immersive .bm-pop-leave-to {
  transform: translateY(4px);
}
</style>
