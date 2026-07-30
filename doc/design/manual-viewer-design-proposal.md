# 매뉴얼 뷰어 설계안 — Phase A (설계)

`doc/design/erd-and-manual-viewer-reference.md`(2026-07-28, 참고자료)가 분석해 둔 참조 프로젝트(`/home/cskang/ganzsJava/theAddress`)의 "매뉴얼" 화면을 이 프로젝트에 실제로 구현한다. 이 프로젝트의 `doc/**/*.md`(24개 파일)를 브라우저에서 목차와 함께 읽고, Mermaid 다이어그램은 실제로 렌더링해서 보여주는 읽기 전용 화면이다. **기존 화면의 기능/데이터 로직은 건드리지 않는다.**

## 0. 참조 구현 재확인 (직접 소스 열람)

`erd-and-manual-viewer-reference.md`의 요약을 이번에 실제 소스로 다시 확인했다:

| 파일 | 확인한 내용 |
|---|---|
| `ManualController.java` | `GET /manual`(목록+뷰어), `GET /manual/{file}`(원문 text/plain, 목록에 없으면 404) 2개 엔드포인트만 |
| `ManualService.java` | `classpath:manual/*.md`를 스캔, 파일의 첫 `# ` 줄을 제목으로 파싱(없으면 파일명), README.md는 항상 맨 위 정렬 |
| `manual.html` | Toast UI Editor Viewer로 마크다운 렌더 → DOM에서 mermaid 코드블록 찾아 `mermaid.render()`로 SVG 치환 → SVG `viewBox` 기준 원본 크기 유지 → 클릭 시 확대 모달 → `.md` 상대링크 클릭 가로채 문서 전환 → 다크모드 연동 |

## 1. 이 프로젝트에 맞게 조정한 것 3가지 (근거 포함)

| # | 참조 | 이 프로젝트 | 근거 |
|---|---|---|---|
| 1 | 빌드 시 `docs/*.md`를 classpath로 복사 후 런타임엔 원본 안 읽음(jar 패키징 때문) | **런타임에 `doc/` 디렉터리를 직접 스캔** | `erd-and-manual-viewer-reference.md` §3이 이미 이렇게 결론 - jar 패키징이 없고 sqlite+로컬 실행이라 복사 스텝이 불필요한 중간 단계다 |
| 2 | Toast UI Editor(클라이언트 사이드 마크다운 파싱) | **Python-Markdown(`markdown` 3.7, dj5에 이미 설치돼 있음)으로 서버사이드 렌더 + htmx로 스왑** | `erd-and-manual-viewer-reference.md` §3이 이미 이 방향을 제안 - 이 프로젝트가 "서버 렌더 템플릿 + htmx" 철학을 일관되게 써 왔고(다른 화면 어디에도 클라이언트 마크다운 파서가 없음), 새 무거운 JS 라이브러리(에디터 겸용 뷰어)를 추가할 이유가 없다. Mermaid 코드블록 탐지/SVG 처리/확대모달/다크모드 로직은 프레임워크 무관이라 그대로 이식 가능(참조 문서가 이미 지적한 대로) |
| 3 | 단일 평평한 `docs/` 목록(파일명 알파벳 정렬) | **`doc/` 하위 폴더별로 그룹 지어 사이드바에 표시** | 이 프로젝트의 `doc/`는 처음부터 카테고리별 서브폴더로 조직해 왔다(`project-doc-convention` 메모리) - 지금 24개 파일이 5개 폴더에 흩어져 있어(데이터 모델 14개 포함 ERD 4개, 설계서 4개, 개발환경 1개, 프론트엔드 UI/UX 2개, 최상위 1개) 평평한 목록 하나로 보여주면 참조보다 오히려 찾기 어렵다. 폴더 안에서는 참조와 동일하게 README류(파일명이 `README.md`)를 맨 위로, 나머지는 파일명 알파벳순 |

### 그대로 유지하는 것

- **Mermaid 렌더링 파이프라인 전체**(코드블록 탐지 → SVG 렌더 → `viewBox` 기준 원본 크기 유지 → 확대 모달 → 다크모드 테마 연동): 참조의 순수 JS 로직을 그대로 포팅한다. Python-Markdown의 `fenced_code` 확장이 ```` ```mermaid ```` 펜스를 `<code class="language-mermaid">`로 출력하므로(직접 확인 필요 없이 Python-Markdown 표준 동작), 참조가 쓰던 "class/data-language 속성에 'mermaid' 부분 문자열 포함 여부" 판별 로직을 그대로 재사용할 수 있다.
- **접근 권한 없음**: 참조는 "로그인만 하면 관리자 메뉴와 무관하게 접근 가능"이라고 했지만, 이 프로젝트엔 로그인 시스템 자체가 없다(다른 모든 화면도 인증 없이 접근 가능). 다른 화면과 같은 수준(무인증 공개)으로 맞춘다 - 새 인증 요구사항을 만들지 않는다.
- **Mermaid는 CDN**: `environment.md` §6이 이미 "htmx/Alpine/ag-Grid/d3는 CDN, 벤더링하지 말 것(명시적 요청 전까지)"이라고 확정해 뒀다 - Mermaid도 같은 원칙 적용, 참조가 검증해 둔 메이저 버전(`11.16.0`)에 맞춰 `mermaid@11`(메이저 고정, 이 프로젝트의 기존 CDN 버전 고정 관례와 동일)으로 로드한다. Toast UI Editor는 아예 안 쓰므로(위 §1.2) 벤더/CDN 검토 대상에서 제외.
- **상대 링크 문서 전환**: 이 프로젝트의 실제 문서들이 이미 서로를 상대경로로 참조하고 있다는 것을 직접 확인했다(`03-physical-erd.md`가 `[02-logical-erd.md](02-logical-erd.md)`, `[region-design-proposal.md](../region-design-proposal.md)` 등 상위 폴더까지 넘나드는 링크를 이미 씀) - 이 기능은 실제로 바로 쓰이므로 반드시 구현한다.

## 2. 앱 위치 — 신규 앱 `manual` (모델 없음)

`dashboard`와 같은 판단 기준(읽기 전용 보고 계층, 특정 도메인 앱 소속이 아님)을 적용하되, `dashboard`보다 한 단계 더 독립적이다 — `dashboard`는 `address`/`source_data`의 DB 모델을 내려다보지만, `manual`은 어떤 앱의 모델도 참조하지 않고 파일시스템(`doc/`)만 읽는다. 자체 모델·마이그레이션 없음(`dashboard`와 동일 패턴, `makemigrations manual` → "No changes detected" 확인 예정).

## 3. 문서 스캔·식별 — 경로 순회 공격 방지가 핵심

### 3.1 파일 ID = `doc/` 기준 상대경로

각 문서는 `doc/` 루트 기준 상대경로 문자열을 ID로 쓴다(예: `data-model/erd/README.md`, `design/dashboard-design-proposal.md`, `biz-concept-gpt.md`). URL은 `<path:file>` 컨버터(슬래시 허용)를 쓴다.

### 3.2 허용목록(allowlist) 방식 — URL 파라미터로 파일을 직접 열지 않는다

서버 시작 시(또는 매 요청 시, 캐싱 없이 — §7에서 이유 설명) `doc/**/*.md`를 전수 스캔해 **알고 있는 파일 집합**을 만든다. `GET /manual/<file>/` 요청이 오면:
1. 요청받은 `file` 문자열이 스캔 결과의 허용목록에 **정확히 문자열 일치**하는지만 확인한다.
2. 일치하지 않으면(목록에 없는 임의 경로 - `../../settings.py`, 절대경로 등 전부 포함) 404.
3. 일치하면, 그 문자열을 다시 파일 시스템 경로로 조합하는 게 아니라 **스캔 시점에 이미 만들어 둔 (파일ID → 실제 Path 객체) 매핑 딕셔너리**에서 실제 경로를 꺼내 연다 — 요청 문자열을 직접 경로 조합에 쓰지 않는다는 게 핵심(참조의 `known = listDocuments().stream().anyMatch(...)` 검증과 동일한 원리).

### 3.3 제목 추출 · 정렬

- 제목 = 파일의 첫 `# ` 줄(파싱 실패 시 파일명 그대로) — 24개 파일 전부 첫 줄이 `# ...`인 것을 직접 확인했다(예외 없음, 하지만 방어 코드는 유지).
- 그룹 = `doc/` 바로 아래 첫 번째 디렉터리명(`data-model`, `design`, `dev-environment`, `frontend-ui-ux`) — 하위 디렉터리(`data-model/erd/`)는 같은 그룹에 그대로 포함(3단 중첩 사이드바를 만들 만큼 파일이 많지 않다고 판단). `doc/` 바로 아래에 있는 파일(현재 `biz-concept-gpt.md` 하나)은 그룹 없이 최상단에 별도로 둔다.
- 그룹 표시 이름은 하드코딩 매핑(`data-model`→"데이터 모델", `design`→"설계서", `dev-environment`→"개발환경", `frontend-ui-ux`→"프론트엔드 UI/UX") — `project-doc-convention` 메모리의 카테고리 이름과 맞춘다. 매핑에 없는 새 폴더가 생기면 폴더명 그대로 표시(방어적 기본값, 에러 내지 않음).
- 그룹 내 정렬: `README.md`(대소문자 무관) 먼저, 나머지는 파일명 알파벳순 — 참조와 동일한 규칙.

## 4. 마크다운 렌더링 — Python-Markdown + 커스텀 링크 재작성

### 4.1 확장 구성

`markdown.markdown(text, extensions=['extra', 'sane_lists'])` — `extra`가 `fenced_code`+`tables`(+`footnotes`/`attr_list` 등)를 한 번에 번들한다. 이 프로젝트 문서들이 표를 광범위하게 쓰고 있어(전 설계 문서가 표 기반) `tables` 필수, Mermaid 포함 코드블록에 `fenced_code` 필수.

### 4.2 상대 `.md` 링크 재작성 — 커스텀 Treeprocessor

정규식으로 렌더링된 HTML 문자열을 다시 파싱하는 대신, Python-Markdown의 공식 확장 메커니즘(`Treeprocessor`)으로 **파싱된 엘리먼트 트리 단계에서** `<a>` 태그를 직접 고친다(문자열 정규식보다 견고함):

1. `href`가 `://`를 포함하지 않고 `.md`로 끝나는 모든 `<a>`를 찾는다.
2. 현재 렌더링 중인 문서의 디렉터리를 기준으로 그 상대경로를 실제 `doc/` 기준 상대경로로 resolve한다(`posixpath.normpath`로 `../` 처리).
3. resolve된 경로가 §3의 허용목록에 있으면, `href="#"`로 바꾸고 `hx-get="/manual/<resolve된 경로>/"`, `hx-target="#manual-viewer"`, `hx-swap="innerHTML"`, `hx-push-url="?doc=<resolve된 경로>"` 속성을 추가한다 — **htmx만으로 문서 전환이 되므로 참조가 썼던 별도의 클릭 가로채기 JS(`addEventListener` + `preventDefault` + `fetch`)가 필요 없다.**
4. 허용목록에 없으면(오탈자, 아직 안 만든 문서 링크 등) 손대지 않고 그대로 둔다 — 깨진 링크를 숨기지 않는다(사용자가 나중에 원본 md에서 고칠 근거가 남게).

### 4.3 Mermaid 코드블록은 렌더링하지 않고 그대로 둔다

`fenced_code`가 만드는 `<pre><code class="language-mermaid">...</code></pre>`는 서버에서 손대지 않고 그대로 클라이언트에 보낸다 — Mermaid 렌더링은 참조와 동일하게 **클라이언트 JS**가 담당(서버는 마크다운→HTML 변환만, 다이어그램 그리기는 브라우저 몫이라는 경계는 참조와 동일하게 유지).

## 5. 화면 구성

### 5.1 URL

| URL | 역할 |
|---|---|
| `/manual/` | 목차 사이드바 + 뷰어(최초 로드 시 첫 문서 자동 표시, 참조와 동일) |
| `/manual/<path:file>/` | 해당 문서를 렌더링된 HTML **조각**으로 반환(참조는 raw markdown이었지만 이 프로젝트는 서버 렌더링이라 이미 변환된 HTML을 돌려준다) - htmx `hx-get` 대상. 허용목록에 없으면 404 |

### 5.2 레이아웃

- 좌측 사이드바(그룹 헤딩 + 문서 버튼 목록, `hx-get`으로 각 문서 로드) + 우측 뷰어(`#manual-viewer`) — 참조와 동일한 2열 레이아웃, `bg-panel rounded-2xl border border-border shadow p-5`(v2 토큰) 카드로 감싼다.
- 사이드바 접기/펼치기 토글(참조의 `x-data="{ tocOpen: true }"` 그대로 Alpine으로 포팅).
- 확대 모달(`#mermaid-modal`) — 참조와 동일한 구조, 페이지에 하나만 두고 재사용.
- 다크모드: 새 색상 규칙 없음 - v2 토큰(`bg-panel`/`text-ink`/`border-border`) 그대로 사용, Mermaid만 `document.documentElement.classList.contains('dark')`로 테마 분기(참조와 동일 원리, 다만 **htmx 스왑마다 재확인** - 아래 §6에서 참조 대비 개선점으로 설명).
- 네비게이션: `base.html`에 "매뉴얼" 링크 추가(대시보드/원천파일관리 사이 또는 이후 — 참조의 header-etl.html도 "매뉴얼"을 로고 바로 다음, "주소 찾기" 앞에 뒀다. 이 프로젝트는 라우트가 적어 순서를 대시보드 앞에 둘지 뒤에 둘지 실익이 없으므로, 기존 3개 뒤에 추가해 기존 순서를 안 흔든다 - 대시보드/원천파일관리/주소검색/매뉴얼).
- 브레드크럼: "홈 / 매뉴얼"(v2에서 확립한 패턴 그대로).

## 6. 참조 대비 실제로 개선한 것 1가지

**Mermaid 테마를 매 문서 전환마다 다시 초기화한다.** 참조는 페이지 최초 로드 시 `mermaid.initialize({ theme: ... })`를 딱 한 번만 호출한다 — 그 이후 사용자가 다크모드를 토글하면, 이미 그려진 다이어그램은 물론 **그 이후 새로 여는 문서의 다이어그램도** 최초 로드 시점의 테마로 계속 그려진다(재초기화가 없으므로). 이 프로젝트는 htmx 스왑(`renderMermaidBlocks` 호출 직전)마다 `mermaid.initialize({ theme: ... })`를 다시 호출해 그 시점의 실제 다크모드 상태를 반영한다 — Mermaid는 `initialize()`를 여러 번 호출해 이후 `render()` 호출에 적용하는 것을 지원하므로 기술적으로 안전하다.

## 7. 캐싱하지 않는다 — 지금은

문서 스캔·렌더링을 매 요청마다 새로 한다(디스크 IO는 24개 마크다운 파일 읽기 수준이라 로컬 개발 도구에서 체감 지연이 없다고 판단). 이 프로젝트가 반복해 온 "근거 없이 먼저 정교화하지 않는다" 원칙과 동일 — 문서가 수백 개로 늘어나 실제로 느려지는 시점이 오면 그때 캐싱(예: `django.core.cache` + 파일 mtime 기반 무효화)을 재검토한다(범위 밖).

## 범위 밖 사항

- 캐싱(§7)
- 인증/권한(§1) — 이 프로젝트에 인증 체계 자체가 생기면 그때 재검토
- `doc/prompts/`, `doc/test-cases/` — 현재 완전히 비어 있어(파일 0개) 사이드바에 빈 그룹으로 표시하지 않는다(파일이 있는 그룹만 표시)

## 구현 완료 (2026-07-29)

설계안 그대로 구현했다 — `manual` 앱(모델 없음, `makemigrations manual` → "No changes detected" 확인), `manual/services.py`(스캔·허용목록·제목추출·그룹핑·렌더링+링크재작성 Treeprocessor), `manual/views.py`(`index`, `document_fragment`), `manual/urls.py`(`/manual/`, `/manual/<path:file>/`), `manual/templates/manual/{index,_document}.html`, `base.html`에 "매뉴얼" 네비게이션 링크(기존 3개 뒤). 테스트 21개 추가(전체 166개 통과) — 스캔/그룹핑/정렬/허용목록 대조/경로순회 방어/링크재작성/뷰 200·404를 모두 커버.

**설계안에 없던 것 1가지 (구현 중 발견): 매뉴얼 전용 타이포그래피 CSS 필요.** 참조 프로젝트는 Toast UI Editor(클라이언트 렌더)를 썼기 때문에 그 라이브러리 자체 CSS(`toastui-editor-viewer.css`)가 `h1~h6`/`table`/`code`/`blockquote` 등 기본 타이포그래피를 이미 입혀 줬고, 참조의 `input.css`는 다크모드 재도색만 얹으면 됐다. 이 프로젝트는 Python-Markdown이 만드는 순수 시맨틱 HTML(클래스 없는 `<h1>`, `<table>` 등)을 그대로 서버가 반환하므로, 그 등가물이 없다 — `#manual-viewer` 하위 시맨틱 태그에 대한 타이포그래피 CSS를 새로 작성해 `theme/static_src/src/styles.css`에 추가했다(제목 크기/여백, 목록, 표 테두리, 코드블록, 인용구 등). 새 색상값은 하나도 만들지 않고 기존 v2 토큰(`--color-canvas/ink/muted/border/primary` 등)만 재사용했다 — §5.2의 "새 색상 규칙 없음" 원칙을 그대로 지켰다.

**검증**: `tailwind build` 명시적 재빌드 + Playwright 스크린샷(다크/라이트 각 1장, 사이드바 클릭 전환 1장, 문서 내 상대링크 클릭 전환 1장, Mermaid 확대 모달 1장) — ERD Mermaid 다이어그램(`data-model/erd/02-logical-erd.md`, 5개 다이어그램)이 다크/라이트 모두에서 실제 SVG로 렌더링됨을 확인, 사이드바 클릭과 문서 내 링크 클릭 둘 다 htmx로 문서 전환되고 사이드바 활성 표시(`bg-primary/10 text-primary font-medium`)가 정확히 따라감을 확인, 확대 모달이 원본 크기 SVG를 보여줌을 확인.

**설계 밖 발견 사항 (기록만, 설계 변경 아님)**: 구현 중 `manual` 앱을 `INSTALLED_APPS`에 추가한 뒤 실행 중이던 `runserver` 프로세스가 재시작됐음에도(자동 리로더가 `urls.py` 수정으로 재시작을 트리거함) `TemplateDoesNotExist: manual/index.html`이 발생했다 — 템플릿 로더 사후분석(postmortem)에서 `manual` 앱의 `app_directories.Loader` 항목 자체가 아예 없었다(원인은 특정하지 못함 — 자동 리로더의 앱 디렉터리 감시 목록이 최초 시작 시점 스냅샷일 가능성). `runserver` 프로세스를 완전히 새로 기동하자 즉시 해결됐다. 새 앱을 `INSTALLED_APPS`에 추가한 직후에는 자동 리로드를 신뢰하지 말고 서버를 수동으로 완전히 재기동해서 확인할 것 — Tailwind watch 모드를 신뢰하지 않는 기존 규칙과 같은 종류의 교훈이라 메모리에도 기록해 둔다.

## 8. 검색 기능 추가 (2026-07-30)

사용자가 매뉴얼에 검색 기능을 명시적으로 요청했다 — 위 "범위 밖 사항"이 원래 "문서 검색은 24개 수준에서는 불필요, 훨씬 늘어나면 재검토"라고 명시적으로 미뤄 뒀던 항목이지만(현재 27개, 그 기준을 크게 넘지 않았다), 사용자의 직접 요청이 그 판단을 대체한다 — 그 항목을 범위 밖 목록에서 제거하고 이 절로 옮긴다.

### 8.1 검색 대상 — 제목만이 아니라 본문 전체(원문 마크다운 텍스트)

사이드바에 이미 전체 문서 제목이 다 보이므로, 제목만 필터링하는 검색은 가치가 낮다. 렌더링된 HTML이 아니라 **원문 마크다운 텍스트**를 그대로 대소문자 무관 부분일치(`str.find`)로 스캔한다 — 렌더링 후 텍스트를 스캔하면 마크다운 문법 문자가 검색 위치 계산을 흐트러뜨리고, 원문을 스캔하면 굳이 27개 문서를 매번 렌더링할 필요도 없어 오히려 더 가볍다.

### 8.2 검색 인덱스를 두지 않는다 — §7과 같은 이유

27개 파일 수준에서 매 요청 in-memory 선형 스캔(파일 읽기 + `str.find`)이면 체감 지연이 없다 — `whoosh`/`elasticsearch` 같은 실 검색엔진 도입은 이 규모에 맞지 않는 과설계다. §7이 이미 세운 "문서가 수백 개로 늘어나면 그때 재검토" 기준을 캐싱뿐 아니라 검색에도 그대로 적용한다.

### 8.3 UX — 사이드바를 검색결과로 교체(별도 검색 화면 없음)

사이드바 상단에 검색창(`<input type="search">`) 하나만 추가한다. 입력할 때마다(`hx-trigger="input changed delay:300ms, search"`) `GET /manual/search/?q=`를 호출해 사이드바의 문서 목록 부분(`#manual-doc-list`)만 htmx로 교체한다:
- 검색어가 비어 있으면 기존 그룹별 목록(`_doc_list.html`)을 그대로 반환 — 검색창을 지우면 원래 목차로 자동 복귀.
- 검색어가 있으면 그룹 구분 없이 매칭된 문서를 평평한 목록으로, 각 항목에 첫 매치 주변 스니펫(앞뒤 60자, `<mark>`로 하이라이트)을 함께 보여준다(`_search_results.html`).
- 검색 결과를 클릭하는 동작은 기존 사이드바 버튼과 완전히 동일(`hx-get`으로 `#manual-viewer` 교체, `hx-push-url`) — 새 인터랙션 패턴을 만들지 않고 기존 "문서 열기" 버튼 마크업을 그대로 재사용한다.

### 8.4 활성 문서 하이라이트 유지 — 사이드바가 필터링되는 동안에도 안 사라지게

기존 JS(`setActive()`)는 `#manual-viewer`가 교체될 때만 실행돼 왔다. 검색으로 `#manual-doc-list`가 교체되면 새로 렌더링된 버튼들엔 활성 표시가 없다(서버가 "현재 열려 있는 문서가 무엇인지" 모르기 때문 — 그건 클라이언트 상태다). 현재 열린 문서의 `file_id`를 JS 변수(`currentFile`)로 계속 추적해 두고, `#manual-doc-list`가 교체될 때마다 그 값으로 `setActive()`를 다시 호출해 활성 표시가 검색 중에도 유지되게 한다.

### 범위 밖 (이번 단계에서 제외)

- 검색어의 URL 쿼리스트링 반영(새로고침 시 검색 상태 복원) — 기존 `?doc=` 딥링크와 별개로 검색창 상태까지 딥링크하는 건 요청 범위 밖
- 렌더링된 HTML 기준 하이라이트(문서를 열었을 때 본문 안의 매칭어까지 강조) — 사이드바 스니펫까지만, 문서 본문 내 강조는 범위 밖

## 구현 완료 (2026-07-30)

설계안(§8.1~§8.4)을 편차 없이 그대로 구현했다.

**수정/신규 파일**: `manual/services.py`(`search_documents()`/`_make_snippet()` 신규 - 원문 텍스트에서 첫 매치 위치를 찾아 앞뒤 60자 스니펫을 `django.utils.html.format_html`로 안전하게 이스케이프하며 `<mark>`로 감쌈) / `manual/views.py`(`search` 뷰 신규 - 검색어 없으면 기존 그룹 목록, 있으면 `search_documents()` 결과 렌더) / `manual/urls.py`(`search/` 경로를 `<path:file>/` catch-all보다 **먼저** 등록 - 순서가 바뀌면 `<path:file>`이 "search"라는 문자열을 파일 ID로 먼저 먹어버려 검색 URL이 영영 매치되지 않는다) / `manual/templates/manual/_doc_list.html`(신규 - 기존 index.html의 그룹별 목록 렌더링을 그대로 추출, index.html과 검색 뷰의 "검색어 없음" 응답이 공유) / `manual/templates/manual/_search_results.html`(신규 - 평평한 매치 목록 + 스니펫, 매치 없으면 안내 문구) / `manual/templates/manual/index.html`(검색창 추가, 목록을 `#manual-doc-list`로 감싸 htmx 대상 지정, JS에 `currentFile` 추적 변수 + `#manual-doc-list` 교체 시에도 `setActive()` 재호출 추가).

**실데이터로 검증**: 합성 픽스처가 아니라 프로젝트의 실제 `doc/` 트리 자체가 테스트 대상이다(이 앱은 애초에 모델이 없다). "RegionMapping"으로 검색하면 실제로 이 문자열을 담고 있는 여러 문서(`04-entity-mapping-table.md`, `02-logical-erd.md` 등)가 스니펫과 함께 나오고, 존재하지 않는 문자열은 "검색 결과가 없습니다"를 정상 표시함을 Playwright로 확인 — 상세는 아래 검증 절 참고.

**테스트**: `SearchDocumentsTests`(6개: 제목 매치/본문 매치/대소문자 무관/스니펫에 하이라이트 포함/빈 검색어는 빈 리스트/매치 없음) + `SearchViewTests`(4개: 검색어 있으면 매칭 문서만/검색어 없으면 전체 그룹 목록/알 수 없는 검색어는 "결과 없음" 문구/200 상태) 신규 10개. `manage.py test manual` 전부 통과, 프로젝트 전체 테스트도 통과. `makemigrations --check` 영향 없음(모델 없는 앱, 이번에도 변경 없음).
