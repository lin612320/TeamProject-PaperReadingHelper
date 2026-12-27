<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { listKnowledgeBases, getPapers } from '../api/papers'
import { useToast } from '../composables/useToast'

// #178 问答栏 @ 多文献选择：一级知识库 → 二级同库文献，多选最多 max 篇。
// 契约 at_scope：一次只能在一个库内选，不支持跨库混选。
const props = defineProps({
  selected: { type: Array, default: () => [] },
  open: { type: Boolean, default: false },
  currentPaperId: { type: Number, default: null },
  max: { type: Number, default: 5 },
})
const emit = defineEmits(['update:selected', 'close'])

const toast = useToast()

const level = ref('kb') // 'kb' | 'papers'
const kbList = ref([])
const kbLoaded = ref(false)
const kbError = ref('')
const browseKb = ref(null) // { id, name }
const paperList = ref([])
const paperTotal = ref(0)
const loadingPapers = ref(false)
const paperError = ref('')
let paperEpoch = 0

// 当前选择所属的库：一旦选了文章，scope 就锁定在第一篇所在的库
const scopeKbId = computed(() => (props.selected.length ? props.selected[0].kbId : null))
const scopeKbName = computed(() => {
  if (scopeKbId.value == null) return ''
  const kb = kbList.value.find((k) => String(k.id) === String(scopeKbId.value))
  return kb?.name || ''
})
// 正在浏览的库与已选 scope 不一致 → 禁止再选（跨库混选）
const crossKbBlocked = computed(
  () =>
    scopeKbId.value != null &&
    browseKb.value != null &&
    String(browseKb.value.id) !== String(scopeKbId.value)
)
const atMax = computed(() => props.selected.length >= props.max)
const truncated = computed(() => paperTotal.value > paperList.value.length)

function isSelected(id) {
  return props.selected.some((p) => String(p.id) === String(id))
}

function emitSelected(next) {
  emit('update:selected', next)
}

function togglePaper(paper) {
  if (!paper) return
  const id = String(paper.id)

  if (isSelected(id)) {
    emitSelected(props.selected.filter((p) => String(p.id) !== id))
    return
  }

  if (crossKbBlocked.value) {
    toast.error(`已在「${scopeKbName.value}」选了文章，不支持跨库混选`)
    return
  }
  if (atMax.value) {
    toast.error(`最多只能选 ${props.max} 篇`)
    return
  }
  if (paper.parseStatus !== 'ready') {
    toast.error('该文献尚未解析完成，暂不能用于问答')
    return
  }

  emitSelected([
    ...props.selected,
    { id: paper.id, title: paper.title || '未命名文献', kbId: browseKb.value?.id ?? null },
  ])
}

function removeSelected(id) {
  emitSelected(props.selected.filter((p) => String(p.id) !== String(id)))
}

function clearSelection() {
  emitSelected([])
}

async function loadKbs() {
  kbError.value = ''
  try {
    kbList.value = await listKnowledgeBases()
    kbLoaded.value = true
    // 已有选择时直接定位到其所在库，方便继续选 / 移除
    if (props.selected.length > 0 && scopeKbId.value != null) {
      const kb = kbList.value.find((k) => String(k.id) === String(scopeKbId.value))
      if (kb) enterKb(kb)
    }
  } catch (error) {
    kbError.value = error.message || '知识库加载失败'
  }
}

async function enterKb(kb) {
  browseKb.value = kb
  level.value = 'papers'
  paperError.value = ''
  paperList.value = []
  paperTotal.value = 0
  loadingPapers.value = true
  const epoch = ++paperEpoch
  try {
    const { items, total } = await getPapers(1, 100, kb.id)
    if (epoch !== paperEpoch) return
    paperList.value = items || []
    paperTotal.value = total || 0
  } catch (error) {
    if (epoch !== paperEpoch) return
    paperError.value = error.message || '文献列表加载失败'
  } finally {
    if (epoch === paperEpoch) loadingPapers.value = false
  }
}

function backToKbs() {
  level.value = 'kb'
  paperEpoch += 1 // 作废在途的文献请求
  loadingPapers.value = false
}

function close() {
  emit('close')
}

watch(
  () => props.open,
  (v) => {
    if (v) {
      if (!kbLoaded.value) loadKbs()
      document.addEventListener('keydown', onDocKeydown)
    } else {
      document.removeEventListener('keydown', onDocKeydown)
    }
  }
)

function onDocKeydown(e) {
  if (e.key === 'Escape') {
    e.preventDefault()
    close()
  }
}

// 已有选择但组件刚挂载（如刷新后）：不主动加载，等打开时再拉
onBeforeUnmount(() => {
  paperEpoch += 1
  document.removeEventListener('keydown', onDocKeydown)
})
</script>

<template>
  <div v-if="open" class="qa-picker" @keydown.esc.prevent="close">
    <div class="picker-head">
      <span class="picker-title">选择参考文献</span>
      <span class="picker-hint">同一知识库内，最多 {{ max }} 篇</span>
      <button class="picker-close" type="button" aria-label="关闭" @click="close">×</button>
    </div>

    <!-- 已选标签：打开面板时也显示一份，便于直接移除 -->
    <div v-if="selected.length > 0" class="picker-tags">
      <span
        v-for="p in selected"
        :key="p.id"
        class="picker-tag"
        :title="p.title"
      >
        <span class="picker-tag-name">{{ p.title }}</span>
        <button
          class="picker-tag-x"
          type="button"
          aria-label="移除"
          @click="removeSelected(p.id)"
        >×</button>
      </span>
      <button class="picker-clear" type="button" @click="clearSelection">清空</button>
    </div>

    <!-- 一级：知识库 -->
    <div v-if="level === 'kb'" class="picker-body">
      <p v-if="kbError" class="picker-error">{{ kbError }}</p>
      <ul v-else class="kb-options">
        <li
          v-for="kb in kbList"
          :key="kb.id"
          class="kb-option"
          :class="{ 'is-scope': String(kb.id) === String(scopeKbId) }"
        >
          <button class="kb-option-btn" type="button" @click="enterKb(kb)">
            <span class="kb-option-name">{{ kb.name }}</span>
            <span class="kb-option-count">{{ kb.paperCount ?? 0 }} 篇</span>
            <span v-if="String(kb.id) === String(scopeKbId)" class="kb-option-badge">已选</span>
          </button>
        </li>
        <li v-if="kbList.length === 0 && !kbError" class="picker-empty">暂无知识库</li>
      </ul>
    </div>

    <!-- 二级：该库文献 -->
    <div v-else class="picker-body">
      <div class="picker-subhead">
        <button class="picker-back" type="button" @click="backToKbs">‹ 返回知识库</button>
        <span class="picker-kb-name" :title="browseKb?.name">{{ browseKb?.name }}</span>
        <span class="picker-count">{{ selected.length }}/{{ max }}</span>
      </div>

      <p v-if="crossKbBlocked" class="picker-warn">
        已在「{{ scopeKbName }}」选了 {{ selected.length }} 篇，不支持跨库混选。
        <button class="picker-link" type="button" @click="clearSelection">清空后重选</button>
      </p>
      <p v-else-if="atMax" class="picker-warn">已达上限 {{ max }} 篇，可移除后再选。</p>

      <p v-if="paperError" class="picker-error">{{ paperError }}</p>
      <p v-else-if="loadingPapers" class="picker-empty">加载中…</p>
      <ul v-else class="paper-options">
        <li
          v-for="paper in paperList"
          :key="paper.id"
          class="paper-option"
          :class="{
            'is-selected': isSelected(paper.id),
            'is-disabled': !isSelected(paper.id) && (crossKbBlocked || atMax || paper.parseStatus !== 'ready'),
          }"
        >
          <button
            class="paper-option-btn"
            type="button"
            :disabled="!isSelected(paper.id) && (crossKbBlocked || atMax || paper.parseStatus !== 'ready')"
            @click="togglePaper(paper)"
          >
            <span class="paper-check" aria-hidden="true">{{ isSelected(paper.id) ? '✓' : '' }}</span>
            <span class="paper-name" :title="paper.title">{{ paper.title || '未命名文献' }}</span>
            <span v-if="paper.parseStatus !== 'ready'" class="paper-state">解析中</span>
            <span v-else-if="String(paper.id) === String(currentPaperId)" class="paper-state">当前</span>
          </button>
        </li>
        <li v-if="paperList.length === 0 && !paperError && !loadingPapers" class="picker-empty">
          该库暂无文献
        </li>
      </ul>
      <p v-if="truncated" class="picker-foot">该库文献较多，仅显示最近 100 篇</p>
    </div>
  </div>
</template>

<style scoped>
.qa-picker {
  display: flex;
  flex-direction: column;
  flex: none;
  max-height: 46vh;
  border-bottom: 1px solid var(--line);
  background: var(--paper);
  overflow: hidden;
}

.picker-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
  padding: 8px 12px 6px;
}

.picker-title {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink);
}

.picker-hint {
  font-size: 10px;
  color: var(--ink-3);
}

.picker-close {
  margin-left: auto;
  width: 20px;
  height: 20px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: var(--ink-3);
  font-size: 15px;
  line-height: 1;
  cursor: pointer;
}

.picker-close:hover {
  background: var(--line);
  color: var(--ink);
}

.picker-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  flex: none;
  padding: 0 12px 8px;
}

.picker-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  max-width: 100%;
  height: 22px;
  padding: 0 4px 0 8px;
  border: 1px solid var(--accent);
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-size: 10.5px;
}

.picker-tag-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 150px;
}

.picker-tag-x {
  border: 0;
  background: transparent;
  color: inherit;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
  opacity: 0.75;
}

.picker-tag-x:hover {
  opacity: 1;
}

.picker-clear {
  border: 0;
  background: transparent;
  color: var(--ink-3);
  font-size: 10.5px;
  text-decoration: underline;
  cursor: pointer;
}

.picker-clear:hover {
  color: var(--accent-2);
}

.picker-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 0 8px 10px;
}

.kb-options,
.paper-options {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
}

.kb-option-btn,
.paper-option-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px 8px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: var(--ink-2);
  font-size: 11.5px;
  text-align: left;
  cursor: pointer;
  transition: background var(--dur-1) var(--ease), border-color var(--dur-1) var(--ease);
}

.kb-option-btn:hover,
.paper-option-btn:hover:not(:disabled) {
  background: var(--surface);
  border-color: var(--line);
}

.paper-option.is-selected .paper-option-btn {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent-2);
}

.paper-option.is-disabled .paper-option-btn {
  cursor: not-allowed;
  opacity: 0.5;
}

.kb-option.is-scope .kb-option-btn {
  border-color: var(--accent);
  background: var(--accent-soft);
}

.kb-option-name {
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kb-option-count {
  margin-left: auto;
  font-family: var(--mono);
  font-size: 10px;
  color: var(--ink-3);
}

.kb-option-badge {
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--accent);
  color: #fff;
  font-size: 9.5px;
}

.picker-subhead {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 4px 6px;
}

.picker-back {
  border: 0;
  background: transparent;
  color: var(--accent-2);
  font-size: 11px;
  cursor: pointer;
  flex: none;
}

.picker-back:hover {
  text-decoration: underline;
}

.picker-kb-name {
  flex: 1;
  min-width: 0;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.picker-count {
  font-family: var(--mono);
  font-size: 10.5px;
  color: var(--ink-3);
  flex: none;
}

.paper-check {
  display: inline-grid;
  place-items: center;
  width: 14px;
  height: 14px;
  border: 1px solid var(--line-2);
  border-radius: 3px;
  background: var(--paper);
  color: #fff;
  font-size: 10px;
  flex: none;
}

.paper-option.is-selected .paper-check {
  background: var(--accent);
  border-color: var(--accent);
}

.paper-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.paper-state {
  flex: none;
  font-size: 9.5px;
  color: var(--ink-3);
  border: 1px solid var(--line);
  border-radius: 2px;
  padding: 0 5px;
}

.picker-warn,
.picker-error {
  margin: 0 4px 6px;
  padding: 6px 8px;
  border-radius: 4px;
  font-size: 10.5px;
}

.picker-warn {
  background: var(--amber-soft);
  color: var(--amber);
}

.picker-error {
  background: var(--danger-soft);
  color: var(--danger);
}

.picker-empty {
  padding: 14px 8px;
  text-align: center;
  font-size: 11px;
  color: var(--ink-3);
}

.picker-foot {
  margin: 6px 4px 0;
  font-size: 9.5px;
  color: var(--ink-3);
  text-align: center;
}

.picker-link {
  border: 0;
  background: transparent;
  color: inherit;
  text-decoration: underline;
  cursor: pointer;
  font-size: inherit;
}
</style>