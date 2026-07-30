# 대시보드 화면 설계안 — Phase A (설계, 미구현)

이 문서는 "모델별 데이터 현황(건수/최신적재일) + ETL 실행 로그"를 보여주는 대시보드의 설계안이다. **아직 코드는 작성하지 않는다.**

## 0. 이 기능이 속할 앱 — 신규 `dashboard` 앱 (추천)

| 안 | 장점 | 단점 |
|---|---|---|
| `source_data` 앱에 추가 | `SourceFileLoadRun`이 이미 거기 있어 ETL 로그 부분은 바로 재사용 가능 | "모델별 현황"은 `address`의 도메인 모델(Region/Road/Address/Building/DetailAddress) 건수를 집계해야 하는데, 이건 `source_data`(업로드/실행 **관리** 도구)의 책임과 성격이 다르다 — `source_data`가 `address.models`까지 깊이 알아야 하는 새 결합이 생긴다 |
| `address` 앱에 추가 | 도메인 모델 집계는 자연스러움 | ETL 로그(`SourceFileLoadRun`)는 `source_data`에 있어 이번엔 `address`가 `source_data`를 알아야 한다 — 지난 스텝에서 `--load-run-id` 때문에 이미 한 번 생긴 `address → source_data` 역방향 의존(원래 설계엔 없었던 것, source-file-management-design-proposal.md 구현완료 절에 정정 기록됨)을 여기서 더 늘리는 셈이다 |
| **신규 앱 `dashboard`(추천)** | 두 앱(`address`/`source_data`) 모두를 **읽기 전용으로** 내려다보는 보고/모니터링 계층 — 어느 한쪽에 억지로 얹지 않고, "집계해서 보여주기만 한다"는 이 기능의 성격 그대로 별도 앱으로 둔다. `dashboard → address`, `dashboard → source_data` 양방향 import는 정상적인 방향이다(보고 계층이 도메인/운영 계층을 내려다보는 구조는 흔하고 자연스럽다) — 지난 스텝에서 문제였던 `address → source_data`(도메인이 운영 도구를 거꾸로 아는 것)와는 의존 방향이 다르다 | 앱이 하나 더 늘어남(`address`/`source_data`에 이어 3번째) — 다만 이 프로젝트는 "표준 `startapp` 구조, 앱은 관례대로 추가"가 원칙(`environment.md` §7)이라 비용이 크지 않고, 이미 `source_data`를 분리한 선례가 있다 |

**추천(확정): 신규 앱 `dashboard`.** 이 앱은 **자체 모델을 두지 않는다** — 순수 집계/조회 기능이라 `models.py`가 비어 있고 마이그레이션도 없다(`source_data`와의 뚜렷한 차이). `views.py`/`services.py`/`urls.py`/템플릿만 갖는다.

## 1. 모델별 현황

### 1.1 계열(family) 그룹핑

이 프로젝트의 ERD 문서(`doc/data-model/erd/`)가 이미 써 온 계열 구분(Region/Road/Address/Building/DetailAddress)을 그대로 따른다 — 사용자가 요청에서 "/"로 묶어 쓴 순서(`LegalRegion/AdministrativeRegion/RegionMapping`, `RoadName/RoadSegment`, `Address/AddressJibun/AddressAdditionalInfo`, `Building`, `DetailAddress`)와도 정확히 일치한다. ERD 문서가 `LegalRegion`/`AdministrativeRegion`을 "진짜 N:M 관계라 개념을 병합하지 않는다"고 이미 판단해 뒀으므로, 여기서도 계열로 묶어 보여주되 **모델별로 행을 따로** 둔다(계열 병합이 아니라 계열 단위로 섹션만 나누는 것).

### 1.2 모델별 표시 정책 — `is_active` 유무, 데이터셋 매핑, 실제 로더 상태

이번 스텝에서 모델(`address/models.py`)과 로더 매핑(`source_data/models.py`의 `LOADER_COMMAND_MAP`)을 다시 확인해 아래처럼 확정했다:

| 계열 | 모델 | `is_active` | 대응 `SourceDataset` | 표시 상태 |
|---|---|---|---|---|
| Region | `LegalRegion` | 있음 | `LEGAL_REGION` | **원천 미확보** — 스키마 개념(법정동코드 전체자료)은 있으나 실물 파일이 전혀 없다 |
| Region | `AdministrativeRegion` | 있음 | **없음** | **데이터셋 매핑 없음** — 행정동 원천 자체가 이 프로젝트에서 한 번도 스코프된 적이 없다(`LegalRegion`보다도 못한 상태 — 개념조차 없음) |
| Region | `RegionMapping` | 있음 | **없음** | 상동(매핑 없음) |
| Road | `RoadName` | 있음 | `ROAD_NAME` | **정상 운영** — 로더 있음 |
| Road | `RoadSegment` | **없음** | `ROAD_NAME`(RoadName과 같은 실행에서 함께 적재됨) | 정상 운영 |
| Address | `Address` | 있음 | `ADDRESS` | 정상 운영 |
| Address | `AddressJibun` | **없음** | `ADDRESS_JIBUN_REPRESENTATIVE`/`ADDRESS_JIBUN_RELATED` | **로더 미구현(원천은 확보됨)** — `LegalRegion` 선행조건 미충족으로 보류 중(etl-architecture-proposal.md §2) |
| Address | `AddressAdditionalInfo` | **없음** | `ADDRESS_ADDITIONAL_INFO` | **로더는 있으나 source_data UI 실행 차단(TODO)** — source-file-management-design-proposal.md 구현완료 절에 기록된 미해결 공백. 아래 §1.4에서 이게 "최근 적재 시각" 표시에 어떤 영향을 주는지 별도로 다룬다 |
| Building | `Building` | 있음 | `BUILDING` | **원천 미확보** |
| DetailAddress | `DetailAddress` | **없음** | `DETAIL_ADDRESS` | **원천 미확보** |

`AdministrativeRegion`/`RegionMapping`이 `LegalRegion`(원천 미확보)보다도 한 단계 더 이른 상태라는 것을 표에 명시한 이유: `LegalRegion`은 최소한 "법정동코드 전체자료(code.go.kr)"라는 원천 자체는 이름이 붙어 있다(`etl-source-mapping.md` §1) — 반면 행정동 코드/매핑의 원천은 이 프로젝트 문서 어디에도 스키마조차 언급된 적이 없다. 이 차이를 뭉뚱그리지 않고 화면에서도 다른 문구("원천 미확보" vs "데이터셋 매핑 없음")로 구분해 보여준다.

### 1.3 컬럼 구성

| 계열 | 모델 | 총 건수 | 활성 | 비활성 | 최근 적재 시각 | 상태 |
|---|---|---|---|---|---|---|

- `is_active`가 없는 모델(`RoadSegment`/`AddressJibun`/`AddressAdditionalInfo`/`DetailAddress`)은 활성/비활성 칸에 값 대신 "—"(해당 없음)을 표시한다 — 0으로 채우지 않는다(0은 "활성 0건"이라는 의미 있는 값과 헷갈릴 수 있다).
- "원천 미확보"/"데이터셋 매핑 없음" 모델은 총 건수가 항상 0이더라도(로더가 없으니 데이터가 쌓일 수 없음) 그냥 "0"이 아니라 **"0 (원천 미확보)"처럼 상태 배지를 건수 옆에 같이 노출**해, 사용자가 "아직 안 써서 0인지" "원천 자체가 없어서 0인지"를 한눈에 구분하게 한다(요청사항의 "시각적으로 구분" 요구 반영).

### 1.4 "최근 적재 시각"의 실제 한계 — `AddressAdditionalInfo` 사례

"최근 적재 시각"은 `SourceFileLoadRun.objects.filter(status=SUCCESS, is_dry_run=False, upload__source_dataset=<해당 값>)`의 가장 최근 `finished_at`이다. 이 계산은 **`source_data` 파이프라인을 거친 적재만 인식한다.** 그런데 `AddressAdditionalInfo`는 `source_data`의 `LOADER_COMMAND_MAP`에 로더가 없어(§1.2, TODO 상태) `SourceFileLoadRun`이 이 데이터셋으로는 **절대 생성되지 않는다** — 즉 누군가 `load_address_data --additional-info-file`을 CLI로 직접 실행해 실제로 `AddressAdditionalInfo`에 데이터가 쌓이더라도(그 실행엔 `--load-run-id`를 안 줬을 테니), 대시보드의 "최근 적재 시각"은 계속 "없음"으로 보인다. **이건 대시보드의 버그가 아니라 그 TODO가 아직 안 풀렸다는 것의 정확한 반영이다** — 화면에는 이 사실을 각주로 남겨(예: "※ AddressAdditionalInfo는 source_data 파이프라인 밖에서 적재된 경우 이 값에 반영되지 않습니다 — 관련 TODO: source-file-management-design-proposal.md") 사용자가 "왜 데이터는 있는데 최근 적재 시각이 없지?"라고 헷갈리지 않게 한다.

## 2. 집계 로직 위치 — `dashboard/services.py` (서비스 함수, `address.services`와 동일한 패턴)

`address/services.py`(`format_address_display`)가 이미 "여러 모델을 가로지르는 조합 로직은 뷰가 아니라 services.py에 함수로 둔다"는 패턴을 세워 뒀다 — 뷰를 얇게 유지하고, 이 로직만 따로 테스트하기도 쉽다. 같은 패턴을 그대로 따라 `dashboard/services.py`에 둔다(클래스가 아니라 함수 — 이유도 동일: 이 페이지는 "한 번 조회해서 한 번에 다 보여주는" 단일 패스라 여러 메서드 간 상태 재사용이 필요 없다).

### 2.1 함수 시그니처(설계)

```python
@dataclass(frozen=True)
class ModelSummaryRow:
    family: str
    model_label: str          # 화면 표시용 한글명
    total_count: int
    active_count: int | None  # is_active 없는 모델은 None
    inactive_count: int | None
    latest_loaded_at: datetime | None
    source_status: str        # '정상 운영'/'원천 미확보'/'로더 미구현'/'로더 있음(UI 차단)'/'매핑 없음'


def get_model_summary() -> list[ModelSummaryRow]:
    """§1의 표를 그대로 만든다. address.models + source_data.models 양쪽을
    읽기 전용으로 조회한다 - dashboard가 두 앱을 내려다보는 구조라 자연스러운
    방향이다(§0)."""
```

### 2.2 쿼리 최적화 — 이번 스텝에서 바로 반영할 만큼 저렴한 것만

- **활성/비활성을 한 쿼리로**: `is_active`가 있는 모델은 `Model.objects.filter().count()`를 활성/비활성 두 번 부르지 않고, `.aggregate(total=Count('id'), active=Count('id', filter=Q(is_active=True)))` 하나로 총건수+활성건수를 동시에 얻고 `비활성 = 총 - 활성`으로 계산한다 — 모델당 쿼리 1개로 끝난다. 이 정도는 설계 단계에서 미리 정해도 되는, 복잡도를 늘리지 않는 최적화라 지금 반영한다(추후 구현으로 미루지 않음).
- **"최근 적재 시각"은 데이터셋별로 한 번에**: 모델마다 따로 `SourceFileLoadRun`을 조회하지 않고, `SourceFileLoadRun.objects.filter(status=SUCCESS, is_dry_run=False).values('upload__source_dataset').annotate(latest=Max('finished_at'))` **단일 쿼리**로 전체 데이터셋의 최신 적재 시각을 한 번에 딕셔너리로 만들어 재사용한다 — 모델 개수만큼 쿼리가 늘지 않는다.
- 합치면 전체 페이지가 모델당 1쿼리(약 10개) + 최근 적재 시각 1쿼리 = **약 11개 쿼리** 수준으로 끝난다. `N+1` 패턴을 피하는 정도로 충분하다고 보고, 그 이상(예: 쿼리를 더 줄이는 raw SQL union 등)은 이번 설계에서 다루지 않는다 — 근거 없이 더 정교화하지 않는다는 이 프로젝트 원칙에 맞춘다.

## 3. 실시간성 — 스냅샷 + "실행 중일 때만" 폴링

- **모델별 현황**: 페이지 로드 시점 스냅샷으로 충분하다고 판단한다. 건수/최근 적재 시각은 초 단위로 급박하게 바뀔 이유가 없는 정보다.
- **다만 실제 적재(dry-run 아님)가 진행 중일 때는 예외다** — 로더가 배치 단위(`--batch-size`)로 트랜잭션을 커밋하므로(etl-architecture-proposal.md §1), 실행 중인 동안 모델 건수가 실제로 조금씩 늘어난다. 이걸 무시하고 "모델 현황은 항상 스냅샷"이라고만 하면 반쪽 진실이 된다.
- **추천**: `source_data`의 `_status_fragment.html` 폴링 패턴(§ source-file-management-design-proposal.md §4.3 — `hx-trigger="load delay:3s"` + `hx-swap="outerHTML"`로 자기 자신을 다시 부르되, 응답에 그 트리거가 없으면 자동으로 멈추는 방식)을 **그대로 재사용**한다. 다만 개별 업로드 하나가 아니라 **대시보드 전체**를 대상으로 한 번만 건다 — "모델 현황 표"와 "ETL 로그" 둘 다 같은 원인(진행 중인 실행)으로 함께 갱신될 필요가 있어서, 두 섹션을 따로따로 폴링하지 않고 **하나의 폴링 조각이 페이지 본문 전체(현황 표 + 로그 목록)를 함께 갱신**한다. 폴링 여부 판단 기준: `SourceFileLoadRun.objects.filter(status=RUNNING).exists()` — 이 값이 참일 때만 다음 갱신 트리거를 다시 붙인다(§ source_data의 개별 업로드 판단과 같은 원리를 전체 스코프로 확장).
- dry-run은 처음부터 롤백되므로 모델 건수에 영향이 없다 — 폴링 필요성 판단(`status=RUNNING`)에는 dry-run 실행도 포함해야 한다(dry-run이 도는 동안도 "뭔가 실행 중"이라는 사실 자체는 사용자에게 보여줘야 하므로) — 다만 그 dry-run이 도는 동안 모델 건수 자체는 실제로 안 바뀐다는 점은 참고로만 남겨 둔다.

## 4. 성능 — 지금은 캐싱하지 않는다

이 프로젝트는 아직 실제 데이터가 거의 없다(`db.sqlite3` 대부분의 모델이 0행 — Step 7/8/9를 거치며 실제 사용자가 아직 진짜 배치를 적재하지 않았다). `Model.objects.count()`는 SQLite에서 인덱스가 있어도 결국 테이블을 훑어야 하는 연산이라(SQLite는 행 수를 따로 유지하지 않는다) 데이터가 수백만 건 규모가 되면 느려질 수 있는 건 사실이지만, **지금 그 근거가 없는 상태에서 캐싱(Django cache framework, 주기적 갱신 등)을 미리 들이는 것은 과하다**고 판단한다 — §2.2의 쿼리 수 최적화만으로 충분하다. 캐싱이 실제로 필요해지는 시점(예: `Address` 건수가 수백만 건대에 도달해 페이지 로드가 체감될 정도로 느려질 때)이 오면 그때 별도 스텝으로 다룬다(TODO로 남김, 지금 설계에 자리만 잡아 두지 않는다 — 근거 없는 선제 대응은 이 프로젝트가 반복적으로 피해 온 패턴이다).

## 5. ETL 실행 로그

### 5.1 목록

`SourceFileLoadRun.objects.select_related('upload').order_by('-started_at')`를 최신순으로, 페이지당 적당한 건수(예: 20건, 페이지네이션은 Django 기본 `Paginator` 사용 — 이번 설계에서 페이지 크기 외 세부는 확정하지 않는다)만큼 보여준다. 컬럼: 파일명(`upload.original_filename`), 데이터셋, dry-run 여부, 상태(`get_status_display`), **고아 상태 배지**(`is_possibly_orphaned` — 이미 `source_data`에 구현돼 있는 프로퍼티를 그대로 재사용, 새로 만들지 않는다), 읽음/생성/갱신/스킵/에러, 걸린 시간(`finished_at - started_at`, 진행 중이면 "진행 중"으로 표시).

### 5.2 상세 — 새로 필요한 페이지 (source_data가 아니라 dashboard에 둔다)

`source-file-management-design-proposal.md`는 "개별 실행(run) 하나마다 별도 상세 페이지"를 명시적으로 범위 밖으로 미뤄 뒀다(그 문서 §5, "TODO, 로그가 길어 별도 페이지가 필요해지면 추가"). 지금이 바로 그 "필요해진 시점"이다 — 다만 이 상세 페이지를 **`source_data`에 추가하지 않고 `dashboard`에 새로 만든다**: `source_data`의 실행 트리거(`trigger_run` 등)는 "적재를 관리/조작"하는 쓰기 성격의 기능이고, 이 상세 페이지는 순수 조회(로그 열람)라 대시보드의 "읽기 전용 보고" 성격에 더 맞는다 — 이미 테스트를 통과한 `source_data`의 기존 코드를 이번 스텝을 위해 다시 건드리지 않는다는 원칙과도 맞는다.

- `log_excerpt`(앞/뒤 일부, 이미 `SourceFileLoadRun`에 저장돼 있음)를 그대로 보여준다.
- **전체 로그 다운로드**: `log_file`은 `FileField`인데, `source-file-management-design-proposal.md` §1.4가 "관리자 전용 내부 도구라 원본 데이터 파일을 브라우저에 직접 노출할 이유가 없다"는 근거로 `MEDIA_URL` 공개 서빙을 아예 안 붙이기로 했었다 — 로그 파일 다운로드 링크를 그냥 `log_file.url`로 만들면 이 결정과 충돌한다(로그 파일 전용으로 서빙을 열어도 결국 같은 `MEDIA_ROOT` 아래 나머지 원본 데이터 파일까지 URL 경로 추측으로 노출될 위험이 생긴다). **그래서 정적 서빙을 여는 대신, `dashboard`에 스트리밍 다운로드 전용 뷰를 하나 둔다** — `FileResponse(run.log_file.open('rb'), as_attachment=True)`로 로그 파일 내용만 Django 뷰를 거쳐 흘려보낸다. `urls.py`에 `static()`을 추가하지 않으므로 원본 원천파일이 함께 노출될 위험이 없다 — 기존 결정을 다시 열지 않고 그대로 유지하면서 이번 요구(다운로드)만 만족시키는 절충이다.

## 6. 화면 구성 — 단일 페이지(탭 분리 안 함)

| 안 | 장점 | 단점 |
|---|---|---|
| 탭 또는 별도 페이지로 분리(현황/로그) | 각 섹션이 더 넓게 보임 | 이 프로젝트 템플릿 어디에도 탭 UI가 쓰인 적이 없다 — 처음 도입할 만큼 필요성이 크지 않다. "지금 파이프라인이 잘 돌고 있는지"를 한눈에 보려는 대시보드의 목적상, 클릭해서 넘어가야 하는 구조는 오히려 목적에 안 맞는다 |
| **단일 페이지, 위(모델 현황)/아래(ETL 로그) 두 섹션으로 스택(추천)** | 목적(파이프라인 상태를 한눈에)에 정확히 맞고, §3의 "폴링 하나로 두 섹션을 함께 갱신"과도 자연스럽게 맞아떨어진다(한 페이지 안에 있어야 하나의 폴링 wrapper로 감쌀 수 있다) | 두 섹션이 다 커지면 페이지가 길어질 수 있음 — ETL 로그는 §5.1에서 이미 페이지네이션으로 길이를 제한하기로 했다 |

**추천(확정): 단일 페이지.** `/dashboard/` 하나에 위(모델 현황 표) + 아래(ETL 로그 목록, 페이지네이션)를 두고, 로그 목록의 각 행을 클릭하면 `/dashboard/runs/<run_id>/`(§5.2 상세)로 이동한다.

## 7. URL 초안

| URL | 역할 |
|---|---|
| `/dashboard/` | 메인 페이지(모델 현황 + ETL 로그 목록) |
| `/dashboard/status-fragment/` | htmx 폴링 대상 — 진행 중인 실행이 있을 때만 본문 전체를 갱신 |
| `/dashboard/runs/<run_id>/` | 실행 1건 상세(로그 미리보기 + 전체 로그 다운로드 링크) |
| `/dashboard/runs/<run_id>/log-download/` | 로그 파일 스트리밍 다운로드(정적 서빙 대신 뷰 경유) |

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 `dashboard` 앱 코드(`services.py`/`views.py`/`urls.py`/템플릿) 작성~~ — 이번 스텝에서 구현됨(아래 "구현 완료" 섹션 참고)
- 주소 검색/조회 화면 설계 — 별도 스텝
- `LegalRegion`/`Building`/`DetailAddress` 로더 구현
- `AddressAdditionalInfo` 단독 실행 지원(source-file-management-design-proposal.md의 기존 TODO) — 풀리면 §1.4의 "최근 적재 시각 공백" 각주도 함께 정리해야 함
- 캐싱 도입 여부(§4) — 실제 데이터 규모가 커지는 시점에 재검토
- 페이지네이션 페이지 크기 등 ETL 로그 목록의 세부 UI 파라미터 — 이번 스텝은 20건/페이지로 확정해 구현했으나 조정 여지는 열어 둠

## 구현 완료 (2026-07-29)

설계안을 그대로 구현했다. 편차는 없다 — 필드/쿼리/폴링/URL 구조 모두 설계안 §0~§7 그대로.

### 생성/수정된 파일

- 신규 앱 `dashboard`(`services.py`/`views.py`/`urls.py`/`admin.py`·`models.py`는 기본 스텁 그대로/`templates/dashboard/{index,run_detail,_dashboard_body}.html`/`tests.py`) — **자체 모델·마이그레이션 없음**(`makemigrations dashboard` = "No changes detected", 설계안대로)
- `theDataModeling_Address/settings.py` — `INSTALLED_APPS`에 `dashboard` 추가
- `theDataModeling_Address/urls.py` — `/dashboard/` → `dashboard.urls` 연결

### 구현 세부

- `dashboard/services.py`의 `MODEL_ROWS`가 §1.2 표를 코드로 그대로 옮긴 것이다 — 계열/모델/라벨/`is_active` 유무/대응 `SourceDataset` 목록/상태 키 6-튜플 리스트. `get_model_summary()`는 §2.2에서 설계한 대로 (a) `is_active` 있는 모델은 `.aggregate(total=Count, active=Count(filter=Q))` 한 번, (b) 없는 모델은 `.count()` 한 번, (c) "최근 적재 시각"은 전체 데이터셋을 한 번에 묶는 `.values('upload__source_dataset').annotate(Max('finished_at'))` 쿼리 하나만 미리 만들어 재사용한다. `AddressJibun`처럼 데이터셋이 2개인 모델은 두 값 중 늦은 시각을 취한다(파이썬 레벨에서 비교, 별도 쿼리 추가 없음).
- `is_any_run_active()`는 `SourceFileLoadRun.objects.filter(status=RUNNING).exists()` 그대로 — dry-run도 `RUNNING` 상태를 거치므로 폴링 판단에 포함된다(§3에서 의도한 대로).
- `_dashboard_body.html`이 모델 현황 표 + ETL 로그 목록을 함께 담은 공용 partial이고, `index.html`(최초 전체 페이지)과 `status_fragment` 뷰(폴링 응답) 둘 다 이 템플릿 하나를 쓴다 — 마크업 중복 없음. 폴링 트리거는 `poll`(=`is_any_run_active()`) 컨텍스트 값 하나로만 조건부 렌더링되고, `source_data`의 기존 패턴과 똑같이 `hx-trigger="load delay:3s"` + `hx-swap="outerHTML"`을 쓴다.
- `run_log_download`는 `FileResponse(run.log_file.open('rb'), as_attachment=True)`로 구현 — `MEDIA_URL` 정적 서빙은 여전히 `urls.py`에 연결하지 않았다(설계안 §5.2 결정 유지).
- ETL 로그 목록은 Django 기본 `Paginator`, 페이지 크기 20(설계안이 예시로 든 값을 그대로 확정).

### `manage.py test` 결과

```
Ran 82 tests in 0.198s

OK
```

기존 64개(address 41 + source_data 23... 등) + `dashboard` 신규 18개(`get_model_summary` 집계 로직 7 — 데이터셋 매핑 없음/원천 미확보 분류, 활성·비활성 분리, `is_active` 없는 모델의 None 반환, 다중 데이터셋 최댓값 선택, `AddressAdditionalInfo`의 "로더는 있으나 집계 자체는 정상 동작" 케이스 포함, `is_any_run_active` 3, 뷰 스모크 8 — 인덱스/폴링 유무/상세/404/로그 다운로드/페이지네이션) = 82개, 전부 통과. `manage.py check`/`makemigrations --check`도 이상 없음.

추가로 실제 개발 DB(`db.sqlite3`, 현재 대부분 0행)에 대고 `manage.py runserver`로 `/dashboard/` 페이지를 직접 렌더링해 육안 확인했다 — 상태 배지(정상 운영 3건/원천 미확보 3건/데이터셋 매핑 없음 2건/로더 미구현·UI 차단 각 1건 = 10개 모델 행 전부)가 §1.2 표와 정확히 일치하게 나타났다.

## 후속 수정 (2026-07-30) — §1.2 상태 분류가 이후 세션들의 실제 진행을 반영하지 못하고 방치돼 있던 문제

`DetailAddress`용 `load_detail_address_data` 로더를 새로 붙이면서(etl-architecture-proposal.md §5.8) `MODEL_ROWS`의 `DetailAddress` 행을 고치다가, 나머지 행들도 감사해 보니 위 §1.2/구현 완료 절의 상태 분류가 **2026-07-29 작성 시점 스냅샷 그대로 방치돼 있었다**는 걸 발견했다 — `status_key`는 코드 상수라 실제 로더 연결/실데이터 적재 여부와 무관하게 사람이 직접 갱신해야만 바뀌는데, 그 이후 세션들에서 아래 4개 모델이 전부 실제로 조건을 만족했는데도 아무도 다시 손대지 않았다:

| 모델 | 2026-07-29 당시 상태 | 실제로 언제 해소됐나 |
|---|---|---|
| `LegalRegion` | 원천 미확보 | 같은 날(2026-07-30 세션 이전) `load_legal_region_data` 구현 + 세종 53,387건 실적재 |
| `Building` | 원천 미확보 | `load_building_data` 구현 + 세종 56,259건 실적재(사용자가 세션 사이에 직접 UI로 실행) |
| `AddressJibun` | 로더 미구현(원천 확보) | `LegalRegion` 확보로 의존성 해소 + 세종 32,978건 실적재 |
| `AddressAdditionalInfo` | 로더 있음(UI 실행 차단) | `load_address_additional_info_data`(단독 커맨드) 추가로 UI 실행 차단 해소 + 세종 27,919건 실적재 |

4개 모두 실제 DB(로더 연결 여부는 `LOADER_COMMAND_MAP`, 행 수는 직접 쿼리)로 재확인한 뒤 `'operational'`로 갱신했다. 그 결과 `'source_unconfirmed'`/`'loader_missing_dependency'`/`'loader_exists_ui_blocked'` 세 상태 키를 참조하는 `MODEL_ROWS` 행이 하나도 남지 않아, `RunStatus.PENDING`을 제거했던 것과 같은 원칙("아무도 대입하지 않는 값은 남기지 않는다")으로 `SOURCE_STATUS_LABELS`에서 세 값을 전부 삭제했다(5개 → 2개: 정상 운영/데이터셋 매핑 없음). `_dashboard_body.html`의 배지 색상 분기도 `'원천 미확보'` 조건을 제거해 단순화하되, 향후 새 상태 키가 추가되고 템플릿이 안 갱신되는 경우를 위한 `warning` catch-all(`else` 분기)은 방어적으로 남겼다.

**테스트**: 이제 발생할 수 없는 상태 텍스트를 검증하던 `test_source_unconfirmed_model_status_gets_neutral_badge`/`test_loader_missing_dependency_gets_warning_badge` 2개를 삭제. `test_source_unconfirmed_models`는 4개 모델 전부 `'operational'`을 검증하는 `test_previously_stale_models_now_operational`로 교체(개수는 그대로, 대상만 확장). `test_latest_loaded_at_takes_max_across_multiple_datasets`/`test_address_additional_info_marked_ui_blocked_but_query_still_works`는 각자의 핵심 검증(다중 데이터셋 최댓값 선택, 집계 쿼리 자체 동작)은 유지하되 이제 틀린 상태 텍스트 어서션만 제거·문서(docstring) 갱신 — 후자는 이름도 `test_address_additional_info_latest_loaded_at_aggregation_works`로 바꿨다(더 이상 "UI 차단" 케이스가 아니므로). 순 테스트 수는 82(원본) 기준 흐름과 별개로 이번 수정 자체로는 -2(삭제 2개, 대체 1개는 개수 불변) — 프로젝트 전체 264개(266-2), 전부 통과. `manage.py check`/`makemigrations --check` 이상 없음, 마이그레이션 없음(상태 라벨/템플릿/테스트만 변경, 모델 변경 없음). Playwright로 실제 대시보드 재확인 — 10개 모델 행 중 8개가 "정상 운영", 2개(AdministrativeRegion/RegionMapping)만 "데이터셋 매핑 없음"으로 표시됨을 확인했다.
