# theDataModeling-Address 전체 DB 논리적 ERD (Logical ERD)

> 조사 기준일: 2026-07-28 (영문명 테이블 2개 반영: 2026-07-30)
> 근거: [물리 모델](03-physical-erd.md)와 동일한 근거(로컬 DB `db.sqlite3` 실제 스키마, `address/models.py` 마이그레이션 `0001`~`0008` 전체 반영 상태)를 추상화해서 작성했다.
> **표 형태로 요약해 보려면**: [04. 엔티티 매핑표](04-entity-mapping-table.md)(논리 엔티티 ↔ 물리 테이블 한 줄 요약), [05. 속성(컬럼) 매핑표](05-column-mapping-table.md)(이 문서의 각 엔티티 속성을 테이블별로 상세 나열), [06~10 사전류](06-term-dictionary.md)(속성명 표준화 근거) 참고.
> 대상 독자: 설계를 검토하는 개발자/설계자
> 표현 범위: 모든 엔티티의 속성(컬럼) 전체, 데이터 타입(추상 수준), PK/FK, 관계의 카디널리티(1:1, 1:N, N:M), NOT NULL 여부(업무 규칙이므로 포함), UNIQUE 여부(`UK`)까지 표현한다. 물리 모델에서 조인 테이블로 구현된 N:M 관계는 조인 테이블을 생략하고 N:M으로 단순화했다(대응 물리 테이블은 모듈 A 절 각주에 명시). "없으면 0" 같은 sentinel 값 규칙은 DB 저장 옵션이 아니라 업무 규칙이므로 속성 설명에 프로즈로 포함했다.
> 생략 항목: 인덱스명, 물리 저장 옵션, DB 벤더별 타입/길이, `DEFAULT` 값(단, 그 값이 업무 규칙을 의미하는 경우는 프로즈로만 남김 — 위 참고), 제약조건명, `ON DELETE`(App) 정책 세부사항. 이 항목들은 [물리 모델](03-physical-erd.md)에서 확인한다.
> 추상 타입 표기: `문자열`(varchar/text/char), `정수`(bigint/integer), `일시`(datetime), `일자`(date), `논리값`(boolean).
> **표기 규칙(2026-07-31 추가)**: 엔티티명·속성명 모두 "한글명(영문명)" 형식으로 병기한다(예: `법정동 (LegalRegion)`, `코드(code)`) — 영문명은 관계선에서 계속 참조하는 실제 식별자이므로 그대로 두고, 한글명만 Mermaid의 엔티티 별칭 문법(`EntityName["표시할 라벨"]`)으로 덧붙였다. 속성명 쪽은 Mermaid `erDiagram`의 속성 토큰이 공백을 허용하지 않아, 한글명에 공백이 있던 경우(예: "유효 여부") 붙여썼다(`유효여부(is_active)`) — 뜻은 그대로고 표기만 변경.
> 대응 관계: 각 모듈 다이어그램 아래 "논리 엔티티 → 물리 테이블" 대응표. 물리 모델은 [03-physical-erd.md](03-physical-erd.md), 개념 모델은 [01-conceptual-erd.md](01-conceptual-erd.md) 참고.

---

## 모듈 A. 행정구역

```mermaid
erDiagram
    LegalRegion["법정동 (LegalRegion)"] {
        정수 ID(id) PK
        문자열 코드(code) "NOT NULL, UK"
        문자열 명칭(name) "NOT NULL"
        문자열 레벨(level) "NOT NULL"
        논리값 유효여부(is_active) "NOT NULL"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }
    AdministrativeRegion["행정동 (AdministrativeRegion)"] {
        정수 ID(id) PK
        문자열 코드(code) "NOT NULL, UK"
        문자열 명칭(name) "NOT NULL"
        문자열 레벨(level) "NOT NULL"
        논리값 유효여부(is_active) "NOT NULL"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }
    LegalRegionEnglishInfo["법정동 영문명 (LegalRegionEnglishInfo)"] {
        정수 법정동(legal_region_id) PK,FK "OneToOne"
        문자열 영문시도명(english_sido_name) "NOT NULL"
        문자열 영문시군구명(english_sigungu_name) "NOT NULL"
        문자열 영문법정읍면동명(english_emd_name) "NOT NULL"
        문자열 영문법정리명(english_ri_name) "NOT NULL"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }

    LegalRegion ||--o{ LegalRegion : "상위 법정동을 갖는다 (1:N, self, FK nullable)"
    AdministrativeRegion ||--o{ AdministrativeRegion : "상위 행정동을 갖는다 (1:N, self, FK nullable)"
    LegalRegion }o--o{ AdministrativeRegion : "대응한다 (N:M)"
    LegalRegion ||--|| LegalRegionEnglishInfo : "영문명을 갖는다 (1:1)"
```

> N:M 단순화 각주: `LegalRegion}o--o{AdministrativeRegion`은 물리적으로 `address_regionmapping` 조인 테이블로 구현되어 있다(두 FK 컬럼의 조합에 `UniqueConstraint`). 순수 조인 테이블과 달리 이 테이블은 자기 자신의 속성(`is_active`, `created_at`)도 갖고 있다 — 단순화된 이 다이어그램에는 드러나지 않으므로, 매핑 자체의 유효 여부가 필요하면 [물리 모델](03-physical-erd.md) 모듈 A를 참고해야 한다.

> `LegalRegionEnglishInfo`(2026-07-30 추가)는 `AddressAdditionalInfo`와 같은 이유로 별도 surrogate id 없이 `LegalRegion`의 PK를 그대로 공유하는 `OneToOneField(primary_key=True)`다 — 개념적으로는 "법정동" 개념에 병합된다([개념 모델](01-conceptual-erd.md) 참고). 설계 근거: [english-name-design-proposal.md](../english-name-design-proposal.md).

**논리 엔티티 → 물리 테이블 대응**

| 논리 엔티티 | 물리 테이블 |
|---|---|
| LegalRegion | `address_legalregion` |
| AdministrativeRegion | `address_administrativeregion` |
| (N:M) LegalRegion↔AdministrativeRegion | `address_regionmapping` |
| LegalRegionEnglishInfo | `address_legalregionenglishinfo` |

---

## 모듈 B. 도로명

```mermaid
erDiagram
    RoadName["도로명 (RoadName)"] {
        정수 ID(id) PK
        문자열 도로명코드(code) "NOT NULL, UK"
        문자열 도로명(name) "NOT NULL"
        문자열 시도명(sido_name) "NOT NULL"
        문자열 시군구명(sigungu_name) "NOT NULL"
        논리값 사용여부(is_active) "NOT NULL"
        문자열 부여사유(grant_reason) "NOT NULL"
        일자 효력발생일(effective_date) "NULL 허용"
        일자 말소일자(abolished_date) "NULL 허용"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }
    RoadSegment["도로명 구간 (RoadSegment)"] {
        정수 ID(id) PK
        정수 도로명(road_name_id) FK "NOT NULL"
        문자열 읍면동일련번호(segment_no) "NOT NULL, UK(복합)"
        정수 읍면동구분(emd_division) "NOT NULL"
        문자열 읍면동코드(emd_code) "NOT NULL — 참고용, FK 아님(소프트 링크)"
        문자열 읍면동명(emd_name) "NOT NULL"
        문자열 도로구간시작지점기초번호(road_range_start) "NOT NULL"
        문자열 도로구간끝지점기초번호(road_range_end) "NOT NULL"
        문자열 변경이력사유(change_history_reason) "NOT NULL"
        문자열 변경이력정보(change_history_info) "NOT NULL — 미확인 후보(자기참조 이력 포인터 가능성, 실데이터 검증 전)"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }
    RoadNameEnglishInfo["도로명 영문명 (RoadNameEnglishInfo)"] {
        정수 도로명(road_name_id) PK,FK "OneToOne"
        문자열 영문도로명(english_name) "NOT NULL"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }

    RoadName ||--o{ RoadSegment : "구간을 갖는다 (1:N)"
    RoadName ||--|| RoadNameEnglishInfo : "영문명을 갖는다 (1:1)"
```

> `RoadNameEnglishInfo`(2026-07-30 추가)도 `LegalRegionEnglishInfo`와 같은 1:1 PK 공유 패턴이다 — 개념적으로 "도로명" 개념에 병합된다([개념 모델](01-conceptual-erd.md) 참고).

**논리 엔티티 → 물리 테이블 대응**

| 논리 엔티티 | 물리 테이블 |
|---|---|
| RoadName | `address_roadname` |
| RoadSegment | `address_roadsegment` |
| RoadNameEnglishInfo | `address_roadnameenglishinfo` |

---

## 모듈 C. 주소

```mermaid
erDiagram
    Address["주소 (Address)"] {
        정수 ID(id) PK
        정수 도로명구간(road_segment_id) FK "NOT NULL"
        문자열 관리번호(management_no) "NOT NULL, UK"
        정수 지하여부(is_underground) "NOT NULL"
        문자열 건물본번(building_main_no) "NOT NULL"
        문자열 건물부번(building_sub_no) "NOT NULL"
        문자열 기초구역번호(basic_area_no) "NOT NULL"
        문자열 변경사유코드(change_reason_code) "NOT NULL"
        논리값 유효여부(is_active) "NOT NULL"
        일자 고시일자(notice_date) "NULL 허용"
        문자열 변경전도로명주소(previous_road_address) "NOT NULL — 미확인 후보(자기참조 이력 포인터 가능성, 실데이터 검증 전)"
        논리값 상세주소부여여부(has_detail_address) "NOT NULL"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }
    AddressJibun["지번 (AddressJibun)"] {
        정수 ID(id) PK
        정수 도로명주소(address_id) FK "NOT NULL"
        정수 법정동(legal_region_id) FK "NOT NULL"
        문자열 일련번호(sequence_no) "NOT NULL, UK(복합)"
        논리값 산여부(is_mountain) "NOT NULL"
        문자열 지번본번(jibun_main_no) "NOT NULL"
        문자열 지번부번(jibun_sub_no) "NOT NULL"
        논리값 대표여부(is_representative) "NOT NULL — 대표지번은 주소당 최대 1건(업무 규칙, UK 부분)"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }
    AddressAdditionalInfo["주소 부가정보 (AddressAdditionalInfo)"] {
        정수 도로명주소(address_id) PK,FK "OneToOne"
        문자열 행정동코드(administrative_region_code) "NOT NULL — 참고용, FK 아님(소프트 링크)"
        문자열 행정동명(administrative_region_name) "NOT NULL — 참고용, FK 아님(소프트 링크)"
        문자열 우편번호(postal_code) "NOT NULL"
        문자열 우편번호일련번호(postal_serial_no) "NULL 허용"
        문자열 다량배달처명(mass_delivery_place_name) "NULL 허용"
        문자열 건축물대장건물명(building_register_name) "NOT NULL"
        문자열 시군구용건물명(sigungu_building_name) "NOT NULL"
        논리값 공동주택여부(is_apartment_complex) "NOT NULL"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }

    RoadSegment ||--o{ Address : "위치를 지정한다 (1:N)"
    Address ||--o{ AddressJibun : "지번을 갖는다 (1:N)"
    LegalRegion ||--o{ AddressJibun : "법정동을 지정한다 (1:N)"
    Address ||--|| AddressAdditionalInfo : "부가정보를 갖는다 (1:1)"
```

> `AddressAdditionalInfo`의 PK는 `Address`의 PK를 그대로 공유하는 `OneToOneField`다(별도 surrogate id 없음) — 다른 엔티티들의 "항상 surrogate PK" 관례와 다른 이유는 [개념 모델](01-conceptual-erd.md)의 "주소" 개념 합치기 각주 참고.

**논리 엔티티 → 물리 테이블 대응**

| 논리 엔티티 | 물리 테이블 |
|---|---|
| Address | `address_address` |
| AddressJibun | `address_addressjibun` |
| AddressAdditionalInfo | `address_addressadditionalinfo` |

---

## 모듈 D. 건물

```mermaid
erDiagram
    Building["건물 (Building)"] {
        정수 ID(id) PK
        정수 법정동(legal_region_id) FK "NOT NULL"
        정수 도로명구간(road_segment_id) FK "NOT NULL — 소프트 링크 매칭 키 포함"
        문자열 건물관리번호(building_mgmt_no) "NOT NULL, UK"
        정수 지하여부(is_underground) "NOT NULL — 소프트 링크 매칭 키"
        문자열 건물본번(building_main_no) "NOT NULL — 소프트 링크 매칭 키"
        문자열 건물부번(building_sub_no) "NOT NULL — 소프트 링크 매칭 키"
        논리값 산여부(is_mountain) "NOT NULL"
        문자열 지번본번(jibun_main_no) "NOT NULL"
        문자열 지번부번(jibun_sub_no) "NOT NULL"
        문자열 건축물대장건물명(building_register_name) "NOT NULL"
        문자열 상세건물명(detail_building_name) "NOT NULL"
        문자열 시군구용건물명(sigungu_building_name) "NOT NULL"
        논리값 공동주택여부(is_apartment_complex) "NOT NULL"
        문자열 행정동코드(administrative_region_code) "NOT NULL — 참고용, FK 아님(소프트 링크)"
        문자열 행정동명(administrative_region_name) "NOT NULL — 참고용, FK 아님(소프트 링크)"
        문자열 우편번호(postal_code) "NOT NULL"
        문자열 우편일련번호(postal_serial_no) "NULL 허용"
        문자열 다량배달처명(mass_delivery_place_name) "NULL 허용"
        문자열 이동사유코드(change_reason_code) "NOT NULL"
        논리값 유효여부(is_active) "NOT NULL"
        일자 고시일자(notice_date) "NULL 허용"
        문자열 변동전도로명주소(previous_road_address) "NOT NULL — 미확인 후보(자기참조 이력 포인터 가능성, 실데이터 검증 전)"
        문자열 기초구역번호(basic_area_no) "NOT NULL"
        논리값 상세주소여부(has_detail_address) "NOT NULL"
        문자열 비고1(remark1) "NOT NULL"
        문자열 비고2(remark2) "NOT NULL"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }

    LegalRegion ||--o{ Building : "법정동을 지정한다 (1:N)"
    RoadSegment ||--o{ Building : "위치를 지정한다 (1:N)"
    Building |o..o{ Address : "같은 위치를 가리킬 수 있다 (소프트 링크, FK 아님 — road_segment+is_underground+building_main_no+building_sub_no 조합 일치)"
```

**논리 엔티티 → 물리 테이블 대응**

| 논리 엔티티 | 물리 테이블 |
|---|---|
| Building | `address_building` |

---

## 모듈 E. 상세주소

```mermaid
erDiagram
    DetailAddress["상세주소 (DetailAddress)"] {
        정수 ID(id) PK
        정수 건물(building_id) FK "NOT NULL"
        문자열 시군구코드(sigungu_code) "NOT NULL, UK(복합)"
        정수 동일련번호(dong_seq_no) "NOT NULL, UK(복합)"
        정수 층일련번호(floor_seq_no) "NOT NULL, UK(복합) — 없으면 0(업무 규칙)"
        정수 호일련번호(ho_seq_no) "NOT NULL, UK(복합) — 없으면 0(업무 규칙)"
        정수 호접미사일련번호(ho_suffix_seq_no) "NOT NULL, UK(복합) — 없으면 0(업무 규칙)"
        문자열 동명칭(dong_name) "NOT NULL"
        문자열 층명칭(floor_name) "NOT NULL"
        문자열 호명칭(ho_name) "NOT NULL"
        문자열 호접미사명칭(ho_suffix_name) "NOT NULL"
        정수 지하구분(is_underground_detail) "NOT NULL"
        문자열 도로명주소관리번호(road_address_mgmt_no) "NOT NULL — 참고용, FK 아님(소프트 링크)"
        문자열 이동사유코드(change_reason_code) "NOT NULL"
        일시 생성일시(created_at) "NOT NULL"
        일시 수정일시(updated_at) "NOT NULL"
    }

    Building ||--o{ DetailAddress : "상세주소를 갖는다 (1:N)"
```

**논리 엔티티 → 물리 테이블 대응**

| 논리 엔티티 | 물리 테이블 |
|---|---|
| DetailAddress | `address_detailaddress` |

---

## 모듈 간 소프트 링크 요약 (DB FK로 강제되지 않음)

논리 모델 다이어그램에는 각 모듈 안에서만 소프트 링크를 표시했다. 모듈을 가로지르는 소프트 링크(Building↔Address)를 포함한 전체 목록과 각 근거는 [물리 모델](03-physical-erd.md)의 "소프트 링크 전체 목록" 절에 모아 두었다 — 그 절은 **"확인된 소프트 링크"**(대상 테이블까지 확인됨)와 **"미확인 후보"**(대상 자체가 확정되지 않은 자기참조 이력 포인터 가능성, 실데이터 검증 전)를 별도 표로 구분해 두었다. 위 각 모듈 다이어그램에서 `change_history_info`/`previous_road_address` 두 컬럼에 붙인 "미확인 후보" 표시는 이 구분을 그대로 반영한 것이다.

---

## 전체 엔티티 목록 (12개, 모듈별)

물리 테이블 12개(2026-07-30 기준, 영문명 테이블 2개 포함) 중 조인 테이블 1개(`address_regionmapping`)가 N:M 관계로 흡수되어 별도 엔티티로 그리지 않았다. 따라서 12 - 1 = **11개 논리 엔티티**로 대응한다.

| 모듈 | 논리 엔티티 수 | 비고 |
|---|---|---|
| A. 행정구역 | 3 | `LegalRegionEnglishInfo` 포함. 조인 테이블 1개는 N:M 관계로 흡수(엔티티 수에서 제외) |
| B. 도로명 | 3 | `RoadNameEnglishInfo` 포함 |
| C. 주소 | 3 | |
| D. 건물 | 1 | |
| E. 상세주소 | 1 | |
| 합계 | **11** | |
