// 阅读页专项：解析完成后是否渲染、页码是否正常、滚动是否稳定
const path = require('path');
const { CDP, launch, sleep } = require('./cdp');

const BASE = 'http://localhost:8081';
const OUT = 'C:\\Users\\86180\\Desktop\\软件工程\\PaperMind\\docs\\验收走查\\彩排-2026-12-09';

const fill = (sel, val) => `
(() => {
  const el = document.querySelector(${JSON.stringify(sel)});
  if (!el) return 'NO_EL';
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(val)});
  el.dispatchEvent(new Event('input', { bubbles: true }));
  return el.value;
})()`;

const clickBtn = (text) => `
(() => {
  const all = Array.from(document.querySelectorAll('button'));
  const el = all.find(e => (e.innerText||'').trim() === ${JSON.stringify(text)}) || all.find(e => (e.innerText||'').includes(${JSON.stringify(text)}));
  if (!el) return { ok:false, texts: all.map(e=>(e.innerText||'').trim().slice(0,12)).slice(0,15) };
  el.click(); return { ok:true, text:(el.innerText||'').trim() };
})()`;

(async () => {
  const { proc, wsUrl } = await launch();
  try {
    const c = await CDP.connect(wsUrl);
    await c.send('Page.enable'); await c.send('Runtime.enable'); await c.send('DOM.enable');
    await c.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

    // 登录（用彩排时建的账号，密码已知）
    await c.goto(BASE + '/login'); await sleep(700);
    await c.eval(fill('#username', 'pm_demo_8212'));
    await c.eval(fill('#password', 'Demo1234!'));
    await c.eval(clickBtn('登录'));
    await sleep(2500);
    console.log('[登录后]', await c.eval('location.pathname'));

    // 打开已解析完成的 paper 63
    await c.goto(BASE + '/reader/63');
    await sleep(6000);
    console.log('[阅读页] path:', await c.eval('location.pathname'));
    console.log('[阅读页] canvas 数:', await c.eval(`document.querySelectorAll('canvas').length`));
    console.log('[阅读页] 仍显示加载中:', await c.eval(`document.body.innerText.includes('正在加载文档')`));
    console.log('[阅读页] 页码显示:', await c.eval(`(()=>{const m=document.body.innerText.match(/(\\d+)\\s*\\/\\s*(\\d+)/);return m?m[0]:'(未找到)';})()`));
    await c.shot(path.join(OUT, 'R1-reader-opened.png'));

    // 滚动并观察页码是否单调
    const seq = [];
    for (let i = 0; i < 6; i++) {
      await c.eval('window.scrollBy(0, 900)');
      await sleep(900);
      const p = await c.eval(`(()=>{const m=document.body.innerText.match(/(\\d+)\\s*\\/\\s*(\\d+)/);return m?Number(m[1]):null;})()`);
      seq.push(p);
    }
    console.log('[滚动页码序列]', JSON.stringify(seq));
    const mono = seq.filter(x => x !== null).every((v, i, a) => i === 0 || v >= a[i - 1]);
    console.log('[页码单调不减]:', mono);
    await c.shot(path.join(OUT, 'R2-reader-scrolled.png'));

    // 渲染页数（已渲染 canvas 高度累计）
    console.log('[渲染健康] canvas 尺寸:', await c.eval(`Array.from(document.querySelectorAll('canvas')).slice(0,3).map(c=>c.width+'x'+c.height).join(' , ')`));
  } finally { proc.kill(); }
})().catch(e => { console.error('FAIL:', e.message); process.exit(1); });
