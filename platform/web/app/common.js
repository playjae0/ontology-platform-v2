// 모든 화면이 함께 쓰는 것 — 왼쪽의 화면 이동, 코파일럿의 첫 인사, 오른쪽 아래 LLM 사용 표시(개발하는 동안).
'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

(() => {
  const h = document.querySelector('header'), here = h.dataset.page, R = document.documentElement, slim = () => { try { return localStorage.getItem('nav') === 'slim'; } catch { return false; } };
  const a = ([p, t]) => p ? `<a href="${p}" ${p === here ? 'aria-current="page"' : ''}>${t}</a>` : `<span title="아직 만들지 않았습니다">${t}</span>`;
  R.classList.toggle('slim', slim());                                    // 표가 넓은 화면에서는 메뉴를 접어 둘 수 있다
  h.innerHTML = `<b class="brand">온톨로지</b><nav aria-label="화면">${[['/', '메인'], ['/prepare', '준비'], ['/ingest', '문서 인입'], ['/schema', '스키마'], [null, '결과']].map(a).join('')}</nav>
    <button type="button" id="navb" aria-label="메뉴 접기와 펴기" title="메뉴 접기와 펴기">≡</button>`;
  $('navb').onclick = () => { const s = !R.classList.contains('slim'); R.classList.toggle('slim', s); try { localStorage.setItem('nav', s ? 'slim' : ''); } catch { /* 저장하지 못해도 접힌다 */ } };
})();
// 코파일럿 접기 — 옆에 혼자 있으면 옆으로 접고, 다른 것과 함께 있으면 제목 줄만 남긴다
(() => {
  const c = document.querySelector('.chat'); if (!c) return;
  const side = c.tagName === 'ASIDE', R = document.documentElement, b = document.createElement('button'), key = side ? 'chat' : 'chat2';
  const set = s => { side ? R.classList.toggle('nochat', s) : c.classList.toggle('shut', s); b.textContent = s ? (side ? '코파일럿' : '펴기') : '접기'; b.setAttribute('aria-expanded', String(!s)); b.title = s ? '코파일럿 펴기' : '코파일럿 접기'; };
  b.type = 'button'; b.className = 'mini fold';
  b.onclick = () => { const s = !(side ? R.classList.contains('nochat') : c.classList.contains('shut')); set(s); try { localStorage.setItem(key, s ? 'shut' : ''); } catch { /* 저장하지 못해도 접힌다 */ } };
  let s = false; try { s = localStorage.getItem(key) === 'shut'; } catch { /* 처음에는 펴 둔다 */ }
  set(s); c.querySelector('.top').append(b);
})();
const hi = t => `<div class="msg hi">${esc(t)}</div>`;                      // 코파일럿의 첫 말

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
    const u = r.usage; return `<details class="call"><summary><span>${esc(r.at || '')}</span><b>${esc(r.model)}</b><span>${u ? `입력 ${num(u.prompt_tokens)} · 출력 ${num(u.completion_tokens)} 토큰` : '토큰 기록 없음'}</span><span>${r.secs}초</span>${r.error ? '<span class="err">실패</span>' : ''}</summary>
    <p class="sub">보낸 것</p><pre>${esc(say(r.messages))}</pre><p class="sub">받은 것</p><pre>${esc(r.error || r.out)}</pre></details>`; }).join('') || '<p>아직 부른 적이 없습니다.</p>'}</div>` : ''}
    <div class="bar"><button aria-expanded="${llmOpen}">LLM ${num(d.calls)}회 · 입력 ${num(d.in)} · 출력 ${num(d.out)} 토큰${d.rows[0] ? ` · 최근 ${esc(d.rows[0].model)}` : ''}</button></div>`;
  llmBox.querySelector('.bar button').onclick = () => { llmOpen = !llmOpen; llmPanel(); };
}
llmPanel();
