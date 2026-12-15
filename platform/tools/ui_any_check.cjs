// 화면 확인(jsdom) — 「내 파일로 돌리기」: 파일을 올리고 형식(새 이름) · 층 · 시작 방법을 화면에서 골라 흐름을 짜고,
// 등록(생성) → 격자에서 헤더 범위 · 데이터 첫 행을 눌러 지시 → 확정 → 인입을 화면 단추로 끝까지 돈다(mock).
// mock/실호출 표시가 늘 보이고, 설정 파일 없이 띄우면 실호출 단추가 잠겨 있는지도 본다.
//
//   NODE_PATH=<jsdom 설치 폴더>/node_modules node platform/tools/ui_any_check.cjs [파일] [형식] [층] [헤더 첫] [헤더 끝] [데이터 첫]
//   기본: platform/precards/docs/IPQC01_h35d8.xlsx ipqc process 3 5 8
const { JSDOM } = require('jsdom');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const net = require('net');

const ROOT = path.resolve(__dirname, '..', '..');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, () => { const p = s.address().port; s.close(() => r(p)); }); });
const [FILE = 'platform/precards/docs/IPQC01_h35d8.xlsx', TYPE = 'ipqc', LAYER = 'process', A = '3', B = '5', DS = '8'] = process.argv.slice(2);
const FLOW = 'wb_any';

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


    const settle = async () => { for (let t0 = Date.now(); Date.now() - t0 < 300000;) { const s = await st(); if (!s.running) break; await sleep(500); } await sleep(1500); };
    const pick = (id, v) => { const e = $(id); e.value = v; e.dispatchEvent(new W.Event('change')); };
    await until(() => D.querySelector('.anybox'), '내 파일 상자');
    ok(/LLM · mock/.test(D.querySelector('.modebar').textContent), '문서함에 지금 LLM 방식(mock)이 보임');
    ok($('modesw') && $('modesw').disabled, '설정 파일 없이 띄우면 실호출 켜기 단추가 잠김');
    ok($('mode').textContent.includes('mock'), '오른쪽 아래 표시 = mock 세계');
    ok($('start').disabled, '흐름을 짜기 전에는 시작이 잠김');
    // 파일 올리기 — jsdom은 파일 고르기 창이 없어 같은 /api/upload를 화면 대신 부른다(화면은 FileReader로 같은 몸통을 보낸다)
    const name = path.basename(FILE);
    const up = await (await fetch(base + '/api/upload', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, data: fs.readFileSync(path.join(ROOT, FILE)).toString('base64') }) })).json();
    ok(up.ok, `파일 올림 ${name}`);
    await until(() => $('anyfile') && [...$('anyfile').options].some(o => o.value === name), '올린 파일 목록');
    pick('anyfile', name); pick('anystart', 'gen');
    const builtin = [...$('anytype').options].map(o => o.value).filter(v => v && v !== '+');
    console.log(`   고를 수 있는 형식(원본 register list): ${builtin.join(' · ') || '없음'} · 층: ${[...$('anylayer').options].map(o => o.value).join(' · ')}`);
    if (builtin.includes(TYPE)) pick('anytype', TYPE); else { pick('anytype', '+'); await until(() => $('anynew'), '새 이름 칸'); $('anynew').value = TYPE; $('anynew').dispatchEvent(new W.Event('input')); }
    pick('anylayer', LAYER);
    $('anyset').click();
    await until(() => $('start') && !$('start').disabled, '흐름이 짜여 시작이 풀림', 120000);
    ok(D.querySelector('.anybox').textContent.includes(`형식 ${TYPE}`), `짠 흐름 = ${name} · 형식 ${TYPE} · 층 ${LAYER}`);
    $('start').click();
    for (let t0 = Date.now(); Date.now() - t0 < 300000;) {
      if ($('instr') && row(A)) break;
      const go = D.querySelector('.need.now button[data-pick="go"]') || D.querySelector('.need.now button.go[data-pick]') || D.querySelector('.need.now button.go');   // 문답은 「진행(문답 끝)」
      if (go && !go.disabled) { go.click(); await sleep(1200); continue; }
      await sleep(300);
    }
    await until(() => $('instr') && row(A), '등록 격자의 행 번호와 지시 칸');
    const s1 = await st();
    console.log(`   생성 rc ${s1.steps[0].rc} (새 이름은 원본 mock에서 멈출 수 있다 — 지시로 이어 간다)`);
    row(A).click(); await sleep(50); row(B).click(); await sleep(50); row(DS).click(); await sleep(50);
    const want = (A === B ? `헤더는 ${A}행` : `헤더는 ${A}~${B}행`) + `\n데이터는 ${DS}행부터`;
    ok($('instr').value === want, `지시 칸 초안 = ${JSON.stringify(want)}`);
    $('send').click();
    await until(() => D.querySelector('ul.sent'), '보낸 지시의 문장별 결과', 300000);
    await settle();
    const led = await (await fetch(base + '/api/ledger')).json();
    ok(JSON.stringify(led.header_row) === JSON.stringify([+A, +B]) && +led.data_start_row === +DS, `지시 뒤 대장 헤더 ${JSON.stringify(led.header_row)} · 데이터 ${led.data_start_row}`);
    await until(() => $('confirm') && !$('confirm').disabled, '확정 단추');
    $('confirm').click(); await sleep(800); await settle();
    {const s = await st(); const last = s.steps[s.steps.length - 1]; ok(last.cmd.includes('confirm') && last.rc === 0, `확정 rc ${last.rc}`);}
    await until(() => $('ingest') && !$('ingest').disabled, '인입 단추');
    $('ingest').click(); await sleep(800);
    for (let t0 = Date.now(); Date.now() - t0 < 400000;) {
      const s = await st(); if (!s.running && s.steps[s.steps.length - 1].cmd[0] === 'ingest-file') break;
      const go = D.querySelector('.need.now button[data-pick="go"]') || D.querySelector('.need.now button.go[data-pick]') || D.querySelector('.need.now button.go');   // 문답은 「진행(문답 끝)」
      if (go && !go.disabled) { go.click(); await sleep(1200); continue; }
      await sleep(400);
    }
    await settle();
    {const s = await st(); const last = s.steps[s.steps.length - 1];
     const end = (s.screen || []).join('\n').match(/record \d+ · chunk \d+ · 그래프 노드[^\n]*/);
     ok(last.cmd[0] === 'ingest-file' && last.rc === 0 && !!end, `인입 rc ${last.rc} · ${end ? end[0].slice(0, 80) : '끝 줄 없음'}`);}
    W.close();
  } catch (e) { fails.push(String(e)); console.log('✗ ' + e); }
  finally { srv.kill(); }
  console.log(fails.length ? `실패 ${fails.length}` : '모두 통과');
  process.exit(fails.length ? 1 : 0);
})();
