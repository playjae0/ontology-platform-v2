# precards — 화면 없던 판단 자리 미리 카드(14 회차)

녹화 전에, mock에서 서지 않거나 화면 흐름이 없던 판단 자리를 **원본 실호출 경로(`--probe`)**로 세워 화면 카드로 보이게 하는 재료다.
실제 전송은 0건이다 — 게이트웨이 한 자리(`gateway._post`)만 가짜 응답기가 받고, 답은 아래 답 책이 준다.

| 파일 | 무엇 | 쓰는 흐름(`platform/backend/flows.py`) |
|---|---|---|
| `make_docs.py` | 레포 fixture에서 아래 docs/ 사본을 만든다(다시 만들 때만) | — |
| `docs/IPQC01_extra.xlsx` | IPQC01 + 열 Q 「비고」 + C32 「레이저 마킹」(골격에 없는 공정 이름) | `reg_variant_new` |
| `docs/IPQC01_2head.xlsx` | IPQC01 헤더 위에 묶음 줄 한 행(헤더 2행) | `reg_header` |
| `docs/MIX01_twin.xlsx` | MIX01 + 「사양」 시트 사본 「사양(2)」 | `ing_spread` |
| `make_messy.py` | IPQC01에서 「지저분한 헤더」 사본 셋을 만든다(15 회차, 흐름 지도 점검) | — |
| `docs/IPQC01_h35d8.xlsx` | 제목 · 빈 줄 뒤 헤더 3~5행(병합 묶음 줄 포함) · 6~7행 메모 · 데이터 8행부터 | `reg_h35` · `reg_h35_group` |
| `docs/IPQC01_title5h.xlsx` | 제목 4줄 뒤 헤더 5~6행 · 데이터 7행부터 | `reg_t5h` |
| `docs/IPQC01_blankhead.xlsx` | 헤더 한 칸이 비어 있는 사본(빈 헤더 열 처리 확인) | `reg_blankhead` |
| `books/messy_*.json` · `answers/ipqc_{h35_one,h35_group,t5h_one,blankhead}.*` | 위 사본의 생성 답(헤더를 한 줄로만 짚은 어댑터 — 격자·지시로 헤더 범위를 바로잡는 길을 보기 위함. 모두 가짜 답) | 같은 흐름 |
| `books/variant_orphans.json` | 생성 답 = 레포 참조 어댑터(「비고」를 읽지 않음) | `reg_variant_new` |
| `books/header_range.json` | 생성 답 = 헤더를 2행으로 잘못 짚은 어댑터(`answers/ipqc_2head.*`) | `reg_header` |
| `books/structure_spread.json` | 시트 구조 답 둘(기본 · 힌트 「개요 본문 1~2는 무시」 반영) | `ing_spread` |

**모든 답은 가짜다 — 녹화 뒤 진짜 답으로 재확인.** 카드 꼴 · 자리 순서 · 화면=CLI 동치(`path_compare`)를 보는 용도이고,
LLM이 실제로 이렇게 답한다는 근거가 아니다. 쪽 판독(`deck_read`)은 쪽 캡처(PyMuPDF)가 있어야 선다.
