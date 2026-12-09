// 诊断：阅读页为什么不渲染（网络 + console + pdf.js 报错）
const path = require('path');
const { CDP, launch, sleep } = require('./cdp');

const BASE = 'http://localhost:8081';
const OUT = 'C:\\Users\\86180\\Desktop\\软件工程\\PaperMind\\docs\\验收走查\\彩排-2026-12-09';

const fill = (sel, val) => `
(() => { const el = document.querySelector(${JSON.stringify(sel)}); if (!el) return 'NO_EL';
  const proto = HTMLInputElement.prototype; Object.getOwnPropertyDescriptor(proto,'value').set.call(el, ${JSON.stringify(val)});
  el.dispatchEvent(new Event('input',{bubbles:true})); return el.value; })()`;
const clickBtn = (t) => `
(() => { const all=Array.from(document.querySelectorAll('button'));
  const el=all.find(e=>(e.innerText||'').trim()===${JSON.stringify(t)})||all.find(e=>(e.innerText||'').includes(${JSON.stringify(t)}));
  if(!el) return {ok:false}; el.click(); return {ok:true}; })()`;

(async () => {
  const { proc, wsUrl } = await launch();
  try {
    const c = await CDP.connect(wsUrl);
    await c.send('Page.enable'); await c.send('Runtime.enable'); await c.send('DOM.enable'); await c.send('Network.enable'); await c.send('Log.enable');
    await c.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

    const events = [];
    c.ws.addEventListener('message', ev => {
      const m = JSON.parse(ev.data);
      if (m.method === 'Network.requestWillBeSent' && /\/file|\/api\/papers/.test(m.params.request.url))
        events.push('REQ ' + m.params.request.url.replace(BASE, '') + ' auth=' + (m.params.request.headers.Authorization ? 'Y' : 'N'));
      if (m.method === 'Network.loadingFailed') events.push('FAILED ' + m.params.errorText);
      if (m.method === 'Network.responseReceived' && /\/file/.test(m.params.response.url))
        events.push('RES ' + m.params.response.status + ' ' + m.params.response.url.replace(BASE, ''));
      if (m.method === 'Runtime.consoleAPICalled' && /error|warning/.test(m.params.type))
        events.push('CONSOLE ' + m.params.type + ' ' + m.params.args.map(a => a.value || (a.description || '').slice(0, 120)).join(' '));
      if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error')
        events.push('LOG ' + m.params.entry.text.slice(0, 160));
    });

    await c.goto(BASE + '/login'); await sleep(700);
    await c.eval(fill('#username', 'pm_demo_8212'));
    await c.eval(fill('#password', 'Demo1234!'));
    await c.eval(clickBtn('登录')); await sleep(2500);
    console.log('[登录] token:', await c.eval(`(()=>{try{const a=JSON.parse(localStorage.getItem('papermind:auth')||'{}');return a.token?('len='+a.token.length):'NONE'}catch(e){return 'PARSE_ERR'}})()`));

    // 同一账号直接探 file 接口
    const probe = await c.eval(`(async()=>{
      const a=JSON.parse(localStorage.getItem('papermind:auth')||'{}');
      const r=await fetch('${BASE}/api/papers/63/file',{headers:{Authorization:'Bearer '+a.token}});
      return r.status+' bytes='+(r.headers.get('content-length')||'?');
    })()`);
    console.log('[带 token 取 PDF]', probe);

    await c.goto(BASE + '/reader/63');
    await sleep(7000);
    console.log('[canvas]', await c.eval(`document.querySelectorAll('canvas').length`));
    console.log('[加载中]', await c.eval(`document.body.innerText.includes('正在加载文档')`));
    console.log('[页面提示尾]', (await c.eval('document.body.innerText')).slice(-160).replace(/\n/g, ' | '));
    console.log('--- 网络/控制台事件 ---');
    console.log(events.slice(-18).join('\n') || '(无)');
    await c.shot(path.join(OUT, 'R3-reader-diag.png'));
  } finally { proc.kill(); }
})().catch(e => { console.error('FAIL:', e.message); process.exit(1); });
