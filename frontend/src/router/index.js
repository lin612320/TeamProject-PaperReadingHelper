import { createRouter, createWebHistory } from 'vue-router'

import UploadView from '../views/UploadView.vue'
import LibraryView from '../views/LibraryView.vue'
import { useAuth } from '../composables/useAuth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: UploadView,
      meta: { requiresAuth: true },
    },
    {
      path: '/library',
      component: LibraryView,
      meta: { requiresAuth: true },
    },
    {
      path: '/reader/:paperId',
      name: 'reader',
      component: () => import('../views/ReaderView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/search',
      name: 'search',
      component: () => import('../views/SearchView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/settings',
      name: 'settings',
      component: () => import('../views/SettingsView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/records',
      name: 'records',
      component: () => import('../views/LearningRecordView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/login',
      name: 'login',
      component: () => import('../views/LoginView.vue'),
    },
    {
      path: '/register',
      name: 'register',
      component: () => import('../views/RegisterView.vue'),
    },
  ],
})

// 仅允许站内相对路径，避免 redirect 被篡改成外站链接造成开放重定向
export function safeRedirect(raw, fallback = '/library') {
  if (typeof raw !== 'string') return fallback
  if (!raw.startsWith('/') || raw.startsWith('//')) return fallback
  return raw
}

// #70 统一跳登录：带上当前页作为 redirect，重新登录后可回原目标页。
// 被 401 自动登出 / 路由守卫 / 多标签同步登出共用，避免各处手写 push。
export function redirectToLogin(router, route) {
  const current = route?.fullPath ? safeRedirect(route.fullPath, '/library') : '/library'
  router.push({ path: '/login', query: { redirect: current } })
}

// #68 路由守卫：未登录访问受保护页 → 跳登录并带上原目标页；登录/注册是白名单
router.beforeEach((to) => {
  const { isAuthenticated } = useAuth()

  if (to.meta.requiresAuth && !isAuthenticated()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  // 已登录用户再进登录/注册页，直接回原目标或默认页，不卡在登录页
  if ((to.path === '/login' || to.path === '/register') && isAuthenticated()) {
    return safeRedirect(to.query.redirect)
  }

  return true
})

export default router