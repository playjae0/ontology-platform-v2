// 산문의 목차 — 시트마다 LLM이 읽은 목차와 자른 자리를 보고 고친다. 상태와 보내는 일은 ingest.js가 맡는다(V.prose).
// 목차, 조각, 살펴볼 곳은 모두 서버가 준 것을 그린다. 여기서는 자르거나 판단하지 않는다.
'use strict';
const Prose = (() => {
  const ROLE3 = {node: '노드', group: '묶음', text: '설명 글'}, SHEET = {read: '읽기', ref: '글만 보관', skip: '빼기'}, SEEN = ['image/png', 'image/jpeg', 'image/gif', 'image/webp', 'image/bmp'];
  let sheet = null, row = null, to = null, tab = 'cut', lit = [], doc = null, drag = null, at = 'cut';      // row~to: 고른 줄. tab: cut 조각, look 살펴볼 곳, row 고른 줄. at: cut 조각과 제목, got 추출 결과
  const shut = new Set();
  const P = () => V.prose, S = () => P().read[sheet], info = () => P().sheets.find(s => s.name === sheet), reads = () => P().sheets.filter(s => s.role === 'read');
  const left = () => reads().filter(s => !P().read[s.name]), short = (t, n) => { t = String(t ?? '').replace(/\s+/g, ' '); return t.length > n ? t.slice(0, n) + '…' : t; };

  // 목차에서 바로 얻는 것: 제목의 단, 줄마다 바로 위 제목, 줄마다 조각
  let M = null;
  function model() {
    const s = S(), H = new Map(s.tree.heads.map(h => [h.row, h])), text = new Map(s.lines.map(l => [l.row, l.text])), off = new Set(s.tree.ignore), depth = new Map();
    const deep = r => { if (!depth.has(r)) { const u = H.get(r)?.up; depth.set(r, 1 + (H.has(u) ? deep(u) : 0)); } return depth.get(r); };
    s.tree.heads.forEach(h => deep(h.row));
    const own = new Map(), piece = new Map(), start = new Map(), spans = s.tree.spans || []; let now = null;
    for (const l of s.lines) { if (H.has(l.row)) now = l.row; else own.set(l.row, now); }
    s.pieces.forEach((p, i) => {                                         // 자른 제목은 조각의 경로에 있으므로 조각은 그 제목 줄에서 시작해 보인다
      const last = p.path.at(-1), sp = p.span && spans.find(x => x[0] <= p.from && p.to <= x[1]), a = sp ? s.lines.find(l => l.row >= sp[0]).row : H.get(last)?.cut && last < p.from && !start.has(last) && (!i || s.pieces[i - 1].to < last) ? last : p.from;
      start.set(a, i); for (const l of s.lines) if (l.row >= a && l.row <= p.to && !off.has(l.row)) piece.set(l.row, i);
    });
    const serve = new Map(); s.pieces.forEach((p, i) => p.path.forEach(r => serve.set(r, [...(serve.get(r) || []), i])));      // 제목 줄 → 그 제목을 쓰는 조각들
    M = {H, text, off, depth, own, piece, start, serve, by: lv => s.tree.heads.filter(h => depth.get(h.row) === lv)};
  }
  const has = r => to == null ? r === row : r >= Math.min(row, to) && r <= Math.max(row, to), many = () => row && to != null && to !== row, span2 = () => [Math.min(row, to ?? row), Math.max(row, to ?? row)];
  const nameOf = r => M.H.get(r)?.name || M.text.get(r) || '';
  const pathOf = p => p.path.map(r => nameOf(r)).join(' › ') || sheet;

  function render() {
    if (doc !== V.name) { doc = V.name; sheet = row = null; shut.clear(); lit = []; tab = 'cut'; at = P().fixed ? 'got' : 'cut'; Got.reset(); }
    if (!P().fixed) at = 'cut';
    if (at === 'got' && info()?.role !== 'read') sheet = reads()[0].name;
    if (sheet !== '' && !P().sheets.some(s => s.name === sheet)) sheet = P().sheets.length > 1 && !Object.keys(P().read).length ? '' : (reads()[0] || P().sheets[0])?.name;      // '' 는 시트 고르기
    document.body.classList.add('prose'); M = null; if (S()) model();
    if (row && !M?.text.has(row)) row = null; if (!row || !M.text.has(to)) to = null;
    head(); tools(); body(); side(); chat();
  }
  function head() {
    const own = V.docs.find(d => d.name === V.name)?.at;
    $('setup').innerHTML = `<form><div class="crumb"><span><button type="button" class="lnk" data-home="1">문서 인입</button>${own ? ` › ${esc(own.replaceAll('/', ' › '))}` : ''}</span><button type="button" class="lnk" id="how">넣는 방법</button></div>
      <div class="line"><select id="which" class="docname" aria-label="보고 있는 문서">${V.docs.map(d => `<option ${d.name === V.name ? 'selected' : ''} value="${esc(d.name)}">${esc(d.name)}</option>`).join('')}</select><span class="gap"></span>${B('data-ptable="1"', '산문으로 읽지 않기')}</div>
      <ol class="steps">${[['cut', '조각과 제목'], ['got', '추출 결과'], ['', '제목의 자리'], ['', '넣기']].map(([k, t]) => `<li ${k === at ? 'aria-current="step"' : k === 'cut' ? 'class="past"' : ''}>${k && k !== at && P().fixed ? `<button type="button" class="lnk" data-pat="${k}">${t}</button>` : t}</li>`).join('')}</ol></form>`;
  }
  function tools() {
    const s = info(), r = S(), got = at === 'got', L = got ? reads() : P().sheets;
    $('tools').innerHTML = `<div class="shs" role="tablist" aria-label="시트">${!got && L.length > 1 ? `<button type="button" role="tab" data-plist="1" aria-selected="${sheet === ''}">시트 고르기<small>${reads().length}/${P().sheets.length}개 읽기</small></button>` : ''}${L.map(x => { const y = P().read[x.name]; return `<button type="button" role="tab" data-psheet="${esc(x.name)}" aria-selected="${x.name === sheet}" class="${x.role}">${esc(x.name)}<small>${got ? Got.asks() ? `조각 ${y.pieces.length}개` : `${Got.count(x.name)}개` : x.role !== 'read' ? SHEET[x.role] : !y ? '읽기 전' : y.ok ? '✓ 정함' : y.look.length ? `살펴볼 곳 ${y.look.length}` : '정하기 전'}</small></button>`; }).join('')}</div>
      <label class="shr" ${s && !got ? '' : 'hidden'}>이 시트 <select id="prole" ${r?.ok ? 'disabled' : ''}>${Object.entries(SHEET).map(([k, t]) => `<option value="${k}" ${k === s?.role ? 'selected' : ''}>${t}</option>`).join('')}</select></label>`;
  }

  // ---------------------------------------------------------------- 가운데
  function body() {
    const D = $('doc'), s = S(), was = $('ol'), key = V.name + '|' + sheet, old = was?.dataset.key === key ? was.scrollTop : 0, g = () => G?.sheets.find(x => x.name === sheet);
    if (at === 'got') {
      const o = $('gl'), y = o?.dataset.key === key ? o.scrollTop : 0;
      D.innerHTML = Got.body(sheet, s, M, pics(g()).map(x => ({...x, img: img(x)}))); if ($('gl')) { $('gl').dataset.key = key; $('gl').scrollTop = y; } return;
    }
    if (sheet === '') { D.innerHTML = pickSheets(); return; }
    if (info()?.role !== 'read') { D.innerHTML = g() ? Sheet.html(g()) : ''; return; }
    if (!s) { D.innerHTML = `<div class="pstart"><p>시트 ${left().length}개의 목차를 읽습니다. 시트마다 30초쯤 걸립니다.</p>${B('data-pread="1"', '목차 읽기', true)}</div>${g() ? Sheet.html(g()) : ''}`; return; }
    D.innerHTML = `<div class="obar"><span>제목 ${s.tree.heads.length}개, 조각 ${s.pieces.length}개</span><span class="gap"></span>
        ${s.ok ? B('data-pfix=""', '다시 고치기') : `${B(`data-pundo="1" ${s.undo ? '' : 'disabled'}`, '되돌리기')}${B('data-pfix="1"', '이대로 정하기', true)}`}</div>
      <div id="ol" class="ol" tabindex="0">${lines(g())}</div>${many() ? bar(s) : ''}`;
    $('ol').dataset.key = key; $('ol').scrollTop = old;
  }
  const pics = g => (g?.images || []).map((x, k) => ({...x, k: k + 1, row: +/\d+/.exec(x.cell || '1')[0]}));
  const img = x => SEEN.includes(x.mime) ? `<img loading="lazy" alt="그림 ${x.k}" src="/api/ingest/image?name=${encodeURIComponent(V.name)}&ref=${encodeURIComponent(x.ref)}">` : '화면에 보일 수 없는 형식의 그림';
  // 끌어서 고른 줄들에 할 수 있는 일
  function bar(s) {
    const [a, b] = span2(), L = s.lines.filter(l => l.row >= a && l.row <= b), n = L.reduce((x, l) => x + l.text.length + 1, 0), mine = (s.tree.spans || []).some(x => x[0] <= b && a <= x[1]);
    return `<div class="rbar"><b>${a}~${b}행</b><span>${L.length}줄, ${num(n)}자</span>${s.ok ? '' : `${B('data-prange="span"', '이 줄들을 조각 하나로', true)}${mine ? B('data-prange="unspan"', '줄로 정한 조각 풀기') : ''}${B(`data-prange="${L.every(l => M.off.has(l.row)) ? 'unskip' : 'skip'}"`, L.every(l => M.off.has(l.row)) ? '읽기' : '읽지 않음')}`}${B('data-psay="1"', '코파일럿에게 말하기')}<span class="gap"></span>${B('data-pgo=""', '고르기 풀기')}</div>`;
  }
  // 시트 고르기 — LLM이 정한 것을 사람이 확인하고 바꾼 뒤에 읽는다
  function pickSheets() {
    const n = left().length, size = x => { const g = G?.sheets.find(y => y.name === x.name); return g ? `${num(g.max_row)}행${g.images?.length ? `, 그림 ${g.images.length}개` : ''}` : ''; };
    return `<div class="pstart"><p>${n ? `읽기로 한 시트 ${n}개의 목차를 LLM이 읽습니다. 시트마다 30초쯤 걸립니다.` : '읽기로 한 시트를 모두 읽었습니다.'}</p>${n ? B('data-pread="1"', '목차 읽기', true) : ''}</div>
      <div class="shbox"><table class="shl"><thead><tr><th>시트</th><th>크기</th><th>어떻게 할까</th><th>LLM이 본 까닭</th><th>지금</th></tr></thead><tbody>${P().sheets.map(x => { const r = P().read[x.name];
        return `<tr><td><button type="button" class="lnk" data-psheet="${esc(x.name)}">${esc(x.name)}</button></td><td>${size(x)}</td><td><div class="seg">${Object.entries(SHEET).map(([k, t]) => `<button type="button" data-prole="${k}" data-of="${esc(x.name)}" aria-pressed="${x.role === k}" ${r?.ok ? 'disabled' : ''}>${t}</button>`).join('')}</div></td><td>${x.by ? '직접 고름' : esc(x.why || '')}</td><td>${x.role !== 'read' ? '' : !r ? '읽기 전' : `조각 ${r.pieces.length}개${r.ok ? ', 정함' : ''}`}</td></tr>`; }).join('')}</tbody></table></div>`;
  }
  function level(c, lock) {
    const hs = M.by(c.level);
    return `<tr><td>${c.level}</td><td><button type="button" class="lnk" data-plit="${hs.map(h => h.row).join()}">${esc(hs.slice(0, 3).map(h => short(nameOf(h.row), 16)).join(', '))}${hs.length > 3 ? ` 외 ${hs.length - 3}` : ''}</button></td>
      <td><button type="button" class="cutb" ${lock} data-pcut="${c.level}" aria-pressed="${c.on}">${c.n}조각, ${c.min === c.max ? c.min : `${c.min}~${c.max}`}줄</button></td></tr>`;
  }
  function hidden(r) {                                                     // 접은 제목 아래인가
    for (let u = M.H.has(r) ? M.H.get(r).up : M.own.get(r); u != null; u = M.H.get(u)?.up) if (shut.has(u)) return true;
    return false;
  }
  // 목차와 본문 — 조각이 시작하는 곳마다 띠, 줄마다 단만큼 들여 쓴 글, 오른쪽에 무엇으로 보았는지와 까닭
  function lines(g) {
    const s = S(), L = new Set(lit), ch = new Set(s.changed || []), kids = new Set([...s.tree.heads.map(h => h.up), ...M.own.values()]), base = s.tree.head ? 1 : 0;
    const doubt = new Map((s.more || []).flatMap(x => x.rows.map(r => [r, x.say]))), of = N => N.length === 1 ? `조각 ${N[0] + 1}` : `조각 ${N[0] + 1}~${N.at(-1) + 1}`;
    const acts = p => {                                                    // 이 조각에서 바로: 바로 위 제목째로 합치기, 아래 제목마다 나누기
      if (s.ok) return ''; if (p.span) return `<button type="button" data-punspan="${p.from}">줄로 정한 것 풀기</button>`;
      const r = p.path.at(-1), h = M.H.get(r), up = !h ? null : h.cut ? h.up : r, all = M.serve.get(up) || [];
      return !h ? '' : `${all.length > 1 ? `<button type="button" data-pjoin="${r}">${of(all)} 합치기</button>` : ''}${h.cut && s.tree.heads.some(x => x.up === r) ? `<button type="button" data-psplit="${r}">나누기</button>` : ''}`;
    };
    const band = (p, i) => `<div class="band ${i % 2 ? 'p1' : 'p0'}" data-i="${i}"><b>조각 ${i + 1}</b><span>${p.path.length ? p.path.map(x => `<button type="button" class="ttl" data-pgo="${x}" title="누르면 이 제목을 고칩니다">${esc(short(nameOf(x), 40))}</button>`).join(' › ') : '제목 없음'}</span><em>${p.lines}줄, ${num(p.chars)}자${p.auto ? ', 길어서 더 나눔' : ''}</em><i>${acts(p)}</i></div>`;
    const note = (r, h) => {
      const N = M.serve.get(r), say = r === s.tree.head ? '시트의 제목' : M.off.has(r) ? '읽지 않음' : h ? `${M.depth.get(r)}단${h.role ? ` ${ROLE3[h.role]}` : ''}` : '';
      return `${N ? `<b>${of(N)}의 ${N.every(i => s.pieces[i].path.at(-1) === r) ? '' : '위 '}제목</b>` : ''}${say ? `<span>${say}</span>` : ''}${h && s.why[r] ? `<small>${esc(s.why[r])}</small>` : ''}${doubt.has(r) ? `<strong>${esc(doubt.get(r))}</strong>` : ''}`;
    };
    const L_ = pics(g), all = s.lines.map(l => l.row);
    const pic = (a, b, i) => L_.filter(x => x.row >= a && x.row < b).map(x => `<div class="pic ${i === undefined ? '' : i % 2 ? 'p1' : 'p0'}"><u></u>${SEEN.includes(x.mime) ? img(x) : `<p>${img(x)}</p>`}<em><b>그림 ${x.k}</b>${i === undefined ? '' : `<span>조각 ${i + 1}에 포함</span>`}</em></div>`).join('');
    return pic(0, all[0]) + s.lines.map((l, k) => {
      const r = l.row; if (hidden(r)) return '';
      const h = M.H.get(r), i = M.piece.get(r) ?? M.serve.get(r)?.[0], st = M.start.get(r), top = r === s.tree.head, d = top ? 0 : base + (h ? M.depth.get(r) - 1 : M.depth.get(M.own.get(r)) || 0);
      const cls = ['ln', h || top ? 'h' : 'b', top ? 'top' : h ? `h${Math.min(M.depth.get(r), 4)}` : '', M.off.has(r) ? 'off' : '', i === undefined ? '' : i % 2 ? 'p1' : 'p0', M.serve.has(r) ? 'ttl' : '', row && has(r) ? 'on' : '', L.has(r) ? 'lit' : '', ch.has(r) ? 'ch' : ''].filter(Boolean).join(' ');
      return `${st !== undefined ? band(s.pieces[st], st) : ''}<div class="${cls}" data-prow="${r}"><u>${r}</u><p>${'<q></q>'.repeat(d)}${h && kids.has(r) ? `<button type="button" class="tw" data-pshut="${r}" aria-expanded="${!shut.has(r)}" aria-label="접기와 펴기">${shut.has(r) ? '▸' : '▾'}</button>` : '<span class="tw"></span>'}<span>${esc(l.text)}</span></p><em>${note(r, h)}</em></div>${pic(r, all[k + 1] ?? Infinity, i)}`;
    }).join('');
  }

  // ---------------------------------------------------------------- 오른쪽
  function side() {
    const s = S(), n = s?.look.length || 0;
    $('nacts').innerHTML = ''; if (at === 'got') { Got.side(); return; }
    if (!s) { $('tabs').innerHTML = '<h2>목차</h2>'; $('names').innerHTML = ''; return; }
    $('tabs').innerHTML = [['cut', `조각 ${s.pieces.length}`], ['look', `살펴볼 곳 ${n}`], ['row', row ? `${row}행` : '고른 줄']].map(([k, t]) => `<button type="button" role="tab" data-ptab="${k}" aria-selected="${tab === k}">${t}</button>`).join('');
    $('names').innerHTML = `<div class="pad">${tab === 'cut' ? cuts(s) : tab === 'look' ? look(s) : one(s)}</div>`;
  }
  const cuts = s => `<table class="lv"><thead><tr><th>단</th><th>제목</th><th>여기서 자르면</th></tr></thead><tbody>${s.cuts.map(c => level(c, s.ok ? 'disabled' : '')).join('')}</tbody></table>
      <ol class="plist">${s.pieces.map((p, i) => `<li><button type="button" data-pband="${i}"><b>${i + 1}</b><span>${p.path.length ? esc(p.path.map(r => short(nameOf(r), 30)).join(' › ')) : '제목 없음'}</span><em>${num(p.chars)}자</em></button></li>`).join('')}</ol>`;
  const look = s => s.look.length ? s.look.map(x => `<div class="made1"><b>${esc(x.say)}</b>${x.rows.slice(0, 6).map(r => `<button type="button" class="lnk ln1" data-pgo="${r}">${r}행 ${esc(short(M.text.get(r), 34))}</button>`).join('')}${x.rows.length > 6 ? `<button type="button" class="lnk ln1" data-plit="${x.rows.join()}">모두 ${x.rows.length}줄 짚기</button>` : ''}</div>`).join('') : '<p>따로 살펴볼 곳이 없습니다.</p>';
  function one(s) {
    if (!row) return '<p>줄을 누르면 그 줄을, 여러 줄을 끌면 그 줄들을 고릅니다.</p>';
    const r = row, h = M.H.get(r), top = r === s.tree.head, off = M.off.has(r), dis = s.ok ? 'disabled' : '', i = M.piece.get(r), p = s.pieces[i];
    const chain = []; for (let u = h ? h.up : M.own.get(r); u != null; u = M.H.get(u)?.up) chain.unshift(u);
    const ups = s.tree.heads.filter(x => x.row < r), b = (a, t, on) => `<button type="button" class="mini" ${dis} ${a} ${on === undefined ? '' : `aria-pressed="${on}"`}>${t}</button>`;
    const set = (t, x) => `<div class="prow"><span>${t}</span><div>${x}</div></div>`;
    return `<p class="ptext">${esc(short(M.text.get(r), 400))}</p>${chain.length ? `<p class="pchain">${chain.map(u => `<button type="button" class="lnk" data-pgo="${u}">${esc(short(nameOf(u), 24))}</button>`).join(' › ')}</p>` : ''}
      ${off ? set('이 줄', b('data-pop="unskip"', '읽기')) : `${h || top ? set('역할', `<div class="seg">${Object.entries(ROLE3).map(([k, t]) => `<button type="button" ${dis} data-pop="role" data-role="${k}" aria-pressed="${h?.role === k}">${t}</button>`).join('')}</div>`) : ''}
      ${h?.role === 'node' ? set('노드 이름', `<form id="pname"><input type="text" name="v" value="${esc(h.name || '')}" ${dis} aria-label="노드 이름"><button class="mini" ${dis}>바꾸기</button></form>`) : ''}
      ${h ? set('위 제목', `<select id="pup" ${dis} aria-label="위 제목"><option value="">맨 위</option>${ups.map(u => `<option value="${u.row}" ${u.row === h.up ? 'selected' : ''}>${'　'.repeat(M.depth.get(u.row) - 1)}${u.row}행 ${esc(short(nameOf(u.row), 26))}</option>`).join('')}</select>`) + set('자르기', b('data-pop="cut" data-on="1"', '여기서 새 조각', h.cut) + b('data-pop="cut" data-on=""', '자르지 않음', !h.cut)) : top ? '' : set('자르기', b('data-pop="cut" data-on="1"', '여기서 새 조각'))}
      ${set('이 줄', (h || top ? b('data-pop="body"', '제목 아님') : b('data-pop="head"', '제목으로')) + (top ? '' : b('data-pop="top"', '시트의 제목으로')) + b('data-pop="skip"', h ? '아래 글까지 읽지 않음' : '읽지 않음'))}`}
      ${s.why[r] ? set('LLM의 까닭', esc(s.why[r])) : ''}
      ${p ? `<div class="ppiece"><b>조각 ${i + 1}</b> ${p.from}~${p.to}행, ${p.lines}줄, ${num(p.chars)}자<br>${esc(pathOf(p))}</div>` : ''}`;
  }
  function chat() {
    const g = V.guide;
    $('ask').disabled = at === 'got'; $('ask').placeholder = at === 'got' ? '추출 결과의 대화는 아직 없습니다' : '묻거나 정할 것을 적으세요';
    $('log').innerHTML = hi(at === 'got' ? '문서의 줄 옆에 그 줄에서 뽑은 것이 있습니다.\n누르면 오른쪽에서 고치거나 뺄 수 있습니다.' : '산문의 코파일럿입니다.\n조각은 뒤에서 정보를 뽑을 때 한 번에 읽는 글이고, 제목은 그 글이 무엇에 대한 것인지 알려 줍니다.\n줄을 누르거나 여러 줄을 끌어서 고른 뒤 「여기는 따로 떼어 줘」처럼 말하면 고칠 안을 보여 드립니다.') + `<div class="msg now"><b>${esc(g.now)}</b>${esc(g.todo)}</div>` + V.chat.map(m => {
      const e = m.edit;
      return `<div class="msg ${m.who === 'me' ? 'me' : ''} ${m.bad ? 'bad' : ''}">${esc(m.text)}${e ? `<ul class="pops">${e.ops.map(o => `<li title="${esc(o.why)}">${esc(o.say)}</li>`).join('')}</ul>${e.state === 'open' ? `<div><button type="button" class="lnk" data-psheet="${esc(e.sheet)}" data-plit="${e.rows.join()}">바뀌는 줄 ${e.rows.length}개 보기</button>, 조각 ${e.n}개가 됩니다.</div><div class="row">${B('data-pans="1"', '이대로 고치기', true)}${B('data-pans=""', '그만두기')}</div>` : `<div>${e.state === 'done' ? '고쳤습니다.' : '고치지 않았습니다.'}</div>`}` : ''}</div>`;
    }).join('') + (waiting ? `<div class="msg me">${esc(waiting)}</div><div class="msg dots"><i></i><i></i><i></i></div>` : '');
    $('log').scrollTop = 1e6; $('clear').hidden = !V.chat.length;
    $('pick').hidden = !row || !S() || at === 'got'; $('pick').innerHTML = row ? `${many() ? span2().join('~') : row}행에 대해 ${B('data-pgo="" aria-label="고른 줄 풀기"', '×')}` : '';
  }

  // ---------------------------------------------------------------- 하는 일. 처리했으면 true
  const toc = ops => post('toc', {sheet, ops}, '다시 자르는 중입니다.');      // 고침 → 엔진의 자르기 → 새 조각
  function go(r, move) {
    row = r || null; to = null; lit = []; if (row) { tab = 'row'; for (let u = M.H.get(row)?.up ?? M.own.get(row); u != null; u = M.H.get(u)?.up) shut.delete(u); }
    render(); if (move) see();
  }
  const see = () => document.querySelector('#ol .on,#ol .lit')?.scrollIntoView({block: 'center'});
  async function readAll() {                                              // 시트마다 따로 읽고 바로 보인다
    const L = left().map(s => s.name);
    for (const [i, n] of L.entries()) { const d = await post('outline', {sheet: n}, `「${n}」의 목차를 LLM이 읽는 중입니다. ${i + 1}/${L.length}`); if (!d.ok) return; if (!i) { sheet = n; render(); } }
  }
  function click(e) {
    if (!V?.prose || busy) return false;
    const b = e.target.closest('button'), s = b?.dataset || {}, r = e.target.closest('[data-prow]')?.dataset.prow;
    if (at === 'got' && Got.click(e, n => { sheet = n; })) return true;
    if (s.pat) { at = s.pat; row = to = null; lit = []; render(); }
    else if ('plit' in s) { if (s.psheet) { sheet = s.psheet; render(); } lit = s.plit.split(',').map(Number); row = null; shut.clear(); render(); see(); }
    else if (s.psheet) { sheet = s.psheet; row = to = null; lit = []; tab = 'cut'; shut.clear(); render(); }
    else if (s.plist) { sheet = ''; row = null; lit = []; render(); }
    else if (s.prole) post('role', {sheet: s.of, role: s.prole});
    else if (s.pjoin || s.psplit) toc([{do: s.pjoin ? 'join' : 'split', row: +(s.pjoin || s.psplit)}]);
    else if (s.pread) readAll();
    else if (s.prange) { const [a, b2] = span2(); to = null; toc([{do: s.prange, row: a, to: b2}]); }
    else if (s.punspan) toc([{do: 'unspan', row: +s.punspan}]);
    else if (s.psay) $('ask').focus();
    else if (s.pshut) { const x = +s.pshut; shut.has(x) ? shut.delete(x) : shut.add(x); render(); }
    else if (s.pband) { shut.clear(); render(); document.querySelector(`#ol .band[data-i="${s.pband}"]`)?.scrollIntoView({block: 'start'}); }
    else if (s.pcut) toc([{do: 'cutlevel', level: +s.pcut}]);
    else if (s.pundo) post('tocundo', {sheet}, '되돌리는 중입니다.');
    else if ('pfix' in s) post('tocfix', {sheet, on: !!s.pfix}).then(d => { if (d.ok && s.pfix && P().fixed) { at = 'got'; render(); } });
    else if (s.ptab) { tab = s.ptab; render(); }
    else if ('pgo' in s) go(+s.pgo, true);
    else if (s.pop) toc([{do: s.pop, row, ...(s.role ? {role: s.role} : {}), ...('on' in s ? {on: !!s.on} : {})}]);
    else if ('pans' in s) post('tocanswer', {yes: !!s.pans}, '고치는 중입니다.');
    else if (s.ptable) { if (confirm('산문으로 읽은 목차를 지우고, 이 문서를 어떻게 넣을지 처음부터 다시 고를까요?')) post('table', {}); }
    else if (r && M && e.shiftKey && row) { to = +r; lit = []; render(); }
    else if (r && M && !b?.closest('#setup')) go(+r === row && !many() ? null : +r);
    else return false;
    return true;
  }
  document.addEventListener('change', e => {
    if (!V?.prose || busy) return;
    if (e.target.id === 'prole') post('role', {sheet, role: e.target.value});
    else if (e.target.id === 'pup') toc([{do: 'up', row, up: e.target.value ? +e.target.value : null}]);
  });
  document.addEventListener('submit', e => { if (e.target.id !== 'pname') return; e.preventDefault(); toc([{do: 'name', row, name: e.target.elements.v.value.trim()}]); });
  // 줄을 끌어서 고르기. 끄는 동안은 색만 바꾸고, 놓으면 다시 그린다
  document.addEventListener('mousedown', e => { const x = V?.prose && !busy && e.button === 0 && !e.shiftKey && !e.target.closest('button') && e.target.closest('#ol [data-prow]'); drag = x ? {a: +x.dataset.prow, b: null} : null; });
  document.addEventListener('mousemove', e => {
    if (!drag || !(e.buttons & 1)) return;
    const o = $('ol'), box = o?.getBoundingClientRect(), x = e.target.closest?.('#ol [data-prow]'); if (!box) return;
    if (e.clientY > box.bottom - 28) o.scrollTop += 14; else if (e.clientY < box.top + 28) o.scrollTop -= 14;
    if (!x || +x.dataset.prow === (drag.b ?? drag.a)) return;
    drag.b = +x.dataset.prow; const [a, b] = [Math.min(drag.a, drag.b), Math.max(drag.a, drag.b)];
    o.querySelectorAll('[data-prow]').forEach(l => l.classList.toggle('on', +l.dataset.prow >= a && +l.dataset.prow <= b));
  });
  document.addEventListener('mouseup', () => { if (drag?.b != null && drag.b !== drag.a) { row = drag.a; to = drag.b; lit = []; render(); } drag = null; });
  document.addEventListener('keydown', e => {                             // 위아래 화살표로 줄을 옮긴다
    if (e.target.id !== 'ol' || !['ArrowDown', 'ArrowUp'].includes(e.key)) return; e.preventDefault();
    const L = [...document.querySelectorAll('#ol>[data-prow]')], i = L.findIndex(x => +x.dataset.prow === (e.shiftKey && to || row)), n = L[i + (e.key === 'ArrowDown' ? 1 : -1)] || L[0];
    if (e.shiftKey && row) { to = +n.dataset.prow; render(); } else go(+n.dataset.prow); $('ol').focus({preventScroll: true}); document.querySelector('#ol .on').scrollIntoView({block: 'nearest'});
  });
  const ask = text => S() ? post('tocask', {sheet, text, row, to}, '코파일럿이 살펴보는 중입니다.') : null;
  // 맞는 표 양식이 없는 문서에서: 산문으로 읽을까
  const card = first => `<div class="card"><div class="t"><b>글로 된 문서(산문)로 읽기</b></div><div class="a">${B('data-prose="1"', '산문으로 읽기', first)}</div></div>`;
  return {render, click, ask, card, readAll, off: () => { document.body.classList.remove('prose'); $('ask').disabled = false; }};
})();
