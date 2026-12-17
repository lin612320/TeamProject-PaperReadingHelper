// 番茄钟逻辑单测（纯 Node，不启浏览器）
// 用法：cd frontend && node tests/test-pomodoro-logic.mjs
import { pathToFileURL } from 'url';
import path from 'path';
import { fileURLToPath } from 'url';

const here = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.join(here, '..', 'src');

// ---- 浏览器环境替身 ----
const store = new Map();
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
};
globalThis.document = {
  visibilityState: 'visible',
  addEventListener: () => {},
  removeEventListener: () => {},
  createElement: () => ({ innerHTML: '', content: {}, style: {}, setAttribute: () => {} }),
  createTextNode: () => ({}),
  createComment: () => ({}),
};
globalThis.window = globalThis;

const realWarn = console.warn;
console.warn = () => {};

const { usePomodoro } = await import(pathToFileURL(path.join(SRC, 'composables/usePomodoro.js')).href);
const { POMODORO_QUOTES, pickPomodoroQuote } = await import(
  pathToFileURL(path.join(SRC, 'constants/pomodoroQuotes.js')).href
);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const results = [];
function rec(id, name, pass, detail) {
  results.push({ id, name, pass, detail });
  console.log(`${pass ? 'PASS' : 'FAIL'}  ${id}  ${name}  — ${detail}`);
}

// L1 默认值
{
  const p = usePomodoro();
  rec('L1', '默认学习 25 / 休息 5，未开始',
    p.focusMin.value === 25 && p.breakMin.value === 5 && p.running.value === false && p.formatted.value === '25:00',
    `${p.focusMin.value}/${p.breakMin.value} ${p.formatted.value} running=${p.running.value}`);
  store.clear();
}

// L2 夹紧 1~180 + localStorage 读回
{
  const p = usePomodoro();
  p.setDurations(0, 999);
  const clamped = `${p.focusMin.value}/${p.breakMin.value}`;
  p.setDurations(30, 10);
  const saved = store.get('papermind.pomodoro.v1');
  const p2 = usePomodoro();
  rec('L2', '时长夹紧 1~180，刷新后从 localStorage 读回',
    clamped === '1/180' && p.focusMin.value === 30 && p.breakMin.value === 10 && p.formatted.value === '30:00'
      && p2.focusMin.value === 30 && p2.breakMin.value === 10,
    `夹紧=${clamped} 存储=${saved} 新实例=${p2.focusMin.value}/${p2.breakMin.value}`);
}

// L3 开始 → 倒计时递减
let p3;
{
  p3 = usePomodoro();
  p3.setDurations(30, 10);
  p3.start();
  const t0 = p3.formatted.value;
  await sleep(1300);
  const t1 = p3.formatted.value;
  rec('L3', '开始计时后倒计时递减', p3.running.value === true && t1 !== t0, `${t0} → ${t1}`);
}

// L4 暂停 → 冻结
{
  p3.pause();
  const a = p3.formatted.value;
  await sleep(700);
  const b = p3.formatted.value;
  rec('L4', '暂停后时间停止、running=false', p3.running.value === false && a === b, `${a} = ${b}`);
}

// L5 重置
{
  p3.reset();
  rec('L5', '重置后回到 30:00', p3.formatted.value === '30:00' && p3.running.value === false, p3.formatted.value);
}

// L6 到点：onFinish + 切休息 + 停在起点（Date.now 快进，不真等 1 分钟）
{
  const fired = [];
  const p = usePomodoro({ onFinish: (m) => fired.push(m) });
  p.setDurations(1, 1);
  p.start();
  await sleep(300);
  const origNow = Date.now;
  Date.now = () => origNow() + 120000;
  await sleep(600);
  Date.now = origNow;
  rec('L6', '倒计时结束：触发 onFinish(focus)，切到休息并停在 01:00',
    fired.length === 1 && fired[0] === 'focus' && p.mode.value === 'break' && p.running.value === false && p.formatted.value === '01:00',
    `fired=${fired.join(',')} mode=${p.mode.value} running=${p.running.value} ${p.formatted.value}`);
}

// L7 语录库：8 条，抽 200 次无连续重复、无越界
{
  const texts = new Set(POMODORO_QUOTES.map((q) => q.text));
  let last = null;
  let consecutive = 0;
  let outside = 0;
  for (let i = 0; i < 200; i++) {
    const q = pickPomodoroQuote();
    if (!texts.has(q.text)) outside++;
    if (q.text === last) consecutive++;
    last = q.text;
  }
  rec('L7', '语录库 8 条；抽 200 次无连续重复、无越界',
    POMODORO_QUOTES.length === 8 && consecutive === 0 && outside === 0,
    `条数=${POMODORO_QUOTES.length} 连续重复=${consecutive} 越界=${outside}`);
}

console.warn = realWarn;
const passed = results.filter((r) => r.pass).length;
console.log(`\nSUMMARY ${passed}/${results.length} passed`);
if (passed !== results.length) process.exitCode = 1;
