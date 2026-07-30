# Road(도로명) 모델 설계안 — Phase A (설계, 미구현)

이 문서는 `address` 앱의 두 번째 실제 모델인 도로명(Road) 설계안이다. **아직 코드/마이그레이션은 작성하지 않는다.** 사용자 승인 후 별도 스텝에서 `address/models.py`에 실제 구현한다.

이번 설계는 [source-schema-reference.md](source-schema-reference.md) §1(도로명 스키마, 21개 컬럼)을 원천으로 하고, [region-design-proposal.md](region-design-proposal.md)에서 확립한 설계 원칙(surrogate PK + 원본 코드는 unique 필드로 보존, 이력은 별도 정규화하지 않고 원본 컬럼만 보존)을 일관되게 적용한다. 웹 검색·스크래핑은 사용하지 않았다. 아래 각 항목에는 **확정**과 **추후검증** 표시를 붙인다.

## 전제 (source-schema-reference.md §1 기준)

- 도로명 스키마의 PK는 시군구코드(5)+도로명번호(7)=도로명코드(12) + 읍면동일련번호(2)로 구성된 복합키다.
- 하나의 도로명(도로명코드)이 여러 읍면동을 지나가면 읍면동일련번호별로 여러 행이 생긴다.
- 도로명/영문도로명/시도명/시군구명/사용여부/부여사유/효력발생일/말소일자 등 "도로 자체" 속성은 그 여러 행에 걸쳐 그대로 반복된다.
- 읍면동구분/읍면동코드/읍면동명/도로구간 시작·끝 기초번호처럼 "구간" 속성만 행마다 다르다.
- 건물DB의 "도로명코드" 탭도 같은 PK 구조를 공유한다(source-schema-reference.md §2) — Building 설계 시 이 구조를 재확인한다.

## 1. 단일 테이블 vs RoadName(마스터) + RoadSegment(구간) 분리

| 방식 | 장점 | 단점 |
|---|---|---|
| 단일 `Road` 테이블에 도로명코드+읍면동일련번호를 복합키로 모든 컬럼을 한 행에 저장 | 테이블 하나로 단순, 초기 구현이 빠름 | 도로명/영문도로명/시도명/시군구명/사용여부/부여사유/변경이력사유/변경이력정보/효력발생일/말소일자 등 "도로 자체" 정보가 그 도로가 지나는 읍면동 구간 수만큼 반복 저장된다(비정규화). 도로명이 변경되면 관련된 모든 구간 행을 일일이 갱신해야 하는 update anomaly가 생긴다. Address(다음 단계)가 도로명코드만으로 도로를 참조하려 할 때도 여러 행 중 하나를 임의로 골라야 하는 모호함이 생긴다 |
| `RoadName`(마스터, PK=도로명코드 소속 정보) + `RoadSegment`(구간, 도로명코드+읍면동일련번호 유니크) 분리 | "도로 자체" 정보는 `RoadName`에 1회만 저장(정규화) → update anomaly 없음. "구간" 정보만 `RoadSegment`에 저장. Address는 `RoadName`만 참조하면 되어 FK 대상이 명확해짐 | 테이블/조인이 하나 더 늘어남 |

**추천(확정): `RoadName` + `RoadSegment` 분리안.** 근거: 이는 Region 설계 때의 법정동/행정동 분리(서로 독립적인 두 엔티티 + N:M 매핑)와는 다른 패턴이지만, 적용되는 정규화 원칙은 같다 — 특정 컬럼(도로명, 사용여부 등)이 복합키 전체가 아니라 키의 일부(도로명코드)에만 함수적으로 종속되는데 이를 매 행마다 반복 저장하면 정규화 원칙(부분 함수 종속 제거, 2NF)에 위배된다. `RoadName`을 부모로, `RoadSegment`를 자식으로 분리하면 이 종속 관계를 스키마로 정확히 표현할 수 있다.

## 2. RoadSegment.읍면동코드(3자리)와 LegalRegion 연결

- 도로명 스키마의 읍면동코드(3자리)는 "법정동기준읍면동코드"라고 명시되어 있지만, 이는 법정동코드(10자리 = 시도2+시군구3+읍면동3+리2) 전체가 아니라 **읍면동 부분(3자리)만**이다.
- 같은 행의 시군구코드(5자리, PK1의 일부. 도로명코드 12자리 중 앞 5자리와 동일)와 조합하면 8자리(시군구코드5+읍면동코드3)를 얻을 수 있지만, 이는 `LegalRegion.code`(10자리)의 앞 8자리에 해당할 뿐 **리(2자리)가 빠진 값**이다.
- 즉 이 8자리로는 "읍면동 레벨까지의 근사 매칭"만 가능하고, `LegalRegion` 행 하나를 유일하게 특정할 수 없다(같은 읍면동 아래 리가 여러 개면 `LegalRegion.code.startswith(그 8자리)`가 여러 행에 매치될 수 있음).
- 따라서 **이번 스텝에서는 `LegalRegion`으로의 FK를 걸지 않는다(확정).** `RoadSegment`에는 원본 그대로 참고용 `CharField(max_length=3)`(읍면동코드)를 저장하고, 시군구코드는 `RoadName.road_code`의 앞 5자리에서 유도 가능하므로 `RoadSegment`에 별도 컬럼으로 중복 저장하지 않는다(Region 설계에서 상위 레벨 코드를 `parent`로 유도하고 별도 컬럼을 두지 않은 것과 같은 원칙).
- 8자리 근사 매칭이 필요한 조회(예: "이 도로명 구간이 속한 법정동 후보 찾기")는 이번 스텝에서 로직을 구현하지 않고, 필요해지는 시점(예: Address 적재 단계)에 애플리케이션 레벨 조회(`LegalRegion.objects.filter(code__startswith=...)`)로 처리하는 것을 원칙으로만 남겨 둔다(**추후검증** — 실제 필요성이 확인되면 별도 헬퍼 설계).

## 3. 이력·상태 컬럼 처리 방침

대상 컬럼: 사용여부, 부여사유, 변경이력사유, 변경이력정보, 효력발생일, 말소일자.

Region 설계 때의 원칙(현재 유효한 데이터 중심, 원본 이력 컬럼은 그대로 보존하되 별도 이력 테이블 정규화는 하지 않음)을 그대로 따른다(**확정**):

- 별도의 `RoadNameHistory` 같은 이력 테이블은 이번 스텝에서 만들지 않는다.
- `사용여부`(0:사용/1:미사용)는 Region의 `is_active` 관례와 맞추어 `is_active = BooleanField(default=True)`로 변환해 저장한다(확정, 원칙). 원본 코드 값과의 정확한 매핑(0/1 외 다른 값이 있는지 등)은 실제 파일로 **추후검증**한다.
- `부여사유`, `변경이력사유`(0~4, 9), `변경이력정보`(도로명코드12+읍면동일련번호2)는 해석 로직(코드값이 각각 무엇을 뜻하는지)이 아직 없으므로, **원본 그대로 보존하는 raw 필드**로 저장하고 별도로 파싱·정규화하지 않는다(확정, 원칙 — 값 해석은 추후검증).
- `효력발생일`/`말소일자`(YYYYMMDD)는 `DateField`로 변환해 저장한다(확정, 원칙). `말소일자`는 대부분의 유효 도로명에서 비어 있을 것으로 예상되어 `null=True`로 둔다. YYYYMMDD → `date` 파싱 방식(빈 문자열 처리 등)은 ETL 구현 단계의 관심사([etl-principles.md](etl-principles.md) 참고)이며 이번 설계 단계 범위 밖이다.
- 이 컬럼들은 모두 구간이 아니라 "도로 자체"에 속하는 정보이므로 `RoadName`에 둔다(§1 분리안과 일관).

## 4. 영문 컬럼 처리 방침

대상: 영문도로명, 영문시도명, 영문시군구명, 영문읍면동명.

**추천(확정): 이번 스텝에서는 저장하지 않고 보류한다.** 근거: 이 프로젝트는 한글 주소 체계를 중심으로 진행 중이며(`doc/dev-environment/environment.md`, `doc/biz-concept-gpt.md` 기준), 영문 주소는 별도의 "도로명주소 영문" 데이터가 도입되는 시점에 그 데이터를 원천으로 삼아 별도 검토하는 것이 스코프가 명확하다. 지금 영문 컬럼을 함께 저장하면 실제 영문 데이터 정합성을 검증할 방법이 없는 채로 필드만 먼저 만드는 셈이 되어, Region 설계 때 "실데이터 확인 전에는 추측성 필드를 늘리지 않는다"는 태도와도 맞지 않는다.

## 5. Address 모델의 참조 방향 (다음 단계를 위한 방향성)

> ⚠️ **정정(2026-07-28)**: 아래 판단은 "도로명주소 한글"(비정규화) 스키마만 근거로 삼았을 때의 결론이었다. 이후 "주소DB"(정규화) 원천을 실제로 확인한 결과, 도로명주소 테이블이 도로명코드뿐 아니라 읍면동일련번호도 FK로 명시하고 있다는 것이 밝혀져 이 결론은 **뒤집혔다** — Address는 `RoadName`이 아니라 `RoadSegment`를 FK로 참조한다. 상세 근거는 [address-design-proposal-v2.md](address-design-proposal-v2.md) §1 참고. `RoadName`/`RoadSegment`의 구현 자체(§6 "구현 완료")는 바뀌지 않는다 — 바뀌는 것은 Address가 어느 쪽을 참조하느냐뿐이다.

- 다음 단계인 Address 모델은 도로명코드(12자리)만으로 도로를 참조한다(구간 정보인 읍면동일련번호까지는 필요 없음). ~~(정정됨, 위 참고)~~
- 따라서 Address → `RoadName` FK만 있으면 되고, `RoadSegment`를 직접 참조할 필요는 없다(**확정, 방향성**). `RoadSegment`는 `RoadName`에 속한 구간 상세를 부가적으로 조회할 때만 쓰인다. ~~(정정됨, 위 참고)~~
- Region 설계에서 확립한 원칙과 동일하게, `RoadName`의 PK는 자연키(`road_code`)가 아니라 surrogate PK(`id`)로 두고, `road_code`는 `unique=True` 필드로 보존한다(확정) — 도로명코드 자체도 정부 배포 표준 코드로서 장기적으로 변경 이력이 생길 수 있으므로, Region의 `code` 설계와 같은 이유가 적용된다.

## 6. 예상 필드 목록

### `RoadName` (도로명 마스터)

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | Django 기본 surrogate PK | 확정 |
| `road_code` | `CharField(max_length=12)`, unique | 아니오 | 도로명코드(시군구코드5+도로명번호7). 자릿수 구성은 source-schema-reference.md §1 기준 잠정값 | 확정(원칙) / 추후검증(자릿수) |
| `name` | `CharField` | 아니오 | 도로명 | 추후검증(길이) |
| `sido_name` | `CharField` | 아니오 | 시도명 | 추후검증(길이) |
| `sigungu_name` | `CharField` | 아니오 | 시군구명 | 추후검증(길이) |
| `is_active` | `BooleanField(default=True)` | 아니오 | 사용여부(원본 0:사용/1:미사용 변환) | 확정(원칙) / 추후검증(매핑) |
| `reason_code` | `CharField` | 예 | 부여사유, 원본 그대로 보존 | 추후검증 |
| `change_history_reason` | `CharField` | 예 | 변경이력사유(0~4, 9), 원본 코드값 그대로 | 확정(보존 원칙) / 추후검증(해석) |
| `change_history_info` | `CharField(max_length=14)` | 예 | 변경이력정보(도로명코드12+읍면동일련번호2), 참고용 raw | 확정(보존 원칙) |
| `effective_date` | `DateField` | 예 | 효력발생일(원본 YYYYMMDD) | 확정(원칙) / 추후검증(파싱) |
| `abolished_date` | `DateField` | 예 | 말소일자(원본 YYYYMMDD) | 확정(원칙) / 추후검증(파싱) |
| `created_at` / `updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |
| (보류) 영문도로명/영문시도명/영문시군구명 | - | - | §4 참고, 이번 단계 미포함 | 보류 |

### `RoadSegment` (도로명이 지나는 읍면동 구간)

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | Django 기본 surrogate PK | 확정 |
| `road` | `ForeignKey(RoadName)`, `on_delete=CASCADE`, `related_name='segments'` | 아니오 | 소속 도로명 | 확정 |
| `segment_no` | `CharField(max_length=2)` | 아니오 | 읍면동일련번호. `road`와 조합해 유니크 | 추후검증(0 패딩 여부) |
| `eupmyeondong_type` | `CharField`, choices(0:읍면/1:동/2:미부여) | 아니오 | 읍면동구분 | 추후검증(TextChoices로 제약할지) |
| `legal_eupmyeondong_code` | `CharField(max_length=3)` | 예 | 읍면동코드(법정동기준). §2 근거로 `LegalRegion` FK 없이 참고용으로만 저장 | 확정(FK 미설정 원칙) |
| `eupmyeondong_name` | `CharField` | 예 | 읍면동명(읍면동구분이 "미부여"인 경우 비어 있을 수 있음) | 추후검증 |
| `start_basic_no` | `CharField(max_length=10)` | 예 | 도로구간의 시작지점 기초번호 | 추후검증(숫자화 여부) |
| `end_basic_no` | `CharField(max_length=10)` | 예 | 도로구간 끝지점 기초번호 | 추후검증(숫자화 여부) |
| `created_at` / `updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |

`(road, segment_no)` 조합에 `UniqueConstraint`를 둔다(확정, Region의 `RegionMapping`과 동일한 방식 재사용).

## 범위 밖 사항 (다음 단계 이후)

- 실제 `models.py` 구현/마이그레이션 (사용자 승인 후 별도 스텝)
- 건물DB "도로명코드" 탭(source-schema-reference.md §2)과의 관계 — Building 설계 시 재검토
- `legal_eupmyeondong_code` 기반 `LegalRegion` 근사 매칭 조회 로직의 실제 구현
- Address 모델의 실제 FK 구현
- 영문 도로명 데이터 도입 시의 필드 추가

---

## 구현 완료 (2026-07-28)

`address/models.py`에 `RoadName`/`RoadSegment`로 구현했다. 구현 지시에서 아래 사항을 명시적으로 재확인/보완했다.

### 사전 재검토: 시도명/시군구명 배치 확인

구현 지시에서 "시도명/시군구명이 RoadSegment가 아니라 RoadName에 속해야 한다"는 재검토를 요청받았다. §6 예상 필드 목록을 다시 확인한 결과, **본 설계안 작성 시점부터 이미 `sido_name`/`sigungu_name`은 `RoadSegment`가 아니라 `RoadName` 테이블에 배치되어 있었다** — 즉 잘못 배치된 적이 없어 옮길 필요가 없었다. §1의 분리 근거(2NF, 도로명코드에만 종속되는 컬럼은 매 구간 행마다 반복 저장하지 않음)가 애초에 시도명/시군구명에도 일관되게 적용되어 있었음을 재확인했다.

### 설계안 대비 배치 변경: `change_history_reason`/`change_history_info`

재검토 대상은 아니었지만, 구현 지시의 필드 목록에서 이 두 컬럼이 §6 설계안(`RoadName`에 배치)과 다르게 **`RoadSegment`로 이동**되어 지시되었다. 이 변경은 타당하다고 판단해 지시대로 구현했다 — `변경이력정보`의 원본 구조 자체가 "도로명코드(12)+읍면동일련번호(2)"로, 도로 전체가 아니라 **특정 구간의 직전 상태를 가리키는 식별자**이기 때문에 구간 단위 정보인 `RoadSegment`에 두는 것이 §1의 정규화 논리(컬럼이 실제로 종속되는 키 단위에 맞는 테이블에 둔다)에 더 부합한다.

### 설계안 대비 필드 대응표 — `RoadName`

| 설계안 필드 | 구현 필드 | 비고 |
|---|---|---|
| `id` | `id` | 변경 없음(Django 기본) |
| `road_code` (CharField(12), unique) | `code = CharField(max_length=12, unique=True)` | 필드명 단순화(`code`) |
| `name` | `name = CharField(max_length=80)` | 길이 확정(80) |
| `sido_name` | `sido_name = CharField(max_length=40)` | 길이 확정(40). 배치 재확인 결과 변경 없음(위 참고) |
| `sigungu_name` | `sigungu_name = CharField(max_length=40)` | 길이 확정(40). 배치 재확인 결과 변경 없음 |
| `is_active` | `is_active = BooleanField(default=True)` | 변경 없음 |
| `reason_code` | `grant_reason = TextField(blank=True)` | 필드명 변경(`grant_reason`) + 타입 변경(`CharField`→`TextField`, 부여사유 텍스트 길이가 불확실하므로) |
| `change_history_reason` | *(RoadSegment로 이동)* | 위 "배치 변경" 참고 |
| `change_history_info` | *(RoadSegment로 이동)* | 위 "배치 변경" 참고 |
| `effective_date` | `effective_date = DateField(null=True, blank=True)` | 변경 없음 |
| `abolished_date` | `abolished_date = DateField(null=True, blank=True)` | 변경 없음 |
| `created_at`/`updated_at` | 동일 | 변경 없음 |
| (설계안에 없던 항목) | `Meta.ordering = ['code']` | Region 관례 재사용. `code`에는 별도 `Index`를 추가하지 않았다 — `unique=True`가 이미 고유 인덱스를 생성하므로(Region의 `code` 처리와 동일 원칙) |

### 설계안 대비 필드 대응표 — `RoadSegment`

| 설계안 필드 | 구현 필드 | 비고 |
|---|---|---|
| `id` | `id` | 변경 없음 |
| `road` (FK RoadName, CASCADE) | `road_name = ForeignKey(RoadName, on_delete=CASCADE, related_name='segments')` | 필드명을 `road_name`으로 변경 — `RegionMapping.legal_region`/`administrative_region`처럼 "FK 필드명 = 참조 모델명의 snake_case" 관례를 따름 |
| `segment_no` | `segment_no = CharField(max_length=2)` | 변경 없음 |
| `eupmyeondong_type` (CharField, choices) | `emd_division = IntegerField(choices=EmdDivision.choices)` | 필드명 축약(`emd_division`) + 타입 변경(`CharField`→`IntegerField`). 원본 코드값(0/1/2)이 숫자이므로 `IntegerChoices`(`EmdDivision`)로 제약하는 것이 원본 표현에 더 가깝다고 판단 |
| `legal_eupmyeondong_code` | `emd_code = CharField(max_length=3, blank=True)` | 필드명 축약(`emd_code`). `LegalRegion` FK는 설계안 근거(§2, 8자리/10자리 불일치) 그대로 걸지 않음 |
| `eupmyeondong_name` | `emd_name = CharField(max_length=40, blank=True)` | 필드명 축약(`emd_name`), 길이 확정(40) |
| `start_basic_no` | `road_range_start = CharField(max_length=10, blank=True)` | 필드명 변경 |
| `end_basic_no` | `road_range_end = CharField(max_length=10, blank=True)` | 필드명 변경 |
| (RoadName에서 이동) | `change_history_reason = CharField(max_length=1, choices=RoadChangeHistoryReason.choices, blank=True)` | 위 "배치 변경" 참고. 원본 코드값(0~4, 9)의 정확한 의미는 아직 확보하지 못해 `RoadChangeHistoryReason`(`TextChoices`)에 코드값만 나열하고 라벨은 자리표시자(`"사유코드 N"`)로 두었다 — 실제 의미는 source-schema-reference.md 기준 추후검증 |
| (RoadName에서 이동) | `change_history_info = CharField(max_length=14, blank=True)` | 위 "배치 변경" 참고, 원본 그대로 보존(파싱 없음) |
| `created_at`/`updated_at` | 동일 | 변경 없음 |
| (설계안에 없던 항목) | `Meta.indexes = [Index(fields=['emd_code'])]` | `emd_code`는 unique가 아니므로(§2 근사 매칭용) 조회 빈도를 고려해 명시적 인덱스 추가. `road_name`은 Django `ForeignKey`가 기본 인덱스를 생성하므로 중복 인덱스를 추가하지 않았다 |
| `unique_together`/`UniqueConstraint` 권고 | `Meta.constraints = [UniqueConstraint(fields=['road_name', 'segment_no'], name='unique_road_name_segment_no')]` | Region의 `RegionMapping`과 동일한 방식(`UniqueConstraint`) 재사용 |

null 허용에 대해서도 한 가지 원칙을 적용했다: 설계안 §6 표에서 "null 허용: 예"로 표시된 CharField 계열 컬럼(`legal_eupmyeondong_code`, `eupmyeondong_name`, `start_basic_no`, `end_basic_no` 등)은 실제 구현에서 `null=True`가 아니라 **`blank=True`(빈 문자열 허용)**로 구현했다. Django에서 문자열 기반 필드(`CharField`/`TextField`)에는 `null=True`를 쓰지 않고 `blank=True`만 사용하는 것이 표준 관례이며(값이 없으면 `NULL`과 빈 문자열이라는 두 가지 "없음" 상태가 공존하는 것을 피함), 기존 Region 모델 구현에서도 이 관례를 따랐다.

### admin.py 등록

- `RoadNameAdmin`: `list_display`(code/name/sido_name/sigungu_name/is_active), `list_filter`(is_active), `search_fields`(code, name)
- `RoadSegmentAdmin`: `list_display`(road_name/segment_no/emd_division/emd_code/emd_name), `list_filter`(emd_division), `search_fields`(road_name__code, road_name__name, emd_code, emd_name) — 도로 소속과 무관하게 구간을 직접 검색/필터링할 수 있도록 별도 등록
- `RoadSegmentInline`(`TabularInline`)을 `RoadNameAdmin.inlines`에 추가 — 하나의 도로명이 지나는 여러 읍면동 구간을 도로명 상세 화면에서 바로 확인/편집할 수 있게 함. 독립 등록과 인라인을 함께 둔 이유: 인라인은 "이 도로가 지나는 구간 목록" 조회에, 독립 등록은 "이 읍면동코드를 지나는 도로 찾기" 같은 구간 중심 조회에 각각 쓰인다

### 검증

- `manage.py check` — 이상 없음
- `manage.py makemigrations address` — `address/migrations/0002_roadname_roadsegment.py` 생성(모델 2종 + `RoadSegment.emd_code` 인덱스 1개 + `(road_name, segment_no)` unique 제약 1개)
- `manage.py migrate` — 정상 적용
- `manage.py test address` — 13개 테스트 전부 통과(Region 8개 + Road 5개: `RoadName` 생성/`code` unique 제약, `RoadSegment` 생성/`(road_name, segment_no)` unique 제약/하나의 `RoadName`에 여러 `RoadSegment` 연결)
- `manage.py makemigrations --check --dry-run` — `No changes detected` (모델과 마이그레이션 상태 일치)
