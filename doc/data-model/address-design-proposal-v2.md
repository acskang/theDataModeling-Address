# Address(도로명주소) / AddressJibun(지번) / AddressAdditionalInfo(부가정보) 모델 설계안 v2 — Phase A (설계, 미구현)

> 이 문서는 [address-design-proposal.md](address-design-proposal.md)(폐기됨)를 대체한다. 폐기 사유: 그 문서는 "도로명주소 한글"(비정규화 통합 파일) 스키마를 원천으로 삼았지만, 이후 실제 원천 데이터를 다운로드해 확인한 결과 "주소DB"라는 별도 데이터셋이 같은 정보를 도로명코드/도로명주소/지번/부가정보 4개 테이블로 **정규화**한 형태로 배포된다는 것이 밝혀졌다. Region(법정동/행정동 분리)·Road(RoadName/RoadSegment 분리)에서 일관되게 정규화 원칙을 따라왔으므로, Address도 "주소DB"의 정규화 구조를 1차 원천으로 채택한다.

**아직 코드/마이그레이션은 작성하지 않는다.** 사용자 승인 후 별도 스텝에서 `address/models.py`에 실제 구현한다. 아래 각 항목에는 **확정**과 **추후검증** 표시를 붙인다.

## 전제

- 원천: [source-schema-reference.md](source-schema-reference.md) §8(도로명주소, 11컬럼)/§9(지번, 11컬럼)/§10(부가정보, 9컬럼). "주소DB" 4번째 테이블(도로명코드)은 이미 §1로 문서화되어 있고 `RoadName`/`RoadSegment`로 구현도 완료되어 있다.
- 파일 포맷은 실제 샘플 파일로 확정되었다(2026-07-28) — 파이프(`|`) 구분, 헤더 없음, CRLF, CP949. [etl-principles.md](etl-principles.md) 참고. 이번 설계 자체와는 무관(ETL 스텝의 관심사)하지만, 컬럼 수가 스키마 문서와 다를 수 있다는 사실(§9의 변동분 파일 사례)은 이번 설계의 필드 확정도를 "확정"이 아니라 "확정(원본 스키마 기준)"으로 다소 보수적으로 표시하는 근거가 된다.
- §8의 관리번호(25자)는 폐기된 문서가 다뤘던 "도로명주소관리번호"(26자, §6)와 **자릿수가 다른 별개의 자연키**다 — 이름이 비슷해 혼동하기 쉬우므로 명시해 둔다.
- 이미 구현된 `RoadName`/`RoadSegment`, `LegalRegion`/`AdministrativeRegion`/`RegionMapping`을 그대로 재사용한다.

## 폐기된 v1에서 유지 vs 변경한 판단 (요약)

| 항목 | v1(폐기)에서의 판단 | v2에서의 판단 | 근거 |
|---|---|---|---|
| PK 전략 | surrogate `id` + 자연키 unique | **유지** | 아래 §1 |
| 법정동코드 FK | `LegalRegion` 직접 연결 | **유지**(단, 소속 테이블이 Address→AddressJibun으로 이동) | 아래 §2 |
| 행정동코드/행정동명 | 참고용 CharField, FK 없음 | **유지**(AddressAdditionalInfo 소속으로 이동) | 아래 §3 |
| RoadSegment FK | (v1은 다루지 않음. Road 설계안 §5가 "RoadName만 참조"라고 확정했었음) | **RoadSegment를 FK로 채택** — road-design-proposal.md §5 뒤집힘 | 아래 §1 |
| 지번 중복 저장 | Address 본체(대표) + 자식 테이블(목록) 둘 다 저장 | **판단 변경: Address 본체엔 지번 필드 없음.** AddressJibun에만, `is_representative` 플래그로 대표/관련 구분 | 아래 §1, §2 |
| AddressJibun 부가 컬럼(도로명코드 등) | 부모 FK로 대체(중복 저장 안 함) | **논점 자체가 해소됨** — 새 지번 테이블 원본에 애초에 이 컬럼들이 없음 | 아래 §2 |

## 1. Address 모델 (주소DB "도로명주소" 테이블 기준)

### PK 전략 — 유지

v1의 판단(surrogate `id` + 자연키를 `unique` 필드로 보존, Region/Road와 동일 패턴)을 그대로 따른다(**확정**). 이번엔 v1보다 근거가 더 분명해졌다 — §8의 PK는 "관리번호(25) 단독"이라고 명확히 기술되어 있어, v1에서 있었던 "PK1~PK5 복합키일 수도 있다"는 불확실성(추후검증 항목)이 해소되었다. `management_no = CharField(max_length=25, unique=True)`로 확정(자릿수 자체는 원본 스키마 기준 확정, 실제 파일로 100% 재검증된 것은 파일 포맷 3종(구분자/헤더/개행)뿐이므로 컬럼 자릿수는 "확정(원본 스키마 기준)"으로 표시).

### RoadSegment FK 채택 여부 — 재검토 결과: RoadSegment로 변경

road-design-proposal.md §5는 "Address는 도로명코드(12자)만으로 도로를 참조하고 RoadSegment는 필요 없다"고 확정했었다. 이는 "도로명주소 한글" 스키마(도로명코드만 있고 읍면동일련번호는 없었음)만 근거로 삼은 판단이었다.

§8(주소DB "도로명주소" 테이블)은 **FK1(도로명코드)과 FK2(읍면동일련번호)를 둘 다 명시**하고 있다 — 이 둘의 조합은 정확히 이미 구현된 `RoadSegment`의 `UniqueConstraint(road_name, segment_no)`와 일치한다.

**추천(확정): `road_segment = ForeignKey(RoadSegment, on_delete=PROTECT, related_name='addresses')`로 변경한다.** `road_name`(RoadName) FK는 별도로 두지 않는다. 근거:

- 원천 데이터 자체가 "도로명코드만으로는 부족하고 읍면동일련번호까지 있어야 한 도로명주소를 특정할 수 있다"고 명시적으로 말하고 있다 — RoadSegment는 "도로가 지나가는 특정 읍면동 구간"을 나타내므로, 실제 건물의 주소는 도로 전체가 아니라 그 도로의 특정 구간에 속한다는 것이 더 정확한 모델링이다.
- `RoadName`이 필요하면 `address.road_segment.road_name`으로 얻을 수 있으므로, `road_name` FK를 별도로 두는 것은 Region/Road에서 일관되게 지켜온 "FK로 얻을 수 있는 값은 중복 저장하지 않는다" 원칙에 위배된다.
- `on_delete=PROTECT`는 Road/Region 전반에서 써 온 것과 같은 근거(참조되는 기준정보를 실수로 삭제하는 사고 방지)다.

road-design-proposal.md §5에도 이 정정을 반영하는 짧은 주석을 추가해 두었다(문서 간 불일치 방지).

### 지번 필드 없음 — 확정

§8(도로명주소 테이블) 원본에 산여부/지번본번/지번부번 필드가 전혀 없다. v1은 "대표 지번"을 Address 본체에도 별도로 두자고 판단했었지만, 이는 원본 스키마와 맞지 않는 설계였다(v1 작성 당시 근거로 삼았던 "도로명주소 한글" 스키마에는 실제로 지번 필드가 있었으므로 그 시점엔 합리적인 판단이었지만, 이제는 다른 원천을 쓰기로 했으므로 그 판단도 함께 바뀐다). **원본 그대로 Address 모델에는 지번 필드를 두지 않는다(확정)** — 대표/관련 지번 모두 §2(AddressJibun)에서만 다룬다.

### 나머지 필드 처리 방침

- `underground_type`: §8의 지하여부(1)는 코드값이 이번엔 다시 나열되지 않았으나, source-schema-reference.md §6에서 이미 확인한 4값 체계(0:지상/1:지하/2:공중/3:수상)를 잠정 재사용한다(**추후검증** — 이 테이블의 지하여부가 §6과 같은 코드 체계인지 별도로 재확인되지 않음).
- `change_reason_code`: §8의 변경사유코드(2, 31/34/63)는 v1에서 다룬 이동사유코드와 같은 코드값이므로 동일한 라벨(31:신규/34:수정/63:폐지)을 잠정 재사용한다(**추후검증** — 필드명이 "변경사유코드"로 바뀌었으므로 실제로 같은 코드 체계인지 확인 필요). 이 값을 바탕으로 `is_active`(63→`False`) 파생 필드를 v1과 동일한 원칙으로 추가한다(확정, 원칙).
- `notice_date`(고시일자, NULL 가능): `DateField(null=True)`(확정, 원칙 — 파싱은 ETL 관심사).
- `previous_address_ref`(변경전도로명주소, 25자, NULL 가능): 길이가 `management_no`와 똑같이 25자라는 점이 눈에 띈다 — 문자열 그대로의 "이전 주소"가 아니라 **이전 레코드의 관리번호를 가리키는 포인터일 가능성**이 있다(RoadName의 `change_history_info`가 도로명코드+읍면동일련번호를 담은 포인터였던 것과 비슷한 패턴). 이번 단계에서는 원본 그대로 raw `CharField(max_length=25, blank=True)`로 보존하고, self-FK 등은 걸지 않는다(**추후검증** — 실제 값 샘플로 포인터 여부 확인 필요, 자기참조 FK는 그 이후 재검토).
- `basic_area_no`(기초구역번호, 5): §10의 "우편번호"와는 별개 개념이므로 혼동하지 않도록 필드명을 다르게 둔다. `CharField(max_length=5, blank=True)`(추후검증).
- `has_detail_address`(상세주소부여여부, 0/1): `BooleanField`. 이 값은 향후 DetailAddress 모델(현재 보류 중)이 이 주소에 대해 존재할 것으로 기대되는지를 미리 알려주는 신호라는 점만 기록해 둔다(확정, 원칙 — DetailAddress 자체 설계는 범위 밖).

## 2. AddressJibun 모델 (주소DB "지번" 테이블 기준, 대표+관련 통합)

- **관계**: `address = ForeignKey(Address, on_delete=CASCADE, related_name='jibuns')`(확정) — Road의 `RoadSegment → RoadName`, v1의 `AddressRelatedJibun → Address`와 같은 근거(자식 행이 부모 없이는 의미가 없는 종속 관계).
- **PK 전략**: surrogate `id` + `UniqueConstraint(fields=['address', 'sequence_no'])`(확정) — §9의 PK1(관리번호)+PK2(일련번호)를 그대로 반영. `sequence_no = CharField(max_length=3)`(추후검증 — 0 패딩 등).
- **법정동코드 FK**: v1 §3의 판단(실제 FK 연결, `on_delete=PROTECT`)을 그대로 유지한다(확정) — 근거(10자리 완전 일치)도 동일하다. **단, 이번엔 이 필드가 Address 본체가 아니라 AddressJibun에 있다는 점에 유의** — §8(도로명주소 테이블)에는 법정동코드가 없고, §9(지번 테이블)에만 있다. `legal_region = ForeignKey(LegalRegion, on_delete=PROTECT)`.
- v1과 같은 원칙으로, 법정동코드 FK가 있으므로 시도명/시군구명/법정읍면동명/법정리명은 원본 그대로 중복 저장하지 않는다(확정, 비저장 원칙) — `legal_region` FK(및 `RoadSegment`/`RoadName`을 통한 경로)로 대체.
- `is_mountain`(산여부, 0:대지/1:산 → Boolean), `jibun_main_no`(CharField(4)), `jibun_sub_no`(CharField(4))는 v1과 동일한 변환 원칙(확정).
- `is_representative`(대표여부, 0:관련지번/1:대표지번 → `BooleanField(default=False)`)(확정) — v1이 "Address 본체 대표값 + 자식 목록"으로 이원화했던 것을, 새 원본 스키마의 설계 의도(플래그 하나로 통합) 그대로 따른다.
- v1의 "AddressRelatedJibun에 딸려온 도로명코드/지하여부/건물본번/건물부번/이동사유코드를 저장할지" 논점은 **이번 스키마에서 자체적으로 해소되었다** — §9(지번 테이블) 원본에 그 컬럼들이 애초에 없다(법정동코드/시도명/시군구명/법정읍면동명/법정리명/산여부/지번본번/지번부번/대표여부만 존재). 별도 판단이 필요 없다.
- **추가 제안(설계자 판단, 승인 필요 — 원본 스키마엔 없는 제약)**: 하나의 `Address`에 `is_representative=True`인 `AddressJibun`이 두 개 이상 있으면 안 된다는 것이 "대표"라는 말의 자연스러운 의미다. 이를 DB 레벨에서 강제하는 부분 유니크 제약(`UniqueConstraint(fields=['address'], condition=Q(is_representative=True), name='unique_representative_jibun_per_address')`, SQLite에서도 지원되는 partial index)을 추가할지 검토를 제안한다. 원본 스키마가 명시적으로 요구하는 제약은 아니므로 **확정하지 않고 제안으로만 남긴다** — 승인 시 §5 필드 목록에 반영한다.

## 3. AddressAdditionalInfo 모델 (주소DB "부가정보" 테이블 기준)

### 1:1 분리 vs Address에 흡수(merge) — 비교와 추천안

| 방식 | 장점 | 단점 |
|---|---|---|
| Address에 필드로 흡수 | 조회 시 조인이 필요 없음(부가정보도 거의 항상 함께 조회될 값들). 순수하게 1:1이라 관계형 모델링상 별도 테이블일 "필연성"은 약함(Region/Road/AddressJibun과 달리 1:N이 아님) | 원본이 별도 파일로 독립 배포되는 구조와 모델 경계가 어긋난다. 부가정보 컬럼 중 다량배달처명/우편번호일련번호처럼 NULL이 잦은 컬럼이 Address의 "핵심" 컬럼들과 섞여 테이블 성격이 흐려진다 |
| 별도 1:1 테이블(`AddressAdditionalInfo`) 유지 | 원본 파일 경계와 모델 경계가 일치해 ETL 로더 구현이 단순해진다(파일 하나 → 테이블 하나, 부분 컬럼 업데이트를 위해 기존 Address 행을 건드릴 필요 없음). 선택적/희소(sparse)한 컬럼을 핵심 테이블과 분리해 Address 테이블의 책임을 좁게 유지 | 거의 항상 함께 조회되므로 조인이 잦다(단, Django `select_related`로 비용은 크지 않음) |

**추천(확정, 설계자 판단 — 승인 필요): 별도 1:1 테이블로 유지한다.** 결정적 근거는 관계의 카디널리티(1:1이라 정규화상 필연성은 약함)보다 **ETL 파일 경계와의 일치**다 — 이 프로젝트는 정부가 배포하는 여러 파일을 지속적으로 적재/갱신하는 것이 핵심 목적이고, "도로명주소"와 "부가정보"가 원본에서부터 별도 파일로 분리 배포된다는 사실은 두 데이터가 서로 다른 주기·다른 완전성으로 갱신될 수 있다는 뜻이다. 테이블을 파일 단위로 맞춰 두면 향후 ETL 로더가 "파일 하나 = 테이블 하나"로 단순하게 구현된다.

- **PK 전략은 Region/Road/AddressJibun과 다르게 간다(확정, 원칙)**: `address = models.OneToOneField(Address, on_delete=CASCADE, primary_key=True, related_name='additional_info')`. 별도 surrogate `id`를 두지 않는다. 근거: Region/Road/AddressJibun의 surrogate PK 원칙은 "1:N 자식 엔티티가 자기 자신의 독립적인 정체성을 가질 때" 적용한 것인데, `AddressAdditionalInfo`는 다중성이 없는 **같은 엔티티의 수직 분할(테이블 스플리팅)**이라 성격이 다르다. `OneToOneField(primary_key=True)`는 이런 "확장 테이블" 패턴에 대한 Django의 표준 관용구다(`doc/dev-environment/environment.md` §7 "명시되지 않은 것은 Django 표준 관례를 따른다"와 부합).
- `on_delete=CASCADE`(확정) — 부모 `Address` 없이는 의미가 없는 종속 확장 데이터이므로 AddressJibun과 같은 근거.
- 행정동코드/행정동명은 v1 §4의 판단(참고용 CharField, `AdministrativeRegion` FK 없음)을 그대로 유지하되(확정), 소속 테이블이 이번엔 `AddressAdditionalInfo`다. 길이는 §10 기준 10/20자로 갱신(v1의 60/60자와 다름 — 이번 스키마가 더 최근에 확인된 값이므로 이쪽을 채택).
- `postal_code`(우편번호, 5)와 `postal_seq_no`(우편번호일련번호, 3, NULL)는 Address의 `basic_area_no`(기초구역번호)와는 별개 개념이므로 필드명을 명확히 구분한다(확정, 원칙 — 값 자체의 정확한 용도 구분은 추후검증).
- `bulk_delivery_name`(다량배달처명, 40, NULL), `building_register_name`(건축물대장건물명, 40), `sigungu_building_name`(시군구건물명, 40)은 원본 그대로 보존(추후검증, 길이).
- `is_apartment`(공동주택여부, 0/1): `BooleanField`(확정) — §6의 "공동주택구분"과 달리 이번엔 이분법 코드로 명확히 확인되어, v1처럼 의미 불명 상태로 raw 보존할 필요 없이 바로 Boolean으로 변환 가능.

## 4. 예상 필드 목록

### `Address`

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | surrogate PK | 확정 |
| `management_no` | `CharField(max_length=25)`, unique | 아니오 | 관리번호(§6의 도로명주소관리번호 26자와는 별개) | 확정(원본 스키마 기준) |
| `road_segment` | `ForeignKey(RoadSegment)`, `on_delete=PROTECT` | 아니오 | 도로명코드+읍면동일련번호 기준 연결(§1 재검토 결과, `RoadName` 아님) | 확정 |
| `underground_type` | `IntegerField`, choices(`UndergroundType`: 0:지상/1:지하/2:공중/3:수상) | 아니오 | 지하여부 | 확정(원칙) / 추후검증(코드 체계 재확인) |
| `building_main_no` | `CharField(max_length=5)` | 아니오 | 건물본번 | 추후검증 |
| `building_sub_no` | `CharField(max_length=5)` | 예 | 건물부번 | 추후검증 |
| `basic_area_no` | `CharField(max_length=5)` | 예 | 기초구역번호(부가정보의 우편번호와 별개) | 추후검증 |
| `change_reason_code` | `CharField(max_length=2)`, choices(`AddressChangeReasonCode`: 31:신규/34:수정/63:폐지) | 예 | 변경사유코드 | 확정(원칙) / 추후검증(코드 체계 재확인) |
| `is_active` | `BooleanField(default=True)` | 아니오 | `change_reason_code`(63:폐지) 기반 파생 편의 필드 | 확정(원칙) |
| `notice_date` | `DateField` | 예 | 고시일자 | 확정(원칙) / 추후검증(파싱) |
| `previous_address_ref` | `CharField(max_length=25)` | 예 | 변경전도로명주소 — 이전 레코드 관리번호 포인터일 가능성(원본 그대로 raw 보존, FK 없음) | 확정(보존 원칙) / 추후검증(포인터 여부) |
| `has_detail_address` | `BooleanField(default=False)` | 아니오 | 상세주소부여여부 | 확정(원칙) |
| `created_at`/`updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |
| (필드 없음) 산여부/지번본번/지번부번 | - | - | §1 참고. `AddressJibun`으로 이전 | 확정(비보유 원칙) |

### `AddressJibun`

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | surrogate PK | 확정 |
| `address` | `ForeignKey(Address)`, `on_delete=CASCADE`, `related_name='jibuns'` | 아니오 | 소속 도로명주소 | 확정 |
| `sequence_no` | `CharField(max_length=3)` | 아니오 | 일련번호. `address`와 조합해 유니크 | 추후검증(0 패딩) |
| `legal_region` | `ForeignKey(LegalRegion)`, `on_delete=PROTECT` | 아니오 | 법정동코드(10) 기준 연결 | 확정 |
| `is_mountain` | `BooleanField(default=False)` | 아니오 | 산여부 | 확정(원칙) |
| `jibun_main_no` | `CharField(max_length=4)` | 아니오 | 지번본번 | 추후검증 |
| `jibun_sub_no` | `CharField(max_length=4)` | 예 | 지번부번 | 추후검증 |
| `is_representative` | `BooleanField(default=False)` | 아니오 | 대표여부 | 확정(원칙) |
| `created_at`/`updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |
| (중복 저장 안 함) 시도명/시군구명/법정읍면동명/법정리명 | - | - | `legal_region` FK로 대체 | 확정(비저장 원칙) |

`(address, sequence_no)` 조합에 `UniqueConstraint`(확정). `(address, is_representative=True)` 부분 유니크 제약은 §2 "추가 제안" 참고 — **승인 필요, 아직 확정 아님**.

### `AddressAdditionalInfo`

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `address` | `OneToOneField(Address)`, `primary_key=True`, `on_delete=CASCADE` | 아니오 | PK 겸 FK(surrogate id 없음) | 확정(원칙) |
| `administrative_dong_code` | `CharField(max_length=10)` | 예 | 행정동코드(참고용, FK 없음) | 확정(FK 미설정 원칙) |
| `administrative_dong_name` | `CharField(max_length=20)` | 예 | 행정동명(참고용) | 확정(FK 미설정 원칙) |
| `postal_code` | `CharField(max_length=5)` | 예 | 우편번호(Address의 기초구역번호와 별개) | 추후검증 |
| `postal_seq_no` | `CharField(max_length=3)` | 예 | 우편번호일련번호 | 추후검증 |
| `bulk_delivery_name` | `CharField(max_length=40)` | 예 | 다량배달처명 | 추후검증 |
| `building_register_name` | `CharField(max_length=40)` | 예 | 건축물대장건물명 | 추후검증 |
| `sigungu_building_name` | `CharField(max_length=40)` | 예 | 시군구건물명 | 추후검증 |
| `is_apartment` | `BooleanField(default=False)` | 아니오 | 공동주택여부 | 확정(원칙) |

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 `models.py` 구현/마이그레이션~~ — 완료(아래 "구현 완료" 참고)
- ~~`AddressJibun`의 대표지번 부분 유니크 제약 채택 여부~~ — 승인됨, 구현 완료
- `previous_road_address`가 실제로 이전 관리번호를 가리키는 포인터인지 검증, 맞다면 self-FK 전환 검토
- 주소 문자열 조합(표기 규칙) 로직
- Building/BuildingUnit/DetailAddress 모델 — 건물DB "건물정보"/"관련지번" 탭 스키마 확보 전까지 계속 보류
- 변동분 파일의 컬럼 수 검증을 포함한 실제 ETL 파싱 코드

---

## 구현 완료 (2026-07-28)

`address/models.py`에 `Address`/`AddressJibun`/`AddressAdditionalInfo`로 구현했다. 대표지번 부분 유니크 제약(§2 "추가 제안")이 승인되어 그대로 구현에 반영되었다. 구현 지시에서 이 설계안과 다른 필드명을 다수 지정했으므로, 아래 대응표에 그 차이와 근거를 기록한다.

### 설계안 대비 필드 대응표 — `Address`

| 설계안 필드 | 구현 필드 | 비고 |
|---|---|---|
| `id` | `id` | 변경 없음 |
| `management_no` | `management_no = CharField(max_length=25, unique=True)` | 변경 없음 |
| `road_segment` | `road_segment = ForeignKey(RoadSegment, on_delete=PROTECT, related_name='addresses')` | 변경 없음(§1 재검토 결과 그대로) |
| `underground_type` | `is_underground = IntegerField(choices=UndergroundType.choices)` | 필드명 변경(`is_underground`). `is_` 접두사지만 실제로는 4값(지상/지하/공중/수상) 선택 필드로, Boolean이 아니다 — 구현 지시에서 명시적으로 지정한 이름을 그대로 따랐다 |
| `building_main_no`/`building_sub_no` | 동일 | 변경 없음 |
| `basic_area_no` | `basic_area_no = CharField(max_length=5, blank=True)` | **정정 완료(2026-07-28)**. Phase B 최초 구현 시 프롬프트 지시 과정의 실수로 `postal_code`라는 이름이 지정되어 `AddressAdditionalInfo.postal_code`(우편번호, §10)와 이름이 겹치는 문제가 있었다 — 원 설계안(v2)이 애초에 `basic_area_no`/`postal_code`로 이름을 다르게 둔 의도(두 개념 혼동 방지)를 그대로 살려 `basic_area_no`로 되돌렸다. 마이그레이션은 `RenameField`로 처리되어 기존 데이터가 보존된다(자세한 내용은 아래 "필드명 정정" 절 참고) |
| `change_reason_code` | 동일(`ChangeReasonCode` TextChoices, 31/34/63) | 변경 없음 |
| `is_active` | `is_active = BooleanField(default=True)` | 구현 지시의 필드 목록에는 빠져 있었으나, "설계안 §4의 필드 목록과 정확히 대조하여 누락 없이 구현"하라는 지시에 따라 설계안대로 포함했다 |
| `notice_date` | 동일 | 변경 없음 |
| `previous_address_ref` | `previous_road_address = CharField(max_length=25, blank=True)` | 필드명 변경. 포인터 가능성에 대한 `help_text`는 유지 |
| `has_detail_address` | 동일(`BooleanField(default=False)`) | 변경 없음 |
| `created_at`/`updated_at` | 동일 | 변경 없음 |
| (설계안에 없던 항목) | `Meta.indexes = [Index(fields=['is_active'])]` | `management_no`는 `unique=True`가, `road_segment`는 Django `ForeignKey`가 각각 이미 인덱스를 생성하므로(Region/Road와 동일 원칙) 구현 지시가 예시로 든 `management_no` 인덱스는 중복이라 추가하지 않았다. 대신 `list_filter`로도 쓰는 `is_active`에 인덱스를 추가했다 |

### 설계안 대비 필드 대응표 — `AddressJibun`

| 설계안 필드 | 구현 필드 | 비고 |
|---|---|---|
| `id`/`address`/`sequence_no` | 동일 | 변경 없음(`address`는 `on_delete=CASCADE, related_name='jibuns'`) |
| `legal_region` | 동일(`on_delete=PROTECT`) | 변경 없음. 구현 지시가 예시로 든 `legal_region` 인덱스는 추가하지 않았다 — `ForeignKey`가 이미 자동 인덱스를 생성하므로(Road의 `road_name` 처리와 동일 원칙) |
| `is_mountain` | `BooleanField(default=False)` | 지시가 "Bool 또는 choices" 중 선택하라고 했고, 설계안이 이미 Boolean으로 확정해 둔 원칙을 그대로 따랐다 |
| `jibun_main_no`/`jibun_sub_no` | 동일 | 변경 없음 |
| `is_representative` | `BooleanField(default=False)` | 변경 없음 |
| `created_at`/`updated_at` | 동일 | 변경 없음 |
| `UniqueConstraint(address, sequence_no)` | `unique_address_jibun_sequence_no` | 변경 없음 |
| (승인 대기였던 항목) | `UniqueConstraint(fields=['address'], condition=Q(is_representative=True), name='unique_representative_jibun_per_address')` | **승인 반영**. SQLite에서 부분 유니크 인덱스로 정상 생성됨(마이그레이션에서 별도 제약으로 확인) |

### 설계안 대비 필드 대응표 — `AddressAdditionalInfo`

| 설계안 필드 | 구현 필드 | 비고 |
|---|---|---|
| `address`(OneToOneField, PK) | 동일 | 변경 없음(`on_delete=CASCADE, primary_key=True, related_name='additional_info'`) |
| `administrative_dong_code`/`administrative_dong_name` | `administrative_region_code`/`administrative_region_name` | 필드명 변경 |
| `postal_code` | 동일 | 변경 없음. `help_text`만 `Address.basic_area_no`를 가리키도록 갱신(아래 "필드명 정정" 참고) |
| `postal_seq_no` | `postal_serial_no = CharField(max_length=3, null=True, blank=True)` | 필드명 변경 + **의도적으로 `null=True` 채택** — 이 프로젝트는 지금까지 CharField에 `null=True`를 쓰지 않고 `blank=True`만 쓰는 것을 일관된 관례로 삼아 왔지만(Region/Road 구현완료 문서에 명시), 구현 지시가 "2015.8.1 이후 미제공"이라는 구체적 근거를 들어 명시적으로 `null=True`를 지정했다. 이 값이 없는 것이 "빈 문자열"이 아니라 "그 시점 이후 그 데이터 자체가 생산되지 않음"이라는 구조적으로 다른 의미이므로, 일반 관례의 의도적 예외로 인정하고 그대로 반영했다 |
| `bulk_delivery_name` | `mass_delivery_place_name = CharField(max_length=40, null=True, blank=True)` | 필드명 변경 + 위와 동일한 이유로 `null=True` 채택 |
| `building_register_name`/`sigungu_building_name` | 동일 | 변경 없음 |
| `is_apartment` | `is_apartment_complex = BooleanField(default=False)` | 필드명 변경 |
| `created_at`/`updated_at` | 동일 | 변경 없음 |

### admin.py 등록

- `AddressAdmin`: `list_display`(management_no/road_segment/building_main_no/building_sub_no/has_detail_address), `search_fields`(management_no) — 구현 지시 그대로. `list_filter=('is_active',)`는 지시에 없었지만 Region/Road 전체에서 일관되게 써 온 관례라 추가했다
- `AddressJibunInline`(`TabularInline`, `is_representative`를 첫 컬럼으로 배치해 강조), `AddressAdditionalInfoInline`(`StackedInline`, 1:1이므로) — 둘 다 `AddressAdmin.inlines`에 등록
- `AddressJibun`/`AddressAdditionalInfo`는 이번엔 독립 등록(`@admin.register`)하지 않았다 — 구현 지시가 인라인 등록만 요청했고(Road의 `RoadSegment`처럼 별도 조회 화면이 필요하다는 요청은 없었음), 불필요한 추가 화면을 만들지 않기 위해 지시 범위를 넘기지 않았다

### 검증

- `manage.py check` — 이상 없음
- `manage.py makemigrations address` — `address/migrations/0003_address_addressadditionalinfo_addressjibun_and_more.py` 생성(모델 3종 + `Address.is_active` 인덱스 1개 + `AddressJibun` 제약 2개(시퀀스 유니크, 대표지번 부분 유니크))
- `manage.py migrate` — 정상 적용
- `manage.py test address` — **21개 테스트 전부 통과**(기존 Region 8 + Road 5 + 신규 Address 3 + AddressJibun 3 + AddressAdditionalInfo 2). 대표지번 유일성 제약 테스트(`test_representative_jibun_uniqueness`) 포함 — 같은 `Address`에 `is_representative=True`인 `AddressJibun`을 두 번째로 생성하면 `IntegrityError` 발생을 확인, SQLite 부분 유니크 인덱스가 의도대로 동작함을 검증
- `manage.py makemigrations --check --dry-run` — `No changes detected`(모델과 마이그레이션 상태 일치)

### 필드명 정정: `Address.postal_code` → `Address.basic_area_no` (2026-07-28)

Phase B 최초 구현 시 프롬프트 지시 과정의 실수로 `Address`의 기초구역번호 필드가 `postal_code`로 지정되어, `AddressAdditionalInfo.postal_code`(우편번호)와 이름이 겹치는 문제가 있었다. 원 설계안(v2 §3)이 두 개념을 `basic_area_no`/`postal_code`로 다르게 명명한 의도(혼동 방지)를 되살려 `Address.postal_code`를 `basic_area_no`로 되돌렸다.

- `models.py`: `Address.postal_code` → `basic_area_no`로 필드명 변경(`verbose_name='기초구역번호'`, `help_text`는 유지). `AddressAdditionalInfo.postal_code`는 그대로 두되, `help_text`가 `Address.postal_code`가 아니라 `Address.basic_area_no`를 가리키도록 갱신.
- `admin.py`/`tests.py`: 이 필드를 참조하는 곳이 없어 수정 불필요(확인만 함).
- 마이그레이션: `address/migrations/0004_rename_postal_code_address_basic_area_no_and_more.py` — `migrations.RenameField`(Address, `postal_code`→`basic_area_no`, 기존 데이터 보존) + `AddressAdditionalInfo.postal_code`의 `help_text` 변경을 반영하는 `AlterField`(DB 스키마에는 영향 없음, `help_text`는 DB 컬럼에 저장되지 않는 메타데이터).
- 재검증: `manage.py check` 이상 없음 → `migrate` 정상 적용 → `manage.py test address` 21개 전체 재통과 → `makemigrations --check --dry-run` `No changes detected`.

### `ChangeReasonCode` choices 보정: 실데이터에서 51/70/71/79 관찰 (2026-07-28)

ETL 설계 단계([etl-source-mapping.md](etl-source-mapping.md) §4)에서 실제 `주소_변동분.txt`(주소DB 변동분 배포본)를 열어 `change_reason_code` 값 분포를 확인한 결과, 구현 당시 알고 있던 `31`(신규)/`34`(수정)/`63`(폐지) 외에 `51`/`70`/`71`/`79` 4종이 추가로 관찰되었다(샘플 300,000행 기준).

**재확인(문서 범위 내)**: 이 4개 코드의 의미를 확인하기 위해, 이미 확보된 캡처/문서(source-schema-reference.md 전체, 각 설계안 문서)를 다시 훑었다 — 31/34/63 외의 코드 의미를 안내하는 내용은 어디에도 없었다. Building의 `ChangeReasonCode`에 `72`(건물군내일부건물폐지)/`73`(건물군내일부건물생성)이 있어 70번대라는 점에서 막연히 연상되지만, Building의 72/73과 Address에서 관찰된 70/71/79가 같은 의미 체계라고 볼 근거는 전혀 없다(서로 다른 테이블의 서로 다른 코드 공간일 수 있다) — 이 연상을 근거로 라벨을 추측하지 않는다.

**결정(확정)**: `Address.ChangeReasonCode`에 `51`/`70`/`71`/`79`를 **라벨을 코드값 그대로 둔 채** 추가한다("의미 미확인" 상태를 라벨에 드러내지 않고, 클래스 docstring에만 그 사실과 근거를 기록). 원천 문서에 안내가 없는 값에 임의로 의미를 붙이면, 나중에 실제 의미가 밝혀졌을 때 조용히 틀린 라벨이 굳어질 위험이 있기 때문이다.

**Building/DetailAddress에 미치는 영향(중요 — 지시 전제 정정)**: `DetailAddress.change_reason_code`는 `choices=Address.ChangeReasonCode.choices`로 **Address의 클래스를 그대로 참조**하므로 이번 갱신이 자동 반영된다. 반면 `Building.change_reason_code`는 `choices=Address.ChangeReasonCode.choices`가 아니라 **Building 자신의 독립된 `ChangeReasonCode`**(31/34/63/72/73, building-design-proposal.md에서 "값 집합이 달라 재사용하지 않는다"고 이미 확정한 별개 클래스)를 쓴다 — 이번 변경으로 **자동 반영되지 않는다**. 또한 Building의 실제 원천 파일(건물DB 건물정보)은 아직 확보되지 않아([etl-source-mapping.md](etl-source-mapping.md) 참고) Building 쪽에 51/70/71/79 같은 코드가 실제로 나타나는지 확인할 데이터 자체가 없다 — 따라서 이번 스텝에서 Building의 `ChangeReasonCode`는 건드리지 않는다(추측 근거 없음).
