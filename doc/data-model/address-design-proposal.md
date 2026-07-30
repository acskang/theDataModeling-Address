# Address(도로명주소) / AddressRelatedJibun(관련지번) 모델 설계안 — Phase A (설계, 미구현)

> ⚠️ **본 문서는 폐기됨** — "도로명주소 한글"(비정규화) 기준으로 작성되어 "주소DB"(정규화) 기준의 [address-design-proposal-v2.md](address-design-proposal-v2.md)로 대체됨.
>
> 폐기 사유(2026-07-28): 이 문서는 source-schema-reference.md §6/§7(도로명주소 한글/관련지번, 비정규화 통합 파일)을 원천으로 작성했다. 이후 실제 원천 데이터를 다운로드해 확인한 결과, "주소DB"라는 별도 공식 데이터셋이 같은 정보를 도로명코드/도로명주소/지번/부가정보 4개 테이블로 정규화한 형태로 배포된다는 것이 밝혀졌다. 이 프로젝트는 Region(법정동/행정동 분리)·Road(RoadName/RoadSegment 분리)에서 일관되게 정규화 원칙을 따라왔으므로, Address도 "주소DB"의 정규화 구조를 1차 원천으로 채택하는 것이 일관성 있는 판단이라 이 문서를 폐기하고 재작성했다. 상세 근거는 v2 문서와 source-schema-reference.md §8~§10 참고.

이 문서는 `address` 앱의 세 번째 실제 모델인 도로명주소(Address)와 그 관련지번(AddressRelatedJibun) 설계안이다. **아직 코드/마이그레이션은 작성하지 않는다.** 사용자 승인 후 별도 스텝에서 `address/models.py`에 실제 구현한다.

이번 설계는 [source-schema-reference.md](source-schema-reference.md) §6(도로명주소 한글, 24개 컬럼)/§7(관련지번, 14개 컬럼)을 원천으로 하고, [region-design-proposal.md](region-design-proposal.md)·[road-design-proposal.md](road-design-proposal.md)에서 확립한 설계 원칙(surrogate PK + 자연키는 unique 필드로 보존, 이력은 별도 정규화하지 않고 원본 컬럼만 보존, FK는 실제로 유일하게 매칭 가능할 때만 건다)을 일관되게 적용한다. 웹 검색·스크래핑은 사용하지 않았다. 아래 각 항목에는 **확정**과 **추후검증** 표시를 붙인다.

## 전제 (source-schema-reference.md §6/§7 기준, 이미 구현된 모델과의 관계)

- Address는 도로명주소관리번호(26자)를 PK1로, 도로명코드(12)+지하여부(1)+건물본번(5)+건물부번(5)를 PK2~PK5로 갖는 도로명주소 1건 = 1행 구조다.
- AddressRelatedJibun(관련지번)은 하나의 도로명주소관리번호에 여러 지번(법정동코드+산여부+지번본번+지번부번)이 연결될 수 있는 1:N 자식 테이블이다.
- `RoadName`(도로명코드 12자 단위, 이미 구현됨)은 Road 스텝에서 이미 "Address는 도로명코드만으로 도로를 참조한다"고 확정했다 — 이번 설계는 그 결정을 그대로 이어받는다.
- `LegalRegion`/`AdministrativeRegion`/`RegionMapping`(이미 구현됨)은 법정동/행정동을 다룬다. Address의 법정동코드(10자리, 전체)는 Road의 읍면동코드(3자리, 부분)와 달리 `LegalRegion.code`(10자리)와 자릿수가 완전히 일치한다는 점이 이번 설계의 핵심 차이다.
- Address 자체의 지하여부(0:지상/1:지하/2:공중/3:수상, 4값)는 §3 상세주소 표시의 지하여부(0:일반/1:지하, 2값)와 코드 체계가 다르다(source-schema-reference.md §6 주의 메모). 이번 설계에서는 Address 자체 스키마의 값(4값)만 사용한다.

## 1. Address ↔ AddressRelatedJibun 관계 설계

- **1:N, Address가 부모, AddressRelatedJibun이 자식(확정)**. 하나의 도로명주소(관리번호)가 여러 필지(지번)에 걸쳐 있는 경우를 표현한다.
- **삭제 방침: `on_delete=CASCADE`(확정)**. AddressRelatedJibun 행은 어떤 도로명주소에 속하는지가 존재 이유의 전부이므로, Address가 삭제되면 관련지번도 함께 삭제되는 것이 맞다. 이는 Road 스텝의 `RoadSegment → RoadName`(CASCADE), Region 스텝의 `RegionMapping`(양쪽 CASCADE)과 같은 논리다 — 자식 행이 부모 없이는 의미가 없는 "종속적" 관계.
- 이는 Region의 `parent`(PROTECT, 상위 행정구역을 실수로 지우면 안 됨)나 이번 설계의 Address→`LegalRegion`/`RoadName`(§3/§5, PROTECT, 참조되는 기준정보를 실수로 지우면 안 됨)과는 반대 방향의 관계이므로 CASCADE가 적절하다는 점을 대비해 명시한다.

## 2. PK 전략: surrogate `id` vs 자연키(도로명주소관리번호)

| 방식 | 장점 | 단점 |
|---|---|---|
| 도로명주소관리번호(26자)를 그대로 PK로 사용 | 원본 파일의 PK1을 그대로 사용하므로 개념적으로 단순. 추가 unique 인덱스가 필요 없음 | 자식 테이블(`AddressRelatedJibun`)의 FK가 매번 26자 문자열을 저장/조인해야 해 정수 PK보다 비효율적. Region/Road와 다른 PK 전략을 쓰면 프로젝트 전체의 일관성이 깨짐 |
| surrogate `id`(BigAutoField) + `management_no`를 unique 필드로 보존 | Region/Road와 동일한 패턴 유지 → 일관된 아키텍처, FK가 정수라 조인/인덱스 효율이 좋음(Django 표준 관례) | 필드 하나(unique 인덱스)가 더 필요 |

**추천(확정): surrogate `id` + `management_no`(unique) — Region/Road와 동일한 패턴 유지.** 도로명주소관리번호가 26자리라는 이유만으로 이미 "충분히 유일한 자연키"처럼 보이지만, 이것만으로 자연키를 PK로 써야 할 근거는 되지 않는다. 오히려 반대 근거가 있다:

- Address 스키마 자체에 효력발생일, 이동사유코드(31:신규/34:수정/**63:폐지**), 이전도로명주소(과거 주소 문자열을 참조하는 컬럼)가 있다 — 이는 Region의 폐지 이력, Road의 사용여부/말소일자와 정확히 같은 패턴이며, 도로명주소관리번호도 장기적으로 폐지·변경될 수 있는 코드임을 원본 스키마 자체가 증명한다. 자연키를 PK로 쓰면 이후 이력 확장이 Region/Road보다 더 번거로워진다(이미 두 모델에서 검증된 surrogate PK 이유가 그대로 적용됨).
- `doc/dev-environment/environment.md` §7의 "특별히 명시되지 않은 것은 Django 표준 관례를 따른다" 원칙과도 부합한다.

**추후검증**: 원본 파일이 PK1(관리번호)만으로 행 유일성을 보장하는지, 아니면 PK1~PK5(관리번호+도로명코드+지하여부+건물본번+건물부번) 전체 조합이 있어야 유일한지는 배경 지식만으로 확정할 수 없다. 이번 설계에서는 `management_no` 단독에 `unique=True`를 건다(관리번호가 이미 개별 도로명주소 하나를 가리키는 관리 목적의 식별자라고 보는 것이 상식적이므로). 실제 파일 적재 시 이 가정이 깨지는 사례(같은 관리번호가 다른 도로명코드/건물본번 조합으로 중복되는 경우)가 발견되면, unique 제약을 `(management_no, road_name, underground_type, building_main_no, building_sub_no)` 복합키로 확장하는 것을 재검토한다.

## 3. 법정동코드 — `LegalRegion` FK 연결 검토

Road 때는 읍면동코드가 3자리(법정동코드의 일부)뿐이라 8자리/10자리 불일치로 FK를 포기했다. Address의 법정동코드는 **10자리 전체**이므로 사정이 다르다.

- **추천(확정): 실제 FK로 연결한다.** `legal_region = ForeignKey(LegalRegion, on_delete=PROTECT)`. 근거: Address §6의 법정동코드(10)와 `LegalRegion.code`(10, unique)는 자릿수가 완전히 일치하고, 두 개의 독립적인 원천 스키마(Region 설계 시의 배경 지식, Address §6)가 공통적으로 "법정동코드 10자리"라고 증언하고 있어 Region 설계안의 "추후검증" 표시(자릿수 미확정)에 대한 교차 검증 근거가 하나 늘었다.
- `on_delete=PROTECT`를 추천한다(확정) — `LegalRegion.parent`와 동일한 근거로, 주소가 참조 중인 법정동 기준정보를 실수로 삭제하는 사고를 막는다.
- **법정동코드로부터 파생되는 시도명/시군구명/법정읍면동명/법정리명을 Address에 원본 그대로 CharField로 중복 저장할지, `legal_region` FK를 통해서만 조회하게 할지**도 함께 검토했다. **추천(확정): 중복 저장하지 않는다.** 근거:
  - 시도명/시군구명은 이미 `RoadName.sido_name`/`RoadName.sigungu_name`(Road 스텝에서 구현 완료)을 통해 `address.road_name.sido_name`으로 조회 가능하다. Road에서는 `LegalRegion` FK를 걸 수 없어 부득이하게 원본 그대로 저장했지만, Address는 애초에 `road_name` FK가 있으므로 다시 중복 저장할 이유가 없다.
  - 법정읍면동명/법정리명은 `legal_region`이 가리키는 `LegalRegion` 행(및 그 `parent` 체인)에서 조회 가능하다(레벨에 따라 자기 자신이 읍면동명이거나, `parent`가 읍면동명일 수 있음 — 이 조회 편의 메서드/property는 이번 설계 범위 밖이며 필요 시 이후 스텝에서 추가한다).
  - 이는 Region/Road 전체에서 일관되게 지켜온 원칙(FK로 얻을 수 있는 값은 원본 텍스트로 중복 저장하지 않는다)을 그대로 유지하는 것이다.
  - **추후검증/향후 최적화 여지**: 목록 화면 등에서 매번 조인·트리 순회가 부담되면 표시용 비정규화 컬럼을 다시 검토할 수 있으나, 지금은 실제 필요가 확인되지 않았으므로 추가하지 않는다.

## 4. 행정동코드/행정동명 처리 방침

- 컬럼 길이가 60자로, `AdministrativeRegion.code`(현재 10자, 그마저도 Region 설계안에서 "추후검증")와 자릿수 체계가 다를 가능성이 크다. 원본 스키마 자체가 이 두 컬럼을 "참고용"이라고 명시하고 있다.
- **추천(확정): `AdministrativeRegion`으로의 FK를 걸지 않는다.** Road의 `legal_eupmyeondong_code`와 같은 논리 — 원천이 스스로 "참고용/근사치"라고 밝힌 컬럼에 무결성을 강제하는 FK를 걸면, 실제 매칭 실패 시 데이터 적재 자체가 막히는 위험이 더 크다.
- 원본 그대로 `administrative_dong_code`/`administrative_dong_name`을 참고용 `CharField(max_length=60)`로 저장한다(확정).
- 행정동이 필요하면 이미 구현된 `RegionMapping`을 통해 `address.legal_region.administrative_mappings`로 간접 조회할 수 있다는 경로가 있다는 점도 함께 기록해 둔다 — 다만 N:M이라 여러 행정동이 나올 수 있으므로 이 경로와 참고용 컬럼(60자, 단일값으로 추정)이 항상 1:1로 맞아떨어지는지는 **추후검증**이다.

## 5. `RoadName` FK 연결 방식

- Road 스텝에서 이미 확정된 방향(§5, road-design-proposal.md)을 그대로 따른다: `road_name = ForeignKey(RoadName, on_delete=PROTECT)`. 도로명코드(12자)만으로 연결하고, `RoadSegment`(읍면동 구간)는 참조하지 않는다(확정).
- `on_delete=PROTECT`는 §3의 `legal_region`과 같은 근거다.

## 6. 이력·상태 컬럼 처리 방침

대상 컬럼: 효력발생일, 이동사유코드, 이전도로명주소.

Region/Road의 원칙(현재 유효한 데이터 중심, 원본 이력 컬럼은 그대로 보존하되 별도 이력 테이블 정규화는 하지 않음)을 그대로 따른다(**확정**):

- 별도의 `AddressHistory` 테이블은 이번 스텝에서 만들지 않는다.
- **이동사유코드는 Region/Road와 달리 이번에는 의미가 이미 알려져 있다(31:신규/34:수정/63:폐지)** — `MoveReasonCode(TextChoices)`로 실제 라벨을 붙여 제약한다(확정). `RoadChangeHistoryReason`이 의미를 몰라 코드값만 나열한 것과 다른 점이다.
- 이 값을 바탕으로 Region/Road의 `is_active`와 동일한 성격의 편의 필드 `is_active = BooleanField(default=True)`를 추가한다(확정, 원칙) — `move_reason_code == '63'`(폐지)이면 `False`로 매핑. 원본 코드(`move_reason_code`)는 그대로 보존하고, `is_active`는 조회 편의를 위한 파생 필드라는 점을 Region의 `level`(코드 자릿수에서 유도 가능하지만 조회 편의상 별도 컬럼으로 둔 것)과 같은 논리로 문서화한다.
- `effective_date`는 `DateField(null=True)`로 변환한다(확정, 원칙 — 파싱 방식은 ETL 단계 관심사).
- `previous_road_address`는 원본 길이(400자)가 명시되어 있으므로 `CharField(max_length=400, blank=True)`로 원본 그대로 보존한다(확정) — Road의 `grant_reason`을 `TextField`로 한 것은 길이가 불확실했기 때문이고, 여기는 길이가 확정되어 있어 `CharField`가 적절하다.
- `공동주택구분`은 코드값의 의미가 아직 확보되지 않았으므로(source-schema-reference.md §6) 원본 그대로 `CharField(max_length=1, blank=True)`로 보존하고 choices는 걸지 않는다(확정, 원칙 — 의미는 추후검증). 사용자가 언급한 "표기 규칙"(붙임1)에서 이 값이 주소 문자열 조합에 쓰인다는 점만 인지하고, 조합 로직 자체는 이번 설계 범위 밖이다.

## 7. 지번(산여부/지번본번/지번부번) 대표값 중복 저장 여부

원본 파일에 지번 관련 정보가 **두 군데** 있다: Address 자신의 산여부/지번본번/지번부번(대표 지번으로 추정)과, AddressRelatedJibun의 지번 목록(PK2~PK5로 지번을 식별하는 여러 행).

**추천(확정): 둘 다 유지한다 — 이는 단순 중복이 아니라 서로 다른 구조적 역할이다.**

- Address의 산여부/지번본번/지번부번은 "이 도로명주소의 대표 지번"이라는 **1:1 속성**이다. 이 값이 없으면 관련지번 자식 테이블까지 조인하지 않고는 기본적인 지번 표시조차 할 수 없다.
- AddressRelatedJibun은 "이 도로명주소가 걸쳐 있는 지번 전체 목록"이라는 **1:N 관계**다. 건물 하나가 여러 필지에 걸쳐 있는 경우(합필/복수 지번) 등 대표 지번 하나로는 담을 수 없는 정보를 위한 것이다.
- 이는 §1에서 다룬 관계 설계와도 일치한다 — Road의 `RoadName`(마스터, 단일값) + `RoadSegment`(목록)와 같은 패턴이 여기서도 반복된다: Address(대표 지번 1개, 마스터 속성) + AddressRelatedJibun(지번 목록, 자식 관계).

**추후검증**: 대표 지번 값이 관련지번 목록에도 항상 포함되어 있는지(즉 대표 지번이 관련지번 목록의 부분집합인지)는 실제 데이터로 확인이 필요하다. 지금 설계에서는 이 중복/포함 관계를 강제하는 제약(예: Address 생성 시 자동으로 동일한 AddressRelatedJibun 행 생성 등)을 걸지 않는다 — ETL 적재 단계의 관심사로 남겨 둔다.

또한 §3와 같은 이유로, AddressRelatedJibun에도 `legal_region = ForeignKey(LegalRegion, on_delete=PROTECT)`를 걸고 시도명/시군구명/법정읍면동명/법정리명은 중복 저장하지 않는다(확정, §3과 동일 원칙).

**추가 판단: AddressRelatedJibun의 도로명코드/지하여부/건물본번/건물부번/이동사유코드(§7 스키마의 #10~#14)는 저장하지 않는다(확정).** source-schema-reference.md §7에서 이미 "같은 도로명주소관리번호를 공유하는 §6 행의 값과 항상 동일할 것으로 추정"된다고 기록했다 — 하나의 도로명주소(관리번호)가 여러 지번에 걸쳐 있어도 그 도로/지하/건물번호 정체성 자체는 하나이기 때문이다. 이 값들은 `address_related_jibun.address.road_name`/`address.underground_type`/`address.building_main_no`/`address.building_sub_no`/`address.move_reason_code`로 그대로 조회 가능하므로, 원본 파일이 평평한(flat) 구조라 반복 기재했을 뿐인 컬럼을 그대로 다시 저장하지 않는다. **추후검증**: 실제 데이터에서 이 가정이 깨지는(부모 Address와 다른 값을 갖는) 사례가 발견되면 재검토한다.

## 8. 예상 필드 목록

### `Address` (도로명주소)

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | Django 기본 surrogate PK | 확정 |
| `management_no` | `CharField(max_length=26)`, unique | 아니오 | 도로명주소관리번호 | 확정(원칙) / 추후검증(단독 유일성) |
| `road_name` | `ForeignKey(RoadName)`, `on_delete=PROTECT` | 아니오 | 도로명코드(12) 기준 연결 | 확정 |
| `underground_type` | `IntegerField`, choices(`UndergroundType`: 0:지상/1:지하/2:공중/3:수상) | 아니오 | 지하여부(Address 고유 4값 체계, §3와 다름) | 확정(원칙) / 추후검증(그 외 값 존재 여부) |
| `building_main_no` | `CharField(max_length=5)` | 아니오 | 건물본번 | 추후검증(0 패딩 등) |
| `building_sub_no` | `CharField(max_length=5)` | 예 | 건물부번(없을 수 있음) | 추후검증 |
| `legal_region` | `ForeignKey(LegalRegion)`, `on_delete=PROTECT` | 아니오 | 법정동코드(10) 기준 연결 | 확정 |
| `is_mountain` | `BooleanField(default=False)` | 아니오 | 산여부(원본 0:대지/1:산 변환) | 확정(원칙) |
| `jibun_main_no` | `CharField(max_length=4)` | 아니오 | 지번본번(대표) | 추후검증 |
| `jibun_sub_no` | `CharField(max_length=4)` | 예 | 지번부번(대표, 없을 수 있음) | 추후검증 |
| `administrative_dong_code` | `CharField(max_length=60)` | 예 | 행정동코드(참고용, FK 없음) | 확정(FK 미설정 원칙) |
| `administrative_dong_name` | `CharField(max_length=60)` | 예 | 행정동명(참고용) | 확정(FK 미설정 원칙) |
| `postal_code` | `CharField(max_length=5)` | 예 | 기초구역번호(우편번호) | 추후검증 |
| `previous_road_address` | `CharField(max_length=400)` | 예 | 이전도로명주소, 원본 그대로 보존 | 확정(보존 원칙) |
| `effective_date` | `DateField` | 예 | 효력발생일(원본 YYYYMMDD) | 확정(원칙) / 추후검증(파싱) |
| `move_reason_code` | `CharField(max_length=2)`, choices(`MoveReasonCode`: 31:신규/34:수정/63:폐지) | 예 | 이동사유코드, 원본 보존 + 알려진 라벨 부여 | 확정(원칙) / 추후검증(그 외 코드 존재 여부) |
| `is_active` | `BooleanField(default=True)` | 아니오 | `move_reason_code`(63:폐지) 기반 파생 편의 필드 | 확정(원칙) |
| `housing_complex_type` | `CharField(max_length=1)` | 예 | 공동주택구분, 원본 보존(코드 의미 미확보) | 확정(보존 원칙) / 추후검증(의미) |
| `building_register_name` | `CharField(max_length=400)` | 예 | 건축물대장건물명 | 추후검증 |
| `sigungu_building_name` | `CharField(max_length=400)` | 예 | 시군구용건물명 | 추후검증 |
| `remarks` | `CharField(max_length=200)` | 예 | 비고 | 추후검증 |
| `created_at`/`updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |
| (중복 저장 안 함) 시도명/시군구명/법정읍면동명/법정리명 | - | - | §3 참고. `road_name`/`legal_region` FK로 대체 | 확정(비저장 원칙) |

### `AddressRelatedJibun` (관련지번)

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | Django 기본 surrogate PK | 확정 |
| `address` | `ForeignKey(Address)`, `on_delete=CASCADE`, `related_name='related_jibuns'` | 아니오 | 소속 도로명주소 | 확정 |
| `legal_region` | `ForeignKey(LegalRegion)`, `on_delete=PROTECT` | 아니오 | 법정동코드(10) 기준 연결 | 확정 |
| `is_mountain` | `BooleanField(default=False)` | 아니오 | 산여부(원본 0:대지/1:산 변환) | 확정(원칙) |
| `jibun_main_no` | `CharField(max_length=4)` | 아니오 | 지번본번 | 추후검증 |
| `jibun_sub_no` | `CharField(max_length=4)` | 예 | 지번부번(없을 수 있음) | 추후검증 |
| `created_at`/`updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |
| (중복 저장 안 함) 시도명/시군구명/법정읍면동명/법정리명 | - | - | §3/§7 참고. `legal_region` FK로 대체 | 확정(비저장 원칙) |
| (중복 저장 안 함) 도로명코드/지하여부/건물본번/건물부번/이동사유코드 | - | - | §7 "추가 판단" 참고. `address` FK로 대체 | 확정(비저장 원칙) / 추후검증(항상 동일 여부) |

`(address, legal_region, is_mountain, jibun_main_no, jibun_sub_no)` 조합에 `UniqueConstraint`를 둔다(확정, 원본 PK1~PK5 구조를 그대로 반영, Region/Road와 동일한 방식 재사용).

## 범위 밖 사항 (다음 단계 이후)

- 실제 `models.py` 구현/마이그레이션 (사용자 승인 후 별도 스텝)
- 주소 문자열 조합(표기 규칙, 붙임1) 로직 — 모델과 분리된 별도 서비스/메서드로 이후 스텝에서 다룸
- `legal_region`/`administrative_dong_code` 간의 정합성 검증 로직(§4의 "추후검증" 경로)
- 법정읍면동명/법정리명을 `legal_region` 계층에서 조회하는 편의 property/헬퍼
- Building/BuildingUnit/DetailAddress 모델 — 건물DB "건물정보"/"관련지번" 탭 스키마 확보 전까지 계속 보류
- 원천 데이터 다운로드/파싱/인코딩 변환 등 실제 ETL 코드
