// 仅供 Vite 开发环境预览 #159，复用正式接口的数据形状。
export function previewRecords(today, monday, shift, empty) {
  const papers = [
    { paperId: 1, title: 'Attention Is All You Need', pages: 3, durationMs: 6 * 60000 },
    { paperId: 2, title: 'BERT: Pre-training of Deep Bidirectional Transformers', pages: 8, durationMs: 22 * 60000 },
    { paperId: 3, title: 'Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks', pages: 14, durationMs: 48 * 60000 },
  ]
  const days = new Map()
  if (!empty) {
    days.set(today, [papers[0], papers[1]])
    days.set(shift(today, -1), [papers[0]])
    days.set(shift(today, -2), [papers[2]])
    days.set(shift(monday, -4), [papers[1]])
  }
  const items = Array.from(days, ([date, entries]) => ({
    date,
    pages: entries.reduce((sum, item) => sum + item.pages, 0),
    durationMs: entries.reduce((sum, item) => sum + item.durationMs, 0),
  }))
  const reports = [monday, shift(monday, -7)].map((weekStart, id) => {
    const entries = Array.from(days)
      .filter(([date]) => date >= weekStart && date < shift(weekStart, 7))
      .flatMap(([, entries]) => entries)
    return {
      id: id + 1, weekStart, empty,
      stats: {
        papers: new Set(entries.map(item => item.paperId)).size,
        durationMs: entries.reduce((sum, item) => sum + item.durationMs, 0),
        qaCount: empty ? 0 : entries.length + 1,
      },
    }
  })
  return {
    calendar: async () => ({ items }),
    day: async date => ({ date, items: days.get(date) ?? [] }),
    current: async () => ({ weekStart: monday, ongoing: true, empty, stats: reports[0].stats }),
    weekly: async () => ({ items: reports.slice(1) }),
    report: async id => reports.slice(1).find(report => report.id === id),
  }
}
