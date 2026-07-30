# 단어사전 (Word Dictionary)

[06. 용어사전](06-term-dictionary.md)의 76개 용어를 구성하는 최소 단위다. 예를 들어

건물관리번호 → 건물 + 관리 + 번호 → BUILDING + MANAGEMENT + NUMBER

처럼 분리한다. 76개 용어를 전부 이렇게 분해해서 중복 없이 모은 결과 총 64개의 단어가 나왔다 — 같은 단어가 여러 용어에서 반복 재사용되는 것이 확인된다(예: "번호"는 15개 용어에, "여부"는 9개 용어에 쓰였다).

영문은 이미 이 프로젝트 코드에 확립된 이름을 최우선으로 재사용했다 — `건물`→`BUILDING`(`Building` 모델), `지번`→`JIBUN`(`AddressJibun` 모델), `시군구`→`SIGUNGU`/`시도`→`SIDO`/`읍면동`→`EMD`(필드명·`RegionLevel`/`EmdDivision` 그대로) 등. 확립된 이름이 없는 나머지(고시/공동주택/관리/구간 등 서술형 단어)만 새로 자연스러운 영문 단어를 붙였다.

**동음이의어 주의**: "동" 한 글자가 이 스키마 안에서 서로 다른 두 개념에 쓰인다 — (1) 법정동·행정동의 "동"(행정구역 단위, 영문 `Region`으로 이미 확립 — `LegalRegion`/`AdministrativeRegion`), (2) 상세주소의 "동"(건물 동번호, 예: "101동", 영문 `dong`으로 이미 확립 — `DetailAddress.dong_name`/`dong_seq_no` 필드명). 둘은 같은 한글 글자지만 다른 개념이라 아래 표에서 별도 행으로 분리했다.

가나다순으로 정렬했다.

| 한글 | 영문 | 품사 |
|---|---|---|
| ID | ID | 명사 |
| 건물 | BUILDING | 명사 |
| 건축물대장 | BUILDING_REGISTER | 명사 |
| 고시 | PUBLIC_NOTICE | 명사 |
| 공동주택 | APARTMENT_COMPLEX | 명사 |
| 관리 | MANAGEMENT | 명사 |
| 구간 | SEGMENT | 명사 |
| 구역 | ZONE | 명사 |
| 구분 | DIVISION | 명사 |
| 끝지점 | END_POINT | 명사 |
| 기초 | BASIC | 형용사 |
| 다량 | BULK | 형용사 |
| 대표 | REPRESENTATIVE | 명사 |
| 도로 | ROAD | 명사 |
| 동(건물 동번호) | DONG | 명사 |
| 동(행정구역) | REGION | 명사 |
| 레벨 | LEVEL | 명사 |
| 리 | RI | 명사 |
| 말소 | ABOLITION | 명사 |
| 명 | NAME | 명사 |
| 명칭 | DESIGNATION | 명사 |
| 발생 | OCCURRENCE | 명사 |
| 배달처 | DELIVERY_PLACE | 명사 |
| 번호 | NUMBER | 명사 |
| 법정 | LEGAL | 형용사 |
| 변경 | CHANGE | 명사 |
| 변동 | MOVEMENT | 명사 |
| 본 | MAIN | 형용사 |
| 부 | SUB | 형용사 |
| 부여 | GRANT | 명사 |
| 비고 | REMARK | 명사 |
| 사용 | USE | 명사 |
| 사유 | REASON | 명사 |
| 산 | MOUNTAIN | 명사 |
| 상세 | DETAIL | 형용사 |
| 상위 | PARENT | 형용사 |
| 생성 | CREATE | 명사 |
| 수정 | UPDATE | 명사 |
| 시군구 | SIGUNGU | 명사 |
| 시도 | SIDO | 명사 |
| 시작지점 | START_POINT | 명사 |
| 여부 | STATUS | 명사 |
| 영문 | ENGLISH | 형용사 |
| 용 | FOR | 접미사 |
| 우편 | POSTAL | 명사 |
| 유효 | VALID | 형용사 |
| 읍면동 | EMD | 명사 |
| 이동 | RELOCATION | 명사 |
| 이력 | HISTORY | 명사 |
| 일 | DATE | 명사 |
| 일련 | SERIAL | 형용사 |
| 일시 | DATETIME | 명사 |
| 일자 | DATE | 명사 |
| 접미사 | SUFFIX | 명사 |
| 전 | PREVIOUS | 형용사 |
| 정보 | INFORMATION | 명사 |
| 주소 | ADDRESS | 명사 |
| 지번 | JIBUN | 명사 |
| 지하 | UNDERGROUND | 명사 |
| 층 | FLOOR | 명사 |
| 코드 | CODE | 명사 |
| 행정 | ADMINISTRATIVE | 형용사 |
| 호 | HO | 명사 |
| 효력 | EFFECT | 명사 |

## 참고 — "일"과 "일자"

둘 다 영문 `DATE`로 같지만 한글 철자가 다른 별도 단어다(`효력발생일`은 "일", `고시일자`/`말소일자`는 "일자"를 쓴다) — 같은 뜻의 서로 다른 한글 표현이 실제 코드에 섞여 있다는 것을 그대로 보여준다([06. 용어사전](06-term-dictionary.md)의 "발견된 용어 불일치"와 같은 종류의 관찰).

## 구현 완료 (2026-07-30)

[06. 용어사전](06-term-dictionary.md)의 76개 용어 전부를 수동으로 분해해서 만들었다(자동 형태소 분석기를 쓰지 않음 — 이 프로젝트 규모에서는 직접 분해가 더 정확하고 빠르다고 판단). 매뉴얼(`/manual/`)에서 용어사전 바로 다음 항목으로 노출된다.
