// 화면 확인(jsdom) — 등록 격자에서 헤더 **범위**(여러 행)와 데이터 첫 행을 고르면 지시 글이 원본이 받는 꼴로 쓰이고,
// 보낸 뒤 열 판정 대장의 헤더가 그 범위로 바뀌는지 잰다(흐름 지도 REG-HDR — 사용자 질문 「헤더 3~5행 · 데이터 8행부터」).
//
//   NODE_PATH=<jsdom 설치 폴더>/node_modules node platform/tools/ui_header_check.cjs [흐름 id] [헤더 첫] [헤더 끝] [데이터 첫]
//   기본: reg_h35 3 5 8  (platform/precards/docs/IPQC01_h35d8.xlsx — 생성 답은 헤더 4 · 데이터 5로 잘못 짚는다 · 가짜 답)
const { JSDOM } = require('jsdom');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const net = require('net');

const ROOT = path.resolve(__dirname, '..', '..');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, () => { const p = s.address().port; s.close(() => r(p)); }); });
const [FLOW = 'reg_h35', A = '3', B = '5', DS = '8'] = process.argv.slice(2);

(async () => {
  const port = await freePort();
  const py = process.env.PYTHON || 'python3';
  const srv = spawn(py, [path.join(ROOT, 'platform/backend/system_server.py'), '--port', String(port), '--flow', FLOW, '--by', '시험'],
    { cwd: ROOT, stdio: 'ignore' });
  const base = `http://127.0.0.1:${port}`;
  const fails = [];
  const ok = (c, msg) => { console.log(`${c ? '✔' : '✗'} ${msg}`); if (!c) fails.push(msg); };
  try {
    for (let t = 0; ; t++) { try { await (await fetch(base + '/api/state')).json(); break; } catch (e) { if (t > 900) throw e; await sleep(300); } }
    const html = fs.readFileSync(path.join(ROOT, 'platform/web/index.html'), 'utf8');
    const dom = new JSDOM(html, { runScripts: 'dangerously', url: base + '/', beforeParse(w) { w.fetch = (u, o) => fetch(new URL(u, base), o); } });
    const W = dom.window, D = W.document, $ = id => D.getElementById(id);
    const until = async (f, what, ms = 240000) => { const t0 = Date.now(); while (!f()) { if (Date.now() - t0 > ms) throw new Error('기다림 초과: ' + what); await sleep(200); } };
    const row = r => D.querySelector(`td.rn.click[data-row="${r}"]`);
    const st = async () => (await fetch(base + '/api/state')).json();

    await until(() => $('start'), '시작 단추');
    {const pr = [...D.querySelectorAll('details.prep')].find(d => d.textContent.includes('bootstrap'));
     ok(!!pr && pr.querySelector('pre').textContent.includes('[bootstrap]'), '정보층 준비(bootstrap) 화면 줄이 시작 전 패널에 보임');}
    $('start').click();
    // 생성이 묻는 자리(문답 · 헤더 범위)는 기본 답으로 넘긴다 — 이 시험은 격자 고름만 본다
    for (let t0 = Date.now(); Date.now() - t0 < 300000;) {
      if ($('instr') && row(A)) break;
      const go = D.querySelector('.need.now button.go[data-pick]') || D.querySelector('.need.now button.go');
      if (go && !go.disabled) { go.click(); await sleep(1200); continue; }
      await sleep(300);
    }
    await until(() => $('instr') && row(A), '등록 격자의 행 번호와 지시 칸');
    const before = (await (await fetch(base + '/api/ledger')).json());
    console.log(`   생성 뒤 대장: header_row ${JSON.stringify(before.header_row)} · data_start_row ${before.data_start_row}`);

    row(A).click(); await sleep(50);
    ok(row(A).closest('tr').classList.contains('hdr'), `${A}행 누름 → 헤더 첫 행으로 표시`);
    row(B).click(); await sleep(50);
    const hdrRows = [...D.querySelectorAll('tr.hdr')].map(tr => +tr.id.slice(1));
    ok(hdrRows.length === +B - +A + 1 && hdrRows[0] === +A, `${B}행 누름 → ${A}~${B}행이 헤더로 표시(${hdrRows.join(',')})`);
    row(DS).click(); await sleep(50);
    {const cl = row(DS).closest('tr').classList;            // 지금 값과 같으면 실선(cutD), 다르면 점선(cutDp)
     ok(cl.contains('cutDp') || cl.contains('cutD'), `${DS}행 누름 → 데이터 첫 행 표시(${cl.contains('cutDp') ? '점선 · 아직 안 보냄' : '실선 · 지금 값과 같음'})`);}
    const want = (A === B ? `헤더는 ${A}행` : `헤더는 ${A}~${B}행`) + `\n데이터는 ${DS}행부터`;
    ok($('instr').value === want, `지시 칸 초안 = ${JSON.stringify(want)} (받은 것 ${JSON.stringify($('instr').value)})`);

    $('send').click();
    await until(() => D.querySelector('ul.sent'), '보낸 지시의 문장별 결과', 300000);
    await until(async () => true, '');
    for (let t0 = Date.now(); Date.now() - t0 < 300000;) { const s = await st(); if (!s.running) break; await sleep(500); }
    await sleep(1500);
    const lis = [...D.querySelectorAll('ul.sent > li')].map(li => li.textContent.replace(/\s+/g, ' ').trim());
    console.log('   문장별: ' + lis.map(t => t.slice(0, 90)).join(' | '));
    ok(lis.length >= 2 && lis.every(t => t.startsWith('✔')), '두 문장 모두 ✔(시스템이 받아 반영)');
    const after = (await (await fetch(base + '/api/ledger')).json());
    console.log(`   지시 뒤 대장: header_row ${JSON.stringify(after.header_row)} · data_start_row ${after.data_start_row}`);
    const hr = after.header_row;
    ok(A === B ? +hr === +A : JSON.stringify(hr) === JSON.stringify([+A, +B]), `대장 헤더 = ${A === B ? A : `[${A}, ${B}]`}`);
    ok(+after.data_start_row === +DS, `대장 데이터 첫 행 = ${DS}`);
    W.close();
  } catch (e) { fails.push(String(e)); console.log('✗ ' + e); }
  finally { srv.kill(); }
  console.log(fails.length ? `실패 ${fails.length}` : '모두 통과');
  process.exit(fails.length ? 1 : 0);
})();
