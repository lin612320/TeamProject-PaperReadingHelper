import { useAuth } from '../composables/useAuth.js'

const API_BASE = (import.meta.env && import.meta.env.VITE_API_BASE) || ''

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
    const err = new Error('网络连接失败，请检查网络或后端服务是否启动')
    err.isNetworkError = true
    return err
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
    const msg = result?.message || friendlyMap[status]
    const err = new Error(msg || `请求失败（HTTP ${status}）`)
    err.status = status
    err.apiCode = result?.code
    return err
  }

  if (result && result.code !== 0) {
    const err = new Error(result.message || '操作失败，请稍后重试')
    err.status = response?.status || 0
    err.apiCode = result.code
    return err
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
  current: () => request('/api/weekly/current'),
  weekly: () => request('/api/weekly?limit=52'),
  report: id => request(`/api/weekly/${encodeURIComponent(id)}`),
}

export function getPaperChunks(paperId, page) {
  const params = new URLSearchParams({ size: '500' })
  if (page != null) params.set('page', page)
  return request(`/api/papers/${encodeURIComponent(paperId)}/chunks?${params}`, AbortSignal.timeout(5000))
}

// #156 阅读心跳：离开某页时上报该页停留时长 { paperId, page, durationMs }。
// 契约 1.4.0：失败静默重试一次，不弹错、不打断阅读。
// 所以本函数 fire-and-forget：断网 / 5xx 重试一次，其余（400/401/404）一律吞掉，
// 仅在控制台留调试日志，绝不向调用方抛错，也不触发登出跳转（避免后台上报打断阅读）。
export function reportHeartbeat(paperId, page, durationMs) {
  const url = `${API_BASE}/api/reading/heartbeat`
  const body = JSON.stringify({ paperId, page, durationMs })

  async function send() {
    return fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body,
    })
  }

  async function run() {
    let res
    try {
      res = await send()
    } catch {
      // 断网 / 后端未起：静默重试一次
      try {
        res = await send()
      } catch {
        console.debug('[heartbeat] 上报失败（网络），已忽略')
        return
      }
    }
    if (res.status >= 500) {
      // 服务端临时不可用：再试一次，仍失败则忽略
      try {
        await send()
      } catch {
        // 忽略
      }
      return
    }
    // 200 / 400 参数 / 401 失效 / 404 越权：都静默，不打断阅读
    if (!res.ok) {
      console.debug(`[heartbeat] 上报返回 ${res.status}，已忽略`)
    }
  }

  run()
}

// 获取文献列表
// kbId 可选：传知识库 id 时只返回该库文献；不传/空返回全部。
export async function getPapers(page = 1, size = 20, kbId = null) {
  const params = new URLSearchParams({ page: String(page), size: String(size) })
  if (kbId != null && kbId !== '') params.set('kbId', String(kbId))

  const data = await request(`/api/papers?${params.toString()}`)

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
// kbId 可选：指定存入的知识库；不传则进「未分类」。
export function uploadPaper(file, onProgress, kbId = null) {
  return new Promise((resolve, reject) => {
    const formData = new FormData()
    formData.append('file', file)
    if (kbId != null && kbId !== '') formData.append('kbId', String(kbId))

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

// 提问（25 秒超时，超过则中止并抛错）
// aiConfig 可选，包含用户在设置页配置的 apiKey/baseUrl/model
// paperIds 可选（#178 多文献问答，1–5 篇）：传则后端以 paperIds 为准、忽略 paperId；
// 不传时 payload 与 1.3.5 单篇逐字一致，保证回归行为不变。
export async function askQuestion(paperId, question, aiConfig = null, paperIds = null) {
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 25000)

  const payload = { paperId, question }
  if (Array.isArray(paperIds) && paperIds.length > 0) {
    payload.paperIds = paperIds
  }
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
export async function searchPapers(keyword, source = 'arxiv', page = 1, size = 10, year = null) {
  const params = new URLSearchParams({
    keyword,
    source,
    page: String(page),
    size: String(size),
  })
  if (year !== null && year !== undefined && year !== '') {
    params.set('year', String(year))
  }

  const data = await request(`/api/search?${params.toString()}`)

  return {
    items: data?.items ?? [],
    total: data?.total ?? null,
    totals: data?.totals ?? null,
    degraded: data?.degraded === true,
    cached: data?.cached === true,
  }
}

// 把检索到的一条论文导入本库
// 入参是 /api/search 返回的 PaperMeta 原样回传
// kbId 可选：指定导入到哪个知识库；不传则进「未分类」。
// 返回 { paperId }
export async function importPaper(paperMeta, kbId = null) {
  const payload = { ...paperMeta }
  if (kbId != null && kbId !== '') payload.kbId = kbId

  let response
  let result
  try {
    response = await fetch(`${API_BASE}/api/papers/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify(payload),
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

// 非 GET 请求统一封装：复用鉴权头 / 401 登出 / 错误翻译逻辑。
// body 为对象时序列化为 JSON；DELETE 等无 body 传 null。
async function mutate(method, url, body = null) {
  let response
  let result
  try {
    response = await fetch(`${API_BASE}${url}`, {
      method,
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: body ? JSON.stringify(body) : undefined,
    })
    result = await response.json().catch(() => null)
  } catch (error) {
    throw formatApiError(error)
  }

  if (!response.ok || !result || result.code !== 0) {
    if (isUnauthorized(response, result)) handleUnauthorized()
    throw formatApiError(null, response, result)
  }

  return result?.data ?? null
}

// —— 知识库（#157）——
// 契约 1.4.1：列表含 { id, name, isDefault, paperCount }；未分类 isDefault=true 固定在前。
export async function listKnowledgeBases() {
  const data = await request('/api/kb')
  return Array.isArray(data?.items) ? data.items : []
}

export function createKnowledgeBase(name) {
  return mutate('POST', '/api/kb', { name })
}

export function renameKnowledgeBase(id, name) {
  return mutate('PATCH', `/api/kb/${encodeURIComponent(id)}`, { name })
}

export function deleteKnowledgeBase(id) {
  return mutate('DELETE', `/api/kb/${encodeURIComponent(id)}`)
}

// —— 书签 ——
export async function listBookmarks(paperId) {
  const data = await request(`/api/papers/${encodeURIComponent(paperId)}/bookmarks`)
  return Array.isArray(data?.items) ? data.items : []
}

export function createBookmark(paperId, payload) {
  return mutate('POST', `/api/papers/${encodeURIComponent(paperId)}/bookmarks`, payload)
}

export function updateBookmark(paperId, bookmarkId, payload) {
  return mutate(
    'PATCH',
    `/api/papers/${encodeURIComponent(paperId)}/bookmarks/${encodeURIComponent(bookmarkId)}`,
    payload
  )
}

export function deleteBookmark(paperId, bookmarkId) {
  return mutate(
    'DELETE',
    `/api/papers/${encodeURIComponent(paperId)}/bookmarks/${encodeURIComponent(bookmarkId)}`
  )
}

// —— 批注 ——
export async function listAnnotations(paperId) {
  const data = await request(`/api/papers/${encodeURIComponent(paperId)}/annotations`)
  return Array.isArray(data?.items) ? data.items : []
}

export function createAnnotation(paperId, payload) {
  return mutate('POST', `/api/papers/${encodeURIComponent(paperId)}/annotations`, payload)
}

export function updateAnnotation(paperId, annotationId, payload) {
  return mutate(
    'PATCH',
    `/api/papers/${encodeURIComponent(paperId)}/annotations/${encodeURIComponent(annotationId)}`,
    payload
  )
}

export function deleteAnnotation(paperId, annotationId) {
  return mutate(
    'DELETE',
    `/api/papers/${encodeURIComponent(paperId)}/annotations/${encodeURIComponent(annotationId)}`
  )
}
