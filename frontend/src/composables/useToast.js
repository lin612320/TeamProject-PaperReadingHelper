import { ref } from 'vue'

// 全局单例：所有组件共享同一份 toast 队列，在 App.vue 统一渲染。
// 用于 #70 的「登录已失效」等跨路由存活的统一提示，避免红色裸文本 / 白屏。
const toasts = ref([])
let nextId = 0

export function useToast() {
  function show(message, type = 'info', duration = 3200) {
    const id = ++nextId
    toasts.value.push({ id, message, type })
    if (duration > 0) {
      setTimeout(() => dismiss(id), duration)
    }
    return id
  }

  function dismiss(id) {
    toasts.value = toasts.value.filter((t) => t.id !== id)
  }

  function error(message) {
    return show(message, 'error')
  }

  function info(message) {
    return show(message, 'info')
  }

  return { toasts, show, error, info, dismiss }
}