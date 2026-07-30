# 약어사전 (Abbreviation Dictionary)

"회사마다 다르다"는 성격 그대로, 이 문서는 [07. 단어사전](07-word-dictionary.md)의 영문 단어 각각에 **이 프로젝트가 앞으로 쓸 표준 약어**를 정의한다 — [06](06-term-dictionary.md)/[07](07-word-dictionary.md)이 이미 있는 `verbose_name`을 그대로 옮겨 적은 서술형 문서였다면, 이 문서는 처방적(prescriptive)이다. 단어사전의 64개 단어 중 "일"/"일자"가 둘 다 영문 `DATE`로 겹쳐 고유 영문 단어는 **63개**다.

## 약어를 정한 우선순위

1. **이미 이 코드베이스 실제 물리 컬럼명에 그 약어가 쓰이고 있으면 그대로 재사용한다** — 새로 지어내지 않는다(예: `NUMBER`→`NO`는 `management_no`/`building_main_no` 등에, `SERIAL`→`SEQ`는 `dong_seq_no`/`floor_seq_no` 등에 이미 실제로 쓰이고 있다).
2. 코드베이스가 로마자 표기 그대로 쓰고 한 번도 줄이지 않은 고유 도메인 용어(SIDO/SIGUNGU/EMD/JIBUN/DONG 등)는 약어를 만들지 않고 그대로 둔다 — 이미 그 자체가 충분히 짧고, 임의로 더 줄이면 오히려 못 알아본다.
3. 이미 4자 이하로 짧은 단어(ID/CODE/NAME/DATE/ROAD/MAIN/SUB/USE/BULK/ZONE 등)는 더 줄이지 않는다.
4. 나머지는 국내 데이터 모델링에서 널리 쓰이는 관용 약어를 붙였다(예: `INFORMATION`→`INFO`, `ADDRESS`→`ADDR`, `BUILDING`→`BLDG`).

| 원단어 | 약어 |
|---|---|
| ID | ID |
| BUILDING | BLDG |
| BUILDING_REGISTER | BLDG_REG |
| PUBLIC_NOTICE | PUB_NTC |
| APARTMENT_COMPLEX | APT_CPLX |
| MANAGEMENT | MGMT |
| SEGMENT | SEG |
| ZONE | ZONE |
| DIVISION | DIV |
| END_POINT | END_PT |
| BASIC | BSC |
| BULK | BULK |
| REPRESENTATIVE | REP |
| ROAD | ROAD |
| DONG | DONG |
| REGION | RGN |
| LEVEL | LVL |
| RI | RI |
| ABOLITION | ABOL |
| NAME | NAME |
| DESIGNATION | DESIG |
| OCCURRENCE | OCCR |
| DELIVERY_PLACE | DLVR_PLC |
| NUMBER | NO |
| LEGAL | LGL |
| CHANGE | CHG |
| MOVEMENT | MOV |
| MAIN | MAIN |
| SUB | SUB |
| GRANT | GRT |
| REMARK | RMK |
| USE | USE |
| REASON | RSN |
| MOUNTAIN | MTN |
| DETAIL | DTL |
| PARENT | PRNT |
| CREATE | CRT |
| UPDATE | UPD |
| SIGUNGU | SIGUNGU |
| SIDO | SIDO |
| START_POINT | START_PT |
| STATUS | STAT |
| ENGLISH | ENG |
| FOR | FOR |
| POSTAL | PSTL |
| VALID | VLD |
| EMD | EMD |
| RELOCATION | RLOC |
| HISTORY | HIST |
| DATE | DATE |
| SERIAL | SEQ |
| DATETIME | DTTM |
| SUFFIX | SFX |
| PREVIOUS | PREV |
| INFORMATION | INFO |
| ADDRESS | ADDR |
| JIBUN | JIBUN |
| UNDERGROUND | UGRD |
| FLOOR | FLR |
| CODE | CODE |
| ADMINISTRATIVE | ADM |
| HO | HO |
| EFFECT | EFCT |

## 발견된 약어 불일치 (기록만, 이번 단계에서 정정하지 않음)

위 표를 정하려고 실제 물리 컬럼명을 훑어보니, 같은 단어를 어떤 컬럼은 줄이고 어떤 컬럼은 안 줄인 경우가 있었다 — [06. 용어사전](06-term-dictionary.md)의 "발견된 용어 불일치"와 같은 종류의 관찰이다:

| 단어 | 약어를 쓴 컬럼 | 안 쓴 컬럼 |
|---|---|---|
| MANAGEMENT | `Building.building_mgmt_no`, `DetailAddress.road_address_mgmt_no` (`mgmt`) | `Address.management_no` (풀네임 `management`) |
| SERIAL | `DetailAddress.dong_seq_no`/`floor_seq_no`/`ho_seq_no`/`ho_suffix_seq_no` (`seq`) | `AddressJibun.sequence_no` (풀네임 `sequence`) |

## 구현 완료 (2026-07-30)

매뉴얼(`/manual/`)에서 [07. 단어사전](07-word-dictionary.md) 바로 다음 항목으로 노출된다.
