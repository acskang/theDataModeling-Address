> ⚠️ **이 문서는 대체됨(2026-07-29).** 이 문서가 확정한 디자인 토큰(gray 중립 + blue 주조색)은 `ui-design-system-v2-proposal.md`에서 참조 프로젝트(`theAddress`) 기반 팔레트/다크모드/네비 구조로 전면 재설계되었다. 이 문서는 v1 작업 이력(어떤 순서로/왜 그렇게 만들었는지)의 기록으로만 남겨 두고, 최신 디자인 기준은 v2 문서를 본다.

# UI 디자인 시스템 설계안 — Phase A (설계) → Phase B **전체 구현 완료** (2026-07-29, v1 — 대체됨)

지금까지 만든 화면(placeholder `/`, `dashboard`, `source_data` 3개, `address` 검색/상세 2개)은 전부 기능 구현 위주로만 진행되어 시각 디자인을 한 번도 통일해서 정비한 적이 없었다. 이 문서는 그 정비를 위한 디자인 시스템(토큰/공통 레이아웃/화면별 방향/작업 순서)을 설계하고(§0~§5, Phase A), 승인 후 §5의 작업 순서 1~5단계를 전부 구현했다(각 단계의 "구현 완료" 절 참고). 기존 화면의 기능·데이터 구조는 처음부터 끝까지 건드리지 않았다 — 순수 시각 정비였다.

**전체 진행 상황(2026-07-29 기준, §5 작업 순서 1~5 전부 완료)**

| 순서 | 범위 | 상태 |
|---|---|---|
| 1 | 공통 인프라(네비게이션, 디자인 토큰 확정) | 완료 |
| 2 | 홈 신규 제작 + placeholder `/dev/` 이동 | 완료 |
| 3 | 대시보드 정비(상태 배지, 폴링 표시) | 완료 |
| 4 | 원천파일관리 정비 + 배지 컴포넌트 파셜화 | 완료 |
| 5 | 주소검색/상세 정비(빈 상태 5종 재분류, 표시주소/원본필드 시각 구분) | 완료 |

5개 화면 전부(placeholder 이동분 포함 6개 라우트) Tailwind 재빌드 + Playwright 스크린샷으로 실제 렌더링을 확인했고, 그 과정에서 실제 버그 1건(여러 줄 `{# #}` 주석이 화면에 그대로 노출된 것, §3 구현완료 참고)과 프로젝트 전체 테스트 인프라 문제 1건(`MEDIA_ROOT` 격리 부재, 별도 후속 수정으로 해결)을 발견/수정했다.

## 0. 문서 위치 — `doc/frontend-ui-ux/`로 확정 (사용자 확인 완료)

요청 시 지정된 경로는 `doc/design/ui-design-system-proposal.md`였다. 그런데 `doc/dev-environment/environment.md` §8("문서 홈" 표)이 이미 `doc/frontend-ui-ux/`를 "Frontend web design, style, and UI/UX design documents"의 정식 위치로 지정해 뒀고, 이 폴더는 지금까지 한 번도 쓰인 적 없이 비어 있었다(제 메모리의 문서 디렉토리 컨벤션과도 일치). 이번 문서는 정확히 그 카테고리에 해당해 두 지침이 충돌했다 — "충돌 시 임의로 뒤집지 말고 명시할 것"이라는 이번 요청 자체의 지침에 따라 사용자에게 확인했고, **`doc/frontend-ui-ux/ui-design-system-proposal.md`(기존 컨벤션 그대로)로 확정**했다. 이 파일이 그 경로에 위치한 이유가 바로 이 절이다.

## 1. `environment.md` 프론트엔드 관례 재확인 — 그대로 유지, 요청 전제 1건 정정

### 1.1 라이브러리 로딩 방식(그대로 유지)

`environment.md` §6을 다시 확인했다 — 이번 설계안은 아래 표를 하나도 뒤집지 않는다.

| 라이브러리 | 로딩 방식 | 버전 고정 | 이번 설계안에서의 취급 |
|---|---|---|---|
| htmx | CDN(`unpkg.com`) | `htmx.org@2` | 그대로. 새 화면 정비도 기존 htmx 패턴(폴링 프래그먼트, `hx-get`/`hx-target`)만 재사용 |
| Alpine.js | CDN(`cdn.jsdelivr.net`) | `alpinejs@3` | 그대로. 현재 실사용처는 placeholder(`index.html`)의 카운터 데모뿐 — §4.1에서 이 데모의 거취를 다룬다 |
| ag-Grid | CDN(`cdn.jsdelivr.net`), Community | `ag-grid-community@32`(**@33+ 아님**) | 그대로. v33이 새 JS Theming API를 기본 강제해 지금 쓰는 레거시 CSS 테마 파일(`ag-grid.css`+`ag-theme-quartz.css`)과 충돌하기 때문(`theme: 'legacy'`를 강제로 지정해야 함) — 이 사유를 재확인했고 뒤집을 근거가 없다. 실사용처는 아직 placeholder뿐 — §5(작업 순서)에서 실제 화면 도입 여부를 별도 판단 대상으로 남긴다 |
| d3.js | CDN(`cdn.jsdelivr.net`) | `d3@7` | 그대로. 실사용처 없음(placeholder뿐) |
| Tailwind CSS | **아래 §1.2에서 정정** | — | — |

### 1.2 정정 — Tailwind는 "Play CDN"이 아니라 컴파일 빌드다(Tailwind v4)

요청 배경에 "Tailwind CDN(Play CDN) 사용 중"이라는 전제가 있었는데, 실제로 확인해 보니 **사실과 다르다.** `environment.md` §6도 이미 "Tailwind CSS | `django-tailwind` 앱(`theme`), npm/PostCSS로 컴파일"이라고 정확히 적어 뒀고, 이번에 실제 파일을 직접 열어 재확인했다:

- `theme/static_src/package.json` — `tailwindcss: ^4.1.11`, `@tailwindcss/postcss: ^4.1.11` (**Tailwind v4**, v3의 `tailwind.config.js` 기반 설정 방식이 아니라 CSS 네이티브 설정 방식으로 바뀐 버전)
- `theme/static_src/postcss.config.js` — `@tailwindcss/postcss` 플러그인으로 빌드
- `theme/static_src/src/styles.css` — `@import "tailwindcss";`로 시작(Play CDN의 `<script src="https://cdn.tailwindcss.com">` 방식이 전혀 아님)
- `templates/base.html`의 `{% tailwind_css %}` 태그는 이 빌드 결과물(`theme/static/css/dist/styles.css`, 컴파일된 정적 파일)을 링크하는 것이지, 브라우저에서 매번 CDN 스크립트를 실행하는 방식이 아니다
- 실제로 `tailwind.config.js` 파일 자체가 프로젝트 어디에도 없다 — Tailwind v4는 JS 설정 파일이 기본값이 아니라 CSS 파일 안의 `@theme { ... }` 블록으로 커스텀 토큰(색상/폰트/간격 등)을 정의하는 방식으로 바뀌었다

**따라서 "각 페이지 head에 인라인 스크립트로 tailwind.config를 주입"하는 방식은 애초에 이 프로젝트 구조와 맞지 않는다** — 그런 주입이 필요한 쪽은 Play CDN 방식이지, 지금 이 프로젝트가 쓰는 컴파일 빌드 방식이 아니다. 실제 커스터마이징 방법은 §2.5에서 다룬다. 이건 `environment.md`의 관례를 뒤집는 게 아니라(그 문서는 처음부터 정확했다), 이번 요청 배경 설명에 있던 전제 하나를 실제 파일 확인으로 바로잡은 것이다.

### 1.3 `base.html`의 block 구조(그대로 유지)

`title`/`extra_head`/`content`/`extra_scripts` 4개 block을 그대로 쓴다. §3에서 새 block을 추가할지도 검토하지만, 결론은 "추가하지 않는다"이다(§3.3).

## 2. 디자인 토큰

### 2.1 현재 상태 감사(audit) — 왜 정비가 필요한가

코드를 뒤집기 전에, 실제로 지금 어떤 색/크기가 쓰이고 있는지 `grep`으로 전수 조사했다(추측하지 않음). 발견한 불일치 4가지:

1. **중립 색 계열이 통일돼 있지 않다.** `templates/index.html`(placeholder)만 `slate` 계열(`text-slate-500/600/700/800`, `bg-slate-800`, `border-slate-200`)을 쓰고, `base.html`/`dashboard`/`source_data`/`address` 등 실제 기능 화면은 전부 `gray` 계열을 쓴다. `index.html`이 이 프로젝트에서 가장 먼저 만들어진 파일이라 그때만 다른 팔레트를 골랐던 것으로 보인다.
2. **`red` 색이 서로 다른 세 가지 의미로 겹쳐 쓰이고 있다**: (a) 파괴적 액션 버튼(`source_data`의 "실제 적재 실행" 버튼), (b) 확정된 에러 상태(`VALIDATION_FAILED`/`LOAD_FAILED`/`FAILED`의 상태 텍스트, 에러 메시지), (c) "응답없음(추정)" 고아 실행 경고(`is_possibly_orphaned`) — `dashboard`/`source_data` 양쪽 모두 이것도 그냥 `text-red-600`을 그대로 재사용하고 있다. (a)/(b)는 "위험/실패"라는 같은 의미 축이라 같은 색을 써도 무방하지만, (c)는 **"확정된 실패"가 아니라 "정체됐을 가능성이 있다는 추정"** 이라 성격이 다르다 — 지금은 이 둘을 화면에서 구분할 방법이 전혀 없다.
3. **`dashboard`의 상태 배지가 설계 의도와 다르게 구현돼 있다.** `dashboard-design-proposal.md` §1.3이 "0 (원천 미확보)처럼 **상태 배지**를 건수 옆에 노출"이라고 명시했지만, 실제 `_dashboard_body.html`을 보면 `<td class="p-2">{{ row.source_status }}</td>` — 배지 스타일(배경색/둥근 pill 등) 없이 그냥 일반 텍스트다. 기능은 설계대로 동작하지만 "배지"라는 시각적 약속은 아직 지켜지지 않은 상태 — 이번 정비의 실제 대상이 되는 구체적인 예다.
4. **제목 크기가 페이지마다 다르다.** `index.html`만 `<h1 class="text-3xl ...">`, 나머지(`dashboard`/`source_data`/`address`)는 전부 `<h1 class="text-2xl ...">`.

### 2.2 색상 팔레트

**중립(neutral) 스케일: `gray`로 통일한다(`slate` 폐기).** 근거: 실사용 화면 5개 중 4개가 이미 `gray`를 쓰고 있어 다수결로도 `gray`가 맞고, `slate`를 쓰는 유일한 파일(`index.html`)은 애초에 §4.1에서 내용이 교체될 placeholder라 이번 정비로 자연스럽게 사라진다.

**시맨틱 색상 5종을 정의하고, 이 프로젝트에 이미 존재하는 모든 상태 어휘를 여기 매핑한다.** 새 색상 축을 발명하지 않고 지금 실제로 쓰이는 조합(`blue`/`gray`/`green`/`red`, 그리고 지금까지 안 쓰인 `amber`)만 시맨틱 역할에 맞게 재배치했다.

| 역할 | Tailwind 톤 | 의미 | 적용 대상(기존 상태 어휘 매핑) |
|---|---|---|---|
| **Primary**(주조) | `blue-600` / hover `blue-700` | 주요 액션·링크 | 검색/업로드/확정 버튼, 모든 본문 링크 — 이미 일관되게 쓰이고 있어 그대로 채택 |
| **Neutral action**(보조 액션) | `gray-600` / hover `gray-700` | 약한/보조 액션 | dry-run 실행, 로그 다운로드 버튼 — 이미 일관됨, 그대로 채택 |
| **Success**(성공/정상) | `green-600` 텍스트, `green-50`/`green-100` 배경 | 완료·정상 상태 | `SourceStatus.operational`("정상 운영"), `UploadStatus.VALIDATED`/`LOADED`, `RunStatus.SUCCESS`, `Address`/`Building`/`RoadName`의 `is_active=True`("유효") |
| **Neutral status**(중립 상태) | `gray-500` 텍스트, `gray-100` 배경 | 문제는 아니지만 "아직" 상태 | `SourceStatus.source_unconfirmed`("원천 미확보"), `SourceStatus.no_dataset_mapping`("매핑 없음"), `UploadStatus.UPLOADED`(막 업로드됨), `is_active=False`("폐지" — **에러가 아니라 정상적인 생애주기 상태이므로 빨강을 쓰지 않는다**, §2.1에서 지적한 red 남용을 줄이는 방향과도 일치) |
| **Warning**(주의·확인 필요) | `amber-600` 텍스트, `amber-50`/`amber-100` 배경(**신규 도입 — 지금까지 이 프로젝트 어디서도 amber를 쓴 적이 없어 다른 색과 충돌 없음**) | 에러는 아니지만 사람이 살펴봐야 함 | `SourceStatus.loader_missing_dependency`("로더 미구현"), `SourceStatus.loader_exists_ui_blocked`("UI 차단"), **`is_possibly_orphaned`("응답없음 추정") — §2.1에서 지적한 대로 `FAILED`(확정 실패)와 분리** |
| **Danger**(실패·파괴적 액션) | `red-600` / hover `red-700` | 확정된 실패, 되돌리기 어려운 액션 | `UploadStatus.VALIDATION_FAILED`/`LOAD_FAILED`, `RunStatus.FAILED`, "실제 적재 실행" 버튼, 폼 검증 에러 문구 — 상태와 액션이 같은 색을 공유하는 건 이 프로젝트에 문제였던 적이 없어(§2.1의 실제 문제는 FAILED와 orphaned의 혼동이었지, 버튼과 상태 텍스트의 혼동이 아니었다) 그대로 둔다 |

**진행 중(in-progress) 상태는 별도 색상 대신 중립 배지 + 애니메이션 아이콘으로 표현한다.** `UploadStatus.VALIDATING`/`LOADING`, `RunStatus.RUNNING`이 대상이다. `blue`(Primary)를 진행 중 상태에도 쓰면 "버튼/링크"와 "지금 실행 중인 상태"가 같은 색이 되어 화면에서 "이게 클릭 가능한 요소인지 상태 표시인지" 헷갈릴 수 있다고 판단해 제외했다 — 대신 **`gray-100` 배지 + 작은 spinner 아이콘**(순수 CSS `animate-spin` 유틸리티, Tailwind 기본 제공이라 추가 의존성 없음)으로 "지금 움직이고 있다"는 걸 색이 아니라 애니메이션으로 전달한다. `_status_fragment.html`이 어차피 3초마다 폴링하며 이 상태를 다시 그리므로, 스피너가 자연스럽게 "살아있는 화면"이라는 인상과 맞아떨어진다.

### 2.3 타이포그래피

| 용도 | 클래스 | 적용 규칙 |
|---|---|---|
| 페이지 제목(h1) | `text-2xl font-bold` | **`index.html`의 `text-3xl`을 버리고 나머지 4개 화면에 이미 정착된 `text-2xl`로 통일**(§2.1 지적사항 4 해소) |
| 섹션 제목(h2, 카드 안) | `text-lg font-bold` 또는 `font-bold`(기존 관례대로 크기 생략 허용) | 기존 화면들이 이미 대부분 `font-bold`만 쓰고 있어(예: "표시 주소", "원천파일 목록" 등) 그대로 규칙화 |
| 본문 | 기본(`text-base`, 클래스 생략) 또는 `text-sm` | 표 안 데이터/설명문은 `text-sm`, 일반 문단은 기본 크기 |
| 캡션/각주 | `text-xs text-gray-400` | `address/detail.html`의 "표시 주소"/"원본 필드" 섹션에 이미 도입한 `※ ...` 각주 패턴(지난 스텝에서 만든 것)을 프로젝트 전체의 표준 각주 컴포넌트로 승격한다 |
| 빈 상태 안내문 | `text-gray-500` | 이미 전 화면에서 일관되게 쓰이고 있음(추가 정비 불필요, 규칙으로만 명문화) |

### 2.4 공통 컴포넌트 스타일 규칙

기존 화면들에서 이미 반복되고 있는 조합을 그대로 "컴포넌트"로 명문화한다 — 새로 발명하지 않는다.

| 컴포넌트 | 클래스 조합 | 비고 |
|---|---|---|
| 카드 | `bg-white shadow rounded p-4`(목록 사이 간격이 필요하면 `mb-4`/`mb-6`) | 전 화면에서 이미 100% 일관되게 쓰임 — 그대로 |
| 버튼(Primary) | `bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700` | 작은 버튼은 `px-3 py-1`(기존 관례상 크기 두 단계가 이미 혼재 — 폼 제출 버튼은 `px-4 py-2`, 표/카드 안 인라인 버튼은 `px-3 py-1`로 구분해 규칙화) |
| 버튼(Neutral) | `bg-gray-600 text-white px-3 py-1 rounded hover:bg-gray-700` | |
| 버튼(Danger) | `bg-red-600 text-white px-3 py-1 rounded hover:bg-red-700` | |
| 상태 배지(신규 컴포넌트화) | `inline-block px-2 py-0.5 rounded-full text-xs font-medium` + §2.2의 역할별 텍스트/배경 조합 | 지금까지 어떤 화면에도 pill 형태 배지가 없었다 — §2.1 지적사항 3(dashboard의 배지 미구현)을 포함해 이번에 처음 표준화 |
| 표 | `w-full text-left`, 헤더 행 `bg-gray-100`, 바디 행 `border-t`(클릭 가능하면 `hover:bg-gray-50`) | 전 화면 일관 — 그대로 |
| 빈 상태 문구 | `text-gray-500`(표 안이면 `<td colspan=".." class="p-2 text-gray-500">`) | 그대로 |
| 각주 | `text-xs text-gray-400`, `※`로 시작 | §2.3 참고, `address/detail.html`에서 이미 실사용 중인 패턴을 승격 |

**Django 커스텀 템플릿태그/필터로 컴포넌트를 추출하지 않는다.** 배지 하나(`{% badge status %}` 같은)를 만들 수도 있었지만, 지금 화면 개수(5개 미만)와 상태 어휘 종류(위 표의 5개 역할)로는 클래스 조합을 각 템플릿에 직접 반복해도 유지보수 부담이 크지 않다고 판단했다 — "근거 없이 먼저 정교화하지 않는다"는 이 프로젝트의 반복된 원칙과 같은 이유. 화면이 더 늘어나 반복이 실제로 부담이 되면 그때 `{% include %}` 부분 템플릿이나 템플릿태그 도입을 재검토한다(§범위 밖).

### 2.5 Tailwind 커스터마이징 주입 방법 — CSS 네이티브 `@theme`(Tailwind v4)

§1.2에서 정정한 대로, 이 프로젝트의 Tailwind는 v4 컴파일 빌드이므로 커스텀 토큰은 **`theme/static_src/src/styles.css`에 `@theme { ... }` 블록을 추가**하는 방식으로 주입한다(각 페이지 `<head>`에 인라인 스크립트를 넣는 방식이 아니다). 예시(설계 예시일 뿐, 이번 스텝에서 실제로 작성하지 않음):

```css
@import "tailwindcss";

@theme {
  --color-status-success: var(--color-green-600);
  --color-status-warning: var(--color-amber-600);
  --color-status-danger: var(--color-red-600);
  --color-status-neutral: var(--color-gray-500);
}

@source "../../../**/*.{html,py,js}";
```

다만 §2.2의 색상 팔레트는 Tailwind 기본 팔레트(`blue`/`gray`/`green`/`amber`/`red`)의 기존 유틸리티 클래스(`bg-green-600` 등)만으로 전부 표현되므로, **Phase B에서 이 `@theme` 커스터마이징이 실제로 필요할지는 별개 문제다** — 위 시맨틱 이름(`status-success` 등)을 별칭으로 두면 "이 색이 왜 이 색인지"가 클래스 이름에서 더 분명해지는 장점은 있지만, 기본 팔레트 클래스를 직접 쓰는 것보다 한 단계 간접이 늘어난다는 단점도 있다. **이번 설계에서는 결정하지 않고 Phase B 착수 시 판단하도록 열어 둔다**(범위 밖). 커스터마이징을 하게 되면 `manage.py tailwind start`(watch)/`manage.py tailwind build`(배포용)가 이미 있는 파이프라인 그대로 새 CSS를 반영한다 — 별도 빌드 스텝 추가가 필요 없다.

## 3. `base.html` 개선안

### 3.1 네비게이션

| 항목 | 내용 |
|---|---|
| 링크 | 홈(`/`) · 대시보드(`/dashboard/`) · 원천파일관리(`/source-files/`) · 주소검색(`/addresses/`) — 4개, 지금 실제로 존재하는 라우트와 정확히 일치 |
| 위치 | `<body>` 시작 직후, `{% block content %}` **밖**(base.html 자체에 하드코딩) — 4개 링크가 고정돼 있고 앱마다 다른 네비게이션이 필요할 이유가 없어(dashboard/source_data/address 전부 이 4개를 공유) 새 block으로 감쌀 이유가 없다(§3.3) |
| 활성 링크 표시 | `request.path`(또는 `request.resolver_match.app_name`) 비교 — `TEMPLATES[0].OPTIONS.context_processors`에 `django.template.context_processors.request`가 이미 등록돼 있어(`settings.py` 확인, 새 설정 불필요) 템플릿에서 바로 `{% if request.path == '/dashboard/' %}` 식으로 쓸 수 있다. `address` 앱처럼 하위 경로(`/addresses/<id>/`)가 있는 경우는 `request.resolver_match.app_name == 'address'` 비교가 더 정확하다(경로 문자열 완전일치보다 하위 페이지에서도 계속 활성 표시됨) |
| 홈 링크 라벨 | 프로젝트명("theDataModeling-Address") 또는 "홈" — Phase B에서 실제 홈 화면 문구와 맞춰 확정(사소한 문구 선택이라 이번 설계에서 강하게 고정하지 않음) |

### 3.2 반응형 여부 — 최소한만, 우선순위 낮음

이 프로젝트는 "관리자 전용 내부 도구"(source-file-management-design-proposal.md §1.4에서 이미 이렇게 규정)이자 로컬 개발 환경에서만 쓰는 성격이 강하다 — 외부 사용자가 모바일 브라우저로 접근할 시나리오가 사실상 없다. **본격적인 모바일 대응(햄버거 메뉴, 별도 모바일 네비게이션 등)은 우선순위를 낮춘다.** 다만 지금도 이미 `address/search.html`의 검색 폼이 `grid-cols-1 md:grid-cols-5`로 최소한의 반응형을 쓰고 있으므로, 그 수준(좁은 화면에서 표가 가로 스크롤되거나 폼이 1열로 접히는 정도의 Tailwind 브레이크포인트 유틸리티)은 유지한다 — "아예 신경 안 씀"과 "본격 대응" 사이의 중간값으로, 추가 비용이 거의 없는 선에서만 깨지지 않게 한다.

### 3.3 block 구조 변경 여부 — 변경하지 않는다

새 block(예: `{% block breadcrumb %}`, `{% block nav %}`)을 추가할지 검토했으나, **추가하지 않기로 결정한다.** 네비게이션은 §3.1대로 고정 링크 4개라 페이지마다 달라질 이유가 없고(block으로 만들어 오버라이드할 대상이 없음), breadcrumb도 지금 화면 깊이가 얕아서(목록→상세 2단이 전부) `<a href="...">← 목록으로</a>` 형태의 기존 back-link 관례로 충분하다고 판단한다. `title`/`extra_head`/`content`/`extra_scripts` 4개를 그대로 유지한다(§1.3).

## 4. 화면별 정비 방향

### 4.1 홈(신규)

**Placeholder(`templates/index.html`)의 거취: 완전 삭제하지 않고 `/dev/wiring-check/`로 이동한다.** 근거: Tailwind+htmx+Alpine+ag-Grid+d3 배선이 실제로 살아있는지 한눈에 확인하는 기능 자체는 개발 중 계속 유용하다(예: npm 재설치, CDN 버전 교체, `manage.py tailwind build` 이후 "정말 다 붙어 있나" 확인 용도) — 이 프로젝트가 이미 이런 종류의 개발 전용 엔드포인트(`/htmx-ping/`)를 별도로 두고 있던 선례와도 맞는다.

- URL: `index.html`을 렌더링하던 `/` 라우트를 `/dev/wiring-check/`로 옮기고, 함께 쓰이던 `/htmx-ping/`도 `/dev/htmx-ping/`으로 같이 옮긴다 — 지금은 최상위 경로(`/htmx-ping/`)에 홀로 떨어져 있는데, 유일한 호출자(`index.html`)가 `/dev/` 하위로 옮겨가면 그 호출자와 떨어진 곳에 남을 이유가 없다.
- 새 앱을 만들지 않는다 — 지금처럼 `theDataModeling_Address/urls.py`에 인라인 함수 뷰(`htmx_ping`)와 `TemplateView`로 그대로 두되 경로만 `/dev/` 프리픽스로 옮긴다. 뷰 2개짜리 기능을 위해 앱을 새로 만드는 건 이 프로젝트가 `dashboard`/`source_data`를 분리할 때 썼던 "실제 책임이 다를 때만 분리한다"는 기준에 못 미친다.
- 페이지 콘텐츠/기능 자체(Alpine 카운터, htmx ping, ag-Grid 데모 그리드, d3 원 하나)는 **그대로 유지** — 시각 정비 대상이 아니라 그대로 옮기기만 한다(순수 URL 이동).

**`/`는 실제 홈 화면으로 교체한다.** 구성:
- 프로젝트 소개 — 지금 실제로 구현된 것만 근거로 간결하게(이 프로젝트가 Phase 1~7의 장기 비전을 갖고 있다는 건 `doc/biz-concept-gpt.md`에 있지만, 홈 화면 소개문에 아직 안 만든 Phase 2~7까지 앞서 홍보하듯 적으면 실제 상태와 어긋난다 — "주소 도메인 모델링(법정동/도로명/도로명주소/건물/상세주소) + ETL 파이프라인"이라는, 지금 실제로 존재하는 범위로 한정)
- 3개 핵심 화면 진입점을 카드로: 대시보드(`/dashboard/`, "모델별 데이터 현황과 ETL 실행 로그"), 원천파일관리(`/source-files/`, "원천파일 업로드·검증·적재 실행"), 주소검색(`/addresses/`, "도로명/건물번호로 주소 검색")
- 각 카드는 §2.4의 카드 컴포넌트(`bg-white shadow rounded p-4`) + 클릭 시 해당 라우트로 이동하는 링크
- `TemplateView`로 계속 충분하다(카드 3개는 정적 텍스트+URL이라 동적 컨텍스트가 필요 없음) — 커스텀 뷰 함수로 바꿀 이유 없음

### 4.2 대시보드

- §2.2/§2.4의 상태 배지 컴포넌트를 "모델별 데이터 현황" 표의 "상태" 열(`row.source_status`)에 적용 — 지금 plain text인 것을 pill 배지로(§2.1 지적사항 3 해소)
- "ETL 실행 로그" 목록의 `RunStatus`(`RUNNING`/`SUCCESS`/`FAILED`)도 같은 배지 컴포넌트로 통일 — `RUNNING`은 §2.2의 "진행 중" 규칙(중립 배지+스피너)
- `is_possibly_orphaned`(⚠ 응답없음 추정)를 `FAILED`와 다른 색(Warning/amber)으로 분리 — §2.2에서 확정한 원칙을 여기 실제 적용
- 기존 표/카드 레이아웃, 폴링 로직(`hx-trigger="load delay:3s"`), 페이지네이션은 변경하지 않는다(순수 시각 정비)

### 4.3 원천파일관리

- 목록(`upload_list.html`)의 `UploadStatus`(7종)에 §2.2 매핑대로 배지 적용 — 지금은 `{{ upload.get_status_display }}`가 순수 텍스트
- "⚠ 응답없음(추정)" 배지도 대시보드와 동일한 Warning 색으로 통일(지금은 두 화면 다 `text-red-600`로 따로 하드코딩돼 있어 한쪽만 고치면 다른 쪽과 어긋날 위험이 있다 — 배지 컴포넌트를 §2.4처럼 명문화해 두 화면이 같은 규칙을 따르게 한다)
- 상세(`upload_detail.html`)의 "데이터셋 확인/수정" 폼, "로더 실행" 버튼(dry-run=Neutral, 실제 적재=Danger)에 §2.4 버튼 컴포넌트 적용 — 지금 이미 거의 일치하지만(dry-run이 `bg-gray-600`, 실제 적재가 `bg-red-600`) 명문화된 규칙으로 재확인
- `_status_fragment.html`의 폴링 영역에 §2.2의 진행 중 스피너 적용
- Django `messages` 프레임워크 렌더링(`upload_detail.html`의 성공/에러 메시지)도 §2.2 Success/Danger 색과 맞춘다(지금은 `bg-green-100 text-green-700`/`bg-red-100 text-red-700`로 이미 거의 일치 — 그대로 확정)
- 업로드 폼(`upload_form.html`)은 이미 §2.4 카드/버튼 규칙과 거의 일치 — 큰 변경 없음

### 4.4 주소검색/상세

- 검색 폼(`search.html`)의 "도로명 데이터가 아직 적재되지 않았습니다" 배너를 §2.2 Neutral status 색으로(지금은 `bg-yellow-50`/`border-yellow-300`/`text-yellow-800` — 이 프로젝트에 `yellow`가 여기 한 곳에서만 쓰이고 있어, §2.2가 새로 정의한 `amber`(Warning)과 헷갈리기 쉽다. 다만 이 배너는 "확인 필요한 문제"라기보다 "아직 데이터가 없다"는 안내이므로 Warning(amber)이 아니라 **Neutral status(gray)**로 재분류하는 게 맞다고 판단 — 대시보드가 이미 같은 의미("원천 미확보")를 회색 계열로 다루기로 한 것과 일관성을 맞춘다)
- 검색 결과 목록의 "상태"(유효/폐지) 열에 §2.2 배지 적용(Success/Neutral)
- 상세 화면의 **"표시 주소"/"원본 필드" 두 섹션을 시각적으로도 명확히 구분** — 지금은 둘 다 똑같은 흰 카드(`bg-white shadow rounded p-4`)라 각주 문구(`※ ...`)를 안 읽으면 구분이 안 된다. 정비 방향: "표시 주소" 섹션은 그대로 두고(사용자가 가장 먼저/자주 보는 정보라 튀지 않게), **"원본 필드" 섹션에 은은한 시각적 표식(예: 좌측 얇은 `border-l-4 border-gray-300`, 배경을 `bg-gray-50`로 살짝 낮추기, 섹션 제목 옆에 작은 "디버그" 라벨)을 추가**해 "이건 원본 데이터 확인용이지 대표 표기가 아니다"를 각주를 읽지 않아도 알 수 있게 한다 — 두 섹션의 **데이터/로직은 전혀 바꾸지 않는다**(지난 스텝에서 이미 서비스 재사용으로 정리한 부분, 이번엔 순수 스타일만)
- "매칭되는 건물"/"지번" 섹션의 5가지 빈 상태 문구(검색 전/원천 미확보/결과 없음/지번 보류/건물 미확보·매칭없음)를 전부 §2.4의 빈 상태 규칙(`text-gray-500`)으로 통일 확인 — 이미 대부분 일치, 배너 형태가 필요한 것("원천 미확보" 계열)만 §2.2 Neutral status 카드로 승격
- htmx 시군구 cascading select(`sigungu-options`)는 시각 변경 없음(단순 `<select>` 옵션 교체라 스타일링 대상이 거의 없음)

## 5. 작업 순서 제안

한 번에 다 고치지 않고, 검증 가능한 단위로 나눠 진행할 것을 제안한다. 각 단계마다 "코드 수정 → 기존 `manage.py test` 재실행 → 필요시 수동 `runserver` 확인 → 이 문서의 구현완료 절 갱신"을 반복한다.

| 순서 | 범위 | 검증 포인트 |
|---|---|---|
| 1 | **공통 인프라**: `base.html`에 네비게이션 추가(§3.1), §2.2~§2.4의 배지/버튼/각주 컴포넌트를 실제 CSS 클래스 조합으로 확정 | 기존 5개 화면이 네비게이션 추가만으로 깨지지 않는지(레이아웃 확인). 이 단계는 아직 각 화면 내부를 안 고치므로 리스크가 가장 작음 |
| 2 | **홈 신규 제작 + placeholder 이동**(§4.1) | `/` 새 홈 페이지, `/dev/wiring-check/`·`/dev/htmx-ping/`으로 이동한 placeholder가 기존과 동일하게 동작하는지(Alpine/htmx/ag-Grid/d3 데모 전부 재확인) |
| 3 | **대시보드 정비**(§4.2) | 상태 배지 색이 §1.2 표(`operational` 3건/`source_unconfirmed` 등)와 일치하는지 실제 dev DB 기준으로 육안 확인. 문구 자체는 안 바꾸므로 기존 `dashboard/tests.py`는 그대로 통과해야 함(주의: 배지 클래스 추가는 `assertContains`가 보는 텍스트를 안 바꾸는 한 안전) |
| 4 | **원천파일관리 정비**(§4.3) | `UploadStatus` 7종 + `RunStatus` 3종 + orphaned 배지가 실제 업로드 흐름에서 올바르게 갈아끼워지는지, 진행 중 스피너가 폴링 중 실제로 보이는지 |
| 5 | **주소검색/상세 정비**(§4.4) | "표시 주소"/"원본 필드" 시각 구분이 실제로 눈에 띄는지, 5가지 빈 상태 문구가 전부 통일된 스타일로 보이는지 |

각 단계는 독립적으로 승인받고 진행한다(이 프로젝트가 지금까지 지켜온 "설계 확정 → 사용자 확인 → 구현"의 스텝 분리 원칙과 동일). 순수 CSS class 변경은 화면에 보이는 한국어 문구 자체를 바꾸지 않는 한 기존 `assertContains` 기반 테스트를 깨뜨리지 않는다 — 다만 §4.4의 "원천 미확보" 배너를 yellow→gray로 재분류하는 것처럼 **색상 클래스가 바뀌는 경우에도 문구는 그대로 유지**해 테스트 안전성을 지킨다.

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 템플릿/CSS 코드 수정~~ — §5 순서 1~5 전부 구현 완료(아래 "구현 완료" 섹션들 참고). **이 문서의 Phase B는 이것으로 종료.**
- ~~Django 커스텀 템플릿태그/필터로 배지 등 컴포넌트 추출 여부(§2.4)~~ — §5 순서 4에서 `{% include %}` 파셜(`templates/components/_status_badge.html` 등 3개)로 해결됨. 커스텀 템플릿태그(Python 코드)까지는 여전히 안 씀 - `{% include %}` 수준으로 충분했음
- ~~source_data 테스트가 `manage.py test` 실행마다 `data/uploads/`에 물리 파일을 누적시키는 문제~~ — 별도 스텝(2026-07-29)에서 해결됨. `theDataModeling_Address/test_utils.py`의 `MediaIsolatedTestCase`(3개 앱 테스트에 적용) + 기존 누적분 835개 정리, 상세 근거는 `doc/design/source-file-management-design-proposal.md` "후속 수정" 절 참고
- `@theme` CSS 커스텀 색상 별칭 도입 여부(§2.5) — Phase B 착수 시 판단
- ag-Grid/d3.js를 실제 기능 화면(검색 결과 목록 등)에 도입할지 — 이번 정비는 기존 서버 렌더 `<table>`을 유지한 채 스타일만 다듬는 범위이며, `address-search-design-proposal.md` §3.2가 이미 "결과 규모가 실제로 커지면 재검토"로 남겨 둔 판단을 다시 열지 않는다
- 본격적인 모바일 반응형 대응(§3.2) — 내부 도구 성격상 낮은 우선순위로 유지, 필요성이 실제로 제기되면 재검토
- 홈 화면에 `doc/biz-concept-gpt.md`의 장기 비전(Phase 2~7) 소개를 넣을지 — 지금은 구현된 범위로만 한정, 실제로 Phase 2 이상이 구현되기 시작하면 재검토

## 구현 완료 — §5 순서 1(공통 인프라) (2026-07-29)

### 생성/수정된 파일

- `templates/base.html` — 네비게이션 추가(§3.1). `<body>` 시작 직후, `{% block content %}` 밖에 하드코딩. 홈 링크는 `{% url 'index' %}`(라벨: 프로젝트명 — §4.1에서 실제 홈 화면이 만들어지면 문구 재검토), 나머지 3개는 `request.resolver_match.app_name` 비교로 활성 링크 강조(`text-blue-600 font-semibold` vs `text-gray-600 hover:text-blue-600`). 설계안 §3.1을 그대로 따랐고 편차 없음.
- `theme/static/css/dist/styles.css` — **재빌드**(아래 "예상 밖 발견" 참고). 코드가 아니라 빌드 산출물이라 별도 코드 리뷰 대상은 아니지만, 이번 스텝의 핵심 수정이라 기록.

### §2.2~§2.4 "배지/버튼/각주 컴포넌트를 CSS 클래스 조합으로 확정" — 별도 코드 산출물 없음(의도된 것)

이번 스텝 설명에 "컴포넌트를 실제 CSS 클래스 조합으로 확정"이 포함돼 있었지만, 실제로 새로 만든 파일이나 코드는 없다 — **의도적인 결정**이다. §2.4에서 이미 "Django 커스텀 템플릿태그/필터나 `{% include %}` 부분 템플릿으로 추출하지 않는다"고 확정해 뒀고(화면 5개 미만, 상태 어휘도 5역할 정도라 반복 비용이 아직 낮다는 판단), 그렇다면 "확정"이 가리키는 실체는 이 설계 문서의 §2.2~§2.4 표 자체다 — 거기 적힌 클래스 조합이 곧 소스오브트루스이고, §5의 3~5단계에서 각 화면에 그 문자열을 그대로 옮겨 적는 것이 실제 적용이다. `base.html`은 배지/버튼을 직접 렌더링하는 곳이 아니라서(자체 콘텐츠가 없음) 이 단계에서 배지/버튼 관련 코드가 생길 자리가 애초에 없었다.

### 예상 밖 발견 — Tailwind CSS가 프로젝트 시작 이후 한 번도 재빌드되지 않았다

네비게이션을 추가한 뒤 육안 확인을 위해 `runserver`로 직접 렌더링해 보기 전에, 먼저 `theme/static/css/dist/styles.css`에 새 클래스(`gap-6`/`px-6`/`font-semibold` 등)가 실제로 컴파일돼 있는지 `grep`으로 확인하는 과정에서 발견했다:

- `styles.css`의 mtime이 **2026-07-28 00:11**로, `dashboard`/`source_data`/`address` 템플릿이 전부 만들어지기 **전**이었다(비교: `dashboard/templates/dashboard/index.html`은 2026-07-29 00:28 등).
- 파일 내용도 django-tailwind가 앱 생성 시 기본으로 넣어 주는 스텁 그대로였다(`.container`/`.font-serif`/`.h-screen`/`.text-5xl`/`.text-black` 등 18개 규칙, 5.5KB) — `bg-white`/`shadow`/`rounded`/`text-blue-600` 같은, 지금까지 만든 모든 실제 화면이 실제로 쓰고 있는 클래스는 단 하나도 없었다.
- 즉 **이번 스텝 이전까지 `dashboard`/`source_data`/`address`의 모든 화면이 실제 브라우저에서는 사실상 스타일이 전혀 적용되지 않은 채(카드/표/배지/버튼 등 모든 시각 요소가 no-op) 렌더링되고 있었다.** 지난 스텝들에서 `curl`로 했던 확인은 전부 HTML 마크업/문구 존재 여부만 검증한 것이라(예: `assertContains`, `sed`로 특정 태그 추출) 이 문제를 잡아내지 못했다 — 이번이 이 프로젝트에서 처음으로 실제 렌더링 결과를 스크린샷으로 확인한 시도였고, 그래서 처음 발견됐다.
- **원인은 파악하지 못했다**(과거 세션에서 `manage.py tailwind build`를 왜 안 돌렸는지, 혹은 돌렸다가 뭔가로 되돌아갔는지는 알 수 없음) — 추측하지 않고 사실만 기록한다.

**조치**: `manage.py tailwind build`로 전체 재빌드(13,939 bytes, 실사용 클래스 전부 포함되는 것 확인) + 이번 세션의 남은 §5 진행(2~5단계) 동안 클래스 누락이 재발하지 않도록 `manage.py tailwind start`(watch 모드)를 백그라운드로 띄워 둠. **이후 세션에서 이 프로젝트를 다시 열 때는 watch 모드가 꺼져 있을 수 있으니, 템플릿에 새 Tailwind 클래스를 쓸 때마다 `manage.py tailwind build`(또는 `start`)를 반드시 같이 확인할 것** — 이번에 발견된 문제가 이 습관 하나의 부재로 몇 스텝 동안 조용히 누적된 것이었다.

### 검증

- `manage.py test` 106개 전부 통과(네비게이션 추가는 순수 마크업 추가라 기존 `assertContains` 검사와 충돌 없음).
- Playwright(시스템 chromium)로 재빌드 이후의 `/`, `/dashboard/`, `/addresses/`를 실제 스크린샷으로 확인 — 네비게이션이 4개 링크로 렌더링되고, 각 페이지에서 해당 링크가 `text-blue-600 font-semibold`로 정확히 강조되는 것을 확인(`/dashboard/`→대시보드, `/addresses/`→주소검색, `/`→아무 링크도 강조 안 됨, 설계대로). `/addresses/2/`(상세, 임시로 dev DB에 1건 넣었다가 확인 후 삭제)에서도 `request.resolver_match.app_name`이 하위 경로에서도 정확히 `'address'`로 유지되어 "주소검색"이 계속 강조되는 것을 확인 — §3.1이 `request.path` 완전일치 대신 `app_name` 비교를 추천한 이유가 실제로 유효함을 확인.
- 재빌드 전/후 스크린샷을 비교하지는 않았다(재빌드 전 상태를 남겨 두지 않고 바로 고쳤음) — 다만 재빌드 전 `styles.css`가 18개 규칙짜리 스텁이었다는 사실 자체가 "고치기 전에는 전혀 안 보였을 것"이라는 근거로 충분하다고 판단.

### `manage.py test` 결과

```
Ran 106 tests in 0.325s

OK
```

기존 106개 그대로(신규 테스트 없음 — 네비게이션은 모든 페이지에 동일하게 추가되는 것이라 기존 화면별 테스트가 이미 간접적으로 커버함, 별도 네비게이션 전용 테스트를 새로 추가하지는 않았다). `manage.py check` 이상 없음, 모델/마이그레이션 변경 없음.

## 구현 완료 — §5 순서 2(홈 신규 제작 + placeholder 이동) (2026-07-29)

### 생성/수정/삭제된 파일

- `templates/home.html`(신규) — `/`의 새 홈 화면
- `templates/dev/wiring_check.html`(신규, `templates/index.html`의 내용을 그대로 옮김) / `templates/index.html`(삭제 — 이동이라 원본은 남기지 않음)
- `theDataModeling_Address/urls.py` — `/`가 `home.html`을 렌더링하도록 변경, `/dev/wiring-check/`(신규)·`/dev/htmx-ping/`(신규, 기존 `/htmx-ping/`을 대체)를 추가하고 옛 최상위 `/htmx-ping/` 경로는 제거
- `theDataModeling_Address/tests.py`(신규 파일) — 이 프로젝트에 처음 생기는 "앱 없는" 프로젝트 레벨 테스트 파일
- `doc/frontend-ui-ux/ui-design-system-proposal.md` — 이 절

### 홈 화면(`home.html`)

설계안 §4.1 그대로 — 소개 문단(행안부 주소기반산업지원서비스 데이터를 정규화 모델로 적재/관리한다는 현재 실제 구현 범위만, Phase 2~7 비전 언급 없음) + 3개 진입 카드(대시보드/원천파일관리/주소검색). 카드는 ①에서 확정한 카드 컴포넌트(`bg-white shadow rounded p-4`)를 그대로 재사용하되, 카드 전체가 클릭 가능한 링크라는 점을 반영해 `hover:shadow-md transition-shadow`를 추가했다 — ①의 §2.4에는 없던 조합이지만 기존 "표 행은 `hover:bg-gray-50`, 버튼은 `hover:bg-*-700`"과 같은 축(호버 시 상태 변화로 클릭 가능함을 알림)의 자연스러운 확장이라 새 컴포넌트로 분류하지 않고 카드 컴포넌트의 "링크형" 변형으로 취급했다. `<h1>`은 ①/§2.3에서 정한 `text-2xl font-bold`를 그대로 따름(옛 placeholder의 `text-3xl`을 반복하지 않음).

### placeholder 이동

①(공통 인프라) 단계에서는 이동을 진행하지 않았으므로 이번이 실제 이동이다. `templates/index.html` → `templates/dev/wiring_check.html`(내용은 동일, 유일한 편차는 아래), URL은 `/` → `/dev/wiring-check/`, `/htmx-ping/` → `/dev/htmx-ping/`. `htmx_ping` 뷰 함수(`urls.py`에 인라인 정의)는 이름도 코드도 그대로이고 매핑되는 경로만 바뀌었다 — 설계안이 예상한 대로 새 앱을 만들지 않았다.

**작은 편차 1건(허용 범위로 판단, 문서화)**: 이동하면서 `wiring_check.html` 안의 `slate` 계열 클래스(`text-slate-600` 등 4곳)를 `gray` 계열로 바꿨다 — "하지 말 것" 목록의 "dashboard/source_data/address 화면에 스타일 적용" 제외 대상에 이 placeholder는 해당하지 않고, ①의 §2.1 감사에서 이미 "이 파일만 `slate`를 쓰고 있어 통일 필요"로 지목해 둔 항목이라 파일을 어차피 만지는 김에 함께 정리했다. 문구/기능/구조는 전혀 바꾸지 않았다.

### [필수 검증 절차] 수행 결과

1. **빌드 최신 상태 확인**: ①에서 띄워 둔 `manage.py tailwind start`(watch 모드)가 계속 살아있었고, `styles.css` mtime(13:16:11)이 `home.html`/`wiring_check.html`/`urls.py`(13:15~13:16대) 전부보다 늦은 것을 `stat`으로 확인 — 새로 쓴 클래스(`hover:shadow-md`, `transition-shadow`, `max-w-5xl`, `md:grid-cols-3`) 전부 `grep`으로 컴파일된 CSS 안에 실재함을 확인했다(①에서 남긴 "재발 방지 체크리스트"를 실제로 적용한 첫 사례).
2. **Playwright 스크린샷**: 시스템 chromium으로 `/`(새 홈)과 `/dev/wiring-check/`(이동한 placeholder)를 각각 캡처. 홈 화면은 네비게이션 + 소개문 + 3개 카드가 설계안 그대로(가로 3열 그리드, 각 카드 제목/설명) 렌더링되는 것을 확인했고, `/`가 4개 네비 링크 중 어느 것도 활성 표시하지 않는 것도 확인(설계상 맞음 — 홈은 `app_name` 비교 대상 3개 앱 중 어디에도 속하지 않음). `/dev/wiring-check/`도 카드 스타일 그대로 유지된 채 렌더링되는 것을 확인.
3. **기능 회귀 확인(스크린샷 이상)**: Playwright로 `/dev/wiring-check/`에서 실제로 "ping server" 버튼과 Alpine 카운터 버튼을 클릭해, htmx가 "pong (htmx OK)"를 정상적으로 반환하고 Alpine 카운터가 "clicked 1 times"로 바뀌는 것까지 확인 — URL 이동이 기능을 깨지 않았음을 마크업이 아니라 실제 상호작용으로 검증했다.

### `manage.py test` 결과

```
Ran 112 tests in 0.351s

OK
```

기존 106개 + 신규 6개(`HomeViewTests` 3, `DevRoutesTests` 3 — 옛 `/htmx-ping/` 경로가 이제 404인지까지 포함) = 112개, 전부 통과. `manage.py check` 이상 없음, 모델/마이그레이션 변경 없음(순수 템플릿/URL 변경).

## 구현 완료 — §5 순서 3(대시보드 정비) (2026-07-29)

### 생성/수정된 파일

- `dashboard/templates/dashboard/_dashboard_body.html` — 모델 현황 표의 "상태" 열, ETL 로그의 "상태" 열에 배지 적용 + 폴링 인디케이터 추가
- `dashboard/templates/dashboard/run_detail.html` — 실행 1건 상세의 "상태" 필드에 동일한 배지 적용
- `dashboard/tests.py` — `BadgeRenderingTests`(9개) 추가
- `doc/frontend-ui-ux/ui-design-system-proposal.md` — 이 절

`dashboard/services.py`(`get_model_summary()` 등 집계 로직)는 전혀 건드리지 않았다 — 요청의 "하지 말 것"과 일치.

### 배지 적용 요약

| 대상 | 판별 기준 | 배지 색 |
|---|---|---|
| 모델 현황 "상태" — `정상 운영` | `row.source_status == '정상 운영'` | Success(`bg-green-100 text-green-700`) |
| 모델 현황 "상태" — `원천 미확보`/`데이터셋 매핑 없음` | 문자열 매칭(둘 다) | Neutral(`bg-gray-100 text-gray-500`) |
| 모델 현황 "상태" — `로더 미구현(원천 확보)`/`로더 있음(UI 실행 차단)` | 위 3개 값이 아닌 나머지(`{% else %}`) | Warning(`bg-amber-100 text-amber-700`) |
| ETL 로그/실행 상세 — `SUCCESS` | `run.status == 'SUCCESS'` | Success(`bg-green-100 text-green-700`) |
| ETL 로그/실행 상세 — `FAILED` | `run.status == 'FAILED'` | Danger(`bg-red-100 text-red-700`) |
| ETL 로그/실행 상세 — `RUNNING` | 위 둘이 아닌 나머지 | Neutral(`bg-gray-100 text-gray-600`) + `animate-spin` 스피너(§2.2의 "진행 중은 파란색 대신 중립+스피너" 원칙) |
| 고아(orphaned, `is_possibly_orphaned`) | `RunStatus`와 별개로 항상 함께 확인 | Warning(`bg-amber-100 text-amber-700`, "⚠ 응답없음(추정)") — **`FAILED`(Danger/red)와 분리**(설계안 §2.2의 핵심 요구사항. `test_orphaned_run_gets_warning_badge_separate_from_danger`로 같은 응답에 red 배지 클래스가 없는 것까지 확인) |

**`get_model_summary()`를 안 건드린 데서 오는 제약**: `ModelSummaryRow.source_status`는 이미 번역된 한글 라벨 문자열만 담고 있고 원본 상태 키(`'operational'` 등)는 서비스 밖으로 노출되지 않는다. 그래서 위 표의 첫 3행은 라벨 문자열 자체를 매칭 기준으로 쓸 수밖에 없었다 — `services.py`의 `SOURCE_STATUS_LABELS` 라벨 문구가 나중에 바뀌면 이 템플릿의 배지 분류도 같이 깨진다는 뜻이라, 템플릿에 그 전제를 주석으로 남겨 뒀다. 반대로 `run.status`는 원본 `RunStatus` enum 값(`'RUNNING'`/`'SUCCESS'`/`'FAILED'`)이 모델 인스턴스에 그대로 남아 있어(별도 서비스 함수를 거치지 않음) 훨씬 견고한 매칭이 가능했다.

**"0건(원천 미확보)" vs "0건(정상 운영이지만 아직 0건)" 구분**: 별도로 두 값을 한 셀에 합치지 않고, 기존 표 구조 그대로(같은 행의 "총 건수" 열과 "상태" 열이 이미 나란히 있음) "상태" 열을 색으로 구분했다 — 스크린샷으로 확인한 실제 예: `LegalRegion`(0건, 회색 "원천 미확보")과 `RoadName`(0건, 초록 "정상 운영")이 같은 "0"이지만 색으로 즉시 구분된다.

### 카드/표 스타일 통일 확인

이미 ①의 공통 컴포넌트(`bg-white shadow rounded p-4`, 표 헤더 `bg-gray-100`, 행 `border-t`, `hover:bg-gray-50`)와 100% 일치했다 — 대시보드 구현 당시(Step 10)부터 이 스타일을 써 왔기 때문에 이번에 바꾼 게 없다. h1(`text-2xl font-bold`)/h2(`font-bold text-lg`)도 §2.3 규칙과 이미 일치했다. 실제로 변경한 것은 배지와 폴링 인디케이터뿐이다.

### 폴링 표시

`_dashboard_body.html` 최상단(두 카드 위)에 `{% if poll %}`일 때만 보이는 작은 표시(파란 점 `animate-pulse` + "자동 갱신 중" 텍스트)를 추가했다 — 설계안 §3("과하지 않게")대로 텍스트 한 줄 수준으로 최소화했다. 별도로 `RUNNING` 배지 자체에도 스피너가 있어 이중으로 "진행 중"을 알 수 있다.

### 알게 된 것 — 배지 중복(코드), §2.4 재검토 필요성 메모

`RunStatus`+고아 배지 마크업이 `_dashboard_body.html`(ETL 로그 열)과 `run_detail.html`(상세 상태 필드) 두 파일에 그대로 반복됐다 — §2.4가 "화면 5개 미만이라 아직 `{% include %}` 파셜/템플릿태그로 뺄 필요 없다"고 판단해 뒀던 그 결정이 이번에 실제로 두 번째 중복(같은 배지가 같은 스텝 안에서 벌써 2곳)을 만들었다. 아직 되돌리지는 않았다(이번 요청 범위 밖) — 다만 ④(source_data)에서 `UploadStatus`(7종)까지 같은 패턴이 필요해지면 중복이 3~4곳으로 늘어날 것이 거의 확실하므로, **④ 착수 시 `{% include %}` 배지 파셜 도입 여부를 다시 판단할 것을 권장**으로 §범위 밖에 추가한다(아래).

### [필수 검증 절차] 수행 결과 — 실제 버그를 하나 발견/수정함

1. **빌드 최신 상태 확인**: watch 모드(①에서부터 계속 실행 중)의 최근 재빌드 시각이 최신 템플릿 편집 시각보다 **오래됐다는 것을 `stat`으로 발견**했다(두 번째 템플릿 파일 편집을 watcher가 놓친 것으로 보임 — 원인 미상, watcher를 전적으로 신뢰하면 안 된다는 근거가 하나 더 늘었다). watch 모드를 믿지 않고 `manage.py tailwind build`로 명시적 재빌드를 실행해 `styles.css` mtime이 두 템플릿 편집 시각보다 확실히 늦어진 것을 확인한 뒤에야 다음 단계로 진행했다.
2. **임시 데이터로 배지 색 확인**: `SourceFileUpload`+`SourceFileLoadRun` 4건(`RUNNING`/`SUCCESS`/`FAILED`/`RUNNING`+고아 — `started_at`을 700초 전으로 설정해 최소 임계값 600초를 넘기는 방식)을 dev DB에 임시로 만들고 대시보드/실행 상세를 스크린샷.
3. **스크린샷에서 실제 버그 발견**: 모델 현황 표의 모든 "상태" 셀에 배지 색과 함께 **Django 템플릿 주석(`{# ... #}`)의 원문이 그대로 화면에 노출**돼 있는 것을 육안으로 확인했다 — 원인은 `{# #}` 주석이 **여러 줄에 걸치면 Django가 주석으로 인식하지 않고 리터럴 텍스트로 렌더링한다**는, 문서화는 돼 있지만 잘 알려지지 않은 제약이었다. **`manage.py test`는 이 버그를 전혀 잡아내지 못했다** — `assertContains`가 찾는 배지 클래스/문구 자체는 여전히 응답 안에 있었으므로(주석 원문이 그 앞에 추가로 붙었을 뿐) 27개 배지 테스트가 전부 그대로 통과했다. **오직 스크린샷을 눈으로 본 것만으로 잡아낸 버그**라 이번 필수 검증 절차의 존재 이유를 그대로 증명한 사례로 기록해 둔다. `{% comment %}...{% endcomment %}`(여러 줄 지원)로 교체해 수정했고, 프로젝트 전체를 `grep`으로 다시 훑어 다른 `{# #}` 사용처가 없는 것도 확인했다.
4. **수정 후 재확인**: 재스크린샷으로 모델 현황 표 9행 전부(Success 3/Neutral 4/Warning 2)와 ETL 로그 4행(RUNNING+스피너/FAILED/SUCCESS/RUNNING+고아 배지 분리)이 의도한 색으로 정확히 렌더링되는 것을 확인. `run_detail.html`의 고아 배지도 별도 확인 — "실행 중"(회색+스피너) 배지와 "⚠ 응답없음(추정)"(amber) 배지가 나란히 뜨고, 어디에도 red 배지가 없는 것을 확인.
5. **정리**: 확인 직후 임시로 만든 `SourceFileUpload`/`SourceFileLoadRun` 전부를 삭제 — 삭제 후 두 모델 다시 0건인 것을 확인(dev DB에 잔류 데이터 없음).

### `manage.py test` 결과

```
Ran 121 tests in 0.375s

OK
```

기존 112개 + 신규 9개(`BadgeRenderingTests`) = 121개, 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음 — 모델/마이그레이션 변경 없음(템플릿만 수정).

## 구현 완료 — §5 순서 4(원천파일관리 정비 + 배지 파셜화) (2026-07-29)

### 생성/수정된 파일

- `templates/components/_status_badge.html`(신규) — role(success/neutral/warning/danger/progress)+label(+선택 title)을 받는 배지 primitive
- `templates/components/_run_status_badge.html`(신규) — `SourceFileLoadRun` 1건을 받아 RunStatus+고아 배지를 함께 렌더링
- `templates/components/_upload_status_badge.html`(신규) — `SourceFileUpload` 1건을 받아 UploadStatus+고아 배지를 함께 렌더링
- `dashboard/templates/dashboard/_dashboard_body.html`, `dashboard/templates/dashboard/run_detail.html` — 하드코딩 배지 마크업을 위 파셜 호출로 교체(선행 조치)
- `source_data/templates/source_data/upload_list.html` — 상태 열 배지화 + 표를 카드(`bg-white shadow rounded p-4`)로 감싸도록 정리(기존엔 `<table>`에 직접 `shadow rounded`를 준 비표준 형태였음)
- `source_data/templates/source_data/upload_detail.html` — 상태 배지, 실행 이력 배지, 자식 파일 트리 표시(`↳`), 상위 압축파일 브레드크럼
- `source_data/templates/source_data/_status_fragment.html` — RunStatus 배지 파셜 재사용, 폴링 인디케이터, 고아 상세 설명 문구를 amber로 재분류(색만 변경, 문구는 "⚠ 응답없음(추정) - " 접두어만 제거 - 배지가 이미 그 문구를 담당)
- `dashboard/tests.py` — 배지 파셜 회귀 확인(기존 9개 그대로 재사용, 신규 테스트 추가 없음)
- `source_data/tests.py` — `UploadStatusBadgeTests`(9)/`RunHistoryBadgeTests`(2)/`PollingIndicatorAndParentChildDisplayTests`(5) 신규 16개
- `doc/frontend-ui-ux/ui-design-system-proposal.md` — 이 절

### 선행 조치 결과 — 배지 파셜화

요청대로 코드부터 정리했다: `_status_badge.html`(원자적 배지 1개) 위에 `_run_status_badge.html`/`_upload_status_badge.html`(각각 RunStatus/UploadStatus 전용 - role 판별 로직 + 고아 배지까지 한 번에 처리) 두 단계로 구성했다. 대칭성 판단 근거: RunStatus 판별 로직(`SUCCESS`/`FAILED`/그 외→진행중, +고아 별도)이 dashboard(`_dashboard_body.html`/`run_detail.html`) 뿐 아니라 source_data(`upload_detail.html`의 실행 이력, `_status_fragment.html`)까지 **정확히 4곳에서 100% 동일하게 필요했다** — ③의 구현완료 절에서 "다음 스텝에서 재검토"로 남겨 뒀던 우려가 그대로 실현된 셈이라, 이번엔 망설이지 않고 파셜로 뺐다. 이 리팩터를 먼저 하고, 대시보드의 기존 `BadgeRenderingTests`(9개)가 **한 글자도 안 고친 채 그대로 통과**하는 것으로 "마크업 결과가 동일하다"는 것부터 확인한 뒤 source_data 작업을 시작했다(요청 4번 "회귀 확인"을 순서상 가장 먼저 처리).

모델 상태(`row.source_status`, `get_model_summary()`를 안 건드리는 이유로 라벨 문자열 매칭만 가능)는 RunStatus/UploadStatus와 달리 딱 한 곳(`_dashboard_body.html`)에서만 쓰이므로 별도 wrapper 파셜을 만들지 않고 `{% if %}` 판별 후 `_status_badge.html`을 직접 호출하는 기존 방식을 유지했다 — "실제로 중복되는 것만 추출한다"는 원칙을 그대로 지켰다.

### UploadStatus 7종 색상 매핑표

| `UploadStatus` 값 | 라벨 | 배지 역할 | 근거 |
|---|---|---|---|
| `UPLOADED` | 업로드됨 | Neutral(회색) | 아직 아무 것도 평가되기 전 - dashboard의 "원천 미확보"와 같은 성격(문제 아님, 그냥 초기 상태) |
| `VALIDATING` | 검증 중 | Progress(회색+스피너) | 진행 중 |
| `VALIDATED` | 검증 완료 | Success(초록) | 이 단계 자체는 성공적으로 끝남(다음 단계 대기는 별개) |
| `VALIDATION_FAILED` | 검증 실패 | Danger(빨강) | 확정 실패 |
| `LOADING` | 적재 중 | Progress(회색+스피너) | 진행 중 |
| `LOADED` | 적재 완료 | Success(초록) | 최종 성공 |
| `LOAD_FAILED` | 적재 실패 | Danger(빨강) | 확정 실패 |

`has_loader=False`인 데이터셋(로더 없음)의 시각적 구분은 **UploadStatus 배지와는 별개로 이미 존재**한다 — `upload_detail.html`의 "로더 실행" 카드가 `{% if upload.has_loader and upload.status == 'VALIDATED' %}...{% elif not upload.has_loader %}이 데이터셋은 아직 로더가 연결되지 않았습니다{% endif %}`로 텍스트 안내를 하고 있고, 이 로직은 이번 스텝에서 건드리지 않았다(로직 변경 금지 사항과 무관하게 이미 UploadStatus 배지와 겹치지 않는 별도 위치라 그대로 유지). `latest_run_possibly_orphaned`(응답없음 추정) 배지는 UploadStatus 배지 옆에 추가로 붙는 별도 Warning(amber) 배지 - RunStatus 쪽과 완전히 동일한 원칙.

### 부모-자식(zip↔추출파일) 시각적 구분

양방향으로 표시했다: (1) zip 상세 화면의 "추출된 파일" 표 각 행 앞에 `↳`(회색) 트리 커넥터를 붙였다(요청 3번의 "들여쓰기 또는 트리 표시" 중 트리 표시 쪽을 택함 - 표 안에서 들여쓰기는 칼럼 정렬을 깨뜨리기 쉬워 트리 문자가 더 안전하다고 판단), (2) 추출된 자식 파일의 상세 화면에도 제목 바로 아래 "↳ 상위 압축파일: <zip 파일명 링크>" 브레드크럼을 새로 추가했다 — 이건 기존에 전혀 없던 표시였다(부모→자식 방향만 있었고 자식→부모 방향은 없었음). 데이터 자체(`parent_upload` FK)는 이미 있던 것을 템플릿에 드러낸 것뿐이라 로직 변경이 아니다.

### htmx 폴링 표시

`_status_fragment.html`에 dashboard(③)와 **완전히 동일한 마크업**(파란 점 `animate-pulse` + "자동 갱신 중")을 `{% if latest_run and latest_run.status == 'RUNNING' %}`(이미 있던 self-arming 폴링 조건과 동일 조건)일 때만 추가했다. 기존에 있던 고아 상태의 긴 설명 문장("...경과, 임계값 초과. 진짜 자동 복구는 아니며...")은 삭제하지 않고 유지했다 - 다만 배지가 이미 "⚠ 응답없음(추정)"을 표시하므로 그 접두어만 빼고 색을 amber로 통일했다.

### [필수 검증 절차] 수행 결과

1. **명시적 재빌드**: watch 모드를 신뢰하지 않고 `manage.py tailwind build`를 실행, `stat`으로 컴파일된 CSS(13:41:28)가 이번에 수정한 모든 템플릿(13:37~13:39대)보다 확실히 늦은 것을 확인한 뒤 진행했다.
2. **임시 데이터 시딩**: zip 부모 1건(`202607_주소DB_변동분.zip`) + 자식 2건(하나는 `적재 완료`, 하나는 `검증 실패`), `UploadStatus` 7종 각 1건씩, 고아 상태 1건(`LOADING`+`RUNNING` 런이 700초 경과), 폴링 인디케이터 확인용 `RUNNING` 런 1건 - 전부 dev DB에 직접 생성.
3. **스크린샷 확인**(4장, 목록/zip 부모 상세/zip 자식 상세/실행중 상세): 목록 화면에서 7종 UploadStatus 배지가 색상별로 정확히 구분되어 보이는 것, zip 부모 상세의 "추출된 파일" 표에 `↳` 트리 마커와 자식별 배지가 보이는 것, zip 자식 상세 페이지 상단에 "↳ 상위 압축파일: ..." 링크가 보이는 것, 실행 중인 업로드 상세에서 "● 자동 갱신 중" 파란 펄스 표시와 "실행 중" 회색+스피너 배지가 함께 보이는 것을 모두 육안으로 확인했다. 이번엔 여러 줄 `{# #}` 주석을 쓰지 않았고(전부 `{% comment %}` 사용), 실제로 ③ 같은 누락/오타가 재발하지 않은 것도 스크린샷으로 확인했다.
4. **정리**: 확인 직후 시딩한 `SourceFileUpload`/`SourceFileLoadRun`을 전부 삭제(0/0 확인). **부수적으로 발견한 사항(이번 요청 범위 밖이라 별도 기록만)**: Django `TestCase`는 DB는 트랜잭션으로 롤백하지만 `FileField`가 실제로 디스크에 쓴 파일은 롤백하지 않는다 - 이번 스텝에서 `manage.py test`를 여러 번 돌리는 동안 `data/uploads/`에 `x_*.txt`류 파일이 다량 누적된 것을 확인, 이번 스텝에서 직접 만든 시딩 파일 + 이번 스텝 진행 중 발생한 테스트 부산물(179개, 13:41~13:46 사이 생성분)은 삭제했지만, **이전 세션들부터 누적된 나머지(수백 개)는 이번 요청 범위가 아니라 손대지 않았다** - `data/uploads/` 전체가 테스트 실행마다 계속 불어나는 구조적 문제이므로, 테스트에 `@override_settings(MEDIA_ROOT=<임시 디렉터리>)` 도입을 별도 스텝으로 검토할 것을 권장(아래 범위 밖에 기록).

### `manage.py test` 결과

```
Ran 137 tests in 0.481s

OK
```

기존 121개 + 신규 16개(source_data: `UploadStatusBadgeTests` 9, `RunHistoryBadgeTests` 2, `PollingIndicatorAndParentChildDisplayTests` 5) = 137개, 전부 통과 - dashboard의 기존 27개(9개 배지 테스트 포함)도 파셜 교체 후 무수정으로 재통과 확인. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음, 모델/마이그레이션 변경 없음(템플릿만 수정).

## 구현 완료 — §5 순서 5(주소검색/상세 정비, 마지막 단계) (2026-07-29)

### 생성/수정된 파일

- `address/templates/address/search.html` — "원천 미확보" 배너 yellow→gray 재분류, 검색 결과 "상태" 열에 배지 적용
- `address/templates/address/detail.html` — "표시 주소"/"원본 필드" 시각 구분(좌측 테두리+배경+"디버그" 배지), "원본 필드"의 "상태" 행 배지 적용, 지번/건물 빈 상태 재분류
- `address/tests.py` — `SearchResultBadgeTests`(2), `EmptyStateVisualTreatmentTests`(5), `DetailSectionDistinctionStyleTests`(1) 신규 8개
- `doc/frontend-ui-ux/ui-design-system-proposal.md` — 이 절 + 문서 상단 전체 완료 요약

### "표시 주소" / "원본 필드" 시각 구분

설계안 §4.4가 예시로 든 3가지(좌측 테두리색/배경 낮추기/"디버그" 라벨)를 전부 함께 적용했다 — 하나만으로는 각주 텍스트를 읽지 않는 한 여전히 구분이 애매할 수 있다고 판단해서다: `bg-gray-50 border-l-4 border-gray-300`(카드 자체를 흰 카드에서 옅은 회색+좌측 굵은 회색 테두리로) + 섹션 제목 옆에 `_status_badge.html`(role='neutral')을 재사용한 작은 "디버그" 라벨. "디버그" 배지에 새 색을 만들지 않고 기존 Neutral 배지 컴포넌트를 그대로 재사용했다는 점이 스스로 "이건 상태 배지가 아니라 그냥 라벨 용도로도 이 컴포넌트가 재사용 가능하다"는 걸 보여준다. "표시 주소" 섹션은 의도적으로 손대지 않았다(기본 흰 카드 유지) — 설계안이 "사용자가 가장 먼저/자주 보는 정보라 튀지 않게" 하라고 명시했기 때문이다.

### 배지 적용 범위 — 어디에 적용했고 어디에는 의도적으로 적용하지 않았는지

| 대상 | 적용 여부 | 근거 |
|---|---|---|
| 검색 결과 "상태"(유효/폐지) | 적용(Success/Neutral) | 설계안 §4.4에 명시적으로 요청된 항목, dashboard/source_data의 `is_active` 계열 배지와 같은 패턴 |
| "원본 필드"의 "상태" 행(유효/폐지) | 적용 | 검색 결과와 같은 필드를 다른 화면에서 보여주는 것이라 같은 처리가 자연스러움 - 원본 필드 섹션의 "표기 규칙 재구현 금지" 원칙(지난 스텝에서 확정)과는 무관 - 색만 입힌 것이지 값을 가공/계산한 게 아니다 |
| 지번의 "대표여부"(대표/관련) | **적용 안 함**(플레인 텍스트 유지) | 이 프로젝트에 이미 있는 선례(`source_data`의 "종류" 열, dry-run/실적재도 플레인 텍스트)를 따랐다 - 색 배지는 성공/실패/경고 같은 "결과의 좋고 나쁨"을 나타낼 때만 쓰고, 대표/관련처럼 가치 판단이 없는 순수 분류에는 안 쓴다는 원칙을 새로 세워 일관되게 적용했다 |
| 부가정보/매칭건물의 "공동주택여부"(예/아니오) | **적용 안 함**(플레인 텍스트 유지) | 위와 같은 이유 - "예"가 "좋음"을 뜻하지 않는 단순 사실 속성이라 Success 배지를 쓰면 의미가 왜곡된다고 판단 |

이 표는 요청 2번("AddressJibun 목록에도 공통 컴포넌트 적용", "matching_buildings() 결과에도 공통 컴포넌트 적용")에 대한 응답이기도 하다 - 카드/표 스타일(§2.4 컴포넌트)은 이미 100% 적용돼 있었고(③에서 확인한 것과 동일하게 처음부터 규칙을 따르고 있었음), 이번에 새로 판단이 필요했던 부분은 "배지를 추가할지"였는데, 위 기준에 따라 의미가 맞는 곳(상태)에만 배지를 추가하고 의미가 안 맞는 곳(단순 분류/사실 속성)에는 추가하지 않기로 결정했다.

### 빈 상태 5가지 — 최종 시각 처리

설계안 §4.4는 "'원천 미확보' 계열만 Neutral status 카드로 승격"이라고 방향만 제시했는데, 이번 구현에서 5가지 각각이 그 계열에 속하는지를 직접 판단해 확정했다:

| # | 케이스 | 판단 | 최종 스타일 |
|---|---|---|---|
| 1 | 검색 전 | 안내(guidance), 원천 미확보 아님 | `text-gray-500` 평문(변경 없음) |
| 2 | 원천 미확보(검색 배너) | 원천/선행조건 미확보 계열 | **회색 박스**(`bg-gray-50 border border-gray-200 text-gray-600 rounded p-4`) - yellow에서 재분류 |
| 3 | 진짜 검색 결과 없음 | 진짜 빈 결과, 원천 미확보 아님 | `text-gray-500` 평문(변경 없음) |
| 4 | 지번 적재 보류 | **판단**: LegalRegion 미적재라는 선행조건 미충족 - "결과가 없다"가 아니라 "아직 준비가 안 됐다"는 성격이라 원천 미확보 계열로 분류 | **회색 박스**(신규 승격) |
| 5a | 건물 원천 미확보 | 원천/선행조건 미확보 계열 | **회색 박스**(신규 승격) |
| 5b | 매칭되는 건물 없음(진짜) | 진짜 빈 결과, 원천 미확보 아님 | `text-gray-500` 평문(변경 없음) |

케이스 4를 "원천 미확보" 계열로 분류하는 게 설계안에 명시적으로 적혀 있진 않았지만(설계안은 "yellow→gray" 배너 하나만 예로 들었다), §4.4의 취지("확인이 필요한 문제가 아니라 아직 준비되지 않은 정상적인 상태") 자체가 케이스 2뿐 아니라 4/5a에도 똑같이 적용되는 성격이라고 판단해 3곳 모두에 일관되게 적용했다 - 이 판단 근거를 템플릿 안 `{% comment %}`에도 남겨 뒀다. 케이스 5a/5b가 같은 "매칭되는 건물" 카드 안에서 데이터 유무에 따라 박스↔평문으로 전환되는 것을 스크린샷으로 직접 확인했다(아래 검증 절 참고) - 같은 위치에 있는 메시지라도 원인에 따라 다른 스타일이 나온다는 걸 실제로 확인했다.

### [필수 검증 절차] 수행 결과

1. **명시적 재빌드**: `manage.py tailwind build` 실행, `stat`으로 컴파일된 CSS(14:12:26)가 두 수정 템플릿(14:09/14:10대)보다 늦은 것을 확인.
2. **여러 줄 `{# #}` 금지 확인**: 이번 스텝에서 추가한 주석 3곳(search.html 1, detail.html 2) 전부 `{% comment %}...{% endcomment %}`만 사용했다(③에서 발견된 문제 재발 방지).
3. **5가지 빈 상태 전부 스크린샷 확인**(총 7장):
   - **케이스 2**(원천 미확보 배너): 시딩 없이 dev DB의 자연 상태(RoadName 0건)로 바로 확인 - 회색 박스, yellow 아님.
   - **케이스 1**(검색 전): RoadName만 시딩 후 확인 - 평문 안내.
   - **케이스 3**(결과 없음): 존재하지 않는 도로명으로 검색 - 평문.
   - **케이스 4+5a 동시**: 지번/건물 둘 다 없는 주소 1건의 상세 페이지 - 둘 다 회색 박스로 동시에 뜨는 것 확인, "표시 주소"/"원본 필드" 시각 구분과 "상태" 배지(유효, 초록)도 같은 화면에서 함께 확인.
   - **검색 결과 배지**: 유효(초록)/폐지(회색) 주소를 함께 검색해 배지 색 대비 확인.
   - **케이스 5b**: Building 테이블에 (매칭 안 되는) 데이터를 추가한 뒤 같은 주소를 다시 열어, 5a의 회색 박스가 사라지고 평문으로 바뀌는 것을 확인(지번 쪽 회색 박스는 그대로 유지되는 것도 함께 확인 - 두 섹션이 서로 독립적으로 반응).
   - **전체 happy path**: 지번+매칭건물이 모두 있는 주소 1건으로 지번 표(대표, 평문)/매칭건물 표(공동주택여부, 평문) 렌더링을 최종 확인.
4. **정리**: 확인에 사용한 `RoadName`/`RoadSegment`/`Address`/`AddressJibun`/`Building`/`LegalRegion`을 전부 삭제, 삭제 후 전 모델 0건 확인.

### `manage.py test` 결과

```
Ran 145 tests in ...s

OK
```

기존 137개 + 신규 8개(`SearchResultBadgeTests` 2, `EmptyStateVisualTreatmentTests` 5, `DetailSectionDistinctionStyleTests` 1) = 145개, 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음, 모델/마이그레이션 변경 없음(템플릿만 수정).

## UI 디자인 시스템 정비 — 전체 완료 (2026-07-29)

`ui-design-system-proposal.md` §5가 제안한 5단계(공통 인프라 → 홈 → 대시보드 → 원천파일관리 → 주소검색/상세)를 전부 승인받아 순서대로 구현했다. 최종 확인:

- 모든 화면이 §2의 디자인 토큰(색상 5역할, 타이포, 카드/버튼/배지/빈상태 컴포넌트)을 공유한다 - `templates/components/`의 배지 파셜 3개가 dashboard(2곳)/source_data(4곳)/address(신규)에 걸쳐 재사용되고 있다.
- placeholder는 `/dev/wiring-check/`로 이동해 여전히 개발용으로 살아있고, `/`는 실제 홈 화면이다.
- 이 정비 과정에서 발견된 부수 문제 2건 모두 별도로 완전히 해결됐다: (1) 여러 줄 `{# #}` 주석이 화면에 노출되던 버그(§3에서 발견/수정, 이후 전 스텝에서 재발 없음 확인), (2) 테스트가 `MEDIA_ROOT`에 실제 파일을 영구히 남기던 문제(`MediaIsolatedTestCase` 도입 + 기존 누적분 835개 정리, `doc/design/source-file-management-design-proposal.md` "후속 수정" 절 참고).
- `manage.py test` 145개 전부 통과, `manage.py check`/`makemigrations --check` 이상 없음. 모델/마이그레이션 변경은 이 UI 정비 전체를 통틀어 단 한 번도 없었다(순수 시각 정비였다는 원래 전제를 끝까지 지켰다).
