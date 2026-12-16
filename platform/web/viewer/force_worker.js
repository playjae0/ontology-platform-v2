/* 플랫폼 덮어쓰기 — 원본 `cli/viewer/static/force_worker.js`(B114 ①)를 그대로 옮기고 세 곳만 바꿨다(원본 파일은 손대지 않는다).
 *   ① 노드 한 걸음 상한 — Gephi ForceAtlas2의 `factor = min(factor·|d|, 10/|d|)` 상한을 넣었다(원본에는 없어 속도가
 *      1.3배씩 커지는 동안 한 프레임에 수십 칸을 뛰고 방향을 뒤집었다).
 *   ② 자리 잡으면 멈춤 — 한 반복의 평균 이동이 그래프 폭의 0.05%보다 작은 반복이 30번 이어지면 끝(반복 수로만 정한다 · 결정적).
 *   ③ 프레임 간격 — 10반복마다 16ms 쉬어 화면 한 장에 한 프레임(원본은 쉬지 않아 0.3초에 151장이 몰렸다).
 * 쓰는 곳: `platform/tools/viewer_plus.py`가 `/static/force_worker.js` 요청에 이 파일을 낸다.
 */
/* 칸 5.2 — 뷰어 **힘 배치 워커** — ForceAtlas2 계열 · Barnes–Hut · 결정적 (B114 ①).
 *
 * 화면 스레드 밖(웹 워커)에서 돌고 위치를 **이어서** 넘긴다 — 시간 예산으로 끊지 않는다(구판 B103 ②는 덩어리마다
 * 4초 예산에서 끊어 큰 그래프가 초기 배치(원)에 가까운 채 멈췄다). 알고리즘은 우리 코드다(D-165 — 번들 · 내려받기 0).
 *
 * 힘 셋(ForceAtlas2 — Jacomy 외 2014의 식):
 *   · 반발 — 질량(연결 수 + 1)의 곱에 비례 · 거리에 반비례 `kr·mᵢ·mⱼ/d` · 노드가 많아도 사분 나무로 근사(θ)
 *   · 끌림 — 엣지 양 끝 사이 거리에 비례(선형)
 *   · 중력 — 떨어진 덩어리를 붙잡는다 · 질량에 비례하는 일정한 크기로 원점을 향해
 *   · 걸음 — 전역 흔들림/견인으로 정하는 적응 속도 + 노드마다 흔들림으로 줄인다(같은 식 · 난수 0)
 *
 * **결정적이다**: 난수 0 · 걸음은 반복 수로 센다(시각으로 끊지 않는다) · 같은 시드 좌표 · 같은 반복 수면 같은 좌표.
 * 프레임은 `frameEvery` 반복마다 하나 — 몇 번째 반복의 좌표인지를 함께 보낸다.
 *
 * 메시지: start {x, y, m, edges, fixed, cfg} · stop · resume · pin {i, x, y} → frame {x, y, iter, max, done, ms}
 */
"use strict";

let X, Y, M, DX, DY, OX, OY, FIX, EA, EB, N = 0, iter = 0, maxIter = 0, running = false;
let speed = 1, speedEff = 1, cfg = {}, runMs = 0, calm = 0, settled = false;
const CALM_FRAC = 0.0005, CALM_RUN = 30, MAX_STEP = 10;

function init(m) {
  X = Float64Array.from(m.x); Y = Float64Array.from(m.y); M = Float64Array.from(m.m);
  N = X.length;
  DX = new Float64Array(N); DY = new Float64Array(N); OX = new Float64Array(N); OY = new Float64Array(N);
  FIX = Uint8Array.from(m.fixed || new Array(N).fill(0));
  EA = Int32Array.from(m.edges.map((e) => e[0])); EB = Int32Array.from(m.edges.map((e) => e[1]));
  cfg = m.cfg; iter = 0; maxIter = cfg.maxIter; speed = 1; speedEff = 1; runMs = 0; calm = 0; settled = false;
}

/** 사분 나무 — 칸마다 질량 · 질량 중심 · 자식 넷(잎은 점 하나 · 같은 자리에 쌓이면 한 칸에 모은다). */
function tree() {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < N; i++) {
    if (X[i] < x0) x0 = X[i]; if (Y[i] < y0) y0 = Y[i]; if (X[i] > x1) x1 = X[i]; if (Y[i] > y1) y1 = Y[i];
  }
  const cell = (cx0, cy0, s) => ({ x0: cx0, y0: cy0, s, m: 0, cx: 0, cy: 0, body: -1, kids: null });
  const root = cell(x0, y0, Math.max(x1 - x0, y1 - y0, 1e-3));
  const add = (c, i) => {
    const m = c.m + M[i];
    c.cx = (c.cx * c.m + X[i] * M[i]) / m; c.cy = (c.cy * c.m + Y[i] * M[i]) / m; c.m = m;
  };
  const child = (c, i) => c.kids[(X[i] >= c.x0 + c.s / 2 ? 1 : 0) + (Y[i] >= c.y0 + c.s / 2 ? 2 : 0)];
  const insert = (c, i, d) => {
    if (c.kids === null) {
      if (c.m === 0) { c.body = i; add(c, i); return; }
      if (d > 40) { add(c, i); c.body = -2; return; }
      const h = c.s / 2;
      c.kids = [0, 1, 2, 3].map((q) => cell(c.x0 + (q & 1) * h, c.y0 + (q >> 1) * h, h));
      const j = c.body; c.body = -1;
      if (j >= 0) insert(child(c, j), j, d + 1);
    }
    add(c, i);
    insert(child(c, i), i, d + 1);
  };
  for (let i = 0; i < N; i++) insert(root, i, 0);
  return root;
}

/** 반발 — 먼 칸은 질량 중심 하나로(θ) · `kr·mᵢ·mⱼ/d`(변위는 방향 × 힘). */
function repulse(root) {
  const kr = cfg.scaling, th2 = cfg.theta * cfg.theta;
  const walk = (c, i) => {
    if (c.m === 0 || (c.kids === null && c.body === i)) return;
    let dx = X[i] - c.cx, dy = Y[i] - c.cy, d2 = dx * dx + dy * dy;
    if (c.kids !== null && c.s * c.s >= th2 * d2) { for (const k of c.kids) walk(k, i); return; }
    if (d2 < 1e-9) { dx = ((i % 7) - 3) * 1e-3 + 1e-4; dy = ((i % 5) - 2) * 1e-3 + 1e-4; d2 = dx * dx + dy * dy; }
    const f = kr * M[i] * c.m / d2;                          // (dx/d) · kr·mᵢ·m/d
    DX[i] += dx * f; DY[i] += dy * f;
  };
  for (let i = 0; i < N; i++) walk(root, i);
}

function step() {
  for (let i = 0; i < N; i++) { OX[i] = DX[i]; OY[i] = DY[i]; DX[i] = 0; DY[i] = 0; }
  repulse(tree());
  // 중력 — 질량에 비례하는 일정한 크기로 원점을 향해(덩어리를 붙잡는다)
  const kg = cfg.gravity;
  for (let i = 0; i < N; i++) {
    const d = Math.hypot(X[i], Y[i]);
    if (d > 0) { const f = kg * M[i] / d; DX[i] -= X[i] * f; DY[i] -= Y[i] * f; }
  }
  // 끌림 — 선형
  for (let k = 0; k < EA.length; k++) {
    const a = EA[k], b = EB[k], dx = X[a] - X[b], dy = Y[a] - Y[b];
    DX[a] -= dx; DY[a] -= dy; DX[b] += dx; DY[b] += dy;
  }
  // 적응 속도 — 전역 흔들림/견인(ForceAtlas2 식 그대로)
  let swing = 0, traction = 0;
  for (let i = 0; i < N; i++) {
    swing += M[i] * Math.hypot(DX[i] - OX[i], DY[i] - OY[i]);
    traction += M[i] * Math.hypot(DX[i] + OX[i], DY[i] + OY[i]) / 2;
  }
  const est = 0.05 * Math.sqrt(N), minJT = Math.sqrt(est), maxJT = 10;
  let jt = cfg.jitter * Math.max(minJT, Math.min(maxJT, est * traction / (N * N)));
  const minSE = 0.05;
  if (traction > 0 && swing / traction > 2.0) { if (speedEff > minSE) speedEff *= 0.5; jt = Math.max(jt, cfg.jitter); }
  const target = swing > 0 ? jt * speedEff * traction / swing : speed;
  if (swing > jt * traction) { if (speedEff > minSE) speedEff *= 0.7; } else if (speed < 1000) speedEff *= 1.3;
  speed = speed + Math.min(target - speed, 0.5 * speed);
  let moved = 0, x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (let i = 0; i < N; i++) {
    if (FIX[i]) continue;
    const sw = M[i] * Math.hypot(DX[i] - OX[i], DY[i] - OY[i]);
    let f = speed / (1 + Math.sqrt(speed * sw));
    const df = Math.hypot(DX[i], DY[i]);
    if (df > 0) f = Math.min(f * df, MAX_STEP) / df;                 // ① 한 걸음 상한(Gephi)
    X[i] += DX[i] * f; Y[i] += DY[i] * f;
    moved += df * f;
  }
  for (let i = 0; i < N; i++) { if (X[i] < x0) x0 = X[i]; if (X[i] > x1) x1 = X[i]; if (Y[i] < y0) y0 = Y[i]; if (Y[i] > y1) y1 = Y[i]; }
  const span = Math.max(x1 - x0, y1 - y0, 1e-6);
  calm = (N && moved / N < CALM_FRAC * span) ? calm + 1 : 0;              // ② 자리 잡음 — 이어서 30반복
  if (calm >= CALM_RUN) settled = true;
  iter += 1;
}

function post(done) {
  const x = Float64Array.from(X), y = Float64Array.from(Y);
  postMessage({ type: "frame", x, y, iter, max: maxIter, done, ms: Math.round(runMs) }, [x.buffer, y.buffer]);
}

function loop() {
  if (!running) return;
  const s = performance.now();
  const until = Math.min(maxIter, iter + cfg.frameEvery);
  while (iter < until && !settled) step();
  runMs += performance.now() - s;
  const done = iter >= maxIter || settled;
  if (done) { running = false; maxIter = iter; }
  post(done);
  if (!done) setTimeout(loop, 16);                  // ③ 화면 한 장에 한 프레임                   // 메시지(멈춤 · 고정)를 받을 틈 — 좌표는 반복 수로만 정해진다
}

onmessage = (ev) => {
  const m = ev.data || {};
  if (m.type === "start") { init(m); running = true; post(false); setTimeout(loop, 16); }
  else if (m.type === "stop") { running = false; post(iter >= maxIter); }
  else if (m.type === "resume") { if (!running && iter < maxIter) { running = true; setTimeout(loop, 0); } }
  else if (m.type === "pin" && N && m.i >= 0 && m.i < N) { FIX[m.i] = 1; X[m.i] = m.x; Y[m.i] = m.y; }
};
