<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getBookmarkStyle } from '../constants/readerMarks'

const props = defineProps({
  count: Number,
  current: Number,
  rendered: Number,
  canvases: Map,
  thumbnails: Boolean,
  bookmarkedPages: { type: Map, default: () => new Map() },
})
defineEmits(['toggle', 'close', 'jump'])

const list = ref(null)
const preview = ref(null)
const previewCanvas = ref(null)
const visible = new Set()
let observer
let hoverTimer

// 直接缩小 PDF.js 已画好的画布，保留旋转方向，不重复解析或渲染 PDF。
function paint(target, page) {
  const source = props.canvases.get(page)
  if (!source?.width || !target || page > props.rendered) return
  const ratio = Math.min(360 / source.width, 460 / source.height)
  target.width = Math.round(source.width * ratio)
  target.height = Math.round(source.height * ratio)
  const ctx = target.getContext('2d')
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(source, 0, 0, target.width, target.height)
}

function hidePreview() {
  clearTimeout(hoverTimer)
  preview.value = null
}

function hover(event, page) {
  hidePreview()
  if (props.thumbnails || event.pointerType === 'touch' || page > props.rendered) return
  const button = event.currentTarget
  hoverTimer = setTimeout(async () => {
    const height = list.value.parentElement.clientHeight
    const top = button.offsetTop - list.value.scrollTop + list.value.offsetTop + button.clientHeight / 2
    const half = Math.min(146, height / 2)
    preview.value = { page, top: Math.min(height - half, Math.max(half, top)) }
    await nextTick()
    paint(previewCanvas.value, page)
  }, 350)
}

function followPage() {
  const el = list.value
  const button = el?.children[props.current - 1]
  if (!button) return
  const top = button.offsetTop - el.scrollTop
  if (top < 0 || top + button.offsetHeight > el.clientHeight) {
    el.scrollTop = button.offsetTop - (el.clientHeight - button.offsetHeight) / 2
  }
}

function observePages() {
  hidePreview()
  observer?.disconnect()
  visible.clear()
  if (props.thumbnails) {
    observer = new IntersectionObserver(entries => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting) {
          visible.add(target)
          paint(target, Number(target.dataset.page))
        } else if (visible.delete(target)) {
          target.width = target.height = 0
        }
      }
    }, { root: list.value, rootMargin: '220px 0px' })
    list.value.querySelectorAll('canvas').forEach(el => observer.observe(el))
  }
  followPage()
}

onMounted(observePages)
watch(() => props.thumbnails, observePages, { flush: 'post' })
watch(() => props.current, followPage, { flush: 'post' })
watch(() => props.rendered, (count, previous) => {
  for (const el of visible) {
    const page = Number(el.dataset.page)
    if (page > previous && page <= count) paint(el, page)
  }
})
onBeforeUnmount(() => {
  hidePreview()
  observer?.disconnect()
})
</script>

<template>
  <nav class="page-rail" :class="{ thumbnails }" aria-label="页码导航">
    <header>
      <button type="button" :title="thumbnails ? '切换为页码' : '切换为缩略图'"
        :aria-label="thumbnails ? '切换为页码' : '切换为缩略图'" @click="$emit('toggle')">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path v-if="thumbnails" d="M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11"/>
          <path v-else d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"/>
        </svg>
      </button>
      <strong v-if="thumbnails">页面预览</strong>
      <button v-if="thumbnails" type="button" title="收起导航" aria-label="收起导航" @click="$emit('close')">×</button>
    </header>
    <div class="pages" ref="list" @scroll="hidePreview">
      <button v-for="page in count" :key="page" type="button" class="rail-page"
        :aria-current="page === current ? 'page' : undefined" :aria-label="`第 ${page} 页`"
        @pointerenter="hover($event, page)" @pointerleave="hidePreview"
        @click="hidePreview(); $emit('jump', page)">
        <span v-if="thumbnails" class="sheet"><canvas :data-page="page"></canvas></span>
        <span class="rail-num">
          {{ page }}
          <i
            v-if="bookmarkedPages.get(page)?.length"
            class="rail-bm-dot"
            :style="{ background: getBookmarkStyle(bookmarkedPages.get(page)[0].style).color }"
            :title="bookmarkedPages.get(page).map((b) => b.title).join(' / ')"
          ></i>
        </span>
      </button>
    </div>
    <div v-if="preview" class="preview" :style="{ top: preview.top + 'px' }" aria-hidden="true">
      <canvas ref="previewCanvas"></canvas>
      第 {{ preview.page }} 页
    </div>
  </nav>
</template>

<style scoped>
.page-rail {
  position: relative;
  z-index: 4;
  display: flex;
  flex-direction: column;
  width: 44px;
  height: 100%;
  flex: none;
  background: var(--paper-deep);
  border-right: 1px solid var(--line);
  color: var(--ink-2);
}
.thumbnails { width: 166px; }
header { display: flex; align-items: center; justify-content: space-evenly; min-height: 44px; font-size: 12px; }
header button { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 6px; font-size: 19px; }
svg { width: 17px; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; }
.pages { position: relative; overflow: auto; overscroll-behavior: contain; scrollbar-width: none; padding-bottom: 8px; margin-bottom: var(--timer-space, 0); }
.rail-page { display: grid; justify-items: center; width: 100%; padding: 2px 0; gap: 6px; font: 11px/20px var(--mono); }
.rail-page span:last-child { position: relative; min-width: 28px; border-radius: 5px; }
.rail-bm-dot {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
header button:hover, .rail-page:hover span:last-child { background: var(--surface); }
.rail-page[aria-current] span:last-child { background: var(--accent); color: white; }
.thumbnails .rail-page { padding: 6px 0 10px; }
.sheet { width: 124px; height: 158px; display: grid; place-items: center; }
canvas { display: block; width: 100%; height: 100%; object-fit: contain; }
.sheet canvas { width: 124px; height: 158px; filter: drop-shadow(0 2px 3px #29170624); }
[aria-current] .sheet { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 2px; }
.preview {
  position: absolute;
  display: flex;
  flex-direction: column;
  max-height: calc(100% - 12px);
  left: calc(100% + 10px);
  translate: 0 -50%;
  width: 196px;
  padding: 9px;
  background: var(--surface);
  box-shadow: var(--shadow-2);
  border: 1px solid var(--line);
  border-radius: 10px;
  text-align: center;
  font-size: 12px;
  pointer-events: none;
}
.preview canvas { height: min(230px, 40vh); min-height: 0; margin-bottom: 6px; }
</style>
