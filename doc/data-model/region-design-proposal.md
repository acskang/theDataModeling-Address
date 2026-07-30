# Region(행정구역) 모델 설계안 — Phase A (설계, 미구현)

이 문서는 `address` 앱의 첫 실제 모델인 행정구역(Region) 설계안이다. **아직 코드/마이그레이션은 작성하지 않는다.** 사용자 승인 후 Phase B에서 `address/models.py`에 실제 구현한다.

이번 설계는 사용자가 제공한 배경 지식과 Django/RDB 설계 일반 원칙만으로 진행했다(웹 검색·스크래핑 미사용). 실제 원천 데이터(법정동코드 파일, `business.juso.go.kr` 4종 DB 등)의 정확한 컬럼 구성은 확인하지 않았으며, 사용자가 실제 샘플 데이터를 공유하면 다음 단계에서 검증·조정한다. 아래 각 항목에는 **확정**(설계 원칙에 근거해 지금 결정) 과 **추후검증**(실데이터 확인 후 조정 가능) 표시를 붙였다.

## 전제(배경 지식, 사용자 제공)

- 법정동(法定洞)과 행정동(行政洞)은 분리되어 있고, 서로 N:M 관계다.
- 법정동코드(10자리: 시도 2 + 시군구 3 + 읍면동 3 + 리 2)가 사실상 표준 식별자다.
- 시/도 - 시군구 - 읍면동 - 리 순의 계층 구조이며, 통합/폐지/명칭변경 이력이 존재한다.
- 향후 이 프로젝트의 주소 원천 데이터는 `business.juso.go.kr`의 주소DB/건물DB/내비게이션DB/상세주소DB 4종이며, 실제 스키마는 사용자가 직접 다운로드해 공유할 예정이다. Region은 이 4종 데이터 및 향후 Road/Address/Building 모델과 어떻게든 연결될 기준정보이지만, 정확한 연결 컬럼은 이번 단계의 범위가 아니다.

## 1. 통합 테이블 vs 분리 테이블 + 매핑 테이블

| 방식 | 장점 | 단점 |
|---|---|---|
| 단일 `Region` 테이블에 법정동/행정동 함께 저장 (예: `type` 컬럼으로 구분) | 테이블 하나로 단순, 초기 구현이 빠름 | N:M 관계를 같은 테이블 안에서 표현할 방법이 없음(부모가 법정동인지 행정동인지 한 컬럼으로 고정되어야 함). 법정동과 행정동은 갱신 주기·안정성이 다른데(법정동은 안정적, 행정동은 통폐합이 잦음) 한 테이블에 섞으면 이 차이를 모델링할 수 없음. 법정동코드와 행정동코드가 자릿수/체계가 같다는 보장도 없어 `code` 컬럼의 의미가 모호해짐 |
| `LegalRegion` / `AdministrativeRegion` 분리 + `RegionMapping`(M:N 매핑) | 각 엔티티가 자기 계층(부모-자식)과 자기 생명주기를 독립적으로 가짐 → 정규화된 정확한 모델링. N:M 관계를 매핑 테이블로 명시적으로 표현 가능. 향후 Address는 법정동만 참조하는 등 용도별로 명확히 구분해서 FK를 걸 수 있음 | 테이블/조인이 하나 더 늘어남. 초기 구현 복잡도가 조금 더 높음 |

**추천(확정): `LegalRegion` / `AdministrativeRegion` + `RegionMapping` 분리안.** 근거: 법정동과 행정동은 이름만 비슷할 뿐 identity·생명주기·계층 구조가 서로 독립적인 별개의 엔티티이고, 그 관계가 N:M이라는 것이 이미 배경 지식으로 주어져 있다. 관계형 모델링 원칙상 이런 관계는 반드시 두 엔티티 + 연결 테이블로 표현해야 하며, 단일 테이블로는 애초에 무결성 있게 표현할 수 없다. `models.py`의 기존 TODO 주석 `# TODO: Region (행정구역: 법정동/행정동)` 한 줄은 이 설계에 따라 구현 시 `LegalRegion`, `AdministrativeRegion`, `RegionMapping` 세 모델로 나뉘게 된다.

## 2. 계층 구조 표현: self-FK(parent) vs 레벨별 컬럼

| 방식 | 장점 | 단점 |
|---|---|---|
| self-FK (`parent = FK('self')`) | 정규화된 표준 트리 구조. 계층 깊이가 바뀌어도 스키마 변경 불필요. Django의 가장 표준적인 자기참조 패턴 | 특정 레벨(예: "시군구만")로 빠르게 필터링하려면 매번 조인/재귀 탐색 필요. sqlite3 기준 재귀 조회(CTE)는 표준 Django ORM만으로는 다소 번거로움 |
| 레벨별 컬럼 (`sido_code`, `sigungu_code`, `dong_code`, `ri_code`를 모든 행에 둠) | 특정 레벨 필터링이 `WHERE` 한 줄로 간단 | 레벨이 낮은 행일수록 상위 컬럼들이 항상 채워져야 하고, 그 값이 실제 부모와 일치하는지 보장하는 제약이 없어 비정규화·정합성 이슈 발생 가능. 이미 계층이 코드 자체에 인코딩되어 있는데(법정동코드 자릿수 구조) 이를 또 여러 컬럼으로 중복 저장하는 셈 |

**추천(확정): self-FK(`parent`) + `level` 필드의 하이브리드.** `parent`로 트리 관계를 정규화된 형태로 저장하고, `level`(예: `SIDO`/`SIGUNGU`/`EUPMYEONDONG`/`RI`의 `TextChoices`)을 별도 필드로 두어 특정 레벨 필터링을 조인 없이 바로 할 수 있게 한다. `level`은 코드 자릿수에서 유도 가능한 정보이지만, 조회 편의를 위해 명시적 컬럼으로 비정규화해서 둘 가치가 있다고 판단했다(단, `parent`와 달리 무결성을 강제하는 FK가 아니므로 데이터 적재 시점에 올바르게 채워야 함 — 이 검증 로직은 다음 단계인 실제 구현/데이터 적재 스텝의 관심사).

레벨별 코드 컬럼(`sido_code` 등)은 별도로 두지 않는다 — §3 참고.

## 3. 법정동코드 저장 방식: 단일 CharField vs 자릿수 분해

| 방식 | 장점 | 단점 |
|---|---|---|
| 단일 `CharField(max_length=10)` | 원본 코드를 그대로 보존, 파싱 버그 위험 없음, 인덱스 하나로 조회 | 특정 레벨의 상위 코드만 필요할 때 substring 파싱 필요 |
| 자릿수 분해(`sido_code`/`sigungu_code`/`dong_code`/`ri_code` 개별 컬럼) | 레벨별 코드를 컬럼으로 바로 조회 가능 | 자릿수 구성(2+3+3+2)이 아직 실데이터로 검증되지 않은 값이다(사용자 배경 지식 기준). 지금 분해 컬럼을 만들면 실데이터 검증 후 자릿수가 다르게 확인될 경우 스키마를 다시 손봐야 함. §2에서 이미 `parent`+`level` 하이브리드를 택했으므로, 상위 레벨 코드는 부모를 따라가면 얻어져 별도 분해 컬럼의 실익이 작음 |

**추천(확정): 단일 `code = CharField(max_length=10)`.** 정확한 자릿수·구간 구성은 **추후검증** 대상이므로 `max_length=10`은 사용자가 제공한 배경 지식(10자리)을 따른 잠정값이며, 실데이터 확인 후 조정될 수 있음을 명시해 둔다. `unique=True`로 두어 사실상의 표준 식별자 역할을 하게 한다.

## 4. 폐지 코드 / 이력 관리

이번 단계 범위: **"현재 유효한 행정구역"만 다룬다.** 폐지 이력을 추적하는 별도 모델(예: `RegionHistory`)은 이번 스텝에서 만들지 않는다.

다만 나중에 이력 테이블을 추가하기 쉬운 구조인지는 검토했다:

- **Primary Key를 `code`(자연키)가 아니라 Django 기본 surrogate PK(`id`, BigAutoField)로 둔다(확정).** 법정동코드처럼 정부가 배포하는 표준 코드는 장기적으로 폐지·변경 이력이 생기는 코드이므로, 이를 그대로 PK로 쓰면 이력 관리(과거 시점의 동일 코드가 다른 상태를 가리키는 경우 등)가 어려워진다. surrogate PK + `code`(unique 필드)로 두면, 나중에 `RegionHistory` 같은 모델이 `Region`을 FK로 참조하거나, `Region`에 `valid_from`/`valid_to` 필드를 추가하는 확장이 자연스럽다.
- `is_active = BooleanField(default=True)` 필드는 지금 추가해 둔다(확정, 최소 수준). 이번 단계에서는 폐지된 코드 자체를 적재하지 않을 계획이므로 사실상 전체 행이 `True`가 되지만, 필드를 미리 두면 이후 이력 관리를 붙일 때 스키마 변경 없이 활용할 수 있다.
- `created_at`/`updated_at`(`auto_now_add`/`auto_now`)은 Django 표준 관례에 따라 추가한다(확정).
- 이력 상세(폐지일자, 이전 코드로의 매핑 등)는 이번 스텝 범위 밖이며, 다음 단계 이후 별도 모델로 검토한다.

## 5. 예상 필드 목록

### `LegalRegion` (법정동)

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | Django 기본 surrogate PK | 확정 |
| `code` | `CharField(max_length=10)`, unique | 아니오 | 법정동코드. 자릿수 구성(10자리)은 사용자 배경 지식 기준 잠정값 | 추후검증 |
| `name` | `CharField(max_length=100)` | 아니오 | 해당 레벨의 명칭(예: "청운동") | 추후검증 |
| `level` | `CharField`, choices(`SIDO`/`SIGUNGU`/`EUPMYEONDONG`/`RI`) | 아니오 | 계층 레벨 구분 | 확정(원칙) / 값 구성은 추후검증 |
| `parent` | `ForeignKey('self')`, `on_delete=PROTECT` | 예(시/도 레벨은 부모 없음) | 상위 행정구역 | 확정 |
| `is_active` | `BooleanField(default=True)` | 아니오 | 현재 유효 여부(최소 필드, 상세 이력은 범위 밖) | 확정 |
| `created_at` | `DateTimeField(auto_now_add=True)` | 아니오 | 생성 일시 | 확정 |
| `updated_at` | `DateTimeField(auto_now=True)` | 아니오 | 수정 일시 | 확정 |

### `AdministrativeRegion` (행정동)

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | Django 기본 surrogate PK | 확정 |
| `code` | `CharField(max_length=10)`, unique | 아니오 | 행정동코드. 자릿수 구성 및 법정동코드와의 체계 일치 여부는 미검증 | 추후검증 |
| `name` | `CharField(max_length=100)` | 아니오 | 행정동 명칭 | 추후검증 |
| `level` | `CharField`, choices(`SIDO`/`SIGUNGU`/`EUPMYEONDONG`, 필요시 확장) | 아니오 | 계층 레벨 구분. 행정동 계층이 법정동과 동일한 레벨 구성인지는 미검증 | 추후검증 |
| `parent` | `ForeignKey('self')`, `on_delete=PROTECT` | 예(시/도 레벨은 부모 없음) | 상위 행정구역(행정동 자체 계층 내) | 확정(원칙) |
| `is_active` | `BooleanField(default=True)` | 아니오 | 현재 유효 여부 | 확정 |
| `created_at` / `updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |

### `RegionMapping` (법정동 ↔ 행정동 N:M 매핑)

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | Django 기본 surrogate PK | 확정 |
| `legal_region` | `ForeignKey(LegalRegion)`, `on_delete=CASCADE` | 아니오 | 법정동 쪽 | 확정 |
| `administrative_region` | `ForeignKey(AdministrativeRegion)`, `on_delete=CASCADE` | 아니오 | 행정동 쪽 | 확정 |
| `created_at` | `DateTimeField(auto_now_add=True)` | 아니오 | 생성 일시 | 확정 |

`(legal_region, administrative_region)` 조합에 `unique_together`(또는 `UniqueConstraint`)를 두어 동일 매핑의 중복 삽입을 막는다(확정, 원칙 수준). 매핑 비율(면적/인구 비중 등) 같은 부가 속성은 이번 단계에서 다루지 않는다.

## 범위 밖 사항 (다음 단계 이후)

- 정확한 법정동코드/행정동코드 자릿수 구성, 컬럼명, 파일 형식 — 사용자가 실제 원천 파일을 공유한 뒤 검증
- 법정동/행정동 폐지 이력을 다루는 별도 모델
- Road/Address/Building 등 다른 모델 및 이들과 Region의 실제 FK 연결
- `business.juso.go.kr` 데이터(주소DB/건물DB/내비게이션DB/상세주소DB) 실제 다운로드·적재 로직

---

## 구현 완료 (Phase B, 2026-07-28)

`address/models.py`에 `LegalRegion`/`AdministrativeRegion`/`RegionMapping`으로 구현했다. 설계안 그대로 따르되, 승인 시 지시된 3가지를 반영했다: ① `level`을 자유 입력이 아닌 `RegionLevel(TextChoices)`로 제한, ② `code`에 `unique=True` 명시, ③ `RegionMapping`에 `is_active` 추가(Legal/AdministrativeRegion과의 일관성).

### 설계안 대비 필드 대응표 — `LegalRegion` / `AdministrativeRegion`

두 모델은 필드 구성이 동일해 공통 필드(`code`/`name`/`level`/`is_active`/`created_at`/`updated_at`)를 `AbstractRegion`(`abstract = True`) 베이스로 공유하고, `parent`만 각 모델에서 개별 정의했다(법정동 계층과 행정동 계층은 서로 다른 트리이므로 자기 모델을 가리켜야 함).

| 설계안 필드 | 구현 필드 | 비고 |
|---|---|---|
| `id` (BigAutoField, PK) | `id` | 변경 없음(Django 기본) |
| `code` (CharField(10)) | `code = CharField(max_length=10, unique=True)` | 승인 사항 ②: `unique=True` 명시 |
| `name` | `name = CharField(max_length=100)` | 변경 없음 |
| `level` (choices, 값 구성 미정) | `level = CharField(max_length=10, choices=RegionLevel.choices)` | 승인 사항 ①: `RegionLevel(TextChoices)` = `SIDO`/`SIGUNGU`/`EMD`/`RI`, 두 모델이 공통 클래스 재사용 |
| `parent` (self-FK, `on_delete=PROTECT`) | `parent = ForeignKey('self', null=True, blank=True, on_delete=PROTECT, related_name='children')` | `blank=True` 추가(관리자 화면에서 시/도 레벨 입력 시 필수값 아님을 반영) |
| `is_active` | `is_active = BooleanField(default=True)` | 변경 없음 |
| `created_at` / `updated_at` | 동일 | 변경 없음 |
| (설계안에 없던 항목) | `Meta.indexes = [Index(fields=['level'])]` | `code`는 `unique=True`가 이미 고유 인덱스를 생성하고, `parent`는 Django `ForeignKey`가 기본적으로 인덱스를 생성하므로 중복 인덱스를 추가하지 않았다. 별도 인덱스가 없던 `level`에만 명시적 인덱스를 추가했다 |

### 설계안 대비 필드 대응표 — `RegionMapping`

| 설계안 필드 | 구현 필드 | 비고 |
|---|---|---|
| `id` | `id` | 변경 없음 |
| `legal_region` (FK, CASCADE) | `legal_region = ForeignKey(LegalRegion, on_delete=CASCADE, related_name='administrative_mappings')` | 변경 없음 |
| `administrative_region` (FK, CASCADE) | `administrative_region = ForeignKey(AdministrativeRegion, on_delete=CASCADE, related_name='legal_mappings')` | 변경 없음 |
| `created_at` | 동일 | 변경 없음 |
| (설계안에 없던 항목) | `is_active = BooleanField(default=True)` | 승인 사항 ③ |
| `unique_together`/`UniqueConstraint` 권고 | `Meta.constraints = [UniqueConstraint(fields=['legal_region', 'administrative_region'], name='unique_legal_administrative_mapping')]` | `UniqueConstraint`로 구현(Django에서 `unique_together`보다 권장되는 최신 방식) |

### 검증

- `manage.py check` — 이상 없음
- `manage.py makemigrations address` — `address/migrations/0001_initial.py` 생성(모델 3종 + `level` 인덱스 2개 + `RegionMapping` unique 제약 1개)
- `manage.py migrate` — 정상 적용
- `manage.py test address` — 8개 테스트 전부 통과 (생성, self-FK 부모/자식 조회, `code` unique 제약, `RegionMapping` unique 제약)
- `manage.py makemigrations --check --dry-run` — `No changes detected` (모델과 마이그레이션 상태 일치)

