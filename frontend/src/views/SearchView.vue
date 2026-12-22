<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { searchPapers, importPaper, listKnowledgeBases } from '../api/papers'

const router = useRouter()

// #157 导入时选择目标知识库，默认「未分类」
const kbList = ref([])
const selectedKb = ref('')

async function loadKbs() {
  try {
    kbList.value = await listKnowledgeBases()
    if (!selectedKb.value) {
      const def = kbList.value.find((k) => k.isDefault)
      if (def) selectedKb.value = String(def.id)
    }
  } catch {
    // 加载失败不阻断导入，默认进「未分类」
  }
}

onMounted(loadKbs)

const keyword = ref('')
const source = ref('arxiv')
const items = ref([])
const loading = ref(false)
const errorMessage = ref('')
const degraded = ref(false)
const importingId = ref(null)
const searched = ref(false)

// 1.4.2：检索条数（10 的步长 10–50）与年份（精确到年；'' = 不限）
const size = ref(10)
const year = ref('')
const sizeOptions = [10, 20, 30, 40, 50]
const yearOptions = computed(() => {
  const now = new Date().getFullYear()
  const list = []
  for (let y = now; y >= 2015; y--) list.push(y)
  return list
})
// 不再显示「约 N 条」（上游 total 口径不可比，容易误导）：只报本次实际显示几条
const resultSummary = computed(() => `本次显示 ${items.value.length} 条`)

// 页头说明随所选来源变化
const sourceNote = computed(() => {
  if (source.value === 'all') return 'arXiv + OpenAlex · 开放获取'
  return `${sourceLabel(source.value)} · 开放获取`
})

async function handleSearch() {
  const kw = keyword.value.trim()
  if (!kw) {
    errorMessage.value = '请输入关键词'
    return
  }

  loading.value = true
  errorMessage.value = ''
  degraded.value = false

  try {
    const result = await searchPapers(
      kw,
      source.value,
      1,
      size.value,
      year.value === '' ? null : Number(year.value)
    )
    items.value = result.items
    degraded.value = result.degraded
    searched.value = true
  } catch (error) {
    errorMessage.value = error.message || '检索失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

// #110 切换来源/条数/年份后自动重新检索，避免停留在上一组条件的结果（不串结果）。
// 仅当有关键词且不在加载中时触发；空关键词不检索（由 handleSearch 校验）。
watch([source, size, year], () => {
  if (keyword.value.trim() && !loading.value) {
    handleSearch()
  }
})

async function handleImport(paper) {
  if (importingId.value !== null) return

  importingId.value = paper.arxivId || paper.doi || paper.title

  try {
    const data = await importPaper(paper, selectedKb.value || null)
    const paperId = data?.paperId
    if (!paperId) {
      throw new Error('导入成功但未返回 paperId')
    }
    router.push(`/reader/${paperId}?focus=qa`)
  } catch (error) {
    alert(error.message || '导入失败，请稍后重试')
  } finally {
    importingId.value = null
  }
}

function formatAuthors(authors) {
  if (!Array.isArray(authors) || authors.length === 0) return '未知作者'
  if (authors.length <= 3) return authors.join('、')
  return `${authors.slice(0, 3).join('、')} 等 ${authors.length} 人`
}

function sourceLabel(src) {
  const map = {
    arxiv: 'arXiv',
    openalex: 'OpenAlex',
    all: '全部',
    semanticscholar: 'Semantic Scholar',
    crossref: 'Crossref',
  }
  return map[src] || src
}
</script>

<template>
  <main class="search-page">
    <div class="container">
      <div class="section-head">
        <div>
          <p class="eyebrow">03 / Search</p>
          <h2 class="section-title">找论文，从这里开始</h2>
          <p class="section-sub">检索开放学术库，一键导入并直接提问。</p>
        </div>
        <p class="section-note">{{ sourceNote }}</p>
      </div>

      <form class="search-bar" @submit.prevent="handleSearch">
        <label class="search-field">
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
            v-model="keyword"
            type="text"
            placeholder="输入关键词，例如：attention is all you need"
            :disabled="loading"
            aria-label="检索关键词"
          />
        </label>

        <select v-model="source" class="source-select" :disabled="loading" aria-label="检索来源">
          <option value="arxiv">arXiv</option>
          <option value="openalex">OpenAlex</option>
          <option value="all">全部</option>
        </select>

        <select v-model.number="size" class="source-select" :disabled="loading" aria-label="检索条数">
          <option v-for="n in sizeOptions" :key="n" :value="n">{{ n }} 条</option>
        </select>

        <select v-model="year" class="source-select" :disabled="loading" aria-label="检索年份">
          <option value="">不限年份</option>
          <option v-for="y in yearOptions" :key="y" :value="String(y)">{{ y }} 年</option>
        </select>

        <button class="btn btn-primary" type="submit" :disabled="loading">
          {{ loading ? '检索中…' : '检索' }}
        </button>
      </form>

      <section v-if="degraded && items.length === 0" class="state-card is-warning">
        <h2>外部学术库暂时不可用</h2>
        <p>网络连接超时或上游服务暂时不可达，请稍后重试。</p>
      </section>

      <section v-else-if="errorMessage" class="state-card is-error">
        <h2>检索失败</h2>
        <p>{{ errorMessage }}</p>
      </section>

      <section v-else-if="loading" class="state-card">
        <p>正在检索…</p>
      </section>

      <section v-else-if="searched && items.length === 0" class="state-card">
        <h2>没搜到相关结果</h2>
        <p>换个关键词试试。</p>
      </section>

      <section v-else class="result-list">
        <!-- #157 导入到指定知识库，默认「未分类」 -->
        <div v-if="items.length > 0" class="import-bar">
          <span class="import-bar-label">导入到</span>
          <select v-model="selectedKb" class="import-kb-select" aria-label="导入到知识库">
            <option v-for="kb in kbList" :key="kb.id" :value="String(kb.id)">
              {{ kb.name }}
            </option>
          </select>
        </div>
        <p v-if="degraded" class="degraded-banner">
          外部学术库响应超时，以下为部分结果或缓存数据。
        </p>

        <article
          v-for="(paper, idx) in items"
          :key="paper.arxivId || paper.doi || idx"
          class="result-card"
        >
          <div class="result-main">
            <h3 class="result-title">{{ paper.title || '未命名文献' }}</h3>

            <div class="result-meta">
              <span>{{ formatAuthors(paper.authors) }}</span>
              <span v-if="paper.year">{{ paper.year }}</span>
              <span class="tag">{{ sourceLabel(paper.source) }}</span>
              <span v-if="paper.pdfUrl" class="tag is-oa">OA</span>
              <span v-else class="tag is-closed">非 OA</span>
            </div>

            <p v-if="paper.abstract" class="result-abstract">{{ paper.abstract }}</p>
          </div>

          <div class="result-actions">
            <button
              class="btn btn-primary btn-sm"
              :disabled="importingId !== null || !paper.pdfUrl"
              @click="handleImport(paper)"
            >
              <template v-if="importingId === (paper.arxivId || paper.doi || paper.title)">
                导入中…
              </template>
              <template v-else-if="!paper.pdfUrl">仅查看原文</template>
              <template v-else>导入并提问</template>
            </button>
            <a
              v-if="paper.landingUrl"
              class="link-quiet"
              :href="paper.landingUrl"
              target="_blank"
              rel="noopener"
            >
              查看原文 →
            </a>
          </div>
        </article>

        <div v-if="items.length > 0" class="list-foot">
          <span>{{ resultSummary }}</span>
          <RouterLink to="/library">去文献库 →</RouterLink>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.search-page {
  flex: 1;
  padding: 44px 0 72px;
}

/* 检索条 */
.search-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 26px;
  padding: 8px;
  border: 1px solid var(--line-2);
  border-radius: var(--radius-lg);
  background: var(--surface);
  box-shadow: var(--shadow-1);
}

.search-field {
  position: relative;
  display: flex;
  flex: 1;
  align-items: center;
  min-width: 0;
}

.search-field svg {
  position: absolute;
  left: 12px;
  width: 15px;
  height: 15px;
  color: var(--ink-3);
  pointer-events: none;
}

.search-field input {
  width: 100%;
  height: 40px;
  padding: 0 12px 0 36px;
  border: 0;
  border-radius: var(--radius);
  background: transparent;
  font-size: 13.5px;
  outline: none;
}

.search-field input::placeholder {
  color: var(--ink-3);
  opacity: 0.8;
}

.source-select {
  height: 34px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--paper);
  color: var(--ink-2);
  font-size: 11.5px;
  outline: none;
}

.search-bar .btn {
  height: 40px;
  padding: 0 22px;
}

/* 结果列表 */
.result-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* #157 导入选库栏 */
.import-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface);
}

.import-bar-label {
  font-size: 11.5px;
  color: var(--ink-3);
}

.import-kb-select {
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--paper);
  color: var(--ink-2);
  font-size: 12px;
  outline: none;
}

.import-kb-select:focus {
  border-color: var(--accent);
}

.degraded-banner {
  padding: 9px 12px;
  border: 1px solid rgb(138 90 0 / 25%);
  border-radius: var(--radius);
  background: var(--amber-soft);
  color: var(--amber);
  font-size: 11.5px;
  line-height: 1.5;
}

.result-card {
  display: flex;
  gap: 18px;
  padding: 18px 20px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface);
  transition: border-color var(--dur-2) var(--ease),
    box-shadow var(--dur-2) var(--ease), transform var(--dur-2) var(--ease);
}

.result-card:hover {
  transform: translateY(-2px);
  border-color: var(--line-2);
  box-shadow: var(--shadow-1);
}

.result-main {
  flex: 1;
  min-width: 0;
}

.result-title {
  margin-bottom: 8px;
  font-family: var(--serif);
  font-size: 17px;
  font-weight: 600;
  line-height: 1.35;
  color: var(--ink);
  overflow-wrap: anywhere;
}

.result-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
  margin-bottom: 10px;
  font-size: 11px;
  color: var(--ink-3);
}

.tag {
  padding: 2px 6px;
  border: 1px solid var(--line);
  border-radius: 2px;
  font-family: var(--mono);
  font-size: 8.5px;
  letter-spacing: 0.08em;
  color: var(--ink-3);
  text-transform: uppercase;
}

.tag.is-oa {
  border-color: rgb(47 107 79 / 30%);
  background: var(--green-soft);
  color: var(--green);
}

.tag.is-closed {
  border-color: rgb(161 43 34 / 25%);
  background: var(--danger-soft);
  color: var(--danger);
}

.result-abstract {
  display: -webkit-box;
  overflow: hidden;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink-2);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.result-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: center;
  gap: 8px;
  flex: none;
  width: 120px;
}

.link-quiet {
  font-size: 11px;
  color: var(--ink-3);
  text-decoration: underline;
  text-decoration-style: dotted;
  text-underline-offset: 3px;
}

.link-quiet:hover {
  color: var(--accent);
}

/* 状态卡补充 */
.state-card.is-warning {
  border-color: rgb(138 90 0 / 35%);
  background: var(--amber-soft);
}

.state-card.is-warning h2 {
  color: var(--amber);
}

@media (max-width: 860px) {
  .search-page {
    padding: 30px 0 52px;
  }

  .search-bar {
    flex-wrap: wrap;
  }

  .search-field {
    flex: 1 1 100%;
  }

  .result-card {
    flex-direction: column;
    gap: 12px;
  }

  .result-actions {
    flex-direction: row;
    align-items: center;
    justify-content: flex-start;
    width: auto;
  }
}
</style>