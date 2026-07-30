# UI 디자인 시스템 재설계(v2) — 참조 프로젝트(theAddress) 기반 전면 재디자인 — **구현 완료(2026-07-29)**

`ui-design-system-proposal.md`(v1)가 확정한 gray 중립 + blue 주조색 토큰을, 사용자가 지정한 참조 프로젝트 `/home/cskang/ganzsJava/theAddress`의 실제 디자인(팔레트/다크모드/네비 구조/폰트)을 그대로 참고해 전면 재설계한다. **기능/데이터 로직은 건드리지 않는다 — 순수 시각 재설계다.** 이번 스텝은 인터뷰로 확정된 전략적 결정 6가지를 문서화하고(Phase A), 승인 없이 바로 한 번에 전면 구현한다(사용자가 "한 번에 전면 적용"을 명시적으로 선택 — §6 참고).

## 0. 참조 프로젝트 조사 요약

`/home/cskang/ganzsJava/theAddress`의 실제 디자인 소스를 직접 읽어 확인했다(추측 아님):

| 파일 | 확인한 내용 |
|---|---|
| `frontend/src/input.css` | Tailwind v4 `@theme` 토큰(라이트/다크 팔레트), `@custom-variant dark`, flash 메시지 색, select 다크모드 대응 |
| `src/main/resources/templates/fragments/layout.html` | 다크모드 FOUC 방지 동기 스크립트, `x-bind:class="{ dark: $store.theme.dark }"` |
| `src/main/resources/templates/fragments/header-etl.html` | 네비 구조(로고/언어전환/다크토글/드롭다운 그룹/유틸바) |
| `src/main/resources/templates/fragments/util-bar.html` | 사용자 영역(로그인 상태, 드롭다운) |
| `src/main/resources/static/js/app.js` | `Alpine.store("theme")`, `localStorage` 키(`theaddress_dark`) |
| `src/main/resources/templates/address_search.html`, `requirement_dashboard.html` | 카드(`rounded-2xl border shadow p-5`), 버튼(`rounded-full`), 배지(대부분 outline, 위험/경고 버튼만 컬러 outline) |

이 프로젝트도 이미 Tailwind v4(`@theme`/`@custom-variant`) + Alpine.js를 쓰고 있어(①에서 확인된 사실) 참조 프로젝트의 메커니즘을 구조 변경 없이 그대로 이식할 수 있다.

## 1. 인터뷰로 확정된 결정 6가지

| # | 질문 | 결정 | 근거 |
|---|---|---|---|
| 1 | 배지 스타일 | **채워진(filled) 필박스 유지, 참조 팔레트로 재색상화** | 기존 `_status_badge.html`/`_run_status_badge.html`/`_upload_status_badge.html`와 3개 앱에 걸친 배지 관련 테스트 26개를 로직 변경 없이 보존. "기능은 바꾸지 말 것" 요구와 가장 안전하게 부합 |
| 2 | 주조색/강조색 | **참조 팔레트 그대로 채택** — 라이트: 크림베이지 bg(#f6f2ea)/틸그린 주조(#0f5a4c)/골드 강조(#c49b2f), 다크: GitHub Primer 캔버스(#0d1117)/블루 주조(#1f6feb)/오렌지 강조(#f78166) | 전면 재디자인 취지에 가장 충실 |
| 3 | 폰트 로딩 | **Google Fonts CDN으로 실제 로드**(`Noto Sans KR`, 400/500/700) | 참조 프로젝트는 폴백 선언뿐이라 개발 환경(Linux)에서 실제로 안 보일 수 있음 - 이 프로젝트는 기존에도 htmx/Alpine/ag-Grid/d3를 CDN으로 쓰고 있어 관례와 일치 |
| 4 | 네비 구조 | **드롭다운 대비 그룹 구조 + 브레드크럼 + 사용자영역 자리까지 참조 구조 그대로** | 사용자가 명시적으로 "구조까지 그대로"를 선택(내 추천은 더 단순한 안이었으나 사용자가 구조 충실도를 우선함) |
| 5 | 사용자영역 내용 | **Django 관리자(`/admin/`) 링크** | 로그인 시스템이 없는 이 프로젝트에서 유일하게 실재하는 "계정/관리" 성격 기능 - 빈 자리로 두지 않고 실제로 쓸모 있는 링크로 채움 |
| 6 | 롤아웃 방식 | **한 번에 전면 적용**(단계별 승인 아님) | 사용자가 명시적으로 선택(내 추천은 v1처럼 단계별 진행이었음) |

## 2. 디자인 토큰

### 2.1 팔레트 — Tailwind v4 `@theme`(라이트/다크 값)

참조 프로젝트의 `--color-etl-*` 명명(3-skin 시절의 유산)을 그대로 옮기지 않고, 이 프로젝트엔 skin 개념이 없으므로 GitHub Primer 자체 용어(canvas/panel)를 빌려 더 단순한 이름을 쓴다:

| 토큰 | 라이트 값 | 다크 값 | 참조 프로젝트 원본 |
|---|---|---|---|
| `--color-canvas` | `#f6f2ea` | `#0d1117` | `--color-etl-bg` |
| `--color-panel` | `#ffffff` | `#161b22` | `--color-etl-panel` |
| `--color-ink` | `#1e1e1e` | `#e6edf3` | `--color-etl-text` |
| `--color-muted` | `#6b6b6b` | `#8b949e` | `--color-etl-text-gray` |
| `--color-primary` | `#0f5a4c` | `#1f6feb` | `--color-etl-primary` |
| `--color-primary-strong` | `#0b463c` | `#388bfd` | `--color-etl-primary-strong` |
| `--color-accent` | `#c49b2f` | `#f78166` | `--color-etl-accent` |
| `--color-border` | `#e2ddd4` | `#30363d` | `--color-etl-border` |

생성되는 유틸리티 클래스: `bg-canvas`/`bg-panel`/`text-ink`/`text-muted`/`bg-primary`/`text-primary`/`bg-primary-strong`/`bg-accent`/`text-accent`/`border-border` 등. 기존 템플릿의 `bg-white`/`text-gray-900`/`text-gray-500`/`text-blue-600`/`border-gray-200` 등을 전부 이 토큰 기반 클래스로 교체한다(§5).

### 2.2 배경 — radial gradient(참조 그대로)

```css
/* 라이트 */
background-image: radial-gradient(circle at 20% 0%, #fff5df 0%, #f6f2ea 48%, #f1ede6 100%);
/* 다크 - 참조 주석: "Flat, not the warm radial glow the light skin uses - GitHub's dark canvas is flat." */
background-image: radial-gradient(circle at 20% 0%, #11161c 0%, #0d1117 45%, #0d1117 100%);
```

`<body>`에 적용한다(참조는 `[data-skin]`에 적용했지만 이 프로젝트엔 skin 구분이 없으므로 `<body>`가 자연스러운 대응 지점).

### 2.3 시맨틱 배지 색상(role별) — 참조에 없는 1개(Warning)는 확장임을 명시

| role | 라이트 bg/ink | 다크 bg/ink | 근거 |
|---|---|---|---|
| Success | `#ecfdf5` / `#065f46` | `#122a1c` / `#3fb950` | 참조 `.flash-success` 그대로 |
| Danger | `#fef2f2` / `#991b1b` | `#2d1214` / `#f85149` | 참조 `.flash-error` 그대로 |
| Warning | `#fef3c7` / `#b45309`(기존 Tailwind amber 유지) | `#341a00` / `#d29922`(GitHub Primer attention 계열 근사값) | **참조 프로젝트엔 이 색이 없다** — success/error/info 3개만 정의돼 있고 warning/attention은 없음. GitHub Primer의 공개 attention 팔레트를 참고한 근사값으로 직접 확장한 것이며, 참조 프로젝트에서 그대로 가져온 값이 아님을 명시해 둔다(정확한 Primer 공식 hex를 실시간으로 대조할 방법이 없어 근사치로 처리) |
| Neutral/Progress | `bg-border`/`text-muted`(전용 색 없이 기존 토큰 재사용) | 〃 | 참조도 중립 배지는 별도 색 없이 `border-etl-border` 하나로 처리 - 새 hex를 만들지 않고 이미 있는 토큰(테두리색+보조텍스트색)을 그대로 조합 |

### 2.4 폰트

```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap">
```

```css
--font-sans: "Noto Sans KR", "Malgun Gothic", sans-serif;
```

Tailwind v4의 기본 `font-sans` 토큰을 이 값으로 덮어써서 `<body>`(또는 별도 유틸 클래스 없이 기본값) 전체에 자동 적용한다 — 참조처럼 페이지마다 별도 `font-[var(--font-etl)]` 유틸을 안 붙여도 되게 하는 단순화(이 프로젝트엔 skin별로 폰트가 다를 이유가 없으므로).

### 2.5 형태(shape) — 카드/버튼 반경

| 요소 | 기존(v1) | v2(참조 그대로) |
|---|---|---|
| 카드 | `rounded` | `rounded-2xl` |
| 기본(Primary) 버튼 | `rounded` | `rounded-full`(필 모양) |
| 보조/파괴 버튼 | `rounded` | `rounded-full` |
| 입력 필드 | `rounded`(암묵) | `rounded-lg` |
| 배지(pill) | `rounded-full`(v1에서 이미 pill) | 유지 |

인터뷰 §1.4에서 "구조까지 참조 그대로" 원칙을 이미 확정했으므로, 형태도 같은 원칙의 자연스러운 연장으로 판단해 별도로 다시 묻지 않고 참조 값을 그대로 채택한다.

### 2.6 다크모드 메커니즘 — 참조와 동일한 구조, 기본값만 반전

**참조와 동일하게 가져가는 것:**
- `Alpine.store("theme")` — 전역 스토어(토글 버튼과 `<html>` 클래스가 서로 다른 프래그먼트에 있으므로)
- `localStorage`에 지속
- `<html>`에 `.dark` 클래스, `x-bind:class="{ dark: $store.theme.dark }"`
- **FOUC 방지 동기 스크립트**(`<head>` 최상단, `defer` 없이) — `.dark` 클래스와 `color-scheme` CSS 속성을 첫 페인트 전에 직접 설정
- 토글 버튼 표시: `☀`(다크일 때)/`☾`(라이트일 때) 텍스트 문자, 별도 아이콘 라이브러리 없음

**바꾸는 것 — 기본값(default dark, 요청사항 그대로):**

```js
// 참조: localStorage.getItem("theaddress_dark") === "true"  → 기본 light
// 이 프로젝트: localStorage에 명시적으로 "false"가 저장된 적이 없으면 dark
Alpine.store("theme", {
  dark: localStorage.getItem("tdma_dark") !== "false",
  toggle() {
    this.dark = !this.dark;
    localStorage.setItem("tdma_dark", this.dark);
  },
});
```

`localStorage` 키는 참조의 `theaddress_dark`를 그대로 재사용하지 않고 `tdma_dark`로 이 프로젝트 전용 이름을 쓴다(같은 브라우저에서 두 프로젝트를 함께 열어도 서로 값이 섞이지 않게).

FOUC 방지 스크립트도 같은 반전 로직을 그대로 반영:

```html
<script>
  if (localStorage.getItem('tdma_dark') !== 'false') {
    document.documentElement.classList.add('dark');
    document.documentElement.style.colorScheme = 'dark';
  }
</script>
```

## 3. 네비게이션 재설계

인터뷰 §4/§5 결정대로 구조까지 참조를 따른다:

```
[로고] [☾ 다크토글]   대시보드 ▾   원천파일관리 ▾   주소검색                [⚙ 관리자]
────────────────────────────────────────────────────────────────────────
홈 / 대시보드                                                    ← 브레드크럼(신규)
```

- **로고**: 이 프로젝트는 이미지 로고 자산이 없으므로 텍스트 워드마크("theDataModeling-Address")를 유지 - 참조처럼 `<img>`로 바꿀 그래픽 자산이 없어 이 부분만 참조와 다르다(범위 밖에 기록).
- **다크모드 토글**: 로고 바로 옆(참조와 동일 위치). 언어전환 버튼은 이식하지 않는다(이 프로젝트는 i18n이 없음 - 인터뷰 §4에서 이미 확정).
- **드롭다운 대비 그룹**: 대시보드/원천파일관리는 향후 하위 화면이 생길 여지가 있는 영역이라 `has-submenu relative group` 구조(참조와 동일한 hover-reveal 패턴)로 감싸 두되, 지금은 하위 항목이 없으므로 드롭다운 화살표(▾)만 표시하고 클릭 시 대표 페이지로 바로 이동한다(진짜 하위 메뉴가 생기면 그때 `<ul class="submenu">`를 채워 넣기만 하면 됨 - 구조는 미리 갖추되 내용은 지금 있는 것만). 주소검색은 하위 화면이 없을 것이 확실해(단일 검색/상세 흐름) 드롭다운 구조 없이 단순 링크로 둔다.
- **브레드크럼**: 참조처럼 각 페이지 상단에 `홈 / 현재화면` 형태로 새로 추가한다(v1에는 없었음). `base.html`에 `{% block breadcrumb %}`를 새로 추가하고 각 페이지가 채운다.
- **사용자영역**: `/admin/` 링크(인터뷰 §5).
- **활성 링크 표시**: v1에서 이미 확정한 `request.resolver_match.app_name` 비교 방식을 그대로 유지(색상 토큰만 교체).

## 4. 컴포넌트 클래스 매핑표(v1 → v2)

| 용도 | v1(기존) | v2(신규) |
|---|---|---|
| 카드 | `bg-white shadow rounded p-4` | `bg-panel shadow rounded-2xl border border-border p-5` |
| Primary 버튼 | `bg-blue-600 text-white rounded hover:bg-blue-700` | `bg-primary text-white rounded-full hover:bg-primary-strong` |
| Neutral 버튼 | `bg-gray-600 text-white rounded hover:bg-gray-700` | `bg-muted text-white rounded-full hover:opacity-90`(참조엔 별도 neutral 버튼 색이 없어 muted 재사용 - 근거 명시 필요) |
| Danger 버튼 | `bg-red-600 text-white rounded hover:bg-red-700` | `border border-danger-ink text-danger-ink rounded-full hover:bg-danger-bg`(참조의 위험 버튼은 채워진 게 아니라 outline - 배지는 필박스 유지하기로 했지만 버튼은 참조가 실제로 outline을 쓰므로 그대로 따름) |
| 입력 | `border rounded px-2 py-1` | `border border-border rounded-lg px-3 py-2` |
| 표 헤더 | `bg-gray-100` | `bg-border/40`(참조엔 표 헤더 배경 관례가 뚜렷하지 않아 border 토큰의 옅은 톤으로 대체) |
| 표 행 구분선 | `border-t` | `border-t border-border` |
| 링크 | `text-blue-600 hover:underline` | `text-primary hover:underline` |
| 본문 텍스트 | `text-gray-900`(암묵, body 기본) | `text-ink` |
| 보조 텍스트 | `text-gray-500`/`text-gray-600` | `text-muted` |
| 각주 | `text-gray-400` | `text-muted opacity-75` |
| Neutral status 박스(원천 미확보 등) | `bg-gray-50 border border-gray-200 text-gray-600` | `bg-panel border border-border text-muted` |
| 배지(공통) | `_status_badge.html`(§2.3 참고) | 색상 값만 교체, role/구조 동일 |

## 5. 영향받는 파일 전체 목록

| 파일 | 변경 내용 |
|---|---|
| `theme/static_src/src/styles.css` | `@theme` 토큰 전면 재정의, `@custom-variant dark`, 배경 그라디언트, select 다크 대응 |
| `templates/base.html` | FOUC 스크립트, Google Fonts 링크, 다크토글 스토어(기본값 반전), 네비 재구성, `{% block breadcrumb %}` 추가 |
| `templates/home.html` | 카드/버튼 색상 토큰 교체 |
| `templates/dev/wiring_check.html` | 색상 토큰 교체(placeholder 데모 자체는 유지) |
| `templates/components/_status_badge.html`/`_run_status_badge.html`/`_upload_status_badge.html` | §2.3 색상표대로 재색상화 |
| `dashboard/templates/dashboard/{index,_dashboard_body,run_detail}.html` | 색상 토큰 교체, 브레드크럼 추가 |
| `source_data/templates/source_data/{upload_list,upload_form,upload_detail,_status_fragment}.html` | 색상 토큰 교체, 브레드크럼 추가 |
| `address/templates/address/{search,detail,_sigungu_select}.html` | 색상 토큰 교체, 브레드크럼 추가 |
| `dashboard/tests.py`/`source_data/tests.py`/`address/tests.py` | 배지 클래스 문자열 검증 테스트(약 26개) 새 클래스명으로 갱신 |

## 6. 테스트 영향 — 반드시 갱신해야 하는 것

기존 배지 테스트들은 `bg-green-100 text-green-700` 같은 **리터럴 Tailwind 클래스 문자열**을 `assertContains`로 검증하고 있다. §2.3에서 값 자체(초록/빨강/회색이라는 의미)는 그대로 유지하지만 실제 CSS 클래스 문자열이 바뀌므로(`bg-green-100` → 토큰 기반 클래스), 이 테스트들은 전부 새 문자열로 **갱신**해야 한다 — 이건 "기능이 바뀌는 것"이 아니라 "같은 의미를 검증하는 방법이 바뀌는 것"이라 이번 요청의 "기능은 바꾸지 말 것"과 상충하지 않는다.

## 7. 검증 계획

`feedback_ui_verification_required.md`(auto-memory) 규칙 그대로 — `manage.py tailwind build` 명시 재빌드 후 Playwright로 **라이트/다크 두 모드 모두** 스크린샷 확인. 전면 재설계라 전 화면(홈/대시보드/원천파일관리 목록·상세/주소검색·상세/dev-wiring-check)을 대표 샘플로 스크린샷하고, 다크모드 토글 버튼을 실제로 클릭해 전환이 매끄러운지도 확인한다.

## 범위 밖 사항

- 실제 이미지 로고(참조의 `<img>` 워드마크) — 이 프로젝트엔 그래픽 자산이 없어 텍스트 워드마크 유지, 로고 제작은 별도 요청 시
- 언어 전환(i18n) — 이 프로젝트엔 다국어 요구사항 자체가 없음
- 실제 드롭다운 하위 메뉴 항목 — 구조만 준비, 내용은 하위 화면이 실제로 생길 때
- ag-Grid 다크모드 테마 연동(참조의 `ag-grid-theme.js` 패턴) — ag-Grid는 이 프로젝트에서 아직 `/dev/wiring-check/`(배선 확인용) 외 실제 화면에 쓰인 적이 없어(v1 §범위 밖에서 이미 유보) 이번에도 범위 밖. wiring-check 페이지 자체는 다크모드에서 안 깨지는 정도만 확인.
- Warning 배지의 다크 색상값(§2.3) — GitHub Primer 공식 hex를 실시간 대조할 수 없어 근사값 사용, 정확한 공식 값 확인이 필요하면 별도 확인 요청

## 구현 완료 (2026-07-29)

설계안 §0~§7을 그대로 한 번에 전면 구현했다(인터뷰 §1.6 결정대로 단계별 승인 없이 진행). 기능/데이터 로직 변경 없음 — 순수 시각 재설계.

### 생성/수정된 파일

- `theme/static_src/src/styles.css` — `@theme` 토큰 전면 재정의(canvas/panel/ink/muted/primary/primary-strong/accent/border + success/danger/warning bg·ink), `@custom-variant dark`, 배경 그라디언트, select 다크 대응
- `templates/base.html` — FOUC 방지 스크립트, Google Fonts 링크, `Alpine.store('theme')`(기본값 반전), 네비 재구성(드롭다운 대비 구조/브레드크럼 블록/관리자 링크/강조색 밑줄)
- `templates/home.html`, `templates/dev/wiring_check.html` — 토큰 교체
- `templates/components/_status_badge.html` — role별 색상을 토큰 기반 클래스로 교체(`_run_status_badge.html`/`_upload_status_badge.html`은 역할 위임만 하므로 무수정)
- `dashboard/templates/dashboard/{index,_dashboard_body,run_detail}.html` — 토큰 교체 + 브레드크럼
- `source_data/templates/source_data/{upload_list,upload_form,upload_detail,_status_fragment}.html` — 토큰 교체 + 브레드크럼
- `address/templates/address/{search,detail,_sigungu_select}.html`, `address/forms.py`(위젯 클래스 문자열) — 토큰 교체 + 브레드크럼
- `dashboard/tests.py`/`source_data/tests.py`/`address/tests.py` — 배지·박스 클래스 문자열 검증 테스트 전부 새 토큰 클래스로 갱신(§6에서 예고한 대로)
- `doc/frontend-ui-ux/ui-design-system-proposal.md`(v1) — 대체됨 배너 추가

### 설계안 대비 실제 구현에서 조정한 것 3가지

1. **강조색(accent)이 처음엔 어디에도 쓰이지 않아서 재빌드 후 `grep`으로 직접 확인하다 발견했다** — `--color-accent` 토큰은 정의했지만 실제 클래스(`bg-accent`/`text-accent`)를 어느 템플릿에도 안 썼다는 것을 컴파일된 CSS에 해당 클래스가 생성되지 않은 것으로 확인(Tailwind v4는 실사용 클래스만 생성하므로 이게 곧 "안 쓰임"의 증거였다). 참조 프로젝트 `input.css`의 자체 주석("done/underline-nav accent - GitHub's active-tab-underline")을 다시 찾아 정확히 그 용도(활성 네비 링크 밑줄)에 적용했다 — 사용자가 명시적으로 요청한 "강조색"이 실제로 화면에 존재하도록 만든 수정이라 계획에 없었지만 그대로 뒀다.
2. **Neutral/Danger 버튼을 설계안 §4 매핑표와 다르게 구현했다** — 설계안 초안은 Neutral 버튼을 `bg-muted text-white`(직접 발명한 색)로 적어 뒀었는데, 실제 참조 템플릿(`address_search.html`/`requirement_dashboard.html`)을 다시 보니 참조 프로젝트가 이미 outline 스타일 중립 버튼(`border border-etl-border ... hover:bg-black/5 dark:hover:bg-white/10`)을 쓰고 있었다 — 발명하지 않고 그 패턴을 그대로 썼다(dry-run 실행, 로그 다운로드 버튼). Danger 버튼도 마찬가지로 참조의 실제 `border-red-500 text-red-500 hover:bg-red-500/10` 패턴을 그대로 따랐다(실제 적재 실행 버튼) — §1의 "배지는 필박스, 하지만 버튼은 참조가 실제로 outline"이라는 인터뷰 결정과도 일관된다.
3. **"원본 필드" 디버그 카드에 새 배경 톤을 하나 더 썼다** — v1에서는 `bg-gray-50`(패널의 흰색과 살짝 다른 회색)으로 "표시 주소"(흰 카드)와 구분했는데, v2 토큰 체계엔 카드 표면이 `panel` 하나뿐이라 그대로 옮기면 두 카드가 완전히 같은 색이 된다. 새 hex를 만드는 대신 이미 있는 `canvas`(페이지 배경 톤)를 이 카드에 써서 "패널보다 한 단계 가라앉은 표면"이라는 의미를 살렸다 — 좌측 테두리(`border-l-4 border-border`) + "디버그" 배지와 함께 3중으로 구분되는 건 v1과 동일.

### [필수 검증 절차] 수행 결과

1. **명시적 재빌드 반복**: 토큰 정의 직후, base.html 수정 직후, 배지/전체 템플릿 교체 직후, 강조색 밑줄 추가 직후 — 매 단계 `manage.py tailwind build`를 실행하고 `find ... -newer theme/static/css/dist/styles.css`로 컴파일 결과가 모든 템플릿보다 최신인지 확인한 뒤에만 다음 단계로 진행했다(watch 모드는 이번엔 아예 안 씀 - ③에서 이미 신뢰할 수 없다고 확인된 방식).
2. **다크모드 토글 자체를 먼저 단독 검증**: 나머지 화면을 손대기 전에 base.html/토큰만으로 홈 페이지에서 기본값이 실제로 dark인지, 토글 클릭이 light로 바뀌는지, 새로고침 후에도 유지되는지(localStorage)를 스크린샷 3장으로 먼저 확인한 뒤 나머지 작업을 진행했다 — 메커니즘이 잘못됐으면 이후 다시 칠한 모든 화면을 다시 만져야 했으므로 순서를 이렇게 잡았다.
3. **전 화면 다크모드 스크린샷(7장)**: 홈/대시보드/원천파일목록/원천파일상세(zip 부모)/주소검색결과/주소상세/dev-wiring-check — 임시로 seed한 실데이터(활성·폐지 주소, zip 부모/자식, RUNNING/SUCCESS/FAILED 실행이력)로 배지 색상까지 실제로 확인했다.
4. **라이트모드 스크린샷(3장, 대표 샘플)**: 홈/대시보드/주소상세 — 크림베이지 그라디언트 배경, 틸그린 링크, 골드 강조 밑줄, Tailwind 표준 배지 색이 전부 의도대로 나오는 것을 확인.
5. **정리**: 스크린샷용으로 만든 `Address`/`Building`/`RoadName`/`LegalRegion`/`SourceFileUpload`/`SourceFileLoadRun` 전부 삭제(0건 확인), 이번 세션에서 시딩으로 생긴 물리 파일(`data/uploads/`)도 시각 확인 - 최근 수정 시각 기준으로 특정해 삭제(§ Step 12 §5 order-4의 교훈 적용).

### `manage.py test` 결과

```
Ran 145 tests in 0.48xs

OK
```

145개 전부 통과(테스트 개수 변화 없음 - 배지/박스 클래스 문자열 검증 테스트들의 **값**을 새 토큰 클래스로 갱신했을 뿐, 테스트 자체를 추가/삭제하지 않았다). `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음 — 모델/마이그레이션 변경 없음(이 전면 재디자인 전체를 통틀어 단 한 번도 없었다, 기능은 그대로라는 전제를 끝까지 지켰다).
