# 녹화 테이프 (재생 장치 시험용)

여기 테이프는 **진짜 LLM 답이 아니다.** `live_books/mock_equiv.json`(mock 갈래가 낼 답을 실응답 꼴로)으로 실호출 경로를 돌려
`--tape-write`로 남긴 것이다. 쓰임은 하나 — **재생 장치 자체**가 맞게 도는지(같은 입력 → 같은 키 → 같은 결과) CI에서 지킨다.

- 꼴: `<시나리오>/<태그>/<녹화 키>.json` = `{tag, key, ids, res, chars}` · `ids`는 요청 속 노드 id(ULID) 순서 — 재생 때 같은 자리의 이번 id로 바꾼다.
- 녹화 키: 모델 이름을 뺀 요청 전체의 정규형 sha256 앞 16자(임시 경로 · ISO 시각 · ULID를 지운 뒤) — `llm_live.rec_key`.
- 검사: `python platform/tools/llm_live.py replaycheck` — 테이프마다 답 책 실행과 재생 실행의 상태 스냅샷이 같아야 하고, 재생에서 녹화에 없는 요청(replay-miss)이 0이어야 한다.
- 진짜 LLM 녹화는 회사 PC에서 `--answer record --config <llm.json> --tape <폴더>`로 만든다(마감보고 11 · 5단계). 그 테이프는 사내 정보를 담으므로 이 레포에 올리지 않는다.
- 임베딩: 답 책 테이프에는 `embed/` 폴더가 없다 — 재생은 해시 벡터로 대신하고 요청 기록에 `hash(테이프에 임베딩 없음)`으로 표시한다(replaycheck 줄의 「임베딩 해시 대체」 수). `record`로 만든 테이프에는 `embed/`가 생기고, 그때 빠진 임베딩 요청은 대체하지 않고 멈춘다.
- 들어 있는 시나리오(태그): register_basic(generate) · register_interview(generate · interview) · register_rehearsal(extract · structure · outline · image_summary) · ingest_table(gate_judge · judge) · ingest_provisional(coord_tag · gate_judge · judge) · ingest_sheet_roles(sheet_role · structure · outline · extract) · ingest_interpret(deck · image_summary) · live_gate_say(gate_say) · live_reinforce(reinforce · structure · outline · sheet_role · extract) · live_alias_review(alias_review). `Q`는 사전 점검 왕복.
- `machine.json`: 만든 기계의 도구(PyMuPDF · soffice) · 모델 이름 · OS. 재생은 만든 기계에 없던 도구를 숨기고(캡처 갈림 방지) 모델 이름을 테이프 것으로 쓴다. 레포 테이프는 CI(PyMuPDF 없음)와 같도록 `--hide pymupdf`로 만든다.
- 13 회차 보완: 답 책에 outline · structure · interview · image_summary · sheet_role의 mock 같은 답을 넣어(`live_answers.py`) 그 줄이 든 테이프 4개를 다시 만들었다.
