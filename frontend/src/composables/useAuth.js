import { ref } from 'vue'

const STORAGE_KEY = 'papermind:auth'

function load() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { token: '', user: null, expiresAt: '' }
    const parsed = JSON.parse(raw)
    return {
      token: parsed.token || '',
      user: parsed.user || null,
      expiresAt: parsed.expiresAt || '',
    }
  } catch {
    return { token: '', user: null, expiresAt: '' }
  }
}

// 模块单例：所有组件共享同一份登录态，刷新后从 localStorage 恢复
const auth = ref(load())

export function useAuth() {
  function setAuth(data) {
    auth.value = {
      token: data?.token || '',
      user: data?.user || null,
      expiresAt: data?.expiresAt || '',
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(auth.value))
  }

  function clearAuth() {
    auth.value = { token: '', user: null, expiresAt: '' }
    localStorage.removeItem(STORAGE_KEY)
  }

  function isAuthenticated() {
    return !!auth.value.token
  }

  return { auth, setAuth, clearAuth, isAuthenticated }
}