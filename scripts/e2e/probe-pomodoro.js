// 番茄钟简单用例（Edge headless CDP）
// 用法：node scripts/e2e/probe-pomodoro.js
// 依赖：docker 全栈已起（http://localhost:8081）、演示账号 pm_demo_8212 / paperId=63
const { CDP, launch, sleep } = require('./cdp');

const BASE = 'http://localhost:8081';
const PAPER = 63;

const fill = (sel, val, evt = 'input') => `
(() => {
  const el = document.querySelector(${JSON.stringify(sel)});
  if (!el) return 'NO_EL';
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(val)});
  el.dispatchEvent(new Event(${JSON.stringify(evt)}, { bubbles: true }));
  return el.value;
})()`;

const clickBtn = (text) => `
(() => {
  const all = Array.from(document.querySelectorAll('button'));
  const el = all.find(e => (e.innerText||'').trim() === ${JSON.stringify(text)}) || all.find(e => (e.innerText||'').includes(${JSON.stringify(text)}));
  if (!el) return { ok:false, texts: all.map(e=>(e.innerText||'').trim().slice(0,12)).slice(0,20) };
  el.click(); return { ok:true, text:(el.innerText||'').trim() };
})()`;

const results = [];
function rec(id, name, pass, detail) {
  results.push({ id, name, pass, detail });
  console.log(`${pass ? 'PASS' : 'FAIL'}  ${id}  ${name}  — ${detail}`);
}

(async () => {
  const { proc, wsUrl } = await launch();
  try {
    const c = await CDP.connect(wsUrl);
    await c.send('Page.enable');
    await c.send('Runtime.enable');
    await c.send('DOM.enable');
    await c.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

    // 登录（演示账号）
    await c.goto(BASE + '/login');
    await sleep(800);
    await c.eval(fill('#username', 'pm_demo_8212'));
    await c.eval(fill('#password', 'Demo1234!'));
    await c.eval(clickBtn('登录'));
    await sleep(2500);

    // 阅读页
    await c.goto(`${BASE}/reader/${PAPER}`);
    for (let i = 0; i < 30; i++) {
      if (await c.eval(`!!document.querySelector('.pomodoro-fab')`)) break;
      await sleep(500);
    }
    await sleep(1000);
    // 等 PDF 页数出来（页号栏 v-if=pageCount）再量位置
    for (let i = 0; i < 40; i++) {
      if (await c.eval(`!!document.querySelector('.page-rail')`)) break;
      await sleep(500);
    }

    // P1 按钮在左下角页号栏内
    const pos = await c.eval(`(() => {
      const f = document.querySelector('.pomodoro-fab');
      if (!f) return null;
      const r = f.getBoundingClientRect();
      const railEl = document.querySelector('.page-rail');
      const rr = railEl ? railEl.getBoundingClientRect() : null;
      const st = document.querySelector('.page-stage').getBoundingClientRect();
      return { w: Math.round(r.width), h: Math.round(r.height), left: Math.round(r.left), right: Math.round(r.right),
               rail: rr ? { left: Math.round(rr.left), right: Math.round(rr.right) } : null,
               stageLeft: Math.round(st.left), text: (f.innerText || '').trim() };
    })()`);
    const inRail = pos && pos.rail && pos.left >= pos.rail.left && pos.right <= pos.rail.right;
    rec('P1', '阅读页左下角出现番茄按钮，且在页号栏内（不压正文）',
      !!(pos && inRail && pos.w <= 40 && pos.h >= 40),
      pos ? `按钮 ${pos.w}x${pos.h}，left=${pos.left} right=${pos.right}，页号栏 ${pos.rail ? `${pos.rail.left}~${pos.rail.right}` : '无'}，文字「${pos.text}」` : '未找到按钮');

    // P2 点击展开面板，默认 25 / 5
    await c.eval(`document.querySelector('.pomodoro-fab').click(); true`);
    await sleep(400);
    const panel = await c.eval(`(() => {
      const p = document.querySelector('.pomodoro-panel');
      if (!p) return null;
      const inputs = Array.from(p.querySelectorAll('input[type=number]')).map(i => i.value);
      const btns = Array.from(p.querySelectorAll('button')).map(b => (b.innerText || '').trim());
      return { inputs, btns, time: (p.querySelector('.pomodoro-time') || {}).innerText || '' };
    })()`);
    rec('P2', '点击番茄按钮展开面板，默认学习 25 分钟 / 休息 5 分钟',
      !!(panel && panel.inputs[0] === '25' && panel.inputs[1] === '5' && panel.btns.includes('开始') && panel.btns.includes('暂停') === false),
      panel ? `输入值 ${panel.inputs.join('/')}，按钮 ${panel.btns.join(' ')}，时间 ${panel.time}` : '面板未出现');

    // P3 开始计时 → 倒计时递减
    const startRes = await c.eval(`(() => {
      const p = document.querySelector('.pomodoro-panel');
      const b = Array.from(p.querySelectorAll('button')).find(x => (x.innerText||'').trim() === '开始');
      if (!b) return 'NO_BTN'; b.click(); return 'clicked';
    })()`);
    await sleep(1800);
    const running = await c.eval(`(() => {
      const p = document.querySelector('.pomodoro-panel');
      const b = Array.from(p.querySelectorAll('button')).find(x => (x.innerText||'').trim() === '暂停');
      return { pauseBtn: !!b, time: (p.querySelector('.pomodoro-time') || {}).innerText || '', status: (p.querySelector('.pomodoro-status') || {}).innerText || '' };
    })()`);
    rec('P3', '点击开始：按钮变「暂停」、倒计时递减', startRes === 'clicked' && running.pauseBtn && running.time !== '25:00',
      `时间 ${running.time}，状态「${running.status}」`);

    // P4 收起面板，图标上仍显示倒计时
    await c.eval(`document.querySelector('.pomodoro-fab').click(); true`);
    await sleep(350);
    const collapsed = await c.eval(`(() => ({
      panel: !!document.querySelector('.pomodoro-panel'),
      fabTime: (document.querySelector('.pomodoro-fab-time') || {}).innerText || '',
    }))()`);
    rec('P4', '收起面板后，图标上直接显示倒计时', collapsed.panel === false && /^\d{2}:\d{2}$/.test(collapsed.fabTime.trim()),
      `面板存在=${collapsed.panel}，图标文字 ${collapsed.fabTime}`);

    // P5 暂停 → 时间停住
    await c.eval(`document.querySelector('.pomodoro-fab').click(); true`);
    await sleep(300);
    await c.eval(`(() => { const p=document.querySelector('.pomodoro-panel'); const b=Array.from(p.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='暂停'); if(b) b.click(); })()`);
    await sleep(300);
    const t1 = await c.eval(`(document.querySelector('.pomodoro-panel .pomodoro-time') || {}).innerText || ''`);
    await sleep(1300);
    const t2 = await c.eval(`(document.querySelector('.pomodoro-panel .pomodoro-time') || {}).innerText || ''`);
    const paused = await c.eval(`(() => { const p=document.querySelector('.pomodoro-panel'); const b=Array.from(p.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='开始'); return !!b; })()`);
    rec('P5', '点击暂停：时间停止、按钮回到「开始」', t1 === t2 && paused, `t1=${t1} t2=${t2} 开始按钮存在=${paused}`);

    // P6 调整学习时长 +，重置后显示新时长
    await c.eval(`(() => {
      const row = document.querySelectorAll('.pomodoro-row')[0];
      const btns = row.querySelectorAll('button');
      btns[btns.length - 1].click();
    })()`);
    await sleep(250);
    const stepTimeout = await c.eval(`document.querySelector('.pomodoro-row input[type=number]').value`);
    await c.eval(`(() => { const p=document.querySelector('.pomodoro-panel'); const b=Array.from(p.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='重置'); if(b) b.click(); })()`);
    await sleep(250);
    const afterReset = await c.eval(`(() => ({ input: document.querySelector('.pomodoro-row input[type=number]').value, time: (document.querySelector('.pomodoro-panel .pomodoro-time') || {}).innerText || '' }))()`);
    rec('P6', '学习时长 +1 后重置：输入变 26，时间显示 26:00', stepTimeout === '26' && afterReset.input === '26' && afterReset.time.trim() === '26:00',
      `输入=${stepTimeout}，重置后 ${afterReset.input} / ${afterReset.time}`);

    // P7 刷新后设置仍在（localStorage）
    await c.goto(`${BASE}/reader/${PAPER}`);
    for (let i = 0; i < 30; i++) {
      if (await c.eval(`!!document.querySelector('.pomodoro-fab')`)) break;
      await sleep(500);
    }
    await c.eval(`document.querySelector('.pomodoro-fab').click(); true`);
    await sleep(400);
    const persisted = await c.eval(`document.querySelector('.pomodoro-row input[type=number]').value`);
    rec('P7', '刷新页面后，学习时长设置保留', persisted === '26', `刷新后输入=${persisted}`);

    // P8 计时结束 → 气泡（随机语录）+ 切到休息
    await c.eval(fill('.pomodoro-row input[type=number]', '1', 'change'));
    await sleep(200);
    // 先点开始（用真实时间算出结束点），再把 Date.now 快进 2 分钟模拟计时到点（不真的等 60 秒）
    await c.eval(`(() => { const p=document.querySelector('.pomodoro-panel'); const b=Array.from(p.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='开始'); if(b) b.click(); })()`);
    await sleep(400);
    await c.eval(`(() => { window.__pmNow = Date.now; Date.now = () => window.__pmNow() + 120000; })()`);
    await sleep(1200);
    const afterFinish = await c.eval(`(() => {
      const b = document.querySelector('.pomodoro-bubble');
      const p = document.querySelector('.pomodoro-panel');
      return {
        bubble: b ? (b.innerText || '').replace(/\\s+/g, ' ').trim() : '',
        mode: p ? (p.querySelector('.pomodoro-mode') || {}).innerText || '' : '',
        time: p ? (p.querySelector('.pomodoro-time') || {}).innerText || '' : '',
        startBtn: p ? !!Array.from(p.querySelectorAll('button')).find(x => (x.innerText||'').trim() === '开始') : false,
      };
    })()`);
    await c.eval(`(() => { if (window.__pmNow) Date.now = window.__pmNow; })()`);
    const hasQuote = /一张一弛|起居有常|久视伤血|日出而作|行到水穷处|采菊东篱下|非淡泊无以明志|不积跬步/.test(afterFinish.bubble);
    rec('P8', '倒计时结束：弹气泡（经典语录），自动切到休息并停在起点',
      hasQuote && afterFinish.mode.trim() === '休息' && afterFinish.startBtn,
      `${afterFinish.bubble || '（无气泡）'}｜模式=${afterFinish.mode} 时间=${afterFinish.time}`);

    // 截图留证（可选）
    try {
      await c.shot('C:\\Users\\86180\\Desktop\\软件工程\\PaperMind\\docs\\验收走查\\evidence\\pomodoro-finish.png');
    } catch (_) {}

    const failed = results.filter(r => !r.pass);
    console.log(`\nSUMMARY ${results.filter(r => r.pass).length}/${results.length} passed`);
    if (failed.length) process.exitCode = 1;
  } finally {
    proc.kill();
  }
})().catch(e => { console.error('FAIL:', e.message); process.exit(1); });
