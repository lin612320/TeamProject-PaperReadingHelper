<script setup>
import { ref, reactive } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { login } from '../api/auth'
import { useAuth } from '../composables/useAuth'
import { safeRedirect } from '../router'

const router = useRouter()
const route = useRoute()
const { setAuth } = useAuth()

const form = reactive({
  username: '',
  password: '',
})
const errors = reactive({
  username: '',
  password: '',
})
const showPassword = ref(false)
const submitting = ref(false)
const serverError = ref('')

// 仅开发模式：当前容器里的后端还没有 /api/auth（旧镜像），
// 写一个占位令牌让路由守卫放行，用于本地预览界面。
const isDev = import.meta.env.DEV

function devSkip() {
  setAuth({
    token: 'dev-local-preview',
    user: { username: 'dev' },
    expiresAt: '',
  })
  router.push(safeRedirect(route.query.redirect))
}

function validateUsername() {
  const v = form.username.trim()
  if (!v) return '请输入用户名'
  if (v.length < 3 || v.length > 20) return '用户名长度需在 3-20 位之间'
  if (!/^[A-Za-z0-9_]+$/.test(v)) return '用户名只能包含字母、数字和下划线'
  return ''
}

function validatePassword() {
  if (!form.password) return '请输入密码'
  if (form.password.length < 6 || form.password.length > 20) return '密码长度需在 6-20 位之间'
  return ''
}

async function handleSubmit() {
  serverError.value = ''
  errors.username = validateUsername()
  errors.password = validatePassword()
  if (errors.username || errors.password) return

  submitting.value = true
  try {
    const data = await login(form.username.trim(), form.password)
    setAuth(data)
    router.push(safeRedirect(route.query.redirect))
  } catch (error) {
    serverError.value = error.message || '登录失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="auth-page">
    <div class="auth-wrap">
      <section class="auth-aside">
        <p class="eyebrow">PaperMind · 阅读工作台</p>
        <h1 class="auth-display">读论文，<br />从记住一个页码开始。</h1>
        <p class="auth-lede">
          上传、提问、跳回原文。<br />
          登录后，你的文献库会留在这里。
        </p>
      </section>

      <section class="auth-card">
        <div class="auth-head">
          <h2>登录</h2>
          <p>欢迎回来，继续读你的文献。</p>
        </div>

        <form class="auth-form" @submit.prevent="handleSubmit">
          <div class="field">
            <label for="username">用户名</label>
            <input
              id="username"
              v-model="form.username"
              type="text"
              placeholder="3-20 位字母、数字或下划线"
              autocomplete="username"
              spellcheck="false"
              @blur="errors.username = validateUsername()"
            />
            <p v-if="errors.username" class="field-error" role="alert">{{ errors.username }}</p>
          </div>

          <div class="field">
            <label for="password">密码</label>
            <div class="input-with-action">
              <input
                id="password"
                v-model="form.password"
                :type="showPassword ? 'text' : 'password'"
                placeholder="6-20 位"
                autocomplete="current-password"
                spellcheck="false"
                @blur="errors.password = validatePassword()"
              />
              <button type="button" class="toggle-btn" @click="showPassword = !showPassword">
                {{ showPassword ? '隐藏' : '显示' }}
              </button>
            </div>
            <p v-if="errors.password" class="field-error" role="alert">{{ errors.password }}</p>
          </div>

          <p v-if="serverError" class="auth-error" role="alert">{{ serverError }}</p>

          <button type="submit" class="auth-submit" :disabled="submitting">
            {{ submitting ? '登录中…' : '登录' }}
          </button>
        </form>

        <p class="auth-switch">
          还没有账号？
          <RouterLink to="/register">去注册</RouterLink>
        </p>

        <!-- 仅开发模式：旧后端没有 /api/auth，跳过登录直接预览界面 -->
        <p v-if="isDev" class="auth-dev">
          <button type="button" class="dev-skip" @click="devSkip">
            开发模式：跳过登录（仅本地预览）
          </button>
        </p>
      </section>
    </div>
  </main>
</template>
