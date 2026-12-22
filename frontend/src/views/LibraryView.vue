<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import {
  getPapers,
  getPaper,
  getParseFailureInfo,
  listKnowledgeBases,
  createKnowledgeBase,
  renameKnowledgeBase,
  deleteKnowledgeBase,
} from '../api/papers'
import { useToast } from '../composables/useToast'

const toast = useToast()

const papers = ref([])
const total = ref(0)
const loading = ref(false)
const errorMessage = ref('')
const refreshing = ref(false)

// 设计稿里的搜索 + 状态筛选
const searchQuery = ref('')
const statusFilter = ref('all')

// #157 知识库：selectedKb='' 表示全部文献；其余为某库 id（统一用字符串比较）
const kbList = ref([])
const selectedKb = ref('')
const showNewKb = ref(false)
const newKbName = ref('')
const kbBusy = ref(false)

let pollTimer = null
let requestInProgress = false

// 格式化上传时间
function formatDate(value) {
  if (!value) return '未知'

  const date = new Date(value)

  if (Number.isNaN(date.getTime())) return '未知'

  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

// 卡片封面用：MM-DD
function shortDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const mm = String(date.getMonth() + 1).padStart(2, '0')
  const dd = String(date.getDate()).padStart(2, '0')
  return `${mm}-${dd}`
}

// 卡片 meta 用：HH:mm
function shortTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
  })
}

// 将后端状态转换为用户能看懂的文字
function statusText(status) {
  const statusMap = {
    pending: '等待解析',
    parsing: '正在解析',
    ready: '解析完成',
    failed: '解析失败',
  }

  return statusMap[status] || '状态未知'
}

// 将后端 parseError 翻译成卡片上展示的失败提示
function failureInfo(paper) {
  return getParseFailureInfo(paper?.parseError)
}

const readyCount = computed(
  () => papers.value.filter((paper) => paper.parseStatus === 'ready').length
)

const filteredPapers = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()

  return papers.value.filter((paper) => {
    const title = (paper.title || paper.filename || '').toLowerCase()

    let matchStatus = true
    if (statusFilter.value === 'ready') {
      matchStatus = paper.parseStatus === 'ready'
    } else if (statusFilter.value === 'parsing') {
      matchStatus = ['pending', 'parsing'].includes(paper.parseStatus)
    } else if (statusFilter.value === 'failed') {
      matchStatus = paper.parseStatus === 'failed'
    }

    const matchText = !query || title.includes(query)
    return matchStatus && matchText
  })
})

// 列表接口不返回 parseError，已失败的文献需补查详情，
// 才能在卡片上展示「无文字层 / 超时」等具体原因（含刷新页面后的旧失败记录）。
async function hydrateFailedPapers() {
  const targets = papers.value.filter(
    (paper) => paper.parseStatus === 'failed' && !paper.parseError
  )

  if (targets.length === 0) return

  await Promise.all(
    targets.map(async (paper) => {
      try {
        const detail = await getPaper(paper.id)

        const index = papers.value.findIndex(
          (item) => item.id === paper.id
        )

        if (index !== -1) {
          papers.value[index] = {
            ...papers.value[index],
            ...detail,
          }
        }
      } catch (error) {
        // 单篇查询失败不影响列表展示，保留原状态即可
        console.warn(`文献 ${paper.id} 的失败原因查询失败`, error)
      }
    })
  )
}

// 加载文献列表
async function loadPapers(showLoading = true) {
  if (requestInProgress) return

  requestInProgress = true

  if (showLoading) loading.value = true

  errorMessage.value = ''

  try {
    const result = await getPapers(1, 20, selectedKb.value || null)
    papers.value = result.items
    total.value = result.total
    await hydrateFailedPapers()
  } catch (error) {
    errorMessage.value =
      error.message || '文献列表加载失败，请稍后重试'
  } finally {
    loading.value = false
    refreshing.value = false
    requestInProgress = false
  }
}

// 更新正在解析的文献状态
async function refreshParsingStatuses() {
  const unfinished = papers.value.filter((paper) =>
    ['pending', 'parsing'].includes(paper.parseStatus)
  )

  if (unfinished.length === 0) {
    stopPolling()
    return
  }

  await Promise.all(
    unfinished.map(async (paper) => {
      try {
        const detail = await getPaper(paper.id)

        const index = papers.value.findIndex(
          (item) => item.id === paper.id
        )

        if (index !== -1) {
          papers.value[index] = {
            ...papers.value[index],
            ...detail,
          }
        }
      } catch (error) {
        // 单篇状态查询失败时保留原状态，
        // 下一轮继续查询，避免影响整个列表
        console.warn(
          `文献 ${paper.id} 的解析状态查询失败`,
          error
        )
      }
    })
  )

  // 所有文献都完成或失败后停止轮询
  const hasUnfinished = papers.value.some((paper) =>
    ['pending', 'parsing'].includes(paper.parseStatus)
  )

  if (!hasUnfinished) stopPolling()
}

// 开始轮询，每 3 秒检查一次
function startPolling() {
  stopPolling()

  const hasUnfinished = papers.value.some((paper) =>
    ['pending', 'parsing'].includes(paper.parseStatus)
  )

  if (hasUnfinished) {
    pollTimer = setInterval(refreshParsingStatuses, 3000)
  }
}

function stopPolling() {
  if (pollTimer !== null) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

// —— #157 知识库 ——
async function loadKbs() {
  try {
    kbList.value = await listKnowledgeBases()
  } catch (error) {
    // 库列表加载失败不阻断文献展示，仅提示
    toast.error(error.message || '知识库列表加载失败')
  }
}

function selectKb(id) {
  if (selectedKb.value === id) return
  selectedKb.value = id
  loadPapers()
}

async function handleCreateKb() {
  const name = newKbName.value.trim()
  if (!name || kbBusy.value) return
  kbBusy.value = true
  try {
    const created = await createKnowledgeBase(name)
    await loadKbs()
    showNewKb.value = false
    newKbName.value = ''
    // 建库后自动选中新库，可直接验证「建库后出现在列表」
    if (created?.id != null) {
      selectedKb.value = String(created.id)
    }
    await loadPapers()
    toast.info(`已创建知识库「${name}」`)
  } catch (error) {
    toast.error(error.message || '创建知识库失败')
  } finally {
    kbBusy.value = false
  }
}

function cancelNewKb() {
  showNewKb.value = false
  newKbName.value = ''
}

async function handleRenameKb(kb) {
  if (kbBusy.value || kb.isDefault) return
  const next = window.prompt('知识库新名称', kb.name)
  if (next === null) return
  const name = next.trim()
  if (!name || name === kb.name) return
  kbBusy.value = true
  try {
    await renameKnowledgeBase(kb.id, name)
    await loadKbs()
    toast.info('已改名')
  } catch (error) {
    toast.error(error.message || '改名失败')
  } finally {
    kbBusy.value = false
  }
}

async function handleDeleteKb(kb) {
  if (kbBusy.value || kb.isDefault) return
  const count = kb.paperCount ?? 0
  const ok = window.confirm(
    `删除「${kb.name}」后，库内 ${count} 篇文献将移至「未分类」。确定删除？`
  )
  if (!ok) return
  kbBusy.value = true
  try {
    await deleteKnowledgeBase(kb.id)
    // 若删的是当前选中的库，切回「全部」，避免停留在已不存在的库上
    if (selectedKb.value === String(kb.id)) {
      selectedKb.value = ''
    }
    await loadKbs()
    await loadPapers()
    toast.info(`已删除知识库「${kb.name}」`)
  } catch (error) {
    toast.error(error.message || '删除失败')
  } finally {
    kbBusy.value = false
  }
}

// 手动刷新
async function handleRefresh() {
  if (refreshing.value) return

  refreshing.value = true
  await loadPapers(false)
  startPolling()
}

// 点击文献进入阅读器
function openPaper(paper) {
  if (paper.parseStatus !== 'ready') return

  window.location.href = `/reader/${paper.id}`
}

onMounted(async () => {
  await loadKbs()
  await loadPapers()
  startPolling()
})

onUnmounted(() => {
  stopPolling()
})
</script>

<template>
  <main class="library-page">
    <div class="container">
      <div class="section-head">
        <div>
          <p class="eyebrow">02 / Library</p>
          <h2 class="section-title">你的文献库</h2>
          <p class="section-sub">
            共 {{ total }} 篇 · {{ readyCount }} 篇可阅读
          </p>
        </div>

        <div class="library-tools">
          <label class="search">
            <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="7" cy="7" r="4.4" stroke="currentColor" stroke-width="1.3" />
              <path
                d="m10.4 10.4 3 3"
                stroke="currentColor"
                stroke-width="1.3"
                stroke-linecap="round"
              />
            </svg>
            <input
              v-model="searchQuery"
              type="search"
              placeholder="搜索标题…"
              aria-label="搜索文献标题"
            />
          </label>

          <div class="filters" role="group" aria-label="按解析状态筛选">
            <button
              class="chip"
              :class="{ 'is-active': statusFilter === 'all' }"
              type="button"
              @click="statusFilter = 'all'"
            >
              全部 <span class="count">{{ papers.length }}</span>
            </button>
            <button
              class="chip"
              :class="{ 'is-active': statusFilter === 'ready' }"
              type="button"
              @click="statusFilter = 'ready'"
            >
              可阅读 <span class="count">{{ readyCount }}</span>
            </button>
            <button
              class="chip"
              :class="{ 'is-active': statusFilter === 'parsing' }"
              type="button"
              @click="statusFilter = 'parsing'"
            >
              解析中
            </button>
            <button
              class="chip"
              :class="{ 'is-active': statusFilter === 'failed' }"
              type="button"
              @click="statusFilter = 'failed'"
            >
              失败
            </button>
          </div>

          <button
            class="btn btn-ghost btn-sm"
            type="button"
            :disabled="loading || refreshing"
            @click="handleRefresh"
          >
            {{ refreshing ? '刷新中…' : '刷新' }}
          </button>
        </div>
      </div>

      <!-- #157 知识库栏：新建 / 改名 / 删除 + 按库筛选；「未分类」固定可见不可改删 -->
      <section class="kb-bar" aria-label="知识库">
        <div class="kb-list">
          <button
            class="kb-chip"
            :class="{ 'is-active': selectedKb === '' }"
            type="button"
            @click="selectKb('')"
          >
            <span class="kb-name">全部文献</span>
          </button>
          <button
            v-for="kb in kbList"
            :key="kb.id"
            class="kb-chip"
            :class="{ 'is-active': selectedKb === String(kb.id) }"
            type="button"
            @click="selectKb(String(kb.id))"
          >
            <span class="kb-name">{{ kb.name }}</span>
            <span class="kb-count">{{ kb.paperCount ?? 0 }}</span>
            <span v-if="!kb.isDefault" class="kb-actions" @click.stop>
              <button
                class="kb-icon"
                type="button"
                title="改名"
                :disabled="kbBusy"
                @click="handleRenameKb(kb)"
              >✎</button>
              <button
                class="kb-icon"
                type="button"
                title="删除"
                :disabled="kbBusy"
                @click="handleDeleteKb(kb)"
              >🗑</button>
            </span>
          </button>
        </div>
        <div class="kb-new">
          <button
            v-if="!showNewKb"
            class="btn btn-ghost btn-sm"
            type="button"
            :disabled="kbBusy"
            @click="showNewKb = true"
          >
            + 新建库
          </button>
          <form v-else class="kb-new-form" @submit.prevent="handleCreateKb">
            <input
              v-model="newKbName"
              type="text"
              placeholder="知识库名称"
              maxlength="30"
              autofocus
            />
            <button class="btn btn-primary btn-sm" type="submit" :disabled="kbBusy">创建</button>
            <button class="btn btn-ghost btn-sm" type="button" @click="cancelNewKb">取消</button>
          </form>
        </div>
      </section>

      <!-- 加载中 -->
      <section v-if="loading" class="state-card">
        <p>正在加载文献列表…</p>
      </section>

      <!-- 加载失败 -->
      <section v-else-if="errorMessage" class="state-card is-error">
        <h2>暂时无法加载文献</h2>
        <p>{{ errorMessage }}</p>
        <button class="btn btn-primary btn-sm" type="button" @click="handleRefresh">
          重试
        </button>
      </section>

      <!-- 一篇都没有 -->
      <section v-else-if="papers.length === 0" class="state-card">
        <h2>还没有文献</h2>
        <p>上传 PDF 后，文献会出现在这里。</p>
        <RouterLink class="btn btn-primary btn-sm" to="/">去上传第一篇</RouterLink>
      </section>

      <!-- 筛选后为空 -->
      <section v-else-if="filteredPapers.length === 0" class="state-card">
        <h2>没有匹配的文献</h2>
        <p>换个关键词，或者把筛选切回「全部」。</p>
        <button
          class="btn btn-ghost btn-sm"
          type="button"
          @click="searchQuery = ''; statusFilter = 'all'"
        >
          清空筛选
        </button>
      </section>

      <!-- 文献网格 -->
      <section v-else class="paper-grid">
        <article
          v-for="(paper, index) in filteredPapers"
          :key="paper.id"
          class="paper-card"
          :class="{ 'is-ready': paper.parseStatus === 'ready' }"
          @click="openPaper(paper)"
        >
          <div class="cover" aria-hidden="true">
            <span class="cover-num">{{ String(index + 1).padStart(2, '0') }}</span>
            <span class="cover-kicker">{{ shortDate(paper.createdAt) }}</span>
            <span class="cover-title">{{ paper.title || paper.filename || '未命名文献' }}</span>
            <span class="cover-foot">PDF · {{ paper.pageCount ?? '—' }} P</span>
          </div>

          <div class="card-body">
            <div class="card-top">
              <span class="status" :class="`status-${paper.parseStatus || 'unknown'}`">
                <i class="dot"></i>
                {{ statusText(paper.parseStatus) }}
              </span>
              <span class="card-date">{{ shortTime(paper.createdAt) }}</span>
            </div>

            <h3 class="card-title">
              {{ paper.title || paper.filename || '未命名文献' }}
            </h3>

            <p class="card-meta">
              {{ paper.pageCount ?? '—' }} 页 · {{ formatDate(paper.createdAt) }}
            </p>

            <template v-if="paper.parseStatus === 'failed'">
              <p class="card-hint is-error">{{ failureInfo(paper).title }}</p>
              <p v-if="failureInfo(paper).suggestion" class="card-hint">
                {{ failureInfo(paper).suggestion }}
              </p>
            </template>
            <p v-else-if="paper.parseStatus !== 'ready'" class="card-hint">
              解析完成后即可进入阅读器。
            </p>

            <span v-if="paper.parseStatus === 'ready'" class="card-open">
              进入阅读
              <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M2.5 8h10M9 4.5 12.5 8 9 11.5"
                  stroke="currentColor"
                  stroke-width="1.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </span>
            <span v-else class="card-open is-muted">完成后可阅读</span>
          </div>
        </article>
      </section>

      <div v-if="papers.length > 0" class="list-foot">
        <span>共 {{ total }} 篇 · 显示前 {{ papers.length }} 篇</span>
        <RouterLink to="/">继续上传 →</RouterLink>
      </div>
    </div>
  </main>
</template>

<style scoped>
.library-page {
  padding: 56px 0 80px;
}

/* #157 知识库栏 */
.kb-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 22px;
}

.kb-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.kb-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 12px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--paper);
  color: var(--ink-2);
  font-size: 12px;
  cursor: pointer;
  transition: all var(--dur-2) var(--ease);
}

.kb-chip:hover {
  border-color: var(--line-2);
  color: var(--ink);
}

.kb-chip.is-active {
  border-color: var(--accent);
  background: var(--accent);
  color: #fff;
}

.kb-name {
  font-weight: 500;
}

.kb-count {
  font-family: var(--mono);
  font-size: 10.5px;
  opacity: 0.75;
}

.kb-chip.is-active .kb-count {
  opacity: 0.9;
}

.kb-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin-left: 2px;
}

.kb-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: inherit;
  font-size: 11px;
  line-height: 1;
  cursor: pointer;
  opacity: 0.6;
  transition: opacity var(--dur-2) var(--ease), background var(--dur-2) var(--ease);
}

.kb-icon:hover:not(:disabled) {
  opacity: 1;
  background: rgb(255 255 255 / 18%);
}

.kb-chip:not(.is-active) .kb-icon:hover:not(:disabled) {
  background: var(--line);
}

.kb-icon:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.kb-new {
  flex: none;
}

.kb-new-form {
  display: flex;
  align-items: center;
  gap: 6px;
}

.kb-new-form input {
  height: 30px;
  width: 140px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--paper);
  color: var(--ink);
  font-size: 12px;
  outline: none;
}

.kb-new-form input:focus {
  border-color: var(--accent);
}

.library-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}

@media (max-width: 860px) {
  .library-page {
    padding: 36px 0 56px;
  }

  .library-tools {
    width: 100%;
    justify-content: flex-start;
  }

  .search input {
    width: 100%;
  }

  .search {
    flex: 1;
  }
}
</style>