# Building(건물) 모델 설계안 — Phase A (설계, 미구현)

이 문서는 `address` 앱의 네 번째 실제 모델인 Building(건물) 설계안이다. **아직 코드/마이그레이션은 작성하지 않는다.** 사용자 승인 후 별도 스텝에서 `address/models.py`에 실제 구현한다.

이번 설계는 [source-schema-reference.md](source-schema-reference.md) §11(건물DB "건물정보" 탭, 31개 컬럼, 사용자 제공 실제 화면 캡처 기준 확정)을 원천으로 하고, Region/Road/Address에서 확립한 설계 원칙(surrogate PK + 자연키는 unique 필드로 보존, FK로 얻을 수 있는 값은 중복 저장하지 않음, 이력은 별도 정규화하지 않고 원본 컬럼만 보존, 매칭이 불확실한 관계엔 FK를 강제하지 않음)을 일관되게 적용한다. 웹 검색·스크래핑은 사용하지 않았다. 아래 각 항목에는 **확정**과 **추후검증** 표시를 붙인다.

## 전제

- 건물DB는 "도로명코드"/"건물정보"/"관련지번" 3개 탭으로 구성된다.
  - "도로명코드" 탭(§2, 20컬럼): §1 도로명 스키마와 완전히 동일한 구조 — 건물DB 다운로드에 참조용으로 같이 묶여 나오는 것일 뿐, 이미 구현된 `RoadName`/`RoadSegment`를 그대로 쓴다. 새 모델 불필요(확정).
  - "건물정보" 탭(§11, 31컬럼): Building 모델의 1차 원천.
  - "관련지번" 탭(§12, 14컬럼): 6개 컬럼만 확인되었고 건물관리번호가 없어 "도로명주소 그룹" 단위로 지번이 연결되는 것으로 추정되나, 이번 스텝 범위 밖이다 — 모델 설계 없이 source-schema-reference.md에 TODO로만 남겨 둔다(확정, 범위 제한).
- §11의 법정동코드(10)는 Address 때와 동일하게 `LegalRegion.code`(10자리)와 완전히 일치한다.
- §11의 도로명코드(12)+읍면동일련번호(2)는 이미 구현된 `RoadSegment`의 업무키(`road_name`+`segment_no`)와 정확히 같은 조합이다.
- §11에는 §8(주소DB "도로명주소")의 관리번호 같은, Address를 직접 가리키는 컬럼이 없다. 대신 도로명코드+읍면동일련번호+지하여부+건물본번+건물부번 조합을 갖는데, 이는 정확히 Address의 위치 식별 조합(`road_segment`+`is_underground`+`building_main_no`+`building_sub_no`)과 동일하다 — 이 관계를 어떻게 표현할지가 이번 설계의 핵심 검토 대상이다(§2).

## 1. PK 전략 — 유지

Region/Road/Address와 동일한 논리를 그대로 적용한다(**확정**). §11의 이동사유코드가 5가지 값(31:신규/34:변동/63:폐지/72:건물군내일부건물폐지/73:건물군내일부건물생성)을 갖는다는 것 자체가, Address(3가지 값)보다도 더 세분화된 생명주기가 있다는 증거다 — 자연키를 PK로 쓰면 안 되는 이유가 이번엔 더 명확하다. `building_mgmt_no = CharField(max_length=25, unique=True)`로 확정.

## 2. Address와의 관계 표현 — 소프트 링크 vs 하드 FK

| 방식 | 장점 | 단점 |
|---|---|---|
| (a) 소프트 링크 — `Building`에 `road_segment`/`is_underground`/`building_main_no`/`building_sub_no`만 두고, `Address`로의 FK 컬럼은 두지 않음 | 원본 데이터 구조를 그대로 반영한다(원본에 Building→Address를 가리키는 컬럼이 애초에 없다). Building 적재가 Address 적재 순서에 의존하지 않는다(ETL 결합도 낮음). "매칭되는 Address가 정말 항상 존재하는지" 검증되지 않은 상태에서 무리하게 FK를 강제하지 않아, 매칭 실패 사례가 있어도 Building 적재 자체는 막히지 않는다 | 조회 시 4개 컬럼 일치로 조인해야 해 쿼리가 무겁고 실수하기 쉽다. 이 4개 컬럼 조합이 Address 쪽에서 유일함이 DB로 보장되지 않으므로(Address에 이 4개 필드 조합의 unique 제약이 없음), 매칭이 1:1이 아니라 1:N이 될 가능성도 있다 |
| (b) ETL 시점 정규화 — 적재 시점에 Address를 먼저 조회해 `Building.address` FK를 명시적으로 채워 넣음 | 조인 없이 `building.address`로 바로 접근 가능. DB 레벨 참조무결성 확보 | Address가 먼저 적재되어 있어야 Building을 적재할 수 있는 순서 의존성이 생긴다. "매칭되는 Address가 항상 존재한다"는, 아직 실데이터로 검증되지 않은 전제를 강제하는 셈이다 — 예외(매칭 안 되는 Building)가 실제로 있으면 FK를 nullable로 열어야 하고, 그러면 하드 FK의 장점(항상 채워져 있다는 보장)이 반쯤 무색해진다 |

**추천(확정, 이번 단계 한정): (a) 소프트 링크.** 근거:

- 이 프로젝트가 이미 다른 곳에서도 "매칭이 실데이터로 검증되지 않은 관계엔 FK를 강제하지 않는다"는 원칙을 일관되게 지켜 왔다(Road의 `legal_eupmyeondong_code`, Address의 `administrative_dong_code` — 둘 다 참고용 필드로만 두고 FK를 걸지 않음). 이번 경우도 성격이 같다: 매칭 조건 자체는 명확하지만(4개 컬럼), "항상 매칭되는 Address 행이 존재하는가"는 실데이터 없이는 확정할 수 없는 가정이다.
- `doc/design/erd-and-manual-viewer-reference.md`가 분석한 sibling 프로젝트(theAddress)도 DB에 FK 제약이 없이 값만 일치시키는 관계를 "소프트 링크"로 명시적으로 문서화하는 관례를 갖고 있다 — 이번 케이스도 원본 데이터 자체가 그런 소프트 링크 구조이므로, 같은 방식으로 다루는 것이 이 프로젝트가 이미 참고하기로 한 선례와 일관된다.
- 되돌리기 쉬운 방향으로 결정한다: 지금 하드 FK를 걸었다가 나중에 예외 사례가 발견되면 nullable로 완화해야 하지만, 지금 소프트 링크로 시작했다가 나중에 매칭이 항상 성립함이 실데이터로 확인되면 그때 hard FK(가능하면 `on_delete=SET_NULL`인 nullable FK)로 전환하는 마이그레이션을 추가하면 된다 — 위험이 더 적은 순서다.

**TODO(추후검증, 이번 스텝에서 확정하지 않음)**: `road_segment`+`is_underground`+`building_main_no`+`building_sub_no` 조합으로 Address를 조회했을 때 (1) 항상 매칭되는 Address가 존재하는지, (2) 매칭 결과가 항상 유일한지(1건인지) — 실제 적재 데이터로 검증 필요. 검증되면 이후 스텝에서 하드 FK 전환을 재검토한다.

## 3. 법정동코드 — `LegalRegion` FK — 유지

Address §2(v2)와 동일한 근거(10자리 완전 일치)로 실제 FK를 건다(**확정**). `legal_region = ForeignKey(LegalRegion, on_delete=PROTECT)`. FK가 있으므로 시도명/시군구명/법정읍면동명/법정리명은 원본 그대로 중복 저장하지 않는다(확정, 비저장 원칙) — 시도명/시군구명은 `road_segment.road_name`을 통해, 법정읍면동명/법정리명은 `legal_region` 계층을 통해 조회 가능(Address/AddressJibun과 동일 원칙).

## 4. 도로명코드+읍면동일련번호 — `RoadSegment` FK — 유지

Address에서 이미 확정된 방향과 동일하게 `road_segment = ForeignKey(RoadSegment, on_delete=PROTECT)`(**확정**). 도로명코드(part of FK)와 도로명(`road_segment.road_name.name`으로 조회 가능)은 별도로 저장하지 않는다.

## 5. 행정동코드/행정동명 — 참고용, FK 없음 — 유지

Road/Address와 동일한 원칙(**확정**). `administrative_region_code = CharField(max_length=10, blank=True)`, `administrative_region_name = CharField(max_length=20, blank=True)`. 길이도 Address의 `AddressAdditionalInfo`와 동일(10/20)하게 확인되어 일관성이 있다.

## 6. 이력·상태 컬럼 처리 방침 — 유지, 값 해석은 확장

Region/Road/Address의 원칙(현재 유효한 데이터 중심, 원본 이력 컬럼은 그대로 보존, 별도 이력 테이블 없음)을 그대로 따른다(**확정**).

- `change_reason_code`(이동사유코드, 31/34/63/72/73)는 Address의 `ChangeReasonCode`(3값)와 앞 3개 값(31:신규/34:변동/63:폐지)이 겹치지만, Building 고유의 2개 값(72:건물군내일부건물폐지, 73:건물군내일부건물생성 — 아파트 단지처럼 여러 동이 한 그룹을 이루는 건물군 내에서 개별 동만 폐지/생성되는 경우)이 추가로 있다. Address의 `ChangeReasonCode`를 재사용하지 않고 Building 전용 `BuildingChangeReasonCode(TextChoices)`를 별도로 정의한다(확정, 원칙 — 값 집합이 다르므로).
- `is_active` 파생 필드(확정, 원칙, Region/Road/Address와 동일 관례): `change_reason_code`가 63(폐지) 또는 72(건물군내일부건물폐지)이면 `False`, 그 외(31/34/73)는 `True`로 매핑한다 — 72도 해당 건물 레코드 자체가 없어지는 경우이므로 63과 같은 취급이 합리적이라고 판단했다(**추후검증** — 실데이터로 이 판단이 맞는지 확인 필요).
- `notice_date`(고시일자) → `DateField(null=True)`(확정, 원칙).
- `previous_road_address`(변동전도로명주소, 25자, NULL 가능) → Address의 `previous_road_address`와 똑같은 패턴(길이도 25자로 관리번호와 동일) — 이전 레코드의 관리번호를 가리키는 포인터일 가능성이 있다는 동일한 관찰을 적용한다(원본 그대로 raw 보존, FK 없음, 추후검증).

## 7. 2015.8.1 이후 미제공 컬럼 — `AddressAdditionalInfo`와 동일 예외 적용

`postal_serial_no`(우편일련번호)와 `mass_delivery_place_name`(다량배달처명)은 "2015.8.1 이후 NULL"이라는 동일한 배경이 있으므로, `AddressAdditionalInfo`에서 이미 적용한 것과 같은 의도적 예외를 그대로 적용한다(**확정**) — 이 프로젝트의 일반 원칙(CharField에 `null=True`를 쓰지 않고 `blank=True`만 쓴다)의 예외로, "빈 문자열"이 아니라 "그 시점 이후 데이터 자체가 생산되지 않음"이라는 구조적으로 다른 의미이기 때문이다. `postal_serial_no = CharField(max_length=3, null=True, blank=True)`, `mass_delivery_place_name = CharField(max_length=40, null=True, blank=True)`.

## 8. 우편번호/기초구역번호 — 같은 모델 안에 공존(명명 충돌 없음)

§11에는 우편번호(5)와 기초구역번호(5)가 **같은 테이블 안에** 별도 컬럼으로 존재한다 — Address에서 `postal_code`(→`AddressAdditionalInfo`)와 `basic_area_no`(→`Address`)로 서로 다른 테이블에 나눠 저장했던 것과 같은 두 개념이, 이번엔 한 모델 안에 함께 있다. Address/AddressAdditionalInfo에서 확정한 필드명 관례를 그대로 재사용해 `postal_code`(우편번호)와 `basic_area_no`(기초구역번호)로 명명한다(**확정**) — 같은 모델 안이라 명명 충돌 자체가 발생하지 않으며, Address 쪽 필드명과 의미가 일관되게 대응되어 오히려 가독성에 도움이 된다.

## 9. 지하여부 — Address와 같은 코드 체계 재사용

§11의 지하여부(0:지상/1:지하/2:공중/3:수상)는 Address의 `UndergroundType`(§8 기준, 4값)과 값 집합이 완전히 같다(**확정**). 구현 시 `Address.UndergroundType`을 그대로 참조해서 쓸지, 모듈 레벨로 끌어올려 공유할지는 Phase B(구현) 스텝에서 결정한다(추후검증 — 설계 자체를 막는 문제는 아님).

## 10. 예상 필드 목록

| 필드명 | 타입 | null 허용 | 설명 | 상태 |
|---|---|---|---|---|
| `id` | `BigAutoField` (PK) | 아니오 | surrogate PK | 확정 |
| `building_mgmt_no` | `CharField(max_length=25)`, unique | 아니오 | 건물관리번호 | 확정(원본 스키마 기준) |
| `legal_region` | `ForeignKey(LegalRegion)`, `on_delete=PROTECT` | 아니오 | 법정동코드(10) 기준 연결 | 확정 |
| `road_segment` | `ForeignKey(RoadSegment)`, `on_delete=PROTECT` | 아니오 | 도로명코드+읍면동일련번호 기준 연결 | 확정 |
| `is_mountain` | `BooleanField(default=False)` | 아니오 | 산여부 | 확정(원칙) |
| `jibun_main_no`/`jibun_sub_no` | `CharField(max_length=4)` | 예(sub) | 지번본번/지번부번 | 추후검증 |
| `is_underground` | `IntegerField`, choices(Address의 `UndergroundType`과 동일 4값) | 아니오 | 지하여부 | 확정(원칙) / 추후검증(클래스 공유 방식) |
| `building_main_no`/`building_sub_no` | `CharField(max_length=5)` | 예(sub) | 건물본번/건물부번 | 추후검증 |
| `building_register_name` | `CharField(max_length=40)` | 예 | 건축물대장건물명 | 추후검증 |
| `detail_building_name` | `CharField(max_length=100)` | 예 | 상세건물명 | 추후검증 |
| `administrative_region_code` | `CharField(max_length=10)` | 예 | 행정동코드(참고용, FK 없음) | 확정(FK 미설정 원칙) |
| `administrative_region_name` | `CharField(max_length=20)` | 예 | 행정동명(참고용) | 확정(FK 미설정 원칙) |
| `postal_code` | `CharField(max_length=5)` | 예 | 우편번호 | 확정(명명, §8 참고) / 추후검증(값) |
| `postal_serial_no` | `CharField(max_length=3)` | 예(`null=True`) | 우편일련번호, 2015.8.1 이후 미제공 | 확정(예외 원칙) |
| `mass_delivery_place_name` | `CharField(max_length=40)` | 예(`null=True`) | 다량배달처명, 2015.8.1 이후 미제공 | 확정(예외 원칙) |
| `change_reason_code` | `CharField(max_length=2)`, choices(`BuildingChangeReasonCode`: 31/34/63/72/73) | 예 | 이동사유코드 | 확정(원칙) |
| `is_active` | `BooleanField(default=True)` | 아니오 | `change_reason_code`(63/72) 기반 파생 편의 필드 | 확정(원칙) / 추후검증(72 처리 판단) |
| `notice_date` | `DateField` | 예 | 고시일자 | 확정(원칙) |
| `previous_road_address` | `CharField(max_length=25)` | 예 | 변동전도로명주소, 관리번호 포인터일 가능성 | 확정(보존 원칙) / 추후검증(포인터 여부) |
| `sigungu_building_name` | `CharField(max_length=40)` | 예 | 시군구용건물명 | 추후검증 |
| `is_apartment_complex` | `BooleanField(default=False)` | 아니오 | 공동주택여부 | 확정(원칙) |
| `basic_area_no` | `CharField(max_length=5)` | 예 | 기초구역번호 | 확정(명명, §8 참고) / 추후검증(값) |
| `has_detail_address` | `BooleanField(default=False)` | 아니오 | 상세주소여부 | 확정(원칙) |
| `remark_1`/`remark_2` | `CharField(max_length=15)` | 예 | 비고1/비고2 | 추후검증 |
| `created_at`/`updated_at` | `DateTimeField` | 아니오 | 생성/수정 일시 | 확정 |
| (필드 없음) `address` FK | - | - | §2 참고. 이번 단계에서는 소프트 링크로 남기고 FK를 두지 않는다 | 확정(비보유 원칙, 이번 단계 한정) |
| (중복 저장 안 함) 시도명/시군구명/법정읍면동명/법정리명/도로명코드/도로명 | - | - | `road_segment`/`legal_region` FK로 대체 | 확정(비저장 원칙) |

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 `models.py` 구현/마이그레이션~~ — 완료(아래 "구현 완료" 참고)
- `road_segment`+`is_underground`+`building_main_no`+`building_sub_no` 조합의 Address 매칭이 항상 성립·유일한지 실데이터 검증, 검증되면 하드 FK 전환 재검토(§2)
- `BuildingRelatedJibun` 등 "관련지번" 탭(§12) 기반 모델 — 나머지 8개 컬럼 확보 및 "도로명주소 그룹 단위" 관찰의 실데이터 검증 먼저 필요
- BuildingUnit, DetailAddress 모델
- 주소 문자열 조합(표기 규칙) 로직
- 원천 데이터 다운로드/파싱/인코딩 변환 등 실제 ETL 코드

---

## 구현 완료 (2026-07-28)

`address/models.py`에 `Building`으로 구현했다. 설계안 §10(26개 필드 + FK 2개)을 그대로 따랐고, 승인 지시에 "추가 보완 사항 없음"이라고 명시된 대로 별도 변경 없이 구현했다. 아래는 설계안·구현 지시 대비 실제 구현에서 확정한 세부 사항이다.

### 필드 대응 및 세부 결정

- 필드 구성은 설계안 §10과 구현 지시가 거의 동일했고, 그대로 반영했다. 다만 `is_active`는 구현 지시의 나열 목록엔 없었으나 설계안 §10에는 있었다 — Address Phase B 때와 같은 이유("설계안 그대로 구현", 승인 지시가 "추가 보완 사항 없음"이라고 명시)로 포함했다.
- `remark1`/`remark2`(밑줄 없음)는 구현 지시의 표기를 그대로 따랐다 — 설계안 §10은 `remark_1`/`remark_2`(밑줄 있음)로 적었으나 이번 구현 지시가 밑줄 없는 이름을 명시적으로 지정했다.
- `is_underground`는 설계안 §9에서 남겨 둔 "Address.UndergroundType을 그대로 참조할지, 모듈 레벨로 끌어올릴지" 질문을 **재사용(참조) 쪽으로 결정**했다 — `choices=Address.UndergroundType.choices`로 `Address`에 이미 정의된 클래스를 그대로 가져다 썼다(중복 정의하지 않음, DRY). `Building`이 `Address`보다 뒤에 정의되어 있어 참조에 문제가 없다.
- `change_reason_code`는 Building 전용 `ChangeReasonCode`(31/34/63/72/73)를 새로 정의했다(설계안 §6 판단 그대로) — `Address.ChangeReasonCode`(3값)와 값 집합이 달라 재사용하지 않는다.
- `road_segment`, `is_underground`, `building_main_no`, `building_sub_no` 4개 필드 모두에 "Address와의 소프트 링크 매칭 키"라는 `help_text`를 남겼고, 모델 docstring에도 이 4개 조합이 소프트 링크 매칭 키라는 점과 하드 FK를 두지 않은 이유를 명시했다.
- `Meta.indexes`에 설계안/구현 지시가 예시로 든 `building_mgmt_no`(이미 `unique=True`가 인덱스를 생성)와 `legal_region`/`road_segment`(이미 `ForeignKey`가 자동 인덱스를 생성) 각각의 단독 인덱스는 Region/Road/Address와 동일한 원칙에 따라 추가하지 않았다. 대신 `is_active` 인덱스에 더해, **`matching_addresses()`가 실제로 필터링하는 4개 컬럼(`road_segment`+`is_underground`+`building_main_no`+`building_sub_no`) 조합에 대한 복합 인덱스**(`building_address_softlink_idx`)를 새로 추가했다 — 이 조합은 개별 필드 인덱스만으로는 커버되지 않고, 소프트 링크 조회가 이 프로젝트의 핵심 조회 패턴 중 하나이므로 실익이 명확하다고 판단했다(설계안에는 없던 항목, 구현 시 판단).

### 소프트 링크 편의 메서드

`Building.matching_addresses(self)`(인스턴스 메서드, `QuerySet[Address]` 반환)를 구현했다:

```python
def matching_addresses(self):
    return Address.objects.filter(
        road_segment=self.road_segment,
        is_underground=self.is_underground,
        building_main_no=self.building_main_no,
        building_sub_no=self.building_sub_no,
    )
```

- 단일 값(`Optional[Address]`)이 아니라 `QuerySet`을 반환하도록 설계했다 — 매칭이 항상 유일함이 실데이터로 검증되지 않았다는 §2의 TODO를 그대로 반영해, 0건·1건·여러 건 어떤 경우도 호출자가 명시적으로 처리하게 만드는 것이 안전하다고 판단했다(임의로 `.first()`를 골라 조용히 잘못된 매칭을 반환하는 위험을 피함).
- docstring에 하드 FK가 아니라는 점과 위 이유를 명시했다.
- 매니저 메서드가 아니라 인스턴스 메서드로 구현했다 — "이 건물에 매칭되는 주소"라는 질의 자체가 특정 `Building` 인스턴스를 전제로 하므로, `Building.objects`에 커스텀 매니저를 얹는 것보다 인스턴스 메서드가 더 직접적이라고 판단했다.

### admin.py 등록

`BuildingAdmin`: `list_display`(building_mgmt_no/legal_region/road_segment/building_main_no/building_sub_no/is_apartment_complex), `list_filter`(is_underground/is_apartment_complex/change_reason_code), `search_fields`(building_mgmt_no/building_register_name/detail_building_name) — 구현 지시 그대로.

### 검증

- `manage.py check` — 이상 없음
- `manage.py makemigrations address` — `address/migrations/0005_building.py` 생성(모델 1종 + 인덱스 2개(`is_active`, 소프트 링크 복합 인덱스))
- `manage.py migrate` — 정상 적용
- `manage.py test address` — **26개 테스트 전부 통과**(기존 21 + 신규 Building 5: 생성/`building_mgmt_no` unique 제약/`legal_region`·`road_segment` FK 조회/`matching_addresses()` 매칭 있음·없음 각각). `matching_addresses()` 테스트는 실제로 4개 필드가 일치하는 `Address`가 있을 때 정확히 그 주소를 찾는지, 일치하는 `Address`가 없을 때 빈 결과를 반환하는지를 각각 검증했다
- `manage.py makemigrations --check --dry-run` — `No changes detected`(모델과 마이그레이션 상태 일치)
