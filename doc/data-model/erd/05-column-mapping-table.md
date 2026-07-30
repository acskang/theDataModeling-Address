# 전체 테이블 속성(컬럼) 논리/물리 모델 매핑표

> 대상: [04. 엔티티 매핑표](04-entity-mapping-table.md)의 12개 테이블 각각의 전체 속성(컬럼).
> 근거: 실제 실행 중인 앱에서 `model._meta.fields`/`verbose_name`/`constraints`를 직접 조회(`apps.get_app_config('address').get_models()`), 2026-07-30 기준 — 문서를 옮겨 적지 않고 라이브 코드에서 그대로 뽑았다. 한글명은 각 필드의 Django `verbose_name`을 그대로 썼다(이 프로젝트의 모든 필드가 이미 한글 `verbose_name`을 갖고 있음을 확인).
> 표기 규칙: **속성(컬럼)** 열은 그 컬럼의 제약 성격이다 — `PK`(기본키) / `FK`(외래키) / `UK`(단일 컬럼 유니크) / `UK(복합)`(다른 컬럼과 묶인 복합 유니크 제약의 일부) / `UK(부분)`(조건부 부분 유니크 인덱스의 일부) / `-`(제약 없는 일반 속성). 복수면 쉼표로 나열(`PK, FK`처럼 1:1 FK가 PK를 겸하는 경우 등). **한글명 + 영문명** 열은 `"{verbose_name} ({Django 필드명})"` 형식 — 이 영문명은 **논리적** 이름(Python/ORM에서 쓰는 이름)이다. **영문 컬럼명** 열은 `field.column`, 즉 실제 DB에 저장된 물리 컬럼명이다 — 일반 속성은 논리명과 물리명이 같지만, **FK는 다르다**(예: 논리명 `parent` → 물리 컬럼명 `parent_id`, Django가 자동으로 `_id` 접미사를 붙임). 이 차이를 보여주는 것이 이 표의 핵심 가치다.
> 컬럼 순서는 각 모델의 실제 선언 순서 그대로다(`models.py`와 1:1 대조 가능) — 물리 ERD([03](03-physical-erd.md))의 다이어그램 표기 순서(FK를 맨 아래 모아 그리는 Mermaid 관례)와는 다를 수 있다.

## 1. 법정동 (LegalRegion) — `address_legalregion`

> 모듈: 행정구역 | 논리 모델: [법정동 (LegalRegion)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| UK | 코드 (code) | `code` |
| - | 명칭 (name) | `name` |
| - | 레벨 (level) | `level` |
| - | 유효 여부 (is_active) | `is_active` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |
| FK | 상위 법정동 (parent) | `parent_id` |

## 2. 행정동 (AdministrativeRegion) — `address_administrativeregion`

> 모듈: 행정구역 | 논리 모델: [행정동 (AdministrativeRegion)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| UK | 코드 (code) | `code` |
| - | 명칭 (name) | `name` |
| - | 레벨 (level) | `level` |
| - | 유효 여부 (is_active) | `is_active` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |
| FK | 상위 행정동 (parent) | `parent_id` |

## 3. 법정동-행정동 매핑 (RegionMapping) — `address_regionmapping`

> 모듈: 행정구역 | 논리 모델: [법정동-행정동 매핑 (RegionMapping)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| FK, UK(복합) | 법정동 (legal_region) | `legal_region_id` |
| FK, UK(복합) | 행정동 (administrative_region) | `administrative_region_id` |
| - | 유효 여부 (is_active) | `is_active` |
| - | 생성일시 (created_at) | `created_at` |

## 4. 법정동 영문명 (LegalRegionEnglishInfo) — `address_legalregionenglishinfo`

> 모듈: 행정구역 | 논리 모델: [법정동 영문명 (LegalRegionEnglishInfo)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK, FK | 법정동 (legal_region) | `legal_region_id` |
| - | 영문 시도명 (english_sido_name) | `english_sido_name` |
| - | 영문 시군구명 (english_sigungu_name) | `english_sigungu_name` |
| - | 영문 법정읍면동명 (english_emd_name) | `english_emd_name` |
| - | 영문 법정리명 (english_ri_name) | `english_ri_name` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |

## 5. 도로명 (RoadName) — `address_roadname`

> 모듈: 도로명 | 논리 모델: [도로명 (RoadName)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| UK | 도로명코드 (code) | `code` |
| - | 도로명 (name) | `name` |
| - | 시도명 (sido_name) | `sido_name` |
| - | 시군구명 (sigungu_name) | `sigungu_name` |
| - | 사용 여부 (is_active) | `is_active` |
| - | 부여사유 (grant_reason) | `grant_reason` |
| - | 효력발생일 (effective_date) | `effective_date` |
| - | 말소일자 (abolished_date) | `abolished_date` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |

## 6. 도로명 구간 (RoadSegment) — `address_roadsegment`

> 모듈: 도로명 | 논리 모델: [도로명 구간 (RoadSegment)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| FK, UK(복합) | 도로명 (road_name) | `road_name_id` |
| UK(복합) | 읍면동일련번호 (segment_no) | `segment_no` |
| - | 읍면동구분 (emd_division) | `emd_division` |
| - | 읍면동코드 (emd_code) | `emd_code` |
| - | 읍면동명 (emd_name) | `emd_name` |
| - | 도로구간의 시작지점 기초번호 (road_range_start) | `road_range_start` |
| - | 도로구간 끝지점 기초번호 (road_range_end) | `road_range_end` |
| - | 변경이력사유 (change_history_reason) | `change_history_reason` |
| - | 변경이력정보 (change_history_info) | `change_history_info` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |

## 7. 도로명 영문명 (RoadNameEnglishInfo) — `address_roadnameenglishinfo`

> 모듈: 도로명 | 논리 모델: [도로명 영문명 (RoadNameEnglishInfo)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK, FK | 도로명 (road_name) | `road_name_id` |
| - | 영문 도로명 (english_name) | `english_name` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |

## 8. 주소 (Address) — `address_address`

> 모듈: 주소 | 논리 모델: [주소 (Address)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| UK | 관리번호 (management_no) | `management_no` |
| FK | 도로명 구간 (road_segment) | `road_segment_id` |
| - | 지하여부 (is_underground) | `is_underground` |
| - | 건물본번 (building_main_no) | `building_main_no` |
| - | 건물부번 (building_sub_no) | `building_sub_no` |
| - | 기초구역번호 (basic_area_no) | `basic_area_no` |
| - | 변경사유코드 (change_reason_code) | `change_reason_code` |
| - | 유효 여부 (is_active) | `is_active` |
| - | 고시일자 (notice_date) | `notice_date` |
| - | 변경전도로명주소 (previous_road_address) | `previous_road_address` |
| - | 상세주소부여여부 (has_detail_address) | `has_detail_address` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |

## 9. 지번 (AddressJibun) — `address_addressjibun`

> 모듈: 주소 | 논리 모델: [지번 (AddressJibun)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| FK, UK(복합) | 도로명주소 (address) | `address_id` |
| UK(복합) | 일련번호 (sequence_no) | `sequence_no` |
| FK | 법정동 (legal_region) | `legal_region_id` |
| - | 산여부 (is_mountain) | `is_mountain` |
| - | 지번본번 (jibun_main_no) | `jibun_main_no` |
| - | 지번부번 (jibun_sub_no) | `jibun_sub_no` |
| - | 대표여부 (is_representative) | `is_representative` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |

`address`에는 표에 안 드러나는 제약이 하나 더 있다 — `unique_representative_jibun_per_address`(부분 유니크 인덱스, `WHERE is_representative`): 주소 하나당 대표지번(`is_representative=True`)은 최대 1건이다. 상세는 [03-physical-erd.md](03-physical-erd.md) 모듈 C 참고.

## 10. 주소 부가정보 (AddressAdditionalInfo) — `address_addressadditionalinfo`

> 모듈: 주소 | 논리 모델: [주소 부가정보 (AddressAdditionalInfo)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK, FK | 도로명주소 (address) | `address_id` |
| - | 행정동코드 (administrative_region_code) | `administrative_region_code` |
| - | 행정동명 (administrative_region_name) | `administrative_region_name` |
| - | 우편번호 (postal_code) | `postal_code` |
| - | 우편번호일련번호 (postal_serial_no) | `postal_serial_no` |
| - | 다량배달처명 (mass_delivery_place_name) | `mass_delivery_place_name` |
| - | 건축물대장건물명 (building_register_name) | `building_register_name` |
| - | 시군구용건물명 (sigungu_building_name) | `sigungu_building_name` |
| - | 공동주택여부 (is_apartment_complex) | `is_apartment_complex` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |

## 11. 건물 (Building) — `address_building`

> 모듈: 건물 | 논리 모델: [건물 (Building)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| UK | 건물관리번호 (building_mgmt_no) | `building_mgmt_no` |
| FK | 법정동 (legal_region) | `legal_region_id` |
| FK | 도로명 구간 (road_segment) | `road_segment_id` |
| - | 지하여부 (is_underground) | `is_underground` |
| - | 건물본번 (building_main_no) | `building_main_no` |
| - | 건물부번 (building_sub_no) | `building_sub_no` |
| - | 산여부 (is_mountain) | `is_mountain` |
| - | 지번본번 (jibun_main_no) | `jibun_main_no` |
| - | 지번부번 (jibun_sub_no) | `jibun_sub_no` |
| - | 건축물대장건물명 (building_register_name) | `building_register_name` |
| - | 상세건물명 (detail_building_name) | `detail_building_name` |
| - | 시군구용건물명 (sigungu_building_name) | `sigungu_building_name` |
| - | 공동주택여부 (is_apartment_complex) | `is_apartment_complex` |
| - | 행정동코드 (administrative_region_code) | `administrative_region_code` |
| - | 행정동명 (administrative_region_name) | `administrative_region_name` |
| - | 우편번호 (postal_code) | `postal_code` |
| - | 우편일련번호 (postal_serial_no) | `postal_serial_no` |
| - | 다량배달처명 (mass_delivery_place_name) | `mass_delivery_place_name` |
| - | 이동사유코드 (change_reason_code) | `change_reason_code` |
| - | 유효 여부 (is_active) | `is_active` |
| - | 고시일자 (notice_date) | `notice_date` |
| - | 변동전도로명주소 (previous_road_address) | `previous_road_address` |
| - | 기초구역번호 (basic_area_no) | `basic_area_no` |
| - | 상세주소여부 (has_detail_address) | `has_detail_address` |
| - | 비고1 (remark1) | `remark1` |
| - | 비고2 (remark2) | `remark2` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |

## 12. 상세주소 (DetailAddress) — `address_detailaddress`

> 모듈: 상세주소 | 논리 모델: [상세주소 (DetailAddress)](04-entity-mapping-table.md)

| 속성(컬럼) | 한글명 + 영문명 | 영문 컬럼명 |
|---|---|---|
| PK | ID (id) | `id` |
| UK(복합) | 시군구코드 (sigungu_code) | `sigungu_code` |
| UK(복합) | 동일련번호 (dong_seq_no) | `dong_seq_no` |
| UK(복합) | 층일련번호 (floor_seq_no) | `floor_seq_no` |
| UK(복합) | 호일련번호 (ho_seq_no) | `ho_seq_no` |
| UK(복합) | 호접미사일련번호 (ho_suffix_seq_no) | `ho_suffix_seq_no` |
| - | 동명칭 (dong_name) | `dong_name` |
| - | 층명칭 (floor_name) | `floor_name` |
| - | 호명칭 (ho_name) | `ho_name` |
| - | 호접미사명칭 (ho_suffix_name) | `ho_suffix_name` |
| - | 지하구분 (is_underground_detail) | `is_underground_detail` |
| FK | 건물 (building) | `building_id` |
| - | 도로명주소관리번호 (road_address_mgmt_no) | `road_address_mgmt_no` |
| - | 이동사유코드 (change_reason_code) | `change_reason_code` |
| - | 생성일시 (created_at) | `created_at` |
| - | 수정일시 (updated_at) | `updated_at` |
