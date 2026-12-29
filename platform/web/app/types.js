// 스키마 — 문서 종류마다 역할과, 양식마다 그 역할을 적은 열의 이름. 고치기는 양식 등록 화면에서 한다.
'use strict';
let V = null, at = null, fi = 0, field = null, node = null;                 // at: 고른 종류, fi: 그림으로 보는 양식, field: 고른 역할
const shut = new Set(['문서 정보 (그래프에 넣지 않음)']), GR = {};              // shut: 접은 묶음, GR: 표본의 원문(예시를 볼 때 읽는다)
const flat = t => String(t || '').replace(/\s+/g, ' '), T = () => V.types.find(t => t.dt === at), formName = f => f.variant ? `변형 · ${f.sample || '표본 없음'}` : f.sample || '표본 없음';
const HEAD = {coord: ['공정 위치', 'c1'], kind: ['이름', 'c2'], point: ['이름', 'c2'], value: ['이름에 붙는 값', 'c3'], text: ['이름에 붙는 글', 'c4'], meta: ['문서 정보 (그래프에 넣지 않음)', 'c5']};
const say = r => r.as === 'kind' || r.as === 'point' ? r.name : r.field.replaceAll('_', ' ');
const fix = (f, c) => f.here ? `/register?col=${c}&back=schema#${encodeURIComponent(f.sample)}` : null;

function render() {
  const t = T();
  $('list').innerHTML = V.types.map(x => `<button type="button" data-dt="${esc(x.dt)}" ${x === t ? 'aria-current="true"' : ''}>${esc(x.kind)}<small>양식 ${x.forms.length} · 문서 ${x.docs.length}</small></button>`).join('');
  if (!t) { $('body').innerHTML = `<h1>등록한 문서 종류가 없습니다</h1><p><a class="go" href="${V.ready ? '/ingest' : '/prepare'}">${V.ready ? '문서 인입으로' : '준비로'}</a></p>`; $('fig').innerHTML = ''; return; }
  let g = '';
  const rows = t.roles.map(r => { const [w, cls] = HEAD[r.as] || ['그 밖', 'c0'], top = w === g ? '' : `<tr class="g ${cls}"><th colspan="${t.forms.length + 1}"><button type="button" data-shutg="${w}" aria-expanded="${!shut.has(w)}">${shut.has(w) ? '▸' : '▾'} ${w} <span>${t.roles.filter(x => HEAD[x.as]?.[0] === w).length}</span></button></th></tr>`; g = w;
    if (shut.has(w)) return top;
    return `${top}<tr data-f="${esc(r.field)}" class="${r.field === field ? 'on' : ''}"><td>${esc(say(r))}${r.must ? '<sup title="꼭 있어야 하는 역할">*</sup>' : ''}</td>${t.forms.map((f, i) => { const c = r.at[i]; return `<td>${!f.cols ? '<span class="no">?</span>' : !c ? '<span class="no">없음</span>' : c.map(k => { const u = fix(f, k.col), s = `${esc(flat(k.head))}`; return u ? `<a href="${esc(u)}" title="${k.col}열. 누르면 양식 등록에서 고칩니다">${s}</a>` : s; }).join('<br>')}</td>`; }).join('')}</tr>${r.field === field ? `<tr class="ex"><td>예시</td>${t.forms.map((f, i) => `<td>${sample(f, r.at[i])}</td>`).join('')}</tr>` : ''}`; }).join('');
  $('body').innerHTML = `<h1>${esc(t.kind)}<small>${esc(t.layer)} 층</small></h1>
    <table class="rt"><thead><tr><th>역할</th>${t.forms.map(f => `<th>${esc(formName(f))}<small>${esc(f.at)} 확정${f.edited ? ', 그 뒤에 고침' : ''}${f.unread ? `, 읽지 않는 열 ${f.unread}` : ''}${f.cols ? ` · <button type="button" class="lnk" data-made="${esc(f.dt)}">읽은 결과</button>` : ''}</small></th>`).join('')}</tr></thead><tbody>${rows}</tbody></table>
    ${t.forms.filter(f => f.why).map(f => `<p class="sub">${esc(formName(f))}: ${esc(f.why)}</p>`).join('')}<p class="sub"><sup style="color:var(--bad)">*</sup> 꼭 있어야 하는 역할</p>
    <h2>이 종류의 문서</h2>${t.docs.length ? `<table class="rt"><thead><tr><th>문서</th><th>읽은 양식</th><th>들어간 행</th><th>확인할 것</th></tr></thead><tbody>${t.docs.map(d => `<tr><td><a href="/ingest#${encodeURIComponent(d.name)}">${esc(d.name)}</a></td><td>${esc(d.form || '')}</td><td>${d.put ? `${d.put.in} / ${d.put.rows}` : '<span class="no">아직 넣지 않음</span>'}</td><td>${d.later || ''}</td></tr>`).join('')}</tbody></table>` : '<p class="sub">아직 없습니다. <a href="/ingest">문서 인입</a>에서 올립니다.</p>'}`;
  fig();
}
// 표본에서 그 열의 값을 셋까지
function sample(f, cs) {
  if (!cs || !f.cols) return ''; if (!f.here) return '표본이 지워졌습니다';
  const g = GR[f.sample];
  if (!g) { GR[f.sample] = 1; fetch('/api/sample?name=' + encodeURIComponent(f.sample), {cache: 'no-store'}).then(r => r.json()).then(d => { GR[f.sample] = d.sheets || []; keepAt(render); }).catch(() => { GR[f.sample] = []; keepAt(render); }); }
  if (!g || g === 1) return '읽는 중';
  const s = g.find(x => x.name === f.sheet), R = f.rows, out = [];
  for (let r = R.start; s && r <= R.end && out.length < 3; r++) if (!R.skip.includes(r)) for (const c of cs) { const v = s.cells?.[c.col + r], t = flat(v && typeof v === 'object' ? v.value ?? v.v : v).trim(); if (t && !out.includes(t)) out.push(t); }
  return out.length ? out.slice(0, 3).map(t => esc(t.length > 60 ? t.slice(0, 59) + '…' : t)).join('<br>') : '표본에 값이 없음';
}
const keepAt = fn => { const y = $('body').scrollTop; fn(); $('body').scrollTop = y; };
function fig() {
  const t = T(), f = t.forms[fi]?.cols ? t.forms[fi] : t.forms.find(x => x.cols), F = $('fig'); if (!f) { F.innerHTML = ''; return; }
  F.innerHTML = `${t.forms.length > 1 ? `<label>양식<select id="which">${t.forms.map((x, i) => x.cols ? `<option value="${i}" ${x === f ? 'selected' : ''}>${esc(formName(x))}</option>` : '').join('')}</select></label>` : ''}<div class="fmap">${Form.svg(f, {pick: node})}</div>${node ? Form.info(f, node) : '<p class="sub">동그라미를 누르면 정의가 나옵니다.</p>'}`;
}
const colsOf = x => T().roles.find(r => r.field === x)?.at[fi] || [];
async function made(dt) {
  const r = await fetch('/api/register/form?dt=' + encodeURIComponent(dt), {cache: 'no-store'}), f = await r.json(), D = $('dlg');
  D.innerHTML = `<div class="top"><h2>${esc(f.sample || '')}을(를) 읽은 결과</h2><button class="mini" data-shut="1">닫기</button></div>${r.ok ? `<p class="sub">확정할 때 표본 하나를 읽어 본 것입니다. 그래프에 넣은 것이 아닙니다.</p>${tree(f.result)}` : `<p>${esc(f.why)}</p>`}`;
  D.showModal();
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-dt],[data-made],[data-node],[data-go],[data-shut],[data-shutg],[data-f]'); if (e.target === $('dlg')) return $('dlg').close(); if (!b || e.target.closest('a')) return; const s = b.dataset;
  if (s.shut) $('dlg').close();
  else if (s.shutg) { shut.has(s.shutg) ? shut.delete(s.shutg) : shut.add(s.shutg); keepAt(render); }
  else if (s.made) made(s.made);
  else if (s.dt) { at = s.dt; fi = 0; field = node = null; history.replaceState(null, '', '#' + encodeURIComponent(at)); render(); }
  else if (s.node) { node = node === s.node ? null : s.node; fig(); }
  else if (s.go || s.f) {                                                   // 표의 역할과 그림의 동그라미를 서로 짚는다
    if (s.f && s.f === field) { field = null; return keepAt(render); }
    field = s.f || T().roles.find(r => (r.at[fi] || []).some(c => c.col === s.go))?.field;
    const r = T().roles.find(x => x.field === field), c = colsOf(field)[0]?.col, f = T().forms[fi], m = f?.cols?.find(x => x.col === c)?.ms.find(x => x.field === field);
    node = !m || r.as === 'meta' ? null : r.as === 'coord' ? '공정' : r.as === 'kind' || r.as === 'point' ? c : m.to || null;
    shut.delete(HEAD[r?.as]?.[0]); keepAt(render); if (s.go) document.querySelector('.rt .on')?.scrollIntoView({block: 'nearest'});
  }
});
document.addEventListener('change', e => { if (e.target.id === 'which') { fi = +e.target.value; node = null; fig(); } });
(async () => {
  try { V = await (await fetch('/api/schemas', {cache: 'no-store'})).json(); if (V.why) throw Error(V.why); } catch (e) { $('body').innerHTML = `<div class="problem"><b>${esc(e.message || '서버에 연결하지 못했습니다.')}</b></div>`; return; }
  const h = decodeURIComponent(location.hash.slice(1)); at = V.types.some(t => t.dt === h) ? h : V.types[0]?.dt; render();
})();
