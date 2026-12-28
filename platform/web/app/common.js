// 모든 화면이 함께 쓰는 것 — 화면 이동, 오른쪽 아래 LLM 사용 표시(개발하는 동안).
'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

(() => {
  const h = document.querySelector('header'), here = h.dataset.page;
  const pages = [['/prepare', '준비'], ['/register', '양식 등록'], [null, '문서 인입'], [null, '결과'], ['/map', '온톨로지 맵']];
  h.innerHTML = `<b class="brand">온톨로지</b><nav aria-label="화면">${pages.map(([p, t]) => p ? `<a href="${p}" ${p === here ? 'aria-current="page"' : ''}>${t}</a>` : `<span title="아직 만들지 않았습니다">${t}</span>`).join('')}</nav>`;
})();

const llmBox = document.createElement('div');
llmBox.id = 'llm';
document.body.append(llmBox);
let llmOpen = false;
const num = n => Number(n || 0).toLocaleString('ko');
async function llmPanel() {
  let d;
  try { d = await (await fetch('/api/llm', {cache: 'no-store'})).json(); } catch { return; }
  const say = m => m.map(x => `[${x.role}]\n${x.content}`).join('\n\n');
  llmBox.innerHTML = `${llmOpen ? `<div class="panel"><b>LLM 사용 기록</b><p class="sub">최근 ${d.rows.length}건입니다. 누르면 보낸 것과 받은 것이 보입니다.</p>${d.rows.map(r => {
    const u = r.usage; return `<details class="call"><summary><span>${esc(r.at || '')}</span><b>${esc(r.model)}</b><span>${u ? `입력 ${num(u.prompt_tokens)} · 출력 ${num(u.completion_tokens)} · 합 ${num(u.total_tokens)} 토큰` : '토큰 기록 없음'}</span><span>${r.secs}초</span>${r.error ? '<span class="err">실패</span>' : ''}</summary>
    <p class="sub">보낸 것</p><pre>${esc(say(r.messages))}</pre><p class="sub">받은 것</p><pre>${esc(r.error || r.out)}</pre></details>`; }).join('') || '<p>아직 부른 적이 없습니다.</p>'}</div>` : ''}
    <div class="bar"><button aria-expanded="${llmOpen}">LLM ${num(d.calls)}회 · ${num(d.tokens)} 토큰${d.rows[0] ? ` · 최근 ${esc(d.rows[0].model)}` : ''}</button></div>`;
  llmBox.querySelector('.bar button').onclick = () => { llmOpen = !llmOpen; llmPanel(); };
}
llmPanel();
