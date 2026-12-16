/* 플랫폼 덧붙임 — 원본 뷰어(`cli/viewer/static`)는 그대로 두고 화면 틀만 고정한다.
 *
 * 원인: sigma는 그릴 때마다 그래프 전체 범위를 화면에 맞춘다(autoRescale). 힘 배치가 퍼지는 동안, 그리고 끝난 뒤
 * 노드 하나를 끌어 범위가 바뀌는 동안 **다른 노드가 모두 화면에서 움직였다**(실측 — 한 점을 끌 때 나머지 평균 315px).
 * 고침: 배치가 도는 동안은 화면 틀이 넓어지기만 한다(줄었다 늘었다 하지 않는다). 배치가 끝나면 틀을 고정한다 —
 * 그 뒤로는 끄는 노드만 움직인다. 「다시 배치」는 새 sigma라 틀을 다시 잡는다.
 * 쓰는 곳: `platform/tools/viewer_plus.py`가 index.html의 app.js 뒤에 이 파일을 넣는다.
 */
(function () {
  if (typeof forceStart !== "function") return;
  const orig = forceStart;
  const grow = (a, b) => (a ? { x: [Math.min(a.x[0], b.x[0]), Math.max(a.x[1], b.x[1])], y: [Math.min(a.y[0], b.y[0]), Math.max(a.y[1], b.y[1])] } : b);
  const boxOf = (m) => {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (let i = 0; i < m.x.length; i++) { const x = m.x[i], y = m.y[i]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    return { x: [x0, x1], y: [y0, y1] };
  };
  window.forceStart = function (nodes, edges, seed, onFrame, opts) {
    let box = null;
    return orig(nodes, edges, seed, (m, ids) => {
      onFrame(m, ids);
      const sg = S.sigma;
      if (!sg || !sg.setCustomBBox || !m.x.length) return;
      box = grow(box, boxOf(m));                 // 넓어지기만 한다
      sg.setCustomBBox(box);
      if (m.done) LSTAT.forceSettled = true;     // 끝 — 틀은 이 자리에서 고정
    }, opts);
  };
})();
