// 화면 확인(jsdom) — 등록 「보낼 지시」 칸 · 문장별 ✔/✗ · 상세 보기의 LLM 칸이 실제 서버와 붙어 도는지 잰다.
// 브라우저 스크린숏이 안 되는 환경(Playwright 브라우저 내려받기 막힘)에서 쓰는 대역이다 — 그림이 아니라 DOM을 본다.
//
//   npm install jsdom   (아무 폴더 — NODE_PATH로 가리킨다)
//   NODE_PATH=<그 폴더>/node_modules node platform/tools/ui_llm_check.cjs
//
// 흐름: 서버(wb_reg) → 화면에서 시작 → 격자 열 머리 D를 눌러 역할 attribute → 지시 칸에 초안이 쓰였는지 →
// 사람이 mock이 못 읽는 문장을 더 씀 → 보냄 → 문장마다 ✔/✗ · LLM 칸(mock 표시) 확인.
const { JSDOM } = require('jsdom');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const net = require('net');

const ROOT = path.resolve(__dirname, '..', '..');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, () => { const p = s.address().port; s.close(() => r(p)); }); });

(async () => {
  const port = await freePort();
  const py = process.env.PYTHON || 'python3';
  const srv = spawn(py, [path.join(ROOT, 'platform/backend/system_server.py'), '--port', String(port), '--flow', 'wb_reg', '--by', '시험'],
    { cwd: ROOT, stdio: 'ignore' });
  const base = `http://127.0.0.1:${port}`;
  const fails = [];
  const ok = (c, msg) => { console.log(`${c ? '✔' : '✗'} ${msg}`); if (!c) fails.push(msg); };
  try {
    for (let t = 0; ; t++) { try { await (await fetch(base + '/api/state')).json(); break; } catch (e) { if (t > 600) throw e; await sleep(300); } }
    const html = fs.readFileSync(path.join(ROOT, 'platform/web/index.html'), 'utf8');
    const dom = new JSDOM(html, { runScripts: 'dangerously', url: base + '/', beforeParse(w) { w.fetch = (u, o) => fetch(new URL(u, base), o); } });
    const W = dom.window, D = W.document, $ = id => D.getElementById(id);
    const until = async (f, what, ms = 180000) => { const t0 = Date.now(); while (!f()) { if (Date.now() - t0 > ms) throw new Error('기다림 초과: ' + what); await sleep(200); } };

    await until(() => $('start'), '시작 단추');
    $('start').click();
    await until(() => $('instr'), '등록 칸의 지시 칸');
    ok($('instr').tagName === 'TEXTAREA', '보낼 지시 칸은 편집 가능한 글 칸(textarea)이다');
    ok($('instr').value === '', '처음에는 지시 칸이 비어 있다');

    // 격자 열 머리 D → 역할 attribute (사람의 클릭)
    const th = [...D.querySelectorAll('th.click')].find(x => /^D\b/.test(x.textContent.trim()));
    ok(!!th, '격자 열 머리 D가 눌릴 수 있다');
    th.click();
    await until(() => D.querySelector('#menu button[data-r="attribute"]'), '열 메뉴의 역할 attribute');
    D.querySelector('#menu button[data-r="attribute"]').click();
    await until(() => $('instr') && $('instr').value.includes('D열은 attribute'), '클릭이 지은 초안');
    ok(true, `클릭이 초안을 지었다: ${JSON.stringify($('instr').value)}`);

    // 사람이 글을 더 쓴다 — mock 해석 밖 문장
    const ta = $('instr');
    ta.value = ta.value + '\n판정기준이 빈칸이면 규격을 참고해 줘';
    ta.dispatchEvent(new W.Event('input'));
    ok(!$('send').disabled, '글이 있으면 보내기 단추가 켜진다');
    $('send').click();
    await until(() => D.querySelector('ul.sent'), '보낸 지시의 문장별 결과', 240000);
    await sleep(800);
    const lis = [...D.querySelectorAll('ul.sent > li')].map(li => li.firstChild.textContent.trim() + ' …');
    console.log('   문장별: ' + lis.join(' | '));
    ok(lis.some(t => t.startsWith('✔') && t.includes('D열은 attribute')), '「D열은 attribute」는 ✔(받아 반영)');
    ok(lis.some(t => t.startsWith('✗') && t.includes('판정기준이 빈칸이면')), '「판정기준이 빈칸이면 …」은 ✗(mock 해석 밖)으로 정직하게 보인다');
    ok($('instr').value === '', '보낸 뒤 지시 칸이 비워진다');

    const tags = [...D.querySelectorAll('details.llm .tag')].map(x => x.textContent);
    const pts = [...D.querySelectorAll('details.llm summary b')].map(x => x.textContent);
    console.log('   LLM 칸: ' + pts.map((p, i) => `${p}(${tags[i]})`).join(' · '));
    const tagOf = p => pts.map((x, i) => x === p ? tags[i] : null).filter(Boolean);
    ok(tagOf('generate').length && tagOf('generate').every(t => t === 'mock: 미리 넣은 정답'), '등록 상세 보기에 생성(generate) — 「mock: 미리 넣은 정답」');
    ok(tagOf('지시 해석').length && tagOf('지시 해석').every(t => t === 'mock: 고정 로직'), '등록 상세 보기에 지시 해석 — 「mock: 고정 로직」');
    const gen = [...D.querySelectorAll('details.llm')].reverse().find(d => d.querySelector('summary b').textContent === 'generate');
    ok(gen && gen.querySelectorAll('pre')[0].textContent.length > 500, '생성의 「보낸 것」에 조립한 지시문 전문이 있다');
    const told = [...D.querySelectorAll('details.llm')].reverse().find(d => d.querySelector('summary b').textContent === '지시 해석');
    ok(told && told.querySelectorAll('pre')[0].textContent.includes('판정기준이 빈칸이면'), '지시 해석의 「보낸 것」은 사람이 쓴 글 그대로다');
    ok(!/workbench_/.test(D.getElementById('judge').innerHTML), '화면에 임시 작업 자리 경로가 드러나지 않는다');

    // 확정 → 같은 문서 인입 — 판단 카드의 상세 보기에도 LLM 칸이 붙는다
    await until(() => $('confirm') && !$('confirm').disabled, '등록 확정 단추');
    $('confirm').click();
    await until(() => $('ingest'), '인입 시작 단추', 240000);
    $('ingest').click();
    let seenJudge = false, cards = 0;
    for (let t0 = Date.now(); Date.now() - t0 < 240000;) {
      const dk = D.querySelector('.need.now details.dev .dk[data-k="llm"]');
      if (dk) {
        cards++;
        if ([...dk.querySelectorAll('summary b')].some(b => b.textContent === 'judge')) { seenJudge = true; break; }
        const go = D.querySelector('.need.now button.go[data-pick]');
        if (go) { go.click(); await sleep(1500); continue; }
      }
      await sleep(300);
    }
    ok(cards > 0, `인입 판단 카드 상세 보기에 LLM 칸이 있다(본 카드 ${cards})`);
    ok(seenJudge, '판정 자리(judge) — mock 표시가 카드 상세 보기에 보인다');
    W.close();
  } catch (e) { fails.push(String(e)); console.log('✗ ' + e); }
  finally { srv.kill(); }
  console.log(fails.length ? `실패 ${fails.length}` : '모두 통과');
  process.exit(fails.length ? 1 : 0);
})();
