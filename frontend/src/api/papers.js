import { useAuth } from '../composables/useAuth'

const API_BASE = import.meta.env.VITE_API_BASE || ''

const { auth, clearAuth } = useAuth()

// #70 并发请求可能同时拿到 401；只处理第一次，避免重复登出 / 重复弹提示。
let handling401 = false
function handleUnauthorized() {
  if (handling401) return
  handling401 = true
  // clearAuth('expired') 会触发 App.vue 的 token watch → 跳登录页 + 弹「登录已失效」
  clearAuth('expired')
  setTimeout(() => {
    handling401 = false
  }, 1500)
}

function isUnauthorized(response, result) {
  return response?.status === 401 || result?.code === 6002
}

// 受保护接口统一带令牌；每次请求实时读取当前 token（登出后不会带旧值）。
// 无令牌时不带头，由后端按未授权处理。
function authHeaders() {
  const token = auth.value?.token
  return token ? { Authorization: `Bearer ${token}` } : {}
}

// 将各种异常统一转换为人话
function formatApiError(error, response, result) {
  if (error?.name === 'AbortError') {
    return new Error('请求超时，请稍后重试')
  }

  if (error instanceof TypeError) {
    return new Error('网络连接失败，请检查网络或后端服务是否启动')
  }

  if (response && !response.ok) {
    const status = response.status
    const friendlyMap = {
      400: '请求参数有误，请检查输入',
      401: '登录已失效，请重新登录',
      403: '没有权限执行此操作',
      404: '请求的资源不存在',
      413: '文件过大，请选择更小的文件',
      422: '提交的数据格式有误',
      429: '请求过于频繁，请稍后再试',
      500: '服务器内部错误，请稍后重试',
      502: '服务器暂时不可用，请稍后重试',
      503: '服务器正在维护，请稍后重试',
      504: '服务器响应超时，请稍后重试',
    }
    const msg = friendlyMap[status] || result?.message
    if (msg) return new Error(msg)
    return new Error(`请求失败（HTTP ${status}）`)
  }

  if (result && result.code !== 0) {
    return new Error(result.message || '操作失败，请稍后重试')
  }

  if (error instanceof Error) return error
  return new Error('操作失败，请稍后重试')
}

// 扫描件（无文字层）的标识：后端 ai-service 抛 NOT_PDF + 该文案，
// 经 ParseService 包装后出现在 parse_error 里。
const NO_TEXT_LAYER_MARKERS = ['PDF 中没有可用的文字', '没有可用的文字']

// 把后端 parse_error 翻译成用户能看懂的中文提示，
// 并对扫描件（无文字层）给出明确说明 + 下一步建议。
// 返回 { kind, title, suggestion }：
//   kind = 'no-text-layer'  扫描件，需 OCR（本轮范围外）
//   kind = 'other'          其他可读失败原因（原样展示）
//   kind = 'unknown'        无详情或不可读，给通用提示
export function getParseFailureInfo(parseError) {
  const text = typeof parseError === 'string' ? parseError.trim() : ''

  if (text && NO_TEXT_LAYER_MARKERS.some((marker) => text.includes(marker))) {
    return {
      kind: 'no-text-layer',
      title: '该 PDF 无文字层，暂不支持，需 OCR',
      suggestion: '请换用带文字层的 PDF 后重新上传。',
    }
  }

  // 其余失败：后端已针对超时/连不上等写了可读中文原因，
  // 但 NOT_PDF 等被包成「AI 服务返回 N：{...}」时不可读，退回通用提示。
  const readable = text && !text.includes('AI 服务返回')
  return {
    kind: readable ? 'other' : 'unknown',
    title: readable ? text : '解析未成功，请稍后刷新查看。',
    suggestion: readable ? '请稍后刷新重试。' : '',
  }
}

// 统一处理后端返回结果
async function request(url, signal) {
  let response
  let result
  try {
    response = await fetch(`${API_BASE}${url}`, { headers: authHeaders(), signal })
    result = await response.json().catch(() => null)
  } catch (error) {
    throw formatApiError(error)
  }

  if (!response.ok || !result || result.code !== 0) {
    if (isUnauthorized(response, result)) handleUnauthorized()
    throw formatApiError(null, response, result)
  }

  return result.data
}

export const learningRecords = {
  calendar: (from, to) => request(`/api/stats/calendar?from=${from}&to=${to}`),
  day: date => request(`/api/stats/day?date=${date}`),
  weekly: () => request('/api/weekly?limit=52'),
  report: id => request(`/api/weekly/${encodeURIComponent(id)}`),
}

// 获取文献列表
export async function getPapers(page = 1, size = 20) {
  const data = await request(
    `/api/papers?page=${page}&size=${size}`
  )

  return { items: data?.items ?? [], total: data?.total ?? 0 }
}

// 获取单篇文献详情，用于查询解析状态
export async function getPaper(paperId) {
  return request(`/api/papers/${encodeURIComponent(paperId)}`)
}

export async function getPaperPages(paperId) {
  const data = await request(`/api/papers/${encodeURIComponent(paperId)}/pages`, AbortSignal.timeout(3000))
  return data?.items ?? []
}

// 上传 PDF 文献（支持上传进度回调）
export function uploadPaper(file, onProgress) {
  return new Promise((resolve, reject) => {
    const formData = new FormData()
    formData.append('file', file)

    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE}/api/papers`)
    const token = auth.value?.token
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)

    if (onProgress) {
      xhr.upload.addEventListener('progress', (event) => {
        if (event.lengthComputable) {
          onProgress(Math.round((event.loaded / event.total) * 100))
        }
      })
    }

    xhr.addEventListener('load', () => {
      let result = null
      try {
        result = JSON.parse(xhr.responseText)
      } catch {
        reject(new Error('服务器返回了无法解析的响应'))
        return
      }

      if (xhr.status >= 200 && xhr.status < 300 && result?.code === 0) {
        resolve(result.data)
        return
      }

      if (xhr.status === 401 || result?.code === 6002) handleUnauthorized()

      const statusFriendly = {
        400: '请求参数有误，请检查输入',
        401: '登录已失效，请重新登录',
        403: '没有权限执行此操作',
        404: '请求的资源不存在',
        413: '文件过大，请选择更小的文件',
        422: '提交的数据格式有误',
        429: '请求过于频繁，请稍后再试',
        500: '服务器内部错误，请稍后重试',
        502: '服务器暂时不可用，请稍后重试',
        503: '服务器正在维护，请稍后重试',
        504: '服务器响应超时，请稍后重试',
      }
      reject(new Error(result?.message || statusFriendly[xhr.status] || '上传失败，请稍后重试'))
    })

    xhr.addEventListener('error', () => {
      reject(new Error('网络连接失败，请检查后端服务是否启动'))
    })

    xhr.send(formData)
  })
}

// 针对单篇论文提问（25 秒超时，超过则中止并抛错）
// aiConfig 可选，包含用户在设置页配置的 apiKey/baseUrl/model
export async function askQuestion(paperId, question, aiConfig = null) {
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 25000)

  const payload = { paperId, question }
  if (aiConfig) {
    payload.apiKey = aiConfig.apiKey
    payload.baseUrl = aiConfig.baseUrl
    payload.model = aiConfig.model
  }

  let response
  let result
  try {
    response = await fetch(`${API_BASE}/api/qa/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(payload),
      signal: controller.signal,
    })

    result = await response.json().catch(() => null)
  } catch (error) {
    if (error?.name === 'AbortError') {
      throw new Error('AI 服务响应超时（>25s），请稍后重试')
    }
    throw formatApiError(error)
  } finally {
    clearTimeout(timeoutId)
  }

  if (!response.ok || !result || result.code !== 0) {
    if (isUnauthorized(response, result)) handleUnauthorized()
    throw formatApiError(null, response, result)
  }

  return result.data
}

// 关键词检索外部学术库
// source 默认 arxiv；返回 { items, total, degraded, cached }
export async function searchPapers(keyword, source = 'arxiv', page = 1, size = 10) {
  const params = new URLSearchParams({
    keyword,
    source,
    page: String(page),
    size: String(size),
  })

  const data = await request(`/api/search?${params.toString()}`)

  return {
    items: data?.items ?? [],
    total: data?.total ?? 0,
    degraded: data?.degraded === true,
    cached: data?.cached === true,
  }
}

// 把检索到的一条论文导入本库
// 入参是 /api/search 返回的 PaperMeta 原样回传
// 返回 { paperId }
export async function importPaper(paperMeta) {
  let response
  let result
  try {
    response = await fetch(`${API_BASE}/api/papers/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(paperMeta),
    })
    result = await response.json().catch(() => null)
  } catch (error) {
    throw formatApiError(error)
  }

  if (!response.ok || !result || result.code !== 0) {
    if (isUnauthorized(response, result)) handleUnauthorized()
    throw formatApiError(null, response, result)
  }

  return result.data
}

// 划词翻译 / 术语解释
// mode: translate | term
// 返回 { translation, explanation, mode, truncated }
// aiConfig 可选，包含用户在设置页配置的 apiKey/baseUrl/model
export async function explainText(text, mode = 'translate', { paperId = null, context = null, aiConfig = null } = {}) {
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 15000)

  const payload = { text, mode }
  if (paperId) payload.paperId = paperId
  if (context) payload.context = context
  if (aiConfig) {
    payload.apiKey = aiConfig.apiKey
    payload.baseUrl = aiConfig.baseUrl
    payload.model = aiConfig.model
  }

  let response
  let result
  try {
    response = await fetch(`${API_BASE}/api/explain`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(payload),
      signal: controller.signal,
    })
    result = await response.json().catch(() => null)
  } catch (error) {
    if (error?.name === 'AbortError') {
      throw new Error('解释服务响应超时（>15s），请稍后重试')
    }
    throw formatApiError(error)
  } finally {
    clearTimeout(timeoutId)
  }

  if (!response.ok || !result || result.code !== 0) {
    if (isUnauthorized(response, result)) handleUnauthorized()
    throw formatApiError(null, response, result)
  }

  return result.data
}
