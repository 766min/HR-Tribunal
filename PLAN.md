# HR-Tribunal 구현 계획

HR-Tribunal은 채용 서류 심사에서 평가 근거를 추적하고, 기술·HR 담당자의 서로 다른 판단을 검토할 수 있게 하는 프로젝트입니다. 지원서의 인용문과 페이지를 평가에 연결하고, 이견과 면접 질문 초안을 한 카드에 모읍니다. 검토자가 카드의 근거를 확인하고 승인하면 Notion 초안이 발행 대기열에 등록됩니다.

## 목표와 범위

| 문제 | 구현할 기능 | 확인할 결과 |
| --- | --- | --- |
| 점수만으로는 판단 근거를 알기 어렵다 | 텍스트 또는 Drive PDF에서 업무 근거를 추출하고 인용과 페이지를 평가 항목에 연결 | 평가가 존재하지 않는 인용을 가리키면 거절 |
| 한 번의 평가로는 서로 다른 해석을 확인하기 어렵다 | 직무별 기준에 따라 기술·HR 평가를 독립 실행하고 차이가 큰 항목을 다시 검토 | 첫 평가의 독립성과 검토 횟수, 수정 사유 기록 확인 |
| 승인과 발행 사이에 장애가 나면 결과가 모호하다 | 심사자별 승인과 DB 발행 대기열, 발행 키 조회, 사람 확인 상태 | 미승인 카드가 발행되지 않고, 응답 유실 뒤 중복 생성이 방지됨 |
| 프롬프트나 루브릭 변경의 영향이 눈에 잘 보이지 않는다 | 평가셋·승격 검사, 토론 전략 비교, 보존 근거를 사용한 v2 재평가 | 원본을 보존하며 비교하고, 평가에 실패한 프롬프트 버전은 승격 차단 |

실제 채용 결정은 담당자가 내립니다. 시스템의 결과는 면접 초안 권고 또는 사람 검토 권고입니다. 연봉 MCP의 범위는 참고 정보이며 심사 점수를 바꾸지 않습니다.

## 지원서 한 건의 처리 흐름

```mermaid
flowchart LR
    input["가상 지원서 텍스트 또는 Drive PDF"] --> evidence["인용 추출과 개인정보 가림"]
    evidence --> tech["기술 평가"]
    evidence --> hr["HR 평가"]
    tech --> compare["이견 확인"]
    hr --> compare
    compare -->|추가 검토 필요| debate["최대 두 차례 교차 검토"]
    debate --> compare
    compare -->|카드 작성| card["근거·권고·면접 질문"]
    card --> reviewer{"담당자 결정"}
    reviewer -->|승인| queue["발행 대기열"]
    reviewer -->|반려| rejected["결정 기록과 재검토 가능"]
    queue --> worker["발행 워커"]
    worker --> notion["Notion 초안"]
```

- 문서 내용은 입력 데이터로 취급합니다. 알려진 지시문 패턴과 개인정보 줄을 걸러내고, 모델 결과를 근거 목록과 다시 대조합니다. 예시 규칙으로 모든 개인정보를 가릴 수는 없으므로 외부 처리 전에 담당자의 가림 확인을 받습니다.
- 직무별 평가 항목을 적용합니다. 기술과 HR은 최초 평가 때 상대 결과를 읽지 않습니다. 같은 항목의 점수 차이가 2점 이상일 때 이견으로 보고, 확인된 인용과 변경 사유가 있는 수정만 채택합니다.
- 근거가 부족하거나 토론 후에도 이견이 남으면 사람 검토로 보냅니다. 반려한 카드는 새 버전으로 다시 열 수 있습니다. 카드를 승인한 사람과 사유는 해당 버전에 기록됩니다.

## 모듈 구조와 계층

VS Code에서 여는 프로젝트 루트는 `HR-Tribunal`이다. 코드는 `src/` 아래 세 모듈(`backend`, `frontend`, `mcp`)과 공용 코드 `common`으로 나누고, 각 모듈 안을 다시 계층으로 나눈다. 테스트는 `src/`와 나란히 있는 `tests/`에 같은 모듈 구조로 둔다.

```text
HR-Tribunal/
├── PLAN.md
├── DOCS/DEVELOPMENT/
│   ├── README.md               # 통합 학습 순서
│   ├── BACKEND/
│   ├── FRONTEND/
│   └── MCP/
├── src/
│   ├── common/                 # 세 모듈이 함께 쓰는 코드 (다른 모듈을 import하지 않음)
│   │   ├── settings.py         # 환경변수와 검토자 설정
│   │   ├── errors.py           # 호출자에 전달하는 공용 오류
│   │   └── db.py               # SQLite·PostgreSQL 연결 생성
│   ├── backend/
│   │   ├── domain/             # 모델과 심사 규칙 (프레임워크 import 없음)
│   │   │   ├── models.py       # 근거와 평가 데이터
│   │   │   ├── assessment.py   # 직무 기준, 점수·근거 검증, 면접 질문
│   │   │   ├── reconciliation.py  # 이견과 평가 조정
│   │   │   └── decisions.py    # 카드 상태와 사람 판단 기준
│   │   ├── application/        # 접수·심사·승인·발행·실험 유스케이스
│   │   │   └── ports.py        # 계층과 모듈 사이의 호출 계약
│   │   ├── workflow/           # LangGraph로 실행 순서와 분기 연결
│   │   └── adapters/
│   │       ├── inbound/        # JSON API, 인증, 워커, 실험·승격 명령
│   │       └── outbound/       # 저장소, 모델 호출, 고정 평가기, 모의 발행
│   ├── frontend/               # 화면 (routes, templates, static)
│   ├── mcp/
│   │   ├── servers/            # 연봉 MCP 서버
│   │   └── clients/            # Drive·연봉·Notion MCP 호출
│   ├── bootstrap.py            # 세 모듈을 조립해 앱 생성
│   └── __main__.py             # 앱 실행 진입점
└── tests/
    ├── conftest.py
    ├── common/  backend/  frontend/  mcp/
    └── integration/            # 로컬 HTTP·SSE로 앱 전체를 띄우는 테스트
```

실습은 [통합 학습 지도](DOCS/DEVELOPMENT/README.md)에서 시작한다. 백엔드·MCP 단계를 순서대로 진행한 뒤 프론트엔드를 연결한다.

도메인 계층은 무엇을 유효한 평가로 인정할지, 언제 사람의 판단이 필요한지 정한다. 설정·오류·DB 연결은 `common/`에 한 번만 정의해 백엔드, 화면, MCP가 같은 규칙을 쓴다. 앱 진입점이 설정을 읽어 구현을 연결하므로 심사 규칙은 다른 환경에서도 같은 조건으로 적용된다.

| 모듈·계층 | 코드 위치 | 책임 |
| --- | --- | --- |
| 공용 | `src/common/` | 설정, 공용 오류, DB 연결 생성 |
| 도메인 | `src/backend/domain/` | 근거·점수 검증, 이견, 사람 검토, 승인 규칙 |
| 애플리케이션 | `src/backend/application/` | 접수·심사·승인·발행·실험 유스케이스, 호출 계약(`ports.py`) |
| 워크플로 | `src/backend/workflow/` | LangGraph 노드 실행, 상태 전이, 체크포인트 |
| 백엔드 인바운드 | `src/backend/adapters/inbound/` | FastAPI JSON API, 인증, 심사·발행 워커, 실험·승격 명령 |
| 백엔드 아웃바운드 | `src/backend/adapters/outbound/` | 카드 저장소, 모델·Langfuse, 고정 평가기, 모의 발행 |
| 프론트엔드 | `src/frontend/` | Jinja2·Tailwind·HTMX 화면, SSE 구독, NiceGUI 대체 화면 |
| MCP 서버 | `src/mcp/servers/` | 연봉 MCP 서버 (JSON·SSE 응답) |
| MCP 클라이언트 | `src/mcp/clients/` | Drive·연봉·Notion MCP 호출 |
| 조립 | `src/bootstrap.py` | 실제 구현을 포트에 연결하고 오류를 HTTP 응답으로 변환 |

```mermaid
flowchart LR
    subgraph backend["backend"]
        adapters["adapters · inbound/outbound"] --> application["application · ports"]
        workflow["workflow"] --> application
        application --> domain["domain"]
    end
    frontend["frontend"] --> application
    mcp["mcp · servers/clients"] --> ports["application.ports"]
    adapters --> common["common"]
    frontend --> common
    mcp --> common
    domain -.->|errors만| common
    bootstrap["조립 · bootstrap.py"] -.-> backend
    bootstrap -.-> frontend
    bootstrap -.-> mcp
```

화살표는 코드 의존 방향입니다. `common`은 다른 모듈을 import하지 않고, 화면은 서비스만 호출하며, MCP는 백엔드 내부(서비스, 저장소, 워크플로)를 모릅니다. 앱 시작 지점인 `bootstrap.py`에서 세 모듈의 구현을 포트에 연결합니다. 같은 심사 서비스에 Jinja2와 NiceGUI를 붙일 수 있고, 외부 호출을 가짜로 바꿔도 핵심 흐름을 검사할 수 있습니다. `import-linter` 계약 8개로 이 의존 규칙을 자동 검사합니다.

### 상태와 인터페이스

| 구간 | 주고받는 값 |
| --- | --- |
| 접수 | 입력 출처, 직무, 페이지 텍스트 또는 Drive ID. 접수 API는 202와 카드 ID를 돌려줍니다. |
| 심사 | 원본 페이지의 인용, 기술·HR 평가, 각 라운드의 이견과 사유, 검토 권고, 면접 질문을 카드에 저장합니다. |
| 승인 | 검토자, 카드 버전, 승인 여부와 사유를 기록합니다. 이미 결정된 버전에서 다른 결정이 들어오면 충돌로 응답합니다. |
| 발행 | 카드의 버전별 발행 키, 시도 횟수, 처리 상태와 발행 결과를 남깁니다. |
| 조회 | 카드 ID로 상세를 읽습니다. SSE는 마지막 이벤트 번호 이후의 진행을 보내고 최종 상태에서 연결을 끝냅니다. |

## 설계 결정과 장애 대응

| 상황 | 처리 방식과 이유 |
| --- | --- |
| 접수가 반복되거나 처리 중 앱이 중단됨 | 같은 접수 키를 한 건으로 묶습니다. DB에 작업을 저장하고, 맡은 시간이 끝날 때까지 완료되지 않은 작업은 다른 워커가 가져갈 수 있습니다. |
| Notion에 카드가 생긴 뒤 응답이 끊김 | 새 카드부터 만들면 중복될 수 있으므로 같은 발행 키로 조회합니다. 연결 자체가 성립하지 않은 경우는 다시 보내고, 결과를 끝까지 확인하지 못하면 담당자가 확인합니다. |
| 승인·발행 도중 DB 연결이 끊김 | 승인과 발행 대기열 등록을 하나의 DB 작업으로 저장해 승인만 남고 발행 작업이 빠지는 상황을 줄입니다. |
| 개인정보 노출 또는 불필요한 보관 | 추적 로그에서 지원서 인용을 제외하고, 보존 기간이 지난 카드의 근거·평가 및 관련 데이터를 정리합니다. 원문 인용은 현재 DB에 평문으로 저장되며, 이미 발행한 Notion 페이지는 별도 관리 대상입니다. |
| 루브릭과 프롬프트가 바뀜 | 원본 근거를 사용해 별도 v2 카드로 비교합니다. 평가셋을 통과한 지정 프롬프트 버전만 승격합니다. |
| 검토자가 두 화면에서 같은 결과를 봐야 함 | 두 화면이 같은 애플리케이션 포트를 호출하도록 연결합니다. 화면 교체 시 평가 규칙과 저장 데이터 경로를 공유합니다. |

### 실험

- 독립 평가 병합, 독립 재검토, 교차 토론을 비교해 근거 오류율, 오답으로 바뀐 항목, 호출 횟수와 사용량을 기록합니다.
- 정답 인용을 문서 앞·중간·끝에 넣어 전체 입력과 검색으로 줄인 입력을 비교합니다.
- 사람 검토 전환 기준을 고를 때 쓴 표본과 적용 후 확인할 표본을 나눠 자동 초안 비율과 오류율을 함께 봅니다. 가상 표본 결과는 실제 채용 성능으로 해석할 수 없습니다.

## 검증 범위

- 빈 작업 폴더에서 22단계의 코드와 변경을 재현했습니다. 모듈 구조(`common`·`backend`·`mcp`) 기준으로 백엔드·MCP 마지막 장에서 PostgreSQL을 포함한 자동 테스트와 의존 규칙 계약 8개가 통과했습니다. 로컬 HTTP 서버에서 가상 지원서 접수, 승인 대기, 승인, 모의 발행 경로를 확인했습니다.
- 실제 Drive 읽기, Notion 초안 생성, 외부 모델 호출, Langfuse 추적·승격은 테스트 계정 확인이 남아 있습니다. 가림 규칙과 가상 데이터 검사는 실제 지원자 데이터에 대한 검증을 대체하지 않습니다.
