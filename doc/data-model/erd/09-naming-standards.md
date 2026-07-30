# 네이밍 스탠다드 (Naming Standards)

[06. 용어사전](06-term-dictionary.md) → [07. 단어사전](07-word-dictionary.md) → [08. 약어사전](08-abbreviation-dictionary.md)을 실제로 12개 테이블의 물리 컬럼명이 만들어지는 데 어떻게 쓰였는지, 그 절차를 정리한다.

**참고 자료(ERwin 관례)와 다른 점 먼저 명시**: 참고 이미지의 절차(`Logical Name → Word Split → Dictionary → Abbreviation → Rule → 자동 생성`)는 ERwin이라는 상용 데이터 모델링 툴이 **소프트웨어로 자동 수행**하는 기능이다. 이 프로젝트는 ERwin을 쓰지 않는다 — Django 모델 코드를 사람이 직접 작성했고, [06](06-term-dictionary.md)/[07](07-word-dictionary.md)/[08](08-abbreviation-dictionary.md) 세 사전도 이번에 사후적으로(코드가 이미 존재하는 상태에서) 실제 `verbose_name`/컬럼명을 역으로 정리해 만든 것이다. 그래서 아래 절차는 "이 프로젝트가 앞으로 자동화할 절차"가 아니라 **"실제 코드가 결과적으로 따르고 있는 절차를 복원한 것"**이다 — 사전에 이 절차를 설계해두고 기계적으로 생성한 것은 아니라는 점이 참고 이미지의 "자동 생성됩니다"와 다르다.

## 전체 절차

```mermaid
flowchart TD
    A["① Logical Name 한글 업무명"] --> B["② Word Split 단어 분리"]
    B --> C["③ Dictionary 단어사전 조회 - 06/07"]
    C --> D["④ Abbreviation 약어사전 조회 - 08 (선택적)"]
    D --> E["⑤ Rule 적용"]
    E --> F["물리 컬럼명 (snake_case)"]
```

## ⑤ Rule 세부 — ERwin 기본값과 실제로 다른 항목이 더 많다

참고 이미지의 Rule 4가지(Upper Case / Under Score / Prefix 제거 / Suffix 추가)를 그대로 대조해봤다. 4개 중 실제로 똑같이 적용되는 건 1개(Under Score)뿐이고, 나머지 3개는 이 프로젝트의 실제 관례가 다르거나 반대다:

| Rule | ERwin 참고 이미지 예시 | 이 프로젝트 실제 |
|---|---|---|
| 대소문자 | **Upper Case**(`MBR_ID`) | **소문자(Lower Case)** — Python/Django(PEP 8) 관례. `management_no`처럼 전부 소문자 |
| 단어 연결 | Under Score | Under Score — **동일** |
| Prefix | 테이블명과 겹치는 접두어를 **제거** | 오히려 **추가**된다 — Django가 모든 테이블명 앞에 앱 라벨을 자동으로 붙인다(`address_legalregion`처럼). 게다가 컬럼 자체도 소속 엔티티명을 접두어로 반복하는 경우가 실제로 있다(`Building.building_main_no` — "건물"이 테이블명이자 컬럼명 접두어로 중복) — ERwin이라면 지웠을 자리를 이 프로젝트는 그대로 뒀다 |
| Suffix | 필요한 접미사를 **추가**(`_ID`) | **동일하게 추가되지만, 범위가 다르다** — Django ORM이 FK/OneToOne 필드에**만** 자동으로 `_id`를 붙인다(사람이 붙이는 게 아니라 프레임워크가 강제). 이때 물리 컬럼명은 [단어사전](07-word-dictionary.md)으로 조합한 전체 단어열이 아니라 **Python 필드명 그 자체 + `_id`**를 쓴다(아래 예시 2 참고) — 두 방식이 다른 결과를 낳는다는 걸 실제 코드로 확인했다 |

## 실제 예시 3개 (12개 테이블의 진짜 데이터)

| 단계 | 예시 1 — 일반 컬럼 | 예시 2 — FK 컬럼(예외 경로) | 예시 3 — 약어가 실제로 쓰인 컬럼 |
|---|---|---|---|
| ① Logical Name | 건물관리번호 (`Building`) | 상위 법정동 (`LegalRegion.parent`) | 동일련번호 (`DetailAddress.dong_seq_no`) |
| ② Word Split | 건물 + 관리 + 번호 | 상위 + 법정 + 동(행정구역) | 동(건물 동번호) + 일련 + 번호 |
| ③ Dictionary ([06](06-term-dictionary.md)/[07](07-word-dictionary.md)) | BUILDING + MANAGEMENT + NUMBER | PARENT + LEGAL + REGION | DONG + SERIAL + NUMBER |
| ④ Abbreviation ([08](08-abbreviation-dictionary.md)) | BUILDING + **MGMT** + **NO** | *(FK라 이 경로를 타지 않음 — 아래 참고)* | DONG + **SEQ** + **NO** |
| ⑤ Rule (소문자+`_`, FK는 필드명+`_id`) | `building` + `mgmt` + `no` | `parent` + `_id` | `dong` + `seq` + `no` |
| 최종 물리 컬럼명(실제) | `building_mgmt_no` | `parent_id` | `dong_seq_no` |

**예시 2가 보여주는 것**: FK는 [단어사전](07-word-dictionary.md)이 조합하는 "상위+법정+동" 전체 단어열(`parent_legal_region_id`가 됐을 법한)을 쓰지 않는다 — Django는 그 필드에 붙인 **Python 변수명**(`parent`)에만 반응해서 `_id`를 붙인다. 그래서 물리 컬럼명만 보면 "법정동을 가리키는 FK"라는 정보가 드러나지 않고 `parent_id`로만 보인다 — 실제 의미는 [05. 속성(컬럼) 매핑표](05-column-mapping-table.md)의 "한글명 + 영문명" 열(`상위 법정동 (parent)`)을 봐야 알 수 있다는 뜻이다. Django FK 컬럼명 생성 규칙이 이 프로젝트 네이밍 표준의 나머지 부분(단어사전 조합)과 독립적으로 동작한다는 걸 실제 예시로 확인했다.

## 약어사전(08)이 실제로는 거의 안 쓰였다는 것도 이 절차를 복원하며 드러났다

12개 테이블의 물리 컬럼명 전체를 다시 훑어보니, [08. 약어사전](08-abbreviation-dictionary.md)에 정의된 63개 약어 중 실제 코드에 반영된 건 **`NUMBER`→`no`**(거의 전 구간, 15개 용어 전부)와 **`SERIAL`→`seq`**(`DetailAddress`의 4개 필드만) 단 2개뿐이다. `BUILDING`→`BLDG`, `MANAGEMENT`→`MGMT`(`building_mgmt_no` 1건 제외), `INFORMATION`→`INFO`, `ADDRESS`→`ADDR` 같은 나머지 61개는 물리 컬럼명에 전혀 안 쓰이고 전부 풀네임 그대로다(`building_register_name`, `mass_delivery_place_name`처럼). 즉 이 프로젝트의 실제 네이밍 관례는 "약어를 적극적으로 쓰지 않고, 컬럼이 길어져도 읽기 쉬운 풀네임을 우선한다"에 가깝다 — [08](08-abbreviation-dictionary.md)이 정의한 표준 약어는 향후 새 컬럼을 지을 때 참고할 **후보**일 뿐, 지금까지의 실제 관례를 대변하진 않는다는 것을 명시해 둔다.

## 구현 완료 (2026-07-30)

매뉴얼(`/manual/`)에서 [08. 약어사전](08-abbreviation-dictionary.md) 바로 다음 항목으로 노출된다. 위 3개 예시는 모두 `address/models.py`/[05. 속성(컬럼) 매핑표](05-column-mapping-table.md)에 실재하는 필드를 그대로 가져왔다(가공하지 않음).
