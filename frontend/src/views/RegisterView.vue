<script setup>
import { ref, reactive } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { register } from '../api/auth'
import { useAuth } from '../composables/useAuth'
import { safeRedirect } from '../router'

const router = useRouter()
const route = useRoute()
const { setAuth } = useAuth()

const form = reactive({
  username: '',
  password: '',
  confirmPassword: '',
})
const errors = reactive({
  username: '',
  password: '',
  confirmPassword: '',
})
const showPassword = ref(false)
const submitting = ref(false)
const serverError = ref('')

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

function validateConfirmPassword() {
  if (!form.confirmPassword) return '请再次输入密码'
  if (form.confirmPassword !== form.password) return '两次输入的密码不一致'
  return ''
}

async function handleSubmit() {
  serverError.value = ''
  errors.username = validateUsername()
  errors.password = validatePassword()
  errors.confirmPassword = validateConfirmPassword()
  if (errors.username || errors.password || errors.confirmPassword) return

  submitting.value = true
  try {
    const data = await register(form.username.trim(), form.password)
    setAuth(data)
    router.push(safeRedirect(route.query.redirect))
  } catch (error) {
    serverError.value = error.message || '注册失败，请稍后重试'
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
        <h1 class="auth-display">建一个账号，<br />把读过的都留下。</h1>
        <p class="auth-lede">
          文献、批注、引用，都跟着账号走。<br />
          换一台机器也能接着读。
        </p>
      </section>

      <section class="auth-card">
        <div class="auth-head">
          <h2>注册</h2>
          <p>创建账号，开始管理你的文献。</p>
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
                autocomplete="new-password"
                spellcheck="false"
                @blur="errors.password = validatePassword()"
              />
              <button type="button" class="toggle-btn" @click="showPassword = !showPassword">
                {{ showPassword ? '隐藏' : '显示' }}
              </button>
            </div>
            <p v-if="errors.password" class="field-error" role="alert">{{ errors.password }}</p>
          </div>

          <div class="field">
            <label for="confirmPassword">确认密码</label>
            <input
              id="confirmPassword"
              v-model="form.confirmPassword"
              type="password"
              placeholder="请再次输入密码"
              autocomplete="new-password"
              spellcheck="false"
              @blur="errors.confirmPassword = validateConfirmPassword()"
            />
            <p v-if="errors.confirmPassword" class="field-error" role="alert">
              {{ errors.confirmPassword }}
            </p>
          </div>

          <p v-if="serverError" class="auth-error" role="alert">{{ serverError }}</p>

          <button type="submit" class="auth-submit" :disabled="submitting">
            {{ submitting ? '注册中…' : '注册并登录' }}
          </button>
        </form>

        <p class="auth-switch">
          已有账号？
          <RouterLink to="/login">去登录</RouterLink>
        </p>
      </section>
    </div>
  </main>
</template>
