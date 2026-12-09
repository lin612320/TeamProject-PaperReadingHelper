<script setup>
import { ref, computed, onMounted } from 'vue'
// #114 先接假数据：#105 埋点 / 真接口就绪后，把这一行的导入换成 api 文件即可，
// 数据形状（stats / calendar / wordCloud / weeklyReports）保持一致，下方逻辑不动。
import { fetchLearningRecord } from '../mock/learningRecord'

const loading = ref(true)
const stats = ref({ paperCount: 0, pageCount: 0, durationMinutes: 0, activeDays: 0 })
const calendar = ref([])
const wordCloud = ref([])
const weeklyReports = ref([])

onMounted(async () => {
  try {
    const data = await fetchLearningRecord()
    stats.value = data.stats
    calendar.value = data.calendar
    wordCloud.value = data.wordCloud
    weeklyReports.value = data.weeklyReports
  } finally {
    loading.value = false
  }
})

// 累计时长：分钟 → 「X 小时 Y 分」
const durationText = computed(() => {
  const m = stats.value.durationMinutes || 0
  const h = Math.floor(m / 60)
  const rest = m % 60
  if (h && rest) return `${h} 小时 ${rest} 分`
  if (h) return `${h} 小时`
  return `${rest} 分钟`
})

// ---------- 阅读日历：按周分列（周日起始），每列 7 格 ----------
const MONTH_NAMES = ['1月', '2月', '3月', '4月', '5月', '6月', '7月', '8月', '9月', '10月', '11月', '12月']
// 左侧星期标签：行序为 日一二三四五六，仅在 一/三/五 显示
const WEEK_ROW_LABELS = ['', '一', '', '三', '', '五', '']

const weeks = computed(() => {
  const cols = []
  for (let i = 0; i < calendar.value.length; i += 7) {
    cols.push(calendar.value.slice(i, i + 7))
  }
  return cols
})

// 顶部月份标签：某列所在月与前一列不同时显示月名，对齐到该列
const monthLabels = computed(() => {
  return weeks.value.map((week, idx) => {
    if (!week.length) return ''
    const m = new Date(week[0].date).getMonth()
    if (idx === 0) return MONTH_NAMES[m]
    const prev = weeks.value[idx - 1]
    if (!prev.length) return ''
    const pm = new Date(prev[0].date).getMonth()
    return m !== pm ? MONTH_NAMES[m] : ''
  })
})

// 5 档色阶：0 空 / 1 浅 / 2 / 3 / 4 深
function levelOf(count) {
  if (!count) return 0
  if (count === 1) return 1
  if (count <= 3) return 2
  if (count <= 6) return 3
  return 4
}

function cellTitle(day) {
  return `${day.date} · 阅读 ${day.count} 篇`
}

// ---------- 词云：字号与频次正相关 ----------
const WC_COLORS = ['#b23a2a', '#2f6b4f', '#2b5b8c', '#b8860b', '#6a3d9a', '#0d7377', '#a0450e']

const wcBounds = computed(() => {
  const ws = wordCloud.value.map((w) => w.weight)
  return { min: Math.min(...ws), max: Math.max(...ws) }
})

function wcStyle(item, idx) {
  const { min, max } = wcBounds.value
  const t = max === min ? 0.5 : (item.weight - min) / (max - min)
  const size = 12 + t * 32 // 12px – 44px
  const hash = item.text.split('').reduce((a, c) => a + c.charCodeAt(0), 0)
  const angles = [0, 0, 0, 0, -8, 8, -12, 12]
  return {
    fontSize: `${size.toFixed(1)}px`,
    color: WC_COLORS[idx % WC_COLORS.length],
    transform: `rotate(${angles[hash % angles.length]}deg)`,
    fontWeight: 500 + Math.round(t * 300),
  }
}
</script>

<template>
  <main class="records-page">
    <div class="container">
      <div class="section-head">
        <div>
          <p class="eyebrow">04 / Records</p>
          <h2 class="section-title">学习记录</h2>
          <p class="section-sub">你的阅读轨迹 · 数据为演示占位，真接口接入后自动替换</p>
        </div>
      </div>

      <!-- 统计卡：累计篇数 / 页数 / 时长 -->
      <section class="stats-grid">
        <article class="stat-card">
          <span class="stat-num">{{ stats.paperCount }}</span>
          <span class="stat-unit">篇</span>
          <p class="stat-label">累计阅读论文</p>
        </article>
        <article class="stat-card">
          <span class="stat-num">{{ stats.pageCount }}</span>
          <span class="stat-unit">页</span>
          <p class="stat-label">累计阅读页数</p>
        </article>
        <article class="stat-card">
          <span class="stat-num">{{ durationText }}</span>
          <p class="stat-label">累计阅读时长</p>
        </article>
      </section>

      <!-- 阅读日历：月×日热力图 + 5 档图例 -->
      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">阅读日历</h3>
          <span class="panel-sub">近一年每日阅读篇数</span>
        </div>

        <div v-if="loading" class="state-card">正在加载…</div>
        <div v-else class="cal">
          <div class="cal-layout">
            <div class="cal-corner" aria-hidden="true"></div>
            <div class="cal-months" aria-hidden="true">
              <span v-for="(label, i) in monthLabels" :key="i">{{ label }}</span>
            </div>
            <div class="cal-y" aria-hidden="true">
              <span v-for="(label, i) in WEEK_ROW_LABELS" :key="i">{{ label }}</span>
            </div>
            <div class="cal-grid" role="img" aria-label="阅读热力图">
              <div v-for="(week, wi) in weeks" :key="wi" class="cal-week">
                <div
                  v-for="(day, di) in week"
                  :key="day.date"
                  class="cal-cell"
                  :class="`cal-l${levelOf(day.count)}`"
                  :title="cellTitle(day)"
                ></div>
                <template v-for="n in 7 - week.length" :key="`pad-${n}`">
                  <div class="cal-cell cal-pad" aria-hidden="true"></div>
                </template>
              </div>
            </div>
          </div>

          <div class="cal-legend">
            <span>少</span>
            <i class="cal-box cal-l0"></i>
            <i class="cal-box cal-l1"></i>
            <i class="cal-box cal-l2"></i>
            <i class="cal-box cal-l3"></i>
            <i class="cal-box cal-l4"></i>
            <span>多</span>
          </div>
        </div>
      </section>

      <!-- 词云区 -->
      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">高频词云</h3>
          <span class="panel-sub">字号与出现频次正相关</span>
        </div>
        <div class="word-cloud">
          <span
            v-for="(item, idx) in wordCloud"
            :key="item.text"
            class="wc-word"
            :style="wcStyle(item, idx)"
            :title="`${item.text} · 出现 ${item.weight} 次`"
          >{{ item.text }}</span>
        </div>
      </section>

      <!-- 周报列表占位 -->
      <section class="panel">
        <div class="panel-head">
          <h3 class="panel-title">学习周报</h3>
          <span class="panel-sub">周报生成功能开发中，以下为占位</span>
        </div>
        <ul v-if="weeklyReports.length" class="report-list">
          <li v-for="r in weeklyReports" :key="r.week" class="report-item">
            <span class="report-week">{{ r.week }}</span>
            <span class="report-meta">阅读 {{ r.papersRead }} 篇</span>
            <span class="report-highlight">{{ r.highlight }}</span>
          </li>
        </ul>
        <div v-else class="state-card">暂无周报</div>
      </section>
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
  margin-bottom: 28px;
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

.stat-unit {
  font-size: 12px;
  color: var(--ink-3);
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
  font-size: 10px;
  letter-spacing: 0.08em;
  color: var(--ink-3);
  text-transform: uppercase;
}

/* ---------- 阅读日历热力图 ---------- */
.cal-layout {
  display: grid;
  grid-template-columns: 22px 1fr;
  grid-template-rows: auto 1fr;
  gap: 6px 4px;
  overflow-x: auto;
}

.cal-corner {
  grid-column: 1;
  grid-row: 1;
}

.cal-months {
  grid-column: 2;
  grid-row: 1;
  display: flex;
  gap: 3px;
  height: 14px;
}

.cal-months span {
  flex: 0 0 13px;
  font-size: 9px;
  color: var(--ink-3);
  white-space: nowrap;
}

.cal-y {
  grid-column: 1;
  grid-row: 2;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.cal-y span {
  display: flex;
  align-items: center;
  height: 13px;
  font-size: 9px;
  color: var(--ink-3);
}

.cal-grid {
  grid-column: 2;
  grid-row: 2;
  display: flex;
  gap: 3px;
}

.cal-week {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.cal-cell {
  width: 13px;
  height: 13px;
  flex: none;
  border-radius: 2px;
}

.cal-pad {
  visibility: hidden;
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

/* ---------- 词云 ---------- */
.word-cloud {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 6px 14px;
  min-height: 260px;
  padding: 18px;
  overflow: hidden;
  border: 1px solid var(--line-2);
  border-radius: var(--radius);
  background: linear-gradient(165deg, #fffdf8, #f7f1e6);
}

.wc-word {
  display: inline-block;
  padding: 2px 3px;
  white-space: nowrap;
  line-height: 1.2;
  cursor: default;
  transition: opacity var(--dur-1) var(--ease);
}

.wc-word:hover {
  opacity: 0.7;
}

/* ---------- 周报占位 ---------- */
.report-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.report-item {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 12px 14px;
  border: 1px dashed var(--line-2);
  border-radius: var(--radius);
  color: var(--ink-3);
}

.report-week {
  flex: 0 0 110px;
  font-family: var(--mono);
  font-size: 11px;
  color: var(--ink-2);
}

.report-meta {
  flex: 0 0 80px;
  font-size: 11.5px;
}

.report-highlight {
  font-size: 12px;
  color: var(--ink-3);
}

/* ---------- 响应式 ---------- */
@media (max-width: 720px) {
  .records-page {
    padding: 36px 0 56px;
  }

  .stats-grid {
    grid-template-columns: 1fr;
  }

  .panel {
    padding: 18px;
  }
}
</style>