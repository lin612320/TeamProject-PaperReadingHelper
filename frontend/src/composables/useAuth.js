import { ref } from 'vue'

const STORAGE_KEY = 'papermind:auth'
const EMPTY = { token: '', user: null, expiresAt: '' }

function parse(raw) {
  if (!raw) return { ...EMPTY }
  try {
    const parsed = JSON.parse(raw)
    return {
      token: parsed.token || '',
      user: parsed.user || null,
      expiresAt: parsed.expiresAt || '',
    }
  } catch {
    return { ...EMPTY }
  }
}

// 最近一次登出的原因：'expired'（令牌失效 / 被其他标签页踢下线）| 'manual'（用户主动退出）。
// 供 App.vue 的 token watch 决定是否弹「登录已失效」提示。
let lastLogoutReason = 'expired'

// 模块单例：所有组件共享同一份登录态，刷新后从 localStorage 恢复
const auth = ref(parse(localStorage.getItem(STORAGE_KEY)))

// #69 多标签页共享登录态：监听其他标签页对 papermind:auth 的改动，同步更新本页内存状态。
// storage 事件只在「其他」标签页触发（本页 setItem/removeItem 不触发本页监听），
// 因此不会与 setAuth/clearAuth 冲突，也不会回环。
if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key !== STORAGE_KEY) return
    auth.value = parse(event.newValue)
  })
}

export function useAuth() {
  function setAuth(data) {
    lastLogoutReason = 'expired'
    auth.value = {
      token: data?.token || '',
      user: data?.user || null,
      expiresAt: data?.expiresAt || '',
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(auth.value))
  }

  // reason: 'expired'（401 / 令牌失效）| 'manual'（用户点退出）
  function clearAuth(reason = 'expired') {
    lastLogoutReason = reason
    auth.value = { token: '', user: null, expiresAt: '' }
    localStorage.removeItem(STORAGE_KEY)
  }

  function isAuthenticated() {
    return !!auth.value.token
  }

  function getLogoutReason() {
    return lastLogoutReason
  }

  return { auth, setAuth, clearAuth, isAuthenticated, getLogoutReason }
}