# 전체 엔티티 논리/물리 모델 매핑표

> 대상: `address` 앱에 실제 구현된 도메인 테이블 전부(Django 자체 인프라 테이블 `auth_*`/`django_*`, 그리고 `source_data`/`dashboard`/`manual` 등 도메인 밖 앱의 테이블은 제외 — 이 표는 "주소" 도메인 자체를 구성하는 테이블만 다룬다).
> 근거: [02. 논리적 ERD](02-logical-erd.md)/[03. 물리적 ERD](03-physical-erd.md) + 실제 DB 스키마 재조회(`apps.get_app_config('address').get_models()`), 2026-07-30 기준.
> `01`~`03` 문서 작성(2026-07-28) 이후 추가된 영문명 테이블(`LegalRegionEnglishInfo`/`RoadNameEnglishInfo`, 2026-07-30 영문명 마일스톤)까지 포함해 현재 시점 전체 12개 테이블을 한 표로 정리했다 — `01`~`03`은 아직 이 2개를 반영하지 않은 상태(§9의 "전체 엔티티 목록" 개수가 이 표와 다른 이유).

| 구분 | 논리 모델(Logical) — 한글명 + 영문명 | 물리 모델(Physical) — 영문 테이블명 |
|---|---|---|
| 행정구역 | 법정동 (LegalRegion) | `address_legalregion` |
| 행정구역 | 행정동 (AdministrativeRegion) | `address_administrativeregion` |
| 행정구역 | 법정동-행정동 매핑 (RegionMapping) | `address_regionmapping` |
| 행정구역 | 법정동 영문명 (LegalRegionEnglishInfo) | `address_legalregionenglishinfo` |
| 도로명 | 도로명 (RoadName) | `address_roadname` |
| 도로명 | 도로명 구간 (RoadSegment) | `address_roadsegment` |
| 도로명 | 도로명 영문명 (RoadNameEnglishInfo) | `address_roadnameenglishinfo` |
| 주소 | 주소 (Address) | `address_address` |
| 주소 | 지번 (AddressJibun) | `address_addressjibun` |
| 주소 | 주소 부가정보 (AddressAdditionalInfo) | `address_addressadditionalinfo` |
| 건물 | 건물 (Building) | `address_building` |
| 상세주소 | 상세주소 (DetailAddress) | `address_detailaddress` |

## 비고

- **구분** 열은 [01. 개념적 ERD](01-conceptual-erd.md)/[02. 논리적 ERD](02-logical-erd.md)가 이미 쓰고 있는 5개 업무 모듈(행정구역/도로명/주소/건물/상세주소) 이름을 그대로 재사용했다 — 새 분류 체계를 만들지 않았다.
- 영문명 2개 테이블(`LegalRegionEnglishInfo`/`RoadNameEnglishInfo`)은 각각 `LegalRegion`/`RoadName`과 1:1(`OneToOneField(primary_key=True)`)이라 별도 모듈을 만들지 않고 소속 모듈(행정구역/도로명)에 그대로 포함시켰다 — `AddressAdditionalInfo`를 "주소" 모듈에 포함시킨 것과 같은 논리.
- `RegionMapping`은 논리 ERD([02](02-logical-erd.md) 모듈 A)에서는 `LegalRegion}o--o{AdministrativeRegion`의 N:M 관계로 단순화돼 다이어그램엔 등장하지 않지만, 실제로는 독립된 물리 테이블(자체 `is_active` 속성 보유)이라 이 표에서는 하나의 행으로 명시했다.
- 총 12개 테이블 = 물리 ERD가 다룬 10개(2026-07-28 기준) + 영문명 2개(2026-07-30 추가) — Django 기본 앱 테이블 및 `source_data`(업로드/적재 이력)·`dashboard`(집계 조회)·`manual`(문서 뷰어, 모델 없음) 앱은 "주소" 도메인 엔티티가 아니므로 집계에서 제외했다.
