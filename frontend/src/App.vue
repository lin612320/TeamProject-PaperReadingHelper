<script setup>
import { watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuth } from './composables/useAuth'

const router = useRouter()
const route = useRoute()
const { auth, clearAuth, isAuthenticated } = useAuth()

function handleLogout() {
  clearAuth()
  router.push('/login')
}

// #69 多标签同步：其他标签页登出后（token 经 storage 事件同步为空），
// 本页若停在受保护页则跳回登录页；登录/注册页不重复跳。
watch(
  () => auth.value.token,
  (token, prev) => {
    if (prev && !token && route.path !== '/login' && route.path !== '/register') {
      router.push('/login')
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

    <RouterView />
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
</style>