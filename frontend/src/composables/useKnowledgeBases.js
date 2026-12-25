import { ref } from 'vue'
import {
  listKnowledgeBases,
  createKnowledgeBase,
  renameKnowledgeBase,
  deleteKnowledgeBase,
} from '../api/papers'

/**
 * 知识库列表 / 选中库 / 增删改的共享逻辑（#157）。
 *
 * - selectDefault=true：上传、检索页使用。未选或所选库已不存在时自动回落到「未分类」。
 * - selectDefault=false：文献库页使用。selectedKb='' 表示「全部文献」，仅清掉失效的选中项。
 */
export function useKnowledgeBases({ selectDefault = false } = {}) {
  const kbList = ref([])
  const selectedKb = ref('')
  const kbBusy = ref(false)

  function syncSelection() {
    const stillExists = kbList.value.some((kb) => String(kb.id) === selectedKb.value)
    if (stillExists) return

    if (selectDefault) {
      const defaultKb = kbList.value.find((kb) => kb.isDefault)
      selectedKb.value = defaultKb ? String(defaultKb.id) : ''
    } else {
      selectedKb.value = ''
    }
  }

  async function loadKbs({ silent = false } = {}) {
    try {
      kbList.value = await listKnowledgeBases()
      syncSelection()
      return true
    } catch (error) {
      if (silent) return false
      throw error
    }
  }

  async function createKb(name) {
    if (kbBusy.value) return null
    kbBusy.value = true
    try {
      const created = await createKnowledgeBase(name)
      await loadKbs({ silent: true })
      // 建库后自动选中新库，便于直接验证「建库后出现在列表」
      if (created?.id != null) selectedKb.value = String(created.id)
      return created
    } finally {
      kbBusy.value = false
    }
  }

  async function renameKb(kb, name) {
    if (!kb || kb.isDefault || kbBusy.value) return false
    kbBusy.value = true
    try {
      await renameKnowledgeBase(kb.id, name)
      await loadKbs({ silent: true })
      return true
    } finally {
      kbBusy.value = false
    }
  }

  async function deleteKb(kb) {
    if (!kb || kb.isDefault || kbBusy.value) return false
    kbBusy.value = true
    try {
      await deleteKnowledgeBase(kb.id)
      // 删的是当前选中的库时先复位；文献库页回到「全部」，上传/检索页由 loadKbs 选回「未分类」
      if (selectedKb.value === String(kb.id)) selectedKb.value = ''
      await loadKbs({ silent: true })
      return true
    } finally {
      kbBusy.value = false
    }
  }

  return {
    kbList,
    selectedKb,
    kbBusy,
    loadKbs,
    createKb,
    renameKb,
    deleteKb,
  }
}
