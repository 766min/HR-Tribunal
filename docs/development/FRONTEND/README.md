# 프론트엔드 실습

심사 카드를 보고 승인·반려하는 웹 화면을 손으로 만들어요. FastAPI, Jinja2 템플릿, Tailwind CSS, HTMX, SSE를 한 단계씩 더해요.

[통합 학습 지도](../README.md)

**먼저 할 일** · [BACKEND 22단계](../BACKEND/22.md)까지 끝내세요. 화면은 백엔드가 만든 응용 서비스와 API를 불러서 쓰기만 해요. 화면 코드는 LangGraph나 저장소를 직접 import하지 않아요.

| 단계 | 주제 | 선행 장 |
| --- | --- | --- |
| [00단계](00.md) | Tailwind CSS 빌드와 정적 파일 제공하기 | [BACKEND 22단계](../BACKEND/22.md) |
| [01단계](01.md) | 지원서 목록 화면 만들기 | [FRONTEND 0단계](00.md) |
| [02단계](02.md) | 가상 지원서를 화면에서 접수하기 | [FRONTEND 1단계](01.md) |
| [03단계](03.md) | 심사 상세 화면 만들기 | [FRONTEND 2단계](02.md) |
| [04단계](04.md) | HTMX로 상태 패널만 새로 고치기 | [FRONTEND 3단계](03.md) |
| [05단계](05.md) | SSE로 심사 진행 이력 보여 주기 | [FRONTEND 4단계](04.md) |
| [06단계](06.md) | 승인·반려 폼 만들기 | [FRONTEND 5단계](05.md) |
| [07단계](07.md) | 반려한 카드 다시 검토하기 | [FRONTEND 6단계](06.md) |
| [08단계](08.md) | 지원자 데이터 삭제 버튼 만들기 | [FRONTEND 7단계](07.md) |
| [09단계](09.md) | 실험 및 운영 화면 만들기 | [FRONTEND 8단계](08.md) |
| [10단계](10.md) | 선택 기능: NiceGUI 대체 화면 붙이기 | [FRONTEND 9단계](09.md) |

## 화면 코드가 놓이는 곳

```text
src/frontend/
├── routes/      __init__.py  web.py  alternate.py
├── templates/   base.html  index.html  dossier.html  status.html  operations.html
└── static/      app.css  htmx.min.js  htmx.LICENSE  progress.js
tests/frontend/  test_web.py  test_operations.py
```

- `styles/input.css`와 `tools/tailwindcss.exe`는 CSS를 만드는 도구라서 프로젝트 루트에 둬요. 결과물 `app.css`만 `src/frontend/static/`에 들어가고, Docker 이미지에는 `src/`만 담겨요.
- `tests/integration/test_live_local.py`는 백엔드 장에서 만든 파일이에요. 프론트엔드가 맨 아래에 정적 파일·대체 화면 검사를 이어 붙여요.

## 화면이 부를 수 있는 것과 없는 것

화면(`src/frontend/`)은 백엔드의 **응용 서비스**를 통해서만 데이터를 읽고 써요. `uv run lint-imports`의 `Frontend imports application and common only` 규칙이 이 약속을 자동으로 검사해요.

| 부를 수 있어요 | 부를 수 없어요 |
| --- | --- |
| `src.backend.application`의 서비스와 `ports`(예: `Submission`) | `src.backend.domain`, `src.backend.workflow`(LangGraph) |
| `src.common`의 에러(`NotFound`, `InvalidInput` 등)와 설정 | `src.backend.adapters`의 저장소·API 어댑터, DB 드라이버(`psycopg`, `sqlite3`), `src.common.db` 직접 사용(DB는 서비스를 거쳐서만 읽고 써요) |
| 서비스 함수가 돌려준 값(사전)을 템플릿에 넘기기 | `src.mcp`의 외부 도구 연결, `src.bootstrap` 조립 코드 |

- 서비스와 설정은 화면이 직접 만들지 않고, `bootstrap.py`가 `web(service, ...)`처럼 함수로 넘겨줘요.
- 화면에서 잘못된 입력을 알릴 때는 `HTTPException` 대신 `common.errors`의 `NotFound`, `InvalidInput`을 던져요. 에러를 HTTP 번호로 바꾸는 일은 `bootstrap.py` 한 곳에서 해요.

## 백엔드와 만나는 지점

- 인증, 설정(`settings.py`), SSE 서버, API 보호는 백엔드 몫이에요. 프론트엔드는 `bootstrap.py`에 화면 연결(`Submission`, `PUBLIC_FIXTURE`, `demo`, `web` 등록, `/static`, 대체 화면)만 더해요.
- 정적 파일 테스트와 대체 화면 테스트는 `tests/integration/test_live_local.py`에 프론트엔드가 이어서 적어요. 이 파일의 시작 상태는 [BACKEND 22단계](../BACKEND/22.md) 마지막 모습이에요.
- 의존 규칙 파일 `pyproject.toml`은 이 모듈에서 고치지 않아요. 백엔드 장이 이미 `source_modules = ["src.frontend"]`로 화면을 검사하게 해 두었고, 프론트엔드는 `.gitignore`(0단계)만 고쳐요.

[통합 학습 지도](../README.md)
