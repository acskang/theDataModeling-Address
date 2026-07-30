# 도메인사전 (Domain Dictionary)

속성의 데이터 타입을 표준화한다. [05. 속성(컬럼) 매핑표](05-column-mapping-table.md)의 12개 테이블 전체 컬럼을 실제 DB 스키마(`sqlite3 db.sqlite3 ".schema <table>"`, 2026-07-30 조회)로 다시 훑어 (타입, 길이, NULL 허용) 조합이 같은 것끼리 묶었다 — 총 26개 도메인.

## ⚠️ 이 문서는 SQLite 기준이다 — DBMS를 바꾸면 아래 값 자체가 달라진다

**이 프로젝트는 현재 SQLite(`sqlite3` 버전 3.50.2)로 개발 중이다.** 도메인사전의 "DB Type"/"길이" 열은 SQLite가 실제로 저장하는 방식을 반영한 것이지, 이 스키마를 PostgreSQL·MySQL·Oracle 등 다른 DBMS로 옮기면 **같은 Django 모델 코드가 전혀 다른 물리 타입을 만들어낸다** — 이유는 SQLite 고유의 두 가지 특성 때문이다.

### 1. SQLite는 선언한 타입을 강제하지 않는다("Type Affinity")

SQLite는 컬럼에 `varchar(10)`이라고 선언해도 실제로는 그 길이를 검사하지 않는다 — 직접 확인했다:

```
CREATE TABLE t (code varchar(10) NOT NULL)  -- 10자로 선언
INSERT INTO t (code) VALUES ('X'*50)         -- 50자를 그대로 삽입
→ 저장된 길이: 50   (에러도, 잘림도 없음)
```

PostgreSQL/MySQL/Oracle이었다면 이 INSERT는 **에러**(길이 초과)로 막혔을 것이다. 이 스키마의 `varchar(N)` 선언은 SQLite에서는 "의도"일 뿐 "강제"가 아니다 — Django ORM 레벨(`CharField(max_length=N)`의 폼/모델 유효성 검사)에서만 실제로 지켜진다는 뜻이다.

### 2. `bool`/`datetime`/`date`도 SQLite 내부적으로는 그 타입이 따로 없다

SQLite는 5가지 저장 클래스(NULL/INTEGER/REAL/TEXT/BLOB)만 있고, 컬럼에 적힌 `bool`/`datetime` 같은 타입명은 그중 하나로 매핑하는 힌트("타입 유사성")일 뿐이다. 직접 확인했다:

```
flag bool NOT NULL     ← Python True 저장 시 SQLite 내부 저장 클래스: integer (0/1)
ts   datetime NOT NULL ← Python datetime 저장 시 SQLite 내부 저장 클래스: text (ISO8601 문자열)
```

즉 `bool` 컬럼은 실제로는 정수로, `datetime` 컬럼은 실제로는 문자열로 저장된다 — PostgreSQL이었다면 각각 진짜 `BOOLEAN`/`TIMESTAMP` 타입으로 저장됐을 것이다. 정수 PK(`id`)도 마찬가지로 SQLite는 고정 8바이트가 아니라 값 크기에 따라 1~8바이트 가변 인코딩을 쓴다(Django `BigAutoField`가 "8바이트"를 의도했다는 것과는 별개).

## 도메인 목록 (SQLite 기준, 26개)

| 도메인 | DB Type(SQLite) | 길이 | NULL | 사용 예(테이블.컬럼) |
|---|---|---|---|---|
| ID | `integer` PRIMARY KEY AUTOINCREMENT | 8(Django `BigAutoField` 의도 기준 — SQLite 자체는 가변 길이) | N | `LegalRegion.id` 등 9개 테이블의 surrogate PK |
| FK_PK | `bigint` PRIMARY KEY | 8 | N | `AddressAdditionalInfo.address_id`(`OneToOneField(primary_key=True)`) 등 3개 |
| FK | `bigint` | 8 | N | `RegionMapping.legal_region_id` 등 9개 |
| FK_NULL | `bigint` | 8 | Y | `LegalRegion.parent_id`, `AdministrativeRegion.parent_id`(자기참조) |
| CHAR1 | `varchar` | 1 | N | `RoadSegment.change_history_reason` |
| CHAR2 | `varchar` | 2 | N | `RoadSegment.segment_no`, `Address`/`Building`/`DetailAddress.change_reason_code` |
| CHAR3 | `varchar` | 3 | N | `AddressJibun.sequence_no`, `RoadSegment.emd_code` |
| CHAR3_N | `varchar` | 3 | Y | `AddressAdditionalInfo`/`Building.postal_serial_no` |
| CHAR4 | `varchar` | 4 | N | `AddressJibun`/`Building`의 `jibun_main_no`·`jibun_sub_no` |
| CHAR5 | `varchar` | 5 | N | `Address`/`Building`의 `building_main_no`·`building_sub_no`·`basic_area_no`, `postal_code`, `DetailAddress.sigungu_code` |
| CHAR10 | `varchar` | 10 | N | `LegalRegion`/`AdministrativeRegion`의 `code`·`level`, `administrative_region_code`, `RoadSegment`의 `road_range_start`·`road_range_end`, `DetailAddress.ho_suffix_name` |
| CHAR12 | `varchar` | 12 | N | `RoadName.code`(UNIQUE) |
| CHAR14 | `varchar` | 14 | N | `RoadSegment.change_history_info` |
| CHAR15 | `varchar` | 15 | N | `Building.remark1`·`remark2` |
| CHAR20 | `varchar` | 20 | N | `administrative_region_name`(`AddressAdditionalInfo`/`Building`) |
| CHAR25 | `varchar` | 25 | N | `Address.management_no`(UNIQUE)·`previous_road_address`, `Building.building_mgmt_no`(UNIQUE)·`previous_road_address` |
| CHAR26 | `varchar` | 26 | N | `DetailAddress.road_address_mgmt_no` |
| CHAR40 | `varchar` | 40 | N | `RoadName`의 `sido_name`·`sigungu_name`, `RoadSegment.emd_name`, `LegalRegionEnglishInfo`의 영문명 4개, `building_register_name`·`sigungu_building_name`(`AddressAdditionalInfo`/`Building`) |
| CHAR40_N | `varchar` | 40 | Y | `mass_delivery_place_name`(`AddressAdditionalInfo`/`Building`) |
| CHAR50 | `varchar` | 50 | N | `DetailAddress`의 `dong_name`·`floor_name`·`ho_name` |
| CHAR80 | `varchar` | 80 | N | `RoadName.name`, `RoadNameEnglishInfo.english_name` |
| CHAR100 | `varchar` | 100 | N | `LegalRegion`/`AdministrativeRegion.name`, `Building.detail_building_name` |
| BOOL | `bool`(SQLite 내부 저장은 `integer` 0/1) | 1 | N | `is_active`/`is_mountain`/`is_representative`/`is_apartment_complex`/`has_detail_address` 등 12개 테이블에 걸쳐 다수 |
| CODE_INT | `integer` | - | N | `Address`/`Building.is_underground`, `RoadSegment.emd_division`, `DetailAddress.is_underground_detail`(Django `IntegerField`/`IntegerChoices`) |
| SEQ_INT | `integer unsigned` CHECK(>=0) | - | N | `DetailAddress`의 `dong_seq_no`·`floor_seq_no`·`ho_seq_no`·`ho_suffix_seq_no`(Django `PositiveIntegerField`) |
| DATE | `date`(SQLite 내부 저장은 `text` ISO8601) | - | Y | `RoadName.effective_date`·`abolished_date`, `Address`/`Building.notice_date` |
| DATETIME | `datetime`(SQLite 내부 저장은 `text` ISO8601) | - | N | `created_at`/`updated_at` — 거의 모든 테이블(`RegionMapping`만 `updated_at` 없음) |
| TEXT | `text` | 무제한 | N | `RoadSegment.grant_reason` |

## DBMS를 바꾸면 실제로 어떻게 달라지는가 — 대표 도메인 4개 비교

Django가 각 백엔드(`django.db.backends.*`)마다 공식적으로 지원·문서화한 타입 매핑을 기준으로 정리했다(추측이 아니라 Django ORM의 공식 동작) — 이 프로젝트를 SQLite에서 다른 DBMS로 옮기면 아래처럼 바뀐다:

| 도메인 | SQLite(현재) | PostgreSQL | MySQL | Oracle |
|---|---|---|---|---|
| ID | `integer`(가변 길이, 길이 미강제) | `bigint` + `IDENTITY`/시퀀스 | `bigint AUTO_INCREMENT` | `NUMBER(19)` + 시퀀스 |
| BOOL | `bool`(실제 저장은 정수 0/1) | `boolean`(진짜 불리언 타입) | `bool`(`tinyint(1)`의 별칭) | `NUMBER(1)` |
| DATETIME | `datetime`(실제 저장은 텍스트) | `timestamp with time zone` | `datetime(6)` | `TIMESTAMP` |
| CHAR10(예: `varchar(10)`) | `varchar`(길이 **미강제**) | `varchar(10)`(길이 **강제** — 넘으면 에러) | `varchar(10)`(길이 **강제**) | `VARCHAR2(10)`(길이 **강제**, 바이트/문자 단위는 DB 설정에 따름) |

**가장 실무적으로 중요한 행은 CHAR류(가변 길이 문자열) 전체다**: 지금 SQLite에서는 `varchar(N)` 선언을 넘는 값이 들어가도 조용히 저장되지만, PostgreSQL/MySQL/Oracle로 옮기는 순간 그런 초과 데이터가 있으면 **마이그레이션 자체가 실패**한다 — 이 프로젝트가 나중에 다른 DBMS로 옮길 계획이 생기면, 이관 전에 실제 저장된 값들이 선언된 길이를 넘는 행이 있는지 먼저 검사해야 한다(현재는 SQLite라 그런 초과가 있어도 겉으로 드러나지 않는다 — 이 문서가 던지는 실질적인 경고).

## 구현 완료 (2026-07-30)

12개 테이블의 실제 `.schema` 출력을 전수 스캔해 만들었다(추정 없음). 매뉴얼(`/manual/`)에서 [09. 네이밍 스탠다드](09-naming-standards.md) 바로 다음 항목으로 노출된다.
