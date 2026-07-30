# 용어사전 (Term Dictionary)

가장 상위 개념이다. [05. 속성(컬럼) 매핑표](05-column-mapping-table.md)의 12개 테이블 전체 컬럼(`verbose_name` 기준)에서 나온 업무 한글 용어와 그에 대응하는 영문 용어를 정의한다. 같은 용어가 여러 테이블에 반복해서 나오는 경우(예: "생성일시"는 거의 모든 테이블에 있음) 중복 없이 한 번만 정의한다 — 총 76개 용어.

영문 용어는 이미 이 프로젝트 코드에 확립된 이름을 최우선으로 재사용했다(예: 법정동→`LegalRegion`, 건물→`Building`, 지번→`JIBUN`, 시군구→`SIGUNGU` 등 — `address/models.py` 클래스명·필드명과 일치). 확립된 이름이 없는 나머지는 [07. 단어사전](07-word-dictionary.md)의 최소 단어를 조합해 만들었다.

가나다순으로 정렬했다.

| 용어명(한글) | 용어명(영문) | 설명 |
|---|---|---|
| ID | ID | 레코드를 식별하는 시스템 고유 번호(서로게이트 키) |
| 건물 | Building | 건물 1건을 식별하는 단위 개념(아파트 단지처럼 여러 동이 있으면 동마다 별도 행) |
| 건물관리번호 | Building Management Number | 건물을 식별하는 고유 관리번호 |
| 건물본번 | Building Main Number | 건물이 위치한 지번의 본번(주번) |
| 건물부번 | Building Sub Number | 건물이 위치한 지번의 부번 |
| 건축물대장건물명 | Building Register Building Name | 건축물대장에 등록된 건물의 명칭 |
| 고시일자 | Public Notice Date | 도로명주소가 고시(공식 발표)된 일자 |
| 공동주택여부 | Apartment Complex Status | 아파트·연립주택 등 공동주택 해당 여부 |
| 관리번호 | Management Number | 도로명주소를 식별하는 고유 관리번호 |
| 기초구역번호 | Basic Zone Number | 우편집중국 관할의 기초구역(우편번호 상위 단위) 번호 |
| 다량배달처명 | Bulk Delivery Place Name | 우편물을 다량으로 받는 배달처(관공서·학교 등)의 명칭 |
| 대표여부 | Representative Status | 여러 지번 중 대표 지번인지 여부 |
| 도로구간 끝지점 기초번호 | Road Segment End Point Basic Number | 도로구간이 끝나는 지점의 기초번호 |
| 도로구간의 시작지점 기초번호 | Road Segment Start Point Basic Number | 도로구간이 시작되는 지점의 기초번호 |
| 도로명 | Road Name | 도로 자체의 이름 |
| 도로명 구간 | Road Name Segment | 하나의 도로명이 지나가는 개별 읍면동 구간 |
| 도로명주소 | Road Name Address | 도로명과 건물번호로 구성된 주소 1건 |
| 도로명주소관리번호 | Road Name Address Management Number | "도로명주소 한글"(폐기된 원천) 기준 26자리 관리번호 — 현재 주소DB의 관리번호(25자리)와 자릿수가 달라 비호환, 참고용 원본 보존 컬럼(소프트 링크) |
| 도로명코드 | Road Name Code | 도로명을 식별하는 12자리 코드 |
| 동명칭 | Dong Designation | 상세주소의 동(건물 동번호) 명칭(예: "101동") |
| 동일련번호 | Dong Serial Number | 상세주소 동(건물 동번호)의 일련번호 |
| 레벨 | Level | 법정동·행정동 계층상의 단계(시도/시군구/읍면동/리) |
| 말소일자 | Abolition Date | 도로명이 말소(폐지)된 일자 |
| 명칭 | Designation | 법정동·행정동 자신의 이름 |
| 법정동 | Legal Region | 등기부·지적 등 법률상 주소의 기준이 되는 행정구역 |
| 변경사유코드 | Change Reason Code | 주소가 변경된 사유를 나타내는 코드 |
| 변경이력사유 | Change History Reason | 도로구간의 변경 이력이 발생한 사유 |
| 변경이력정보 | Change History Information | 도로구간의 변경 이력 관련 정보 — 과거 레코드를 가리키는 포인터일 가능성(실데이터 검증 전, 미확인 소프트 링크 후보) |
| 변경전도로명주소 | Previous Change Road Name Address | 변경되기 전의 도로명주소(주소 기준) — 포인터일 가능성(실데이터 검증 전) |
| 변동전도로명주소 | Previous Movement Road Name Address | 변경되기 전의 도로명주소(건물 기준) — "변경전도로명주소"와 같은 개념의 다른 표현(아래 "발견된 용어 불일치" 참고) |
| 부여사유 | Grant Reason | 도로명이 부여된 사유 |
| 비고1 | Remark 1 | 첫 번째 비고(자유 기재 항목) |
| 비고2 | Remark 2 | 두 번째 비고(자유 기재 항목) |
| 사용 여부 | Use Status | 도로명이 현재 사용 중인지 여부 |
| 산여부 | Mountain Status | 지번이 산(임야)에 있는지 여부 |
| 상세건물명 | Detail Building Name | 건물의 상세 명칭 |
| 상세주소부여여부 | Detail Address Grant Status | 도로명주소에 상세주소(동/층/호)가 부여되어 있는지 여부 |
| 상세주소여부 | Detail Address Status | 건물에 상세주소(동/층/호)가 있는지 여부 — "상세주소부여여부"와 같은 개념의 다른 표현 |
| 상위 법정동 | Parent Legal Region | 계층상 한 단계 위의 법정동 |
| 상위 행정동 | Parent Administrative Region | 계층상 한 단계 위의 행정동 |
| 생성일시 | Create Datetime | 레코드가 생성된 일시 |
| 수정일시 | Update Datetime | 레코드가 마지막으로 수정된 일시 |
| 시군구명 | Sigungu Name | 시·군·구의 명칭 |
| 시군구용건물명 | For-Sigungu-Use Building Name | 시군구(지자체)가 관리용으로 쓰는 건물명 |
| 시군구코드 | Sigungu Code | 시·군·구를 식별하는 코드 |
| 시도명 | Sido Name | 시·도의 명칭 |
| 영문 도로명 | English Road Name | 도로명의 영문 표기 |
| 영문 법정리명 | English Legal Ri Name | 법정리명의 영문 표기 |
| 영문 법정읍면동명 | English Legal Emd Name | 법정읍면동명의 영문 표기 |
| 영문 시군구명 | English Sigungu Name | 시군구명의 영문 표기 |
| 영문 시도명 | English Sido Name | 시도명의 영문 표기 |
| 우편번호 | Postal Code | 우편번호 |
| 우편번호일련번호 | Postal Code Serial Number | 우편번호의 일련번호(도로명주소 기준) |
| 우편일련번호 | Postal Serial Number | 우편번호의 일련번호(건물 기준) — "우편번호일련번호"와 같은 개념의 다른 표현 |
| 유효 여부 | Valid Status | 레코드가 현재 유효한(폐지되지 않은) 상태인지 여부 |
| 읍면동구분 | Emd Division | 도로구간이 속한 읍·면·동의 구분 |
| 읍면동명 | Emd Name | 읍·면·동의 명칭 |
| 읍면동일련번호 | Emd Serial Number | 도로가 지나는 읍면동 구간의 일련번호 |
| 읍면동코드 | Emd Code | 읍·면·동을 식별하는 코드 — 참고용, 법정동코드와 자릿수가 달라 소프트 링크 |
| 이동사유코드 | Relocation Reason Code | 건물·상세주소가 변경(이동)된 사유를 나타내는 코드 |
| 일련번호 | Serial Number | 같은 주소에 속한 지번들을 구분하는 일련번호 |
| 지번본번 | Jibun Main Number | 지번의 본번(주번) |
| 지번부번 | Jibun Sub Number | 지번의 부번 |
| 지하구분 | Underground Division | 상세주소가 지상·지하 중 어디인지 구분 |
| 지하여부 | Underground Status | 지상·지하·공중·수상 등 위치 구분 |
| 층명칭 | Floor Designation | 상세주소의 층 명칭(예: "3층") |
| 층일련번호 | Floor Serial Number | 상세주소 층의 일련번호 |
| 코드 | Code | 법정동·행정동 자신을 식별하는 코드 |
| 행정동 | Administrative Region | 주민센터 등 행정 편의상 운영하는 행정구역 |
| 행정동명 | Administrative Region Name | 행정동의 명칭 — 부가정보·건물 원본의 참고용 텍스트(소프트 링크) |
| 행정동코드 | Administrative Region Code | 행정동을 식별하는 코드 — 부가정보·건물 원본의 참고용 텍스트(소프트 링크) |
| 호명칭 | Ho Designation | 상세주소의 호 명칭(예: "301호") |
| 호일련번호 | Ho Serial Number | 상세주소 호의 일련번호 |
| 호접미사명칭 | Ho Suffix Designation | 상세주소 호에 붙는 접미사 명칭 |
| 호접미사일련번호 | Ho Suffix Serial Number | 상세주소 호 접미사의 일련번호 |
| 효력발생일 | Effect Occurrence Date | 도로명의 효력이 발생한(사용 시작된) 일자 |

## 발견된 용어 불일치 (기록만, 이번 단계에서 정정하지 않음)

76개를 한자리에 모아 놓고 보니 같은 개념을 테이블마다 다른 한글 용어로 부르는 경우가 여럿 있었다. `models.py`의 `verbose_name`을 그대로 옮긴 것이라 실제 코드에 존재하는 불일치이며, 이 문서는 있는 그대로 기록만 한다(정정은 범위 밖 — 정정하려면 `verbose_name` 변경 + 마이그레이션이 필요한 코드 변경이라 이 문서 작성 요청 범위를 벗어난다):

| 개념 | 테이블 A | 테이블 B |
|---|---|---|
| 변경 전 도로명주소 | `Address.previous_road_address` = "변경전도로명주소" | `Building.previous_road_address` = "변동전도로명주소" |
| 상세주소 보유 여부 | `Address.has_detail_address` = "상세주소부여여부" | `Building.has_detail_address` = "상세주소여부" |
| 우편번호 일련번호 | `AddressAdditionalInfo.postal_serial_no` = "우편번호일련번호" | `Building.postal_serial_no` = "우편일련번호" |
| 유효/사용 여부 | 대부분 테이블의 `is_active` = "유효 여부" | `RoadName.is_active` = "사용 여부" |
| 사유코드 계열 | `Address.change_reason_code` = "변경사유코드" | `Building`/`DetailAddress.change_reason_code` = "이동사유코드" |
| 자기 자신의 코드/이름 | `LegalRegion`/`AdministrativeRegion`의 `code`/`name` = "코드"/"명칭"(범용) | `RoadName`의 `code`/`name` = "도로명코드"/"도로명"(구체적) |

## 구현 완료 (2026-07-30)

`address/models.py`의 12개 테이블 전체 필드를 라이브 조회(`model._meta.fields`의 `verbose_name`)해 만들었다 — 문서 원본에서 옮겨 적지 않고 실제 코드에서 직접 추출했으므로 코드와 100% 일치한다. 매뉴얼(`/manual/`)에서 [05. 속성(컬럼) 매핑표](05-column-mapping-table.md) 바로 다음 항목으로 노출된다.
