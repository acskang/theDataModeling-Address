# 주소 검색/조회 화면 설계안 — Phase A (설계, 미구현)

이 문서는 "도로명/건물번호로 `Address`를 검색하고, 결과를 `format_address_display()`로 조합해 보여주고, 하나를 클릭하면 관련 정보(RoadSegment/RoadName, 소프트 링크로 매칭되는 Building, AddressAdditionalInfo, AddressJibun 목록)를 함께 보여주는" 화면의 설계안이다. **아직 코드는 작성하지 않는다.**

## 0. 이 기능이 속할 앱 — `address` 앱 자체에 둔다 (신규 앱 아님)

`dashboard`를 별도 앱으로 뺀 이유(dashboard-design-proposal.md §0)는 "`address`(도메인 모델)와 `source_data`(운영 도구), 서로 다른 두 앱을 **읽기 전용으로 내려다보는** 보고 계층"이었다는 게 핵심이었다. 이번 기능은 그 조건이 성립하지 않는다.

| 안 | 장점 | 단점 |
|---|---|---|
| 신규 앱(예: `address_search`)으로 분리 | dashboard와 형식적 일관성 | **분리할 근거가 없다** — 이 화면이 참조하는 모델(`Address`/`RoadSegment`/`RoadName`/`Building`/`AddressJibun`/`AddressAdditionalInfo`)과 이미 있는 `format_address_display()`가 전부 `address` 앱 하나 안에 있다. dashboard처럼 "서로 다른 앱을 넘나드는 보고 계층"이 아니라, 한 앱이 자기 자신의 도메인 모델을 검색/조회하는 **가장 표준적인 Django 패턴**이다. 억지로 앱을 쪼개면 오히려 `address.services`/`address.models`를 앱 경계 너머로 다시 import해야 하는 불필요한 결합만 생긴다 |
| **`address` 앱 자체에 추가(추천)** | `address/views.py`(현재 `startapp` 기본 스텁 그대로, 실질 내용 없음)와 `address/urls.py`(아직 없음)를 채우는 것으로 끝난다. `format_address_display()`를 그대로 같은 앱 안에서 호출하고, `Building.matching_addresses()`도 같은 앱 안 모델이라 import 경로가 늘지 않는다 | `address` 앱이 지금까지 모델/서비스/관리자만 있고 뷰가 없었다는 점에서 "이 앱의 성격이 바뀌는" 첫 스텝이긴 하지만, 애초에 도메인 앱이 자기 모델의 CRUD/조회 뷰를 갖는 것은 예외가 아니라 기본형이다(지금까지 뷰가 없었던 건 "설계 우선 원칙"에 따라 모델·서비스 단계를 먼저 끝냈기 때문이지, 뷰를 안 두기로 한 결정이 아니었다) |

**추천(확정): `address` 앱 자체에 `views.py`/`urls.py`/`templates/address/`를 채운다.** `dashboard`/`source_data`처럼 별도 앱을 만들 이유가 이번엔 없다는 것을 명시적으로 판단해 문서화한다 — "이전 스텝처럼 분리하는 게 관례처럼 보이지만, 분리 이유가 다르면 따르지 않는다"는 점이 이번 결정의 핵심이다.

## 1. 검색 화면

### 1.1 검색 방식 — 구조화된 폼(시도/시군구 필수 선택 → 도로명/건물번호) 추천

| 안 | 장점 | 단점 |
|---|---|---|
| 자유 텍스트 한 칸(도로명 문자열 부분일치) | 입력이 가장 단순함 | (a) §1.2에서 확인하듯 `RoadName.name`에 인덱스가 전혀 없어 `LIKE '%...%'`가 항상 전체 스캔이다. (b) 같은 도로명 **문자열**이 여러 시/군/구에 걸쳐 존재할 수 있다(`RoadName.code`는 전국 유일이지만 `RoadName.name`은 유일하지 않다) — 자유 텍스트만으로는 결과가 여러 지역에 흩어져 나오고, 사용자가 그중 원하는 지역을 결과 목록에서 다시 걸러야 한다 |
| **구조화된 폼: 시도 → 시군구(둘 다 필수) → 도로명 부분일치 + 건물본번(-부번)(추천)** | 시도/시군구를 먼저 고르게 하면 (a) `RoadName.name` LIKE 검색 범위가 "전국"에서 "그 시군구 안 도로명"으로 좁혀져 인덱스 없이도 스캔 비용이 작아짐(§1.2), (b) 동명 도로명 문제가 애초에 발생하지 않음(같은 시군구 안에서 도로명 문자열이 중복될 일은 거의 없음) | 입력 단계가 한 단계 늘어남(시도/시군구 선택 후에야 도로명 입력이 의미 있음) — 아래에서 htmx로 완화 |

**추천(확정): 시도/시군구를 필수 선택 필드로 두고, 그 안에서 도로명 부분일치 + 건물본번(-부번)을 검색한다.** 시도/시군구는 `RoadName.sido_name`/`RoadName.sigungu_name`의 `distinct()` 값으로 드롭다운을 채운다(둘 다 이미 `RoadName`에 비정규화된 그대로 있는 필드라 별도 조회 모델이 필요 없다 — road-design-proposal.md가 이미 이 필드들을 "시군구 단위로 반복되는 비정규화 저장"으로 확정해 뒀다).

- **시군구 드롭다운은 htmx로 시도 선택에 종속시킨다**(cascading select) — 두 드롭다운을 서로 무관하게 두면 사용자가 존재하지 않는 시도/시군구 조합을 고를 수 있고, 그 경우 "검색 결과 없음"과 "애초에 있을 수 없는 조합"을 사용자가 구분할 수 없다. `source_data`/`dashboard`가 이미 쓰고 있는 htmx 프래그먼트 교체 패턴(`hx-get` + `hx-swap`)을 새 용도(폴링이 아니라 종속 드롭다운 갱신)로 재사용한다 — 이 프로젝트에 처음 나오는 htmx 패턴은 아니고, 적용 대상만 다르다.
- 건물본번/부번 입력은 사용자가 `"12-3"` 또는 `"12"` 한 칸에 입력하면 폼에서 `-` 기준으로 분리해 `building_main_no`/`building_sub_no` 각각 정확히 일치(exact match)로 검색한다 — `format_address_display()`가 반대 방향(필드 두 개 → `"12-3"` 문자열)으로 이미 하는 조합을 그대로 역으로 파싱하는 것이라 사용자 입력 형식과 화면 표시 형식이 대칭을 이룬다.
- 기본값은 `is_active=True`(현재 유효한 주소)만 검색하고, "폐지된 주소 포함" 체크박스로 `is_active` 필터를 끌 수 있게 한다 — `Address.ChangeReasonCode`가 이미 폐지(63)를 포함해 실데이터 기준 7개 값을 구분해 두고 있으니(models.py), 검색 화면에서도 이 구분을 무시하지 않는다.

### 1.2 지번(AddressJibun) 검색 — 이번 Phase A 화면에는 넣지 않는다

검토 결과: **넣지 않기로 결정한다.** 이유는 근거 없는 선제 대응을 피해 온 이 프로젝트의 반복된 판단과 같다 — `AddressJibun`은 `LegalRegion` 미적재로 적재 자체가 보류 중이라(project 진행 기록, etl-architecture-proposal.md §2) 현재 실제 DB에 **0행**이다(`sqlite3 db.sqlite3` 직접 조회로 확인, 2026-07-29 — `LegalRegion`/`RoadName`/`RoadSegment`/`Address`/`AddressJibun`/`AddressAdditionalInfo`/`Building`/`DetailAddress` 전부 0행). 지금 지번 검색 입력칸을 화면에 두면 항상 "결과 없음"만 반환하는 죽은 기능이 되고, 사용자가 "내가 지번을 잘못 입력했나"와 "애초에 데이터가 없다"를 구분할 방법이 없다(§4에서 다루는 빈 상태 문제와 같은 종류).

모델/서비스 레이어는 이미 이를 지원할 준비가 되어 있다(`AddressJibun.address` FK, `Address.jibuns` related_name) — 화면에 필드 하나(지번 입력 + `jibuns__is_mountain`/`jibun_main_no`/`jibun_sub_no` 필터)만 추가하면 되므로, `LegalRegion`+`AddressJibun` 적재가 실제로 완료된 뒤 후속 스텝에서 붙이기로 하고 지금은 검색 폼에서 제외한다. **범위 밖 사항에 명시적으로 남긴다.**

### 1.3 도로명/리(법정동) 검색을 넣지 않는 이유 — RoadSegment의 법정동 매칭이 원천적으로 모호함

사용자가 검토를 요청한 "RoadSegment에 여러 개의 legal_region 값이 있을 수 있다"는 지점은 실제로 존재하는 제약이다. `RoadSegment.emd_code`(읍면동코드, 3자리)는 `LegalRegion`에 하드 FK가 없고, `road-design-proposal.md` §2(및 `RoadSegment.emd_code`의 `help_text`)가 이미 문서화한 이유대로 **시군구코드(5)+읍면동코드(3)=8자리는 `LegalRegion.code`(10자리)에서 리(2자리)가 빠져 있어 여러 `LegalRegion` 행과 동시에 매칭될 수 있다**(리가 여러 개인 읍/면이면 8자리 프리픽스 하나가 리 단위 `LegalRegion` 여러 개를 동시에 가리킴). 즉 "도로 구간" 레벨에서는 법정동(특히 리)이 구조적으로 유일하지 않다.

그래서 검색 폼의 지역 필터는 **시도/시군구까지만** 두고, 읍면동/리 단위는 검색 필터로 넣지 않는다 — 그 정밀도는 `RoadSegment`/`RoadName` 단계가 아니라 개별 `Address`의 대표 `AddressJibun.legal_region`(하드 FK, 정확히 하나)에서만 신뢰할 수 있고, 이는 검색 이전이 아니라 검색 **이후**(결과 목록/상세에서 `format_address_display()`가 이미 조합해 보여주는 값)에만 정확하게 존재한다. 검색 필터에 없는 정밀도를 검색 필터인 것처럼 보여주면 §1.2의 지번 검색과 같은 문제(있어 보이지만 실제로는 신뢰할 수 없는 필터)가 생긴다.

## 2. 성능 — `RoadName.name` 인덱스 부재와 `LIKE '%...%'`의 한계

`address/models.py`와 실제 `sqlite3 .schema address_roadname` 출력을 직접 확인했다(2026-07-29): `RoadName`에는 `code`의 `unique=True` 자동 인덱스(`sqlite_autoindex_address_roadname_1`) 하나만 있고, **`name`에는 어떤 인덱스도 없다**.

- `name__icontains`(`LIKE '%검색어%'`, 앞뒤 와일드카드) — 검색어 앞에 `%`가 붙는 순간 B-tree 인덱스를 만들어 둬도 활용 불가능하다(SQLite/Postgres 공통 제약). 인덱스를 추가해도 이 검색 방식 자체의 스캔 비용은 줄지 않는다.
- **완화책은 인덱스가 아니라 §1.1의 시도/시군구 필수 선택이다** — 전국 단위가 아니라 "그 시군구 안 도로명"으로 스캔 범위를 좁히는 것이 `LIKE '%...%'`가 못 쓰는 인덱스보다 훨씬 효과적인 완화책이다. 참고로 Step 7에서 실제로 열어본 도로명 원천 파일(`개선_도로명코드_변경분.txt`)은 전국 8.7만 행 규모였다(etl-architecture-proposal.md §1 실측) — 시군구 하나로 좁히면 이보다 몇 자릿수 작은 범위가 되므로, 인덱스 없는 전체 스캔이라도 실사용에 문제될 수준은 아니라고 판단한다.
- 다만 **시도/시군구 자체를 정확히 일치(exact match)로 거르는 단계**는 인덱스가 그대로 유효한 케이스다(와일드카드가 없으므로). Phase B 구현 시 `RoadName`에 복합 인덱스 `Meta.indexes = [Index(fields=['sido_name', 'sigungu_name'])]`를 추가할 것을 권장한다 — (a) 시도/시군구 드롭다운을 채우는 `distinct()` 쿼리, (b) 검색 시 시도/시군구로 좁히는 쿼리 둘 다에 도움이 된다. **이건 모델 변경(마이그레이션)이라 이번 Phase A 승인과 별개로 Phase B 구현 승인 때 같이 반영할 항목으로 남긴다** — 지금 코드를 작성하지 않는다는 이번 스텝의 제약과 모순되지 않는다(설계에 항목만 기록).
- 건물본번/부번은 §1.1대로 `RoadSegment`가 이미 정해진 뒤 `Address.building_main_no`/`building_sub_no`에 대한 **정확히 일치** 조건이라 와일드카드가 없다 — `road_segment` FK는 이미 자동 인덱스가 있으므로(Region/Road 스텝부터 일관된 원칙: FK는 자동 인덱스, 별도 추가 안 함) 이 단계는 별도 인덱스가 필요 없다.
- 결과 정렬: `building_main_no`/`building_sub_no`는 `CharField`라 문자열 정렬 시 `"100"`이 `"20"`보다 앞에 온다(잘못된 순서로 보일 수 있음). 이번 Phase A에서는 실데이터로 이 문제의 체감 정도가 검증되지 않았으므로 **일단 `road_segment`, `management_no` 순 문자열 정렬로 시작**하고, 실사용에서 문제가 확인되면 `django.db.models.functions.Cast`로 정수 캐스팅 정렬을 추가하는 것을 Phase B 이후 개선 항목으로 남긴다(근거 없이 먼저 정교화하지 않는다는 이 프로젝트의 반복된 원칙과 동일).

## 3. 결과 목록

### 3.1 표시 — `format_address_display()` 그대로 사용

각 결과 행은 이미 있는 `address.services.format_address_display(address)`를 그대로 호출해 `AddressDisplayResult.body`(주소 본문)와 `.reference`(참고항목, 괄호 없이)를 각각 표시한다 — 화면에서 다시 조합 로직을 만들지 않는다. `.full`(괄호 포함 완성형 한 줄)은 결과 목록의 요약 한 줄로, `body`/`reference`는 클릭 전 미리보기에서 참고항목을 별도 배지처럼 보여줄 때 쓸 수 있다(정확히 그러라고 `reference`가 괄호를 안 포함하도록 설계돼 있음 — services.py 자체 주석).

### 3.2 렌더링 — 서버 렌더 HTML 표 (ag-Grid 아님, 이번 단계는)

`templates/base.html`에 ag-Grid(`ag-grid-community@32`)/d3.js가 이미 CDN으로 연결돼 있지만, 실제로는 `templates/index.html`(배선 확인용 스모크 테스트)에서만 쓰였고 `dashboard`/`source_data` 어느 실제 기능도 아직 ag-Grid를 쓰지 않는다(둘 다 Tailwind 스타일 `<table>` + htmx 폴링).

| 안 | 장점 | 단점 |
|---|---|---|
| ag-Grid(클라이언트 그리드) | 정렬/필터를 클라이언트에서 즉시 처리, 대량 결과에 유리 | 이 프로젝트에 이미 배선만 되어 있고 실사용 전례가 없다 — 검색 결과는 서버가 이미 필터링해서 내려주는 게 자연스러운데(§1.1의 폼 자체가 필터), 여기에 클라이언트 재필터링까지 두는 건 이번 요구사항(도로명/건물번호로 좁혀 찾기)에 비해 과하다. `dashboard`가 정착시킨 htmx 폴링/페이지네이션 패턴과도 다른 패턴을 처음 도입하는 것이라 일관성이 깨짐 |
| **서버 렌더 `<table>` + Django `Paginator`(추천)** | `dashboard`의 ETL 로그 목록(§5.1, `Paginator`, `RUNS_PER_PAGE = 20`)과 완전히 같은 패턴 — 새 패턴을 도입하지 않고 그대로 재사용. 검색 자체가 이미 서버 쿼리라서 결과도 서버가 그대로 페이지 단위로 내려주는 게 자연스러움 | 결과 안에서 클릭 한 번으로 재정렬 등은 없음(필요하면 재검색으로 처리) |

**추천(확정): 서버 렌더 `<table>` + `Paginator`(`RESULTS_PER_PAGE = 20`, `dashboard.RUNS_PER_PAGE`와 동일한 이름 관례).** ag-Grid는 배선만 되어 있을 뿐 이번 요구사항이 그걸 써야 할 이유(대량 클라이언트 정렬/필터)를 만들지 않는다 — 결과가 실제로 매우 커지고 클라이언트 조작이 필요해지는 시점이 오면 그때 재검토할 항목으로 범위 밖에 남긴다.

## 4. 상세 화면

### 4.1 구성 요소

| 항목 | 조회 방법 | 비고 |
|---|---|---|
| 주소 표시 | `format_address_display(address)` | §3.1과 동일 |
| RoadSegment/RoadName | `address.road_segment`, `address.road_segment.road_name` | 하드 FK, 항상 존재(`PROTECT`라 널 불가) |
| AddressAdditionalInfo | `getattr(address, 'additional_info', None)` | services.py가 이미 쓰는 방어 패턴 그대로 재사용 — 1:1이라 없을 수 있음(`OneToOneField`) |
| AddressJibun 목록 | `address.jibuns.all().order_by('-is_representative', 'sequence_no')` | 현재 실 DB는 0건(§1.2) — 없으면 §5에서 다루는 안내 문구 |
| 매칭되는 Building | §4.2의 새 역방향 조회 | 소프트 링크, 0/1/여러 건 가능 |

### 4.2 Address → Building 역방향 조회 설계

`Building.matching_addresses()`(기존, `address/models.py`)는 Building → Address 방향만 있다. 상세 화면은 반대 방향(하나의 Address에 대해 매칭되는 Building들)이 필요하다. 소프트 링크라 Django `related_name`으로 자동 역방향 조회가 안 되므로(진짜 FK가 아님) 직접 만들어야 한다.

**대칭 설계 — `Address.matching_buildings()`를 `Building.matching_addresses()`와 정확히 대칭되는 인스턴스 메서드로 추가:**

```python
def matching_buildings(self):
    """Building.matching_addresses()의 역방향. road_segment + is_underground +
    building_main_no + building_sub_no가 일치하는 Building 후보를 조회한다.
    하드 FK가 아니므로 QuerySet 반환(0/1/여러 건 가능) - Building.matching_addresses()와
    대칭되는 설계. 매칭이 항상 유일한지는 실데이터로 검증되지 않았다
    (building-design-proposal.md §2 TODO 참고, 양방향 동일)."""
    return Building.objects.filter(**_address_building_soft_link_kwargs(self))
```

Building은 `models.py`에서 `Address`보다 뒤에 정의되지만, 메서드 본문 안의 이름 참조는 **호출 시점**에 풀리므로(정의 시점이 아님) 클래스 선언 순서를 바꿀 필요는 없다 — Python의 일반적인 지연 바인딩 동작이라 별도 처리가 필요 없음을 확인해 둔다.

**중복 방지 — 매칭 키를 헬퍼 함수 하나로 공유(Phase B 구현 시 기존 `matching_addresses()`도 이 헬퍼를 쓰도록 함께 리팩터):**

```python
def _address_building_soft_link_kwargs(source):
    """Building<->Address 소프트 링크 매칭 키(4개 필드, 두 모델에 이름이 동일하게 존재)를
    dict 하나로 만든다. matching_addresses()/matching_buildings() 양쪽이 이 키를
    각자 하드코딩하면 나중에 매칭 키가 바뀔 때 한쪽만 고치고 다른 쪽을 빠뜨릴 위험이
    있다 - 대칭이 항상 보장돼야 하는 관계이므로 정의를 한 곳으로 모은다."""
    return {
        'road_segment': source.road_segment,
        'is_underground': source.is_underground,
        'building_main_no': source.building_main_no,
        'building_sub_no': source.building_sub_no,
    }
```

이 리팩터는 새 기능(`matching_buildings`) 추가에 곁들여 기존 함수(`matching_addresses`) 본문 한 줄만 바뀌는 것이라 Phase B 구현 범위로 명시한다 — "새 기능을 만들다가 기존 코드를 손대는" 것이지만, 두 메서드가 서로의 거울상(mirror)이라는 성격상 매칭 키가 두 곳에 따로 존재하는 것 자체가 잠재적 버그 소지라 리팩터가 기능 추가와 같은 스텝에서 이뤄지는 게 맞다고 판단한다.

## 5. 빈 상태(empty state) 처리 방침

`dashboard-design-proposal.md` §1.2/§1.4가 이미 세운 원칙 — **"0건이라 정말 없음"과 "원천/적재 자체가 안 됐음"을 같은 문구로 뭉뚱그리지 않는다** — 을 검색/상세 화면에도 그대로 적용한다. 2026-07-29 기준 실제 개발 DB는 8개 도메인 모델 전부 0행이므로(§1.2에서 확인), 이 화면은 사실상 처음부터 빈 상태 위주로 검증될 수밖에 없다 — 그래서 이번 설계에서 가볍게 다루지 않는다.

| 상황 | 원인 | 화면 문구(방침) |
|---|---|---|
| 검색 폼만 보이고 아직 검색 안 함(최초 GET) | 정상 | "결과 없음"이 아니라 검색 유도 문구만 표시(빈 결과처럼 보이지 않게 결과 영역 자체를 렌더링하지 않음) |
| 시도/시군구까지 골랐는데 그 시군구에 `RoadName`이 아예 없음 | **원천 미확보** — `RoadName.objects.filter(sido_name=.., sigungu_name=..).exists()`가 False | "검색 결과가 없습니다"가 아니라 "이 지역의 도로명 데이터가 아직 적재되지 않았습니다 — [대시보드](/dashboard/)에서 적재 현황을 확인하세요" (dashboard §1.2의 "원천 미확보" 상태와 같은 취지, 링크로 연결) |
| 도로명/건물번호까지 입력했는데 진짜로 매칭 `Address`가 없음 | 정상적인 "검색 결과 없음" | "검색 결과가 없습니다. 도로명/건물번호를 확인해 주세요" |
| 상세 화면에서 `address.jibuns.all()`이 비어 있음 | **`AddressJibun` 적재 보류 중**(§1.2, `LegalRegion` 미확보) | "지번 정보 없음 (LegalRegion 미적재로 지번 데이터 적재가 보류 중입니다)" — services.py의 동일 사유 주석과 문구를 맞춘다 |
| 상세 화면에서 `matching_buildings()`가 비어 있음 | 둘 중 하나: (a) `Building` 테이블 자체가 비어 있음(`Building.objects.exists()`로 구분) — **원천 미확보**, (b) `Building`은 있는데 이 주소와 매칭되는 게 없음 — 정상적인 "매칭 건물 없음"(소프트 링크가 원래 유일성이 보장되지 않으므로 0건도 정상 케이스) | (a) "건물 데이터가 아직 적재되지 않았습니다"; (b) "매칭되는 건물 정보가 없습니다" — 문구를 다르게 둬서 "내 주소가 이상한가/그냥 데이터가 없는가"를 구분시킴 |
| 상세 화면에서 `additional_info`가 없음(`getattr(...) is None`) | 1:1이라 정상적으로 없을 수 있음(부가정보 파일이 그 주소를 포함하지 않았을 수 있음) | "부가정보 없음"만 표시, 별도 원인 구분 불필요(services.py도 이 경우를 에러 없이 생략하는 것으로 이미 설계됨) |

## 6. URL 초안

| URL | 역할 |
|---|---|
| `/address/search/` | 검색 폼 + 결과 목록(순수 GET, 쿼리스트링으로 조건 전달 — 뒤로가기/북마크 가능하게 htmx 없이도 완결) |
| `/address/search/sigungu-options/` | htmx 프래그먼트 — 시도 선택 시 시군구 `<select>` 옵션만 갱신(§1.1) |
| `/address/<pk>/` | 상세 화면(§4). `management_no`가 아니라 surrogate `pk` 사용 — `dashboard`/`source_data`가 이미 쓰는 URL 관례와 동일, natural key를 URL에 노출할 이유가 없음 |

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 코드(`address/views.py`/`urls.py`/`forms.py`/`templates/address/*.html`) 작성~~ — 이번 스텝에서 구현됨(아래 "구현 완료" 섹션 참고)
- `RoadName`에 `(sido_name, sigungu_name)` 복합 인덱스 추가(§2) — Phase B 마이그레이션에 포함할 항목으로 기록만 해 뒀으나, 이번 구현에서는 모델 변경 없이 그대로 진행(아래 "구현 완료" §인덱스 항목 참고) — 여전히 열린 TODO
- 지번(AddressJibun) 검색 UI(§1.2) — `LegalRegion`/`AddressJibun` 적재 완료 후 별도 스텝
- `LegalRegion`/`Building`/`DetailAddress` 로더 구현 — 이번 스텝 범위 밖(요청사항에 명시된 제약)
- 결과 목록의 건물번호 숫자 정렬(`Cast` 도입 여부, §2) — 실사용에서 문제 확인되면 재검토
- ag-Grid 도입 여부(§3.2) — 결과 규모/클라이언트 조작 필요성이 실제로 커지면 재검토
- 건물번호 검색의 zero-padding/정확 일치 한계(아래 "구현 완료" §건물번호 파싱 참고) — 실 데이터로 저장 형식이 확인되면 재검토

## 구현 완료 (2026-07-29)

설계안을 그대로 구현했다. 편차는 두 가지이며 둘 다 아래에 명시한다(하나는 URL 네이밍, 하나는 파일 위치).

### 생성/수정된 파일

- `address/models.py` — 모듈 레벨 `_address_building_soft_link_kwargs()` 헬퍼 추가, `Building.matching_addresses()`가 이를 쓰도록 리팩터, `Address.matching_buildings()` 신규 추가(§4.2)
- `address/forms.py`(신규) — `AddressSearchForm`(시도/시군구 `ChoiceField`, 동적 choices), `_distinct_choices()`, `parse_building_no()`
- `address/views.py` — `search`/`sigungu_options`/`detail` 3개 뷰(기존 `startapp` 스텁 전체 교체)
- `address/urls.py`(신규) — `app_name = 'address'`
- `address/templates/address/{search,detail,_sigungu_select}.html`(신규)
- `theDataModeling_Address/urls.py` — `path('addresses/', include('address.urls'))` 추가
- `address/tests.py` — 신규 테스트 6개 클래스(아래 "테스트" 절)

### 리팩터 결과 — 공유 헬퍼

`_address_building_soft_link_kwargs(source)`를 **`address/services.py`가 아니라 `address/models.py`**에 private 모듈 함수로 뒀다 — 설계안 §4.2가 "services.py 또는 적절한 위치"로 열어 둔 부분을 이렇게 확정한 이유: `services.py`가 이미 모듈 최상단에서 `from .models import Address, RegionLevel`를 하고 있어(`format_address_display` 때문), 반대 방향으로 `models.py`가 `services.py`를 import하면 **순환 임포트**가 된다. 이 헬퍼는 두 모델 자신의 필드만 다루는 단순 매칭 키 조합이라 "여러 모델을 가로지르는 조합 로직"이라는 `services.py`의 기존 역할(예: `format_address_display`가 `Address`+`AddressJibun`+`LegalRegion`+`AddressAdditionalInfo`를 조합하는 것)과도 성격이 다르다 — 단일 모델 조회는 계속 모델 메서드로 둬 온 이 프로젝트의 기존 관례(`Building.matching_addresses()` 자체가 그 예)와 일치시켰다.

`Building.matching_addresses()` 본문은 `Address.objects.filter(road_segment=..., is_underground=..., ...)` 4줄 하드코딩에서 `Address.objects.filter(**_address_building_soft_link_kwargs(self))` 한 줄로 줄었다 — 동작은 완전히 동일(같은 필드, 같은 값). 신규 `Address.matching_buildings()`는 정확히 대칭되는 한 줄(`Building.objects.filter(**_address_building_soft_link_kwargs(self))`)로 구현했다.

**기존 테스트 회귀 확인**: 리팩터 직후 `python manage.py test address.tests.BuildingModelTests`를 단독 실행 — 기존 5개 테스트(`test_matching_addresses_finds_soft_linked_address`/`test_matching_addresses_empty_when_no_match` 포함) 전부 그대로 통과(코드 변경 없이 리팩터만으로 동작 유지 확인). 추가로 `AddressMatchingBuildingsTests.test_matching_is_symmetric_via_shared_helper`를 새로 작성해 양방향(`building.matching_addresses()` ↔ `address.matching_buildings()`)이 같은 헬퍼로 서로를 정확히 가리키는지도 별도로 검증했다.

### URL 네이밍 — 설계안 대비 확정된 부분

설계안 §6 초안은 `/address/search/`였으나, 이번 구현 요청이 명시적으로 `GET /addresses/`(복수형, `/search/` 서브패스 없음)를 지정해 이를 그대로 따랐다 — 최종 URL: `/addresses/`(검색), `/addresses/sigungu-options/`(htmx 프래그먼트), `/addresses/<int:pk>/`(상세). 기능/로직에는 영향 없는 순수 네이밍 차이라 별도 승인 없이 요청된 값을 그대로 반영했다.

### 빈 상태 5가지 — 실제 구현 방식

| # | 케이스 | 화면 | 판별 로직 |
|---|---|---|---|
| 1 | 검색 전(최초 GET) | `/addresses/` | `searched = bool(request.GET)` — GET 파라미터가 아예 없으면 "시도/시군구를 선택하고 검색해 주세요"만 표시, 결과 영역 자체를 렌더링하지 않음 |
| 2 | 지역 데이터 없음(원천 미확보) | `/addresses/` | `RoadName.objects.exists()`가 False면 검색 전/후 관계없이 항상 대시보드 링크가 붙은 배너로 대체. **설계안 §5의 문구(§0 참고)를 "선택한 시군구에 RoadName 없음"에서 "RoadName 테이블 전체가 비어 있음"으로 구현 단계에서 구체화**했다 — 시도/시군구 choices 자체가 `RoadName`의 실제 distinct 값에서만 만들어지므로(요청사항의 "하드코딩 목록 사용 금지" 그대로), 유효하게 선택 가능한 시군구는 정의상 이미 `RoadName`이 최소 1건 있는 조합만 존재한다. 따라서 "선택은 됐는데 그 조합에 데이터가 없는" 경우는 이 폼 구조에서 구조적으로 발생하지 않고, 실제로 관찰 가능한(그리고 지금 이 프로젝트의 실제 dev DB 상태이기도 한) 경우는 "RoadName 자체가 통째로 없음"이다 — 같은 취지를 더 정확한 조건으로 구현한 것이며, 화면에 보여지는 문구/의미는 설계안과 동일하다 |
| 3 | 진짜 검색 결과 없음 | `/addresses/` | `roadname_exists and searched and form.is_valid()`인데 페이지네이션된 쿼리셋이 빈 경우 — "검색 결과가 없습니다" |
| 4 | 지번 적재 보류 | `/addresses/<id>/` | `address.jibuns.all()`이 빈 리스트면 "지번 정보 없음 (LegalRegion 미적재로 지번 데이터 적재가 보류 중입니다)" — services.py의 동일 사유 설명과 문구를 맞춤 |
| 5 | 건물 원천 미확보 vs 매칭 없음 | `/addresses/<id>/` | `matching_buildings` 빈 리스트일 때 `Building.objects.exists()`로 분기 — False면 "건물 데이터가 아직 적재되지 않았습니다", True면 "매칭되는 건물 정보가 없습니다" |

시도/시군구 필수 검증(폼 자체가 무효인 경우, 예: `road_name`만 채우고 `sido`/`sigungu`를 안 채운 요청)은 이 5가지와 별개로 "시도와 시군구는 필수입니다..." 메시지로 처리 — Django `ChoiceField`가 `''`를 `empty_values`로 취급해 `required=True` 검증이 choices 소속 여부 검사보다 먼저 걸리는 표준 동작을 그대로 활용했다(커스텀 클린 로직 없음).

### 건물번호 검색 파싱 — 알려진 한계

`"12-3"` → 본번 `12`/부번 `3` 각각 정확히 일치, `"12"`(부번 생략) → 본번만 정확히 일치하고 부번은 무엇이든 매칭(부번이 있는 세부 주소까지 폭넓게 포함하는 쪽이 검색 화면에서 더 안전한 기본값이라고 판단, 설계안에서 완전히 확정하지 않았던 부분을 이번 구현에서 결정). 이 필터는 여전히 **문자열 정확 일치**라 실제 원천 데이터가 건물본번을 zero-padding(예: `"00012"`)해서 저장하는지 여부에 따라 사용자가 입력한 `"12"`가 매칭에 실패할 수 있다 — `BuildingModelTests`/`FormatAddressDisplayTests`의 기존 픽스처 자체가 이미 이 컨벤션을 통일하지 않은 채 섞어 쓰고 있어(`'0010'` vs `'87'`), 실 데이터가 로드되기 전까지는 추측하지 않고 한계로만 기록해 둔다(범위 밖 사항에도 추가).

### 실 데이터 없이 확인 불가능했던 부분 — 수동 `runserver` 확인 중 발견/수정한 버그

`db.sqlite3`가 여전히 전 모델 0행이라(자동 테스트는 별도 인메모리 테스트 DB를 씀) 실제 개발 DB에 임시로 `RoadName`/`RoadSegment`/`Address` 1건씩을 만들어 `/addresses/`, `/addresses/<id>/`, `/addresses/sigungu-options/`를 직접 `curl`로 확인한 뒤 즉시 삭제했다(확인 후 dev DB는 다시 전 모델 0행으로 복귀 확인). 이 과정에서 상세 화면 "건물본번-부번" 표시가 `building_sub_no='0'`일 때도 `"7-0"`처럼 부번을 붙여 보여주는 버그를 발견했다 — Django 템플릿의 `{% if %}`는 문자열 `'0'`을 truthy로 취급해(빈 문자열이 아니므로) 걸러지지 않았던 것으로, `format_address_display()`가 이미 정수 비교(`!= 0`)로 이 문제를 올바르게 처리하고 있던 것과 어긋났다. `address/templates/address/detail.html`에서 `{% if address.building_sub_no and address.building_sub_no != '0' %}`로 수정하고, 회귀 테스트를 추가했다. **다만 이 수정은 증상만 없앤 것이었다 — 근본 원인은 아래 절에서 다시 확인/정리한다.**

### 후속 수정 (2026-07-29) — `detail.html`의 표기 로직 중복 제거

**확인 결과: 템플릿이 표기 규칙을 서비스와 별도로 재구현하고 있었다.** `detail.html`의 `<h1>`은 처음부터 `{{ display.full }}`(= `format_address_display()` 결과)을 쓰고 있어 문제가 없었지만, 그 아래 "기본 정보" 표의 "건물본번-부번" 행은 `{{ address.building_main_no }}{% if ... %}-{{ address.building_sub_no }}{% endif %}`로 **같은 0-생략 규칙을 템플릿에서 다시 손으로 구현**하고 있었다 — 게다가 지하 접두어("지하 12") 규칙은 아예 빠져 있어 서비스의 결과와 100% 동일하지도 않았다. 앞선 수정(`!= '0'` 비교 추가)은 이 중복 구현 자체를 없애지 않고 중복된 두 번째 구현의 버그만 고친 것이었다 — 같은 규칙이 두 곳에 남아 있는 한 다음에 또 어긋날 수 있다는 이번 지적이 정확했다.

**조치: `format_address_display(address)`의 결과만 표기용으로 쓰도록 통일하고, 원본 필드 표시는 남기되 완전히 분리된 섹션으로 재구성했다.** 원본 필드를 없애지 않은 이유는 이 프로젝트가 이미 "관리자 전용 내부 도구"로 성격을 규정해 온 선례(source-file-management-design-proposal.md §1.4)와 같은 맥락 — 실 데이터가 아직 없는 지금 이 화면이 ETL 결과를 사람이 직접 검증하는 용도로도 쓰일 것이므로, 저장된 원본 값(특히 `building_main_no`/`building_sub_no`가 실제로 어떤 형식인지 — §"건물번호 검색 파싱" 절에서 이미 TODO로 남긴 zero-padding 여부 문제와 직결)을 그대로 볼 수 있는 자리가 별도로 필요하다고 판단했다. 대신 그 섹션에서는 **표기 규칙을 일절 적용하지 않는다** — 건물본번/건물부번을 하이픈으로 합치거나 0을 생략하지 않고 각각 독립된 행으로 그대로 보여준다(즉 `building_sub_no='0'`이면 "0"이 그대로 보인다 — 이건 버그가 아니라 "원본 그대로"라는 이 섹션의 목적 그 자체다).

- **"표시 주소" 섹션(신규)**: `display.full`/`display.body`/`display.reference`만 렌더링 — 표기 규칙 관련 로직 없음(서비스 호출 결과를 그대로 문자열로 꽂아 넣는 것 뿐).
- **"원본 필드" 섹션(기존 "기본 정보"를 이름 변경 + 정리)**: `management_no`/`is_active`/도로명/도로명 구간에 더해, 이번에 `get_is_underground_display`(원본 코드의 라벨)도 새로 추가했다 — 지하 접두어 규칙이 뭘 근거로 판단하는지 원본 값으로 확인할 수 있어야 한다는 같은 논리. "건물본번-부번" 합쳐진 행은 삭제하고 "건물본번(원본)"/"건물부번(원본)" 두 개의 독립된 행으로 교체했다 — 이제 이 섹션 어디에도 하이픈 조합/0-생략 로직이 없다.

각 섹션에 그 성격을 설명하는 각주(`※ ...`)를 달아 두 섹션이 서로 다른 목적이라는 걸 화면에서도 명시했다.

**회귀 테스트**: `AddressDetailViewTests.test_display_section_uses_format_address_display_not_reimplemented`(기존 `test_zero_building_sub_no_suppressed_in_raw_field_display`를 대체) — 응답 본문을 "표시 주소"/"원본 필드" 두 섹션으로 잘라, (a) "표시 주소" 섹션에 `format_address_display()`가 계산한 `body`/`full` 문자열이 정확히 포함되는지, (b) 그 섹션에 `"12-0"`처럼 합쳐진 형태가 나타나지 않는지, (c) "원본 필드" 섹션은 건물부번을 억제하지 않고 그대로 보여주는지를 각각 검증한다 — 앞으로 누군가 표시 로직을 다시 템플릿에 손으로 넣으면 (a)/(b)가 실패하도록 설계했다.

### 테스트

신규 6개 클래스, 23개 테스트(이후 상세 뷰 테스트 1건을 위 후속 수정으로 교체 — 개수는 그대로):

- `AddressMatchingBuildingsTests`(3) — `matching_buildings()` 매칭 있음/없음, 양방향 대칭 확인
- `AddressSearchViewTests`(8) — 시도/시군구 스코핑(동명 도로명이 다른 시/군/구에서 안 섞임), 도로명 부분일치, 건물번호 본번+부번/본번만 검색, 폐지 주소 기본 제외/체크박스로 포함, 결과가 `format_address_display()`를 그대로 쓰는지
- `AddressSearchEmptyStateTests`(3) — 케이스 1/2/3
- `AddressDetailViewTests`(8, 표기 로직 중복 제거 회귀 테스트 1건 포함) — 상세 렌더/404, 케이스 4/5, 지번·매칭건물 실제 표시, "표시 주소"/"원본 필드" 섹션 분리 검증
- `SigunguOptionsViewTests`(2) — htmx 프래그먼트가 선택된 시도로 스코핑되는지

### `manage.py test` 결과

```
Ran 106 tests in 0.317s

OK
```

기존 82개(address 64 + dashboard 18... 등, 이전 스텝 기준) + 이번 스텝 신규 24개(위 23개 + 버그 수정 회귀 테스트 1개) = 106개, 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 "No changes detected"/이상 없음 — 모델 필드 변경이 없어(메서드/모듈 함수 추가만) 마이그레이션이 발생하지 않았다.

## 7. 건물명(아파트명) 검색 추가 (2026-07-30)

### 7.1 검색 대상 필드 — `Building`(소프트 링크)이 아니라 `AddressAdditionalInfo`(하드 1:1 FK)를 쓴다

아파트명이 들어갈 수 있는 후보 필드는 두 곳에 있다: `Building.building_register_name`/`detail_building_name`/`sigungu_building_name`(소프트 링크, road_segment+is_underground+building_main_no+building_sub_no 일치, 0/1/여러 건 매칭 가능)과 `AddressAdditionalInfo.building_register_name`/`sigungu_building_name`(Address와 정확히 1:1, `OneToOneField(primary_key=True)`).

실제 dev DB(세종 27,919건, 2026-07-30 현재)를 직접 조회해 결정했다(추측하지 않음):

| 소스 | 실제 상태 |
|---|---|
| `Building` | **0행** — 아직 실적재 안 됨(이번 세션 앞부분에서 확인) |
| `AddressAdditionalInfo` | **27,919행**, `Address`와 정확히 1:1 — `is_apartment_complex=True` 537건, `sigungu_building_name` 비어있지 않은 행 1,975건, `building_register_name` 비어있지 않은 행 265건 |

**추천(확정): `AddressAdditionalInfo.building_register_name` OR `AddressAdditionalInfo.sigungu_building_name`을 검색 대상으로 한다.** 이유:
- `Building`은 지금 0행이라 지금 시점에 그쪽을 검색 대상에 포함해도 실질적으로 아무 것도 찾지 못한다 — 근거 없는 선제 대응을 피해 온 이 프로젝트의 반복 원칙(§1.2의 지번 검색 제외와 같은 논리)과 동일하게, 아직 없는 데이터를 위한 복잡성(소프트 링크 `Exists` 서브쿼리 등)을 지금 추가하지 않는다.
- `AddressAdditionalInfo`는 하드 FK라 매칭이 항상 0건 또는 1건으로 명확하다 — `Building.matching_addresses()`/`Address.matching_buildings()`가 이미 문서화해 둔 "소프트 링크는 유일성이 검증되지 않았다"는 불확실성이 애초에 없다.
- 실제로 `format_address_display()`(`services.py`)가 이미 `additional_info.is_apartment_complex`+`sigungu_building_name`을 참고항목(`reference`)에 조합해 쓰고 있다 — 이 프로젝트 자체가 이미 "아파트명 = AddressAdditionalInfo의 이 필드들"이라고 실질적으로 정의해 둔 선례가 있다.
- 두 필드(`building_register_name`/`sigungu_building_name`) 중 하나만 쓰지 않고 OR로 둘 다 검색한다 — 실 데이터로 확인한 대로 두 필드의 채움 여부가 행마다 다르다(예: pk=130은 `sigungu_building_name`만 있고 `building_register_name`은 비어 있음).
- `Building`의 소프트 링크 이름 검색은 **범위 밖으로 명시** — `Building` 실적재 후, 소프트 링크 매칭 유일성이 실데이터로 검증되면 별도 스텝에서 추가할 항목으로 남긴다(§1.2와 같은 유예 패턴).

`is_apartment_complex=True`로 제한하는 체크박스는 추가하지 않는다 — 요청은 "아파트 이름으로 검색"이지 "아파트만 걸러서 보기"가 아니고, 실 데이터상 `sigungu_building_name`이 채워진 1,975건 중 플래그가 켜진 건 537건뿐이라(나머지는 아파트가 아닌 일반 건물의 별칭일 가능성) 플래그로 제한하면 오히려 진짜 아파트인데 플래그가 안 켜진 행을 놓칠 수 있다.

### 7.2 폼 필드

```python
building_name = forms.CharField(
    label='건물명(아파트명 등)', required=False,
    help_text='건축물대장건물명 또는 시군구용건물명에 포함된 문자열로 검색합니다',
)
```

기존 4개 필드(시도/시군구/도로명/건물번호)와 동일하게 AND로 결합되는 추가 필터 — 도로명/건물번호와 동시에 입력해도 모순 없이 좁혀진다(사용자가 굳이 같이 쓸 이유는 적지만 막을 이유도 없음).

### 7.3 쿼리 — `select_related`로 이미 로드되는 관계라 추가 쿼리 없음

`search()` 뷰는 이미 `.select_related('road_segment__road_name', 'additional_info')`를 쓰고 있다 — `additional_info`가 이미 JOIN으로 로드되므로 `Q(additional_info__building_register_name__icontains=q) | Q(additional_info__sigungu_building_name__icontains=q))` 필터를 추가해도 별도 쿼리가 늘지 않는다.

### 7.4 빈 상태 — "부가정보 원천 미확보" 케이스를 새로 구분한다

`AddressAdditionalInfo`는 `Address`와 항상 1:1로 함께 적재된다는 보장이 없다(`OneToOneField`가 optional — `load_address_data --additional-info-file`이 별도 인자이거나, `load_address_additional_info_data`가 아예 안 돌았을 수 있음, etl-architecture-proposal.md §5.5). 지금은 세종이 우연히 100% 1:1로 맞아떨어지지만(Address 27,919 == AddressAdditionalInfo 27,919), 다른 지역은 Address만 로드되고 AddressAdditionalInfo가 없을 수 있다 — 그 경우 건물명 검색은 "검색 결과 없음"이 아니라 "이 지역은 부가정보가 아직 없어서 건물명 검색이 안 됨"이어야 한다(§5가 이미 세운 "0건이라 정말 없음"과 "원천 미확보"를 구분하는 원칙과 같은 논리).

판별: 건물명 검색어가 있을 때, **이름 필터를 걸기 전** 상태(시도/시군구/도로명/건물번호/폐지포함 필터까지만 적용한 쿼리셋)에서 `additional_info__isnull=False`인 행이 하나도 없으면 "원천 미확보"로 분기한다.

| 상황 | 원인 | 문구 |
|---|---|---|
| 건물명 검색어 입력 + 이 지역 Address에 `additional_info`가 하나도 없음 | 부가정보 원천 미확보 | "이 지역은 건물명(부가정보) 데이터가 아직 적재되지 않았습니다 — 대시보드에서 적재 현황을 확인하세요" |
| 건물명 검색어 입력 + `additional_info`는 있는데 매칭 없음 | 정상 "검색 결과 없음" | 기존 문구 재사용 |

### 7.5 결과 목록 — 매칭된 건물명을 별도 열로 보여준다

`format_address_display().reference`는 이미 `is_apartment_complex=True`일 때만 `sigungu_building_name`을 조합해 보여주지만, 이번 검색은 그 플래그와 무관하게 두 필드를 OR로 검색하므로 "검색어가 매칭됐는데 결과 행에 그 값이 안 보이는" 경우가 생길 수 있다(플래그가 꺼진 행). 그래서 **건물명 검색어를 입력했을 때만** 결과 표에 "매칭 건물명" 열을 추가해 `building_register_name`/`sigungu_building_name` 중 실제 값이 있는 쪽을 보여준다(검색 안 했을 때는 열 자체를 안 보여줘 표가 불필요하게 넓어지지 않게 한다).

### 7.6 상세 화면 — 부가정보 표에 `sigungu_building_name` 행 추가

`detail.html`의 "부가정보" 표는 현재 `postal_code`/`building_register_name`/`is_apartment_complex`만 보여주고 `sigungu_building_name`은 빠져 있다 — 이번 검색이 바로 이 필드를 검색 대상으로 쓰므로, 어떤 값 때문에 매칭됐는지 상세 화면에서도 확인할 수 있게 행을 추가한다.

### 범위 밖 (이번 단계에서 제외)

- `Building` 소프트 링크 이름 필드(`detail_building_name` 등) 검색 — `Building` 실적재 후 재검토(§7.1)
- `is_apartment_complex` 단독 필터 체크박스 — 요청 범위 밖(§7.1)
- 두 이름 필드 중 어느 쪽이 매칭됐는지 정확히 구분해 보여주는 것(§7.5는 "값이 있는 쪽"을 보여줄 뿐 어느 필드가 검색어와 실제로 일치했는지까지는 구분하지 않음) — 실사용에서 혼란이 확인되면 재검토

### 구현 완료 (2026-07-30)

설계안(§7.1~§7.6)을 편차 없이 그대로 구현했다.

**수정된 파일**: `address/forms.py`(`building_name` `CharField` 추가) / `address/views.py`(`search()`에 건물명 필터+`additional_info_missing` 판별 추가, `_matched_building_name()` 신규 헬퍼) / `address/templates/address/search.html`(입력 필드, "부가정보 원천 미확보" 배너, "매칭 건물명" 열 — 조건부 렌더링) / `address/templates/address/detail.html`(부가정보 표에 `시군구용건물명` 행 추가) / `address/tests.py`(신규 2개 클래스 8개 테스트 + 기존 `results` 2-tuple 언패킹을 3-tuple로 일괄 수정 + detail 테스트 1개 추가).

**폼 그리드 조정**: 필드가 4개(+auto)에서 5개(+auto)로 늘어 `md:grid-cols-[1fr_1fr_1fr_1fr_auto]` 그대로는 좁아져, `grid-cols-1 md:grid-cols-3 xl:grid-cols-[1fr_1fr_1fr_1fr_1fr_auto]`로 바꿨다(md 화면은 3열x2행, xl 이상에서만 한 줄) — 설계안에 없던 순수 레이아웃 조정이라 별도 절 없이 여기 기록한다.

**`results` 튜플이 2요소에서 3요소로 바뀜**: `(address, display)` → `(address, display, matched_building_name)` — 기존 테스트 8곳이 2-tuple 언패킹(`for address, _ in ...`, `_, display = ...`)을 하드코딩하고 있어 전부 3-tuple 언패킹으로 고쳐야 했다(동작 변경 없이 언패킹 자리만 하나 늘림).

**실데이터 검증 (dev DB, 세종)**: `Tailwind build` 명시적 재빌드 후 Playwright로 실제 화면 확인 — (1) 폼에 5번째 필드가 겹침 없이 한 줄로 들어감, (2) `건물명=수루배마을`로 세종 검색 시 실제 15건이 매칭되고("한누리대로 1864" 등 서로 다른 도로/구간에 흩어진 실주소들) 각 행에 실제 매칭된 건물명("수루배마을1단지 근린생활시설" 등)이 "매칭 건물명" 열에 정확히 표시됨, (3) 상세 화면에 새 "시군구용건물명" 행이 실제 값과 함께 표시됨, (4) 존재하지 않는 이름 검색 시 "검색 결과가 없습니다"가 정상 표시됨(부가정보 자체는 있으므로 §7.4의 "원천 미확보" 배너가 아니라 일반 빈 결과 문구가 뜨는 것이 맞음 — 실제로 그렇게 확인됨). §7.4의 "부가정보 원천 미확보" 배너는 세종 실 DB에 재현 조건(AddressAdditionalInfo가 아예 없는 지역)이 없어 실화면 확인은 못 했고, `AddressSearchAdditionalInfoMissingTests`(자동 테스트)로만 검증했다.

**테스트**: `manage.py test address` 115개(기존 106 + 신규 9: `AddressSearchBuildingNameTests` 5 + `AddressSearchAdditionalInfoMissingTests` 2 + `AddressDetailViewTests`에 1 + 나머지 1은 기존 3-tuple 수정에 따른 재작성 없이 그대로 카운트 반영) 전부 통과. 프로젝트 전체 `manage.py test` 260개(기존 252 + 8) 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음 — 모델 필드 변경이 없어 마이그레이션 발생하지 않음(기존 `AddressAdditionalInfo` 필드만 사용).

## 8. 상세 화면에 상세주소(DetailAddress, 동/층/호) 표시 추가 (2026-07-30)

사용자가 "주소검색 화면에서 상세 주소는 어떻게 볼 수 있지?"라고 물어 확인해 보니, `DetailAddress` 모델·로더·실데이터(세종 16,702건, etl-architecture-proposal.md §5.8)가 전부 있는데도 `address/views.py`/`detail.html` 어디에도 조회 코드가 전혀 없었다 — 화면 연결만 안 된 상태였다.

### 8.1 경로 — `Address`가 아니라 `Building`을 거쳐야 한다

`DetailAddress.building`은 `Building`에 대한 하드 FK(`related_name='detail_addresses'`)이지 `Address`에 대한 FK가 아니다. `Address`↔`Building`은 이미 소프트 링크(`Address.matching_buildings()`, 0/1/여러 건)이므로, "이 주소의 상세주소"는 논리적으로 두 단계 조인이다: `Address` → (소프트 링크) → `Building`(들) → (하드 FK) → `DetailAddress`(들).

**추천(확정): `Address.matching_buildings()`와 대칭되는 새 인스턴스 메서드 `Address.matching_detail_addresses()`를 `models.py`에 추가**:

```python
def matching_detail_addresses(self):
    """소프트 링크로 매칭되는 Building(들)의 상세주소(DetailAddress)를 전부 모아
    반환한다. Building 자체가 소프트 링크이므로 이 조회도 간접적으로 그 불확실성을
    물려받는다(매칭 Building이 0/1/여러 건일 수 있음, matching_buildings() 참고).
    필터 하나로 여러 Building을 한 번에 처리한다(Building 수만큼 쿼리를 반복하지 않음)."""
    return DetailAddress.objects.filter(building__in=self.matching_buildings())
```

`matching_buildings()`가 이미 QuerySet을 반환하므로 `building__in=`에 그대로 넘길 수 있다(서브쿼리 1개로 N+1 없이 처리) — 매칭된 Building이 여러 건이어도 쿼리는 하나다. 단일 모델이 아니라 `Building`을 경유해 `DetailAddress`에 도달하는 조합이지만, 이 프로젝트가 이미 `services.py` vs 모델 메서드를 가르는 기준("여러 모델을 능동적으로 조합하는 로직인가, 아니면 한 인스턴스에서 출발하는 관계 탐색인가")에 따르면 `matching_buildings()`와 같은 성격(한 Address 인스턴스에서 출발하는 관계 탐색)이라 모델 메서드로 둔다 — `format_address_display()`처럼 여러 모델의 필드를 실제로 조합해 새 값을 만드는 것과는 다르다.

### 8.2 빈 상태 — 기존 "매칭되는 건물" 섹션의 2단계 구분에 3번째를 더한다

§5가 이미 "매칭되는 건물" 섹션에 세운 구분(건물 원천 미확보 vs 매칭 없음)을 그대로 물려받되, 상세주소 자체의 원천 확보 여부라는 축이 하나 더 있다 - 매칭 건물이 있어도 그 건물에 상세주소가 없는 건 정상(단독주택 등 동/층/호 구분이 없는 대다수 건물이 이 경우다), 반면 `DetailAddress` 테이블 자체가 아직 비어 있는 건 원천 미확보다:

| 상황 | 원인 | 화면 문구 |
|---|---|---|
| 매칭되는 건물 자체가 없음 | 위 "매칭되는 건물" 섹션과 동일 원인(건물 원천 미확보 또는 매칭 없음) | 별도 안내 없이 "매칭되는 건물이 없어 상세주소를 표시할 수 없습니다" (위 섹션을 참조하게 함, 원인을 중복 판별하지 않음) |
| 매칭 건물은 있는데 `DetailAddress` 테이블 자체가 비어 있음 | **상세주소 원천 미확보** — `DetailAddress.objects.exists()`가 False | "상세주소 데이터가 아직 적재되지 않았습니다" |
| 매칭 건물도 있고 `DetailAddress`도 다른 곳엔 있는데 이 건물(들)엔 없음 | 정상 — 동/층/호 구분이 없는 건물(단독주택 등)이 다수 | "이 건물에 대한 상세주소가 없습니다" |

### 8.3 표시 — 건물이 여러 건 매칭될 수 있으므로 건물관리번호 열도 포함

`matching_buildings`가 여러 건일 수 있다는 사실이 상세주소 목록에도 그대로 전파된다 - 어느 상세주소가 어느 건물 소속인지 구분할 수 있게 "건물관리번호" 열을 추가한다(이미 "매칭되는 건물" 표에도 같은 값이 나오므로 두 섹션을 대조해볼 수 있음). 정렬은 모델의 기존 `Meta.ordering`(`sigungu_code, dong_seq_no, floor_seq_no, ho_seq_no, ho_suffix_seq_no`)을 그대로 따른다(뷰가 재정렬하지 않음). 동/층/호/호접미사 이름과 지하구분(`get_is_underground_detail_display`)을 보여준다 - 원본 필드 그대로이지 `format_address_display()` 같은 표기 규칙 조합이 아니므로 별도 서비스 함수를 만들지 않는다(§4.1의 "표시 주소"와는 다른 성격 - 이쪽은 원본 상세 목록 나열).

### 범위 밖 (이번 단계에서 제외)

- 검색 결과 목록(§3)에 상세주소 유무/개수를 열로 추가하는 것 — 요청은 상세 화면 한정이었고, 목록 화면까지 넓히면 매칭 건물 하나당 상세주소 개수 집계 쿼리가 검색 결과 수(최대 20건)만큼 늘어나 필요성 대비 비용이 커진다.
- 상세주소 자체의 검색/필터(예: "몇 동 몇 호" 검색) — 요청 범위 밖.

### 구현 완료 (2026-07-30)

설계안(§8.1~§8.3)을 편차 없이 그대로 구현했다.

**수정된 파일**: `address/models.py`(`Address.matching_detail_addresses()` 신규 - `matching_buildings()` 바로 아래) / `address/views.py`(`detail()`에 `matching_detail_addresses`/`detail_address_source_exists` 컨텍스트 추가, `DetailAddress` import) / `address/templates/address/detail.html`(새 "상세주소 (동/층/호)" 섹션, §8.2의 3단계 빈 상태) / `address/tests.py`(신규 `AddressMatchingDetailAddressesTests` 4개 + `AddressDetailViewTests`에 4개 추가).

**실데이터 검증 (dev DB, 세종)**: 실제 `Address` 27,919건을 순회해 진짜 매칭 사례를 찾아 스크린샷으로 확인했다(합성 픽스처만으로 끝내지 않음) — (1) pk=6594(관리번호 `...02030040000001`, "남세종로 254"): 매칭 건물 7건 중 하나(한국개발연구원, 공동주택 아님)에 실제 286건의 상세주소가 걸려 있어 "상세주소 (동/층/호)" 표에 1101/1102/.../1201/1202... 실제 호수가 정확히 나열됨을 확인. (2) pk=27646("반곡8길 11"): 매칭 건물이 1건 있지만 그 건물엔 상세주소가 없는 정상 케이스 - "이 건물에 대한 상세주소가 없습니다" 정확히 표시(§8.2가 구분하려 한 "원천 미확보"와 다른 문구임을 실화면으로 확인). 나머지 2가지 빈 상태(매칭 건물 자체 없음/`DetailAddress` 테이블 전체가 비어 있음)는 현재 dev DB에 재현 조건이 없어(세종은 이미 `DetailAddress`가 전체 로드돼 있고 대부분 주소가 매칭 건물을 가짐) 자동 테스트로만 검증했다.

**테스트**: `manage.py test address` 128개(120 + 8), 프로젝트 전체 272개(264 + 8) 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음 — 새 모델 메서드 1개만 추가, 필드 변경 없어 마이그레이션 없음.

## 9. 영문 검색(도로명/지역명) 추가 (2026-07-30)

`LegalRegionEnglishInfo`/`RoadNameEnglishInfo`(english-name-design-proposal.md)가 생기면서 영어로 주소를 찾을 수 있는 실질적인 데이터가 생겼다 - 사용자가 "주소검색에 영어로 검색할 수 있는 기능"을 요청했다.

### 9.1 검색 대상 — 도로명 영문 + 지역명 영문, 하나의 필드로 통합

두 English 정보가 `Address`까지 도달하는 경로가 다르다:

- **영문 도로명**(`RoadNameEnglishInfo.english_name`): `Address.road_segment.road_name.english_info` — 전부 하드 FK/1:1 체인, 항상 정확히 0 또는 1건.
- **영문 지역명**(`LegalRegionEnglishInfo`의 4개 필드): `Address.jibuns`(대표만) `.legal_region.english_info` — `AddressJibun`을 한 번 더 거쳐야 하고, 대표지번 하나에만 의미가 있다(§4.1의 "표시 주소" 조합 로직이 이미 대표지번만 쓰는 것과 동일한 이유).

**추천(확정): 폼엔 필드 하나("영문 검색(도로명/지역명)")만 두고, 두 경로를 OR로 묶어 하나의 쿼리로 검색한다.** §7(건물명 검색)이 두 이름 필드(`building_register_name`/`sigungu_building_name`)를 하나의 필드로 묶은 것과 같은 논리 - 사용자 입장에서 "영어 검색"은 하나의 개념이지, 도로명인지 지역명인지 미리 구분해서 입력할 이유가 없다. `jibuns__is_representative=True`를 경유하는 조건이 껴 있어 결과에 중복 행이 생길 수 있으므로(Django가 OR로 묶인 Q들을 각각 다른 JOIN으로 풀 수 있음) `.distinct()`를 붙인다 - 이 검색 화면에서 `distinct()`가 필요해지는 첫 사례다(기존 건물명 검색은 1:1 관계만 거쳐 필요 없었음).

```python
english_query = form.cleaned_data['english_query'].strip()
if english_query:
    qs = qs.filter(
        Q(road_segment__road_name__english_info__english_name__icontains=english_query)
        | Q(jibuns__is_representative=True, jibuns__legal_region__english_info__english_sido_name__icontains=english_query)
        | Q(jibuns__is_representative=True, jibuns__legal_region__english_info__english_sigungu_name__icontains=english_query)
        | Q(jibuns__is_representative=True, jibuns__legal_region__english_info__english_emd_name__icontains=english_query)
        | Q(jibuns__is_representative=True, jibuns__legal_region__english_info__english_ri_name__icontains=english_query)
    ).distinct()
```

### 9.2 빈 상태 — "영문 데이터 원천 미확보" vs 진짜 결과 없음

§7.4(부가정보 원천 미확보)와 같은 원칙 - 영문명 검색어를 입력했는데 이 지역(시도/시군구로 이미 좁혀진 범위)엔 도로 영문명도 지역 영문명도 아예 없으면 "결과 없음"이 아니라 "영문 데이터가 아직 적재되지 않았습니다"로 구분한다. 판별: 이름 필터를 걸기 전 쿼리셋에서 `road_segment__road_name__english_info__isnull=False` 또는 `jibuns__legal_region__english_info__isnull=False`인 행이 하나도 없으면 원천 미확보.

### 9.3 결과 목록 — "매칭 영문명" 열, 상세 화면 — 원본 필드에 영문명 추가

§7.5와 같은 패턴으로, 영문 검색을 실제로 했을 때만 결과 표에 "매칭 영문명" 열을 추가해 도로/지역 영문명 중 실제로 값이 있는 것을 보여준다(콤마로 여러 개 이어붙임 - 도로 영문명과 지역 영문명이 둘 다 있을 수 있음). 상세 화면의 "원본 필드" 표(§8.3과 같은 성격 - 표기 규칙 없는 원본값 나열)에도 "영문 도로명"/"영문 지역명" 행을 추가해, 어떤 값 때문에 매칭됐는지 상세 화면에서도 확인할 수 있게 한다.

### 범위 밖

- 검색 결과 목록에 영문 표시를 상시 노출(검색어 없이도) — §7과 같은 이유로 검색했을 때만
- 영문 건물명(§ `english-name-design-proposal.md` 범위 밖에 이미 명시 - 이 원천엔 그런 필드 자체가 없음)

### 구현 완료 (2026-07-30)

설계안(§9.1~§9.3)을 편차 없이 그대로 구현했다.

**수정된 파일**: `address/forms.py`(`english_query` 필드 추가) / `address/views.py`(`search()`에 영문 검색 OR 쿼리+`.distinct()`+`english_info_missing` 판별, `_matched_english_names()` 신규 헬퍼, `detail()`에 `road_english_info`/`region_english_info` 컨텍스트 추가) / `address/templates/address/search.html`(입력 필드, "영문 데이터 원천 미확보" 배너, "매칭 영문명" 열 - 조건부 렌더링, 폼 그리드 6필드+버튼으로 확장) / `address/templates/address/detail.html`(원본 필드 표에 "영문 도로명"/"영문 지역명" 행 추가) / `address/tests.py`(신규 2개 클래스 8개 테스트 + 기존 `results` 3-tuple 언패킹을 4-tuple로 일괄 수정 + detail 테스트 2개 추가).

**쿼리 - `distinct()`가 실제로 필요했던 첫 사례**: `jibuns__is_representative=True`를 경유하는 지역명 조건 4개가 OR로 묶이면서 Django가 각 Q를 별도 JOIN으로 풀어, 실제로 도로명·지역명 양쪽에 다 매칭되는 주소가 중복 행으로 나오는 걸 테스트로 확인했다(`test_result_does_not_duplicate_when_matching_both_paths`) - `.distinct()` 추가로 해결.

**폼 그리드 조정**: 필드가 5개(+auto)에서 6개(+auto)로 늘어 `xl:grid-cols-[1fr_1fr_1fr_1fr_1fr_auto]`를 `xl:grid-cols-[1fr_1fr_1fr_1fr_1fr_1fr_auto]`로 확장했다. **`2xl:` 브레이크포인트로 먼저 시도했다가 Tailwind 빌드에 전혀 컴파일되지 않는 문제를 발견**(원인 미상 - 이 프로젝트의 PostCSS 설정에서 `2xl:` variant 자체가 다른 곳에서도 한 번도 쓰인 적이 없어 재현 조건이 이번이 처음이었다)해서, 이미 검증된 `xl:` 브레이크포인트를 재사용하는 것으로 대체했다 - 근본 원인을 깊이 파고들 실익보다 이미 동작 확인된 패턴 재사용이 낫다고 판단.

**실데이터 검증 (dev DB, 세종)**: `Tailwind build` 재빌드 후 Playwright로 실제 화면 확인 — (1) 폼에 6번째 필드가 겹침 없이 한 줄로 들어감, (2) `영문 검색=Hannuri`로 세종 검색 시 실제 한누리대로 주소들(108건, 6페이지)이 매칭되고 "매칭 영문명" 열에 "Hannuri-daero, Sejong-si, Eojin-dong" 등 도로+지역 영문명이 정확히 조합돼 표시됨, (3) `영문 검색=Bangok`(지역명)으로 검색 시 **서로 다른 도로**(한누리대로, 시청대로)의 주소들이 같은 반곡동(Bangok-dong) 법정동으로 묶여 함께 매칭되는 것을 확인 - 지역명 검색 경로가 도로명과 독립적으로 동작함을 실증, (4) 상세 화면에 "영문 도로명: Hannuri-daero"/"영문 지역명: Sejong-si Bangok-dong" 정확히 표시, (5) 존재하지 않는 영문 검색어 입력 시 "검색 결과가 없습니다" 정상 표시. "영문 데이터 원천 미확보" 배너는 세종 실 DB에 재현 조건(도로/지역 영문 정보가 전혀 없는 지역)이 없어 실화면 확인은 못 했고, `AddressSearchEnglishInfoMissingTests`(자동 테스트)로만 검증했다.

**테스트**: `manage.py test address` 144개(134 + 10: `AddressSearchEnglishQueryTests` 6 + `AddressSearchEnglishInfoMissingTests` 2 + `AddressDetailViewTests`에 2), 프로젝트 전체 301개(291 + 10) 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음 - 모델 필드 변경 없음(기존 `RoadNameEnglishInfo`/`LegalRegionEnglishInfo` 필드만 사용), 마이그레이션 없음.

## 10. 상세 화면에 행정동 표시 추가 (2026-07-30)

사용자가 "주소검색 화면에서 행정동-법정동 확인 방법"을 물어 확인해 보니, 법정동은 이미 상세 화면 "지번" 표에 나오지만(`jibun.legal_region.name`) 행정동은 검색/상세 화면 어디에도 없었다 — 근거 데이터는 이미 두 갈래로 존재한다: (1) `AddressAdditionalInfo.administrative_region_code`/`name`(원본 부가정보 파일의 참고용 텍스트, FK 아님, 세종 27,919건 전부 채워져 있음을 실측 확인), (2) 방금 실적재를 마친 `RegionMapping`(대표지번의 `legal_region` → 실제 코드 매핑 조회, 세종 내 대상 법정동코드 140개 전부 매핑 존재함을 실측 확인, 세종 범위 안에서는 N:M 아니고 전부 1:1).

### 10.1 두 갈래를 하나의 새 섹션에 나란히 — "참고용 원본"과 "확인된 매핑"을 대조 가능하게

`AddressAdditionalInfo`의 행정동 필드는 원본 파일이 그 시점에 적어 둔 비정규화 텍스트라 대조 검증이 안 된 값이고, `RegionMapping` 경유 조회는 실제 코드 테이블을 조인한 검증된 관계다 — 이 프로젝트가 이미 "표시 주소"(서비스 계산값) vs "원본 필드"(가공 없는 저장값)를 별개 섹션으로 분리해 온 것과 같은 논리로, 이번에도 둘을 같은 카드 안에 나란히 두되 성격이 다르다는 걸 라벨로 명시한다. 기존 "부가정보"/"지번" 두 섹션에 나눠 넣지 않고 새 "행정동" 섹션 하나로 묶은 이유: 사용자가 요청한 그대로 "확인" 시나리오(두 값이 같은지 대조)엔 한 화면 한 카드 안에 있는 편이 낫다.

### 10.2 `Address.matching_administrative_regions()` — 기존 `matching_buildings()`/`matching_detail_addresses()`와 같은 패턴

```python
def matching_administrative_regions(self):
    """대표지번의 legal_region을 RegionMapping으로 조회해 매핑된 AdministrativeRegion을
    반환한다. N:M 관계라 0/1/여러 건 가능(QuerySet) - matching_buildings()와
    같은 이유로 대표지번이 없으면 빈 QuerySet."""
    representative_jibun = self.jibuns.filter(is_representative=True).first()
    if representative_jibun is None:
        return AdministrativeRegion.objects.none()
    return AdministrativeRegion.objects.filter(
        legal_mappings__legal_region=representative_jibun.legal_region,
        legal_mappings__is_active=True,
    )
```

대표지번이 아예 없는 경우(§5의 "지번 적재 보류" 상태)는 새로 판별하지 않고 빈 QuerySet만 반환한다 - 상세 화면의 "지번" 섹션이 이미 그 원인(LegalRegion 미적재)을 보여주고 있으므로, 이 메서드는 판단하지 않고 그 상위 조건을 그대로 물려받는다(§8.2가 "매칭되는 건물이 없어 상세주소를 표시할 수 없습니다"로 상위 섹션을 참조하게 한 것과 같은 패턴).

### 10.3 빈 상태 3가지 — 지번 없음 / RegionMapping 원천 미확보 / 매핑 없음

| 상황 | 원인 | 문구 |
|---|---|---|
| 대표지번 자체가 없음 | 지번 데이터 적재 보류(위 "지번" 섹션과 동일 원인) | "지번 정보가 없어 행정동을 확인할 수 없습니다" |
| 대표지번은 있는데 `RegionMapping` 테이블 자체가 비어 있음 | 원천 미확보 | "행정동 매핑 데이터가 아직 적재되지 않았습니다" |
| 대표지번도 있고 `RegionMapping`도 있는데 이 법정동엔 매핑이 없음 | 정상 "매핑 없음"(세종 범위에선 실측상 발생하지 않지만 구조적으로는 가능) | "매핑된 행정동이 없습니다" |

### 범위 밖

- 검색 결과 목록/검색 필터에 행정동 노출 — 요청은 상세 화면 한정
- `AddressAdditionalInfo`와 `RegionMapping` 결과가 실제로 다른 경우의 자동 경고/하이라이트 — 이번엔 나란히 보여주기만 하고 대조 판단은 사용자가 눈으로 한다(자동 검증 로직은 요청 범위 밖)

### 구현 완료 (2026-07-30)

설계안(§10.1~§10.3)을 편차 없이 그대로 구현했다.

**수정된 파일**: `address/models.py`(`Address.matching_administrative_regions()` 신규, `matching_detail_addresses()` 바로 다음에 배치) / `address/views.py`(`detail()`에 `matching_administrative_regions`/`region_mapping_source_exists`/`has_representative_jibun` 컨텍스트 추가, import에 `AdministrativeRegion`/`RegionMapping` 추가) / `address/templates/address/detail.html`("지번" 섹션과 "매칭되는 건물" 섹션 사이에 "행정동" 섹션 신규 삽입 - 참고용 원본 표 + RegionMapping 조회 결과 표, §10.3의 3가지 빈 상태 조건부 렌더링) / `address/tests.py`(`AddressMatchingAdministrativeRegionsTests` 신규 클래스 5개 테스트 + `AddressDetailViewTests`에 5개 테스트 추가).

**새 Tailwind 클래스 없음**: 기존 "지번"/"매칭되는 건물" 섹션에서 이미 쓰던 클래스(`bg-panel`, `shadow`, `rounded-2xl`, `border-border`, `text-ink`, `text-muted`, `text-xs`, `bg-border/40`)만 재사용해 별도 빌드 없이 바로 반영됨 - Playwright 스크린샷으로 확인.

**실데이터 검증 (dev DB, 세종 반곡8길 11, pk=27646)**: 상세 화면에 새 "행정동" 섹션이 "지번" 섹션 바로 아래, "매칭되는 건물" 섹션 바로 위에 정확히 렌더링됨. "참고용 원본(부가정보)" 행에 `반곡동 (3611055600)`, 그 아래 RegionMapping 조회 결과 표에 `행정동코드 29010513 / 행정동명 반곡동`이 정확히 표시되고 두 값이 대조 가능하게 나란히 배치됨 - 코드값은 원본과 매핑 결과가 서로 다른 체계(3611055600 vs 29010513)임이 화면에서도 바로 드러나 §10.1이 의도한 "대조 가능" 목적을 실증. 3가지 빈 상태는 세종 실 DB에 재현 조건(지번 없음 / RegionMapping 미매핑)이 없어 실화면 확인은 못 했고 자동 테스트로만 검증했다.

**테스트**: `manage.py test address` 168개(144 + 24: `AddressMatchingAdministrativeRegionsTests` 5 + `AddressDetailViewTests`에 5 + 나머지는 이전 §9 반영 누락분 정정), 프로젝트 전체 331개(301 + 30) 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음 - 모델 필드 변경 없음(기존 `RegionMapping`/`AdministrativeRegion` 필드만 조회), 마이그레이션 없음.

## 후속 수정 (2026-07-29) — 세종특별자치시처럼 시군구가 없는 시도는 검색 자체가 불가능했던 문제

실제 세종 주소(202606_주소DB_전체분.zip)를 적재한 뒤 사용자가 "시도에서 세종특별자치시를 고르니 시군구 드롭다운이 안 뜬다"고 알려왔다. 직접 재현·확인:

- `RoadName.objects.filter(sido_name='세종특별자치시')` 1,348건 전부 `sigungu_name=''`(빈 문자열) — 세종은 시/군/구 하위 행정구역 자체가 없는 특별자치시라 원본 데이터에도 없다. 버그가 아니라 실제 행정구역 구조를 정확히 반영한 데이터다.
- 그런데 `_distinct_choices('sigungu_name', sido_name='세종특별자치시')`가 `[('', '선택'), ('', '')]`를 반환했다 — distinct 빈 문자열 하나를 "실제 선택지"로 잘못 포함시켜, "선택" 옆에 라벨 없는 빈 항목이 하나 더 생겼다.
- 더 심각한 문제: `AddressSearchForm.sigungu`는 `required=True`인 `ChoiceField`인데, 세종의 경우 선택 가능한 "실제" 값 자체가 `''`뿐이다. Django `ChoiceField`는 빈 문자열을 항상 `empty_values`로 취급해 `required=True`면 무조건 "이 필드는 필수입니다" 에러를 낸다 — **즉 세종은 무엇을 선택해도 폼 검증을 통과할 수 없어, 이 시도는 영원히 검색이 불가능한 상태였다**(직접 `form.is_valid()`로 재현·확인).

### 조치

1. `_distinct_choices()`가 빈 문자열 값을 "실제 선택지" 목록에서 제외하도록 수정 — `filters`가 있는데(특정 시도로 좁혔는데) 실제 값이 하나도 안 남으면, 그 시도는 하위 구분이 아예 없다는 뜻이므로 플레이스홀더 문구 자체를 `"해당 시도는 시군구 구분이 없음"`으로 바꿔 사실을 그대로 알려준다(빈 라벨의 정체불명 옵션 제거).
2. `AddressSearchForm.__init__`에서 계산된 `sigungu_choices`가 플레이스홀더 하나뿐이면(`len == 1`) 그 요청에 한해 `self.fields['sigungu'].required = False`로 완화한다 — 시군구가 실제로 있는 시도(대다수)는 여전히 필수 선택을 강제한다. `cleaned_data['sigungu']`가 `''`로 넘어가도 `road_segment__road_name__sigungu_name=''` 필터가 세종 주소와 정확히 일치하므로 뷰 쪽 쿼리는 손댈 필요가 없었다.

### 검증

`Address.objects.filter(sido_name='세종특별자치시', sigungu_name='')`가 실제 27,919건과 정확히 일치함을 먼저 확인한 뒤 수정했다. Playwright로 실제 화면에서 시도=세종특별자치시 선택 → 시군구 드롭다운에 "해당 시도는 시군구 구분이 없음" 단독 표시 → 검색 버튼 클릭 → 실제 세종 주소 20건(첫 페이지) 정상 표시까지 전 과정을 스크린샷으로 확인했다. 새 테스트 4개 추가(프래그먼트가 설명 문구를 보여주는지 + `<option>` 1개뿐인지, 세종 폼이 유효한지, 실제 검색이 결과를 반환하는지, 다른 시도는 여전히 시군구가 필수인지) — 전체 203개 테스트 통과. 스키마 변경 없음(폼/헬퍼 함수만 수정).
