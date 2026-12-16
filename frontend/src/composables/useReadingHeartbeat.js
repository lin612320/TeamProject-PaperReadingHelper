import { reportHeartbeat } from '../api/papers'

// #156 阅读心跳跟踪：记录「进入某页」的时刻，在离开该页时结算停留时长并上报。
//
// 由 ReaderView 在三个时机调用：
//   onPage(page, paperId) — 翻页 / 滚出该页（currentPage 变化）
//   onHide()              — 页面隐藏（document.visibilityState === 'hidden'）
//   onUnmount()           — 离开阅读页 / 组件销毁
//
// 时长语义：页面隐藏期间不计入停留（onHide 上报后把起点重置为现在，
// 切回同页时从 0 重新计时）。<1000ms 丢弃、>300000ms 截断由后端负责，
// 前端不自行夹取，保持单一事实来源。
export function useReadingHeartbeat() {
  let activePage = null
  let activePaperId = null
  let enterTime = 0

  const now = () => Date.now()

  // 结算当前页：上报自 enterTime 以来的停留时长（仅当确有活动页时）
  function flush() {
    if (activePage == null || !activePaperId) return
    const durationMs = now() - enterTime
    if (durationMs > 0) {
      reportHeartbeat(activePaperId, activePage, durationMs)
    }
  }

  function onPage(page, paperId) {
    const p = Number(page)
    const pid = Number(paperId)
    if (!Number.isFinite(p) || p < 1 || !Number.isFinite(pid) || pid <= 0) return
    // 同一篇同一页：不重复结算（避免滚动抖动 / 重复 watch 触发反复上报）
    if (p === activePage && pid === activePaperId) return
    flush()
    activePage = p
    activePaperId = pid
    enterTime = now()
  }

  function onHide() {
    if (activePage == null) return
    flush()
    // 隐藏期不计入停留：重置起点，回来后同页从 0 重新计时
    enterTime = now()
  }

  function onUnmount() {
    flush()
    activePage = null
    activePaperId = null
    enterTime = 0
  }

  return { onPage, onHide, onUnmount }
}