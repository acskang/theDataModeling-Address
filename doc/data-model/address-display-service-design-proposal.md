# 도로명주소 표시 서비스 설계안 — Phase A (설계, 미구현)

이 문서는 [source-schema-reference.md §13](source-schema-reference.md)에 기록한 행안부 "붙임1" 표기 규칙을, 이 프로젝트가 실제로 쓰는 정규화 모델(`Address`/`AddressJibun`/`AddressAdditionalInfo`/`RoadSegment`/`RoadName`/`LegalRegion`)에서 어떻게 조합할지의 설계안이다. **아직 `services.py` 등 실제 코드는 작성하지 않는다.**

## 1. 핵심 문제 — 붙임1 규칙은 비정규화 스키마(§6) 전제로 쓰여 있다

붙임1 규칙 1/2번("법정리명이 NULL인지")은 §6("도로명주소 한글") 기준으로 쓰여 있다 — §6은 법정읍면동명(#9)과 법정리명(#10)이 **한 행에 독립된 두 컬럼으로 나란히** 존재해서, 그 행의 법정리명 컬럼이 비어 있는지만 보면 됐다. 하지만 이 프로젝트는 §8~§10(정규화 4테이블)을 1차 원천으로 쓰고, 법정동/법정리 정보는 `AddressJibun.legal_region` FK 하나로만 연결된다(대표지번, `is_representative=True`) — "그 주소의 법정동코드가 가리키는 `LegalRegion`이 리(RI) 레벨 노드인가, 읍/면/동(EMD) 레벨 노드인가"를 대신 물어야 한다.

### 1.1 "법정리명 NULL 여부" → `LegalRegion.level` 재사용으로 판단 가능 (신규 필드 불필요)

`address-domain-draft.md`/`region-design-proposal.md` 당시 결정대로, `LegalRegion`은 자기참조 `parent` + `level`(`RegionLevel`: `SIDO`/`SIGUNGU`/`EMD`/`RI`) 하이브리드 계층이다. 대표지번의 `legal_region`이 가리키는 노드는 그 주소의 10자리 법정동코드가 실제로 매칭되는 **가장 구체적인(leaf) 노드**이므로:

- `legal_region.level == RegionLevel.RI` → 그 주소엔 법정리가 **있다**(§6 기준 "법정리명 NOT NULL"과 동치) — 본문에 넣을 읍/면 이름은 `legal_region.parent.name`(리의 상위 EMD 노드), 참고항목에 넣을 이름은 `legal_region.name`(리 자신).
- `legal_region.level == RegionLevel.EMD` → 법정리가 **없다**(§6 기준 "법정리명 NULL"과 동치) — 본문엔 읍면동을 아예 넣지 않고, 참고항목에 `legal_region.name`(동/읍/면 자신)을 넣는다.

이 방식은 새 필드를 추가하지 않고 이미 있는 `level` enum을 재사용한다 — Building 스텝의 `is_underground`가 `Address.UndergroundType`을 재사용한 것과 같은 DRY 원칙이다. `legal_region.level`이 이 두 값(`RI`/`EMD`) 외의 것(`SIDO`/`SIGUNGU`)일 가능성은 없다고 본다 — 대표지번의 법정동코드는 10자리 전체가 채워진 값이라 §9/region-design-proposal.md의 코드 구조상 항상 EMD 또는 RI 레벨로 귀결된다.

**전제조건(TODO, 미검증)**: 이 판단은 `legal_region.parent` 체인이 실제로 "리 → 그 리를 포함하는 읍/면" 관계로 정확히 채워져 있다는 가정에 의존한다. Region 설계 당시 계층 구조(자기참조 FK)는 마련됐지만, `LegalRegion` 실데이터는 (아래 §4에서 다루듯) 아직 전혀 적재되지 않았다 — 이 가정은 실데이터 확보 전까지 검증되지 않는다.

## 2. 서비스 위치와 형태

| 위치 후보 | 장점 | 단점 |
|---|---|---|
| `address/utils.py` | - | 이 로직은 Address/AddressJibun/AddressAdditionalInfo/RoadSegment/RoadName/LegalRegion 6개 모델을 가로지르는 **도메인 조합 로직**이다 — utils는 보통 도메인과 무관한 범용 헬퍼(문자열/날짜 처리 등)용으로 구분해 두는 것이 Django 관례에 더 맞고, 도메인 로직을 섞으면 나중에 "utils에 뭐가 들어있는지" 예측이 어려워진다 |
| **`address/services.py`(신규, 추천)** | 여러 모델을 조합하는 비즈니스 로직을 모델/뷰와 분리해 두는 Django 관례("fat model, thin view"에서 모델 하나로 감당 안 되는 교차 조합 로직의 통상적 위치)에 부합. 이 앱에 아직 없는 파일이라 새로 만들어도 기존 구조와 충돌 없음 | - |

**추천(확정): `address/services.py`.**

### 함수형 vs 클래스형

| 형태 | 장점 | 단점 |
|---|---|---|
| 클래스형(`AddressDisplayFormatter(address)`, `.body()`/`.reference()` 등 메서드 분리) | 대표지번/부가정보 조회 결과를 인스턴스에 캐싱해 여러 메서드 호출 간 재사용 가능 | 아래 §3에서 "본문/참고항목을 한 번의 호출로 같이 계산해 결과 객체로 반환"하는 안을 추천하므로, 애초에 메서드를 여러 번 나눠 부를 일이 없다 — 클래스가 주는 "조회 결과 재사용" 이점이 성립하지 않는데 클래스 껍데기만 남는다 |
| **함수형(`format_address_display(address: Address) -> AddressDisplayResult`, 추천)** | 대표지번/부가정도 조회를 함수 내부에서 한 번만 수행해 즉시 결과 객체에 담아 반환 — 클래스 없이도 동일한 이점을 더 단순하게 얻는다. 이 프로젝트의 "필요 이상의 추상화를 두지 않는다" 원칙에도 부합 | 상태를 오래 들고 있어야 하는 경우(예: 같은 주소로 여러 번 다른 포맷을 반복 요청)엔 매번 재조회하지만, 이번 설계 범위(한 번의 호출로 필요한 출력을 다 만드는 것)에서는 해당 안 됨 |

**추천(확정): 함수형.** `address/services.py`에 `format_address_display(address: Address) -> AddressDisplayResult` 하나를 둔다.

## 3. 입력/출력 인터페이스

| 안 | 장점 | 단점 |
|---|---|---|
| 완성된 문자열 하나만 반환 | 호출부가 가장 단순 | 참고항목(법정동/공동주택명)을 UI에서 본문과 다른 스타일(예: 부제목, 흐린 글씨)로 따로 보여주고 싶은 흔한 요구를 지원 못 함 — 문자열을 다시 파싱해서 나누는 건 더 나쁘다 |
| 본문/참고항목을 **별도의 두 함수**로 각각 호출 | 필요한 것만 골라 호출 가능해 보임 | 본문과 참고항목이 내부적으로 같은 조회(대표지번, 부가정보)를 공유하는데, 함수를 두 번 부르면 그 조회가 두 번 실행된다 — 불필요한 중복 쿼리 |
| **한 번의 함수 호출로 계산하고, `body`/`reference`를 담은 결과 객체로 분리해서 반환(추천)** | 조회는 한 번만 하면서(중복 쿼리 없음) 호출부는 필요에 따라 `body`만, `reference`만, 또는 합친 `full`을 자유롭게 선택 가능 | 결과 객체라는 작은 타입 하나가 추가되지만, 이 프로젝트가 이미 값 하나로 끝나지 않는 결과를 `NamedTuple`/`dataclass`로 표현하는 관례가 없어 새로 도입하는 선택이라는 점은 밝혀 둔다 |

**추천(확정)**: `frozen dataclass AddressDisplayResult`:

```python
@dataclass(frozen=True)
class AddressDisplayResult:
    body: str        # "서울특별시 광진구 영화사로 87"
    reference: str   # "구의동" (참고항목 안쪽 내용, 괄호는 포함하지 않음 - 빈 문자열이면 참고항목 없음)

    @property
    def full(self) -> str:
        return f'{self.body} ({self.reference})' if self.reference else self.body
```

`reference`에 괄호를 포함하지 않는 이유: 호출부가 참고항목을 별도 UI 요소(예: 부제목)로 쓸 때 괄호까지 같이 오면 다시 벗겨내야 한다 — 원문 그대로의 값만 담고, 괄호로 감싸는 조합은 `full`에서만 한다.

## 4. 5개 규칙의 정규화 필드 매핑 및 조합 로직

| 원본 규칙 | 정규화 모델 필드 경로 | 비고 |
|---|---|---|
| 시/도, 시/군/구 | `address.road_segment.road_name.sido_name` / `.sigungu_name` | Road 스텝에서 이미 확정된 위치 그대로. `road_segment`는 필수 하드 FK(PROTECT)라 항상 존재 — 결측 대비 불필요 |
| 도로명 | `address.road_segment.road_name.name` | 상동 |
| 읍/면(법정리 있을 때만 본문에) | `legal_region.parent.name` (§1.1 참고) | 대표지번 없으면 생략(§5) |
| 건물본번/건물부번 | `address.building_main_no` / `.building_sub_no` | 아래 4.1 참고 |
| 지하여부 | `address.is_underground` | 아래 4.2 참고 |
| 참고항목: 법정동/리 | `legal_region.name`(§1.1 참고) | 대표지번 없으면 생략(§5) |
| 참고항목: 공동주택 명칭 | `address.additional_info.is_apartment_complex` / `.sigungu_building_name` | 아래 4.3 참고 |

### 4.1 규칙 3 — 건물부번 0이면 생략, 표시용 정수 변환

`building_main_no`/`building_sub_no`는 `CharField`라 원본 자릿수 그대로("00087" 등 0-패딩)일 수 있다 — 사람이 읽는 표기는 0-패딩 없이 보여줘야 하므로 `int(value or '0')`로 변환한다. 건물번호 문자열 = `str(int(main_no or '0'))`, 그 뒤에 `int(sub_no or '0')`가 0이 아닐 때만 `f'-{int(sub_no)}'`를 붙인다. `building_main_no`가 0인 경우는 붙임1 규칙에 언급이 없어(건물번호 자체가 없는 주소는 상정하지 않은 것으로 보임) 그대로 "0"이 나오도록 두고 별도 방어 로직을 넣지 않는다.

### 4.2 규칙 5 — 지하여부 접두, 공중/수상은 TODO

`Address.is_underground`는 `UndergroundType`(0:지상/1:지하/2:공중/3:수상) 4값이다. 붙임1 발췌는 "지하여부가 1인 경우"만 규정한다 — `UndergroundType.UNDERGROUND`일 때만 건물번호 앞에 `"지하 "`를 붙인다. **공중(2)/수상(3)에 대한 표기 규칙은 이번에 제공된 붙임1 발췌에 없다** — 근거 없이 추측하지 않는다는 이 프로젝트 원칙에 따라, 이번 설계에서는 공중/수상을 지상과 동일하게(접두어 없음) 처리하는 것을 안전한 기본값으로 추천하되, 이것이 실제 표기 규칙과 맞는지는 **미확인 TODO**로 명시해 둔다.

### 4.3 규칙 4 — 공동주택여부, `AddressAdditionalInfo` 결측 방어

`AddressAdditionalInfo`는 `Address`와 `OneToOneField(primary_key=True)` 1:1이라 행 자체가 없을 수 있다(아직 적재 안 됐거나, 원본에 없는 경우). Django는 존재하지 않는 역방향 1:1 접근 시 `RelatedObjectDoesNotExist`를 던지는데, 이 예외는 `AttributeError`도 상속하도록 설계되어 있어 `getattr(address, 'additional_info', None)`로 안전하게 결측을 방어할 수 있다 — 이 방식을 쓴다(`hasattr`/`try-except` 대신, 관용적이고 한 줄로 끝남). 결측이면 공동주택 참고항목 자체를 만들지 않는다(에러 아님).

### 4.4 참고항목이 여러 개일 때의 구분자 (TODO)

참고항목에 법정동/리 이름과 공동주택 명칭이 동시에 들어갈 수 있다(예: "(구의동, OO아파트)"). 붙임1 발췌에는 두 항목이 동시에 들어간 예시가 없어 구분자를 확정할 근거가 없다 — 이번 설계에서는 쉼표+공백(`, `)으로 잠정 연결하는 것을 제안하되, **실제 사례로 검증되지 않은 가정**임을 명시한다(TODO).

## 5. 대표지번(`AddressJibun`) 없는 경우의 처리 방침

**현재 이 프로젝트의 실제 상태 자체가 이 케이스다** — `LegalRegion`이 아직 전혀 적재되지 않아 `AddressJibun` 적재는 의도적으로 보류 중이다([etl-architecture-proposal.md](etl-architecture-proposal.md) §2). 즉 지금 이 서비스를 실행하면 **모든 `Address`에서 대표지번이 없다.**

| 방침 | 장점 | 단점 |
|---|---|---|
| 대표지번 없으면 예외 발생 | "법정동을 모른다"는 사실을 숨기지 않음 | 지금 이 프로젝트의 실제 DB 상태에서 예외 발생이 "이상 상황"이 아니라 "항상 발생하는 정상 상태"가 된다 — 이 서비스가 지금 당장 어떤 주소에도 전혀 쓸 수 없어진다. ETL 로더가 "34인데 기존 없음"을 에러 대신 경고 로그로 넘긴 것과 같은 이유로, 과도기적 상태를 에러로 취급하는 것은 이 프로젝트의 기존 판단과도 어긋난다 |
| **대표지번 없으면 법정동/리 관련 항목만 생략하고 나머지(시도/시군구/도로명/건물번호/지하/공동주택참고)만 조합(추천)** | 지금 상태(LegalRegion 미확보)에서도 서비스가 부분적으로나마 정상 동작한다 — ETL 아키텍처 문서 §2/§3에서 이미 채택한 "정확히 막힌 부분만 보류, 나머지는 진행"과 같은 원칙 | 결과 문자열이 "법정동 모름"과 "이 주소엔 원래 법정리가 없음(EMD)"을 구분해 주지 못한다 — 둘 다 그냥 참고항목이 없는 것처럼 보인다. 이 구분이 필요해지면 `AddressDisplayResult`에 별도 플래그(예: `legal_region_resolved: bool`)를 추가하는 것을 다음 스텝 후보로 남긴다(TODO, 이번 스텝에서는 추가하지 않음 — 지금 필요하다는 근거가 없다) |

**추천(확정): 두 번째 안.** `address.jibuns.filter(is_representative=True).first()`가 `None`이면 §1.1/§4.4의 법정동·참고항목 관련 로직을 전부 건너뛰고, `body`에서는 읍/면 항목을 넣지 않으며, `reference`에는 공동주택 항목만(있으면) 남긴다. 근거: 이 프로젝트가 ETL 설계 단계부터 일관되게 "정확히 막힌 부분만 보류하고 나머지는 진행한다"는 원칙을 지켜왔고([etl-architecture-proposal.md](etl-architecture-proposal.md) §2의 (b)안 채택 사례), 지금 이 상태가 데이터 오류가 아니라 알려진 과도기적 상태이기 때문이다.

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 `address/services.py` 코드 작성 및 `format_address_display`/`AddressDisplayResult` 구현~~ — 이번 스텝에서 구현됨(아래 "구현 완료" 섹션 참고)
- §4.2 공중(2)/수상(3) 접두 규칙 확정 (붙임1 추가 발췌 또는 실데이터 확보 후)
- §4.4 참고항목 다중 항목 구분자 확정 (실제 사례 확보 후)
- §1.1의 `legal_region.parent` 계층 가정을 `LegalRegion` 실데이터로 검증
- `AddressDisplayResult`에 `legal_region_resolved` 같은 "법정동 모름" 구분 플래그를 추가할지 여부 (지금은 불필요하다고 판단, 필요성이 생기면 재검토)
- 이 서비스를 실제로 호출할 뷰/템플릿/시리얼라이저 설계(이번 스텝 범위 밖 — 대시보드 검색 화면에서 나중에 사용 예정)

## 구현 완료 (2026-07-28)

설계안 §2~§4를 그대로 구현했다. 뷰/템플릿/프론트엔드는 지시대로 다루지 않았다.

### 구현 내용

- `address/services.py` 신규 작성: `AddressDisplayResult`(frozen dataclass, `body`/`reference` + `full` property)와 `format_address_display(address: Address) -> AddressDisplayResult`. 설계안과 다른 부분 없음 — §1.1(EMD/RI 판단), §4.1(건물부번 0 생략 + 정수 변환), §4.2(지하만 접두, 공중/수상은 설계안 그대로 접두어 없음), §4.3(`getattr(address, 'additional_info', None)` 결측 방어), §4.4(쉼표+공백 구분자), §5(대표지번 없으면 법정동 항목만 생략) 모두 설계 문서에 적힌 그대로 옮겼다.
- `address/tests.py`에 `FormatAddressDisplayTests` 클래스 신규 추가(8개 테스트, 아래 표).

### 테스트 케이스와 결과

| 테스트 | 확인 내용 |
|---|---|
| `test_representative_jibun_emd_level_omits_body_dong_uses_reference` | 대표지번 있음 + `level=EMD` → 본문에 읍면동 없음, 참고항목에 동명("구의동") |
| `test_representative_jibun_ri_level_includes_body_dong_uses_ri_reference` | 대표지번 있음 + `level=RI`(부모 EMD "손불면") → 본문에 "손불면" 포함, 참고항목엔 리명("죽암리") |
| `test_no_representative_jibun_omits_legal_region_parts` | 대표지번 없음(현재 실제 DB 상태와 동일) → 법정동 관련 항목 전부 생략, 나머지만 조합, 에러 없음 |
| `test_building_sub_no_zero_is_not_shown` | 건물부번 0 → 미표기 |
| `test_building_sub_no_nonzero_is_shown` | (대조군) 건물부번 3 → "87-3"로 표기 |
| `test_underground_prefix` | 지하여부=1 → "지하 10" 접두어 |
| `test_apartment_complex_included_in_reference` | 공동주택여부=1 + `AddressAdditionalInfo` 있음 → 참고항목에 "잠실동, 한강아파트"(법정동+건물명 콤마 연결) |
| `test_missing_additional_info_does_not_raise` | `AddressAdditionalInfo` 자체가 없는 주소 → 에러 없이 법정동 참고항목만("자양동") 반환 |

### `manage.py test` 실행 결과

```
Ran 38 tests in 0.049s

OK
```

(기존 30개 + 신규 8개, 전부 통과. `manage.py check`도 이상 없음.)
