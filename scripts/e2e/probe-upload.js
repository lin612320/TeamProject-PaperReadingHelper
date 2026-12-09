// 上传步骤细查：每步打印 location / file input 状态
const path = require('path');
const { CDP, launch, sleep } = require('./cdp');

const BASE = 'http://localhost:8081';
const PDF = path.join(process.env.TEMP, 'pm-e2e', 'two-column-resnet.pdf');

const clickByText = (sel, text) => `
(() => {
  const all = Array.from(document.querySelectorAll(${JSON.stringify(sel)}));
  const el = all.find(e => (e.innerText||'').trim() === ${JSON.stringify(text)}) || all.find(e => (e.innerText||'').includes(${JSON.stringify(text)}));
  if (!el) return { ok:false, texts: all.map(e=>(e.innerText||'').trim().slice(0,14)).slice(0,12) };
  el.click(); return { ok:true, text:(el.innerText||'').trim() };
})()`;

const fill = (sel, val) => `
(() => {
  const el = document.querySelector(${JSON.stringify(sel)});
  if (!el) return 'NO_EL';
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(val)});
  el.dispatchEvent(new Event('input', { bubbles: true }));
  return el.value;
})()`;

(async () => {
  const uname = 'pm_probe_' + Math.floor(Math.random() * 9000 + 1000);
  await fetch(BASE + '/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: uname, password: 'Demo1234!' }) });

  const { proc, wsUrl } = await launch();
  try {
    const c = await CDP.connect(wsUrl);
    await c.send('Page.enable'); await c.send('Runtime.enable'); await c.send('DOM.enable'); await c.send('Network.enable');
    await c.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    c.ws.addEventListener('message', ev => {
      const m = JSON.parse(ev.data);
      if (m.method === 'Network.requestWillBeSent' && /\/api\//.test(m.params.request.url))
        console.log('  → REQ', m.params.request.method, m.params.request.url.replace(BASE, ''));
      if (m.method === 'Network.loadingFailed') console.log('  ✗ FAILED', m.params.errorText);
      if (m.method === 'Network.responseReceived' && /\/api\//.test(m.params.response.url))
        console.log('  ← RES', m.params.response.status, m.params.response.url.replace(BASE, ''));
    });

    await c.goto(BASE + '/login'); await sleep(700);
    await c.eval(fill('#username', uname));
    await c.eval(fill('#password', 'Demo1234!'));
    await c.eval(clickByText('button', '登录'));
    await sleep(2500);
    console.log('[登录后]', await c.eval('location.pathname'));

    await c.goto(BASE + '/'); await sleep(1800);
    console.log('[进入 /] ', await c.eval('location.pathname'), '| file input 数:', await c.eval(`document.querySelectorAll('input[type=file]').length`));

    const doc = await c.send('DOM.getDocument', { depth: -1 });
    const q = await c.send('DOM.querySelector', { nodeId: doc.root.nodeId, selector: 'input[type=file]' });
    console.log('[nodeId]', q.nodeId);
    await c.send('DOM.setFileInputFiles', { files: [PDF], nodeId: q.nodeId });
    await sleep(1000);
    console.log('[挂载后] path:', await c.eval('location.pathname'),
      '| files:', await c.eval(`(()=>{const i=document.querySelector('input[type=file]');if(!i)return 'NO_INPUT';return i.files.length? i.files[0].name+'/'+i.files[0].size : 'EMPTY';})()`));
    console.log('[页面文本尾]', (await c.eval('document.body.innerText')).slice(-200).replace(/\n/g, ' | '));

    console.log('[点开始上传]', JSON.stringify(await c.eval(clickByText('button', '开始上传'))));
    await sleep(6000);
    console.log('[上传后文本尾]', (await c.eval('document.body.innerText')).slice(-300).replace(/\n/g, ' | '));
    await c.shot(path.join(process.cwd(), 'docs', '验收走查', '彩排-2026-12-09', 'probe-upload.png'));
  } finally { proc.kill(); }
})().catch(e => { console.error('FAIL:', e.message); process.exit(1); });

