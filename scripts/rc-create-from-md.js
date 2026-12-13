// 从 docs/rc/RC-Issue清单.md 解析出 18 条 issue 并创建（含常开单 R18）
// 幂等：已存在同标题的 issue 会跳过，不会重复建
const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const os = require('os');

const MD = path.join(__dirname, '..', 'docs', 'rc', 'RC-Issue清单.md');
const raw = fs.readFileSync(MD, 'utf8');

const NAME2LOGIN = {
  Linyuue: 'Linyuue', hexag0n1: 'hexag0n1', star675411: 'star675411', Cheongfan: 'Cheongfan',
  lzzzzzasd: 'lzzzzzasd', xingniansky: 'xingniansky', lin612320: 'lin612320',
  刘万礼: 'Linyuue', 杨靖: 'star675411', 杨绎平: 'hexag0n1', 吴啸天: 'Cheongfan',
  刘征: 'lzzzzzasd', 李义朋: 'xingniansky', 林子航: 'lin612320'
};
const ALL = ['lin612320', 'star675411', 'hexag0n1', 'Linyuue', 'Cheongfan', 'lzzzzzasd', 'xingniansky'];

// 现有标题（幂等保护）
const listRes = spawnSync('gh', ['issue', 'list', '--state', 'all', '--limit', '300', '--json', 'number,title'], { encoding: 'utf8' });
const existing = new Map();
if (listRes.status === 0) {
  for (const it of JSON.parse(listRes.stdout)) existing.set(it.title.trim(), it.number);
}

// 按 ### 切分
const chunks = raw.split(/\n(?=### )/).filter(s => s.startsWith('### '));
const created = [];

for (const chunk of chunks) {
  const head = chunk.split('\n')[0].replace(/^### /, '').trim();
  const m = head.match(/^(R\d+)\s*·\s*(.+)$/);
  if (!m) continue;
  const key = m[1];
  const title = m[2].replace(/\*\*/g, '').trim();

  // 元信息行
  const metaLine = (chunk.match(/^- \*\*指派\*\*：(.+)$/m) || [])[1] || '';
  const fields = {};
  for (const seg of metaLine.split('｜')) {
    const mm = seg.match(/\*\*(.+?)\*\*(?:（[^）]*）)?\s*：(.+)/);
    if (mm) fields[mm[1]] = mm[2].trim();
  }
  const due = (fields['截止'] || '').replace(/\*\*/g, '').trim();

  // 指派解析
  let assignees;
  if (key === 'R18' || /全员|七人/.test(metaLine)) {
    assignees = ALL;
  } else {
    const rawAssign = (fields['指派'] || '');
    assignees = [];
    for (const [name, login] of Object.entries(NAME2LOGIN)) {
      if (rawAssign.includes(name) && !assignees.includes(login)) assignees.push(login);
    }
    if (assignees.length === 0) assignees = ['lin612320'];
  }

  // body：去掉首行与元信息行，保留其余
  const bodyLines = chunk.split('\n').slice(1).filter(l => !/^- \*\*指派\*\*：/.test(l));
  const body = [
    `> 来源：\`docs/rc/RC-Issue清单.md\` 的 ${key}｜RC 板，**不计入 Beta 燃尽**`,
    `> 截止：**${due || '无（常开）'}**`,
    ''
  ].concat(bodyLines).join('\n').trim();

  if (existing.has(title)) {
    console.log(`↷ ${key} 已存在 #${existing.get(title)}，跳过`);
    created.push({ key, num: existing.get(title), title, skipped: true });
    continue;
  }

  const bodyFile = path.join(os.tmpdir(), `rc-${key}.md`);
  fs.writeFileSync(bodyFile, body, 'utf8');
  const args = ['issue', 'create', '--title', title, '--body-file', bodyFile];
  for (const a of assignees) { args.push('--assignee', a); }

  // 网络抖（TLS handshake timeout）重试
  let r = null;
  for (let attempt = 1; attempt <= 5; attempt++) {
    r = spawnSync('gh', args, { encoding: 'utf8' });
    if (r.status === 0) break;
    const err = (r.stderr || '');
    if (!/TLS handshake timeout|connection attempt failed|i\/o timeout|EOF/i.test(err)) break;
    console.log(`  ↻ ${key} 第 ${attempt} 次失败（网络），等 8 秒重试`);
    spawnSync(process.platform === 'win32' ? 'powershell' : 'sleep',
      process.platform === 'win32' ? ['-NoProfile', '-Command', 'Start-Sleep -Seconds 8'] : ['8'],
      { encoding: 'utf8' });
  }
  if (!r || r.status !== 0) { console.error(`✗ ${key} 失败: ${((r && r.stderr) || '').slice(0, 160)}`); continue; }
  const url = (r.stdout || '').trim().split('\n').pop();
  const num = (url.match(/\/issues\/(\d+)/) || [])[1];
  console.log(`✓ ${key} → #${num}  @${assignees.join(',')}  ${due || '常开'}`);
  created.push({ key, num, title, assignees, due });
  if (due && key !== 'R18') {
    spawnSync('gh', ['issue', 'comment', num, '--body', `**截止：${due}**（按 \`docs/rc/RC阶段计划.md\` 的周节点）`], { encoding: 'utf8' });
  }
}

fs.writeFileSync(path.join(__dirname, 'rc-created.json'), JSON.stringify(created, null, 2), 'utf8');
console.log('\n共处理 ' + created.length + ' 条（新建 ' + created.filter(c => !c.skipped).length + '）');
