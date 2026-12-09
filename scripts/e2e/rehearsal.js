// 演示脚本彩排（浏览器层，CDP 驱动 Edge headless）
// 六步：登录 → 上传 → 双栏阅读 → 提问 → 点引用 → 检索导入（+ 负例：非 PDF）
const path = require('path');
const fs = require('fs');
const { CDP, launch, sleep } = require('./cdp');

const BASE = 'http://localhost:8081';
const OUT = path.join(process.cwd(), 'docs', '验收走查', '彩排-2026-12-09');
const PDF_2COL = path.join(process.env.TEMP, 'pm-e2e', 'two-column-resnet.pdf');
const PDF_BAD = path.join(process.env.TEMP, 'pm-e2e', 'fake.pdf');

const log = (...a) => console.log(...a);
const step = (n, t) => console.log(`\n===== ${n} ${t} =====`);

async function api(path_, opts = {}) {
  const r = await fetch(BASE + path_, { headers: { 'Content-Type': 'application/json' }, ...opts });
  const txt = await r.text();
  let body; try { body = JSON.parse(txt); } catch { body = txt.slice(0, 200); }
  return { status: r.status, body };
}

// 在页面里按可见文本点元素
const clickByText = (sel, text, nth = 0) => `
(() => {
  const els = Array.from(document.querySelectorAll(${JSON.stringify(sel)}))
    .filter(e => (e.innerText || e.value || '').trim().includes(${JSON.stringify(text)}));
  const el = els[${nth}];
  if (!el) return { ok: false, count: els.length, texts: Array.from(document.querySelectorAll(${JSON.stringify(sel)})).map(e=>(e.innerText||'').trim().slice(0,16)).slice(0,20) };
  el.click();
  return { ok: true, count: els.length, text: (el.innerText||'').trim().slice(0,30) };
})()`;

const fill = (sel, val) => `
(() => {
  const el = document.querySelector(${JSON.stringify(sel)});
  if (!el) return { ok: false, reason: 'not found' };
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
  setter.call(el, ${JSON.stringify(val)});
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
  return { ok: true, value: el.value.slice(0, 40) };
})()`;

(async () => {
  fs.mkdirSync(OUT, { recursive: true });

  // ---------- 准备账号 ----------
  const uname = 'pm_demo_' + Math.floor(Math.random() * 9000 + 1000);
  const pwd = 'Demo1234!';
  const reg = await api('/api/auth/register', { method: 'POST', body: JSON.stringify({ username: uname, password: pwd }) });
  log(`账号 ${uname} 注册: HTTP ${reg.status} code=${reg.body && reg.body.code}`);

  const { proc, wsUrl } = await launch();
  try {
    const c = await CDP.connect(wsUrl);
    await c.send('Page.enable'); await c.send('Runtime.enable'); await c.send('DOM.enable');
    await c.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    const consoleErrors = [];
    c.ws.addEventListener('message', ev => {
      const m = JSON.parse(ev.data);
      if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') consoleErrors.push(m.params.args.map(a => a.value || a.description).join(' '));
      if (m.method === 'Runtime.exceptionThrown') consoleErrors.push('EXC ' + JSON.stringify(m.params.exceptionDetails.text));
    });

    // ---------- ① 登录 ----------
    step('①', '登录');
    await c.goto(BASE + '/login');
    await sleep(800);
    log('填用户名:', JSON.stringify(await c.eval(fill('#username', uname))));
    log('填密码  :', JSON.stringify(await c.eval(fill('#password', pwd))));
    log('点登录  :', JSON.stringify(await c.eval(clickByText('button', '登录'))));
    await sleep(2000);
    log('登录后 URL:', await c.eval('location.href'));
    log('localStorage 有 token:', await c.eval('!!(localStorage.getItem("papermind:auth")||"").includes("token")'));
    await c.shot(path.join(OUT, '01-login.png'));

    // ---------- ② 上传 ----------
    step('②', '上传双栏 PDF');
    await c.goto(BASE + '/');
    await sleep(1500);
    log('上传页文本:', (await c.eval('document.body.innerText')).slice(0, 200).replace(/\n/g, ' | '));
    const inputs = await c.eval(`Array.from(document.querySelectorAll('input[type=file]')).length`);
    log('file input 数量:', inputs);
    const doc = await c.send('DOM.getDocument', { depth: -1 });
    const q = await c.send('DOM.querySelector', { nodeId: doc.root.nodeId, selector: 'input[type=file]' });
    log('file input nodeId:', q.nodeId);
    await c.send('DOM.setFileInputFiles', { files: [PDF_2COL], nodeId: q.nodeId });
    await sleep(600);
    await c.shot(path.join(OUT, '02a-file-chosen.png'));
    // 若有提交按钮则点
    const submitRes = await c.eval(clickByText('button', '上传'));
    log('点上传按钮:', JSON.stringify(submitRes));
    await sleep(4000);
    await c.shot(path.join(OUT, '02b-uploading.png'));
    log('上传后文本:', (await c.eval('document.body.innerText')).slice(0, 300).replace(/\n/g, ' | '));

    // 从接口确认这篇论文的 id（属于新账号，需带 token）
    const token = await c.eval('JSON.parse(localStorage.getItem("papermind:auth")||"{}").token || ""');
    const list = await api('/api/papers?page=1&size=5', { headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token } });
    const items = (list.body && list.body.data && list.body.data.items) || [];
    log('当前账号论文:', JSON.stringify(items.map(i => ({ id: i.id, title: (i.title || '').slice(0, 24), st: i.parseStatus }))));
    const paper = items[0];
    if (!paper) throw new Error('上传后列表为空，无法继续');
    const paperId = paper.id;

    // 等解析
    for (let i = 0; i < 30; i++) {
      const d = await api(`/api/papers/${paperId}`, { headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token } });
      if (d.body.data && d.body.data.parseStatus === 'ready') break;
      await sleep(3000);
    }

    // ---------- ③ 阅读（双栏） ----------
    step('③', '阅读页（双栏）');
    await c.goto(`${BASE}/reader/${paperId}`);
    await sleep(4000);
    log('阅读页 URL:', await c.eval('location.href'));
    log('页面文本前 200:', (await c.eval('document.body.innerText')).slice(0, 200).replace(/\n/g, ' | '));
    log('canvas 数量:', await c.eval('document.querySelectorAll("canvas").length'));
    await c.shot(path.join(OUT, '03a-reader-top.png'));
    // 滚动两屏
    await c.eval(`(() => { const el = document.scrollingElement || document.documentElement; window.scrollBy(0, 1600); return window.scrollY; })()`);
    await sleep(1200);
    await c.shot(path.join(OUT, '03b-reader-scrolled.png'));
    const pageLabel = await c.eval(`(() => {
      const t = document.body.innerText;
      const m = t.match(/(\\d+)\\s*\\/\\s*(\\d+)/);
      return m ? m[0] : '(未找到页码显示)';
    })()`);
    log('滚动后页码显示:', pageLabel);

    // ---------- ④ 提问 ----------
    step('④', '单篇问答');
    const askRes = await c.eval(`(() => {
      const tb = document.querySelector('textarea');
      if (!tb) return { ok:false, reason:'no textarea', inputs: document.querySelectorAll('input').length };
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
      setter.call(tb, '这篇论文提出的残差学习框架解决了什么问题？');
      tb.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok:true, value: tb.value };
    })()`);
    log('填问题:', JSON.stringify(askRes));
    log('提交提问:', JSON.stringify(await c.eval(clickByText('button', '发送'))));
    // 等答案
    let answerOk = false;
    for (let i = 0; i < 20; i++) {
      await sleep(1500);
      const n = await c.eval(`document.body.innerText.includes('引用') ? document.querySelectorAll('[class*=citation], [class*=cite]').length : 0`);
      const done = await c.eval(`!/生成中|思考中|正在/.test(document.body.innerText)`);
      if (n > 0 && done) { answerOk = true; log('检测到引用元素:', n); break; }
    }
    log('答案/引用出现:', answerOk);
    await c.shot(path.join(OUT, '04-answer.png'));

    // ---------- ⑤ 点引用，看是否画框 ----------
    step('⑤', '点引用 → 跳页 + 画框');
    const clickCite = await c.eval(`(() => {
      const cands = Array.from(document.querySelectorAll('[class*=citation], [class*=cite], [class*=source]'))
        .filter(e => /第\\s*\\d+\\s*页|p\\.?\\s*\\d+/i.test(e.innerText || ''));
      const el = cands[1] || cands[0];
      if (!el) return { ok:false, count: cands.length };
      el.click();
      return { ok:true, count: cands.length, text:(el.innerText||'').replace(/\\s+/g,' ').slice(0,60) };
    })()`);
    log('点第 2 条引用:', JSON.stringify(clickCite));
    await sleep(900);
    const hl = await c.eval(`(() => {
      const el = document.querySelector('.citation-highlight');
      if (!el) return { present:false };
      const st = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      return { present:true, opacity: st.opacity, animation: st.animationName + ' ' + st.animationDuration, w: Math.round(r.width), h: Math.round(r.height), mode: el.className };
    })()`);
    log('高亮框状态:', JSON.stringify(hl));
    await c.shot(path.join(OUT, '05-highlight.png'));
    await sleep(3200);
    const hlGone = await c.eval(`!document.querySelector('.citation-highlight')`);
    log('2.8 秒后框已移除:', hlGone);
    await c.shot(path.join(OUT, '05b-highlight-after.png'));

    // ---------- ⑥ 检索导入 ----------
    step('⑥', '检索导入');
    await c.goto(BASE + '/search');
    await sleep(2000);
    const sInput = await c.eval(`(() => {
      const el = document.querySelector('input[type=text], input[type=search], input:not([type])');
      if (!el) return { ok:false };
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
      setter.call(el, 'attention');
      el.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok:true, value: el.value, placeholder: el.placeholder };
    })()`);
    log('填关键词:', JSON.stringify(sInput));
    // 来源下拉：确认三个选项
    log('来源选项:', await c.eval(`Array.from(document.querySelectorAll('select option')).map(o=>o.value+':'+o.innerText).join(' | ')`));
    log('提交检索:', JSON.stringify(await c.eval(clickByText('button', '检索'))));
    let got = 0;
    for (let i = 0; i < 20; i++) {
      await sleep(1500);
      got = await c.eval(`Array.from(document.querySelectorAll('button')).filter(b=>/导入/.test(b.innerText)).length`);
      if (got > 0) break;
    }
    log('结果条数（导入按钮数）:', got);
    await c.shot(path.join(OUT, '06-search.png'));
    if (got > 0) {
      log('点第一个导入:', JSON.stringify(await c.eval(clickByText('button', '导入'))));
      await sleep(6000);
      await c.shot(path.join(OUT, '06b-imported.png'));
      log('导入后文本片段:', (await c.eval('document.body.innerText')).slice(0, 220).replace(/\n/g, ' | '));
    }

    // ---------- 负例：非 PDF ----------
    step('⑤-负例', '上传 fake.pdf（非 PDF）');
    await c.goto(BASE + '/');
    await sleep(1500);
    const doc2 = await c.send('DOM.getDocument', { depth: -1 });
    const q2 = await c.send('DOM.querySelector', { nodeId: doc2.root.nodeId, selector: 'input[type=file]' });
    if (q2.nodeId) {
      await c.send('DOM.setFileInputFiles', { files: [PDF_BAD], nodeId: q2.nodeId });
      await sleep(600);
      await c.eval(clickByText('button', '上传'));
      await sleep(3000);
      log('非 PDF 提示:', (await c.eval('document.body.innerText')).slice(0, 260).replace(/\n/g, ' | '));
      await c.shot(path.join(OUT, '07-nonpdf.png'));
    }

    step('汇总', '浏览器控制台错误');
    log(consoleErrors.length ? consoleErrors.slice(0, 8).join('\n') : '（无 console error）');
    log('.', '截图目录: ' + OUT);
  } finally {
    proc.kill();
  }
})().catch(e => { console.error('FAIL:', e.message); process.exit(1); });

