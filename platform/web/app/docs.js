// 문서 인입의 첫 화면 — 올린 문서를 폴더로 나누어 보고, 등록한 표 양식이 무엇을 읽는지 보인다. 상태와 보내는 일은 ingest.js가 맡는다.
// 폴더는 목록에서만 나눈다. 원본의 자리와 넣는 방법은 바뀌지 않는다.
'use strict';
const Docs = (() => {
  let at = null, q = '', st = '', naming = null, K = null;                // at: 보는 폴더(null 모두, '' 폴더 밖), naming: 이름을 적는 중인 폴더('' 새 폴더)
  const sel = new Set(), STATE = {need: '양식 등록 필요', none: '아직 넣지 않음', part: '일부 들어감', all: '모두 들어감', later: '확인할 것 있음'};
  const state = d => !d.put ? d.need ? 'need' : 'none' : d.put.in < d.put.rows ? 'part' : 'all', kind = dt => K?.find(t => t.dt === dt)?.kind || dt || '';
  const shown = () => V.docs.filter(d => (at === null || d.at === at) && (!q || d.name.toLowerCase().includes(q.toLowerCase())) && (!st || (st === 'later' ? d.later : state(d) === st)));
  const load = () => { if (!K) { K = []; fetch('/api/schemas', {cache: 'no-store'}).then(r => r.json()).then(d => { K = d.types || []; if (!V.name) { side(); list(); } }).catch(() => {}); } };

  function html() {
    load(); if (at && !V.folders.includes(at)) at = null; if (naming && !V.folders.includes(naming)) naming = null;
    if (!V.docs.length && !V.folders.length) return `${drop('문서를 여기에 놓거나 눌러서 고르세요')}${taken()}`;
    const n = f => V.docs.filter(d => f === null || d.at === f).length, b = (f, t) => `<button type="button" data-at="${f === null ? '*' : esc(f)}" aria-pressed="${at === f}"><span>${esc(t)}</span><small>${n(f)}</small></button>`;
    const name = was => `<form class="fname"><input type="text" name="to" maxlength="40" value="${esc(was)}" placeholder="폴더 이름" aria-label="폴더 이름"><button class="mini">${was ? '바꾸기' : '만들기'}</button><button type="button" class="mini" data-noname="1">그만두기</button></form>`;
    return `<div class="shelf"><nav class="folds" aria-label="폴더">${b(null, '모든 문서')}${V.folders.map(f => naming === f ? name(f) : b(f, f)).join('')}${V.folders.length ? b('', '폴더 밖') : ''}
        ${naming === '' ? name('') : '<button type="button" class="new" data-newfold="1">＋ 새 폴더</button>'}</nav>
      <section aria-label="문서 목록"><div class="top"><h2>${at === null ? '모든 문서' : esc(at || '폴더 밖')}</h2>${at ? `${B('data-rename="1"', '이름 바꾸기')}${B('data-dropfold="1"', '폴더 지우기')}` : ''}
          <input type="search" id="docq" value="${esc(q)}" placeholder="문서 이름으로 찾기" aria-label="문서 찾기"><select id="docst" aria-label="상태로 거르기"><option value="">상태 모두</option>${Object.entries(STATE).map(([k, t]) => `<option value="${k}" ${k === st ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
        ${drop(`여기에 문서를 놓거나 눌러서 올리기${at ? ` (「${esc(at)}」에 들어갑니다)` : ''}`)}<div id="docrows">${rows()}</div>${taken()}</section></div>`;
  }
  const drop = t => `<div id="drop" tabindex="0" role="button"><b>${t}</b><span>엑셀 파일. 여러 개를 한 번에 올려도 됩니다. 올리면 읽어 보기만 합니다.</span></div>`;
  const taken = () => V.samples.length ? `<details class="more"><summary>양식 등록에만 쓴 문서 ${V.samples.length}개</summary>${V.samples.map(s => `<div class="one"><span>${esc(s)}</span>${B(`data-take="${esc(s)}"`, '인입 목록에 넣기')}</div>`).join('')}</details>` : '';
  function rows() {
    const L = shown(); [...sel].forEach(n => { if (!L.some(d => d.name === n)) sel.delete(n); });
    if (!L.length) return `<p class="sub">${q || st ? '조건에 맞는 문서가 없습니다.' : at ? '빈 폴더입니다. 다른 폴더의 문서를 왼쪽의 폴더 이름 위로 끌어 놓으세요.' : '문서가 없습니다.'}</p>`;
    const move = sel.size ? `<b>${sel.size}개 고름</b><label>옮길 폴더 <select id="moveto"><option value="*">고르세요</option>${V.folders.filter(f => f !== at).map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join('')}${at === '' ? '' : '<option value="">폴더 밖으로</option>'}</select></label>${V.folders.length ? '' : '<span class="sub">먼저 왼쪽에서 폴더를 만드세요.</span>'}` : '<span class="sub">문서를 폴더로 옮기려면 왼쪽 칸을 고르거나, 줄을 폴더로 끌어 놓으세요.</span>';
    return `<div class="moving">${move}</div><table class="list docs"><thead><tr><th><input type="checkbox" data-allsel="1" aria-label="보이는 문서 모두 고르기" ${sel.size === L.length ? 'checked' : ''}></th><th>문서</th><th>양식</th><th>상태</th><th>올린 날</th></tr></thead><tbody>${L.map(d => { const s = state(d); return `<tr draggable="true" data-doc="${esc(d.name)}"><td><input type="checkbox" data-sel="${esc(d.name)}" aria-label="${esc(d.name)} 고르기" ${sel.has(d.name) ? 'checked' : ''}></td>
      <td><button type="button" class="lnk" data-open="${esc(d.name)}">${esc(d.name)}</button>${at === null && d.at ? `<small>${esc(d.at)}</small>` : ''}</td><td>${esc(kind(d.form))}</td><td><span class="${s === 'need' ? 'badtx' : s === 'all' ? 'ok' : ''}">${d.put ? `${d.put.rows}행 가운데 ${d.put.in}행 들어감` : STATE[s]}</span>${d.later ? `<small>확인할 것 ${d.later}</small>` : ''}</td><td class="sub">${esc(d.up)}</td></tr>`; }).join('')}</tbody></table>`;
  }
  const list = () => { const D = $('docrows'); if (D) D.innerHTML = rows(); };

  // 오른쪽 위: 등록한 표 양식마다 무엇을 읽는지 말로 적는다
  const last = t => String(t || '').split(' › ').at(-1).replace(/\s+/g, ' ').trim();
  function kinds() {
    load(); if (!K.length) return '<p>아직 없습니다. 처음 올린 표로 등록합니다.</p><p class="sub">표는 어느 열이 공정이고 이름이고 값인지 알아야 읽을 수 있어서, 양식마다 한 번 등록합니다.</p>';
    return `<p class="sub">올린 표의 열 이름이 아래 양식과 같으면 묻지 않고 그 양식으로 읽습니다. 다르면 양식부터 등록합니다.</p>${K.map(one).join('')}`;
  }
  function one(t) {
    const of = (...as) => t.roles.filter(r => as.includes(r.as)), full = r => (r.at[0]?.[0]?.head || Object.values(r.at)[0]?.[0]?.head || r.field).replace(/\s+/g, ' '), head = r => last(full(r)), names = rs => esc([...new Set(rs.map(head))].join(', ')), cut = (rs, n = 8) => { const L = [...new Set(rs.map(head))]; return esc(L.slice(0, n).join(', ')) + (L.length > n ? ` 외 ${L.length - n}개` : ''); };
    const where = of('coord').filter(r => ['process_group', 'process_ref'].includes(r.field)), rest = of('coord').filter(r => !where.includes(r)), ents = of('kind', 'point'), vals = of('value'), texts = of('text'), meta = of('meta'), put = t.docs.filter(d => d.put).length, v = t.forms.filter(f => f.variant).length, base = t.forms.find(f => !f.variant) || t.forms[0];
    const by = {}; ents.forEach(r => (by[r.name] ??= []).push(r));
    const row = (k, x) => x ? `<dt>${k}</dt><dd>${x}</dd>` : '';
    return `<article class="kind"><h3><a href="/schema#${encodeURIComponent(t.dt)}">${esc(t.kind)}</a> <span class="sub">${esc(t.layer)} 층</span></h3>
      <p>${where.length ? '공정마다' : '행마다'} 이름을 세우고${vals.length + texts.length ? `, 그 이름에 ${[vals.length && `값 ${vals.length}가지`, texts.length && `글 ${texts.length}가지`].filter(Boolean).join('와 ')}를 붙입니다` : ' 관계로 잇습니다'}.</p>
      <dl class="rolelist">${row('공정을 찾는 열', names(where))}${row('이름', Object.entries(by).map(([c, rs]) => `<b>${esc(c)}</b> ${esc([...new Set(rs.map(full))].join(', '))}`).join('<br>'))}${row('적용 범위', names(rest))}${row('값', cut(vals))}${row('글', cut(texts))}${row('넣지 않는 문서 정보', meta.length ? `${meta.length}개 열` : '')}${row('등록에 쓴 문서', `${esc(base?.sample || '')}${base?.sheet ? `, ${esc(base.sheet)} 시트` : ''}`)}${row('열 이름이 다른 변형', v ? `${v}개` : '')}${row('넣은 문서', `${put}개`)}</dl></article>`;
  }

  // ---- 하는 일. 처리했으면 true
  const folder = (b, say) => post('folder', b, say || '저장하는 중입니다.');
  function click(e) {
    const b = e.target.closest('button'), s = b?.dataset; if (!s) return false;
    if ('at' in s) { at = s.at === '*' ? null : s.at; sel.clear(); render(); }
    else if (s.newfold) { naming = ''; render(); document.querySelector('.fname input').focus(); }
    else if (s.rename) { naming = at; render(); document.querySelector('.fname input').select(); }
    else if (s.noname) { naming = null; render(); }
    else if (s.dropfold) { const n = V.docs.filter(d => d.at === at).length; if (confirm(`「${at}」 폴더를 지울까요?${n ? ` 안의 문서 ${n}개는 지워지지 않고 「폴더 밖」으로 갑니다.` : ''}`)) folder({do: 'drop', of: at}); }
    else return false;
    return true;
  }
  document.addEventListener('submit', async e => {
    if (!e.target.matches('.fname')) return; e.preventDefault(); const was = naming, to = e.target.elements.to.value.trim(); if (!to) return;
    const d = await folder(was ? {do: 'name', of: was, to} : {do: 'new', to}); if (!d.ok) return; naming = null; if (was) at = to; render();
  });
  document.addEventListener('change', e => {
    const t = e.target, s = t.dataset;
    if (t.id === 'docst') { st = t.value; list(); }
    else if (s.sel) { t.checked ? sel.add(s.sel) : sel.delete(s.sel); list(); }
    else if (s.allsel) { shown().forEach(d => t.checked ? sel.add(d.name) : sel.delete(d.name)); list(); }
    else if (t.id === 'moveto' && t.value !== '*') move([...sel], t.value);
  });
  document.addEventListener('input', e => { if (e.target.id === 'docq') { q = e.target.value.trim(); list(); } });
  const move = async (docs, to) => { const d = await folder({do: 'move', docs, to}, '옮기는 중입니다.'); if (d.ok) { sel.clear(); render(); } };
  let held = null;                                                        // 끌고 있는 문서
  const over = e => held && e.target.closest?.('.folds [data-at]:not([data-at="*"])'), lit = x => document.querySelectorAll('.folds .into').forEach(y => y !== x && y.classList.remove('into'));
  document.addEventListener('dragstart', e => { const r = e.target.closest?.('[data-doc]'); held = r && !busy ? sel.has(r.dataset.doc) ? [...sel] : [r.dataset.doc] : null; if (held) { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', held.join('\n')); } });
  document.addEventListener('dragover', e => { const x = over(e); lit(x); x?.classList.add('into'); });
  document.addEventListener('drop', e => { const x = over(e); if (x) move(held, x.dataset.at); });
  document.addEventListener('dragend', () => { held = null; lit(null); });
  return {html, kinds, click, now: () => at || '', forget: () => { K = null; }};
})();
