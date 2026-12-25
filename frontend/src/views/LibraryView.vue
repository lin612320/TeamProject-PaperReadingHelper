<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { getPapers, getPaper, getParseFailureInfo } from '../api/papers'
import { useToast } from '../composables/useToast'
import { useKnowledgeBases } from '../composables/useKnowledgeBases'
import KnowledgeBaseBar from '../components/KnowledgeBaseBar.vue'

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
const { kbList, selectedKb, kbBusy, loadKbs, createKb, renameKb, deleteKb } =
  useKnowledgeBases()

let pollTimer = null
let requestSeq = 0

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
  const seq = ++requestSeq

  if (showLoading) loading.value = true

  errorMessage.value = ''

  try {
    const result = await getPapers(1, 20, selectedKb.value || null)
    // 快速切换知识库时只采纳最后一次请求，避免旧库结果覆盖新库
    if (seq !== requestSeq) return

    papers.value = result.items
    total.value = result.total
    await hydrateFailedPapers()
  } catch (error) {
    if (seq !== requestSeq) return
    errorMessage.value =
      error.message || '文献列表加载失败，请稍后重试'
  } finally {
    if (seq === requestSeq) {
      loading.value = false
      refreshing.value = false
    }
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
async function reloadKbs() {
  try {
    await loadKbs()
  } catch (error) {
    // 库列表加载失败不阻断文献展示，仅提示
    toast.error(error.message || '知识库列表加载失败')
  }
}

function handleSelectKb(id) {
  if (selectedKb.value === id) return
  selectedKb.value = id
  loadPapers()
}

async function handleCreateKb(name, closeForm) {
  try {
    const created = await createKb(name)
    if (!created) return
    closeForm?.()
    await loadPapers()
    toast.info(`已创建知识库「${name}」`)
  } catch (error) {
    toast.error(error.message || '创建知识库失败')
  }
}

async function handleRenameKb(kb) {
  if (kbBusy.value || kb.isDefault) return
  const next = window.prompt('知识库新名称', kb.name)
  if (next === null) return
  const name = next.trim()
  if (!name || name === kb.name) return
  try {
    const ok = await renameKb(kb, name)
    if (ok) toast.info('已改名')
  } catch (error) {
    toast.error(error.message || '改名失败')
  }
}

async function handleDeleteKb(kb) {
  if (kbBusy.value || kb.isDefault) return
  const count = kb.paperCount ?? 0
  const ok = window.confirm(
    `删除「${kb.name}」后，库内 ${count} 篇文献将移至「未分类」。确定删除？`
  )
  if (!ok) return
  try {
    const deleted = await deleteKb(kb)
    if (!deleted) return
    await loadPapers()
    toast.info(`已删除知识库「${kb.name}」`)
  } catch (error) {
    toast.error(error.message || '删除失败')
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
  await reloadKbs()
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

      <KnowledgeBaseBar
        :kb-list="kbList"
        :selected-kb="selectedKb"
        :busy="kbBusy"
        @select="handleSelectKb"
        @create="handleCreateKb"
        @rename="handleRenameKb"
        @remove="handleDeleteKb"
      />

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