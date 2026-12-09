// #114 学习记录页假数据（与 #105 并行，先接骨架）。
//
// 本文件是「假数据的唯一来源」：等 #105 埋点 / 真接口就绪后，
// 只需把 LearningRecordView 里的导入从这里换成 api 文件，数据形状保持一致即可，
// 视图与版式逻辑无需改动。
//
// 数据契约（真实接口应照此返回）：
//   stats       累计统计：{ paperCount, pageCount, durationMinutes, activeDays }
//   calendar    近 365 天每日阅读量：[{ date:'YYYY-MM-DD', count }]
//   wordCloud   词云：[{ text, weight }]  weight 即频次，决定字号
//   weeklyReports 周报占位：[{ week, papersRead, highlight }]

// ---- 工具：确定性伪随机（seed 固定 → 每次刷新数据稳定，便于演示深浅变化）----
function mulberry32(seed) {
  return function () {
    let t = (seed += 0x6d2b79f5)
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function pad2(n) {
  return String(n).padStart(2, '0')
}

function dateKey(d) {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

// ---- 生成近 365 天的日历数据 ----
function buildCalendar() {
  const rand = mulberry32(20261209)
  const today = new Date()
  today.setHours(0, 0, 0, 0)

  const days = []
  // 近 365 天 + 补足到整周起始（周日），热力图按周分列
  const start = new Date(today)
  start.setDate(start.getDate() - 364)
  // 回退到所在周的周日
  start.setDate(start.getDate() - start.getDay())

  const totalDays = Math.round((today - start) / 86400000) + 1
  for (let i = 0; i < totalDays; i++) {
    const d = new Date(start)
    d.setDate(start.getDate() + i)

    // 近期活跃度更高（模拟参考图：近期格子深、早期几乎空白）
    const recency = i / totalDays // 0 早期 → 1 今天
    const base = Math.pow(recency, 2.2) // 越近基数越大
    const r = rand()
    let count = 0
    if (r < 0.55 - base * 0.25) {
      count = 0
    } else {
      count = Math.floor(rand() * (3 + base * 9)) + 1
      // 偶尔出现高峰（最深色档）
      if (rand() < 0.06 + base * 0.05) count += 6
    }
    days.push({ date: dateKey(d), count })
  }
  return days
}

// ---- 词云假数据：学术高频词，weight 拉开差距以体现字号梯度 ----
const WORD_LIST = [
  ['transformer', 42], ['attention', 38], ['bert', 31], ['gpt', 29], ['llm', 27],
  ['fine-tuning', 24], ['pretrain', 22], ['embedding', 21], ['gradient', 19],
  ['optimization', 18], ['benchmark', 17], ['dataset', 16], ['evaluation', 15],
  ['classification', 14], ['neural', 13], ['backpropagation', 12], ['regularization', 11],
  ['convolution', 10], ['recurrent', 9], ['tokenizer', 9], ['inference', 8],
  ['prompt', 8], ['rag', 7], ['retrieval', 7], ['knowledge', 6], ['distillation', 6],
  ['pruning', 5], ['quantization', 5], ['hallucination', 5], ['alignment', 4],
  ['reinforcement', 4], ['diffusion', 4], ['generative', 4], ['sentiment', 3],
  ['summarization', 3], ['translation', 3], ['parsing', 2], ['word2vec', 2],
  ['overfitting', 2], ['dropout', 2], ['normalization', 1], ['activation', 1],
]

function buildWordCloud() {
  // 打乱顺序但保持稳定（用 seed 重排）
  const rand = mulberry32(114)
  const list = WORD_LIST.map(([text, weight]) => ({ text, weight }))
  for (let i = list.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1))
    ;[list[i], list[j]] = [list[j], list[i]]
  }
  return list
}

// ---- 周报占位（本期不生成，仅占版面）----
function buildWeeklyReports() {
  return [
    { week: '12.01 – 12.07', papersRead: 5, highlight: '读完 Transformer 系列 3 篇' },
    { week: '11.24 – 11.30', papersRead: 3, highlight: '集中看 RAG 相关综述' },
    { week: '11.17 – 11.23', papersRead: 4, highlight: '精读 BERT 原文 + 微调实验' },
  ]
}

export function fetchLearningRecord() {
  // 用 Promise 模拟异步接口，真接口就绪后直接换成 fetch/XHR 即可
  return Promise.resolve({
    stats: {
      paperCount: 38,
      pageCount: 1264,
      durationMinutes: 2480,
      activeDays: 63,
    },
    calendar: buildCalendar(),
    wordCloud: buildWordCloud(),
    weeklyReports: buildWeeklyReports(),
  })
}