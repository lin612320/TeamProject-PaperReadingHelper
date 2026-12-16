// 探针：打开首页，打印可见文本与可交互元素，用于确定选择器
const path = require('path');
const { CDP, launch, sleep } = require('./cdp');

(async () => {
  const { proc, wsUrl } = await launch();
  try {
    const c = await CDP.connect(wsUrl);
    await c.send('Page.enable');
    await c.send('Runtime.enable');
    await c.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await c.goto('http://localhost:8081/');
    await sleep(1500);

    console.log('URL:', await c.eval('location.href'));
    console.log('--- 可见文本（前 600 字）---');
    console.log((await c.eval('document.body.innerText')).slice(0, 600));
    console.log('--- 输入框 ---');
    console.log(JSON.stringify(await c.eval(`
      Array.from(document.querySelectorAll('input')).map(i => ({type:i.type, name:i.name, placeholder:i.placeholder, id:i.id}))
    `), null, 1));
    console.log('--- 按钮/链接 ---');
    console.log(JSON.stringify(await c.eval(`
      Array.from(document.querySelectorAll('button, a, [role=button]')).slice(0,15).map(b => ({tag:b.tagName, text:(b.innerText||'').trim().slice(0,20), cls:b.className.toString().slice(0,40)}))
    `), null, 1));
    const shot = await c.shot(path.join(process.cwd(), 'docs', '验收走查', '彩排-2026-12-09', '00-home.png'));
    console.log('截图:', shot);
  } finally {
    proc.kill();
  }
})().catch(e => { console.error('FAIL:', e.message); process.exit(1); });
