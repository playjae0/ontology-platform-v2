# platform

실무자가 쓰는 화면과 그 서버다. 문서를 읽고 그래프를 만드는 일은 레포 루트의 엔진(`run.py`, `core`, `parser`, `cli`)이 한다.
화면 서버는 엔진을 자식 프로세스로 부르고, 엔진은 이 폴더를 모른다.

## 켜기

```
python platform/backend/service.py --project <레포 밖 폴더> --live <llm.json> [--port 8770] [--open]
```

`http://127.0.0.1:8770/prepare`를 연다. `--live`가 없으면 LLM을 쓰는 기능만 빠진다. 설치는 [`docs/20_반입_실행_안내.md`](docs/20_반입_실행_안내.md)를 본다.

## 파일

| 자리 | 하는 일 |
|---|---|
| `backend/service.py` | 주소와 요청을 받는 서버 |
| `backend/project.py`, `tree_edit.py`, `draft_text.py` | 준비 화면: 층 설정, 공통 설정, 공정 골격 |
| `backend/registering.py` | 양식 등록 화면: 초안, 되돌리기, 확정한 양식 |
| `backend/register_work.py` | 양식 등록의 일꾼(자식 프로세스). 엔진의 등록 기능을 쓴다 |
| `backend/register_variant.py` | 그 일꾼의 변형 모드. 이미 등록한 양식의 역할에 다른 양식의 열을 맞춘다 |
| `backend/ingesting.py` | 문서 인입 화면: 문서 목록, 정한 이름, 넣기, 되돌리기 |
| `backend/ingest_work.py` | 문서 인입의 일꾼(자식 프로세스). 엔진의 읽기와 넣기를 쓴다 |
| `backend/engine.py`, `map_dump.py` | 엔진 명령 부르기, 온톨로지 맵의 재료 |
| `backend/llm.py` | 화면이 LLM을 부르는 한 자리 |
| `backend/settings.py` | 화면 쪽에서 바꿀 수 있는 숫자 |
| `web/app/` | 화면 |
| `tools/precheck.py` | 설치 점검 |
| `tools/prepare_check.py`, `register_check.py`, `ingest_check.py` | 화면별 시험(LLM의 답은 가짜) |
| `docs/` | 가이드, 합격 기준, 변경 이력, 화면 설명 |

기능과 저장 자리의 지도는 [`docs/25_구조_지도.md`](docs/25_구조_지도.md), 파일마다의 설명은 [`docs/26_코드_폴더와_파일.md`](docs/26_코드_폴더와_파일.md), 프롬프트, 모델, 조건을 바꾸는 자리는 [`docs/24_어디서_무엇을_고치나.md`](docs/24_어디서_무엇을_고치나.md), 진행 상황은 [`STATUS.md`](STATUS.md)에 있다.
