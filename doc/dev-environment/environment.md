# 개발 환경 — theDataModeling-Address

이 문서는 현재 구성된 개발 환경의 스냅샷이다. 다른 AI 어시스턴트(예: 인터넷 Claude Sonnet 5 채팅)에게 전달해서, 이미 갖춰진 환경과 일치하는 순서로 이 프로젝트의 구현 프롬프트를 생성하도록 하기 위한 용도다. 환경이 실질적으로 바뀔 때마다 이 파일을 갱신한다.

최종 수정: 2026-07-28.

## 1. 호스트 / OS

- Ubuntu 24.04.4 LTS (noble), Linux
- 프로젝트 루트: `/home/cskang/ganzskang/theDataModeling-Address`
- 아직 git 저장소 아님(이 글 작성 시점 기준)

## 2. Python 환경

- 패키지/환경 관리자: **conda** (miniconda3)
- 환경 이름: **`dj5`** — `/home/cskang/miniconda3/envs/dj5`
- Python: **3.13.9**
- Django: **5.2.14**
- 프로젝트 명령은 항상 이 환경의 인터프리터로 실행한다. 예:
  ```
  /home/cskang/miniconda3/envs/dj5/bin/python3 manage.py <command>
  ```
  또는 먼저 `conda activate dj5`.
- **중요**: `dj5`는 여러 무관한 프로젝트에서 함께 쓰는 넓은 공용 conda 환경이다(torch, ultralytics, whisper 등 ML/CV/오디오 패키지도 함께 설치돼 있음). "Django + 흔한 Django 생태계 패키지가 이미 갖춰져 있다" 정도로만 취급하고, 이 프로젝트 전용의 최소 virtualenv라고 가정하지 말 것. 프롬프트는 깨끗하게 비어 있는 환경을 전제하지 말고, 설치된 패키지 전부가 이 프로젝트에서 쓰일 것이라고도 가정하지 말 것 — §5 참고.

## 3. Node / npm (Tailwind 빌드 단계에만 필요)

- **nvm**으로 설치: Node **v22.17.1**, npm **10.9.2**
- 경로: `/home/cskang/.nvm/versions/node/v22.17.1/bin`
- `manage.py tailwind ...` 명령을 실행할 때 `npm`이 `PATH`에 잡혀 있어야 한다(django-tailwind의 `NPM_BIN_PATH` 설정값이 `'npm'`이며 PATH에서 찾음).

## 4. 데이터베이스

- **sqlite3**, Django 기본값: 프로젝트 루트의 `db.sqlite3`(`BASE_DIR / 'db.sqlite3'`).
- 다른 DB 엔진 계획 없음 — 명시적 요청 없이는 Postgres/MySQL 등을 도입하지 않는다.

## 5. Django 프로젝트 구조(현재 상태)

```
theDataModeling-Address/
├── manage.py
├── db.sqlite3
├── theDataModeling_Address/       # 설정/config 패키지(프로젝트명은 사용자가 지정)
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── templates/                     # 프로젝트 레벨 템플릿 디렉터리 (TEMPLATES[0].DIRS)
│   ├── base.html                  # 표준 레이아웃, 프론트엔드 스택 전체를 로드
│   └── index.html                 # 임시 스모크 테스트용 홈페이지 — 실 앱이 생기면 교체
├── theme/                         # django-tailwind 앱(자동 생성)
│   ├── static/css/dist/styles.css # 컴파일된 Tailwind 결과물(staticfiles로 서빙)
│   └── static_src/                # Tailwind/PostCSS 소스 + npm 프로젝트(package.json, node_modules)
└── doc/                           # 프로젝트 전체 문서(§8 참고)
```

아직 다른 Django 앱은 없다 — 내장 `django.contrib.*` 앱과 아래 프론트엔드 스택 앱뿐이다. 앞으로 만들 기능 앱은 표준적인 `python manage.py startapp <name>`으로 만들고 `INSTALLED_APPS`에 정상적으로 등록한다(§7 참고 — 특이한 앱 구조 없음).

### `INSTALLED_APPS` (현재)
```python
'django.contrib.admin',
'django.contrib.auth',
'django.contrib.contenttypes',
'django.contrib.sessions',
'django.contrib.messages',
'django.contrib.staticfiles',
'django_htmx',
'django_browser_reload',
'tailwind',
'theme',
```

### `MIDDLEWARE` (현재)
표준 Django 미들웨어 스택에 아래를 끝에 추가:
```python
'django_htmx.middleware.HtmxMiddleware',
'django_browser_reload.middleware.BrowserReloadMiddleware',
```

### URL (현재, `theDataModeling_Address/urls.py`)
- `/admin/` — Django 관리자
- `/__reload__/` — django-browser-reload 엔드포인트(개발 전용, `DEBUG=True`일 때 미들웨어가 HTML 응답에 리로드 스크립트를 자동 삽입)
- `/` — 스모크 테스트용 홈페이지(`templates/index.html`, `TemplateView`) — **자리표시자(placeholder)**, 실 앱이 생기면 실제 뷰로 교체될 예정
- `/htmx-ping/` — htmx 연결이 동작하는지 증명하는 단순 텍스트 응답 뷰 — **자리표시자**, 실제 htmx 엔드포인트가 생기면 삭제해도 무방

## 6. 프론트엔드 스택

결정: **Django 템플릿 + htmx + Alpine.js + Tailwind CSS + ag-Grid + d3.js**. SPA 프레임워크 없음(React/Vue 안 씀) — 서버 렌더 템플릿을 htmx(부분 페이지 갱신)와 Alpine.js(가벼운 클라이언트 상호작용)로 보강.

| 구성요소 | 로드 방식 | 버전 고정 | 비고 |
|---|---|---|---|
| Django 템플릿 | 네이티브 | Django 5.2.14 | `templates/base.html`이 공용 레이아웃 |
| Tailwind CSS | `django-tailwind` 앱(`theme`), npm/PostCSS로 컴파일 | django-tailwind 4.2.0 | `TAILWIND_APP_NAME = 'theme'`; 개발: `manage.py tailwind start`(watch 모드); 빌드: `manage.py tailwind build` |
| htmx | CDN(`unpkg.com`) | `htmx.org@2`(메이저 버전 고정) | CSRF는 base.html의 `<body>`에 `hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'`로 처리 |
| Alpine.js | CDN(`cdn.jsdelivr.net`) | `alpinejs@3`(메이저 버전 고정) | `defer`로 로드 |
| ag-Grid | CDN(`cdn.jsdelivr.net`), Community 에디션 | `ag-grid-community@32`(**의도적으로 @33+ 아님**) | v33부터 ag-Grid의 새 JS Theming API가 기본값으로 강제되는데, gridOptions에 `theme: 'legacy'`를 설정하지 않으면 여기서 쓰는 레거시 CSS 테마 파일(`ag-grid.css` + `ag-theme-quartz.css`)과 충돌한다. v32는 이 문제가 없다. |
| d3.js | CDN(`cdn.jsdelivr.net`) | `d3@7`(메이저 버전 고정) | |
| django-htmx | pip 패키지 | 1.21.0 | `request.htmx` 헬퍼 + 미들웨어 추가 |
| django-browser-reload | pip 패키지 | 1.18.0 | DEBUG 모드에서 자동 라이브 리로드, 템플릿 태그 수동 삽입 불필요 |

`templates/base.html`은 페이지가 확장할 수 있도록 아래 블록을 제공한다:
- `{% block title %}`
- `{% block extra_head %}` — 추가 `<head>` 내용
- `{% block content %}` — 페이지 본문
- `{% block extra_scripts %}` — `</body>` 앞에 들어갈 추가 `<script>` 내용

htmx/Alpine/ag-Grid/d3는 향후 프롬프트가 명시적으로 벤더링/번들링을 요청하지 않는 한, npm/Tailwind 빌드 파이프라인에 편입시키지 말고 `base.html`에 CDN `<script>`/`<link>` 태그로 그대로 둔다.

## 7. 코딩/기술 표준

위에 명시적으로 정해지지 않은 것은 전부 **표준 Python 관례(PEP 8)와 표준 Django 관례**를 따른다 — 개인적으로 선호하는 대안을 들이지 않는다. 구체적으로:
- 앱/프로젝트 구조: 표준 `startapp` 구조, `INSTALLED_APPS`에 정상적으로 앱 등록 — `src/` 스타일 구조나 커스텀 앱 디스커버리 없음.
- 테스트: pytest가 아니라 Django 내장 `django.test`(unittest 스타일 `TestCase`)를 쓴다, 명시적으로 요청받지 않는 한(`dj5`에 `pytest-django`가 설치돼 있긴 하지만 기본 선택지는 아님).
- 설정: 요청받지 않는 한 Django `startproject`가 만드는 단일 `settings.py` 파일(BASE_DIR 패턴 등)을 그대로 유지하고 `settings/base.py` + 환경별 분리는 하지 않는다(`django-environ`/`django-split-settings`가 `dj5`에 설치돼 있지만 현재 쓰지 않음).
- Django가 이미 해결하는 문제라면 서드파티 패키지나 커스텀 솔루션보다 Django 자체 기능(auth, admin, forms, ORM/마이그레이션, staticfiles)을 우선한다.
- 데이터베이스는 sqlite3 유지(§4).

## 8. 문서 홈(`./doc`)

사람이 볼 문서와 구현 프롬프트 생성용 문서 전부가 `./doc` 아래 카테고리별로 정리돼 있다:

| 폴더 | 내용 |
|---|---|
| `doc/dev-environment/` | 이 파일; 환경/설정 노트 |
| `doc/design/` | 설계 문서 |
| `doc/prompts/` | 구현 프롬프트(이 문서가 만드는 데 도움을 주는 순차 프롬프트 포함) |
| `doc/data-model/` | 데이터 모델 |
| `doc/frontend-ui-ux/` | 프론트엔드 웹 디자인, 스타일, UI/UX 설계 문서 |
| `doc/test-cases/` | 테스트 케이스 |

## 9. 생태계 패키지 — 설치는 돼 있지만 현재 안 쓰는 것

`dj5` conda 환경에는 이 프로젝트에 아직 연결되지 않은 넓은 Django 생태계 패키지가 미리 설치돼 있다(§2의 단서 참고): `djangorestframework`, `django-allauth`, `wagtail`(+ wagtail 플러그인), `celery` / `django-celery-beat` / `django-celery-results`, `channels` / `channels_redis`, `django-filter`, `django-debug-toolbar`, `django-extensions`, `django-cors-headers`, `drf-spectacular`/`drf-yasg`, `django-storages`, `neomodel`/`django_neomodel`, `psycopg`/`mysqlclient`(DB 드라이버, 미사용 — §4 참고) 등. 향후 프롬프트가 쓰기로 결정하면 새로 `pip install`하지 않고도 바로 쓸 수 있지만, 명시적으로 채택되기 전까지는 어느 것도 사용 중이라고 가정하지 않는다.
