# theDataModeling-Address 전체 DB 개념적 ERD (Conceptual ERD)

> 조사 기준일: 2026-07-28 (영문명 테이블 2개 반영: 2026-07-30)
> 근거: [물리 모델](03-physical-erd.md)/[논리 모델](02-logical-erd.md)와 동일한 근거(로컬 DB `db.sqlite3` 실제 스키마, `address/models.py` 마이그레이션 `0001`~`0008` 전체 반영 상태, 각 모델의 Django 필드 정의)를 업무 개념 수준으로 추상화했다.
> 대상 독자: 비개발자도 이해 가능한 수준
> 표현 범위: 엔티티(업무 개념) 이름과 엔티티 간 관계만 표현한다. 컬럼, 데이터 타입, PK/FK 세부사항, nullable 여부 등은 전부 생략했다. 관계는 업무적 의미가 드러나는 동사구로 표기했다.
> 개념 합치기: 물리적으로는 별도 테이블이지만 업무적으로 하나의 개념을 이루는 경우 하나의 개념 노드로 묶었다. 이번 조사에서 합친 것은 총 3건이다 — "주소"(`Address`+`AddressAdditionalInfo`), "법정동"(`LegalRegion`+`LegalRegionEnglishInfo`, 2026-07-30 추가), "도로명"(`RoadName`+`RoadNameEnglishInfo`, 2026-07-30 추가) — 셋 다 같은 근거(`OneToOneField(primary_key=True)`로 원본 엔티티의 PK를 그대로 공유하는 테이블 스플리팅)이며 상세 근거는 모듈 1/2/3 절 각주에 있다. 합칠 만해 보이지만 합치지 않은 후보("행정구역" = `LegalRegion`+`AdministrativeRegion`)도 모듈 1 절에 판단 근거와 함께 남겨 뒀다.
> 모듈 구성 안내: 5개 모듈(행정구역/도로명/주소/건물/상세주소)은 이 프로젝트의 `doc/data-model/*-design-proposal*.md` 설계안 문서 5개(Region/Road/Address v2/Building/DetailAddress)와 1:1로 대응한다 — theAddress의 모듈 구분이 실제 Java 패키지 구조를 따랐던 것처럼, 이 프로젝트는 이미 존재하는 설계안 문서 단위를 그대로 모듈 경계로 채택했다(별도 모듈 재구성 없이 그대로 사용).
> **표로 요약해 보려면**: [04. 엔티티 매핑표](04-entity-mapping-table.md) 참고.

---

## 전체 모듈 관계도 (최상위 다이어그램)

```mermaid
erDiagram
    "행정구역" ||--o{ "주소" : "법정동으로 지번의 소재지를 정한다"
    "행정구역" ||--o{ "건물" : "법정동으로 건물의 소재지를 정한다"
    "도로명" ||--o{ "주소" : "도로 구간으로 위치를 정한다"
    "도로명" ||--o{ "건물" : "도로 구간으로 위치를 정한다"
    "주소" |o..o{ "건물" : "같은 위치를 가리킬 수 있다(느슨한 연결)"
    "건물" ||--o{ "상세주소" : "동/층/호 단위 상세주소를 포함한다"
```

이 프로젝트는 크게 5개 업무 영역으로 구성된다.

| 업무 모듈 | 하는 일 | 대응 물리/논리 모듈 |
|---|---|---|
| 행정구역 | 법정동·행정동 기준정보를 관리하고 서로 대응시킨다 | [물리 모델](03-physical-erd.md)/[논리 모델](02-logical-erd.md) 모듈 A |
| 도로명 | 도로명과 그 도로가 지나는 읍면동 구간을 관리한다 | 모듈 B |
| 주소 | 도로명주소와 그에 딸린 지번·부가정보를 관리한다 | 모듈 C |
| 건물 | 건물(동 단위) 정보를 관리한다 — 주소와는 느슨하게만 연결된다 | 모듈 D |
| 상세주소 | 건물 내부의 동/층/호/호접미사 단위 상세주소를 관리한다 | 모듈 E |

---

## 모듈 1. 행정구역

```mermaid
erDiagram
    "법정동" }o--o{ "행정동" : "대응한다"
    "법정동" ||--o{ "법정동" : "상위 법정동을 갖는다"
    "행정동" ||--o{ "행정동" : "상위 행정동을 갖는다"
```

**개념 설명**
- **법정동**: 등기부·지적 등 법률상 주소의 기준이 되는 행정구역. 자체적인 상하위 계층(시/도 → 시/군/구 → 읍/면/동 → 리)을 갖는다.
- **행정동**: 주민센터 등 행정 편의상 운영하는 행정구역. 법정동과 별개의 자체 계층을 갖는다.
- 두 개념은 N:M으로 대응한다(하나의 법정동이 여러 행정동에 걸치거나 그 반대인 경우가 있음).

> **개념 합치기 미적용 각주**: "법정동"과 "행정동"은 이름이 비슷하고 둘 다 "행정구역"이라는 상위 개념으로 묶어 볼 수 있어 보이지만, 하나의 개념 노드로 합치지 않았다. 근거: (1) 서로 identity·생명주기·계층 구조가 완전히 독립적인 별개 엔티티다(법정동은 안정적, 행정동은 통폐합이 잦다). (2) 관계가 N:M이다 — 만약 하나의 "행정구역" 노드로 합치면 이 N:M 관계 자체가 표현 불가능해진다(한 노드 안에서 자기 자신과 N:M 관계를 그릴 수 없음). 이는 "주소" 개념 합치기(모듈 3, 1:1 수직 분할)와 근본적으로 다른 경우다 — 합치기는 "물리적으로 나뉘었을 뿐 같은 실체"일 때만 하고, "서로 다른 두 실체가 N:M으로 관계를 맺을 때"는 하지 않는다는 원칙을 이번에 재확인했다. 설계 근거: [region-design-proposal.md](../region-design-proposal.md) §1(법정동/행정동 분리 근거).

> **개념 합치기 각주(2026-07-30 추가)**: `LegalRegionEnglishInfo`(법정동의 영문 시도/시군구/읍면동/리명)는 "법정동" 개념에 합쳤다 — `AddressAdditionalInfo`와 같은 근거로, 별도 real-world 엔티티가 아니라 `LegalRegion`의 PK를 그대로 공유하는 `OneToOneField(primary_key=True)` 테이블 스플리팅이기 때문이다(원본 영문도로명주소DB 파일이 법정동코드 전체자료와 별도 배포된다는 ETL 경계가 유일한 분리 이유). 설계 근거: [english-name-design-proposal.md](../english-name-design-proposal.md).

**물리 모델 대응** ([물리 모델](03-physical-erd.md) 모듈 A): 법정동→`LegalRegion`(`address_legalregion`)+`LegalRegionEnglishInfo`(`address_legalregionenglishinfo`), 행정동→`AdministrativeRegion`(`address_administrativeregion`), 법정동↔행정동 관계→조인 테이블 `address_regionmapping`(자체 `is_active` 속성도 가짐).

---

## 모듈 2. 도로명

```mermaid
erDiagram
    "도로명" ||--o{ "도로명 구간" : "여러 읍면동에 걸쳐 구간을 갖는다"
```

**개념 설명**
- **도로명**: 도로 자체의 고정 정보(도로명, 소재 시도/시군구, 사용여부 등). 도로명코드(12자리)로 식별된다.
- **도로명 구간**: 하나의 도로명이 지나가는 개별 읍면동 구간. 도로가 여러 읍면동에 걸쳐 있으면 구간이 여러 개 생긴다(구간마다 읍면동, 도로구간 시작/끝 기초번호가 다름).

> **개념 합치기 각주(2026-07-30 추가)**: `RoadNameEnglishInfo`(영문 도로명)도 "법정동"의 `LegalRegionEnglishInfo`와 같은 근거로 "도로명" 개념에 합쳤다 — `RoadName`의 PK를 그대로 공유하는 `OneToOneField(primary_key=True)` 테이블 스플리팅. 설계 근거: [english-name-design-proposal.md](../english-name-design-proposal.md).

**물리 모델 대응** ([물리 모델](03-physical-erd.md) 모듈 B): 도로명→`RoadName`(`address_roadname`)+`RoadNameEnglishInfo`(`address_roadnameenglishinfo`), 도로명 구간→`RoadSegment`(`address_roadsegment`).

---

## 모듈 3. 주소

```mermaid
erDiagram
    "주소" ||--o{ "지번" : "지번을 갖는다"
    "행정구역" ||--o{ "지번" : "법정동을 지정한다(재사용)"
    "도로명" ||--o{ "주소" : "위치를 지정한다(재사용)"
```

**개념 설명**
- **주소(도로명주소)**: 도로명주소 1건이 가진 정보 전체 — 핵심 식별 정보(관리번호, 위치, 지하여부, 건물본번/부번)와 부가정보(행정동, 우편번호, 건물명 등)를 모두 포함한다. ※ 개념 합치기 대상 — 아래 각주 참고.
- **지번**: 그 도로명주소가 걸쳐 있는 필지. 대표지번 1건 + 관련지번 여러 건으로 구성될 수 있다(예: 여러 필지가 합쳐진 대지 위의 건물).
- **행정구역**/**도로명**: 모듈 1/2와 같은 개념(재사용). 지번은 법정동을, 주소는 도로명 구간을 참조한다.

> **개념 합치기 각주**: "주소"는 물리적으로 서로 다른 두 테이블 `Address`(관리번호·위치·상태 등 핵심 정보)와 `AddressAdditionalInfo`(행정동코드·우편번호·건물명 등 부가정보)로 나뉘어 있다. 업무적으로는 둘 다 "이 도로명주소 1건이 가진 정보"라는 같은 개념이라 하나로 묶었다. 이 둘은 `AddressJibun`(아래)과 성격이 다르다 — `AddressAdditionalInfo`는 애초에 독립된 real-world 엔티티가 아니라 "`Address`와 1:1인 같은 엔티티의 테이블 스플리팅"이고(설계 근거: [address-design-proposal-v2.md](../address-design-proposal-v2.md) §3 — 원본 파일이 별도 배포된다는 ETL 경계 정합성이 유일한 분리 이유, 관계형 모델링상 1:1은 분리 필연성이 약함), PK 자체도 `Address`의 PK를 그대로 공유한다(`OneToOneField(primary_key=True)`, 별도 surrogate id 없음). 반면 "지번"(`AddressJibun`)은 대표/관련 여러 건이 실제로 존재하는 진짜 1:N 관계(하나의 주소가 여러 필지에 걸칠 수 있음)라 별개의 관련 개념으로 남겼다 — 컬럼 구성이 다르고 물리적으로도 독립적인 다중성을 가지므로, [논리 모델](02-logical-erd.md) 모듈 C에서는 `Address`/`AddressAdditionalInfo`/`AddressJibun` 셋 다 다시 분리해서 표현한다.

**물리 모델 대응** ([물리 모델](03-physical-erd.md) 모듈 C): 주소→`Address`(`address_address`)+`AddressAdditionalInfo`(`address_addressadditionalinfo`), 지번→`AddressJibun`(`address_addressjibun`).

---

## 모듈 4. 건물

```mermaid
erDiagram
    "행정구역" ||--o{ "건물" : "법정동을 지정한다(재사용)"
    "도로명" ||--o{ "건물" : "위치를 지정한다(재사용)"
    "주소" |o..o{ "건물" : "같은 위치를 가리킬 수 있다(느슨한 연결)"
```

**개념 설명**
- **건물**: 건물관리번호로 식별되는 건물 단위 정보. 아파트 단지처럼 여러 동이 있는 경우 동마다 별도 행으로 존재한다(별도의 "동" 개념을 따로 두지 않는 이유는 모듈 5 참고).
- **주소**와는 하드 연결이 아니라 위치 정보(도로명 구간+지하여부+건물본번+건물부번)가 일치하면 같은 곳을 가리키는 것으로 간주하는 **느슨한 연결**이다 — 원본 데이터 자체에 건물이 주소를 직접 가리키는 컬럼이 없다. 설계 근거: [building-design-proposal.md](../building-design-proposal.md) §2.

**물리 모델 대응** ([물리 모델](03-physical-erd.md) 모듈 D): 건물→`Building`(`address_building`).

---

## 모듈 5. 상세주소

```mermaid
erDiagram
    "건물" ||--o{ "상세주소" : "동/층/호 단위 상세주소를 포함한다"
```

**개념 설명**
- **상세주소**: 건물 내부의 동/층/호/호접미사 단위 표기(예: "101동 3층 301호"). "동" 단위만 있고 층/호가 없는 경우도 이 하나의 개념으로 표현한다(층/호/호접미사가 없으면 0으로 표기하는 업무 규칙). "동" 자체를 별도 개념으로 두지 않은 이유: 건물DB에서 건물관리번호(=건물 개념) 자체가 이미 동 단위로 발급되기 때문에, "건물 → 상세주소"라는 2단 구조만으로 "건물 → 동 → 상세주소"의 3단 구조가 표현하려는 정보를 전부 담을 수 있다. 설계 근거: [detail-address-design-proposal.md](../detail-address-design-proposal.md) §4.

**물리 모델 대응** ([물리 모델](03-physical-erd.md) 모듈 E): 상세주소→`DetailAddress`(`address_detailaddress`).

---

## 표현하지 않은 것

Django가 자체적으로 관리하는 인증/세션/관리자 로그 등 인프라성 테이블(`auth_*`, `django_admin_log`, `django_content_type`, `django_migrations`, `django_session`)은 이 프로젝트가 설계한 업무 개념이 아니므로 개념 모델에서 제외했다. 이 프로젝트는 아직 인증/권한 기능을 설계하지 않아 `address` 앱의 어떤 모델도 이들과 FK로 연결되어 있지 않다([물리 모델](03-physical-erd.md)의 "표현하지 않는 것" 절에 전체 목록이 있다).

---

## 전체 엔티티 목록 (8개, 모듈별)

물리 테이블 12개(2026-07-30 기준, 영문명 테이블 2개 포함) 중, N:M 조인 테이블 1개(`address_regionmapping`)는 관계로 흡수했고, 1:1 테이블 스플리팅 3개(`address_addressadditionalinfo`→"주소", `address_legalregionenglishinfo`→"법정동", `address_roadnameenglishinfo`→"도로명")는 각각 원본 개념에 합쳤다. 따라서 12 - 1 - 3 = **8개 개념 엔티티**로 대응한다 — 테이블 수는 10→12로 늘었지만 늘어난 2개가 전부 기존 개념에 합쳐지는 종류라 개념 엔티티 수 자체는 그대로 8개다.

| 모듈 | 개념 엔티티 수 | 비고 |
|---|---|---|
| 행정구역 | 2 | 법정동(LegalRegion+LegalRegionEnglishInfo 합침), 행정동 (매핑은 N:M 관계로 흡수) |
| 도로명 | 2 | 도로명(RoadName+RoadNameEnglishInfo 합침), 도로명 구간 |
| 주소 | 2 | 주소(Address+AddressAdditionalInfo 합침), 지번 |
| 건물 | 1 | 건물 |
| 상세주소 | 1 | 상세주소 |
| 합계 | **8** | |
