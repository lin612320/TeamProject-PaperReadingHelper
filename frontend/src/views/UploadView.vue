<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { uploadPaper, getParseFailureInfo, listKnowledgeBases } from '../api/papers'

const router = useRouter()

const MAX_FILE_SIZE = 50 * 1024 * 1024

const selectedFile = ref(null)
const errorMessage = ref('')
const successMessage = ref('')
const uploading = ref(false)
const uploadProgress = ref(0)
const isDragging = ref(false)

const fileInputRef = ref(null)

// #157 上传时选择存入的知识库，默认「未分类」
const kbList = ref([])
const selectedKb = ref('')

async function loadKbs() {
  try {
    kbList.value = await listKnowledgeBases()
    if (!selectedKb.value) {
      const def = kbList.value.find((k) => k.isDefault)
      if (def) selectedKb.value = String(def.id)
    }
  } catch {
    // 库列表加载失败不阻断上传，默认进「未分类」
  }
}

onMounted(loadKbs)

function humanSize(bytes) {
  if (!bytes && bytes !== 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function validateAndSelectFile(file) {
  selectedFile.value = null
  errorMessage.value = ''
  successMessage.value = ''

  if (!file) return

  if (!file.name.toLowerCase().endsWith('.pdf')) {
    errorMessage.value = '仅支持 PDF 格式文件，请重新选择。'
    return
  }

  if (file.size > MAX_FILE_SIZE) {
    errorMessage.value = '文件超过 50MB，请选择更小的 PDF。'
    return
  }

  selectedFile.value = file
  successMessage.value = '文件格式正确，可以继续上传。'
}

function handleFileChange(event) {
  const file = event.target.files?.[0]
  validateAndSelectFile(file)
  event.target.value = ''
}

function handleDropZoneClick() {
  if (uploading.value) return
  fileInputRef.value?.click()
}

function handleDragOver(event) {
  event.preventDefault()
  if (uploading.value) return
  isDragging.value = true
}

function handleDragLeave(event) {
  event.preventDefault()
  isDragging.value = false
}

function handleDrop(event) {
  event.preventDefault()
  isDragging.value = false
  if (uploading.value) return

  const file = event.dataTransfer.files?.[0]
  validateAndSelectFile(file)
}

function resetFile() {
  selectedFile.value = null
  errorMessage.value = ''
  successMessage.value = ''
  uploading.value = false
  uploadProgress.value = 0
}

async function handleUpload() {
  if (!selectedFile.value || uploading.value) return

  uploading.value = true
  uploadProgress.value = 0
  errorMessage.value = ''
  successMessage.value = ''

  try {
    await uploadPaper(selectedFile.value, (progress) => {
      uploadProgress.value = progress
    }, selectedKb.value || null)
    router.push('/library')
  } catch (error) {
    const info = getParseFailureInfo(error?.message)
    if (info.kind === 'no-text-layer') {
      errorMessage.value = `${info.title}；${info.suggestion}`
    } else {
      errorMessage.value = error.message || '上传失败，请稍后重试。'
    }
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <main class="upload-page">
    <div class="container hero-grid">
      <div class="hero-copy">
        <p class="eyebrow">PaperMind · AI 论文阅读工作台</p>
        <h1 class="display">
          <span class="line"><span>把论文，</span></span>
          <span class="line"><span>读成自己的</span></span>
          <span class="line"><span>知识<span class="accent">。</span></span></span>
        </h1>
        <p class="lede">
          上传 PDF，AI 帮你梳理结构、定位引用、回答问题。少一点翻页，多一点理解。
        </p>
        <ul class="trust">
          <li>
            <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="8" cy="8" r="6.4" stroke="currentColor" stroke-width="1.2" />
              <path
                d="m5.2 8.2 1.9 1.9 3.7-3.9"
                stroke="currentColor"
                stroke-width="1.2"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
            仅支持 PDF，50 MB 以内
          </li>
          <li>
            <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="8" cy="8" r="6.4" stroke="currentColor" stroke-width="1.2" />
              <path
                d="m5.2 8.2 1.9 1.9 3.7-3.9"
                stroke="currentColor"
                stroke-width="1.2"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
            密钥只存本地
          </li>
          <li>
            <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="8" cy="8" r="6.4" stroke="currentColor" stroke-width="1.2" />
              <path
                d="m5.2 8.2 1.9 1.9 3.7-3.9"
                stroke="currentColor"
                stroke-width="1.2"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
            引用可跳回原文
          </li>
        </ul>
      </div>

      <div class="hero-art">
        <span class="art-folio">01 / UPLOAD</span>
        <div class="sheet sheet-a" aria-hidden="true"></div>
        <div class="sheet sheet-b" aria-hidden="true"></div>

        <div class="upload-card">
          <div class="upload-head">
            <span>上传文献</span>
            <span class="pdf-badge">PDF</span>
          </div>

          <!-- #157 选择存入的知识库，默认「未分类」 -->
          <label class="kb-select">
            <span>存入知识库</span>
            <select v-model="selectedKb" aria-label="选择存入的知识库">
              <option v-for="kb in kbList" :key="kb.id" :value="String(kb.id)">
                {{ kb.name }}
              </option>
            </select>
          </label>

          <!-- 未选文件：拖拽区 -->
          <div
            v-if="!selectedFile"
            class="dropzone"
            :class="{ 'is-drag': isDragging }"
            role="button"
            tabindex="0"
            aria-label="选择 PDF 文件"
            @click="handleDropZoneClick"
            @keydown.enter.prevent="handleDropZoneClick"
            @dragover="handleDragOver"
            @dragleave="handleDragLeave"
            @drop="handleDrop"
          >
            <span class="dz-icon" aria-hidden="true">
              <svg viewBox="0 0 40 48" fill="none">
                <path
                  d="M8 2.75h16.5L32 10.2V45.25H8z"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linejoin="round"
                />
                <path
                  d="M24.5 3v7.4H32"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linejoin="round"
                />
                <path
                  d="M20 19.5v10m0 0 3.8-3.8M20 29.5l-3.8-3.8"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
              <span class="dz-badge">↓</span>
            </span>
            <span class="dz-title">把 PDF 拖到这里</span>
            <span class="dz-sub">或 <span class="dz-link">选择文件</span></span>
            <span class="dz-meta">最大 50 MB · 仅支持 PDF</span>

            <input
              ref="fileInputRef"
              type="file"
              accept=".pdf"
              hidden
              @click.stop
              @change="handleFileChange"
            />
          </div>

          <!-- 已选文件：文件行 + 进度 -->
          <div v-else class="file-state" :class="{ 'is-done': uploading && uploadProgress >= 100 }">
            <div class="file-row">
              <span class="file-icon" aria-hidden="true">PDF</span>
              <span class="file-info">
                <strong>{{ selectedFile.name }}</strong>
                <span>{{ humanSize(selectedFile.size) }}</span>
              </span>
              <button
                class="file-x"
                type="button"
                aria-label="移除文件"
                :disabled="uploading"
                @click.stop="resetFile"
              >
                ×
              </button>
            </div>

            <div class="progress" aria-hidden="true">
              <span :style="{ width: uploadProgress + '%' }"></span>
            </div>

            <div class="file-status">
              <span class="dot" :class="uploading ? 'dot-amber' : 'dot-green'"></span>
              <span>{{ uploading ? '正在上传…' : '待上传 · 可开始' }}</span>
              <span class="pct">{{ uploadProgress }}%</span>
            </div>

            <p v-if="errorMessage" class="upload-error" role="alert">{{ errorMessage }}</p>

            <button class="upload-start" type="button" :disabled="uploading" @click.stop="handleUpload">
              {{ uploading ? '上传中…' : '开始上传' }}
              <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M2.5 8h10M9 4.5 12.5 8 9 11.5"
                  stroke="currentColor"
                  stroke-width="1.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </div>

          <p v-if="!selectedFile && errorMessage" class="upload-error" role="alert">
            {{ errorMessage }}
          </p>

          <div class="upload-foot">
            <span><i class="dot dot-green"></i> 本地解析 · 不上传第三方</span>
            <RouterLink class="demo-link" to="/library">查看文献库 →</RouterLink>
          </div>
        </div>
      </div>
    </div>
  </main>
</template>

<style scoped>
.upload-page {
  padding: 64px 0 72px;
  overflow-x: clip;
}

.hero-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(0, 0.92fr);
  align-items: center;
  gap: clamp(36px, 5.5vw, 76px);
}

.hero-copy {
  max-width: 580px;
}

.hero-copy .eyebrow {
  margin-bottom: 22px;
}

.display {
  margin: 0 0 26px;
  font-family: var(--serif);
  font-size: clamp(2.9rem, 5.6vw, 4.6rem);
  font-weight: 500;
  line-height: 1.07;
  letter-spacing: 0.005em;
  color: var(--ink);
  text-wrap: balance;
}

.display .line {
  display: block;
  overflow: hidden;
  padding-bottom: 0.1em;
  margin-bottom: -0.1em;
}

.display .line > span {
  display: block;
}

.display .accent {
  color: var(--accent);
}

.lede {
  max-width: 470px;
  margin: 0 0 28px;
  font-size: 16px;
  line-height: 1.75;
  color: var(--ink-2);
}

.trust {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 20px;
}

.trust li {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 12.5px;
  letter-spacing: 0.01em;
  color: var(--ink-3);
}

.trust svg {
  width: 14px;
  height: 14px;
  flex: none;
  color: var(--accent);
}

/* ---- 右侧“纸张 + 上传卡” ---- */
.hero-art {
  position: relative;
  width: 100%;
  max-width: 430px;
  margin-left: auto;
  padding: 12px 0 16px;
}

.sheet {
  position: absolute;
  inset: 12px 0 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: #fbf6ea;
  box-shadow: 0 1px 2px rgb(60 45 25 / 5%);
}

.sheet-a {
  transform: rotate(-3.2deg) translate(-10px, 6px);
}

.sheet-b {
  transform: rotate(2deg) translate(8px, 2px);
  background: #f2e9d9;
}

.art-folio {
  position: absolute;
  top: -14px;
  right: 2px;
  font-family: var(--mono);
  font-size: 9px;
  letter-spacing: 0.14em;
  color: var(--ink-3);
}

.upload-card {
  position: relative;
  padding: 20px;
  border: 1px solid var(--line-2);
  border-radius: var(--radius-lg);
  background: var(--surface);
  box-shadow: var(--shadow-2);
}

.upload-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.upload-head > span:first-child {
  font-size: 12.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
}

.pdf-badge {
  padding: 3px 7px;
  border: 1px solid rgb(178 58 42 / 22%);
  border-radius: 2px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-family: var(--mono);
  font-size: 9px;
  line-height: 1.2;
  letter-spacing: 0.12em;
}

/* #157 选库下拉 */
.kb-select {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  font-size: 11.5px;
  color: var(--ink-3);
}

.kb-select select {
  flex: 1;
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--paper);
  color: var(--ink-2);
  font-size: 12px;
  outline: none;
}

.kb-select select:focus {
  border-color: var(--accent);
}

/* ---- 拖拽区 ---- */
.dropzone {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 9px;
  min-height: 282px;
  padding: 28px 20px;
  overflow: hidden;
  border: 1.5px dashed var(--line-2);
  border-radius: var(--radius);
  background: linear-gradient(180deg, #fffdf9, #f7f1e5);
  text-align: center;
  cursor: pointer;
  transition: border-color var(--dur-2) var(--ease),
    background var(--dur-2) var(--ease), transform var(--dur-2) var(--ease),
    box-shadow var(--dur-2) var(--ease);
}

.dropzone::before {
  content: "";
  position: absolute;
  inset: 0;
  background: radial-gradient(320px 180px at 50% 0%, rgb(178 58 42 / 7%), transparent 70%);
  opacity: 0;
  transition: opacity var(--dur-2) var(--ease);
}

.dropzone:hover {
  border-color: var(--accent);
  box-shadow: 0 10px 30px -20px rgb(27 24 20 / 40%);
}

.dropzone:hover::before {
  opacity: 1;
}

.dropzone.is-drag {
  border-style: solid;
  border-color: var(--accent);
  background: var(--accent-soft);
  transform: scale(1.012);
  box-shadow: 0 0 0 6px rgb(178 58 42 / 7%);
}

.dz-icon {
  position: relative;
  display: block;
  width: 46px;
  height: 54px;
  margin-bottom: 4px;
  color: var(--accent);
  transition: transform var(--dur-2) var(--ease);
}

.dz-icon svg {
  width: 100%;
  height: 100%;
}

.dz-badge {
  position: absolute;
  right: -9px;
  bottom: -5px;
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--accent);
  color: var(--paper);
  font-family: var(--mono);
  font-size: 11px;
  line-height: 1;
  transition: transform var(--dur-2) var(--ease);
}

.dropzone:hover .dz-icon {
  transform: translateY(-2px);
}

.dropzone.is-drag .dz-icon {
  transform: translateY(-5px);
}

.dz-title {
  font-size: 16px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--ink);
}

.dz-sub {
  font-size: 13px;
  line-height: 1.5;
  color: var(--ink-3);
}

.dz-link {
  color: var(--accent);
  font-weight: 500;
  text-decoration: underline;
  text-decoration-color: rgb(178 58 42 / 35%);
  text-underline-offset: 3px;
}

.dz-meta {
  margin-top: 10px;
  font-family: var(--mono);
  font-size: 9.5px;
  line-height: 1.5;
  letter-spacing: 0.08em;
  color: var(--ink-3);
  text-transform: uppercase;
}

/* ---- 已选文件 ---- */
.file-state {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 13px;
  min-height: 282px;
  padding: 4px 2px;
}

.file-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--paper);
}

.file-icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 38px;
  flex: none;
  border-radius: 3px;
  background: var(--accent-soft);
  color: var(--accent-2);
  font-family: var(--mono);
  font-size: 8px;
  font-weight: 600;
  letter-spacing: 0.04em;
}

.file-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.file-info strong {
  overflow: hidden;
  font-size: 12.5px;
  font-weight: 600;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-info span {
  font-family: var(--mono);
  font-size: 9.5px;
  color: var(--ink-3);
}

.file-x {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex: none;
  margin-left: auto;
  border: 1px solid var(--line);
  border-radius: 50%;
  color: var(--ink-3);
  font-size: 15px;
  line-height: 1;
  transition: color var(--dur-1) var(--ease),
    border-color var(--dur-1) var(--ease);
}

.file-x:hover:not(:disabled) {
  color: var(--accent);
  border-color: var(--accent);
}

.file-x:disabled {
  cursor: not-allowed;
  opacity: 0.4;
}

.progress {
  height: 4px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--line);
}

.progress > span {
  display: block;
  width: 0;
  height: 100%;
  border-radius: inherit;
  background: var(--accent);
  transition: width 180ms linear;
}

.file-state.is-done .progress > span {
  background: var(--green);
}

.file-status {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11.5px;
  color: var(--ink-3);
}

.file-status .pct {
  margin-left: auto;
  font-family: var(--mono);
  font-size: 10px;
  font-variant-numeric: tabular-nums;
}

.upload-start {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  width: 100%;
  height: 38px;
  border-radius: 4px;
  background: var(--accent);
  color: #fff;
  font-size: 12.5px;
  font-weight: 500;
  transition: background var(--dur-1) var(--ease);
}

.upload-start svg {
  width: 13px;
  height: 13px;
}

.upload-start:hover:not(:disabled) {
  background: var(--accent-2);
}

.upload-start:disabled {
  cursor: wait;
  opacity: 0.6;
}

.upload-error {
  padding: 9px 11px;
  border: 1px solid rgb(161 43 34 / 28%);
  border-radius: var(--radius);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 11.5px;
  line-height: 1.5;
}

.upload-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
  font-size: 10.5px;
  color: var(--ink-3);
}

.upload-foot > span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.demo-link {
  color: var(--ink-3);
  font-size: 10.5px;
  text-decoration: underline;
  text-decoration-style: dotted;
  text-underline-offset: 3px;
}

.demo-link:hover {
  color: var(--accent);
}

@media (max-width: 960px) {
  .upload-page {
    padding: 44px 0 56px;
  }

  .hero-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 44px;
  }

  .hero-copy {
    max-width: none;
  }

  .hero-art {
    max-width: 520px;
    margin-inline: auto;
  }
}

@media (max-width: 560px) {
  .display {
    font-size: 2.4rem;
  }

  .dropzone,
  .file-state {
    min-height: 240px;
  }
}
</style>