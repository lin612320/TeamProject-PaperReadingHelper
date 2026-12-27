// scripts/load-test.js —— 20 并发 × 3 分钟打 3 个接口，记 P50/P95/错误率（R12 #164）
// 用法：node scripts/load-test.js [token]
//   token 可选：打 /api/qa/ask 时带上，让请求归属到有论文的用户（避免 404）
const http = require('http');

const BASE = 'http://localhost:8081';
const DURATION_MS = 3 * 60 * 1000;   // 3 分钟
const CONCURRENCY = 20;
const TOKEN = process.argv[2] || '';

function request(path, method, body) {
  return new Promise((resolve) => {
    const headers = { 'Content-Type': 'application/json' };
    if (TOKEN) headers.Authorization = 'Bearer ' + TOKEN;
    const start = Date.now();
    const req = http.request(BASE + path, { method, headers }, (res) => {
      res.resume();
      res.on('end', () => resolve({ status: res.statusCode, ms: Date.now() - start }));
    });
    req.on('error', () => resolve({ status: -1, ms: Date.now() - start }));
    if (body) req.write(JSON.stringify(body));
    req.end();
  });
}

function pct(sorted, p) {
  if (!sorted.length) return 0;
  return sorted[Math.max(0, Math.ceil(p / 100 * sorted.length) - 1)];
}

async function run(name, makeReq) {
  const t0 = Date.now();
  const ms = [];
  const codes = {};
  const workers = [];
  for (let i = 0; i < CONCURRENCY; i++) {
    workers.push((async () => {
      while (Date.now() - t0 < DURATION_MS) {
        const r = await makeReq();
        ms.push(r.ms);
        codes[r.status] = (codes[r.status] || 0) + 1;
        await new Promise(res => setTimeout(res, 200));  // 200ms 思考间隔，模拟真实用户
      }
    })());
  }
  await Promise.all(workers);
  ms.sort((a, b) => a - b);
  const total = ms.length;
  const err = Object.entries(codes).filter(([s]) => Number(s) < 200 || Number(s) >= 300)
    .reduce((s, [, c]) => s + c, 0);
  console.log(`\n===== ${name} =====`);
  console.log(`请求数 ${total} | P50 ${pct(ms, 50)}ms | P95 ${pct(ms, 95)}ms | 错误率 ${(err / total * 100).toFixed(2)}%`);
  console.log(`状态码分布 ${JSON.stringify(codes)}`);
}

(async () => {
  await run('GET /api/papers', () => request('/api/papers', 'GET'));
  await run('GET /api/search?keyword=transformer', () => request('/api/search?keyword=transformer&source=arxiv', 'GET'));
  await run('POST /api/qa/ask', () => request('/api/qa/ask', 'POST', { paperId: 2, question: '这篇文章讲了什么' }));
})();
