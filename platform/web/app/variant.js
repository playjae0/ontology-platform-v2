// 양식 등록의 변형 모드 — 역할은 등록한 양식의 것으로 정해져 있고, 이 문서의 어느 열인지만 고른다. 상태와 보내는 일은 register.js가 맡는다.
'use strict';
const Var = (() => {
  let adding = null, metas = false;
  const PILL = {coord: 'c1', kind: 'c2', point: 'c2', value: 'c3', text: 'c4', meta: 'c5'};
  const KIND = {coord: '공정과 적용 범위', kind: '이름(entity)', point: '이름(entity)', value: '값(attribute)', text: '글(content)', meta: '문서 정보'};
  const ORDER = ['이름(entity)', '공정과 적용 범위', '값(attribute)', '글(content)', '문서 정보'], last = t => t.split(' › ').at(-1), of = f => V.state?.roles?.find(r => r.field === f);
  const base = f => V.forms.find(x => x.dt === (f?.base || V.setup?.base) && !x.of);
  const twin = r => V.state.roles.filter(x => last(x.label) === last(r.label)).length > 1;          // 끝 이름이 같은 역할은 윗줄까지 적는다
  const label = r => twin(r) ? r.label : last(r.label);
  const count = S => { const rs = S.roles.filter(r => r.as !== 'meta'); return [rs.length, rs.filter(r => r.cols.length).length]; };
  const at = (S, c) => S.roles.filter(r => r.cols.includes(c));

  // 지금 어디까지 왔나
  function steps() {
    const S = st(), now = V.done?.now ? 4 : S ? (S.todo.length || S.blocks.length ? 2 : 3) : form?.base ? 2 : 1;
    return `<ol class="steps">${['양식 고르기', '역할 맞추기', '결과 보고 등록', '인입에서 넣기'].map((t, i) => `<li ${i + 1 === now ? 'aria-current="step"' : i + 1 < now ? 'class="past"' : ''}>${i + 1 < now ? '✓ ' : ''}${t}</li>`).join('')}</ol>`;
  }

  // 오른쪽 위: 역할마다 이 문서의 열
  function row(S, r) {
    const wait = !r.cols.length && !r.lock, bad = !r.cols.length && r.req, opt = c => { const o = at(S, c.col).filter(x => x !== r); return `<option value="${c.col}" ${r.cols[0] === c.col ? 'selected' : ''}>${c.col} ${esc(c.head)}${o.length ? ` (지금 ${esc(o.map(label).join(', '))})` : ''}</option>`; };
    const cols = S.cols.filter(c => c.head || c.ex.length), more = r.cols.slice(1);
    return `<div class="role ${bad ? 'bad' : wait && r.as !== 'meta' ? 'wait' : ''}" data-field="${esc(r.field)}"><div class="what"><b>${esc(label(r))}</b>${r.req ? '<span class="tag">필수</span>' : ''}${r.ex.length ? `<small title="등록한 양식에서 읽은 값">예: ${esc(r.ex.map(x => String(x).slice(0, 18)).join(', '))}</small>` : ''}</div>
      <div class="to"><select data-role="1" aria-label="${esc(r.label)} 역할의 열">${wait ? '<option value="?" selected>찾지 못했습니다</option>' : ''}<option value="" ${!r.cols.length && r.lock ? 'selected' : ''}>이 문서에는 없음</option>${cols.map(opt).join('')}</select>
        ${more.map(c => `<span class="also">＋ ${c} ${esc(nm(c))} <button type="button" class="mini" data-less="${c}" aria-label="${c}열 빼기">×</button></span>`).join('')}
        ${adding === r.field ? `<select data-more="1" aria-label="함께 읽을 열"><option value="">함께 읽을 열</option>${cols.filter(c => !r.cols.includes(c.col)).map(c => `<option value="${c.col}">${c.col} ${esc(c.head)}</option>`).join('')}</select>` : ''}
        ${r.cols.length ? `<span class="acts"><button type="button" class="lnk" data-see="${r.cols[0]}">원문에서 보기</button>${r.as !== 'coord' && adding !== r.field ? '<button type="button" class="lnk" data-add="1">열 더하기</button>' : ''}</span>` : ''}</div></div>`;
  }
  function panel(S) {
    if (!S) { const b = base(form); return `<p><b>${esc(b?.kind || '')}</b>의 역할에 맞는 열을 이 문서에서 찾습니다. 열 이름이 달라도 값과 뜻을 보고 맞춥니다.</p><p class="sub">「역할 맞추기」를 누르면 역할마다 찾은 열이 여기에 나오고, 틀린 것은 바꿀 수 있습니다. 등록한 양식은 바뀌지 않습니다.</p>${b ? `<button type="button" class="mini" data-form="${esc(b.dt)}">등록한 양식 보기</button>` : ''}`; }
    const g = {}, open = S.todo.filter(t => t.kind === 'role').length; S.roles.forEach(r => (g[KIND[r.as]] ??= []).push(r));
    const metaRows = g['문서 정보'] || []; delete g['문서 정보'];
    return `${open ? `<p class="none"><span>찾지 못한 역할 ${open}개가 이 문서에 정말 없나요?</span><button type="button" class="mini" data-noall="1">${open}개 모두 이 문서에는 없음</button></p>` : ''}
      ${S.new.length ? `<div class="says new"><b>등록한 양식에 없던 열 ${S.new.length}개</b>${S.new.map(n => `<div><button type="button" class="lnk" data-see="${n.col}">${n.col} ${esc(n.head || '이름 없음')}</button> <span class="sub">${esc(n.ex.map(x => x.slice(0, 18)).join(', '))}</span></div>`).join('')}<div class="sub">읽지 않습니다. 아래 역할 가운데 맞는 것이 있으면 골라 주세요. 새로운 정보라서 꼭 넣어야 하면 새 양식으로 등록해야 합니다.</div></div>` : ''}
      ${ORDER.filter(k => g[k]).map(k => `<h3>${k}</h3>${g[k].map(r => row(S, r)).join('')}`).join('')}
      ${metaRows.length ? `<details class="more" id="metas" ${metas ? 'open' : ''}><summary>문서 정보 ${metaRows.length}개 (온톨로지에 넣지 않음)</summary>${metaRows.map(r => row(S, r)).join('')}</details>` : ''}`;
  }

  // 열 머리의 메뉴: 이 열을 어느 역할로 읽나
  function menuOf(c, qs) {
    const S = st(), mine = at(S, c.col), g = {}; S.roles.forEach(r => (g[KIND[r.as]] ??= []).push(r));
    const one = r => { const on = mine.includes(r); return `<button class="r" data-vrole="${esc(r.field)}" aria-pressed="${on}" title="${esc(r.label)}"><span class="pill ${PILL[r.as]}">${esc(label(r))}</span>${!on && r.cols.length ? `<small>지금 ${r.cols.join(', ')}열</small>` : ''}</button>`; };
    return `<h3>${c.col} ${esc(c.head)}</h3><p class="sub" style="margin:0">${c.ex.length ? `값: ${esc(c.ex.map(x => x.slice(0, 24)).join(', '))}` : '값이 없습니다'}</p>${qs}
      ${c.why && !c.lock ? `<p class="sub" style="margin:4px 0">LLM의 까닭: ${esc(c.why)}</p>` : ''}
      ${ORDER.filter(k => g[k]).map(k => `<div class="grp"><b>${k}</b><div>${g[k].map(one).join('')}</div></div>`).join('')}
      <div class="grp"><b>그 밖</b><div><button class="r" data-vrole="" aria-pressed="${!mine.length}"><span class="pill c0">읽지 않음</span></button></div></div>
      <p class="sub">다른 열이 맡은 역할을 고르면 이 열로 바뀝니다. 두 열을 함께 읽으려면 오른쪽의 「열 더하기」를 누르세요.</p>
      <div class="foot">${B(`data-hc="${c.col}"`, '화면에서 숨기기')}</div>`;
  }
  const set = (f, cols) => { const r = of(f); hot = cols[0]; adding = null; edit({do: 'role', field: f, cols}, `${last(r.label)}: ${cols.length ? cols.map(c => `${c}열`).join(', ') : '이 문서에는 없음'}`); };
  function pickMenu(f) {                                                  // 메뉴에서 고름
    const S = st(), c = menu.c, mine = at(S, c); menu = null;
    if (f) { if (!mine.some(r => r.field === f)) set(f, [c]); else drawMenu(); return; }
    if (mine.length) edit(mine.map(r => ({do: 'role', field: r.field, cols: r.cols.filter(x => x !== c)})), `${c}열 읽지 않음`); else drawMenu();
  }

  // 서버의 답보다 먼저 그리는 어림
  function guess(S, o) {
    const r = S.roles.find(x => x.field === o.field), was = r.cols;
    S.roles.forEach(x => { if (x !== r) x.cols = x.cols.filter(c => !o.cols.includes(c) || was.includes(c)); });
    r.cols = o.cols; r.lock = true;
    for (const c of S.cols) { const rs = at(S, c.col); c.ms = rs.map(x => ({as: x.as, name: x.name, to: '', field: x.field})); c.state = rs.length ? 'read' : c.state === 'unsure' ? 'unsure' : 'skip'; }
    S.todo = S.todo.filter(t => t.field !== o.field); if (o.cols.length) S.blocks = S.blocks.filter(b => b.field !== o.field);
    S.new = S.new.filter(n => !o.cols.includes(n.col));
  }
  function focus(f) {                                                     // 「다음」: 그 역할의 줄로
    const r = of(f); if (r?.as === 'meta') { metas = true; onto(); }
    const el = [...document.querySelectorAll('#ontobody .role')].find(x => x.dataset.field === f); if (!el) return;
    el.scrollIntoView({block: 'center'}); el.classList.add('lit'); setTimeout(() => el.classList.remove('lit'), 1600); el.querySelector('select').focus({preventScroll: true});
  }
  $('ontobody').addEventListener('change', e => {
    const f = e.target.closest('.role')?.dataset.field, r = f && of(f); if (!r || busy) return;
    const now = st().roles.find(x => x.field === f), v = e.target.value;
    if (e.target.dataset.role && v !== '?') set(f, v ? [v, ...now.cols.slice(1).filter(c => c !== v)] : []);
    if (e.target.dataset.more && v) set(f, [...now.cols, v]);
  });
  $('ontobody').addEventListener('click', e => {
    const b = e.target.closest('button'), s = b?.dataset; if (!b || busy || !V.state?.roles) return;
    const f = b.closest('.role')?.dataset.field;
    if (s.see) open({c: s.see}, true);
    else if (s.add) { adding = f; onto(); [...document.querySelectorAll('[data-more]')][0]?.focus(); }
    else if (s.less) set(f, st().roles.find(x => x.field === f).cols.filter(c => c !== s.less));
    else if (s.noall) { const ts = st().todo.filter(t => t.kind === 'role'); edit(ts.map(t => ({do: 'role', field: t.field, cols: []})), `역할 ${ts.length}개는 이 문서에 없음`); }
  });
  $('ontobody').addEventListener('toggle', e => { if (e.target.id === 'metas') metas = e.target.open; }, true);
  return {steps, panel, menuOf, pickMenu, guess, focus, label, of, base, count};
})();
