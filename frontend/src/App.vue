<script setup>
import { watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuth } from './composables/useAuth'
import { useToast } from './composables/useToast'
import { redirectToLogin } from './router'

const router = useRouter()
const route = useRoute()
const { auth, clearAuth, isAuthenticated, getLogoutReason } = useAuth()
const { toasts, dismiss, error: toastError } = useToast()

function handleLogout() {
  clearAuth('manual')
}

// #69 多标签同步 + #70 失效登出：token 从有到无时统一跳登录页（带 redirect 回原页）。
// reason=expired（401 / 被其他标签踢下线）时弹「登录已失效」；manual（主动退出）不弹。
watch(
  () => auth.value.token,
  (token, prev) => {
    if (prev && !token) {
      if (route.path !== '/login' && route.path !== '/register') {
        redirectToLogin(router, route)
      }
      if (getLogoutReason() === 'expired') {
        toastError('登录已失效，请重新登录')
      }
    }
  }
)
</script>

<template>
  <div class="app">
    <nav class="site-nav">
      <div class="container nav-inner">
        <RouterLink class="brand" to="/library" aria-label="PaperMind 首页">
          <span class="brand-mark" aria-hidden="true">P</span>
          <span class="brand-text">
            <span class="brand-name">PaperMind</span>
            <span class="brand-sub">Paper Reading Desk</span>
          </span>
        </RouterLink>

        <div class="nav-links">
          <RouterLink class="nav-link" to="/">上传</RouterLink>
          <RouterLink class="nav-link" to="/library">文献库</RouterLink>
          <RouterLink class="nav-link" to="/search">检索</RouterLink>
          <RouterLink class="nav-link" to="/records">学习记录</RouterLink>
          <RouterLink class="nav-link" to="/settings">设置</RouterLink>
        </div>

        <div class="nav-actions">
          <template v-if="isAuthenticated()">
            <span class="nav-user">{{ auth.user?.username || auth.user?.email || '已登录' }}</span>
            <button class="btn btn-ghost btn-sm" type="button" @click="handleLogout">
              退出
            </button>
          </template>
          <RouterLink v-else class="btn btn-ghost btn-sm" to="/login">登录</RouterLink>
        </div>
      </div>
    </nav>

    <RouterView :key="route.params.paperId" />

    <div class="toast-host" aria-live="polite">
      <div
        v-for="t in toasts"
        :key="t.id"
        class="toast"
        :class="`toast-${t.type}`"
        role="alert"
        @click="dismiss(t.id)"
      >
        {{ t.message }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.app {
  display: flex;
  flex: 1;
  flex-direction: column;
}

.nav-user {
  overflow: hidden;
  max-width: 120px;
  font-family: var(--mono);
  font-size: 10px;
  letter-spacing: 0.04em;
  color: var(--ink-3);
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 860px) {
  .nav-user {
    display: none;
  }
}

/* 全局统一提示（#70）：跨路由存活，点击可关闭 */
.toast-host {
  position: fixed;
  top: calc(var(--nav-h) + 12px);
  right: 16px;
  z-index: 9999;
  display: flex;
  flex-direction: column;
  gap: 8px;
  pointer-events: none;
}

.toast {
  pointer-events: auto;
  min-width: 200px;
  max-width: 360px;
  padding: 10px 14px;
  border-radius: var(--radius);
  box-shadow: var(--shadow-2);
  font-size: 13px;
  line-height: 1.5;
  cursor: pointer;
  background: var(--surface);
  color: var(--ink-2);
  border: 1px solid var(--line);
}

.toast-error {
  background: var(--danger-soft);
  border-color: var(--danger);
  color: var(--danger);
}

.toast-info {
  background: var(--surface);
  border-color: var(--accent);
  color: var(--accent-2);
}
</style>
