<script setup>
import { ref } from 'vue'

const props = defineProps({
  kbList: {
    type: Array,
    default: () => [],
  },
  selectedKb: {
    type: String,
    default: '',
  },
  busy: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['select', 'create', 'rename', 'remove'])

const showNewKb = ref(false)
const newKbName = ref('')

function closeNewKbForm() {
  showNewKb.value = false
  newKbName.value = ''
}

function handleCreate() {
  const name = newKbName.value.trim()
  if (!name || props.busy) return
  emit('create', name, closeNewKbForm)
}
</script>

<template>
  <!-- #157 知识库栏：新建 / 改名 / 删除 + 按库筛选；「未分类」固定可见不可改删 -->
  <section class="kb-bar" aria-label="知识库">
    <div class="kb-list">
      <button
        class="kb-chip"
        :class="{ 'is-active': selectedKb === '' }"
        type="button"
        @click="emit('select', '')"
      >
        <span class="kb-name">全部文献</span>
      </button>
      <button
        v-for="kb in kbList"
        :key="kb.id"
        class="kb-chip"
        :class="{ 'is-active': selectedKb === String(kb.id) }"
        type="button"
        @click="emit('select', String(kb.id))"
      >
        <span class="kb-name">{{ kb.name }}</span>
        <span class="kb-count">{{ kb.paperCount ?? 0 }}</span>
        <span v-if="!kb.isDefault" class="kb-actions" @click.stop>
          <button
            class="kb-icon"
            type="button"
            title="改名"
            aria-label="改名"
            :disabled="busy"
            @click="emit('rename', kb)"
          >✎</button>
          <button
            class="kb-icon"
            type="button"
            title="删除"
            aria-label="删除"
            :disabled="busy"
            @click="emit('remove', kb)"
          >🗑</button>
        </span>
      </button>
    </div>

    <div class="kb-new">
      <button
        v-if="!showNewKb"
        class="btn btn-ghost btn-sm"
        type="button"
        :disabled="busy"
        @click="showNewKb = true"
      >
        + 新建库
      </button>
      <form v-else class="kb-new-form" @submit.prevent="handleCreate">
        <input
          v-model="newKbName"
          type="text"
          placeholder="知识库名称"
          maxlength="30"
          autofocus
        />
        <button class="btn btn-primary btn-sm" type="submit" :disabled="busy">创建</button>
        <button class="btn btn-ghost btn-sm" type="button" @click="closeNewKbForm">取消</button>
      </form>
    </div>
  </section>
</template>

<style scoped>
.kb-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 22px;
}

.kb-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.kb-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 12px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--paper);
  color: var(--ink-2);
  font-size: 12px;
  cursor: pointer;
  transition: all var(--dur-2) var(--ease);
}

.kb-chip:hover {
  border-color: var(--line-2);
  color: var(--ink);
}

.kb-chip.is-active {
  border-color: var(--accent);
  background: var(--accent);
  color: #fff;
}

.kb-name {
  font-weight: 500;
}

.kb-count {
  font-family: var(--mono);
  font-size: 10.5px;
  opacity: 0.75;
}

.kb-chip.is-active .kb-count {
  opacity: 0.9;
}

.kb-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin-left: 2px;
}

.kb-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: inherit;
  font-size: 11px;
  line-height: 1;
  cursor: pointer;
  opacity: 0.6;
  transition: opacity var(--dur-2) var(--ease), background var(--dur-2) var(--ease);
}

.kb-icon:hover:not(:disabled) {
  opacity: 1;
  background: rgb(255 255 255 / 18%);
}

.kb-chip:not(.is-active) .kb-icon:hover:not(:disabled) {
  background: var(--line);
}

.kb-icon:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.kb-new {
  flex: none;
}

.kb-new-form {
  display: flex;
  align-items: center;
  gap: 6px;
}

.kb-new-form input {
  height: 30px;
  width: 140px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--paper);
  color: var(--ink);
  font-size: 12px;
  outline: none;
}

.kb-new-form input:focus {
  border-color: var(--accent);
}
</style>
