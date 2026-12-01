const API_BASE = import.meta.env.VITE_API_BASE || ''

// auth 接口的统一请求：登录/注册是公开接口，不带令牌。
// 把后端 { code, message, data } 的失败信息转成中文 Error，供页面展示。
async function authRequest(url, { method = 'GET', body } = {}) {
  const options = { method, headers: { 'Content-Type': 'application/json' } }
  if (body) options.body = JSON.stringify(body)

  let response
  let result
  try {
    response = await fetch(`${API_BASE}${url}`, options)
    result = await response.json().catch(() => null)
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error('网络连接失败，请检查网络或后端服务是否启动')
    }
    throw error
  }

  if (!response.ok || !result || result.code !== 0) {
    const fallback = response.status === 401
      ? '用户名或密码不正确'
      : response.status === 400
        ? '请求参数有误，请检查输入'
        : `请求失败（HTTP ${response.status}）`
    throw new Error(result?.message || fallback)
  }

  return result.data
}

// 登录，成功返回 AuthToken { token, tokenType, expiresAt, user }
export function login(username, password) {
  return authRequest('/api/auth/login', { method: 'POST', body: { username, password } })
}

// 注册，成功返回与登录同构的 AuthToken（注册即登录）
export function register(username, password) {
  return authRequest('/api/auth/register', { method: 'POST', body: { username, password } })
}