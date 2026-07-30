# theDataModeling-Address 전체 DB 물리적 ERD (Physical ERD)

> 조사 기준일: 2026-07-28 (영문명 테이블 2개 반영: 2026-07-30)
> 근거: 로컬 DB `db.sqlite3`에 `sqlite3 db.sqlite3 ".schema <table>"`로 실제 테이블 12개 전체의 DDL(컬럼/타입/제약/인덱스)을 직접 확인하고, `address/models.py`(마이그레이션 `0001`~`0008` 전체 반영 상태) 및 각 컬럼의 Django 필드 정의(verbose_name, help_text)를 대조해서 작성했다. 이 문서 작성 자체는 문서화 작업이며 `models.py`는 수정하지 않았다.
> 대상 독자: DBA / 구현 개발자
> 표현 범위: 실제 테이블명(snake_case, Django 기본 `<app_label>_<model명 소문자>` 규칙), 컬럼명, 정확한 타입과 길이, NOT NULL, UNIQUE, PK/FK, 제약명, 인덱스명과 대상 컬럼, `on_delete` 정책까지 기술한다.
> **SQLite 관련 주의(이 프로젝트 고유)**: theAddress(PostgreSQL)의 물리 ERD는 `pg_dump`가 만든 실제 `ON DELETE` 절을 그대로 옮길 수 있었지만, 이 프로젝트는 SQLite를 쓰고 Django의 SQLite 백엔드는 `on_delete` 정책(CASCADE/PROTECT 등)을 **DB DDL의 `ON DELETE` 절이 아니라 Django ORM(애플리케이션 레벨)에서 강제한다** — 실제로 `.schema` 출력에는 `ON DELETE` 절이 전혀 없고 `REFERENCES ... DEFERRABLE INITIALLY DEFERRED`만 있다. 아래 각 FK에 표기한 `on_delete`는 DB 제약이 아니라 **Django 애플리케이션 레벨 정책**이라는 점을 표기 자체로 구분한다(`(App)` 접미사).
> 표기 규칙: Mermaid `erDiagram`은 속성 타입 토큰에 괄호를 허용하지 않으므로 `varchar(25)`는 `varchar_25`(밑줄+길이)로 표기한다(값은 그대로, 표기 방식만 변경 — theAddress 물리 ERD와 동일 규칙). surrogate PK(`id`)는 Django에서 `BigAutoField`로 선언되어 있으나 SQLite DDL상으로는 `integer PRIMARY KEY AUTOINCREMENT`(SQLite의 rowid 별칭)로 저장된다 — 이 문서에서는 Django 필드 정의를 따라 `bigint`로 표기한다.
> 대응 관계: 각 모듈 다이어그램 아래 "물리 테이블 → 논리 엔티티" 대응표. 논리 모델은 [02-logical-erd.md](02-logical-erd.md), 개념 모델은 [01-conceptual-erd.md](01-conceptual-erd.md). 각 테이블의 설계 근거(왜 이렇게 만들었는지)는 `doc/data-model/*-design-proposal*.md`를 참고 — 이 문서는 "무엇이 있는지"만 다루고 "왜"는 각주로 인용만 한다.
> **표로 요약해 보려면**: [04. 엔티티 매핑표](04-entity-mapping-table.md), [05. 속성(컬럼) 매핑표](05-column-mapping-table.md)(이 문서와 같은 라이브 스키마 조회 결과를 테이블별 표로 재정리), [10. 도메인사전](10-domain-dictionary.md)(이 문서의 타입/길이를 도메인 단위로 표준화, SQLite 종속성 설명 포함) 참고.

---

## 모듈 구성

| 모듈 | 설명 | 테이블 수 |
|---|---|---|
| A | 행정구역 | 4 |
| B | 도로명 | 3 |
| C | 주소 | 3 |
| D | 건물 | 1 |
| E | 상세주소 | 1 |
| 합계 | | **12** |

Django 관리 테이블(`auth_*`, `django_*`) 6종은 이 프로젝트의 업무 도메인이 아니므로 이 ERD에서 제외한다 — 근거와 목록은 문서 맨 끝 "표현하지 않는 것" 참고.

---

## 모듈 A. 행정구역

```mermaid
erDiagram
    address_legalregion {
        bigint id PK "AUTOINCREMENT"
        varchar_10 code UK "not null"
        varchar_100 name "not null"
        varchar_10 level "not null"
        bool is_active "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
        bigint parent_id FK "nullable"
    }
    address_administrativeregion {
        bigint id PK "AUTOINCREMENT"
        varchar_10 code UK "not null"
        varchar_100 name "not null"
        varchar_10 level "not null"
        bool is_active "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
        bigint parent_id FK "nullable"
    }
    address_regionmapping {
        bigint id PK "AUTOINCREMENT"
        bool is_active "not null"
        datetime created_at "not null"
        bigint legal_region_id FK "not null"
        bigint administrative_region_id FK "not null"
    }
    address_legalregionenglishinfo {
        bigint legal_region_id PK,FK "OneToOne, not null"
        varchar_40 english_sido_name "not null"
        varchar_40 english_sigungu_name "not null"
        varchar_40 english_emd_name "not null"
        varchar_40 english_ri_name "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
    }

    address_legalregion ||--o{ address_legalregion : "parent_id, on_delete=PROTECT(App), self-FK"
    address_administrativeregion ||--o{ address_administrativeregion : "parent_id, on_delete=PROTECT(App), self-FK"
    address_legalregion ||--o{ address_regionmapping : "legal_region_id, on_delete=CASCADE(App)"
    address_administrativeregion ||--o{ address_regionmapping : "administrative_region_id, on_delete=CASCADE(App)"
    address_legalregion ||--|| address_legalregionenglishinfo : "legal_region_id(PK=FK), on_delete=CASCADE(App)"
```

**제약/인덱스 상세**

| 테이블 | 제약/인덱스명 | 대상 | 비고 |
|---|---|---|---|
| address_legalregion | (UNIQUE, 컬럼 자체) | `code` | `CharField(unique=True)` |
| address_legalregion | `address_leg_level_3c373a_idx` | `level` | 명시적 `Index` |
| address_legalregion | `address_legalregion_parent_id_4d6cb0a1` | `parent_id` | FK 자동 인덱스 |
| address_administrativeregion | (UNIQUE, 컬럼 자체) | `code` | `CharField(unique=True)` |
| address_administrativeregion | `address_adm_level_f4bd8a_idx` | `level` | 명시적 `Index` |
| address_administrativeregion | `address_administrativeregion_parent_id_8fba9bd3` | `parent_id` | FK 자동 인덱스 |
| address_regionmapping | `unique_legal_administrative_mapping` | (legal_region_id, administrative_region_id) | `UniqueConstraint` — N:M 매핑 중복 방지 |
| address_regionmapping | `address_regionmapping_legal_region_id_dced9486` / `..._administrative_region_id_610d7bf8` | 각 FK | FK 자동 인덱스 |
| address_legalregionenglishinfo | (PK 자체가 FK) | `legal_region_id` | `OneToOneField(primary_key=True)` — 별도 surrogate id 없음(`address_addressadditionalinfo`와 같은 패턴) |

**물리 테이블 → 논리 엔티티 대응** ([02-logical-erd.md](02-logical-erd.md))

| 물리 테이블 | 논리 엔티티 |
|---|---|
| `address_legalregion` | LegalRegion |
| `address_administrativeregion` | AdministrativeRegion |
| `address_regionmapping` | (LegalRegion↔AdministrativeRegion N:M — 논리 모델에서는 조인 없이 단순화) |
| `address_legalregionenglishinfo` | LegalRegionEnglishInfo |

설계 근거: [region-design-proposal.md](../region-design-proposal.md)(§"구현 완료"), 영문명은 [english-name-design-proposal.md](../english-name-design-proposal.md)

---

## 모듈 B. 도로명

```mermaid
erDiagram
    address_roadname {
        bigint id PK "AUTOINCREMENT"
        varchar_12 code UK "not null"
        varchar_80 name "not null"
        varchar_40 sido_name "not null"
        varchar_40 sigungu_name "not null"
        bool is_active "not null"
        text grant_reason "not null"
        date effective_date "nullable"
        date abolished_date "nullable"
        datetime created_at "not null"
        datetime updated_at "not null"
    }
    address_roadsegment {
        bigint id PK "AUTOINCREMENT"
        varchar_2 segment_no "not null"
        integer emd_division "not null"
        varchar_3 emd_code "not null, 소프트 링크"
        varchar_40 emd_name "not null"
        varchar_10 road_range_start "not null"
        varchar_10 road_range_end "not null"
        varchar_1 change_history_reason "not null"
        varchar_14 change_history_info "not null, 소프트 링크"
        datetime created_at "not null"
        datetime updated_at "not null"
        bigint road_name_id FK "not null"
    }
    address_roadnameenglishinfo {
        bigint road_name_id PK,FK "OneToOne, not null"
        varchar_80 english_name "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
    }

    address_roadname ||--o{ address_roadsegment : "road_name_id, on_delete=CASCADE(App)"
    address_roadname ||--|| address_roadnameenglishinfo : "road_name_id(PK=FK), on_delete=CASCADE(App)"
```

**제약/인덱스 상세**

| 테이블 | 제약/인덱스명 | 대상 | 비고 |
|---|---|---|---|
| address_roadname | (UNIQUE, 컬럼 자체) | `code` | |
| address_roadsegment | `unique_road_name_segment_no` | (road_name_id, segment_no) | `UniqueConstraint` |
| address_roadsegment | `address_roadsegment_road_name_id_b9ff45b5` | `road_name_id` | FK 자동 인덱스 |
| address_roadsegment | `address_roa_emd_cod_1a75ab_idx` | `emd_code` | 명시적 `Index`(소프트 링크 조회용) |
| address_roadnameenglishinfo | (PK 자체가 FK) | `road_name_id` | `OneToOneField(primary_key=True)` — 별도 surrogate id 없음 |

**소프트 링크(하드 FK 아님)** — 상세는 문서 맨 끝 "소프트 링크 전체 목록" 참고. **확인된 소프트 링크**와 **미확인 후보**는 신뢰도가 다르므로 구분해서 표기한다:
- (확인됨) `emd_code` → `address_legalregion` (참고용, 8자리/10자리 불일치로 FK 불가 — 대상 테이블과 불일치 이유까지 확인됨)
- (미확인 후보) `change_history_info` → 과거 RoadName+RoadSegment 조합을 가리키는 포인터일 **가능성**(대상 테이블/레코드 자체가 확정되지 않음, 실데이터 검증 전)

**물리 테이블 → 논리 엔티티 대응**

| 물리 테이블 | 논리 엔티티 |
|---|---|
| `address_roadname` | RoadName |
| `address_roadsegment` | RoadSegment |
| `address_roadnameenglishinfo` | RoadNameEnglishInfo |

설계 근거: [road-design-proposal.md](../road-design-proposal.md)(§"구현 완료"), 영문명은 [english-name-design-proposal.md](../english-name-design-proposal.md)

---

## 모듈 C. 주소

```mermaid
erDiagram
    address_address {
        bigint id PK "AUTOINCREMENT"
        varchar_25 management_no UK "not null"
        integer is_underground "not null"
        varchar_5 building_main_no "not null"
        varchar_5 building_sub_no "not null"
        varchar_5 basic_area_no "not null"
        varchar_2 change_reason_code "not null"
        bool is_active "not null"
        date notice_date "nullable"
        varchar_25 previous_road_address "not null, 소프트 링크"
        bool has_detail_address "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
        bigint road_segment_id FK "not null"
    }
    address_addressjibun {
        bigint id PK "AUTOINCREMENT"
        varchar_3 sequence_no "not null"
        bool is_mountain "not null"
        varchar_4 jibun_main_no "not null"
        varchar_4 jibun_sub_no "not null"
        bool is_representative "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
        bigint address_id FK "not null"
        bigint legal_region_id FK "not null"
    }
    address_addressadditionalinfo {
        bigint address_id PK,FK "OneToOne, not null"
        varchar_10 administrative_region_code "not null, 소프트 링크"
        varchar_20 administrative_region_name "not null, 소프트 링크"
        varchar_5 postal_code "not null"
        varchar_3 postal_serial_no "nullable"
        varchar_40 mass_delivery_place_name "nullable"
        varchar_40 building_register_name "not null"
        varchar_40 sigungu_building_name "not null"
        bool is_apartment_complex "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
    }

    address_roadsegment ||--o{ address_address : "road_segment_id, on_delete=PROTECT(App)"
    address_address ||--o{ address_addressjibun : "address_id, on_delete=CASCADE(App)"
    address_legalregion ||--o{ address_addressjibun : "legal_region_id, on_delete=PROTECT(App)"
    address_address ||--|| address_addressadditionalinfo : "address_id(PK=FK), on_delete=CASCADE(App)"
```

**제약/인덱스 상세**

| 테이블 | 제약/인덱스명 | 대상 | 비고 |
|---|---|---|---|
| address_address | (UNIQUE, 컬럼 자체) | `management_no` | |
| address_address | `address_add_is_acti_457fba_idx` | `is_active` | 명시적 `Index` |
| address_address | `address_address_road_segment_id_f91d11e4` | `road_segment_id` | FK 자동 인덱스 |
| address_addressjibun | `unique_address_jibun_sequence_no` | (address_id, sequence_no) | `UniqueConstraint` |
| address_addressjibun | `unique_representative_jibun_per_address` | `address_id` **WHERE is_representative** | **부분 유니크 인덱스**(SQLite `CREATE UNIQUE INDEX ... WHERE`) — 주소당 대표지번 최대 1건 |
| address_addressjibun | `address_addressjibun_address_id_1db84de3` / `..._legal_region_id_023165ec` | 각 FK | FK 자동 인덱스 |
| address_addressadditionalinfo | (PK 자체가 FK) | `address_id` | `OneToOneField(primary_key=True)` — 별도 surrogate id 없음 |

**소프트 링크(하드 FK 아님)** — 확인됨/미확인 후보 구분:
- (확인됨) `address_addressadditionalinfo.administrative_region_code`/`administrative_region_name` → `address_administrativeregion` (참고용, FK 없음 — 대상 테이블은 확인됨)
- (미확인 후보) `address_address.previous_road_address` → 이전 `Address` 레코드의 관리번호를 가리키는 포인터일 **가능성**(대상 레코드 자체가 확정되지 않음, 실데이터 검증 전)

**물리 테이블 → 논리 엔티티 대응**

| 물리 테이블 | 논리 엔티티 |
|---|---|
| `address_address` | Address |
| `address_addressjibun` | AddressJibun |
| `address_addressadditionalinfo` | AddressAdditionalInfo |

설계 근거: [address-design-proposal-v2.md](../address-design-proposal-v2.md)(§"구현 완료"). `address-design-proposal.md`(v1)는 폐기됨.

---

## 모듈 D. 건물

```mermaid
erDiagram
    address_building {
        bigint id PK "AUTOINCREMENT"
        varchar_25 building_mgmt_no UK "not null"
        integer is_underground "not null, 소프트 링크 키"
        varchar_5 building_main_no "not null, 소프트 링크 키"
        varchar_5 building_sub_no "not null, 소프트 링크 키"
        bool is_mountain "not null"
        varchar_4 jibun_main_no "not null"
        varchar_4 jibun_sub_no "not null"
        varchar_40 building_register_name "not null"
        varchar_100 detail_building_name "not null"
        varchar_40 sigungu_building_name "not null"
        bool is_apartment_complex "not null"
        varchar_10 administrative_region_code "not null, 소프트 링크"
        varchar_20 administrative_region_name "not null, 소프트 링크"
        varchar_5 postal_code "not null"
        varchar_3 postal_serial_no "nullable"
        varchar_40 mass_delivery_place_name "nullable"
        varchar_2 change_reason_code "not null"
        bool is_active "not null"
        date notice_date "nullable"
        varchar_25 previous_road_address "not null, 소프트 링크"
        varchar_5 basic_area_no "not null"
        bool has_detail_address "not null"
        varchar_15 remark1 "not null"
        varchar_15 remark2 "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
        bigint legal_region_id FK "not null"
        bigint road_segment_id FK "not null, 소프트 링크 키"
    }

    address_legalregion ||--o{ address_building : "legal_region_id, on_delete=PROTECT(App)"
    address_roadsegment ||--o{ address_building : "road_segment_id, on_delete=PROTECT(App)"
```

`address_building`과 `address_address`는 **DB FK로 연결되어 있지 않다** — Mermaid 다이어그램에도 관계선을 긋지 않는다(점선으로도 표시하지 않는 이유: 대상이 특정 컬럼 하나가 아니라 4개 컬럼 조합이라 erDiagram의 1:1 관계선 문법으로는 정확히 표현되지 않는다). 대신 아래처럼 별도로 명시한다.

**소프트 링크(하드 FK 아님)** — 확인됨/미확인 후보 구분:
- (확인됨) `address_building` ↔ `address_address`: `road_segment_id` + `is_underground` + `building_main_no` + `building_sub_no` **4개 컬럼 조합 일치**로만 연결(애플리케이션 코드 `Building.matching_addresses()`가 구현). DB 레벨 FK/제약 전혀 없음. `building_address_softlink_idx`(복합 인덱스, 아래 참고)가 이 조회를 위해 존재하지만 무결성을 강제하지는 않는다. 대상 테이블·매칭 컬럼 조합은 확인됨(매칭 결과가 항상 유일한지만 추후검증).
- (확인됨) `administrative_region_code`/`administrative_region_name` → `address_administrativeregion` (참고용, FK 없음 — 대상 테이블은 확인됨)
- (미확인 후보) `previous_road_address` → 이전 도로명주소를 가리키는 포인터일 **가능성**(대상 자체가 확정되지 않음 — `address_address`의 관리번호인지 자기 자신의 이전 레코드인지조차 불명확, 실데이터 검증 전)

**제약/인덱스 상세**

| 테이블 | 제약/인덱스명 | 대상 | 비고 |
|---|---|---|---|
| address_building | (UNIQUE, 컬럼 자체) | `building_mgmt_no` | |
| address_building | `address_bui_is_acti_d91db8_idx` | `is_active` | 명시적 `Index` |
| address_building | `building_address_softlink_idx` | (road_segment_id, is_underground, building_main_no, building_sub_no) | 명시적 복합 `Index` — `matching_addresses()` 조회 성능용(무결성 제약 아님) |
| address_building | `address_building_legal_region_id_c3d18f75` / `..._road_segment_id_1dd44647` | 각 FK | FK 자동 인덱스 |

**물리 테이블 → 논리 엔티티 대응**

| 물리 테이블 | 논리 엔티티 |
|---|---|
| `address_building` | Building |

설계 근거: [building-design-proposal.md](../building-design-proposal.md)(§"구현 완료")

---

## 모듈 E. 상세주소

```mermaid
erDiagram
    address_detailaddress {
        bigint id PK "AUTOINCREMENT"
        varchar_5 sigungu_code "not null, 복합UK"
        integer_unsigned dong_seq_no "not null, 복합UK, CHECK >= 0"
        integer_unsigned floor_seq_no "not null, 복합UK, default 0, CHECK >= 0"
        integer_unsigned ho_seq_no "not null, 복합UK, default 0, CHECK >= 0"
        integer_unsigned ho_suffix_seq_no "not null, 복합UK, default 0, CHECK >= 0"
        varchar_50 dong_name "not null"
        varchar_50 floor_name "not null"
        varchar_50 ho_name "not null"
        varchar_10 ho_suffix_name "not null"
        integer is_underground_detail "not null"
        varchar_26 road_address_mgmt_no "not null, 소프트 링크"
        varchar_2 change_reason_code "not null"
        datetime created_at "not null"
        datetime updated_at "not null"
        bigint building_id FK "not null"
    }

    address_building ||--o{ address_detailaddress : "building_id, on_delete=PROTECT(App)"
```

**소프트 링크(하드 FK 아님)**:
- (확인됨) `road_address_mgmt_no` → "도로명주소 한글"(폐기된 원천) 기준 26자리 관리번호. `address_address.management_no`(25자리, "주소DB" 기준)와 자릿수가 달라 호환되지 않아 이 프로젝트 내에서는 조인 키로 쓰지 않는 참고용 원본 보존 컬럼 — 대상 원천/불일치 이유까지 확인됨.

**제약/인덱스 상세**

| 테이블 | 제약/인덱스명 | 대상 | 비고 |
|---|---|---|---|
| address_detailaddress | `unique_detail_address_natural_key` | (sigungu_code, dong_seq_no, floor_seq_no, ho_seq_no, ho_suffix_seq_no) | `UniqueConstraint` — 원본 PK1~5 그대로 반영, `floor_seq_no`/`ho_seq_no`/`ho_suffix_seq_no`는 `default=0`(NULL 아님)이라 이 제약이 실제로 유효하게 동작함(SQL `NULL != NULL` 문제 회피) |
| address_detailaddress | `address_detailaddress_building_id_2ed5917a` | `building_id` | FK 자동 인덱스 |
| address_detailaddress | (컬럼 자체 CHECK) | `dong_seq_no`/`floor_seq_no`/`ho_seq_no`/`ho_suffix_seq_no` | `PositiveIntegerField` → SQLite `CHECK (... >= 0)` |

**물리 테이블 → 논리 엔티티 대응**

| 물리 테이블 | 논리 엔티티 |
|---|---|
| `address_detailaddress` | DetailAddress |

설계 근거: [detail-address-design-proposal.md](../detail-address-design-proposal.md)(§"구현 완료")

---

## 소프트 링크 전체 목록 (모듈 횡단 정리)

DB FK가 없이 값 일치 또는 원본 보존만으로 연결되는 관계 전체를 한곳에 모았다(각 모듈 절에도 개별적으로 표기되어 있음). **아래 두 표는 신뢰도가 다르므로 분리했다** — "확인된 소프트 링크"는 대상 테이블/컬럼 조합까지 확인되었지만 FK를 걸지 않기로 판단한 경우이고, "미확인 후보"는 대상 테이블·레코드 자체가 아직 확정되지 않은 "가능성" 수준의 관찰이다. 둘을 같은 신뢰도로 표시하면 안 된다(2026-07-28 재분류).

### 확인된 소프트 링크 (5개)

대상 테이블과 FK를 걸지 않은 이유가 모두 확인된 경우.

| # | 출발 컬럼 | 대상 | 근거 문서 | 비고 |
|---|---|---|---|---|
| 1 | `address_roadsegment.emd_code` | `address_legalregion` | [road-design-proposal.md](../road-design-proposal.md) §2 | 시군구코드(5)+읍면동코드(3)=8자리가 `LegalRegion.code`(10자리)에서 리(2자리)가 빠져 유일 매칭 불가 |
| 2 | `address_addressadditionalinfo.administrative_region_code`/`_name` | `address_administrativeregion` | [address-design-proposal-v2.md](../address-design-proposal-v2.md) §4 | 원본이 "참고용"이라 명시, 자릿수 체계 불명확(FK를 걸지 않은 이유는 확인됨) |
| 3 | `address_building.administrative_region_code`/`_name` | `address_administrativeregion` | [building-design-proposal.md](../building-design-proposal.md) §5 | 위와 동일 근거 |
| 4 | `address_building` ↔ `address_address` | (4컬럼 조합: road_segment_id+is_underground+building_main_no+building_sub_no) | [building-design-proposal.md](../building-design-proposal.md) §2 | `Building.matching_addresses()`로 조회. 대상 테이블·매칭 컬럼 조합은 확인됨(매칭이 항상 존재·유일한지만 실데이터 미검증) |
| 5 | `address_detailaddress.road_address_mgmt_no` | ("도로명주소 한글" 기준 관리번호, 폐기된 원천) | [detail-address-design-proposal.md](../detail-address-design-proposal.md) §3 | `Address.management_no`(주소DB 기준 25자리)와 자릿수 불일치로 비호환 — 대상 원천/불일치 이유까지 확인됨 |

### 미확인 후보 — 자기참조 이력 포인터, 실데이터 검증 전 (3개)

**대상 테이블/레코드가 무엇인지조차 확정되지 않은 "가능성" 수준의 관찰**이다. 위 5개와 달리 "이 컬럼이 어떤 테이블을 가리키는지"가 아니라 "이 컬럼이 애초에 다른 레코드를 가리키는 포인터가 맞는지" 자체가 TODO다. 공통점: 셋 다 자기 자신과 같은 종류(도로명/도로명주소)의 **과거 레코드**를 가리키는 이력성 포인터일 것이라는 추정이며, 컬럼 길이가 관련 관리번호 길이와 우연히 같다는 정황 증거만 있다.

| # | 출발 컬럼 | 추정 대상 | 근거 문서 | 비고 |
|---|---|---|---|---|
| 1 | `address_roadsegment.change_history_info` | (과거 RoadName+RoadSegment 조합, 미확정) | [road-design-proposal.md](../road-design-proposal.md) §3 | 도로명코드(12)+읍면동일련번호(2) 형식과 길이가 같은 14자리 값이라는 정황뿐 — 실제로 포인터인지, 포인터라면 정확히 무엇을 가리키는지 미확인 |
| 2 | `address_address.previous_road_address` | (이전 Address 레코드, 미확정) | [address-design-proposal-v2.md](../address-design-proposal-v2.md) §6 | 관리번호(25자)와 길이가 같다는 정황뿐 — 실제 포인터 여부 미확인 |
| 3 | `address_building.previous_road_address` | (이전 도로명주소, 대상 완전히 미확정) | [building-design-proposal.md](../building-design-proposal.md) §6 | Address의 것과 같은 패턴이나, 가리키는 대상이 `address_address`의 관리번호인지 `address_building` 자기 자신의 이전 레코드인지조차 불명확 — 미확정 정도가 3개 중 가장 크다 |

**TODO(실데이터 확보 후 검증 필요)**: 위 3건 모두 실제 원천 데이터를 확보해 값을 직접 대조하기 전까지는 "확인된 소프트 링크" 표로 승격하지 않는다. 검증 결과 포인터가 아닌 것으로 밝혀지면(단순 텍스트 이력 등) 이 표에서 제거하고 일반 raw 보존 컬럼으로만 문서화한다.

이 3개는 각 설계안 문서에는 이미 "포인터일 가능성" 메모로 존재했지만, 이번 ERD 작성 과정에서 `models.py`를 다시 전수 확인하며 "소프트 링크 후보 목록"으로 명시적으로 정리한 것은 이번이 처음이다.

---

## 표현하지 않는 것

Django가 자체적으로 관리하는 인프라 테이블은 이 프로젝트가 설계한 업무 도메인이 아니므로 제외한다:

| 테이블 | 출처 |
|---|---|
| `auth_group`, `auth_group_permissions`, `auth_permission`, `auth_user`, `auth_user_groups`, `auth_user_user_permissions` | `django.contrib.auth` |
| `django_admin_log` | `django.contrib.admin` |
| `django_content_type` | `django.contrib.contenttypes` |
| `django_migrations` | Django 마이그레이션 프레임워크 자체 메타데이터 |
| `django_session` | `django.contrib.sessions` |

이 프로젝트는 아직 인증/권한 기능을 설계하지 않았으므로(`address` 앱에는 사용자 관련 FK가 전혀 없다), 위 6개 테이블은 Django 프로젝트 골격이 기본으로 갖고 있는 것일 뿐 `address` 앱의 업무 도메인과 현재 아무 관계가 없다.

---

## 전체 테이블 목록 (12개, 모듈별)

| # | 테이블명 | 모듈 |
|---|---|---|
| 1 | address_legalregion | A |
| 2 | address_administrativeregion | A |
| 3 | address_regionmapping | A |
| 4 | address_legalregionenglishinfo | A |
| 5 | address_roadname | B |
| 6 | address_roadsegment | B |
| 7 | address_roadnameenglishinfo | B |
| 8 | address_address | C |
| 9 | address_addressjibun | C |
| 10 | address_addressadditionalinfo | C |
| 11 | address_building | D |
| 12 | address_detailaddress | E |

이 표를 포함해 전체 12개 테이블을 "구분(모듈)/논리 모델(한글+영문명)/물리 모델(영문 테이블명)" 한 줄 요약으로 다시 정리한 것이 [04. 엔티티 매핑표](04-entity-mapping-table.md)다.
