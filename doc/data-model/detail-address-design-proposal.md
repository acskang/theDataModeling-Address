# DetailAddress(상세주소) 모델 설계안 — Phase A (설계, 미구현)

이 문서는 `address` 앱의 다섯 번째 실제 모델인 DetailAddress(상세주소) 설계안이다. **아직 코드/마이그레이션은 작성하지 않는다.** 사용자 승인 후 별도 스텝에서 `address/models.py`에 실제 구현한다.

이번 설계는 [source-schema-reference.md](source-schema-reference.md) §3(상세주소 표시, 18개 컬럼, 1차 원천)을 원천으로 하고, §4(상세주소 동 표시)·§5(상세주소DB)는 §3의 부분집합/축소판으로 보고 별도 모델을 두지 않는다. Region/Road/Address/Building에서 확립한 설계 원칙(surrogate PK + 자연키는 unique 제약으로 보존, FK로 얻을 수 있는 값은 중복 저장하지 않음, 매칭이 불확실한 관계엔 FK를 강제하지 않되 확실한 관계는 하드 FK로 연결, 이력은 원본 컬럼만 보존)을 일관되게 적용한다. 웹 검색·스크래핑은 사용하지 않았다. 아래 각 항목에는 **확정**과 **추후검증** 표시를 붙인다.

## 전제

- §3(상세주소 표시)의 PK1~5는 시군구코드(5)+동일련번호+층일련번호(없으면 0)+호일련번호(없으면 0)+호접미사일련번호(없으면 0)로 구성된 복합 자연키다. PK2~5의 정확한 자릿수는 원본 배경 지식에도 기록되어 있지 않아 **추후검증**이다.
- §3의 건물관리번호(25)는 이제 구현된 `Building.building_mgmt_no`(25, `unique=True`)와 정확히 같은 자릿수·개념이다 — Building 설계 때의 Address 소프트 링크(4개 컬럼 조합, 유일성 미검증)와 달리, 이번엔 대상 필드 자체가 DB에서 unique 제약을 이미 갖고 있어 하드 FK 연결이 안전하다(§1에서 상세히 다룸).
- §3에는 **두 개의 서로 다른 "지하" 관련 컬럼**이 있다: `지하구분`(0:일반/1:지하, 이 상세주소 행 자체의 속성)과 `지하여부`(연계Key3, Building/Address와 같은 4값 체계 — 건물을 찾기 위한 조인 키). 이름이 비슷해 혼동하기 쉬우므로 구분해서 다룬다(§2).
- §3의 도로명주소관리번호(26)는 "도로명주소 한글"(폐기된 §6) 쪽 자연키이며, 우리 `Address.management_no`(25, "주소DB" 기준)와 자릿수가 달라 직접 호환되지 않는다(§3에서 다룸).

## 1. 건물관리번호 — `Building` FK — 하드 FK로 연결

**추천(확정): 실제 하드 FK로 연결한다.** `building = ForeignKey(Building, on_delete=PROTECT, related_name='detail_addresses')`.

Building 설계 때 Address와의 관계를 소프트 링크로 남긴 이유는 "매칭 대상 조합(4개 컬럼)이 Address 쪽에서 유일함이 DB로 보장되지 않는다"는 것이었다. 이번은 다르다 — 매칭 대상인 `Building.building_mgmt_no` 자체가 이미 `unique=True`로 구현되어 있으므로, ETL 적재 시점에 이 25자 값으로 조회하면 항상 1건 이하로 유일하게 찾아진다는 것이 DB 제약으로 보장된다. 매칭 조건의 불확실성(다건/0건 가능성)이 Building↔Address 때와 근본적으로 다르므로, 같은 "매칭 불확실성" 논리를 기계적으로 재사용하지 않고 이번엔 하드 FK를 추천한다.

## 2. 연계Key 5개(법정동코드/도로명코드/지하여부/건물본번/건물부번) — 중복 저장하지 않음

§1에서 `building` 하드 FK가 확정되었으므로, Address 설계 때 세운 원칙("FK로 얻을 수 있는 값은 중복 저장하지 않는다")을 그대로 적용한다(**확정**). `Building`은 이미 `legal_region`(법정동코드), `road_segment`(도로명코드 포함), `is_underground`, `building_main_no`, `building_sub_no`를 전부 갖고 있으므로, DetailAddress에 이 5개를 다시 저장하지 않고 `detail_address.building.legal_region` / `.road_segment` / `.is_underground` / `.building_main_no` / `.building_sub_no`로 조회한다.

이는 Address 설계 때 "본체엔 지번 필드를 두지 않고 AddressJibun에만 둔다"고 판단한 논리와 같은 종류다 — 이미 확실한 FK가 있으면 그 FK가 가리키는 값을 다시 원본 컬럼으로 저장하지 않는다.

**주의(혼동 방지, §전제 참고)**: 연계Key3인 "지하여부"(4값, Building과 동일 체계)는 저장하지 않지만, §3의 **"지하구분"**(0:일반/1:지하, 2값)은 연계Key가 아니라 이 상세주소 행 자체의 속성(예: 지하에 있는 호실인지)이므로 별도로 저장한다(**확정**). 이름이 비슷한 두 컬럼을 혼동하지 않도록 모델 필드명과 `help_text`에 명시한다.

## 3. 도로명주소관리번호(26자) — 참고용 raw 필드, FK 없음

**추천(확정): 참고용 `CharField`로 원본 그대로 보존하고, FK나 매칭 로직은 두지 않는다.** 근거:

- 이 26자 값은 "도로명주소 한글"(§6, 폐기됨) 쪽 자연키이고, 우리 `Address.management_no`는 "주소DB"(§8) 기준 25자 값이라 자릿수 자체가 달라 직접 비교할 수 없다.
- `Building`을 거쳐 두 단계(`detail_address.building` → 소프트 링크 `matching_addresses()`)로 Address에 접근하는 경로는 이미 있으므로, 이 26자 값을 굳이 저장해 별도의 세 번째 연결 경로를 만들 실익이 없다.
- Building 설계 때 `previous_road_address`(원본 그대로 보존, FK 없음, 포인터 가능성만 메모)로 처리한 것과 같은 태도를 재사용한다.

`road_address_mgmt_no_ref = CharField(max_length=26, blank=True)`로 저장하되, 이 프로젝트 내에서 조인 키로 쓰이지 않는다는 점을 `help_text`에 명시한다.

## 4. BuildingUnit 모델 필요 여부 — 불필요로 판단, 별도 모델 두지 않음

**추천(확정): `BuildingUnit`을 별도 모델로 만들지 않는다.** 근거:

- "동" 단위는 이미 `Building`이 커버한다 — 건물DB "건물정보" 탭(§11)은 건물관리번호(=`Building.building_mgmt_no`) 자체가 개별 동 단위로 발급된다(아파트 단지의 여러 동이 `Building` 테이블에서 이미 여러 행으로 표현됨 — Building 설계 때 확인한 이동사유코드의 "72:건물군내일부건물폐지/73:건물군내일부건물생성"이 이를 뒷받침한다). 별도의 "동" 식별자 체계가 존재하지 않는다.
- "층/호" 단위는 이번에 설계하는 `DetailAddress` 자신의 PK3~PK5(층일련번호/호일련번호/호접미사일련번호)가 커버한다.
- §4(상세주소 동 표시) 스키마도 "동" 단위를 별도 식별자 없이 건물관리번호 하나로 표현할 뿐이라는 것이 이 판단을 뒷받침한다 — "동"을 위한 독립적인 코드 체계가 원본 데이터 어디에도 없다.
- 즉 "건물(동) → 상세주소(층/호)"라는 2단 구조만으로 "건물 → 동 → 층/호"의 3단 구조가 요구하는 정보를 전부 표현할 수 있다. `BuildingUnit`을 추가하면 실제로 담을 데이터가 없는 빈 중간 계층이 된다.

`address/models.py` 상단의 `# TODO: BuildingUnit (동/호)` 주석은 이번 Phase A 스텝에서는 건드리지 않는다(코드 변경 금지 범위) — Phase B(DetailAddress 구현) 스텝에서 `DetailAddress` 구현과 함께 이 TODO 주석을 제거하고 그 근거를 코드 주석에도 남긴다.

## 5. "상세주소 동 표시"(§4) 통합 vs 분리 — 통합, 별도 모델 없음

| 방식 | 장점 | 단점 |
|---|---|---|
| 별도 모델(`DetailAddressBuildingLevel` 등)로 분리 | §4가 실제로 별도 파일로 배포되므로 ETL 파일 경계와 일치(AddressAdditionalInfo 때와 같은 논리) | §4는 §3의 PK3~5(층/호/접미사)가 전부 `0`(없음)인 경우와 데이터 구조적으로 동일하다 — 별도 테이블을 만들면 같은 개념을 두 곳에서 표현하게 되고, "동 단위 상세주소"가 어느 테이블에 있는지 조회할 때마다 두 테이블을 다 봐야 한다 |
| **통합 — `DetailAddress` 하나로 표현, §3의 PK3~5가 `0`이면 "동 단위"** | 원본 §3 스키마 자체가 이미 "층일련번호(없으면 0)/호일련번호(없으면 0)/호접미사일련번호(없으면 0)"라고 **0을 결측 아님(sentinel) 값으로 명시**하고 있다 — 이는 §3 하나의 모델이 "동 단위부터 층/호/접미사 단위까지"를 자연스럽게 전부 표현하도록 원본이 이미 설계되어 있다는 뜻이다. 별도 테이블 없이 하나의 모델·하나의 조회 경로로 충분하다 | AddressAdditionalInfo 때와 달리 이번엔 "파일 경계 = 테이블 경계" 이점을 포기한다 |

**추천(확정): 통합 — `DetailAddress` 모델 하나로 표현한다.** AddressAdditionalInfo 때는 파일 경계를 존중해 분리했지만, 그때는 두 파일이 서로 다른 종류의 정보(도로명주소 핵심 정보 vs 부가정보)를 담고 있었다. 이번엔 §3과 §4가 **정확히 같은 종류의 정보를 다른 세분화 수준으로** 담고 있고, 그 세분화 수준 차이 자체를 §3의 PK 설계(0 sentinel)가 이미 하나의 스키마 안에서 표현하도록 만들어 뒀다 — 이 경우는 파일이 나뉘어 배포된다는 사실보다 "같은 개념의 다른 해상도"라는 데이터 구조적 사실이 더 중요하다고 판단했다. §5(상세주소DB)도 §3의 축소판으로 추정되므로 같은 논리로 별도 모델을 두지 않는다.

## 6. 이동사유코드 — 원본 보존만, `is_active` 파생 필드는 이번엔 추가하지 않음

Address/Building은 이동사유코드의 정확한 코드값 의미(31/34/63, 72/73 등)가 확인되어 있어 `is_active` 파생 필드를 추가했다. §3의 이동사유코드는 이번엔 **코드값 의미가 전혀 제공되지 않았다**(길이 2자리라는 것만 확인됨).

**추천(확정, 근거 불충분 원칙): `change_reason_code`는 원본 그대로 raw `CharField`로 보존하고, `choices` 제약이나 `is_active` 파생 필드는 이번 단계에서 추가하지 않는다.** Address/Building의 이동사유코드 체계(31:신규/34:수정 또는 변동/63:폐지 등)와 값이 같을 가능성이 높지만, 확인되지 않은 상태에서 추측성으로 같은 체계를 강제하면 실데이터가 다른 값을 가질 때 조용히 잘못된 `choices` 제약이나 `is_active` 판단이 생길 위험이 있다. 값 체계가 실제로 확인되면 이후 스텝에서 `choices`와 `is_active`를 추가하는 마이그레이션을 검토한다(추후검증).

## 7. PK 전략 — surrogate id 유지, 자연키는 복합 `UniqueConstraint`로

Region/Road/Address/Building은 모두 자연키가 **단일 필드**였고 그 필드에 `unique=True`를 걸었다. 이번엔 자연키가 시군구코드+동일련번호+층일련번호+호일련번호+호접미사일련번호 **5개 필드로 이뤄진 복합키**라는 점이 다르다 — 이 경우는 오히려 `RoadSegment`(road_name+segment_no)나 `AddressJibun`(address+sequence_no)의 복합 `UniqueConstraint` 패턴과 같은 종류다.

**추천(확정): surrogate `id`(BigAutoField) PK는 그대로 유지하고(Region/Road/Address/Building과 아키텍처 일관성 유지), 자연키 5개 필드 조합에는 `UniqueConstraint`를 건다** — 단일 `unique=True`가 아니라 `RoadSegment`/`AddressJibun`과 같은 방식이다. PK2~5(동일련번호/층일련번호/호일련번호/호접미사일련번호)는 원본 배경 지식에도 정확한 자릿수가 없어 잠정값(4자리)으로 두고 **추후검증** 표시한다. `0`을 sentinel로 쓰는 원본 관례를 그대로 따라 `null=True`를 쓰지 않고 항상 값이 있는 필드(기본값 `'0'` 등은 이번 단계에서 강제하지 않음 — ETL 적재 시점에 원본 값을 그대로 채운다)로 둔다.

## 8. 예상 필드 목록

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | surrogate PK | 확정 |
| `sigungu_code` | `CharField(max_length=5)` | 아니오 | 시군구코드. PK1(복합 유니크의 일부) | 확정(길이) |
| `dong_seq_no` | `CharField(max_length=4)` | 아니오 | 동일련번호. PK2 | 추후검증(길이) |
| `floor_seq_no` | `CharField(max_length=4)` | 아니오 | 층일련번호. PK3, `'0'`이면 층 없음(§5 통합 근거) | 추후검증(길이) |
| `unit_seq_no` | `CharField(max_length=4)` | 아니오 | 호일련번호. PK4, `'0'`이면 호 없음 | 추후검증(길이) |
| `unit_suffix_seq_no` | `CharField(max_length=4)` | 아니오 | 호접미사일련번호. PK5, `'0'`이면 접미사 없음 | 추후검증(길이) |
| `dong_name` | `CharField(max_length=50)` | 예 | 동명칭 | 추후검증 |
| `floor_name` | `CharField(max_length=50)` | 예 | 층명칭 | 추후검증 |
| `unit_name` | `CharField(max_length=50)` | 예 | 호명칭 | 추후검증 |
| `unit_suffix_name` | `CharField(max_length=10)` | 예 | 호접미사명칭(예: 101호A/101호B) | 추후검증 |
| `is_basement_unit` | `BooleanField(default=False)` | 아니오 | 지하구분(0:일반/1:지하) — 연계Key3 "지하여부"와 다른, 이 행 자체의 속성 | 확정(원칙) / 추후검증(매핑) |
| `building` | `ForeignKey(Building)`, `on_delete=PROTECT` | 아니오 | 건물관리번호 기준 하드 FK(§1) | 확정 |
| `road_address_mgmt_no_ref` | `CharField(max_length=26)` | 예 | 도로명주소관리번호, 참고용 원본 보존(§3) — 이 프로젝트 내 조인 키 아님 | 확정(보존 원칙) |
| `change_reason_code` | `CharField(max_length=2)` | 예 | 이동사유코드, 원본 그대로(§6 — `choices`/`is_active` 없음) | 확정(보존 원칙) / 추후검증(코드 의미) |
| `created_at`/`updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |
| (중복 저장 안 함) 법정동코드/도로명코드/지하여부(연계Key3)/건물본번/건물부번 | - | - | `building` FK로 대체(§2) | 확정(비저장 원칙) |
| (별도 모델 없음) §4 상세주소 동 표시 | - | - | §5 참고, PK3~5가 `0`인 `DetailAddress` 행으로 표현 | 확정(비분리 원칙) |
| (별도 모델 없음) `BuildingUnit`(동/호) | - | - | §4 참고, `Building`(동) + `DetailAddress`(층/호)로 충분 | 확정(비보유 원칙) |

`(sigungu_code, dong_seq_no, floor_seq_no, unit_seq_no, unit_suffix_seq_no)` 조합에 `UniqueConstraint`를 둔다(확정, `RoadSegment`/`AddressJibun`과 동일한 방식 재사용).

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 `models.py` 구현/마이그레이션~~ — 완료(아래 "구현 완료" 참고). `BuildingUnit` TODO 주석도 함께 제거됨
- §3 PK2~5의 정확한 자릿수 검증 — 구현 시 `PositiveIntegerField`로 결정되어(§ "구현 완료" 참고) 자릿수 자체보다 값 범위 문제로 성격이 바뀜, 실데이터로 계속 검증 필요
- ~~`change_reason_code`의 코드 의미 확인 및 `choices` 추가 여부 재검토~~ — 구현 지시에서 31/34/63 값이 확정되어 반영됨(아래 "구현 완료" 참고). `is_active` 파생 필드는 이번에도 추가하지 않음(설계안·구현 지시 모두 언급 없었음)
- `road_address_mgmt_no`가 실제로 어떤 용도로 쓰이는지(단순 이력 표기인지, 다른 시스템과의 연계용인지) 실데이터 확인
- §4/§5의 정확한 컬럼 구성(컬럼 단위 diff) — 모델 설계에는 더 이상 영향 없지만 참고 문서 정확성을 위해 남은 TODO
- `BuildingRelatedJibun`(건물DB "관련지번" 탭, §12) — 계속 보류
- 주소 문자열 조합(표기 규칙) 로직
- 원천 데이터 다운로드/파싱/인코딩 변환 등 실제 ETL 코드

---

## 구현 완료 (2026-07-28)

`address/models.py`에 `DetailAddress`로 구현했다. `models.py` 상단 TODO 주석에서 `BuildingUnit`/`DetailAddress` 항목을 모두 제거하고, `BuildingUnit`을 두지 않기로 한 판단 근거(§4)를 요약해 그 자리에 남겼다.

### 설계안 대비 필드 대응표

| 설계안 필드 | 구현 필드 | 비고 |
|---|---|---|
| `id` | `id` | 변경 없음 |
| `sigungu_code` | `CharField(max_length=5)` | 변경 없음 |
| `dong_seq_no` (CharField(4), 추후검증) | `dong_seq_no = PositiveIntegerField()` | 타입 변경(CharField→PositiveIntegerField). 구현 지시가 명시적으로 지정 — 동일련번호는 sentinel 의미가 없는 일반 정수이므로 `default` 없음 |
| `floor_seq_no`/`unit_seq_no`/`unit_suffix_seq_no` (CharField(4), 추후검증) | `floor_seq_no`/`ho_seq_no`/`ho_suffix_seq_no = PositiveIntegerField(default=0)` | 필드명 변경(`unit_*`→`ho_*`) + 타입 변경(CharField→PositiveIntegerField) + **`default=0`, `null=False` 명시 채택**(승인 지시 핵심 사항) — 복합 `UniqueConstraint`에서 SQL의 `NULL != NULL` 규칙 때문에 NULL을 쓰면 유일성 제약이 사실상 무력화되므로, 원본 스키마의 sentinel 값(0) 그대로를 명시적 정수값으로 저장해 제약이 실제로 동작하게 했다 |
| `dong_name`/`floor_name`/`unit_name`/`unit_suffix_name` | `dong_name`/`floor_name`/`ho_name`/`ho_suffix_name` | 필드명 변경(`unit_*`→`ho_*`), 타입/길이 변경 없음 |
| `is_basement_unit` (BooleanField) | `is_underground_detail = IntegerField(choices=UndergroundDetailType.choices)` | 필드명 변경 + 타입 변경(Boolean→IntegerChoices, 0:일반/1:지하). Building/Address의 `is_underground`류 필드들과 스타일을 통일(코드값을 그대로 보존하는 `IntegerChoices` 관례 재사용). `Building.is_underground`(연계Key3, 4값)와 다른 필드라는 점을 `help_text`에 명시 |
| `building` (FK, PROTECT) | 동일 | 변경 없음(하드 FK, §1 그대로) |
| `road_address_mgmt_no_ref` | `road_address_mgmt_no = CharField(max_length=26, blank=True)` | 필드명에서 `_ref` 접미사 제거. 참고용·FK 없음 원칙과 `help_text`는 그대로 유지 |
| `change_reason_code` (choices 없음, 근거 불충분으로 보류) | `change_reason_code = CharField(max_length=2, choices=Address.ChangeReasonCode.choices, blank=True)` | **설계안 §6의 "근거 불충분" 판단이 이번 구현 지시로 뒤집혔다** — 구현 지시가 31/34/63 값을 명시적으로 확정해 주었다. 이 값 집합이 `Address.ChangeReasonCode`(정확히 31/34/63)와 동일해, 새로 정의하지 않고 `Address.ChangeReasonCode`를 그대로 재사용했다(Building이 `Address.UndergroundType`을 재사용한 것과 같은 DRY 판단). `is_active` 파생 필드는 설계안·구현 지시 어디에도 없어 추가하지 않았다 |
| `created_at`/`updated_at` | 동일 | 변경 없음 |
| `UniqueConstraint(sigungu_code, dong_seq_no, floor_seq_no, ho_seq_no, ho_suffix_seq_no)` | `unique_detail_address_natural_key` | 변경 없음(이름만 확정) |
| (설계안에 없던 항목) | `Meta.indexes` 없음(추가하지 않음) | 구현 지시가 예시로 든 `building`/`sigungu_code` 인덱스는 추가하지 않았다 — `building`은 `ForeignKey`가 이미 자동 인덱스를 생성하고(Region/Road/Address/Building과 동일 원칙), `sigungu_code`는 복합 `UniqueConstraint`의 첫 번째 컬럼이라 그 복합 인덱스의 최좌측 접두사(leftmost prefix)만으로 이미 `sigungu_code` 단독 조회도 커버되므로 별도 인덱스가 실질적으로 중복이라고 판단했다 |

### BuildingUnit TODO 제거 확인

`models.py` 상단에서 `# TODO: BuildingUnit (동/호)`와 `# TODO: DetailAddress (상세주소)` 두 줄을 모두 제거했다. `BuildingUnit`은 단순 삭제가 아니라, 설계안 §4의 판단(건물관리번호가 이미 동 단위 식별자, 층/호는 DetailAddress가 커버)을 요약한 설명 주석으로 대체해 이 문서의 판단과 코드 주석이 어긋나지 않게 했다.

### admin.py 등록

- `DetailAddressAdmin`: `list_display`(sigungu_code/dong_name/floor_name/ho_name/building/is_underground_detail), `list_filter`(is_underground_detail/change_reason_code), `search_fields`(dong_name/ho_name/road_address_mgmt_no) — 구현 지시 그대로
- `DetailAddressInline`(`TabularInline`)을 `BuildingAdmin.inlines`에 추가 — 한 건물에 여러 층/호가 딸리는 구조이므로 `RoadSegmentInline`/`AddressJibunInline`과 같은 패턴으로 적용

### 검증

- `manage.py check` — 이상 없음
- `manage.py makemigrations address` — `address/migrations/0006_detailaddress.py` 생성(모델 1종 + 복합 `UniqueConstraint` 1개, 별도 인덱스 없음)
- `manage.py migrate` — 정상 적용
- `manage.py test address` — **30개 테스트 전부 통과**(기존 26 + 신규 DetailAddress 4: 생성/복합 `UniqueConstraint` 위반/동 단위만 있는 케이스(층·호·호접미사 전부 0 sentinel)/`building` FK 조회). "동 단위만 있는" 테스트로 §5의 "상세주소 동 표시 통합" 설계가 실제로 동작함을 확인했다
- `manage.py makemigrations --check --dry-run` — `No changes detected`(모델과 마이그레이션 상태 일치)
