# ETL 파이프라인 아키텍처 설계안 — Phase A (설계, 미구현)

이 문서는 지금까지 구현된 모델(Region/Road/Address/Building/DetailAddress)에 원천 데이터를 적재하는 ETL 파이프라인의 전체 아키텍처 설계안이다. **아직 management command 등 실제 코드는 작성하지 않는다.** [etl-source-mapping.md](etl-source-mapping.md)(Phase 0 인벤토리)에서 확인했듯, 이번 단계에서 실제로 설계 근거가 있는 대상은 `Address`/`AddressJibun`/`AddressAdditionalInfo`(원천 완전 확보)와 `RoadName`/`RoadSegment`(원천은 있으나 필드 매핑 대부분 TODO)뿐이다. `LegalRegion`/`Building`/`DetailAddress`는 원천 실물이 없어 이 설계에서 제외한다.

[etl-principles.md](etl-principles.md)에 이미 확정된 원칙(EUC-KR/CP949 인코딩, 파이프 구분자, 헤더 없음, CRLF, 변동분 컬럼 수 불일치 위험, **`on_delete`는 ORM 레벨에서만 강제되므로 반드시 Django ORM을 거쳐 적재해야 한다**)을 그대로 준수하는 방향으로 설계한다.

## 전제

- 실제 원본 파일(`~/Downloads/202606_주소DB_변동분.zip` 압축 해제본)을 열어 인코딩·구분자·컬럼 수를 직접 확인했다([etl-source-mapping.md](etl-source-mapping.md) 근거). 압축 해제 시 총 약 296MB(5개 파일)였다.
- 이 프로젝트는 아직 git 저장소가 아니다(`git status` 확인, "not a git repository"). 아래 §1의 파일 위치 규칙은 이 사실을 전제로 한다.

## 1. 전체 파이프라인 단계 구성 (일반 원칙, 모든 원천 공통)

### 원본 파일 위치 규칙

**추천(확정)**: 프로젝트 루트(`manage.py`와 같은 레벨)에 `data/raw/<원천 배포 단위명>/` 디렉토리를 두고, zip 내부 파일명을 그대로 유지해서 저장한다. 예: `data/raw/202606_주소DB_변동분/주소_변동분.txt`. 원천 배포 단위명(zip 파일명)을 그대로 하위 폴더명으로 쓰면 다운로드 시점/배치를 함께 식별할 수 있다.

- `address/`(앱 소스), `doc/`(문서)와는 완전히 분리한다 — 원본 데이터는 코드도 문서도 아니다.
- **이 프로젝트는 아직 git 저장소가 아니므로 지금 당장 `.gitignore` 처리는 불필요하지만, 향후 git을 초기화하는 시점에 `data/`를 반드시 `.gitignore`에 추가해야 한다는 것을 원칙으로 명시해 둔다.** 원본 파일 총량이 배치당 수백MB급이라(이번 확인 기준 약 296MB) 버전 관리 대상으로 부적합하다.

### 인코딩 변환 방식 비교

| 방식 | 장점 | 단점 |
|---|---|---|
| 스트리밍 디코딩(원본 그대로, 별도 변환본 안 만듦) | 디스크 사용량이 늘지 않음(원본 파일이 이미 배치당 수백MB), 변환이라는 별도 스텝이 없어 파이프라인이 단순함 | 매 적재 실행마다 디코딩 비용이 재발생(단, 텍스트 디코딩 자체는 CPU 비용이 낮아 실질적 문제는 아님) |
| 별도 UTF-8 변환본 파일을 먼저 생성 | 변환 완료 여부를 파일 존재로 판단할 수 있어 멱등성 관리가 쉬움 | 디스크 사용량이 2배가 됨(수백MB급 파일이 여러 개), 원본-변환본 동기화 관리 필요 |

**추천(확정): 스트리밍 디코딩.** 근거: (1) 이번 조사에서 실제로 `open(path, encoding='cp949')`로 직접 읽어 문제없이 파싱했다 — Python 표준 텍스트 모드가 스트리밍 디코딩을 기본 지원해 별도 구현이 필요 없다. (2) 파일 크기가 이미 수백MB급이라 변환본을 추가로 두면 디스크 부담이 두 배가 된다. (3) [etl-principles.md](etl-principles.md) §1이 "구체적 선택은 실제 ETL 구현 스텝에서 파일 크기를 보고 결정"이라고 유보해 뒀는데, 이번에 실제 파일 크기(수백MB급)를 확인했으므로 그 유보를 풀고 확정한다.

### 파싱 방식

- 구분자 `|`, 헤더 없음은 [etl-principles.md](etl-principles.md) §2에서 이미 확정. 라인 끝 CRLF는 Python 텍스트 모드로 열면(기본 유니버설 개행 처리) 자동으로 정규화되므로 별도 처리가 필요 없다.
- **"변동분 파일 컬럼 수가 문서보다 많을 수 있다"는 문제**: [etl-source-mapping.md](etl-source-mapping.md) §3에서 실제 사례(`관련지번_변동분.txt` = 12컬럼, `지번_변동분.txt` = 11컬럼, 둘 다 `AddressJibun`으로 감)를 확인했다.

| 전략 | 장점 | 단점 |
|---|---|---|
| 초과 컬럼 무시(로그만 남김) | 파싱이 끊기지 않음 | `관련지번_변동분.txt` 사례처럼 "초과 컬럼"이 실은 의미 있는 데이터(이동사유코드)일 수 있어 무시하면 데이터 유실 |
| 컬럼 수 불일치 시 즉시 에러 | 예상 밖 데이터를 놓치지 않음(안전) | 이미 알려진 정상 변형(지번=11, 관련지번=12)까지 매번 에러로 막으면 정상 배치 적재가 매번 실패한다 |
| **파일 종류별 "허용 컬럼 수 목록"을 화이트리스트로 선언하고, 목록에 없는 컬럼 수만 에러** | 이미 확인된 정상 변형은 통과시키면서 전혀 새로운 컬럼 수는 안전하게 막는다 | 새 변형이 나올 때마다 화이트리스트를 수동 갱신해야 함 |

**추천(확정): 화이트리스트 방식.** 근거: 이번 조사로 "정상적인 변형"(관련지번의 12컬럼)이 실재한다는 것이 이미 확인되었으므로, 단순 "컬럼 수 고정값과 다르면 에러"는 알려진 정상 케이스까지 막는다. 반대로 "다르면 무시"는 이번에 발견한 이동사유코드처럼 의미 있는 데이터를 잃는다. 파일 종류별 허용 컬럼 수(예: `주소_변동분.txt`=[11], `지번_변동분.txt`=[11], `관련지번_변동분.txt`=[12], `부가정보_변동분.txt`=[9])를 코드에 명시적으로 선언해 두는 것이 "알려진 것은 유연하게, 모르는 것은 안전하게 막는다"는 원칙에 가장 잘 맞는다.

### 적재 방식 — management command 골격

Django management command로 구현한다(모델군별 1개, 예: `load_road_data`, `load_address_data`). 공통 골격:

- `--file`(필수): 적재할 원본 파일 경로
- `--dry-run`(플래그): 실제 DB 쓰기 없이 파싱·검증 결과만 출력
- `--batch-size`(옵션, 기본값 예: 1000): `bulk_create`/`bulk_update` 단위
- 트랜잭션 범위: 파일 전체를 하나의 트랜잭션으로 감싸지 않고 **배치 단위로 `transaction.atomic()`**을 건다 — 대용량 파일(수십만 행)에서 통짜 트랜잭션을 쓰면 중간 실패 시 처음부터 재시작해야 해 비효율적이다.
- **반드시 Django ORM(`Model.objects.create`/`bulk_create`/`update_or_create` 등)을 통해서만 적재한다.** [etl-principles.md](etl-principles.md) §3에서 확정한 대로, SQLite는 `on_delete`를 DB 레벨이 아니라 ORM 레벨에서만 강제하므로 raw SQL로 적재/삭제하면 `PROTECT`/`CASCADE` 보호가 전혀 적용되지 않는다.

## 2. 적재 순서(의존성 순서) 설계

FK 의존 그래프(구현된 모델 기준):

```
RoadName ← RoadSegment ← Address ← AddressJibun
                              ↑         ↑
                       AddressAdditionalInfo   LegalRegion(미확보)
```

### LegalRegion 미확보로 인한 AddressJibun 적재 문제

`AddressJibun.legal_region`은 `null=True`가 아닌 필수 FK다(`ForeignKey(LegalRegion, on_delete=PROTECT)`, null 허용 명시 없음 = NOT NULL). `LegalRegion`이 비어 있으면 `AddressJibun`의 어떤 행도 이 FK 없이는 만들 수 없다.

| 방식 | 장점 | 단점 |
|---|---|---|
| (a) `LegalRegion` 확보 전까지 Address 계열 적재 전체를 보류 | 데이터 정합성 100% 보장, 모델 변경 없음 | `Address`/`AddressAdditionalInfo`(법정동에 의존하지 않음)까지 불필요하게 함께 막힌다 |
| (b) `Address`/`AddressAdditionalInfo`는 먼저 적재하고 `AddressJibun`만 `LegalRegion` 확보 후로 미룸 | 실제로 막힌 부분(`AddressJibun`)만 최소한으로 보류, 나머지는 지금 진행 가능 | "주소는 있는데 지번 정보는 없는" 과도기적 상태가 생긴다(단, 사실을 그대로 반영한 것일 뿐 데이터 오류는 아님) |
| (c) `AddressJibun.legal_region`을 `null=True`로 모델 변경 | 지금 바로 지번까지 전부 적재 가능 | **모델 변경이 필요하다**(이번 스텝 범위 밖, "하지 말 것"에 위배). 법정동 FK가 nullable이 되면 address-design-proposal-v2.md §2가 확정한 "실제 FK로 연결한다"는 판단의 엄밀성이 흐려진다 |

**추천(확정): (b).** 근거: `Address`와 `AddressAdditionalInfo`는 모델 그래프상 `LegalRegion`에 전혀 의존하지 않으므로 이들까지 막을 이유가 없다. `AddressJibun`만 정확히 그 부분만 보류하는 것이 (a)보다 정밀하고 실익이 크다. (c)는 이번 스텝에서 금지된 모델 변경일 뿐 아니라, 이미 승인된 설계 판단을 이유 없이 완화하는 것이라 채택하지 않는다.

### 적재 순서 최종안

1. `RoadName`
2. `RoadSegment`(RoadName 의존) — 단, 필드 매핑 TODO 다수([etl-source-mapping.md](etl-source-mapping.md) §2)이므로 실제 구현 전 재검증 필요
3. `Address`(RoadSegment 의존) — **지금 진행 가능**
4. `AddressAdditionalInfo`(Address 의존, 1:1) — **지금 진행 가능**
5. ~~`LegalRegion`/`AdministrativeRegion`/`RegionMapping`~~ — 원천 미확보, 별도 스텝
6. `AddressJibun`(Address + LegalRegion 의존) — **LegalRegion 확보 전까지 보류**
7. ~~`Building`~~(LegalRegion + RoadSegment 의존) — 원천 미확보, 별도 스텝
8. ~~`DetailAddress`~~(Building 의존) — 원천 미확보, 별도 스텝

## 3. "변동분" 데이터의 의미 재확인

지금 확보된 파일은 전부 "변동분"(배포 주기 동안 바뀐 레코드만 담은 델타)이다. `change_reason_code`에 31(신규)/34(수정)/63(폐지) 같은 "변화"를 나타내는 코드가 있다는 것 자체가, 이 파일이 "현재 시점의 전체 스냅샷"이 아니라 "이전 스냅샷 대비 변경사항"이라는 증거다.

**따라서 변동분만으로는 처음부터 전체 데이터베이스를 구성할 수 없다.** 예를 들어 "34(수정)" 레코드를 변동분에서 받았을 때, 수정 전 값은 이 파일에 없다 — DB에 그 관리번호의 기존 행이 이미 있어야 "수정"으로 처리할 수 있다. 최초 적재 시점에는 아무것도 없으므로 **"전체자료"(전체분) 파일이 별도로 필요하다**(이전 대화에서 "전체자료의 마지막 월을 클릭해 전체분을 다운로드"라는 안내가 있었던 것과 일치).

전체분 파일의 실제 컬럼 구조는 이번에 검증하지 못했다(지금 확보된 것은 전부 "_변동분" 파일뿐) — **TODO**로 남긴다. 다만 로직 차이는 분명하다:
- **전체분 적재**: 대상 테이블을 비우거나(최초 1회), 관리번호 기준으로 전부 `update_or_create`.
- **변동분 적재**: `change_reason_code`에 따라 분기 — 신규(31)면 `create`, 수정(34)이면 기존 행 `update`, 폐지(63)면 물리 삭제가 아니라 `is_active=False` 갱신(Region/Road/Address/Building 전체에서 지금까지 일관되게 지켜온 "폐지돼도 삭제하지 않고 `is_active`로 표시" 원칙을 여기서도 그대로 따른다).

**추천(확정)**: 이번 단계(설계)에서는 "전체분 최초 적재"와 "변동분 증분 갱신"을 **구조적으로 구분되는 두 개의 적재 모드**로 설계해 둔다(management command에 `--mode full|delta` 옵션 또는 별도 커맨드 — 구체적 형태는 실제 구현 스텝에서 결정). 다만 실제 구현·정교화는 전체분 파일 실물을 확보한 뒤로 미룬다. 지금은 변동분 파일만 있으므로, 다음 구현 스텝은 **"변동분 증분 갱신" 경로부터 구현**하고 "전체분 최초 적재" 경로는 전체분 파일을 확보하는 대로 이어서 구현하는 순서를 추천한다 — 검증할 실제 파일이 없는 상태에서 전체분 경로를 먼저 완성하려 하지 않는다.

## 4. 검증(validation) 전략

- **적재 후 건수 확인**: 원본 파일의 실제 라인 수와 DB에 생성/갱신된 행 수를 비교한다. 차이가 나면(컬럼 수 불일치로 스킵된 행 등) 사유를 로그로 남긴다.
- **샘플 조회**: 적재 후 무작위 N건(예: 10건)을 원본 파일의 원래 행과 DB 값을 나란히 비교하는 스팟체크 — 특히 CP949→UTF-8 변환 중 인코딩 깨짐 여부를 눈으로 확인하기 좋다.
- **FK 무결성 확인**: Django ORM으로 적재하면 하드 FK(`RoadSegment.road_name`, `Address.road_segment` 등)는 DB가 이미 강제하므로 별도 검증이 필요 없다(위반 시 적재 자체가 실패). 다만 **소프트 링크**(FK 없는 관계, 예: `Building`↔`Address`의 4컬럼 매칭)는 DB가 강제하지 않으므로, 적재 후 `Building.matching_addresses()`를 전수 실행해 "매칭 0건" 비율을 통계로 남기는 것을 추천한다 — 이 통계가 building-design-proposal.md §2의 "매칭이 항상 존재하는지" TODO에 대한 실증 자료가 된다.
- **코드값 분포 확인**: 이번 조사에서 `Address.change_reason_code`에 예상 못한 값(51/70/71/79)이 있다는 것을 발견했다([etl-source-mapping.md](etl-source-mapping.md) §4). 적재 후 `change_reason_code`별 건수 집계(예: `Address.objects.values('change_reason_code').annotate(count=Count('id'))`) 같은 분포 확인을 표준 검증 루틴에 포함시켜, 향후 새 배치에서 또 다른 미확인 코드가 나오면 바로 알아챌 수 있게 한다.
- 위 항목들의 실제 구현(관리 명령의 서브커맨드나 별도 검증 스크립트)은 다음 실제 ETL 구현 스텝에서 진행한다. 이번 스텝은 "무엇을 어떻게 검증할지"의 설계만 다룬다.

## 5. 적재 시맨틱스 (Phase A, `load_road_data`/`load_address_data` 구현 전 설계)

행안부 안내 문구("이동사유코드는 변동분으로 제공되며, 데이터를 갱신하여 최신상태로 유지할 수 있다 — 31: INSERT 수행, 34: UPDATE 수행, 63: DELETE 수행")를 근거로, 변동분 로더는 모든 행을 단순 upsert하지 않고 `change_reason_code`(또는 동일 개념 필드)에 따라 실제로 분기해야 한다. 모델별로 이 분기가 실제로 가능한지가 다르다 — 아래에서 모델별로 판단 근거를 남긴다.

### 5.1 `Address` — 완전 매핑, 분기 가능 (§8, 변경사유코드 컬럼 확정)

- **31(신규)**: `management_no`로 기존 행이 있으면 **덮어쓰지 않고 경고 로그 후 스킵**한다. 근거: 이미 존재하는데 "신규" 신호가 다시 온다는 것은 배치 재전송이나 데이터 이상 가능성을 뜻하므로, 조용히 덮어쓰면 그 이상 징후를 놓친다 — 사람이 확인할 수 있도록 로그로만 남긴다.
- **34(수정)**: `management_no`로 기존 행을 찾아 갱신한다. 없으면 경고 로그 후 스킵한다. 근거: 지금은 변동분만 있고 전체분이 아직 적재되지 않았으므로([etl-architecture-proposal.md §3](#3-변동분-데이터의-의미-재확인) 기존 결론), 초기 배치 구간에서 "수정 대상이 아직 없는" 상황은 버그가 아니라 예상된 과도기적 현상이다 — 에러로 전체를 중단시키지 않는다.
- **63(폐지)**: `management_no`로 기존 행을 찾아 행의 나머지 필드값으로 갱신하면서 **`is_active=False`로 soft delete**한다(물리 삭제 안 함). 근거: Region/Road/Building 전체에서 일관되게 지켜온 "폐지돼도 이력을 남기기 위해 삭제하지 않고 `is_active`로 표시" 원칙을 Address에도 그대로 적용한다. 기존 행이 없으면 경고 로그 후 스킵(폐지할 대상 자체가 없음).
- **미확인 코드(51/70/71/79)**: `management_no` 기준 **upsert**(있으면 갱신, 없으면 생성)로 처리하되 **`is_active`는 건드리지 않는다**. 근거: 이 4개 코드는 실제 데이터에서 유의미한 건수로 관찰되었으나([etl-source-mapping.md](etl-source-mapping.md) §4) 그 의미를 확인할 수 있는 근거 문서가 프로젝트에 전혀 없다. "폐지"로 추측해 `is_active=False`를 걸면 실제로는 살아있는 주소를 잘못 비활성화할 위험이 있고, 반대로 스킵하면 실제 데이터를 조용히 잃는다 — 두 위험 중 어느 쪽도 선택하지 않는 upsert(+is_active 미변경)가 가장 안전한 절충안이다. 매 행 경고 로그로 "미확인 코드, 의미 확인 필요"를 남겨 추후 조사 근거를 쌓는다.

### 5.2 `AddressAdditionalInfo` — 자체 변경사유코드 없음, 단순 upsert

§10 스키마(9컬럼)에는 변경사유코드/이동사유코드 컬럼이 아예 없다 — Address와 1:1 테이블 스플릿이라 생명주기는 전적으로 Address 쪽 코드가 결정한다. 따라서 `management_no`로 대응하는 `Address`를 찾아 **upsert**(`update_or_create`)로만 처리한다. 대응하는 `Address`가 없으면(먼저 적재되어 있어야 함) 경고 로그 후 스킵한다.

### 5.3 `RoadName`/`RoadSegment` — **분기 불가, upsert로 폴백(중요한 실데이터 제약)**

이번 스텝에서 모델 필드를 다시 확인한 결과, `RoadSegment`에는 `is_active` 필드가 없다(Address/Building/Region류와 달리 도로명 "구간" 단위에는 유효 여부 개념을 두지 않았다 — road-design-proposal.md 당시 결정). `RoadName`에는 `is_active`가 있지만, [etl-source-mapping.md §2](etl-source-mapping.md)에서 확인했듯 실제 17컬럼 원본 파일에는 **Address의 변경사유코드(31/34/63 2자리 코드)에 대응하는 확정된 컬럼이 아예 없다** — 후보로 지목된 12번 컬럼("0 또는 1" 단일 문자)은 여전히 TODO 상태인 `사용여부`(사용/미사용 이분 상태)일 뿐, "신규/수정/폐지" 3종 액션 코드가 아니며 자릿수 형식도 Address의 것과 다르다.

**결론(이번 스텝 한정 확정)**: `load_road_data`는 `RoadName`/`RoadSegment` 모두 자연키(`RoadName.code`, `(RoadName, segment_no)`) 기준 **plain upsert**(`update_or_create`)만 수행한다 — INSERT/UPDATE/DELETE 분기를 시도하지 않는다. 이는 §5.1/§5.2와 다른 정책이지만, 신뢰할 수 있는 액션 코드 신호가 원천에 없는 상태에서 분기를 강행하면 근거 없는 추측이 되기 때문에 의도적으로 다르게 간다.

**알려진 한계(TODO로 명시)**: 이 폴백 때문에 이번 로더는 **폐지된 도로명/구간을 전혀 감지하지 못한다** — 12/13/14번 컬럼의 매핑이 사용여부/변경이력사유까지 확정되기 전까지는 구조적으로 불가능하다. 14번 컬럼("변경이력정보")만 이번 스텝에서 확정 매핑해 원본 그대로 보존하지만(추정 없이 raw 저장), 이것만으로 폐지 여부를 판단하지는 않는다. 더 넓은 실데이터 샘플(사용여부가 다른 도로, 폐지된 도로 포함)로 12/13번 컬럼이 확정되면 이 절은 재작성되어야 한다.

### 5.4 공통 구현 원칙

- 트랜잭션은 배치 단위(`--batch-size`)로 `transaction.atomic()`을 걸고, `--dry-run`일 때는 배치 끝에서 `transaction.set_rollback(True)`로 되돌린다 — 실제 조회/쓰기 경로를 dry-run에서도 동일하게 실행시켜(쓰기 자체를 건너뛰는 별도 분기를 두지 않음) 문법·제약조건 오류까지 dry-run으로 잡을 수 있게 한다.
- 컬럼 수 검증은 §1에서 확정한 화이트리스트 방식을 그대로 따른다(파일 종류별 허용 컬럼 수 목록, 목록 밖 컬럼 수는 해당 라인만 스킵하고 라인 번호 포함 경고 로그).
- `road_range_start`/`road_range_end`(도로구간 시작/끝 기초번호)는 이번 확보된 변동분 파일(17컬럼) 어디에도 대응 컬럼이 없어 매핑하지 않는다 — blank로 저장되고, 실행 시 로그와 이 문서에 그 사실을 명시한다. 전체분 파일 확보 시 재검토 필요(TODO, 미해결).

### 5.5 `AddressJibun` — 자체 변경사유코드 없음, `LegalRegion` 선행 적재 필수 (2026-07-29 추가)

실제 "전체분" `지번_시도.txt` 파일(예: `지번_세종특별자치시.txt`)을 열어 source-schema-reference.md §9(11컬럼)와 컬럼 순서까지 정확히 일치함을 확인했다: 관리번호/일련번호/법정동코드/시도명/시군구명/법정읍면동명/법정리명/산여부/지번본번/지번부번/대표여부. `AddressJibun` 모델은 시도명/시군구명/법정읍면동명/법정리명 4개 텍스트 컬럼을 저장하지 않는다(`legal_region` FK로 이미 도달 가능 — Region/Road에서부터 지켜온 "FK로 갈 수 있는 텍스트를 중복 저장하지 않는다" 원칙과 동일).

- **변경사유코드 자체가 없다**(§9엔 그런 컬럼이 없음) — `AddressAdditionalInfo`와 마찬가지로 분기 없이 **`(address, sequence_no)` 자연키 기준 upsert**만 수행한다.
- **`address` 매칭**: `관리번호`로 `Address`를 찾는다. 없으면 스킵(경고) — `Address`가 먼저 적재돼 있어야 한다(§2 적재 순서 원칙 그대로).
- **`legal_region` 매칭**: `법정동코드`(10자리)로 `LegalRegion.code`를 찾는다. **`LegalRegion`은 원천이 전혀 확보되지 않아(§2 "LegalRegion 미확보로 인한 AddressJibun 적재 문제" 참고) 현재 항상 0건이다** — 즉 이 로더를 지금 실행하면 코드 자체는 정상 동작해도 매칭되는 `LegalRegion`이 하나도 없어 **모든 행이 스킵된다.** 이는 로더의 결함이 아니라 §2에서 이미 확정된, 아직 해소되지 않은 선행조건 문제를 그대로 반영한 것이다 — `LegalRegion` 원천(별도의 "법정동코드" 데이터셋, 이번 "주소DB 전체분" zip에는 포함되어 있지 않음)을 확보해 먼저 적재해야 실제로 행이 쌓이기 시작한다.
- **대표여부 무결성**: `AddressJibun`엔 이미 "주소당 대표지번 최대 1건" partial unique 제약이 있다(address-design-proposal-v2.md에서 확정) — 이 로더는 그 제약을 우회하지 않는다. 원천 데이터 자체가 관리번호당 대표여부=1인 행을 최대 1개만 가진다는 전제이며, 위반 시 그 배치만 에러로 집계된다(다른 로더와 동일한 배치 단위 예외 처리).

### 5.6 `Building` — 실제 정부 배포 가이드 PDF로 컬럼 순서 재검증, `LegalRegion` 선행 적재 필수 (2026-07-29 추가)

이번엔 소스 확인 방식을 한 단계 더 높였다 — 지금까지는 실제 데이터 파일을 열어 컬럼을 역추적했지만, 이번엔 zip에 실제로 동봉된 정부 공식 가이드 PDF(`[가이드]건물DB 활용방법.pdf`, 24쪽, 행정안전부/한국지역정보개발원)의 "붙임1(1/3) 건물정보" 레이아웃 표를 직접 읽었다. 이 표(31개 컬럼, 컬럼명·크기·비고 전부 명시)를 실제 `build_세종.txt`(56,259행) 표본 행과 대조해 완전히 일치함을 확인했다 — source-schema-reference.md §11(사용자 제공 화면 캡처 기준)과도 값 자체는 같았지만, 이번엔 스크린샷이 아니라 원천 zip에 실제로 포함된 공식 문서로 재확인했다는 점에서 신뢰도가 한 단계 더 높다.

컬럼 순서(1-idx): 법정동코드/시도명/시군구명/법정읍면동명/법정리명/산여부/지번본번/지번부번/도로명코드/도로명/지하여부/건물본번/건물부번/건축물대장건물명/상세건물명/**건물관리번호(PK)**/읍면동일련번호/행정동코드/행정동명/우편번호/우편일련번호/다량배달처명/이동사유코드/고시일자/변동전도로명주소/시군구용건물명/공동주택여부/기초구역번호/상세주소여부/비고1/비고2. `Building` 모델의 31개 필드 전부와 정확히 1:1로 대응한다(시도명/시군구명/법정읍면동명/법정리명/도로명 5개만 텍스트 컬럼 미저장 - `legal_region`/`road_segment` FK로 이미 도달 가능, Region/Road부터 지켜온 원칙 그대로).

- **`legal_region` 매칭**: 법정동코드(10자리)로 조회. `AddressJibun`과 완전히 동일한 이유로 **`LegalRegion`이 아직 확보되지 않아 지금 실행하면 전량 스킵된다**(§2, §5.5) — 로더 결함이 아니라 알려진 선행조건 미충족.
- **`road_segment` 매칭**: (도로명코드, 읍면동일련번호) 조합으로 조회 — `Address`/`AddressJibun`과 동일한 자연키.
- **변경사유코드 분기**: `ChangeReasonCode`(31/34/63/72/73)가 이미 모델에 5개 값 전부 정의돼 있다(building-design-proposal.md 구현 시점에 확정) — Address의 5.1과 같은 분기(31 신규는 기존 있으면 스킵, 34 변동/63 폐지는 기존 없으면 스킵, 63/72는 `is_active=False`)를 그대로 적용한다. **실제 "전체분" 파일에서 이 컬럼이 항상 빈 문자열임을 확인했다**(주소_시도.txt와 동일한 패턴 - 전체 스냅샷은 "무엇이 바뀌었는지" 개념이 없음) — `load_address_data`에서 이미 만든 `CODE_FULL_SNAPSHOT` 처리와 같은 원리로, 빈 값은 "미확인 코드"로 취급해 매 행 경고를 남기지 않고 조용히 upsert만 한다.
- **72/73 처리**: 72(건물군내 일부 건물 폐지)는 63과 같은 의미(그 건물만 사라짐)로 취급해 폐지와 동일하게 처리하고, 73(건물군내 일부 건물 생성)은 31과 같은 의미로 취급해 신규와 동일하게 처리한다 — PDF 붙임1의 비고란이 이 두 코드를 각각 "신규"/"폐지" 그룹으로 명시적으로 묶어 둔 것을 그대로 따른 것이다(4.2.2절 "이동사유코드/변경사유/갱신방법" 표).

### 5.7 `LegalRegion` — 처음으로 "파이프+헤더없음" 전제가 깨진 원천, 자기참조 계층 적재 (2026-07-30 추가)

`LegalRegion` 원천(법정동코드 전체자료, code.go.kr, source-schema-reference.md §14)을 실제로 확보해 열어보니, 이 문서 도입부(§0)와 [etl-principles.md](etl-principles.md)가 "모든 원천 공통"이라고 전제해 둔 "파이프 구분자, 헤더 없음" 규칙이 **처음으로 깨졌다** — 이 파일은 탭 구분자 + 헤더 1줄이다(§14). 지금까지의 모든 원천이 business.juso.go.kr 한 곳에서 나온 반면 이건 완전히 다른 기관(행정표준코드관리시스템)이 배포하는 파일이라 형식 자체가 다르다.

**파싱 인프라 확장**: `_etl_common.py`의 `iter_pipe_rows()`(파이프 전용, 헤더 없음 전제)를 건드리지 않고, 구분자·헤더 유무를 인자로 받는 `iter_delimited_rows(path, expected_column_counts, delimiter, skip_header)`를 새로 추가했다 — `iter_pipe_rows()`는 이제 이 함수를 `delimiter='|', skip_header=False`로 호출하는 얇은 래퍼가 됐다(기존 4개 로더의 동작은 전혀 안 바뀜). `services.validate_source_file()`도 파이프를 먼저 찾고 없으면 탭을 확인하도록 확장했다 — 업로드 화면의 "구분자 검증" 배지가 탭 파일에서도 정상적으로 통과하게 하기 위함이다(라벨도 "구분자(|) 검증" → "구분자 검증"으로 일반화, 특정 구분자를 전제하지 않도록).

**레벨/부모 판별 — 코드 자릿수로만 판단, 공백 개수는 신뢰 불가**: §14에 기록했듯 법정동명은 계층 전체를 이어붙인 문자열이라 공백 개수로 레벨을 판별하려 했으나, "시 안에 일반구가 있는" 지역(용인시 처인구 등)은 같은 공백 개수(4개)가 실제로는 서로 다른 레벨(읍면동 vs 리)을 가리키는 사례를 실측으로 발견했다 — 그래서 레벨 판별은 반드시 코드 자릿수 기준으로만 한다: 뒤 2자리(리)가 '00'이 아니면 RI, 그다음 3자리(읍면동)가 '000'이 아니면 EMD, 그다음 3자리(시군구)가 '000'이 아니면 SIGUNGU, 나머지는 SIDO. 부모 코드는 자기 레벨보다 한 단계 상위의 자릿수 그룹을 '0'으로 채워서 만든다(예: RI 행의 부모 EMD 코드 = 앞 8자리 + '00').

**적재 순서 — 파일 자체가 코드 오름차순 정렬돼 있음을 실측 확인했지만(53,387행 전수, 위반 0건) 로더는 이 정렬에 의존하지 않는다**: 전체 행을 한 번에 메모리에 올려(53,387행 수준이라 부담 없음) 레벨별로 나눈 뒤 SIDO→SIGUNGU→EMD→RI 순서로 처리한다 — 정렬 여부와 무관하게 항상 부모가 먼저 만들어짐을 보장한다.

**트랜잭션 — 다른 로더와 다르게 "배치 단위 커밋"을 안 쓴다**: `Address`/`Building` 등은 서로 독립된 행이라 1000행씩 배치 커밋 후 dry-run이면 배치 끝에서 롤백해도 문제가 없었다. `LegalRegion`은 자기참조 계층이라 자식 레벨이 부모 레벨의 존재를 조회로 확인해야 하는데, dry-run에서 배치마다 롤백하면 SIDO 배치가 롤백된 뒤 SIGUNGU 배치가 그 부모를 못 찾는 문제가 생긴다. 그래서 이 로더만 **전체를 하나의 `transaction.atomic()`으로 감싸고 dry-run이면 맨 끝에 한 번만 롤백**한다 — 같은 트랜잭션 안의 쓰기는 커밋 전에도 그 트랜잭션 내 조회에는 보인다는 일반적인 DB 동작을 이용한다. 53,387행 규모라 성능상 문제도 없다(수백만 행급인 Address/Building과 다름).

**변경사유 개념 없음 - 순수 upsert**: §14의 "폐지여부"는 존재/폐지 이분값일 뿐 Address의 변경사유코드 같은 신규/수정/폐지 액션 신호가 아니다 - `AddressAdditionalInfo`/전체분 스냅샷과 같은 이유로 분기 없이 `code` 기준 upsert만 하고, `is_active`는 폐지여부를 그대로 반영한다(폐지→False).

### 5.8 `DetailAddress` — 실제 파일로 §5(전체분보기 16컬럼) 재확인, `building_mgmt_no` 하드 FK 매칭 (2026-07-30 추가)

사용자가 실제 `202606_상세주소DB_전체분.zip`을 업로드해 `adrdc_sejong.txt`(16,702행)를 직접 열어 확인했다 — source-schema-reference.md §5(사용자가 공유한 실제 화면 캡처로 이번에 확정된 16컬럼 스키마)와 컬럼 수/순서가 완전히 일치한다. 파이프 구분자, 헤더 없음, CP949 — 지금까지의 business.juso.go.kr 원천들과 동일한 형식(§5.7의 LegalRegion만 예외였던 탭+헤더 형식이 아니다).

**`building` 매칭 — 5필드 소프트 링크가 아니라 `building_mgmt_no`(11번 컬럼) 직접 조회**: `DetailAddress` 모델은 detail-address-design-proposal.md §2의 설계대로 12~16번 컬럼(법정동코드/도로명코드/지하여부/건물본번/건물부번, "연계Key1~5")을 저장하지 않는다 — 11번 컬럼(건물관리번호, 25자)으로 `Building.objects.get(building_mgmt_no=...)`를 직접 조회한다(`building_mgmt_no`가 이미 `unique=True`라 결과가 항상 0건 또는 1건으로 명확함 - Building↔Address의 소프트 링크와 다른 이유가 바로 이것). 실제 파일의 고유 `건물관리번호` 1,771건 전부가 이미 적재된 `Building`(세종, 56,259행, 이전 세션에서 실적재됨)과 정확히 일치함을 조회로 확인했다 — `LegalRegion`/`Building` 선행조건이 이미 해소된 상태라 이번 로더는 (AddressJibun/Building 최초 구현 때와 달리) **실행하면 실제로 행이 쌓인다.**

**`이동사유코드`/`도로명주소관리번호` 매핑 불가 — 값이 비어서가 아니라 컬럼 자체가 파일에 없다**: §3(상세주소 표시, 18컬럼)에 있는 17번(도로명주소관리번호)/18번(이동사유코드)이 §5(전체분보기, 16컬럼)에는 **컬럼 자체가 존재하지 않는다**(이번에 확정한 §3/§5 관계 그대로). Address/Building의 "전체분이라 이동사유코드가 항상 빈 문자열"인 것과 다른 종류의 부재다 — 거긴 컬럼은 있는데 값이 빈 것이고, 여긴 컬럼 자체가 없다. `DetailAddress.road_address_mgmt_no`/`change_reason_code`는 두 필드 다 `blank=True`라 이 파일로 로드하는 모든 행은 기본값(빈 문자열)으로 남는다 — 로더가 이 두 필드를 아예 건드리지 않는다.

**변경사유 분기 없음 — 순수 upsert**: 위와 같은 이유(액션 코드 컬럼 자체가 없음)로 §5.2/§5.7과 같은 무분기 upsert만 한다. 자연키는 모델의 기존 `UniqueConstraint`(`sigungu_code, dong_seq_no, floor_seq_no, ho_seq_no, ho_suffix_seq_no`)를 그대로 쓴다.

**지하구분(10번 컬럼) → `is_underground_detail`**: 원본이 이미 0/1 두 값(모델의 `UndergroundDetailType`과 동일한 값 체계)이라 그대로 정수 변환만 하면 된다 — 분기나 매핑 테이블이 필요 없다.

**실측 확인(추측 없음)**: 실제 파일 16,702행 전수 확인 — 컬럼 수 전부 16(예외 없음), `시군구코드`는 전부 `36110`(세종 단일 지역), `층일련번호`/`호일련번호`는 단 한 건도 0(sentinel)이 아님(§4 "동 표시만" 폴드인 케이스가 이 파일에는 안 나타남 — 모델은 이미 그 케이스를 지원하지만 이 지역 데이터엔 없을 뿐), `호접미사일련번호`는 16,691/16,702건이 0(호접미사가 있는 행은 11건뿐).

**Building 미확보 시 스킵**: `Building`이 아직 로드되지 않은 지역이면(다른 15개 시도는 아직 그렇다) `building_mgmt_no`로 못 찾아 스킵 — 로더 결함이 아니라 §5.6/§5.5와 같은 알려진 선행조건 미충족.

### 5.9 영문도로명주소(`LegalRegionEnglishInfo`/`RoadNameEnglishInfo`) — 원본 행을 그대로 적재하지 않고 in-memory dedup 후 적재 (2026-07-30 추가)

상세 설계는 별도 문서 [english-name-design-proposal.md](english-name-design-proposal.md) 참고 — 새 모델 2개(`LegalRegionEnglishInfo`/`RoadNameEnglishInfo`) 신설이 있어 [[feedback-doc-before-code]] 원칙대로 그 문서에서 모델 설계 근거를 먼저 다뤘다.

**이 로더만의 특이점 — `read ≠ created+updated+skipped+errors`**: 원본 파일은 지번/건물 단위로 반복되는 행(세종 32,978행/서울 612,822행)이지만, 실제로 새로운 정보는 법정동코드당/도로명코드당 하나씩뿐임을 실측으로 확인했다(같은 코드끼리 영문명이 한 번도 충돌하지 않음, §15/design 문서 §1). 그래서 파일을 한 번 스캔해 `{법정동코드: 영문 4종}`/`{도로명코드: 영문 도로명}` 두 dict로 모은 뒤, dict 크기만큼만(세종 140+1,137=1,277건, 서울 470+13,943=14,413건) upsert한다 — `read`는 원본 스캔 행 수 그대로 두고 `created`/`updated`/`skipped`/`errors`는 이 dedup된 대상 기준으로 집계되는 게, 다른 모든 로더(1행=1처리결과)와 다른 이 로더만의 의도된 비대칭이다.

**매칭**: `legal_region`은 법정동코드로, `road_name`은 도로명코드로 각각 `.filter(code=...).first()` 조회 - 둘 다 없으면 각각 독립적으로 스킵(한쪽만 없어도 다른 쪽은 정상 처리).

**변경사유 분기 없음**: 이동사유코드 컬럼 자체가 실측상 전체분 파일에서 항상 빈 문자열이라(§15) 분기 없이 코드 기준 upsert만 한다.

### 5.10 `AdministrativeRegion` — 이 프로젝트 최초의 CSV(쉼표+따옴표) 원천, 최신 스냅샷만 선별 적재 (2026-07-30 추가)

원천 상세는 source-schema-reference.md §16 참고. `AdministrativeRegion` 모델 자체는 region-design-proposal.md에서 이미 구현 완료돼 있어(필드 변경 없음), 이번 스텝은 순수하게 로더/파싱 인프라만 신규다.

**파싱 인프라 확장 — `csv` 모듈 기반 신규 헬퍼**: 지금까지 4가지 구분자 조합(파이프+헤더없음, 탭+헤더있음)은 전부 `line.split(구분자)`로 충분했다. 이 원천은 **RFC 4180 방식 따옴표 필드**(값 안의 쉼표/줄바꿈을 큰따옴표로 감쌈)를 실제로 쓰기 때문에 그 방식이 근본적으로 안 통한다(§16에서 실측: 나이브 줄 분리 시 584,262"줄", 그중 다수가 컬럼 수 1/5/10으로 깨짐 — 실제 논리적 레코드는 582,162개, `csv.reader`로만 정확히 나옴). `_etl_common.py`에 `iter_csv_rows(path, expected_column_counts, encoding='cp949', skip_header=True)`를 `csv.reader` 기반으로 새로 추가한다 — 기존 `iter_pipe_rows`/`iter_delimited_rows`는 전혀 건드리지 않는다(성격이 다른 별개 파서).

`source_data/services.py`의 `validate_source_file()`(업로드 시점 처음 200줄만 샘플링하는 가벼운 검증)은 나이브 `line.split(',')`인 채로 쉼표를 세 번째 구분자 후보(파이프→탭→쉼표)로만 추가한다 — 실제 파일의 따옴표/줄바꿈 문제는 1,582번째 줄부터 나타나서 200줄 샘플 안에서는 걸리지 않기 때문에, 검증 단계는 나이브해도 안전하다(실측 확인). 반면 실제 로더는 파일 전체를 다뤄야 하므로 반드시 `iter_csv_rows`를 써야 한다 - "가벼운 검증"과 "실제 적재"가 서로 다른 엄밀함의 파서를 쓰는 첫 사례.

**적재 시맨틱스**:
- **최신 스냅샷만 선별**: 파일을 한 번 스캔해 `개정일자` 최댓값을 구한 뒤, 그 날짜의 행만 처리한다(§16 - 이 파일은 142개 날짜의 전체 이력을 누적 수록). 다른 날짜의 행은 stats에서 별도 집계 없이 조용히 건너뛴다(이 로더가 원래 "현재 상태만 다룬다"는 전제 자체이지, 스킵/에러가 아님).
- **행정동코드가 빈 행은 제외**: §16에서 확인한 대로 "배경여부" 컬럼이 신뢰할 수 있는 신호가 아니라, 행정동코드 자체가 비어 있는지로 판별한다.
- **레벨/부모**: `LegalRegion`처럼 자릿수로 계산하지 않는다 - 이 원천은 부모 코드가 이미 컬럼으로 직접 제공된다. 레벨은 최신 스냅샷의 실제 코드 길이(2/5/8자리 = 시도/시군구/읍면동)로 판별하고, 부모가 없는 시도 레벨부터 순서대로 처리한다(LegalRegion과 동일하게 SIDO→SIGUNGU→EMD 순서 처리, `RegionLevel`을 그대로 재사용 - RI는 쓰지 않음).
- **부모 코드 컬럼이 레벨마다 다르다 — 설계 단계 가정이 실제 dry-run에서 틀린 것으로 드러남**: 처음엔 "부모행정동코드(컬럼7) 하나만 쓰면 된다"고 가정했으나(최상위행정동코드는 부모 체인으로 도달 가능한 중복 정보로 보고 저장 안 하기로 했었음), 실제 파일로 `--dry-run`을 돌려 보니 시군구 레벨 행 전체(4,032건)가 "부모를 찾을 수 없음"으로 스킵됐다. 원인: 시군구 레벨 행의 부모행정동코드는 실제로는 **자기 자신의 코드와 똑같은 값**이 들어 있다(예: 연제구 행정동코드=21130, 부모행정동코드=21130도 21130) - 진짜 부모(시도 2자리 코드)는 오히려 최상위행정동코드 컬럼에 들어 있었다(연제구 → "21"). 읍면동 레벨 행은 반대로 부모행정동코드가 정확히 5자리 시군구 코드를 담고 있어 문제가 없었다. 그래서 **레벨별로 다른 컬럼을 부모 조회 키로 쓴다** - 시군구는 최상위행정동코드, 읍면동은 부모행정동코드. 최신 스냅샷 전체(시군구 264건, 읍면동 3,556건)로 이 규칙이 예외 없이 성립함을 실측 확인했다(부모를 못 찾는 행 0건) - dry-run이 실제로 DB에 아무 것도 안 남기고 이 설계 오류를 실행 전에 잡아낸 사례.
- **중복 코드는 자연키 upsert로 흡수**: 같은 최신 스냅샷 안에서도 코드 중복이 실제로 있으나(§16) 이름/부모가 완전히 같아 upsert가 그대로 안전하다 - 별도 예외 처리 불필요.
- **변경사유 분기 없음, `is_active` 항상 True**: 이 원천에 신뢰할 수 있는 폐지 신호가 없어(§16) 무분기 upsert만 하고, 로드되는 모든 행은 `is_active=True`로 유지한다. **알려진 한계**: 재적재 시 이전엔 있었는데 새 파일에 없어진(폐지된) 행정동을 감지하지 못한다 - diff 로직이 필요하나 범위 밖(§16 TODO 동일).

### 구현 완료 (2026-07-30)

설계를 구현하는 과정에서 위 "부모 코드 컬럼이 레벨마다 다르다" 발견 하나를 반영해 최종 완료했다(그 외 설계는 편차 없음).

**생성/수정된 파일**: `address/management/commands/_etl_common.py`(`iter_csv_rows` 신규) / `address/management/commands/load_administrative_region_data.py`(신규) / `source_data/models.py`(`SourceDataset.ADMINISTRATIVE_REGION` 신규, `LOADER_COMMAND_MAP` 연결) / `source_data/services.py`(`validate_source_file()` 쉼표 감지 추가, `COLUMN_COUNT_CANDIDATES[9]`에 추가, `FILENAME_HINTS`에 `'행정동'` 추가) / `source_data/migrations/0006_...`(choices 갱신, DB 스키마 영향 없음) / `address/tests.py`(`LoadAdministrativeRegionDataTests` 7개) / `source_data/tests.py`(`CommaDelimitedValidationTests` 3개 + `EstimateDatasetTests`에 2개, 기존 9컬럼 예시 테스트 1개를 31(BUILDING)로 교체).

**실제 데이터로 검증**: 사용자가 실제로 업로드했다가 "구분자를 찾을 수 없음"으로 검증 실패했던 파일(`국가데이터처_행정동 정보_20250704.csv`, pk=279, 582,162행)에 대해 수정 후 `process_uploaded_file()`을 재실행 — 검증 통과("VALIDATED"), 자동 추정도 파일명 힌트로 정확히 `ADMINISTRATIVE_REGION`으로 분류됨을 확인. 이어서 `start_load_run()`으로(CLI 우회 아님) dry-run을 처음 실행했을 때 시군구 레벨 전체가 스킵되는 걸 실제로 목격 → 위 원인 분석 → 코드 수정 → 재-dry-run(3,837 생성/212 갱신/스킵 0/에러 0, DB엔 여전히 0행 - 롤백 정상 확인) → 실제 적재까지 실행: **3,837건 실적재 성공**(시도 17/시군구 264/읍면동 3,556), 3단계 부모 체인 실제 확인(사직동→종로구→서울특별시).

**테스트**: `manage.py test` 313개(301+12) 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음.

**데이터셋 연결**: `SourceDataset.ADMINISTRATIVE_REGION`(신규) 추가, `LOADER_COMMAND_MAP`에 연결. 파일명 힌트 `'행정동'`을 `FILENAME_HINTS`에 추가(기존 `'법정동'`과 부분 문자열 충돌 없음 확인). `COLUMN_COUNT_CANDIDATES[9]`는 이미 `ADDRESS_ADDITIONAL_INFO`가 쓰고 있어 후보 2개짜리 모호한 항목이 되지만, 파일명 힌트가 항상 먼저 적용되므로 실사용에 문제없다(기존 컬럼 수 우선순위 설계 그대로).

### 5.11 `RegionMapping` — 법정동↔행정동 N:M 매핑, 이 프로젝트가 처음부터 필요로 했던 마지막 Region 원천 (2026-07-30 추가)

원천 상세는 source-schema-reference.md §17 참고. `RegionMapping` 모델도 region-design-proposal.md에서 이미 구현 완료돼 있어(필드 변경 없음) 이번 스텝 역시 로더/분류 인프라만 신규다.

**실제로 발생한 분류 충돌 — `'법정동'` 파일명 힌트가 이제 두 데이터셋에 겹친다**: 이 파일("국가데이터처_법정동 연계정보_20250602.csv")도 파일명에 "법정동"을 포함해, §5.10에서 등록한 `'행정동'` 힌트와 별개로 **기존 `'법정동'`(LEGAL_REGION) 힌트에 걸려 잘못 분류됐다** — 실측 컬럼 수(9)가 화면에 이미 나와 있었는데도 힌트가 컬럼 수보다 먼저 적용되는 원래 설계(§3) 때문에 컬럼 수 불일치가 무시됐다. `FILENAME_HINTS`에 더 구체적인 키워드 `'연계정보'`(REGION_MAPPING)를 `'법정동'`보다 **먼저** 등록해 해소한다 - "관련지번"을 "지번"보다 먼저 검사하는 것과 같은 원칙(구체적인 것 먼저). `COLUMN_COUNT_CANDIDATES[9]`도 이제 `ADDRESS_ADDITIONAL_INFO`/`ADMINISTRATIVE_REGION`/`REGION_MAPPING` 3개 후보가 되지만 역시 파일명 힌트가 항상 먼저 적용돼 실사용엔 문제없다.

**적재 시맨틱스**:
- **최신 스냅샷만 선별**: §16의 `AdministrativeRegion`과 완전히 같은 이유(이 파일도 49개 개정일자 누적, §17) - 개정일자 최댓값만 처리.
- **매칭 컬럼 선택 — 실측으로 "행정동코드"가 아니라 "행정구역코드"를 써야 함을 확인**: 이 파일엔 행정동 쪽 코드가 두 컬럼(#5 행정구역코드, #6 행정동코드)이나 있는데, 실제로 우리 `AdministrativeRegion.code`와 값이 일치하는 건 **행정구역코드(#5)뿐**이다(§17에서 실측 확인 - "행정동코드"(#6)는 10자리라 우리 코드 체계(2/5/8자리)와 자릿수 자체가 다르고 이 프로젝트 어떤 테이블과도 안 맞는다). §5.10의 부모 코드 컬럼 혼동과 같은 종류의 함정이라, 이번엔 로더를 작성하기 전에 실제 값을 `AdministrativeRegion`/`LegalRegion`에 직접 대조해 미리 확인했다(같은 실수를 반복하지 않음).
- **매칭**: `legal_region`은 법정동코드(#7)로, `administrative_region`은 행정구역코드(#5)로 각각 `.filter(code=...).first()` 조회 - 둘 다 없으면 각각 독립적으로 스킵.
- **변경사유 분기 없음, `is_active` 항상 True**: §16과 동일 - 신뢰할 수 있는 폐지 신호가 없다. **알려진 한계도 §16과 동일**: 재적재 시 폐지된 매핑을 감지하지 못한다(diff 로직 범위 밖).
- **자연키 upsert**: `(legal_region, administrative_region)` 조합이 이미 모델의 `UniqueConstraint`라 그대로 upsert 키로 쓴다. 최신 스냅샷에서 이 조합 자체의 중복은 0건임을 실측 확인(§17).

### 구현 완료 (2026-07-30) — 이 프로젝트의 10개 도메인 모델 전부가 "정상 운영" 상태에 도달

설계를 편차 없이 그대로 구현했다(§5.10과 달리 이번엔 매칭 컬럼을 사전에 실측 대조해 뒀던 덕분에 dry-run에서 새로운 함정이 나오지 않았다).

**생성/수정된 파일**: `address/management/commands/load_region_mapping_data.py`(신규, `iter_csv_rows` 재사용) / `source_data/models.py`(`SourceDataset.REGION_MAPPING` 신규, `LOADER_COMMAND_MAP` 연결) / `source_data/services.py`(`FILENAME_HINTS`에 `'연계정보'`를 `'법정동'`보다 먼저 추가, `COLUMN_COUNT_CANDIDATES[9]`에 추가) / `source_data/migrations/0007_...`(choices 갱신) / `dashboard/services.py`(`RegionMapping` 행의 status_key를 `'no_dataset_mapping'`→`'operational'`로 갱신, 대응 `SourceDataset` 연결) / `address/tests.py`(`LoadRegionMappingDataTests` 7개) / `source_data/tests.py`(파일명 힌트 우선순위 테스트 1개) / `dashboard/tests.py`(`RegionMapping`이 이제 유일한 `no_dataset_mapping` 예시가 아니게 되면서, 그 상태를 실제로 보여주는 라이브 모델이 하나도 안 남아 관련 테스트 2개 - 요약/배지 각 1개 - 제거하고 `RegionMapping`이 `'operational'`임을 확인하는 테스트로 교체. `'no_dataset_mapping'` 키 자체는 `SOURCE_STATUS_LABELS`/템플릿에 남겨 둔다 - `RunStatus.PENDING`류의 구조적으로 죽은 값이 아니라, 앞으로 원천 없이 새 모델이 또 추가될 수 있는 실제 유효한 상태이기 때문).

**실제 데이터로 검증**: 사용자가 잘못 분류된 실제 업로드(pk=280, "법정동코드"로 오분류)를 지적 → 실제 `confirm-dataset` 엔드포인트로 `REGION_MAPPING`으로 재확정 → `start_load_run()`으로 dry-run(1,048,575행 읽음, 21,610 생성, 77 스킵 - 스킵된 법정동코드들은 현재 로드된 `LegalRegion`(53,387건) 스냅샷에 없는 값들로, 두 기관 배포 시점 차이에 따른 정상적인 데이터 격차로 판단, 원인 추측해서 억지로 고치지 않음) → 실제 적재까지 실행: **21,610건 실적재 성공**. 대시보드에서 10개 도메인 모델(법정동/행정동/법정동-행정동 매핑/도로명/도로명 구간/도로명주소/지번/부가정보/건물/상세주소) 전부가 "정상 운영"으로 표시됨을 Playwright로 확인 - 이 프로젝트의 Region 계열(3개)/Road 계열(2개)/Address 계열(3개)/Building/DetailAddress를 통틀어 최초로 전체 모델이 동시에 정상 운영 상태에 도달한 시점.

**테스트**: `manage.py test` 321개(322-1, 순감소는 이제 재현 불가능해진 라이브 배지 테스트 1개 제거분) 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음.

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 management command 코드 작성(`load_road_data`, `load_address_data`)~~ — 이번 스텝에서 구현됨(아래 "구현 완료" 섹션 참고). ~~`AddressJibun`/`Building`/`DetailAddress`/`LegalRegion` 로더는 여전히 범위 밖~~ — 2026-07-29~30 사이 4개 전부 구현 완료(§5.5~§5.8, 각 절의 "구현 완료" 섹션 참고). 이제 `SourceDataset` 8개 값 전부에 로더가 연결돼 있다.
- `RoadName`/`RoadSegment` 필드 매핑 TODO 확정(etl-source-mapping.md §2, 특히 12/13번 컬럼 — §5.3 참고)
- `AddressJibun`의 관련지번 전용 이동사유코드 컬럼 처리 방침 결정(모델 변경 필요 여부 포함)
- 전체분 파일 실물 확보 및 그 컬럼 구조 검증(전체분 로딩 모드는 여전히 미구현)
- ~~`LegalRegion`/`Building`/`DetailAddress` 원천 실물 확보 후 이 3개 모델군의 ETL 설계~~ — 셋 다 원천 확보 + 로더 구현 + 실데이터 적재까지 완료(§5.6~§5.8)
- `data/raw/` 디렉토리 실제 생성 및 원본 파일 배치(이번 스텝은 사용자 로컬 경로를 `--file` 인자로 직접 지정하는 방식만 다룸)

## 구현 완료 (2026-07-28)

§5의 설계를 그대로 구현했다. **실제 원본 데이터를 이 DB에 적재하는 실행은 이번 스텝에서 하지 않았다** — 사용자가 실제 파일 경로를 지정해 별도로 실행한다. 이번 스텝에서 한 것은 (1) 코드 구현, (2) `--dry-run`(배치 끝 `transaction.set_rollback(True)`)으로 실제 사용자 파일에 대한 파싱/제약조건 검증, (3) 트랜잭션을 수동으로 롤백하는 소량 합성 픽스처로 분기 로직 자체의 정확성 검증 — 셋 다 DB에는 아무 것도 남기지 않았다(각 검증 뒤 카운트 재확인함).

### 생성된 파일

- `address/management/__init__.py`, `address/management/commands/__init__.py` — 패키지 스캐폴딩
- `address/management/commands/_etl_common.py` — 공통 헬퍼(`iter_pipe_rows`: CP949 스트리밍 디코딩 + §1 화이트리스트 컬럼 수 검증, `parse_yyyymmdd`, `parse_flag`, `LoadStats`). 선행 언더스코어로 Django가 커맨드로 인식하지 않게 함.
- `address/management/commands/load_road_data.py` — `RoadName`/`RoadSegment` 로더
- `address/management/commands/load_address_data.py` — `Address`/`AddressAdditionalInfo` 로더

### 적재 시맨틱스 최종 정책 (§5과 동일, 구현에서 재확인)

- **Address(§5.1)**: `change_reason_code`로 분기. 31(신규)은 기존 존재 시 스킵(경고), 34(수정)은 기존 없으면 스킵(경고), 63(폐지)은 나머지 필드 갱신 + `is_active=False`(soft delete, Region/Road/Building과 동일 원칙), 기존 없으면 스킵. **미확인 코드(51/70/71/79 등)는 upsert 처리하고 `is_active`는 건드리지 않는다** — "폐지로 추측"과 "스킵으로 유실" 양쪽 위험을 모두 피하는 절충. 매 행 경고 로그로 추후 조사 근거를 남긴다.
- **AddressAdditionalInfo(§5.2)**: 자체 변경사유코드가 없어 순수 upsert. 대응 `Address` 없으면 스킵(경고) — Address가 먼저 적재되어 있어야 함.
- **RoadSegment의 DELETE 처리 방식 결정(§5.3, 이번 스텝에서 모델 재확인 후 확정)**: `RoadSegment`에는 애초에 `is_active` 필드가 없고(도로명 "구간" 단위엔 유효 여부 개념을 두지 않은 기존 설계), `RoadName.is_active`는 있지만 실제 17컬럼 원본에 Address식 2자리 액션 코드(31/34/63)에 해당하는 확정 컬럼이 없다(12번 컬럼은 "사용여부" 이분 상태 후보일 뿐 액션 코드가 아니고 여전히 TODO). **따라서 hard delete도 하지 않고 is_active soft-delete도 하지 않는다 — 자연키 기준 plain upsert(`update_or_create`)로 폴백**하며, 그 결과 이번 로더는 폐지된 도로명/구간을 감지하지 못한다는 한계를 명시적으로 문서화해 둔다(TODO, 12/13번 컬럼 확정 시 재작성 필요).
- **미확인 코드 처리 방침**: Address의 51/70/71/79는 위 upsert 정책, Road는 애초에 신뢰할 액션 코드 컬럼 자체가 없어 이 질문이 적용되지 않는다(전체 upsert).

### `--dry-run` 실행 결과

**A. 실제 사용자 파일 기준 (`~/Downloads/202606_주소DB_변동분.zip`, 스크래치패드에 임시 압축 해제 후 검증 뒤 삭제 — 저장소에는 두지 않음)**

- `load_road_data --dry-run` — `개선_도로명코드_변경분.txt` 전체(87,677행) 검증: `읽은 행=87677 생성=87677 갱신=0 스킵=0 에러=0`. 컬럼 수 불일치/에러 0건. 실행 전후 `RoadName`/`RoadSegment` 카운트 0/0으로 동일(롤백 확인).
- `load_address_data --dry-run` — `주소_변동분.txt`/`부가정보_변동분.txt`는 각 234만/78만 행으로 실행 시간이 커서(위 도로 파일 기준 추정 수십 분), 실제 파일의 앞 30만 행씩을 잘라 검증: `Address 읽은 행=300000 생성=0 갱신=0 스킵=300000 에러=0`, `AddressAdditionalInfo 읽은 행=300000 생성=0 갱신=0 스킵=300000 에러=0`. 스킵 사유는 전부 "선행 테이블이 비어 있음"(개발 DB에 `RoadSegment`/`Address`가 아직 하나도 없음 — 정상, 이번 스텝은 실적재를 하지 않으므로) — 컬럼 수 불일치나 파싱 에러는 0건으로, 파싱/인코딩/날짜변환 로직 자체는 실제 30만 행 규모로 깨끗하게 통과했다.

**B. 합성 소량 픽스처 (분기 로직 자체 검증용 — 개발 DB가 비어 있어 A만으로는 branch 로직까지 못 본다)**

`call_command`를 수동 `transaction.atomic()` + 강제 `RuntimeError`로 감싸 실행 후 전량 롤백(A와 동일하게 아무 것도 남기지 않음):

- `load_road_data` 1행(세종대로 샘플) → `생성=1`
- `load_address_data(Address)` 7행 → `생성=3 갱신=2 스킵=2`: 31 신규 생성, 같은 관리번호에 34 수정(필드 실제로 갱신됨 확인), 다른 관리번호 31 생성 후 63 폐지(`is_active=False`로 전환 확인), 34인데 기존 없어 스킵, 미확인 코드 99는 upsert로 생성, RoadSegment 없는 도로명코드는 스킵 — 설계한 7개 분기가 전부 기대대로 동작.
- `load_address_data(AddressAdditionalInfo)` 2행 → `생성=1 스킵=1`: 대응 Address 있는 행은 연결되어 생성, 없는 행은 스킵.
- 롤백 후 `RoadName`/`RoadSegment`/`Address`/`AddressAdditionalInfo` 카운트 전부 0 재확인.

### `road_range_start`/`road_range_end` 미매핑 반영 확인

- 코드: `load_road_data.py` 상단 docstring과 `handle()` 시작부에서 `self.stdout.write(...)`로 실행 시마다 고정 안내 로그를 남긴다(§5.4 정책 그대로).
- 문서: 위 §5.3/§5.4에 이미 명시. 이번 "구현 완료" 절에서 재확인 — 17컬럼 어디에도 대응 컬럼이 없어 두 필드 모두 모델 기본값(`blank=True`인 빈 문자열)으로 남고, 전체분 파일 확보 전까지 TODO로 유지된다.

## 구현 완료 (2026-07-29) — `AddressJibun`/`AddressAdditionalInfo` 단독 로더 신규 구현

§5.5(위)의 설계를 그대로 구현했다. 실제 "전체분" 배치(`202606_주소DB_전체분.zip`, source-file-management-design-proposal.md 후속 수정 절 참고)를 이미 검증·적재 시작한 상태에서 이어진 작업이다 — `개선_도로명코드_전체분.txt`(371,666행)는 dry-run(읽은 행=371666 생성=371666 갱신=0 스킵=0 에러=0, 컬럼 구조가 기존 변동분 파일과 완전히 동일함을 실측 확인)에 이어 실제 적재까지 실행했다.

### 생성/수정된 파일

- `address/management/commands/load_address_jibun_data.py` (신규) — `AddressJibun` 로더. §5.5 그대로 구현.
- `address/management/commands/load_address_additional_info_data.py` (신규) — `AddressAdditionalInfo` 단독 로더. `load_address_data --additional-info-file`이 항상 Address 파일과 짝을 이뤄야 했던 제약(§5.2 각주, 예전 TODO)을 해소한다.
- `address/management/commands/_etl_common.py` (수정) — `AI_*` 컬럼 상수와 부가정보 행 처리 로직(`process_additional_info_row`)을 `load_address_data.py`에서 이 파일로 옮겼다 — 두 번째 호출부(신규 단독 커맨드)가 생겨 공유가 실제로 필요해졌기 때문이지, 미리 일반화해 둔 것이 아니다. 로직 자체는 한 글자도 바뀌지 않았다(순수 이동).
- `address/management/commands/load_address_data.py` (수정) — 위 이동에 맞춰 `_process_additional_info_row` 메서드를 지우고 공유 함수 호출로 대체. `Address`/`RoadSegment` 임포트는 유지, 더 이상 쓰지 않는 `AddressAdditionalInfo` 임포트는 제거.
- `source_data/models.py`의 `LOADER_COMMAND_MAP`에 `ADDRESS_ADDITIONAL_INFO`→`load_address_additional_info_data`, `ADDRESS_JIBUN_REPRESENTATIVE`/`ADDRESS_JIBUN_RELATED`→`load_address_jibun_data` 추가(대표/관련 둘 다 같은 로더로 연결 — §9 스키마 자체가 대표여부 플래그 하나로 통합돼 있어 로더가 둘을 구분해 처리할 필요가 없다). 관련 주석의 "예전 TODO" 문구도 현재 상태로 갱신.
- `address/tests.py`에 `LoadAddressAdditionalInfoDataTests`(3), `LoadAddressDataAdditionalInfoCompanionRegressionTests`(1, 리팩터 전엔 이 경로 자체에 자동 테스트가 전혀 없었다), `LoadAddressJibunDataTests`(6, `LegalRegion` 미확보 상태를 실제로 재현해 스킵되는지까지 검증) 추가.
- `source_data/tests.py`의 두 기존 테스트(`test_has_loader_false_for_address_additional_info`, `test_trigger_run_without_loader_shows_error`)가 "`ADDRESS_ADDITIONAL_INFO`는 로더가 없다"는 이제는 틀린 전제로 작성돼 있어 실패했다 — 전자는 `has_loader=True`로 뒤집고 `AddressJibun`/`LegalRegion` 케이스를 각각 신규 테스트로 추가, 후자는 여전히 로더가 없는 `LEGAL_REGION`으로 예시를 교체했다.

### 실제 실행 결과

- `load_road_data`: dry-run(371,666행, 생성 예정 371,666/스킵 0/에러 0) 확인 후 실제 적재 실행 — 완료 시 `RoadName`/`RoadSegment` 카운트로 최종 확인(진행 상황은 `source_data.SourceFileLoadRun`으로 추적, 이 프로젝트의 표준 백그라운드 실행 방식 그대로).
- `AddressJibun`/`AddressAdditionalInfo`는 합성 픽스처(RoadName→RoadSegment→Address→LegalRegion을 갖춘 최소 시나리오)로 생성/갱신/스킵 분기를 전부 검증했다 — 실제 "주소_시도.txt"/`부가정보_시도.txt` 파일은 `Address` 적재가 아직 안 된 상태라(위 도로명코드 다음 순서) 이번 절에서는 실행하지 않았다. `지번_시도.txt`는 `LegalRegion` 자체가 없어 지금 실행해도 전량 스킵되는 것이 여전히 알려진 선행조건 미충족 상태다(§5.5, §2).

### 테스트 결과

전체 193개 테스트 통과(address 앱만 놓고 보면 82개). `manage.py makemigrations --check --dry-run` — 스키마 변경 없음(로더 코드만 추가, 모델 변경 없음).

## 구현 완료 (2026-07-29) — `load_building_data` 신규 구현

§5.6의 설계를 그대로 구현했다. 사용자가 실제 건물DB 배치(`~/Downloads/202606_건물DB_전체분.zip`, 149MB 압축)를 갖고 있어 이번엔 스크린샷이 아니라 **zip에 실제로 동봉된 정부 공식 가이드 PDF**(`[가이드]건물DB 활용방법.pdf`, 24쪽)의 "붙임1(1/3) 건물정보" 컬럼 레이아웃 표를 직접 읽어 컬럼 순서를 확정했다 — 실제 `build_세종.txt`(56,259행) 표본과 대조해 완전히 일치함을 확인했다(이 문서 §11의 사용자 화면 캡처 기준 값과도 일치하지만, 이번엔 원천 그대로의 공식 문서로 재확인해 신뢰도가 더 높다).

### 생성된 파일

- `address/management/commands/load_building_data.py` (신규) — `Building` 로더. §5.6 그대로 구현(31컬럼, `legal_region`/`road_segment` 소프트 링크 아님 FK 조회, `change_reason_code` 5개 값(31/34/63/72/73) 분기 + 빈 값(전체분 스냅샷) 조용한 upsert).
- `source_data/models.py`의 `LOADER_COMMAND_MAP`에 `BUILDING`→`load_building_data` 추가.
- `address/tests.py`에 `LoadBuildingDataTests`(11개 - 생성/전체분 upsert/LegalRegion 없음/RoadSegment 없음/31·34·63·72·73 분기/dry-run) 추가, `source_data/tests.py`에 `test_has_loader_true_for_building` 추가.

### 실제 데이터로 검증

합성 픽스처로 모든 분기(생성/갱신/폐지/스킵 2종/전체분 upsert/dry-run)를 먼저 검증한 뒤, **실제 `build_세종.txt`(56,259행)를 실제 앱을 통해 업로드 → 자동 데이터셋 추정("건물정보" 정확히 맞춤, 파일명에 한글 키워드가 없어 컬럼 수 31 매칭으로 판별됨) → dry-run 실행**까지 전 과정을 실제로 수행했다: 읽은 행 56,259 / 에러 0 — 즉 컬럼 매핑·타입 변환(정수/날짜/플래그) 로직이 실제 파일 전체에서 예외 없이 정상 동작함을 확인했다. 다만 **모든 행이 스킵됐다**(`LegalRegion` 미확보, `AddressJibun`/§5.5와 완전히 동일한 이유 — 로더 결함이 아니라 알려진 선행조건 미충족). `LegalRegion`이 없으면 실제 적재는 여전히 불가능하므로, 검증에 쓴 실제 업로드/로그는 확인 후 삭제했다(대용량 배치 전체를 실제로 적재하는 건 `LegalRegion` 확보 전까지 의미가 없다).

### 테스트 결과

전체 233개 테스트 통과. `manage.py makemigrations --check --dry-run` — 스키마 변경 없음(로더 코드만 추가).

## 구현 완료 (2026-07-30) — `load_legal_region_data` 신규 구현, 이 프로젝트의 LegalRegion 원천 미확보 문제 최종 해소

§5.7의 설계를 그대로 구현했고, 실제 파일로 검증하는 과정에서 설계 단계에서 예상 못 했던 실데이터 이슈를 하나 발견해 즉시 반영했다.

### 생성/수정된 파일

- `address/management/commands/load_legal_region_data.py` (신규) — `LegalRegion` 로더. §5.7 그대로 구현(자기참조 계층, 코드 자릿수 기반 레벨/부모 판별, 전체를 하나의 트랜잭션으로 처리).
- `address/management/commands/_etl_common.py` (수정) — `iter_pipe_rows()`를 건드리지 않고 구분자/헤더 유무를 인자로 받는 `iter_delimited_rows()`를 새로 추가, `iter_pipe_rows()`는 그 얇은 래퍼로 재정의(기존 4개 로더 동작 불변).
- `source_data/services.py` (수정) — `validate_source_file()`가 파이프를 먼저 찾고 없으면 탭도 확인하도록 확장. `COLUMN_COUNT_CANDIDATES`에 `3: [LEGAL_REGION]` 추가. 실패 메시지("구분자를 찾을 수 없음")도 특정 구분자를 전제하지 않도록 일반화.
- `templates/.../upload_detail.html` — "구분자(|) 검증" 라벨을 "구분자 검증"으로 일반화(특정 구분자를 전제하지 않음).
- `source_data/models.py`의 `LOADER_COMMAND_MAP`에 `LEGAL_REGION`→`load_legal_region_data` 추가.
- `source_data/tests.py`의 두 기존 테스트(`test_has_loader_false_for_legal_region`, `test_trigger_run_without_loader_shows_error`)가 "LEGAL_REGION은 로더가 없다"는 이제 틀린 전제였다 - 전자는 뒤집고, 후자는 여전히 로더가 없는 `DETAIL_ADDRESS`로 예시를 교체했다(이제 로더 없는 데이터셋은 DetailAddress 하나뿐).
- `address/tests.py`에 `LoadLegalRegionDataTests`(7) 추가, `source_data/tests.py`에 `TabDelimitedValidationTests`(4) 추가.

## 구현 완료 (2026-07-30) — `load_detail_address_data` 신규 구현, `DetailAddress` 로더 신설 마지막 모델까지 전부 로더 연결 완료

§5.8의 설계를 그대로 구현했다. 이번엔 이미 §5.6/§5.7 시점에 `LegalRegion`/`Building` 선행조건이 둘 다 해소돼 있어(세종 기준 각각 53,387건/56,259건 실적재 완료), **처음으로 신규 로더의 실제 dry-run/실적재가 스킵 없이 첫 시도부터 전량 성공**했다 — Region/Building 계열 로더가 매번 "선행조건 미확보로 전량 스킵"을 거쳐야 했던 것과 다른 지점.

### 생성/수정된 파일

- `address/management/commands/load_detail_address_data.py` (신규) — `DetailAddress` 로더. §5.8 그대로 구현(16컬럼, `building_mgmt_no`로 `Building` 하드 FK 직접 조회 - 소프트 링크 아님, 이동사유코드/도로명주소관리번호는 원천에 컬럼 자체가 없어 미기록, 변경사유 분기 없이 자연키 upsert만).
- `source_data/models.py`의 `LOADER_COMMAND_MAP`에 `DETAIL_ADDRESS`→`load_detail_address_data` 추가 — 이로써 `SourceDataset` 8개 값 전부가 로더를 갖게 됐다(더 이상 "로더 없는 확정 데이터셋" 예시가 없음).
- `dashboard/services.py`의 `MODEL_ROWS`에서 `DetailAddress` 행의 `status_key`를 `'source_unconfirmed'`(원천 미확보)에서 `'operational'`(정상 운영)로 갱신 — 원천도 확보됐고 로더도 연결됐으므로 더 이상 "미확보" 상태가 아니다.
- `address/tests.py`에 `LoadDetailAddressDataTests`(5 - 생성/Building 소프트 링크 아닌 연계Key 미저장 확인/rerun 갱신/Building 없음 스킵/dry-run) 추가.
- `source_data/tests.py` — `DETAIL_ADDRESS`를 "로더 없음" 예시로 쓰던 기존 테스트 2개(`test_has_loader_false_for_detail_address`→`test_has_loader_false_when_dataset_unconfirmed`, `test_can_trigger_run_false_without_loader`)를 `source_dataset=''`(데이터셋 미확정 상태 - 이제 유일하게 남은 실제 `has_loader=False` 상태)로 교체.
- `dashboard/tests.py` — `test_source_unconfirmed_models`에서 `DetailAddress`를 제외(이제 `LegalRegion`/`Building`만 해당), `test_detail_address_is_operational_since_loader_added` 신규 추가.

### 실제 데이터로 검증

사용자가 실제 `202606_상세주소DB_전체분.zip`을 업로드해 `adrdc_sejong.txt`(16,702행, §5 스키마와 컬럼 수·순서 완전 일치 실측 확인 - 시군구코드 전부 `36110`, 층/호일련번호는 0인 행이 하나도 없음, 호접미사일련번호는 16,691/16,702건이 0)로 확정했다. 파일 내 고유 `건물관리번호` 1,771건 전부가 이미 실적재된 `Building`(세종)과 정확히 일치함을 조회로 사전 확인한 뒤, 실제 앱의 `start_load_run()` 서비스 함수로(CLI 우회 아님) dry-run → 실제 적재 순서로 실행 — **dry-run 16,702/16,702/0/0/0, 실적재 16,702/16,702/0/0/0, 둘 다 스킵/에러 0으로 첫 시도에 전량 성공**. `DetailAddress.objects.count()`가 실제로 16,702임을 확인했고, 업로드 상세 화면(Playwright 스크린샷)에서 "로더가 아직 연결되지 않았습니다"가 사라지고 "Dry-run 실행"/"실제 적재 실행" 버튼과 실행 이력 2건이 정상 표시됨을 확인했다. 대시보드 스크린샷에서도 `DetailAddress` 행이 총 16,702건·"정상 운영" 배지로 갱신됨을 확인했다.

**대시보드에서 발견했지만 이번 스텝 범위 밖으로 남긴 것**: 같은 스크린샷에서 `LegalRegion`/`Building` 행도 여전히 "원천 미확보"로 표시되는 걸 확인했다 — 두 모델 다 이미 실제 로더가 연결되고 실데이터까지 적재된 지 오래됐는데도(§5.6/§5.7 구현 시점에 `MODEL_ROWS`가 갱신되지 않음), `status_key`가 그 시점 이후 갱신된 적이 없어 생긴 별개의 기존 라벨 오류다. 이번 요청(`DetailAddress` 로더 신설)과 직접 관련된 자신의 행만 고치고, 이 기존 오류는 고치지 않고 발견 사실만 남긴다 - 별도 확인/승인 후 처리.

### 테스트 결과

전체 266개 테스트 통과(265 + 1). `manage.py check`/`makemigrations --check --dry-run` 모두 이상 없음 - 모델 변경 없음(로더 코드 + LOADER_COMMAND_MAP + 대시보드 상태 라벨만 추가/수정).

### 실제 데이터로 발견한 이슈 — 세종특별자치시의 코드 구조가 일반 패턴을 깬다

실제 법정동코드 전체자료(53,387행)로 첫 dry-run을 돌렸더니 `읽음=53387 생성=53228 스킵=159`였다. 로그를 보니 전부 "세종특별자치시" 계열 코드였다 — 조사해 보니 **세종특별자치시의 최상위 코드가 "3611000000"으로, 시군구 자릿수(3-5번째)가 非0이었다**(정상적인 시도라면 이 자리가 항상 '000'). 그런데 파일 전체를 뒤져도 세종의 순수 "시도 전용" 코드("3600000000")는 존재하지 않았다 — 세종은 원래 시/군/구 계층 없이 설계된 단일 계층 특별자치시라, 그런 "빈 시도 셸" 코드가 애초에 발급된 적이 없는 것으로 보인다. 코드 자릿수만으로 레벨을 판별하는 §5.7의 원래 설계는 이 경우를 "SIGUNGU"로 잘못 판별해 존재하지 않는 시도 부모를 찾다가 세종의 최상위 행과 그 자식 전부(159행)를 스킵시켰다.

**조치**: 파일 전체의 코드 집합을 먼저 만들어 두고, 자릿수 기준으로 SIGUNGU로 판별된 행의 예상 시도 부모 코드가 그 집합에 전혀 없으면 그 행을 SIDO로 승격(부모 없음)하도록 했다 — 하드코딩된 "세종이면 예외 처리"가 아니라 실제 파일 내용을 근거로 판단하는 일반적인 규칙이라, 앞으로 다른 특별자치시/도에서 같은 패턴이 나와도 자동으로 처리된다. 회귀 테스트(`test_sejong_style_code_without_sido_shell_is_promoted_to_sido`) 추가.

### 실제 데이터로 검증

수정 후 재실행: `읽음=53387 생성=53387 갱신=0 스킵=0 에러=0` — **100% 성공**. 레벨별 분포: SIDO 26 / SIGUNGU 511 / EMD 13,606 / RI 39,244. 활성(존재) 20,560 / 비활성(폐지) 32,827. 이어서 **실제 적재까지 실행**해 `LegalRegion` 53,387건이 최종적으로 DB에 남았다 — 이 프로젝트가 Step 7부터 계속 "LegalRegion 미확보"로 막혀 있던 상태가 여기서 완전히 해소됐다.

곧바로 이미 검증 완료 상태로 대기 중이던 실제 `지번_세종특별자치시.txt`(pk=118, `ADDRESS_JIBUN_REPRESENTATIVE` → `load_address_jibun_data`)로 연쇄 검증을 진행했다. dry-run 결과 `읽음=32978 생성=32978 스킵=0 에러=0` — `LegalRegion` 확보 전에는 100% 스킵되던 것이 이제 전건 매칭 성공. 이어서 **실제 적재까지 실행**해 `AddressJibun` 32,978건이 실제로 DB에 생성됨을 확인했다(`AddressJibun.objects.count() == 32978`). `LegalRegion → AddressJibun`(그리고 동일 FK 구조를 쓰는 `Building`)로 이어지는 사슬이 합성 테스트 데이터가 아닌 실제 정부 데이터로 종단 간(end-to-end) 검증됐다.

### 테스트 결과

전체 245개 테스트 통과. `manage.py makemigrations --check --dry-run` — 스키마 변경 없음(로더/파싱 헬퍼 추가만, 모델 변경 없음).
