# 통합 학습 지도

VS Code에서 `HR-Tribunal` 루트 하나를 열고, 아래 표의 순서대로 같은 프로젝트에 코드를 작성해요. 각 모듈의 단계 번호는 0부터 시작해요.

[프로젝트 설계서](../../PLAN.md) · [백엔드 목차](BACKEND/README.md) · [MCP 목차](MCP/README.md)

## 모듈이 이어지는 순서

```mermaid
flowchart TD
    A["백엔드 00~08 · 초기화부터 접수 API까지"] --> B["MCP 00~01 · Drive와 연봉"]
    B --> C["백엔드 09~12 · 서버, SSE, 승인"]
    C --> D["MCP 02 · Notion 호출"]
    D --> E["백엔드 13~22 · 발행 복구, 재심사, 실험, Docker"]
    E --> F["프론트엔드 실습"]
```

| 순서 | 모듈·단계 | 학습 주제 | 선행 장 |
| --- | --- | --- | --- |
| 1 | [BACKEND 00단계](BACKEND/00.md) | 프로젝트 초기화 | 프로젝트 루트 |
| 2 | [BACKEND 01단계](BACKEND/01.md) | 근거와 점수의 규칙 | [BACKEND 00단계](BACKEND/00.md) |
| 3 | [BACKEND 02단계](BACKEND/02.md) | 고정 평가기로 첫 심사 실행하기 | [BACKEND 01단계](BACKEND/01.md) |
| 4 | [BACKEND 03단계](BACKEND/03.md) | 문서에서 인용 근거 추출하기 | [BACKEND 02단계](BACKEND/02.md) |
| 5 | [BACKEND 04단계](BACKEND/04.md) | 개인정보 가림과 직무별 평가 기준 | [BACKEND 03단계](BACKEND/03.md) |
| 6 | [BACKEND 05단계](BACKEND/05.md) | 독립 평가와 이견 조정 | [BACKEND 04단계](BACKEND/04.md) |
| 7 | [BACKEND 06단계](BACKEND/06.md) | 카드 저장소와 데이터베이스 준비 | [BACKEND 05단계](BACKEND/05.md) |
| 8 | [BACKEND 07단계](BACKEND/07.md) | 접수와 심사 작업 대기열 연결하기 | [BACKEND 06단계](BACKEND/06.md) |
| 9 | [BACKEND 08단계](BACKEND/08.md) | FastAPI 접수와 카드 조회 | [BACKEND 07단계](BACKEND/07.md) |
| 10 | [MCP 00단계](MCP/00.md) | Drive MCP에서 PDF 근거 가져오기 | [BACKEND 08단계](BACKEND/08.md) |
| 11 | [MCP 01단계](MCP/01.md) | 연봉 MCP 서버와 두 가지 응답 만들기 | [MCP 00단계](MCP/00.md) |
| 12 | [BACKEND 09단계](BACKEND/09.md) | 실제 모델 요청과 Langfuse 추적 경계 | [MCP 01단계](MCP/01.md) |
| 13 | [BACKEND 10단계](BACKEND/10.md) | API 서버와 심사 워커 시작하기 | [BACKEND 09단계](BACKEND/09.md) |
| 14 | [BACKEND 11단계](BACKEND/11.md) | 심사 진행 상황을 SSE로 보내기 | [BACKEND 10단계](BACKEND/10.md) |
| 15 | [BACKEND 12단계](BACKEND/12.md) | 사람 승인과 반려 기록하기 | [BACKEND 11단계](BACKEND/11.md) |
| 16 | [MCP 02단계](MCP/02.md) | Notion 초안 생성과 발행 키 조회 | [BACKEND 12단계](BACKEND/12.md) |
| 17 | [BACKEND 13단계](BACKEND/13.md) | 발행 대기열의 중단 복구 | [MCP 02단계](MCP/02.md) |
| 18 | [BACKEND 14단계](BACKEND/14.md) | Notion 발행 워커와 재확인 API 연결하기 | [BACKEND 13단계](BACKEND/13.md) |
| 19 | [BACKEND 15단계](BACKEND/15.md) | 평가셋과 프롬프트 승격 검사 | [BACKEND 14단계](BACKEND/14.md) |
| 20 | [BACKEND 16단계](BACKEND/16.md) | 독립 재검토와 토론 전략 비교 | [BACKEND 15단계](BACKEND/15.md) |
| 21 | [BACKEND 17단계](BACKEND/17.md) | 저장된 근거로 루브릭 v2 다시 심사하기 | [BACKEND 16단계](BACKEND/16.md) |
| 22 | [BACKEND 18단계](BACKEND/18.md) | 재심사 API와 PostgreSQL 재시작 검증 | [BACKEND 17단계](BACKEND/17.md) |
| 23 | [BACKEND 19단계](BACKEND/19.md) | 긴 포트폴리오에서 근거 찾기 | [BACKEND 18단계](BACKEND/18.md) |
| 24 | [BACKEND 20단계](BACKEND/20.md) | 사람 검토로 넘기는 기준 비교 | [BACKEND 19단계](BACKEND/19.md) |
| 25 | [BACKEND 21단계](BACKEND/21.md) | 운영 화면에 전달할 실험 결과 만들기 | [BACKEND 20단계](BACKEND/20.md) |
| 26 | [BACKEND 22단계](BACKEND/22.md) | Docker 실행과 계층 규칙 확인하기 | [BACKEND 21단계](BACKEND/21.md) |
| 27 | [FRONTEND](FRONTEND/README.md) | 화면 목록·상세, HTMX·SSE, 승인 폼, 운영 화면, NiceGUI 대체 화면 | [BACKEND 22단계](BACKEND/22.md) |

## 모듈 구조

코드는 `src/` 아래 세 모듈과 공용 코드로 나뉘어요. 각 모듈 안은 다시 계층으로 나뉘고, 테스트는 루트의 `tests/`에 같은 모양으로 둬요.

```mermaid
flowchart TB
    subgraph src["src/"]
        common["common · 설정, 공용 오류, DB 연결"]
        subgraph backend["backend"]
            inbound["adapters/inbound · API, 인증, 워커"]
            outbound["adapters/outbound · 저장소, 모델 호출"]
            workflow["workflow · LangGraph"]
            application["application · 유스케이스, ports"]
            domain["domain · 심사 규칙"]
        end
        frontend["frontend · routes, templates, static"]
        subgraph mcp["mcp"]
            servers["servers · 연봉 서버"]
            clients["clients · Drive, 연봉, Notion 호출"]
        end
        bootstrap["bootstrap.py · 세 모듈 조립"]
    end
```

- **common** · 설정(`settings.py`), 공용 오류(`errors.py`), DB 연결(`db.py`)을 한 번만 정의해요. 백엔드·화면·MCP가 같은 오류와 같은 연결 방식을 써요.
- **backend** · 심사 규칙, 유스케이스, LangGraph 실행, JSON API와 저장소를 맡아요.
- **frontend** · 화면 라우트와 템플릿, 정적 파일을 맡아요. [프론트엔드 실습](FRONTEND/README.md)에서 채워요.
- **mcp** · 연봉 MCP 서버와 Drive·연봉·Notion MCP 호출을 맡아요.
- **bootstrap.py** · 세 모듈의 구현을 포트에 연결하고, 공용 오류를 HTTP 응답으로 바꾸는 유일한 곳이에요.

## 모듈 간 의존 규칙

화살표는 "import해도 된다"는 방향이에요. 화살표가 없는 방향의 import는 `uv run lint-imports`가 실패로 알려 줘요.

```mermaid
flowchart LR
    frontend["frontend"] --> application["backend.application"]
    frontend --> common["common"]
    mcp["mcp"] --> ports["backend.application.ports"]
    mcp --> common
    adapters["backend.adapters"] --> application
    workflow["backend.workflow"] --> application
    application --> domain["backend.domain"]
    adapters --> common
    application --> common
    domain -. "errors만" .-> common
    bootstrap["bootstrap.py"] -.-> frontend
    bootstrap -.-> adapters
    bootstrap -.-> workflow
    bootstrap -.-> mcp
```

| 계약 이름 | 검사하는 규칙 |
| --- | --- |
| Backend flows inward | 백엔드는 adapters·workflow → application → domain 방향으로만 import |
| Domain uses only shared errors from common | domain은 `common` 중 `common.errors`만 import |
| Backend core has no framework or integration dependencies | domain·application은 FastAPI, Jinja2, LangGraph, Langfuse, Pydantic, psycopg, MCP를 import하지 않음 |
| Frontend imports application and common only | 화면은 domain·workflow·adapters·MCP·DB 드라이버·조립 코드를 import하지 않음 |
| MCP imports shared code and backend ports only | MCP는 백엔드 중 `application.ports`만 import |
| Common does not import feature modules | common은 backend·frontend·mcp·조립 코드를 import하지 않음 |
| Backend cannot import UI, MCP or app assembly | 백엔드는 화면·MCP·조립 코드를 import하지 않음 |

## 최종 폴더 트리

백엔드·MCP 마지막 장([BACKEND 22단계](BACKEND/22.md))까지 마친 상태에 프론트엔드 실습 결과(`src/frontend/`, `tests/frontend/`)를 더한 모습이에요.

```text
HR-Tribunal/
├── pyproject.toml  uv.lock  Dockerfile  compose.yaml  .dockerignore  .gitignore
├── styles/  input.css         # Tailwind 입력 (프론트엔드 0단계)
├── tools/   tailwindcss.exe   # 내려받은 도구, Git 제외
├── src/
│   ├── __init__.py  __main__.py  bootstrap.py
│   ├── common/          __init__.py  settings.py  errors.py  db.py
│   ├── backend/
│   │   ├── domain/      __init__.py  models.py  assessment.py  reconciliation.py  decisions.py
│   │   ├── application/ __init__.py  ports.py  service.py  intake.py  experiments.py  promotion.py
│   │   ├── workflow/    __init__.py  graph.py  workflow.py
│   │   └── adapters/
│   │       ├── inbound/   __init__.py  api.py  auth.py  worker.py  prompt_gate.py  run_experiments.py
│   │       └── outbound/  __init__.py  store.py  llm.py  fixed_model.py  demo_publisher.py
│   ├── frontend/
│   │   ├── routes/      __init__.py  web.py  alternate.py
│   │   ├── templates/   base.html  index.html  dossier.html  status.html  operations.html
│   │   └── static/      app.css  htmx.min.js  htmx.LICENSE  progress.js
│   └── mcp/
│       ├── servers/     __init__.py  salary.py
│       └── clients/     __init__.py  transport.py  drive.py  salary.py  notion.py
└── tests/
    ├── conftest.py  live_server.py
    ├── common/          test_settings.py
    ├── backend/
    │   ├── domain/      test_domain.py  test_rubric_privacy.py  test_reconciliation.py
    │   ├── application/ test_evidence.py  test_intake.py  test_service.py  test_experiments.py
    │   │                test_debate_experiment.py  test_long_portfolio.py  test_handoff_threshold.py
    │   ├── workflow/    test_graph.py  test_first_screening.py  test_checkpoint_fork.py
    │   └── adapters/    test_store.py  test_llm.py  test_review_api.py  test_publication_recovery.py
    ├── frontend/        test_web.py  test_operations.py
    ├── mcp/             test_mcp.py  test_salary.py  test_notion.py
    └── integration/     test_live_local.py
```

`styles/input.css`와 `tools/`는 CSS를 만드는 도구라서 루트에 두고, 만들어진 `app.css`만 `src/frontend/static/`에 들어가요.

## 세 모듈이 만나는 지점

백엔드가 심사 상태와 승인을 관리하고, MCP가 외부 도구를 호출해요. 프론트엔드는 같은 심사 서비스를 호출해 HTML을 렌더링하고 백엔드 SSE를 구독해요. Notion 초안 중복 방지와 발행 재시도는 백엔드에서, 초안 생성·발행 키 조회는 MCP 어댑터에서 작성해요.

프론트엔드를 시작할 때는 [백엔드 마지막 장](BACKEND/22.md)의 `src/bootstrap.py`, `src/common/settings.py`, `tests/integration/test_live_local.py` 전체본을 기준으로 대조하세요. 인증은 API에도 적용되고 SSE 서버 테스트는 백엔드에서 작성해요. 브라우저 정적 자원과 대체 화면 테스트는 프론트엔드에서 이어 붙여요.

## 실습 검증 범위

단계별 기대 결과는 로컬 가상 데이터와 테스트 더블로 확인해요. PostgreSQL 재시작은 로컬 테스트 DB를 사용해요. 실제 Drive·Notion·OpenAI·Langfuse 계정은 별도 확인이 필요해요.

## 백엔드·MCP·프론트엔드 단계별 재현 결과

| 단계 | 관찰한 결과 |
| --- | --- |
| [BACKEND 00단계](BACKEND/00.md) | uv sync 완료 · Python 3.13 / src: OK · 8 kept, 0 broken |
| [BACKEND 01단계](BACKEND/01.md) | all passed · 8 kept, 0 broken |
| [BACKEND 02단계](BACKEND/02.md) | all passed · 8 kept, 0 broken |
| [BACKEND 03단계](BACKEND/03.md) | all passed · 8 kept, 0 broken |
| [BACKEND 04단계](BACKEND/04.md) | all passed · 8 kept, 0 broken |
| [BACKEND 05단계](BACKEND/05.md) | all passed · 8 kept, 0 broken |
| [BACKEND 06단계](BACKEND/06.md) | all passed · 8 kept, 0 broken |
| [BACKEND 07단계](BACKEND/07.md) | all passed · 8 kept, 0 broken |
| [BACKEND 08단계](BACKEND/08.md) | all passed · API input: OK · 8 kept, 0 broken |
| [MCP 00단계](MCP/00.md) | all passed · 8 kept, 0 broken |
| [MCP 01단계](MCP/01.md) | all passed · 8 kept, 0 broken |
| [BACKEND 09단계](BACKEND/09.md) | all passed · 8 kept, 0 broken |
| [BACKEND 10단계](BACKEND/10.md) | all passed · 8 kept, 0 broken · 로컬 API: /healthz ok, 접수 202, 승인 대기 |
| [BACKEND 11단계](BACKEND/11.md) | all passed · 8 kept, 0 broken |
| [BACKEND 12단계](BACKEND/12.md) | all passed · 8 kept, 0 broken |
| [MCP 02단계](MCP/02.md) | all passed · 8 kept, 0 broken |
| [BACKEND 13단계](BACKEND/13.md) | all passed · 8 kept, 0 broken |
| [BACKEND 14단계](BACKEND/14.md) | all passed · 8 kept, 0 broken · 로컬 API: /healthz ok, 접수 202, 승인 대기 → 모의 발행 published |
| [BACKEND 15단계](BACKEND/15.md) | all passed · 8 kept, 0 broken |
| [BACKEND 16단계](BACKEND/16.md) | all passed · rule_merge / independent_recheck / peer_debate 호출 2 / 4 / 4 · 8 kept, 0 broken |
| [BACKEND 17단계](BACKEND/17.md) | all passed · 8 kept, 0 broken |
| [BACKEND 18단계](BACKEND/18.md) | all passed, 1 skipped · postgres 마커 테스트만 passed · 8 kept, 0 broken |
| [BACKEND 19단계](BACKEND/19.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [BACKEND 20단계](BACKEND/20.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [BACKEND 21단계](BACKEND/21.md) | all passed, 1 skipped · debate / portfolio / handoff 출력 · 8 kept, 0 broken · 로컬 API: /healthz ok, 접수 202, 승인 대기 → 모의 발행 published · 앱 실험 보고서 3종 |
| [BACKEND 22단계](BACKEND/22.md) | all passed, 1 skipped · 8 kept, 0 broken · Compose 설정 검사 종료 코드 0 · 로컬 API: /healthz ok, 접수 202, 승인 대기 → 모의 발행 published · 앱 실험 보고서 3종 · PostgreSQL 포함 전체: all passed |
| [FRONTEND 00단계](FRONTEND/00.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 01단계](FRONTEND/01.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 02단계](FRONTEND/02.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 03단계](FRONTEND/03.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 04단계](FRONTEND/04.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 05단계](FRONTEND/05.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 06단계](FRONTEND/06.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 07단계](FRONTEND/07.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 08단계](FRONTEND/08.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 09단계](FRONTEND/09.md) | all passed, 1 skipped · 8 kept, 0 broken |
| [FRONTEND 10단계](FRONTEND/10.md) | all passed, 1 skipped · 8 kept, 0 broken |
