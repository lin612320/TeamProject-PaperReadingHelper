<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { learningRecords } from '../api/papers'

// 统计口径为上海自然日。日期键按 UTC 做整日加减，避免浏览器时区影响周界。
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
function shift(date, days) {
  const value = new Date(date)
  value.setUTCDate(value.getUTCDate() + days)
  return value.toISOString().slice(0, 10)
}

function weekStart(date) {
  return shift(date, -((new Date(date).getUTCDay() + 6) % 7))
}

const monday = weekStart(today)
const from = shift(today, -364)
const preview = import.meta.env.DEV && new URLSearchParams(location.search).get('demo')
let api = learningRecords
const loading = ref(true)
const days = ref(new Map())
const calendarError = ref(false)
const calendarEl = ref(null)
const selected = ref('')
const reports = ref([])
const currentReport = ref(null)
const listError = ref(false)
const weekIndex = ref(0)
const weeks = computed(() => {
  const first = weekStart(from)
  const columns = []
  for (let date = first; date <= today; date = shift(date, 7)) {
    const dates = Array.from({ length: 7 }, (_, i) => shift(date, i))
    const month = dates.find(d => d >= from && d <= today && d.endsWith('-01'))
    columns.push({ dates, label: month ? Number(month.slice(5, 7)) + '月' : '' })
  }
  return columns
})

function duration(ms) {
  if (ms == null) return '—'
  if (ms < 60000) return Math.floor(ms / 1000) + ' 秒'
  const minutes = Math.floor(ms / 60000)
  const hours = Math.floor(minutes / 60)
  if (!hours) return minutes + ' 分钟'
  return hours + ' 小时' + (minutes % 60 ? ' ' + minutes % 60 + ' 分' : '')
}

// 同一张日历按实际时长排名分四档，零时长单独一档，相同时长始终同色。
const levels = computed(() => {
  const times = [...new Set(Array.from(days.value.values(), day => day.durationMs))]
    .filter(ms => ms > 0).sort((a, b) => a - b)
  return new Map(times.map((ms, i) => [ms, 1 + Math.round(3 * i / Math.max(1, times.length - 1))]))
})

const periods = computed(() => {
  const published = new Map(reports.value.map(item => [item.weekStart, item]))
  const result = []
  // 未发布的周次也能从日历回看。仅汇总日历覆盖完整的自然周。
  for (let date = monday; result.length < 53; date = shift(date, -7)) {
    if (!published.has(date) && (calendarError.value || date < from) && date !== monday) break
    result.push(published.get(date) ?? { weekStart: date })
  }
  return result
})
const period = computed(() => periods.value[weekIndex.value])
const hasRecords = computed(() =>
  days.value.size || currentReport.value?.empty === false || reports.value.some(item => !item.empty)
)

async function load() {
  loading.value = true
  weekIndex.value = 0
  selected.value = ''
  const [calendar, weekly, current] = await Promise.allSettled([
    api.calendar(from, today), api.weekly(), api.current(),
  ])
  // 本周实时统计没有周报 ID，不能用最新一期历史周报代替。
  currentReport.value = current.value?.weekStart === monday ? current.value : null
  calendarError.value = calendar.status === 'rejected'
  listError.value = weekly.status === 'rejected'
  const items = calendar.value?.items ?? []
  days.value = new Map(items.filter(day => day.durationMs > 0).map(day => [day.date, day]))
  reports.value = weekly.value?.items ?? []
  loading.value = false
  await nextTick()
  if (calendarEl.value) calendarEl.value.scrollLeft = calendarEl.value.scrollWidth
}

onMounted(async () => {
  if (preview) {
    const { previewRecords } = await import('../mock/learningRecord')
    api = previewRecords(today, monday, shift, preview === 'empty')
  }
  await load()
})

// 切换日期或周次时，丢弃上一请求的迟到结果。
function useDetail(key, fetchDetail) {
  const state = ref({})
  const retry = ref(0)
  watch([key, retry], async ([value], _, onCleanup) => {
    if (!value) return
    let active = true
    onCleanup(() => { active = false })
    state.value = { loading: true }
    try {
      const data = await fetchDetail(value)
      if (active) state.value = { data }
    } catch {
      if (active) state.value = { error: true }
    }
  })
  return { state, reload: () => retry.value++ }
}

const { state: detail, reload: retryDay } = useDetail(selected, date => api.day(date))
const activePeriod = computed(() => loading.value || !hasRecords.value ? null : period.value)
const { state: report, reload: retryWeek } = useDetail(activePeriod, async item => {
  if (item.weekStart === monday) {
    if (currentReport.value) return currentReport.value
  } else {
    if (item.empty) return { empty: true }
    if (item.id != null) return api.report(item.id)
  }
  // 缺少周报时，按每篇在这一周累计满 60 秒去重。日历无法推算问答次数。
  if (calendarError.value) throw new Error('日历不可用')
  const end = shift(item.weekStart, 7)
  const current = [...days.value.values()].filter(day => day.date >= item.weekStart && day.date < end)
  if (!current.length) return { noReading: true }
  const totals = new Map()
  const details = await Promise.all(current.map(day => api.day(day.date)))
  for (const day of details) {
    for (const paper of day.items) {
      totals.set(paper.paperId, (totals.get(paper.paperId) ?? 0) + paper.durationMs)
    }
  }
  return { stats: {
    papers: [...totals.values()].filter(ms => ms >= 60000).length,
    durationMs: current.reduce((sum, day) => sum + day.durationMs, 0),
  } }
})
</script>

<template>
  <main class="records-page">
    <div class="container">
      <div class="section-head">
        <h2 class="section-title">学习记录</h2>
        <span v-if="preview" class="panel-sub">开发预览 · 模拟数据</span>
      </div>

      <div v-if="loading" class="state-card" role="status">正在加载学习记录…</div>
      <div v-else-if="!hasRecords && (calendarError || listError || !currentReport)" class="state-card is-error" role="alert">
        <h2>学习记录暂时无法加载</h2>
        <button class="btn btn-ghost" @click="load">重新加载</button>
      </div>
      <div v-else-if="!hasRecords" class="state-card">
        <h2>还没有学习记录</h2>
        <RouterLink class="btn btn-primary" to="/library">去读一篇论文</RouterLink>
      </div>
      <template v-else>
        <section class="panel" aria-label="阅读周报">
          <div class="panel-head">
            <h3 class="panel-title">阅读周报</h3>
            <div class="week-nav">
              <button class="btn btn-ghost btn-sm" :disabled="weekIndex >= periods.length - 1" @click="weekIndex++">上一周</button>
              <button class="btn btn-ghost btn-sm" :disabled="!weekIndex" @click="weekIndex--">下一周</button>
              <button v-if="weekIndex" class="return-link" @click="weekIndex = 0">回到本周</button>
            </div>
          </div>
          <p class="range">{{ weekIndex ? '历史周报' : '本周' }} · {{ period.weekStart }} 至 {{ shift(period.weekStart, 6) }}</p>
          <div aria-live="polite">
            <p v-if="report.loading">正在加载周报…</p>
            <p v-else-if="report.error">周报加载失败 <button class="return-link" @click="weekIndex ? retryWeek() : load()">重试</button></p>
            <p v-else-if="report.data?.empty">{{ weekIndex ? '这一周' : '本周' }}没有学习记录</p>
            <p v-else-if="report.data?.noReading">这一周没有阅读记录</p>
            <template v-else-if="report.data?.stats">
              <div class="stats-grid">
                <article class="stat-card">
                  <p class="stat-label">阅读论文（篇）</p>
                  <span class="stat-num">{{ report.data.stats.papers ?? '—' }}</span>
                </article>
                <article class="stat-card">
                  <p class="stat-label">阅读时长</p>
                  <span class="stat-num">{{ duration(report.data.stats.durationMs) }}</span>
                </article>
                <article class="stat-card">
                  <p class="stat-label">问答次数</p>
                  <span class="stat-num">{{ report.data.stats.qaCount ?? '—' }}</span>
                </article>
              </div>
              <p v-if="weekIndex && report.data.stats.qaCount == null" class="note">阅读数据来自日历，问答次数暂不可用。</p>
            </template>
          </div>
          <p v-if="!weekIndex && !currentReport && report.data" class="note">本周实时统计暂不可用，仅显示日历中的阅读数据。 <button class="return-link" @click="load">重试</button></p>
          <p v-if="listError" class="note">暂时无法获取历史周报 <button class="return-link" @click="load">重试</button></p>
        </section>

        <section class="panel" aria-label="阅读日历">
          <div class="panel-head">
            <h3 class="panel-title">阅读日历</h3>
            <span v-if="!calendarError" class="panel-sub">近一年阅读 {{ days.size }} 天</span>
          </div>
          <p v-if="calendarError">日历加载失败 <button class="return-link" @click="load">重试</button></p>
          <RouterLink v-else-if="!days.size" class="return-link" to="/library">去读一篇论文</RouterLink>
          <template v-else>
            <div ref="calendarEl" class="cal-layout">
              <div class="cal-y" aria-hidden="true">
                <span v-for="(label, index) in ['一','','三','','五','','日']" :key="index">{{ label }}</span>
              </div>
              <div v-for="week in weeks" :key="week.dates[0]" class="cal-week">
                <span class="month">{{ week.label }}</span>
                <template v-for="date in week.dates" :key="date">
                  <button v-if="days.has(date)" class="cal-cell"
                    :class="'cal-l' + levels.get(days.get(date).durationMs)"
                    :title="date + ' · ' + duration(days.get(date).durationMs)"
                    :aria-label="date + ' 阅读 ' + duration(days.get(date).durationMs)"
                    :aria-pressed="selected === date"
                    @click="selected = selected === date ? '' : date"></button>
                  <i v-else class="cal-cell" :class="{ 'cal-l0': date >= from && date <= today }"></i>
                </template>
              </div>
            </div>
            <div class="cal-legend">
              阅读时间短 <i v-for="n in 5" :key="n" class="cal-box" :class="'cal-l' + (n - 1)"></i> 长
            </div>
            <div v-if="selected" class="detail" aria-live="polite">
              <strong>{{ selected }} · {{ duration(days.get(selected).durationMs) }}</strong>
              <p v-if="detail.loading">正在加载论文…</p>
              <p v-else-if="detail.error">论文加载失败 <button class="return-link" @click="retryDay">重试</button></p>
              <p v-else-if="!detail.data?.items?.length">当天没有论文记录</p>
              <ul v-else>
                <li v-for="paper in detail.data.items" :key="paper.paperId">
                  <span v-if="preview">{{ paper.title }}</span>
                  <RouterLink v-else :to="{ name: 'reader', params: { paperId: paper.paperId } }">{{ paper.title }}</RouterLink>
                  <span class="note">{{ paper.pages }} 页 · {{ duration(paper.durationMs) }}</span>
                </li>
              </ul>
            </div>
          </template>
        </section>
      </template>
    </div>
  </main>
</template>

<style scoped>
.records-page {
  padding: 56px 0 80px;
}

/* ---------- 统计卡 ---------- */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-top: 16px;
}

.stat-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 22px 24px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface);
}

.stat-num {
  font-family: var(--serif);
  font-size: 2rem;
  font-weight: 600;
  line-height: 1.1;
  color: var(--ink);
}



.stat-label {
  margin: 0;
  font-size: 12px;
  color: var(--ink-3);
}

/* ---------- 通用面板 ---------- */
.panel {
  margin-bottom: 24px;
  padding: 22px 24px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface);
}

.panel-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}

.panel-title {
  margin: 0;
  font-family: var(--serif);
  font-size: 18px;
  font-weight: 600;
  color: var(--ink);
}

.panel-sub {
  font-family: var(--mono);
  font-size: 13px;
  letter-spacing: 0.08em;
  color: var(--ink-3);
  text-transform: uppercase;
}

/* ---------- 阅读日历热力图 ---------- */

.cal-layout {
  display: flex;
  gap: 3px;
  overflow-x: auto;
  padding: 4px 10px 8px 4px;
}

.cal-week, .cal-y {
  flex: 1 0 13px;
  display: grid;
  grid-template-rows: 18px repeat(7, 1fr);
  gap: 3px;
  font-size: 11px;
  color: var(--ink-3);
}

.cal-y {
  flex: 0 0 20px;
  position: sticky;
  left: 0;
  background: var(--surface);
}

.cal-y::before { content: ''; }
.month { width: 0; white-space: nowrap; }
.cal-cell { width: 100%; aspect-ratio: 1; border-radius: 3px; }
.cal-cell[aria-pressed="true"], button.cal-cell:hover, button.cal-cell:focus-visible {
  outline: 2px solid var(--ink);
  outline-offset: 1px;
}
/* 5 档色阶：空 → 浅 → 深 */
.cal-l0 {
  background: #ece5d8;
}
.cal-l1 {
  background: #cde9d6;
}
.cal-l2 {
  background: #8fd3a6;
}
.cal-l3 {
  background: #4ea973;
}
.cal-l4 {
  background: #237a4c;
}

.cal-legend {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
  margin-top: 12px;
  font-size: 10px;
  color: var(--ink-3);
}

.cal-box {
  width: 13px;
  height: 13px;
  border-radius: 2px;
}


.week-nav { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.return-link, .detail a { color: var(--accent); }
.return-link:hover, .detail a:hover { text-decoration: underline; }
.note, .range { color: var(--ink-3); font-size: 13px; }
.detail { margin-top: 16px; padding-top: 18px; border-top: 1px solid var(--line); }
.detail ul { list-style: none; padding: 0; margin: 8px 0 0; }
.detail li { display: flex; justify-content: space-between; gap: 12px; padding: 9px 0; overflow-wrap: anywhere; }
.detail .note { flex: none; }

@media (max-width: 760px) {
  .records-page { padding: 24px 0; }
  .panel { padding: 16px; }
  .panel-head { flex-wrap: wrap; }
  .stats-grid { grid-template-columns: 1fr; gap: 8px; }
  .stat-card { flex-direction: row; align-items: center; justify-content: space-between; padding: 12px; }
  .stat-num { font-size: 20px; }
  .detail li { flex-direction: column; gap: 2px; }
}
</style>
