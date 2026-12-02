<script setup>
import { ref } from 'vue'
import { useSettings } from '../composables/useSettings'

const { settings, updateSettings, resetSettings, isConfigured } = useSettings()

const apiKey = ref(settings.value.apiKey)
const baseUrl = ref(settings.value.baseUrl)
const model = ref(settings.value.model)
const showKey = ref(false)
const saved = ref(false)
const error = ref('')

function handleSave() {
  error.value = ''
  saved.value = false

  const key = apiKey.value.trim()
  const url = baseUrl.value.trim()
  const mdl = model.value.trim()

  if (!key) {
    error.value = '请输入 API Key'
    return
  }
  if (!url) {
    error.value = '请输入 API 地址'
    return
  }
  if (!mdl) {
    error.value = '请输入模型名称'
    return
  }

  try {
    new URL(url)
  } catch {
    error.value = 'API 地址格式不正确，请输入以 http:// 或 https:// 开头的地址'
    return
  }

  updateSettings({ apiKey: key, baseUrl: url, model: mdl })
  saved.value = true
  setTimeout(() => {
    saved.value = false
  }, 2000)
}

function handleReset() {
  resetSettings()
  apiKey.value = ''
  baseUrl.value = 'https://api.deepseek.com'
  model.value = 'deepseek-chat'
  saved.value = false
  error.value = ''
}

function toggleShowKey() {
  showKey.value = !showKey.value
}

const configured = isConfigured()
</script>

<template>
  <main class="settings-page">
    <div class="container">
      <div class="section-head">
        <div>
          <p class="eyebrow">04 / Settings</p>
          <h2 class="section-title">AI 问答设置</h2>
          <p class="section-sub">
            配置后即可在阅读器里向 AI 提问；密钥只存在这台设备的浏览器里。
          </p>
        </div>
      </div>

      <div class="settings-grid">
        <section class="settings-card">
          <div v-if="!isConfigured()" class="notice is-warn">
            <strong>尚未配置 API Key</strong>
            <span>问答功能将不可用，填入下方配置并保存即可。</span>
          </div>
          <div v-else class="notice is-ok">
            <strong>已配置</strong>
            <span>当前模型：{{ settings.model }}</span>
          </div>

          <form class="form" @submit.prevent="handleSave">
            <div class="field">
              <label for="apiKey">API Key</label>
              <div class="input-with-action">
                <input
                  id="apiKey"
                  :type="showKey ? 'text' : 'password'"
                  v-model="apiKey"
                  placeholder="sk-xxxxxxxxxxxxxxxx"
                  autocomplete="off"
                  spellcheck="false"
                />
                <button type="button" class="toggle-btn" @click="toggleShowKey">
                  {{ showKey ? '隐藏' : '显示' }}
                </button>
              </div>
              <p class="hint">
                在
                <a href="https://platform.deepseek.com" target="_blank" rel="noopener">
                  DeepSeek 开放平台
                </a>
                获取，请勿泄露给他人。
              </p>
            </div>

            <div class="field">
              <label for="baseUrl">API 地址</label>
              <input
                id="baseUrl"
                v-model="baseUrl"
                type="text"
                placeholder="https://api.deepseek.com"
                spellcheck="false"
              />
              <p class="hint">OpenAI 兼容接口的 Base URL，默认 DeepSeek 官方地址。</p>
            </div>

            <div class="field">
              <label for="model">模型名称</label>
              <input
                id="model"
                v-model="model"
                type="text"
                placeholder="deepseek-chat"
                spellcheck="false"
              />
              <p class="hint">如 deepseek-chat、deepseek-reasoner 等。</p>
            </div>

            <p v-if="error" class="form-error" role="alert">{{ error }}</p>
            <p v-if="saved" class="form-ok" role="status">配置已保存</p>

            <div class="form-actions">
              <button type="submit" class="btn btn-primary">保存配置</button>
              <button type="button" class="btn btn-ghost" @click="handleReset">
                恢复默认
              </button>
            </div>
          </form>
        </section>

        <aside class="settings-aside">
          <p class="aside-title">关于这把密钥</p>
          <ul class="aside-list">
            <li>只保存在浏览器 localStorage，清除浏览器数据就会消失。</li>
            <li>提问时由后端转发，不写入数据库、不落到日志里。</li>
            <li>建议单独申请一把 Key，按用量限额，别和别的服务混用。</li>
          </ul>
          <p class="aside-foot">
            没有 Key 也能上传和阅读，只是右侧问答不可用。
          </p>
        </aside>
      </div>
    </div>
  </main>
</template>

<style scoped>
.settings-page {
  flex: 1;
  padding: 44px 0 72px;
}

.settings-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: 24px;
  align-items: start;
}

.settings-card {
  padding: 24px;
  border: 1px solid var(--line-2);
  border-radius: var(--radius-lg);
  background: var(--surface);
  box-shadow: var(--shadow-1);
}

.notice {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-bottom: 20px;
  padding: 11px 13px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  font-size: 11.5px;
  line-height: 1.5;
}

.notice strong {
  font-size: 12px;
}

.notice.is-warn {
  border-color: rgb(138 90 0 / 25%);
  background: var(--amber-soft);
  color: var(--amber);
}

.notice.is-ok {
  border-color: rgb(47 107 79 / 25%);
  background: var(--green-soft);
  color: var(--green);
}

.form {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.form .field label {
  font-family: var(--mono);
  font-size: 9.5px;
  letter-spacing: 0.12em;
  color: var(--ink-3);
  text-transform: uppercase;
}

.input-with-action {
  display: flex;
  gap: 8px;
}

.input-with-action input {
  flex: 1;
  min-width: 0;
}

.toggle-btn {
  padding: 0 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--paper);
  color: var(--ink-3);
  font-size: 11.5px;
  white-space: nowrap;
  transition: color var(--dur-1) var(--ease), border-color var(--dur-1) var(--ease);
}

.toggle-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.hint {
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ink-3);
}

.hint a {
  color: var(--accent);
  text-decoration: underline;
  text-decoration-color: rgb(178 58 42 / 35%);
  text-underline-offset: 3px;
}

.form-error {
  padding: 9px 11px;
  border: 1px solid rgb(161 43 34 / 28%);
  border-radius: var(--radius);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 11.5px;
  line-height: 1.5;
}

.form-ok {
  padding: 9px 11px;
  border: 1px solid rgb(47 107 79 / 25%);
  border-radius: var(--radius);
  background: var(--green-soft);
  color: var(--green);
  font-size: 11.5px;
  line-height: 1.5;
}

.form-actions {
  display: flex;
  gap: 10px;
  padding-top: 4px;
}

.settings-aside {
  padding: 18px;
  border: 1px dashed var(--line-2);
  border-radius: var(--radius-lg);
}

.aside-title {
  margin-bottom: 10px;
  font-family: var(--mono);
  font-size: 9.5px;
  letter-spacing: 0.12em;
  color: var(--ink-3);
  text-transform: uppercase;
}

.aside-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
  margin-bottom: 14px;
}

.aside-list li {
  position: relative;
  padding-left: 12px;
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--ink-2);
}

.aside-list li::before {
  content: "";
  position: absolute;
  top: 7px;
  left: 0;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--accent);
}

.aside-foot {
  padding-top: 12px;
  border-top: 1px solid var(--line);
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ink-3);
}

@media (max-width: 960px) {
  .settings-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 640px) {
  .settings-page {
    padding: 30px 0 52px;
  }

  .settings-card {
    padding: 18px;
  }

  .form-actions {
    flex-direction: column;
  }
}
</style>
