# 원천파일 관리 기능 설계안 — Phase A (설계, 미구현)

이 문서는 사용자가 브라우저로 직접 받은 행안부 원천 파일(zip 또는 txt)을 앱에 업로드하면 "검증 → 데이터셋 식별 → 기존 management command 실행 → 처리 이력 보관"까지 이어주는 "원천파일 관리"(가칭) 기능의 설계안이다. **아직 `models.py`/`views.py` 등 실제 코드는 작성하지 않는다.**

## 0. 이 기능이 속할 앱

| 안 | 장점 | 단점 |
|---|---|---|
| 기존 `address` 앱에 추가 | 앱이 하나뿐이라 즉시 가능, import 경로 단순 | 도메인 모델(Region/Road/Address 등 "주소 데이터 자체")과 운영 도구(업로드/적재 이력)가 한 `models.py`에 섞인다 — 성격이 다른 두 종류의 모델이 뒤섞여 이후 유지보수 시 구분이 어려워짐 |
| **신규 앱(`source_data`, 추천)** | 도메인 모델과 데이터 운영 도구를 앱 경계로 분리 — 관심사 분리가 명확. `address/management/commands/load_*.py`는 그대로 둬도 된다 — Django management command는 어느 앱이 정의했든 `manage.py`로 전역 호출 가능해서, `source_data`가 `address`의 command를 "실행"하는 데 Python import 결합이 필요 없다(뒤에서 다루듯 subprocess로 호출) | 앱이 하나 늘어남 — 다만 이 프로젝트는 애초에 "표준 `startapp` 구조, 앱은 관례대로 추가"가 원칙(`environment.md` §7)이라 비용이 크지 않다 |

**추천(확정): 신규 앱 `source_data`.** 이하 모델/URL/템플릿은 이 앱 기준으로 설계한다(`python manage.py startapp source_data` 표준 구조, `INSTALLED_APPS`에 등록).

## 1. 모델 설계

### 1.1 `SourceFileUpload`

| 필드 | 타입 | 비고 |
|---|---|---|
| `original_filename` | `CharField(255)` | 사람이 읽는 원본 파일명(zip 내부 파일명이면 CP949 디코딩된 이름 — §2.2 참고) |
| `file` | `FileField(upload_to='source_data/uploads/')` | 실제 저장 파일. `.path`(파일시스템 절대경로)만 쓰고 `.url`은 쓰지 않는다(§1.4) |
| `is_archive` | `BooleanField(default=False)` | 이 행 자체가 zip(압축 원본)인지 |
| `parent_upload` | `FK('self', null=True, blank=True, on_delete=CASCADE, related_name='extracted_files')` | zip에서 추출된 자식 파일이면 그 zip 행을 가리킨다(§1.2) |
| `estimated_dataset` | `CharField(choices=SourceDataset, blank=True)` | 자동 추정값 — 사용자가 수정해도 **덮어쓰지 않고 원본 그대로 보존**(§1.3) |
| `source_dataset` | `CharField(choices=SourceDataset, blank=True)` | 최종 확정값. 처음엔 `estimated_dataset`과 같은 값으로 채워지고, 사용자가 수정하면 이 필드만 바뀐다 |
| `is_dataset_confirmed` | `BooleanField(default=False)` | 사용자가 화면에서 확인/수정을 완료했는지 |
| `column_count` | `IntegerField(null=True)` | 검증 시 실측한 컬럼 수(추정 근거 데이터로 보관) |
| `encoding_valid` | `BooleanField(null=True)` | CP949 디코딩 성공 여부 |
| `delimiter_valid` | `BooleanField(null=True)` | 파이프(`\|`) 구분자 존재 여부 |
| `status` | `CharField(choices=UploadStatus)` | §1.5 상태 전이 참고 |
| `uploaded_by` | `FK(User, null=True, on_delete=PROTECT)` | 누가 올렸는지(Django 기본 auth 재사용) |
| `uploaded_at` | `DateTimeField(auto_now_add=True)` | |
| `validated_at` | `DateTimeField(null=True, blank=True)` | |

**`parent_upload`는 왜 `CASCADE`인가(Region의 자기참조 `parent`는 `PROTECT`였는데 다르다)**: `LegalRegion.parent`는 "위쪽 노드를 실수로 지우면 자식들이 고아가 되는 걸 막는" 관계형 무결성 보호였다. 여기서는 반대 성격이다 — zip 원본이 삭제되면 그로부터 파생된 추출 파일들도 더 이상 의미가 없는 "파생물"이라, 부모가 사라지면 자식도 함께 정리되는 것이 자연스럽다. 같은 자기참조 패턴이라도 관계의 성격이 다르면 `on_delete`도 다르게 간다는 것을 명시해 둔다.

**`SourceDataset` choices (신규 TextChoices)** — 이미 문서화된 스키마 인벤토리(source-schema-reference.md/etl-source-mapping.md) 기준으로 8개 값을 전부 등록한다. 로더가 아직 없는 대상(LegalRegion/Building/DetailAddress/AddressJibun 계열)도 **스키마 자체는 이미 확정 문서화되어 있으므로** 식별용 값만 미리 등록해 두고, "로더 연결 여부"는 별도의 파생 속성(`has_loader`, 아래 §1.6)으로 분리한다 — 이렇게 하면 나중에 로더가 추가될 때 마이그레이션(choices 값 추가) 없이 코드 쪽 매핑 테이블만 갱신하면 된다.

| 값 | 라벨 | 근거 문서 | 로더 존재 |
|---|---|---|---|
| `ROAD_NAME` | 도로명코드 | source-schema-reference.md §1, 실측 17컬럼(etl-source-mapping.md §2) | `load_road_data` |
| `ADDRESS` | 도로명주소 | §8, 11컬럼 | `load_address_data` |
| `ADDRESS_ADDITIONAL_INFO` | 부가정보 | §10, 9컬럼 | `load_address_data --additional-info-file` |
| `ADDRESS_JIBUN_REPRESENTATIVE` | 지번(대표) | §9, 11컬럼(`지번_변동분.txt`) | 없음(TODO — `AddressJibun`은 `LegalRegion` 미확보로 보류 중) |
| `ADDRESS_JIBUN_RELATED` | 지번(관련) | §9 + 관측된 12번째 컬럼(`관련지번_변동분.txt`) | 없음(상동) |
| `LEGAL_REGION` | 법정동코드 | (원천 자체 미확보 — 스키마도 아직 없음) | 없음 |
| `BUILDING` | 건물정보 | §11, 31컬럼 | 없음(TODO) |
| `DETAIL_ADDRESS` | 상세주소 | §3, 18컬럼 | 없음(TODO) |

`LEGAL_REGION`은 스키마조차 확보 전이라 컬럼 수 추정표(§3)에 넣을 수 없다는 점을 분명히 해 둔다 — 그래도 사용자가 업로드 시 수동으로 이 값을 선택할 수 있도록 choices에는 포함한다(추정은 못 해도 수동 지정은 가능해야 하므로).

### 1.2 zip 내부 다중 파일 — 1:N, 자기참조로 표현 (신규 모델 없음)

실제로 `202606_주소DB_변동분.zip` 하나에 서로 다른 데이터셋 5종(도로명/주소/지번/관련지번/부가정보)이 섞여 들어있다는 것을 이전 ETL 스텝에서 이미 확인했다. 업로드 1건(zip)과 로더 실행 단위(파일 1개)는 그래서 **1:N**이다.

- zip을 업로드하면 `is_archive=True`인 `SourceFileUpload` 행 1개가 먼저 생성된다. 이 행의 `source_dataset`은 항상 빈 값이다(zip 자체는 하나의 데이터셋이 아니므로) — `status`가 `VALIDATED`에 도달하면 그걸로 이 행의 생애주기는 끝난다(`LOADING`/`LOADED`로는 절대 전이하지 않는다 — 로딩은 오직 리프 파일 행에서만 일어난다).
- 압축 해제 후, 내부 파일마다 `parent_upload`가 그 zip 행을 가리키는 자식 `SourceFileUpload` 행이 자동 생성된다(각 자식은 `is_archive=False`, 자기 자신의 `file`/`column_count`/`estimated_dataset`을 갖는다).
- 별도의 "Batch"/"묶음" 모델을 새로 만들지 않고 **같은 모델의 자기참조**로 표현한 이유: `LegalRegion`/`AdministrativeRegion`이 이미 자기참조 `parent`로 "같은 종류의 대상이 계층을 이루는" 패턴을 쓰고 있고, zip-원본/추출물 관계도 본질적으로 "같은 종류(업로드된 파일)가 한 단계 계층을 이루는" 것이라 새 엔티티를 만들 이유가 없다.
- txt 파일을 zip 없이 단건으로 바로 업로드하면 `parent_upload=None`, `is_archive=False`인 행 하나만 생긴다 — zip 경유든 단건이든 리프 파일 행의 구조는 동일하다.

### 1.3 데이터셋 확정값과 추정값을 별도 필드로 분리하는 이유

§3에서 다루듯 컬럼 수만으로는 후보가 여럿(예: 11컬럼 → 주소 또는 지번-대표)인 경우가 있어 자동 추정이 틀릴 수 있다. `estimated_dataset`(시스템의 최초 추정, 불변)과 `source_dataset`(사용자가 확인/수정한 최종값)을 분리해 두면, 나중에 "자동 추정이 실제로 얼마나 정확했는지"를 `estimated_dataset != source_dataset`인 행의 비율로 검토할 수 있다 — 이 통계는 §3의 추정 로직을 개선할 때 실증 근거가 된다.

### 1.4 업로드 파일 저장 위치

`MEDIA_ROOT`가 이 프로젝트에 아직 전혀 설정돼 있지 않다(`settings.py` 확인 완료 — `STATIC_URL`만 있고 `MEDIA_ROOT`/`MEDIA_URL` 없음). 이번 기능에서 추가해야 한다.

- **추천**: `MEDIA_ROOT = BASE_DIR / 'data' / 'uploads'`. Django의 관용적 `media/`라는 이름 대신 `data/uploads/`를 쓰는 이유는, [etl-architecture-proposal.md](../data-model/etl-architecture-proposal.md) §1이 이미 `data/`를 "코드도 문서도 아닌 원본 데이터 전용" 위치로 확정해 뒀기 때문이다 — 수동 배치용 `data/raw/`와 웹 업로드용 `data/uploads/`를 나란히 둬서 "원본 데이터는 전부 `data/` 밑"이라는 하나의 관례로 통일한다.
- **`MEDIA_URL`은 설정하되 `urls.py`에 `static()`으로 공개 서빙을 연결하지 않는다** — 이 기능은 관리자 전용 내부 도구이고, 정부 원천 데이터 원본 파일을 브라우저에서 직접 다운로드하게 열어 둘 이유가 없다. `FileField.path`(서버 파일시스템 절대경로)만 있으면 management command에 `--file`로 그대로 넘길 수 있어 `.url` 접근 자체가 필요 없다.
- **업로드 크기 설정**: 실측 원천 파일은 10MB~230MB대([etl-architecture-proposal.md](../data-model/etl-architecture-proposal.md) §전제). Django의 `FILE_UPLOAD_MAX_MEMORY_SIZE`(기본 2.5MB)는 이 값을 넘는 파일을 자동으로 디스크 임시 파일(`TemporaryUploadedFile`)로 전환해 처리하므로 별도 코드 없이도 큰 파일 자체는 문제없이 받아진다 — 다만 임시 디스크 공간(`FILE_UPLOAD_TEMP_DIR`, 기본 OS temp)이 충분한지, 여러 명이 동시에 올릴 때 누적 용량이 괜찮은지는 운영상 유의해야 한다. `DATA_UPLOAD_MAX_MEMORY_SIZE`(기본 2.5MB)는 공식 문서상 파일 업로드 데이터 자체보다는 요청의 비-파일 부분에 적용되는 것으로 알려져 있으나, 이 동작을 이 설계 문서만으로 완전히 단정하지 않는다 — **Phase B(실제 구현) 단계에서 230MB급 실제 파일로 업로드 스모크 테스트를 해서 실측 확인할 것을 TODO로 남긴다.** 안전하게 `DATA_UPLOAD_MAX_MEMORY_SIZE`를 넉넉한 값(예: 300MB) 또는 `None`으로 명시 설정해 두는 것을 권장.

### 1.5 상태 전이

```mermaid
stateDiagram-v2
    [*] --> UPLOADED: 업로드 완료
    UPLOADED --> VALIDATING: 검증 시작(자동, 동기 - §4.1)
    VALIDATING --> VALIDATED: 인코딩/구분자 통과 + 데이터셋 추정 완료
    VALIDATING --> VALIDATION_FAILED: 인코딩 실패 또는 구분자 없음
    VALIDATION_FAILED --> [*]
    VALIDATED --> VALIDATED: dry-run 실행(SourceFileLoadRun 기록만 남고 상태 불변 - 반복 가능, §4.3)
    VALIDATED --> LOADING: 실제 적재 실행
    LOADING --> LOADED: 적재 성공
    LOADING --> LOAD_FAILED: 적재 중 예외
    LOAD_FAILED --> LOADING: 재시도
    LOADED --> [*]
```

- `is_archive=True`인 행은 `VALIDATED`가 최종 상태다(그 이후 `LOADING`/`LOADED`로 전이하는 것은 리프 파일 행만 해당).
- dry-run은 `VALIDATED` 상태에서 몇 번이든 반복 실행 가능하고, `SourceFileUpload.status` 자체를 바꾸지 않는다 — 실행 결과는 전부 `SourceFileLoadRun`(§1.6)에 쌓인다. **왜 상태를 안 바꾸는가**: dry-run은 DB에 아무것도 남기지 않는 검증 행위일 뿐이라, "이 파일이 실제로 적재됐는가"라는 `status`의 의미와는 다른 질문이기 때문이다.

### 1.6 `SourceFileLoadRun` — 별도 모델(추천), 이유

| 안 | 장점 | 단점 |
|---|---|---|
| `SourceFileUpload`에 최신 결과 필드만 추가(`last_run_status`, `last_run_stats` 등) | 모델이 하나로 단순 | **재실행이 정상적인 워크플로우다** — 예: "RoadSegment가 아직 없어 Address 로딩이 전량 스킵됨"(실제로 이전 스텝에서 겪은 상황) → RoadName/RoadSegment를 먼저 적재한 뒤 같은 Address 파일을 다시 실행하는 것은 예외적 재시도가 아니라 흔한 흐름이다. 최신 값만 남기면 "왜 처음엔 스킵됐었는지"의 과거 기록이 사라져 트러블슈팅에 불리하다. dry-run/실제 적재를 합치면 한 업로드에 여러 번의 실행이 자연스럽게 쌓이는데, 이건 전형적인 1:N이지 "최신 몇 개 필드"로 욱여넣을 대상이 아니다 |
| **별도 모델 `SourceFileLoadRun`, `upload` FK(1:N)(추천)** | 실행마다 독립된 이력 한 행 — dry-run 여러 번 + 실제 적재 재시도까지 전부 자연스럽게 기록됨. 기존 `LoadStats`(읽음/생성/갱신/스킵/에러)를 그대로 컬럼으로 옮기면 되어 정보 손실 없음 | 모델이 하나 늘어남(비용 대비 실익이 크다고 판단) |

**추천(확정): 별도 모델.**

| 필드 | 타입 | 비고 |
|---|---|---|
| `upload` | `FK(SourceFileUpload, on_delete=CASCADE, related_name='load_runs')` | 업로드가 지워지면 그 실행 이력도 같이 정리(파생 기록이므로 CASCADE — `parent_upload`와 같은 논리) |
| `is_dry_run` | `BooleanField` | |
| `status` | `CharField(choices=RunStatus: PENDING/RUNNING/SUCCESS/FAILED)` | |
| `started_at`/`finished_at` | `DateTimeField(null=True)` | |
| `read_count`/`created_count`/`updated_count`/`skipped_count`/`error_count` | `PositiveIntegerField(default=0)` | 기존 `_etl_common.LoadStats`와 1:1 대응 |
| `log_excerpt` | `TextField(blank=True)` | **전체 로그가 아니라 일부만** — 아래 참고 |
| `log_file` | `FileField(upload_to='source_data/logs/', blank=True)` | 전체 로그 원문 |
| `pid` | `IntegerField(null=True)` | 실행 프로세스 OS PID(생존 확인용, 참고용) |
| `triggered_by` | `FK(User, null=True, on_delete=PROTECT)` | |

**`log_excerpt`를 따로 두고 전체 로그를 DB 컬럼에 담지 않는 이유(실측 근거)**: 이전 ETL 스텝에서 실제로 겪은 일인데, `RoadSegment`가 비어 있는 상태에서 30만 행짜리 Address 파일을 dry-run 했더니 **경고 로그가 30만 줄**(관련 스킵 사유마다 한 줄씩) 나왔다 — 실제 전체 파일(234만 행)로 하면 수백만 줄도 가능하다. 이런 로그를 통째로 `TextField`에 저장하면 DB 행 하나가 수십MB에 달할 수 있어 목록/상세 페이지 조회 성능에 직접 영향을 준다. 그래서 구조화된 집계(`*_count` 필드들)는 항상 정확히 남기고, 로그 본문은 (a) 파일(`log_file`)로 전체를 남기고 (b) DB에는 앞/뒤 일부(예: 처음 100줄 + 마지막 100줄)만 `log_excerpt`로 담아 상세 페이지에서 "요약 미리보기"로 보여주는 방식을 추천한다 — 전체 로그가 필요하면 `log_file`을 열람/다운로드하게 한다.

**`SourceFileUpload.has_loader` (모델 속성/프로퍼티, 마이그레이션 대상 아님)**: `source_dataset` 값을 실제 관리 명령 이름으로 매핑하는 딕셔너리(`ROAD_NAME → 'load_road_data'`, `ADDRESS`/`ADDRESS_ADDITIONAL_INFO → 'load_address_data'`, 나머지 → 없음)를 코드에 두고, 이 프로퍼티가 그 매핑에 있는지만 본다. 로더가 없는 데이터셋(`ADDRESS_JIBUN_*`/`LEGAL_REGION`/`BUILDING`/`DETAIL_ADDRESS`)은 화면에서 "실행" 버튼을 아예 숨기거나 비활성화하는 근거로 쓴다 — 존재하지 않는 command를 호출해 런타임 에러를 내는 대신, UI 단에서 미리 차단한다.

### 1.7 admin 등록 (참고)

이 프로젝트의 기존 모델(Region/Road/Address/Building/DetailAddress)은 전부 `admin.py`에 등록돼 있다 — 같은 관례를 따라 `SourceFileUpload`/`SourceFileLoadRun`도 Phase B 구현 시 admin에 등록할 것을 권장한다(이번 설계 문서의 핵심 논점은 아니라 간단히만 언급).

## 2. 인코딩/포맷 자동 검증

### 2.1 텍스트 파일 검증 — 전체가 아니라 앞부분만

`_etl_common.iter_pipe_rows(path, expected_column_counts)`는 "이미 알고 있는 예상 컬럼 수 목록"을 전제로 화이트리스트 검증을 하는 함수다 — 그런데 검증 단계의 목적 자체가 "이 파일이 무슨 데이터셋인지 아직 모른다"이므로, 예상 컬럼 수를 넣어야 하는 이 함수를 그대로 재사용하긴 어렵다(함수의 전제와 이 단계의 목적이 어긋난다). 대신:

- 그 함수의 "앞부분"(CP949로 열기 → 라인 순회 → `|`로 split)과 **동일한 원리**를 검증 전용으로 별도 작성하되, 파일 전체가 아니라 **처음 200줄 정도만** 읽어 (a) `UnicodeDecodeError` 없이 CP949 디코딩되는지, (b) 각 줄에 `|`가 있는지, (c) `len(fields)`가 줄마다 일관되는지를 확인한다. 파일 크기와 무관하게 빠르게 끝나므로 **이 검증 자체는 동기 처리로 충분하다**(§4에서 다루는 "느린 부분만 비동기로 미룬다" 원칙의 반대쪽 사례).
- 두 로직(로더의 화이트리스트 검증 / 업로드의 존재-여부 검증)이 "CP949로 열고 `|`로 split"이라는 최소 공통부만 공유한다 — 이 공통부를 `_etl_common.py`에 별도 헬퍼로 뽑아 양쪽이 같이 쓰도록 리팩터링할지는 **Phase B 구현 시 판단**(TODO, 이번 설계에서 강제하지 않는다 — 지금은 억지로 재사용을 만들기보다 각자 목적에 맞는 최소 로직을 따로 두는 쪽이 더 정직하다고 본다).
- 컬럼 수가 줄마다 다르면(변동분 특성상 흔한 일 — [source-schema-reference.md](../data-model/source-schema-reference.md)의 "컬럼 수 불일치" 관찰 참고) 가장 많이 관측된 컬럼 수를 `column_count`로 채택하고, 소수의 다른 줄이 섞여 있다는 사실은 `SourceFileUpload`에 별도 필드를 새로 만들기보다 검증 단계의 로그(향후 필요하면 추가 고려, TODO)로만 남긴다.

### 2.2 zip 내부 파일명 CP949 디코딩

이전 ETL 스텝에서 실제로 겪었듯, 행안부 zip은 내부 파일명이 CP949로 인코딩돼 있어 CLI `unzip`도 `-O cp949` 옵션이 필요했다. 웹 업로드 처리에서는 CLI `unzip`을 서브프로세스로 부르는 대신(경로/셸 처리 위험을 늘림) Python 표준 라이브러리 `zipfile`을 쓰는 것을 추천한다 — 다만 `zipfile.ZipFile.namelist()`가 반환하는 이름은 ZIP 스펙상 플래그가 없으면 CP437(도스 코드페이지)로 잘못 디코딩돼 있으므로, 다음 재인코딩이 필요하다:

```python
# 개념 설계 - 실제 코드는 Phase B에서 작성
raw_name_bytes = member.filename.encode('cp437')  # zipfile이 잘못 디코딩한 걸 원래 바이트로 복원
correct_name = raw_name_bytes.decode('cp949')      # 진짜 인코딩으로 다시 디코딩
```

이 방식은 Python `zipfile`로 EUC-KR 계열 파일명을 다루는 일반적인 우회법이다. 그 외 안전장치(경로 탈출 방지, 압축 해제 후 총 용량/파일 개수 상한 등 zip 폭탄 대비)는 Phase B에서 구체적인 임계값과 함께 다룬다 — 이번 설계에서는 "필요하다"는 사실만 남겨 둔다(TODO).

## 3. 데이터셋 자동 식별

컬럼 수만으로 식별하되, 후보가 여럿이면 좁히지 않고 그대로 사용자에게 보여준다:

| 실측 컬럼 수 | 후보 데이터셋 | 확실성 |
|---|---|---|
| 9 | `ADDRESS_ADDITIONAL_INFO` | 단일 후보(§10 실측 확인) |
| 11 | `ADDRESS` 또는 `ADDRESS_JIBUN_REPRESENTATIVE` | **모호** — §8과 §9(대표지번)가 둘 다 11컬럼. 파일명 힌트(있으면, 아래 참고)로 우선 추정하고 컬럼 수는 교차검증 용도로만 사용 |
| 12 | `ADDRESS_JIBUN_RELATED` | 단일 후보(관련지번_변동분.txt 실측 12컬럼) |
| 14 | (§12 건물DB 관련지번 - 모델조차 없음) | 식별만 가능, choices에 값 없음 → "미상"으로 표시 |
| 17 | `ROAD_NAME` | 실측 확인(개선_도로명코드_변경분.txt) |
| 18 | `DETAIL_ADDRESS` | §3 확인 |
| 21 | `ROAD_NAME`(§1 문서화 스키마 버전, 전체분 파일일 가능성) | 실측된 17컬럼과 다른 버전 — 전체분 파일 확보 전까지 미확정이므로 "추정, 확인 필요" 표시 |
| 24 | (§6 "도로명주소 한글" — 이 프로젝트에서 더 이상 쓰지 않는 폐기 스키마) | choices에 없음 → "폐기된 포맷, 이 프로젝트에서 사용 안 함" 경고만 표시 |
| 31 | `BUILDING` | §11 확인(로더 없음) |
| 그 외 | 미상 | 사용자가 직접 `SourceDataset` 중 선택 |

**파일명 힌트를 1차 신호로 쓰는 이유**: 11컬럼처럼 컬럼 수만으로 구분 안 되는 경우가 실제로 있다. zip에서 추출된 파일은 `original_filename`에 원본 이름("주소_변동분.txt", "지번_변동분.txt" 등)이 그대로 남아 있으므로, 파일명에 포함된 키워드(예: "관련지번"/"지번"/"주소"/"부가정보"/"도로명코드")로 먼저 추정하고, 컬럼 수는 그 추정이 맞는지 교차검증(불일치하면 화면에 경고 표시)하는 보조 신호로 쓴다. 단건 txt 업로드라 원본 파일명이 애초에 모호한 이름(예: "data.txt")이면 컬럼 수만으로 후보 목록을 보여주고 사용자가 고르게 한다 — 이것이 "자동 추정 + 사용자 확인/수정"의 정확한 의미다. 자동 추정이 하나로 확정되지 않는 것 자체는 실패가 아니라 정상 동작이다.

## 4. 로더 실행 연결

### 4.1 검증(§2)은 동기, 로더 실행(dry-run 포함)은 비동기 — 이 구분이 핵심

업로드 직후 검증(§2.1)은 처음 200줄만 보므로 파일 크기와 무관하게 빠르다 — 동기 처리로 충분하다. 하지만 **로더 실행은 dry-run이든 실제 적재든 파일 전체를 훑는다** — 이건 추측이 아니라 이전 ETL 스텝에서 실측한 사실이다: `개선_도로명코드_변경분.txt`(87,677행) dry-run에 약 102초, 주소 파일 30만 행 슬라이스 dry-run에 약 230초가 걸렸다(`etl-architecture-proposal.md` "구현 완료" 절 참고). 실제 확보된 `주소_변동분.txt`는 234만 행이라, 같은 속도라면 dry-run만으로도 30분 안팎이 걸릴 수 있다 — **dry-run이 실제 적재보다 가볍다고 가정하지 않는다**(이 프로젝트의 dry-run은 "실제로 다 쓰고 배치 끝에서 롤백"하는 방식으로 구현돼 있어, 쓰기 자체는 실제 적재와 동일한 비용이 든다 — `etl-architecture-proposal.md` §5.4). 따라서 **dry-run과 실제 적재 둘 다** 동일한 비동기 실행 경로를 거쳐야 한다.

### 4.2 동기 처리 vs Celery 비교 및 추천

| 방식 | 장점 | 단점 |
|---|---|---|
| 뷰에서 `call_command()` 동기 호출 | 구현이 가장 단순 | 위 실측 근거로 볼 때 요청 하나가 수 분~수십 분 걸릴 수 있다 — WSGI 워커/브라우저 타임아웃에 거의 확실히 걸린다. 이 프로젝트가 아직 프로덕션 웹서버조차 설정 전이라 지금 당장 죽지는 않지만, 개발 서버에서도 그 시간 동안 요청이 막혀 있는 건 동일 |
| Celery + 브로커(Redis 등) | 진행상황 추적/재시도가 표준화돼 있고, 정식 비동기 잡 큐라 견고함 | `environment.md` §9에 "celery는 설치돼 있지만 이 프로젝트에 아직 안 씀"으로 명시돼 있고, DB도 sqlite만 쓰는 것으로 확정돼 있다(§4) — Celery를 실제로 쓰려면 **브로커(Redis/RabbitMQ 등)라는 이 프로젝트에 없는 새 인프라**를 들여와야 한다. 지금은 단일 관리자가 쓰는 내부 도구 수준이라 그 정도 인프라 투자가 필요하다는 근거가 아직 없다 |
| **management command를 별도 OS 프로세스로 백그라운드 실행(`subprocess.Popen`) + `SourceFileLoadRun`을 진행상황 저장소로 사용(추천)** | 이미 만들어진 `load_road_data`/`load_address_data`를 그대로 재사용 — 코드 변경 없음. 새 인프라(브로커) 불필요 — sqlite 하나로 계속 간다는 이 프로젝트의 기존 결정과 일치. subprocess라 Python GIL과 무관하게 실제로 병렬 실행됨 | Celery만큼 견고하지 않다(예: 서버 자체가 재시작되면 그 프로세스는 그냥 죽는다 — 재시작 후 자동 재개는 없음). 지금 규모(단일 관리자, 배치당 몇 개 파일)에서는 이 정도 리스크가 감수할 만하다고 판단 |

**추천(확정): subprocess 백그라운드 실행.** 근거를 요약하면 — 동기 처리는 실측 시간상 명백히 불가능하고, Celery는 이 프로젝트에 없는 브로커 인프라를 새로 요구하는 반면, subprocess 방식은 기존 management command 자산을 그대로 쓰면서 추가 인프라 없이 문제를 해결한다. "필요 이상의 인프라를 들이지 않는다"는 이 프로젝트의 기존 태도(공유 conda 환경 그대로 사용, sqlite 유지, `settings.py` 단일 파일 유지 등, `environment.md` §7)와도 일치한다. **다만 Celery로 전환할 명확한 트리거 조건**(예: 여러 사용자가 동시에 업로드/적재를 쓰게 되거나, 서버 재시작 중에도 안전하게 이어서 처리해야 하는 요구가 생기는 시점)을 TODO로 남겨, 그런 요구가 실제로 생기면 재검토한다.

### 4.3 진행상황을 어떻게 추적하는가 — DB 행이 유일한 진실 (in-memory 상태 금지)

WSGI 서버가 여러 워커 프로세스로 뜰 수 있다는 걸 고려하면, "요청을 처리한 뷰가 들고 있는 `Popen` 객체"를 다음 폴링 요청에서 재사용할 수 없다(그 요청이 **다른** 워커 프로세스로 갈 수 있다). 그래서 진행상황은 항상 `SourceFileLoadRun` 행 자체로만 판단해야 한다:

- 뷰는 실행을 시작할 때 `SourceFileLoadRun(status=PENDING)` 행을 만들고, 작은 **래퍼 관리 명령**(예: `run_source_file_load --run-id <id> [--dry-run]`)을 `subprocess.Popen`으로 실행한 뒤 **응답을 바로 돌려준다**(요청을 오래 붙들지 않는다).
- 이 래퍼 명령이 실행되는 그 프로세스 안에서: `status=RUNNING`으로 갱신 → 실제 `call_command('load_road_data', ...)`(또는 `load_address_data`)를 호출해 stdout/stderr를 캡처 → 완료되면 그 결과(읽음/생성/갱신/스킵/에러 건수, 로그)를 같은 `SourceFileLoadRun` 행에 `status=SUCCESS`/`FAILED`와 함께 기록한다. **DB 행이 시작부터 끝까지의 유일한 진실**이라, 어느 워커가 폴링 요청을 받아도 같은 답을 준다.
- 상세 페이지는 htmx `hx-trigger="every 2s"`로 작은 상태 조각(`GET /source-files/<id>/status-fragment/`)을 폴링해 `RUNNING`인 동안 갱신하고, `SUCCESS`/`FAILED`가 되면 폴링을 멈춘다(기존 프로젝트가 이미 채택한 htmx 패턴 그대로).
- **진행률(%)은 이번 설계에 포함하지 않는다** — 지금 로더들은 최종 요약 한 줄만 출력하고 배치 중간 진행률을 DB에 쓰지 않는다. "실행 중/완료/실패"라는 굵은 단위 상태만 우선 지원하고, 행 단위 실시간 진행률은 로더 코드 자체를 건드려야 하는 더 큰 변경이라 **TODO로 남긴다**(이미 테스트를 통과한 Phase B 코드를 이번 스텝에서 다시 건드리지 않는다는 원칙).

## 5. 화면(뷰) 구성 초안 (URL/뷰 구조만 — 상세 UI는 다음 스텝)

기존 프로젝트 관례(Django 서버 렌더 템플릿 + htmx + Alpine, `templates/base.html` 확장) 그대로 따른다. `source_data/templates/source_data/` 아래에 앱 네임스페이스 템플릿을 둔다.

| URL | 메서드 | 역할 |
|---|---|---|
| `/source-files/` | GET | 업로드 목록/상태 페이지(파일명/데이터셋/상태/업로드일시 테이블) |
| `/source-files/upload/` | GET/POST | 업로드 폼 — POST 시 저장 + 동기 검증(§2) 실행 후 상세로 이동 |
| `/source-files/<id>/` | GET | 상세 페이지 — 검증 결과, 데이터셋 확인/수정 폼, dry-run/실제 적재 버튼, `SourceFileLoadRun` 이력 목록 |
| `/source-files/<id>/confirm-dataset/` | POST | 데이터셋 확인/수정 처리(htmx 부분 갱신) |
| `/source-files/<id>/run/` | POST | 로더 실행 트리거(`dry_run` 폼 파라미터) → `SourceFileLoadRun` 생성 + subprocess 기동 |
| `/source-files/<id>/status-fragment/` | GET | htmx 폴링 대상 partial — 최신 `SourceFileLoadRun` 상태만 반환 |

세 개의 핵심 페이지(업로드 폼/목록/상세)와 두 개의 액션 엔드포인트, 하나의 폴링 조각으로 최소 구성했다. 개별 실행(run) 하나마다 별도 상세 페이지를 둘지는 상세 페이지 안에 인라인으로 충분히 보여줄 수 있어 이번 설계에서는 생략한다(TODO, 로그가 길어 별도 페이지가 필요해지면 추가).

## 범위 밖 사항 (다음 단계 이후)

- ~~실제 `source_data` 앱 코드(`models.py`/`views.py`/`urls.py`/`admin.py`/템플릿) 작성~~ — 이번 스텝에서 구현됨(아래 "구현 완료" 섹션 참고)
- §1.1 검증 시 컬럼 수가 줄마다 다를 때의 세부 처리 로직 확정(지금은 최빈값 하나만 채택)
- §1.4 대용량 파일 업로드 실측 스모크 테스트(`DATA_UPLOAD_MAX_MEMORY_SIZE` 등 실제 동작 확인) — 여전히 TODO, 이번 스텝은 작은 합성 픽스처로만 검증
- §4.3 행 단위 실시간 진행률 지원 여부(로더 코드 변경 필요 — 이번 스텝 범위 밖)
- `ADDRESS_ADDITIONAL_INFO` 단독 업로드를 배치 내 짝(같은 zip에서 나온 `ADDRESS` 업로드)과 자동으로 묶어 실행하는 기능 — 이번 스텝에서 새로 발견된 범위 밖 항목(아래 "구현 완료" 참고)
- 대시보드(통계/검색 화면) 설계 — 별도 스텝
- 상세 UI(레이아웃/스타일) 설계 — 별도 스텝

## 구현 완료 (2026-07-28)

설계안을 기반으로 구현했다. 실제 코드/뷰/템플릿이 이번 스텝에서 처음 작성됐고, 아래는 설계안 대비 확인된 사실/보완/편차다.

### 생성/수정된 파일

- 신규 앱 `source_data`(`models.py`/`services.py`/`forms.py`/`views.py`/`urls.py`/`admin.py`/`migrations/0001_initial.py`/`templates/source_data/*.html`/`tests.py`)
- `theDataModeling_Address/settings.py` — `INSTALLED_APPS`에 `source_data` 추가, `MEDIA_ROOT`/`MEDIA_URL` 신규 설정
- `theDataModeling_Address/urls.py` — `/source-files/` → `source_data.urls` 연결
- `address/management/commands/_etl_common.py` — `LogCapture`(로그 캡처 헬퍼), `finalize_load_run`(SourceFileLoadRun 갱신 헬퍼) 추가
- `address/management/commands/load_road_data.py`/`load_address_data.py` — `--load-run-id` 옵션 추가(기존 로직/시맨틱스는 그대로, 완료 후 DB 기록만 추가)
- `address/tests.py` — `LoadRunIdIntegrationTests`(3개) 추가

### 모델 최종본과 설계안 대비 변경 사항

설계안의 필드 목록은 그대로 구현됐다. 두 가지만 설계안에서 구체화/조정했다:

1. **`RunStatus`에서 `PENDING` 제외**: 설계안 §1.5는 실행 서비스 함수가 행 생성 직후 곧바로 `RUNNING`으로 시작한다고 이미 서술했었는데, 실제 구현에서 이 말대로 하면 `PENDING`을 대입하는 코드 경로가 하나도 없다는 게 분명해졌다 — 아무도 쓰지 않는 enum 값을 남겨 두지 않는다는 이 프로젝트의 원칙에 따라 `RunStatus`는 `RUNNING`/`SUCCESS`/`FAILED` 3값으로 구현했다.
2. **`address` → `source_data` 역방향 import 의존성 발생**: 설계안 §0은 "subprocess로 호출하니 파이썬 import 결합이 없다"고 판단했었는데, 사용자가 이번 스텝에서 지시한 `--load-run-id` 방식(관리 커맨드가 직접 자신의 실행 결과를 `SourceFileLoadRun`에 써 넣는 방식)을 구현하면서 `load_road_data.py`/`load_address_data.py`가 `source_data.models`를 import해야 하는 최소한의 의존성이 실제로 생겼다. 프로세스 경계 자체(별도 OS 프로세스)는 설계안대로 유지되지만, Python import 그래프상으로는 예상과 달리 `address → source_data` 의존이 생겼다는 점을 정정해 둔다. 순환은 아니다(`source_data`는 `address`를 import하지 않는다). 이 의존을 선택적으로 만들기 위해 `finalize_load_run`은 `_etl_common.py`의 함수 안에서만 `source_data.models`를 import한다(모듈 최상단이 아님) — `--load-run-id`를 아무도 넘기지 않으면 이 함수 자체가 호출되지 않으므로, `source_data`가 설치돼 있지 않아도 두 로더는 독립적으로 그대로 동작한다.

### 고아 상태 판단 임계값과 근거

`source_data/models.py`의 `ORPHAN_BASE_SECONDS_PER_MB`(15)/`ORPHAN_SAFETY_MULTIPLIER`(3)/`ORPHAN_MINIMUM_SECONDS`(600). 근거는 이전 ETL 스텝(`etl-architecture-proposal.md` "구현 완료" 절)의 실측값이다: 도로명 파일(약 9.95MB, 87,677행) dry-run 약 102초(≈10.25초/MB), 주소 파일 30만행 슬라이스(약 19MB) dry-run 약 230초(≈12.1초/MB) — 두 로더 모두 대략 10~12초/MB 수준이라 여유를 둬 15초/MB를 기준으로 삼고, 부하 변동 등을 고려해 3배 안전배수를 곱한다. 아주 작은 파일(수 KB~수백 KB급 합성 픽스처 등)은 이 계산이 사실상 0에 가까워지므로, 프로세스 기동/DB 연결 등 고정비용을 감안해 **최소 10분(600초)**을 항상 보장한다. `SourceFileLoadRun.is_possibly_orphaned` 프로퍼티는 `status == RUNNING`이고 `started_at` 기준 경과 시간이 이 임계값을 넘을 때만 `True`를 반환한다 — **상태값 자체를 바꾸지 않는 조회 시점의 파생 판단**이며, 진짜 자동 복구(예: 자동으로 FAILED 처리하거나 프로세스를 강제 종료)는 하지 않는다. `SourceFileUpload.latest_run_possibly_orphaned`가 목록/상세 화면에서 "⚠ 응답없음(추정)" 배지로 노출한다.

### `--load-run-id` 옵션 내용

두 커맨드 모두 동일한 패턴: `--load-run-id`(선택, int)가 주어지면 기존 처리(`_run()`으로 추출)를 `LogCapture`로 감싸 실행하고, 성공하면 `finalize_load_run(load_run_id, True, stats, ...)`, 예외가 나면 `finalize_load_run(load_run_id, False, LoadStats(), ...)` 후 예외를 다시 던진다(재던지기 때문에 subprocess의 종료 코드는 정상적으로 비정상 종료를 반영한다 - 다만 이 프로젝트는 DB 행을 유일한 진실로 삼으므로 종료 코드 자체를 별도로 확인하지는 않는다). `finalize_load_run`은 `read_count`/`created_count`/`updated_count`/`skipped_count`/`error_count`를 `LoadStats`에서 그대로 옮기고, `log_excerpt`(앞/뒤 100줄)와 `log_file`(전체 원문)을 채운 뒤, **dry-run이 아닐 때만** `SourceFileUpload.status`를 `LOADED`/`LOAD_FAILED`로 전이시킨다(dry-run 완료는 `SourceFileUpload.status`를 건드리지 않는다 — 설계안 §1.5 상태도 그대로).

`load_address_data`는 `--additional-info-file`이 함께 주어지면 Address/AddressAdditionalInfo 두 `LoadStats`를 합산해 하나의 `SourceFileLoadRun`으로 기록한다(필드별 단순 합산) — 다만 실제로 `source_data`를 통해 호출될 때는 이 옵션이 함께 오지 않는다(아래 항목 참고).

### 새로 발견된 범위 제한: `ADDRESS_ADDITIONAL_INFO` 단독 실행 불가

구현 중 발견한, 설계안에서 다루지 않았던 실제 제약이다. `load_address_data`의 `--file`은 언제나 Address(§8, 11컬럼) 포맷을 전제하고, `--additional-info-file`은 그 실행에 곁들이는 보조 인자일 뿐이다 — "부가정보 파일만 단독으로" 넘겨 실행할 방법이 커맨드 시그니처 자체에 없다. 그래서 `LOADER_COMMAND_MAP`(`source_data/models.py`)은 `ROAD_NAME`/`ADDRESS` 두 값만 로더를 갖고, `ADDRESS_ADDITIONAL_INFO`는 (같은 배치의 `ADDRESS` 업로드와 짝지어 함께 실행하는 기능을 만들지 않는 한) `has_loader=False`로 남는다 — 화면에서 실행 버튼이 뜨지 않는다. 이 짝짓기 기능은 이번 스텝 범위 밖으로 명시적으로 미룬다(위 "범위 밖 사항"에 추가).

**TODO(운영 전 반드시 해결 필요)**: `AddressAdditionalInfo`가 `has_loader=False`인 것은 임시 제약이 아니라 **실질적 기능 공백**이다 — `load_address_data`가 "Address 포맷" 하나만 전제하고 있어, `부가정보_변동분.txt`를 업로드해도 현재 파이프라인으로는 적재할 방법이 전혀 없다(짝짓기 기능이 생기기 전까지는 화면에서 실행 버튼조차 뜨지 않는 채로 방치된다). 해결 방향 두 가지를 남겨 둔다:
1. `load_address_data`에 `--additional-info-file`과 대칭되는 별도 인자(예: `--additional-info-only-file`)를 추가해 Address 없이도 부가정보 단독 적재를 지원하거나,
2. `load_address_additional_info`라는 별도 커맨드를 신설해 `AddressAdditionalInfo`를 완전히 독립적으로 적재할 수 있게 한다.

이 프로젝트에서 `부가정보_변동분.txt`는 이미 실제 원천 파일이 확보돼 있고(`etl-source-mapping.md` §5 — 완전 일치 확인됨) 별도 배치로 단독 업로드될 가능성이 있으므로, 실제 운영(사용자가 이 화면으로 진짜 데이터를 적재하기 시작하는 시점) 전에 반드시 해결해야 한다.

### 뷰 목록

| URL | 이름(`source_data:` 네임스페이스) | 메서드 |
|---|---|---|
| `/source-files/` | `upload_list` | GET |
| `/source-files/upload/` | `upload_form` | GET/POST |
| `/source-files/<id>/` | `upload_detail` | GET |
| `/source-files/<id>/confirm-dataset/` | `confirm_dataset` | POST |
| `/source-files/<id>/run/` | `trigger_run` | POST |
| `/source-files/<id>/status-fragment/` | `status_fragment` | GET(htmx 폴링 대상) |

### makemigrations/migrate 결과

```
Migrations for 'source_data':
  source_data/migrations/0001_initial.py
    + Create model SourceFileUpload
    + Create model SourceFileLoadRun
Applying source_data.0001_initial... OK
```

`makemigrations --check --dry-run` = "No changes detected", `manage.py check` = "System check identified no issues".

### `manage.py test` 결과

```
Ran 64 tests in 0.123s

OK
```

기존 38개(Region/Road/Address/Building/DetailAddress/표시서비스) + `source_data` 앱 23개(모델 4, zip 추출 2, 데이터셋 추정 4, 고아 판단 3, 뷰 스모크 10) + `address`의 `LoadRunIdIntegrationTests` 3개(성공/드라이런/실패 경로) = 64개, 전부 통과. 뷰 테스트 중 `trigger_run`은 `subprocess.Popen`을 mock 처리해 실제 프로세스를 띄우지 않고(테스트 DB가 파일 기반이 아니라 실제 subprocess와 연결이 분리돼 있어 실행하면 안 됨) `SourceFileLoadRun` 생성 여부만 검증했다.

## 후속 수정 (2026-07-29) — 테스트가 `MEDIA_ROOT`에 실제 파일을 영구히 남기던 문제

**발견 경위**: UI 디자인 시스템 정비(§5 순서4, `ui-design-system-proposal.md`) 중 원천파일 화면 검증을 위해 dev DB에 임시 데이터를 시딩/삭제하는 과정에서, `manage.py test`를 반복 실행할 때마다 `data/uploads/`(이 문서 §1.4가 정의한 실제 `MEDIA_ROOT`)에 물리 파일이 계속 쌓이는 것을 발견했다. 원인: **Django `TestCase`는 DB 쓰기만 트랜잭션으로 롤백하고, `FileField`가 실제로 디스크에 쓰는 파일은 롤백 대상이 아니다** — `SourceFileUpload.file`/`SourceFileLoadRun.log_file` 둘 다 `FileField`라 이 모델을 만드는 모든 테스트(`SimpleUploadedFile` 사용)가 영향을 받는다. 정확히 이 문서의 §1.2가 설계한 `SourceFileUpload`/`SourceFileLoadRun` 두 모델 자체의 구조(둘 다 실제 파일을 물고 있는 설계) 때문에 생기는 문제라 이 문서에 함께 기록한다.

**영향 범위 확인**: `grep -rl "SimpleUploadedFile"`로 전수 조사한 결과 `source_data/tests.py`뿐 아니라 `dashboard/tests.py`(모듈 레벨 `_make_upload`/`_make_run` 헬퍼를 거의 모든 테스트 클래스가 호출)와 `address/tests.py`(`LoadRunIdIntegrationTests` 1개 클래스)까지 **3개 앱**에 걸쳐 있었다 — `source_data` 앱 하나만 고치는 것으로는 문제가 절반만 해결됐을 것이다.

### 조치 — `MediaIsolatedTestCase` 공통 베이스 클래스

`theDataModeling_Address/test_utils.py`(신규, 특정 앱 소관이 아니라 config 패키지 - `urls.py`/`tests.py`와 같은 위치)에 `MediaIsolatedTestCase(TestCase)`를 추가했다:

```python
class MediaIsolatedTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media_root = tempfile.mkdtemp(prefix='tdma-test-media-')
        cls._media_root_override = override_settings(MEDIA_ROOT=cls._media_root)
        cls._media_root_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._media_root_override.disable()
        shutil.rmtree(cls._media_root, ignore_errors=True)
        super().tearDownClass()
```

클래스(테스트 메서드 전체가 아니라 테스트 클래스) 단위로 임시 `MEDIA_ROOT`를 하나씩 배정하고 그 클래스가 끝나면 즉시 `shutil.rmtree`로 지운다 - `setUp`/`tearDown`(테스트 메서드마다)이 아니라 `setUpClass`/`tearDownClass`를 쓴 이유는 클래스당 임시 디렉터리 하나면 충분하고(같은 클래스 안 여러 테스트가 매번 새 디렉터리를 만들 필요가 없음), `manage.py test dashboard`처럼 일부 앱만 돌려도 그 클래스가 끝나는 즉시 정리되게 하기 위해서다.

적용 범위:
- `dashboard/tests.py`: `from theDataModeling_Address.test_utils import MediaIsolatedTestCase as TestCase`로 임포트를 바꿔치기 - 4개 클래스 전부가 (직접 또는 모듈 헬퍼를 통해) 파일을 만들어 예외 없이 전부 적용.
- `source_data/tests.py`: 같은 임포트 바꿔치기 방식. 유일하게 `EstimateDatasetTests`(순수 함수 테스트, DB/파일 접근 없음)는 실제로는 필요 없지만, 파일 전체에 임포트 하나로 일괄 적용하는 것이 8개 중 7개를 개별 수정하는 것보다 단순하고 실수 위험이 적다고 판단해 그대로 뒀다(비용은 임시 디렉터리 생성/삭제 한 번, 무시할 수준).
- `address/tests.py`: 여기는 17개 클래스 중 `LoadRunIdIntegrationTests` 1개만 파일을 다룬다 - 나머지 16개(Region/Road/Address 등 순수 모델 테스트)에 영향을 주지 않도록 `TestCase` 임포트는 그대로 두고 `LoadRunIdIntegrationTests`만 개별적으로 `MediaIsolatedTestCase`를 상속하도록 바꿨다.

### 기존 누적분 정리

정리 전 `data/uploads/`(`uploads/` 822개 + `logs/` 13개 = 835개, 3.4MB) 전부를 검토했다. **삭제 기준은 파일명 패턴이 아니라 실제 DB 참조 여부를 직접 확인하는 것으로 정했다** — 이게 파일명 추측보다 훨씬 확실한 근거이기 때문이다: `SourceFileUpload.objects.count()`/`SourceFileLoadRun.objects.count()`를 조회한 결과 **현재 dev DB에는 두 모델 다 0행**이었다(이 프로젝트는 실사용 업로드가 한 번도 없었다는 사실과 일치 - 지금까지의 모든 진행 기록에 이미 남아 있음). 즉 `data/uploads/` 안의 파일 835개 중 **단 하나도 현재 살아있는 DB 행이 가리키고 있지 않다** — "실제 업로드된 정상 데이터"일 가능성이 구조적으로 없다(그런 데이터가 있으려면 그걸 가리키는 `SourceFileUpload` 행이 있어야 하는데 행 자체가 0개).

이 DB 대조 결과를 보조하는 근거로 파일명 패턴도 함께 확인했다(둘 다 같은 결론을 가리키는지 교차검증):

| 파일명 패턴(임의 접미사 제외) | 개수 | 출처로 추정되는 테스트/스크립트 |
|---|---|---|
| `x.txt` | 646 | 여러 테스트 파일에 걸친 가장 흔한 범용 픽스처명(`SimpleUploadedFile('x.txt', ...)`) |
| `road.txt` | 60 | `source_data/tests.py` `ViewSmokeTests` 등 |
| `주소_변동분.txt` | 48 | `source_data/tests.py` `test_upload_form_post_creates_and_validates_upload` |
| `batch.zip` | 38 | `source_data/tests.py` `PollingIndicatorAndParentChildDisplayTests`(이번 스텝에 추가) + 이번 UI 검증용 임시 시딩 스크립트 |
| `부가정보_변동분.txt` | 12 | `source_data/tests.py` 부가정보 데이터셋 관련 테스트 |
| `a.txt` | 12 | `source_data/tests.py` `ZipExtractionTests` |
| `demo.txt`/`child.txt` | 6 | 지난 UI 정비 스텝들의 수동 검증 시딩 스크립트 |
| `run*.log`(logs/) | 13 | `dashboard/tests.py` `test_run_log_download_returns_file_content` 등 |

전부 짧은 범용명/테스트 데이터셋 이름 패턴이고, 실제 행안부 배치 파일명(예: `202606_주소DB_변동분.zip`, 수십MB)과 닮은 것이 하나도 없다(전체 3.4MB는 테스트용 더미 바이트 수준). 파일 생성 시각도 2026-07-27(프로젝트 시작)부터 오늘까지 프로젝트 전체 기간에 걸쳐 있어 "테스트를 돌릴 때마다 조금씩 쌓였다"는 설명과 정확히 일치한다. 두 근거(DB 참조 0건 + 패턴/크기/시각 전부 테스트성)가 서로 어긋나는 파일은 없었다 — **835개 전부를 삭제**했고(디렉터리 구조 `data/uploads/uploads/`, `data/uploads/logs/`는 유지), 삭제 후 `manage.py test`를 다시 돌려 `data/uploads/` 파일 수가 0에서 그대로 유지되는 것을 확인했다(격리가 실제로 작동함을 재확인).

### 검증

```
Ran 137 tests in ...s

OK
```

기존과 동일하게 137개 전부 통과(테스트 코드/개수 변경 없음, 격리 방식만 변경). 정리 전후 `data/uploads/` 파일 수: 835 → 0. 이후 `manage.py test`를 2회 연속 실행해 각각 전/후 파일 수가 동일함(증가 없음)을 확인했고, `/tmp`에 `tdma-test-media-*` 임시 디렉터리가 테스트 종료 후 남아 있지 않은 것도 확인했다(정리가 실제로 실행됨).

## 후속 수정 (2026-07-29) — "전체분" 배치 zip이 정상 파일인데도 검증 실패하던 문제

### 증상

실제 행안부 "전체분"(전국 전체, 변동분이 아닌) 배치 `202606_주소DB_전체분.zip`(181MB)을 업로드하니 상태가 즉시 `검증 실패`로 바뀌고 "추출된 파일 0건"이 됐다 — 실패 사유를 보여주는 화면 요소가 아예 없어 원인을 알 방법이 없었다.

### 원인 (Django shell로 실제 파일을 직접 열어 확인)

이 zip은 시도별로 쪼개진 정상 구성(부가정보/주소/지번 × 16개 시도 그룹 + 안내 PDF + 안내 txt + 전국 단위 도로명코드 파일 = 51개)이었다 — 손상되거나 잘못된 파일이 아니었다. 그런데 `source_data/services.py`의 zip 폭탄 방지 상한이:

```python
MAX_ZIP_MEMBERS = 20
```

이 값은 Phase A 설계 시점엔 "구체적 임계값은 나중에"로 남겨진 TODO였고, Phase B 구현 때 근거 없이 20으로 확정됐다 — 그동안 테스트/실사용된 건 전부 "변동분"(delta) 배치(데이터셋당 파일 1개)였기 때문에, "전체분" 배치가 시도별로 쪼개져 파일 개수가 훨씬 많아진다는 사실이 한 번도 검증되지 못했다. 51 > 20이라 `extract_zip_upload()`가 추출 루프 진입 전에 즉시 `ValueError`를 던졌고, 그 예외는 상태값만 `VALIDATION_FAILED`로 바꾸는 데 쓰이고 메시지 자체는 어디에도 저장되지 않아 화면에서 원인을 전혀 알 수 없었다(2차 문제).

### 조치 1 — `MAX_ZIP_MEMBERS`를 20 → 100으로 상향

51(실측) + 향후 다른 데이터셋도 전체분에서 시도별로 쪼개질 가능성을 감안한 여유분을 더해 100으로 정했다. 진짜 zip 폭탄(통상 수천 개 이상의 파일)은 여전히 걸러내면서 실제 배치 구조는 통과시키는 값이라는 근거를 코드 주석에 남겼다. `MAX_ZIP_TOTAL_BYTES`(2GB)는 이번 실패의 원인이 아니었고(이 배치의 실제 압축 해제 총량은 1.37GB로 여유 있음) 그대로 뒀다.

### 조치 2 — 실패 사유를 모델에 저장하고 화면에 표시

`SourceFileUpload`에 `validation_error`(TextField, blank=True) 필드를 추가(`migrations/0002_sourcefileupload_validation_error.py`). `process_uploaded_file()`/`_validate_and_estimate()`가 실패 시 구체적 사유 문자열을 채우고(zip 멤버 수·용량 초과 메시지, `BadZipFile` 사유, "CP949로 디코딩할 수 없음"/"구분자(|)를 찾을 수 없음"), 성공 시엔 빈 문자열로 되돌려 재검증 통과 후 이전 사유가 남지 않게 했다. `upload_detail.html`에 `validation_error`가 있을 때만 보이는 "실패 사유" 행을 "상태" 행 바로 아래에 추가했다(danger 톤 텍스트).

### 검증

실제로 실패했던 업로드(pk=22)에 대해 `process_uploaded_file()`을 다시 실행해 `상태=검증 완료`, `추출된 파일 51건`, `validation_error=''`로 정상 처리됨을 확인했고, Playwright 스크린샷으로도 화면이 "검증 완료" 배지와 51건의 추출 파일 목록을 보여줌을 확인했다. 새 테스트 8개 추가(zip 51개 멤버 정상 처리 회귀 테스트, 상한 초과 시 사유 기록, `BadZipFile` 사유 기록, txt 인코딩/구분자 실패 사유 기록, 성공 시 사유 초기화, 화면에 실패 사유 표시/미표시 2건) — 전체 174개 테스트 통과.

### 추가 조치 (같은 날) — 가이드/안내 부속 파일은 추출 대상에서 제외

51개 멤버 중 실제 데이터가 아닌 부속 파일 2개가 섞여 있었다 — `[가이드]주소DB 활용방법.pdf`(활용 안내서)와 `[자료건수]주소DB(2026년 06월 30일 기준).txt`(건수 요약 안내, 실제 데이터 스키마가 아님). 이 둘은 자식 `SourceFileUpload`로 추출해봤자 어떤 스키마에도 안 맞아 "미상" 데이터셋으로만 남아 목록만 어지럽히므로, 업로드 과정에서 아예 제외하기로 했다.

**판별 기준**: 실제 관측된 두 비데이터 파일이 공통으로 가진 특징은 대괄호 접두어(`[...]`)다. 확장자만으로는 걸러낼 수 없다 - `[자료건수]...txt`는 확장자가 진짜 데이터 파일과 똑같이 `.txt`이기 때문. 그래서 `services.is_data_member(name)`은 "확장자가 `.txt`이면서 대괄호로 시작하지 않음"을 함께 검사한다. 실제 데이터 파일(`주소_*.txt`, `지번_*.txt`, `부가정보_*.txt`, `개선_도로명코드_*.txt` 등)은 전부 이 조건을 만족한다.

**적용 위치**: `extract_zip_upload()`가 zip 멤버를 순회하며 `is_data_member()`를 통과하지 못하는 파일은 아예 자식 행을 만들지 않고 건너뛴다. `MAX_ZIP_MEMBERS`/`MAX_ZIP_TOTAL_BYTES` 상한 검사도 걸러낸 뒤의 실제 데이터 파일 수·용량만 기준으로 계산하도록 순서를 바꿨다 - 부속 파일이 상한 계산에 끼어들지 않게.

**검증**: 실제 업로드(pk=22)에 재적용한 결과 51건 → 49건(가이드 PDF/자료건수 안내 txt 2개 제외, 전국단위 `개선_도로명코드_전체분.txt`는 정상 유지)으로 정확히 줄었음을 확인했고, Playwright 스크린샷으로도 "추출된 파일 (49건)"을 확인했다. 새 테스트 5개 추가(`is_data_member` 단위 테스트 4개 + zip 추출 시 비데이터 파일 스킵 통합 테스트 1개) — 전체 179개 테스트 통과.

### 추가 조치 (같은 날) — 행 삭제 시 실제 파일도 같이 지우도록 구조적으로 막기

위 두 조치를 검증하는 과정에서 화면에 남아 있던 이미 추출된 leftover 파일(가이드 PDF, 자료건수 안내 txt) 2건을 삭제 요청받아 Django shell로 DB 행 + 실제 디스크 파일을 수동으로 같이 지웠다. 그 뒤 사용자가 "다른 leftover 파일들도 전체적으로 스캔해달라"고 요청해 DB 행과 `data/uploads/` 디스크 파일을 전수 교차검증한 결과, 51개의 orphan 파일을 추가로 발견했다 — 원인은 이번 문제를 진단하는 과정에서 `upload.extracted_files.all().delete()`(QuerySet 일괄삭제)로 pk=22의 예전(수정 전) 자식 51건을 지웠는데, Django FileField는 모델 행이 지워져도 실제 파일을 자동으로 지우지 않기 때문이다.

**근본 원인**: leftover 파일이 생기는 실제 시점은 "업로드할 때"가 아니라 "업로드 행을 삭제할 때"다 — Django의 공식 동작(FileField는 삭제 시 파일을 자동으로 안 지움)이 원인이라, 매번 수동으로 파일까지 같이 지우지 않는 한 앞으로도 계속 재발한다.

**조치**: 임시방편(스캔 도구)이 아니라 재발 자체를 막는 쪽으로 - `SourceFileUpload`에 `post_delete` 시그널(`_delete_file_on_upload_delete`)을 추가해 행이 지워지는 모든 경로(단건 `instance.delete()`, `QuerySet.delete()` 일괄삭제, `parent_upload`의 `CASCADE`로 인한 연쇄삭제)에서 실제 디스크 파일도 함께 지워지도록 했다. `post_delete` 수신자가 등록돼 있으면 Django의 삭제 Collector가 일괄삭제의 "빠른 경로(fast-delete)" 최적화(신호를 건너뛰는 단일 SQL DELETE)를 자동으로 포기하므로, 일괄삭제에서도 이 함수가 매 행마다 정상 호출된다.

**검증**: 발견된 51개 orphan 파일을 스크립트로 삭제해 DB 행(100개)과 디스크 파일(100개)이 정확히 일치함을 확인했다. 새 테스트 3개 추가(단건 삭제, 일괄삭제, 부모 CASCADE 삭제 각각에서 실제 파일이 지워지는지) — 전체 182개 테스트 통과. 스키마 변경이 없어 마이그레이션은 불필요.

### 추가 조치 (2026-07-29) — "검증 완료"와 "적재 완료"가 같은 초록 배지라 구분이 안 되던 문제

실제 데이터 적재를 시작한 뒤(202606_주소DB_전체분.zip의 49개 추출 파일 화면에서) 사용자가 "어떤 파일이 적재됐고 어떤 파일이 안 됐는지 보여달라"고 요청했다. 확인해 보니 `_upload_status_badge.html`이 `VALIDATED`(검증만 완료)와 `LOADED`(실제 DB 적재까지 완료)를 똑같이 `role='success'`(초록)로 매핑하고 있었다 — 텍스트 라벨만 다르고 색은 같아서, 49건짜리 목록에서 실제 적재된 파일(2건)을 한눈에 찾기 어려웠다.

**조치**: `_status_badge.html`에 새 역할 `loaded`(`bg-primary/10 text-primary` - 매뉴얼 뷰어 사이드바 활성 항목과 같은 톤, 새 색상값 추가 없이 기존 토큰 재사용)를 추가하고, `_upload_status_badge.html`에서 `LOADED` 상태만 이 역할로 분리했다(`VALIDATED`는 기존 `success` 그대로). 기존 테스트 2개(`test_loaded_gets_success_badge`, `test_upload_list_uses_same_badge_partial`)가 "LOADED도 success 배지"라는 이제는 틀린 전제였어서 새 색상 기준으로 갱신했다.

**검증**: 실제 pk=74 추출 파일 화면 스크린샷으로 확인 — `주소_세종특별자치시.txt`/`개선_도로명코드_전체분.txt`(현재 실제로 적재된 2건)만 파란 배지, 나머지 47건은 초록 배지로 정확히 구분됨. `tailwind build` 재빌드 확인. 196개 테스트 전부 통과.

### 추가 조치 (2026-07-29) — "실행 이력" 표가 실행이 끝나도 "실행 중"에 멈춰 있던 문제

사용자가 실제 로더를 실행해 보다가 "로더 실행 요약 배지는 성공으로 바뀌었는데 실행 이력 표는 계속 실행 중으로 나온다"고 물어왔다. 원인 확인: `upload_detail.html`의 "로더 실행" 요약 배지는 `_status_fragment.html`을 통해 htmx로 3초마다 자기 자신을 다시 불러오는 자기-재기동 패턴이라 실시간으로 갱신되지만, 바로 아래 "실행 이력" 표는 `{% for run in runs %}`로 **페이지 최초 로드 시점에 딱 한 번만** 정적으로 그려지고 있었다 — 그래서 실행이 페이지를 연 뒤에 끝나도, 새로고침하기 전까진 로드 당시의 스냅샷(실행 중)에 멈춰 있었다. 버그가 아니라 데이터는 이미 정상 처리된 상태였지만, 화면이 이를 실시간으로 반영하지 못했다.

**조치**: "실행 이력" 표를 `_status_fragment.html`과 완전히 같은 자기-재기동 패턴을 쓰는 별도 조각(`_run_history_fragment.html`) + 별도 엔드포인트(`source_data:run_history_fragment`)로 분리했다. 두 조각을 하나로 합치지 않고 따로 둔 이유: 화면에서 "로더 실행"과 "실행 이력"이 서로 다른 카드(`<div>`)라 레이아웃을 바꾸지 않으면서 각자 독립적으로 갱신되게 하려면 각자 자기 자신을 폴링하는 편이 더 단순하기 때문이다. `upload_detail` 뷰의 이제 안 쓰는 `runs` 컨텍스트 값도 함께 정리했다.

**검증**: 실제 파일(부가정보_세종특별자치시.txt)에 dry-run을 걸어 두고 Playwright로 4초 간격 폴링하며 관찰 — t=32초까지 "실행 중"에 머물다 t=36초에 페이지 새로고침 없이 "성공"으로 스스로 바뀌는 것을 실측 확인했다(스크린샷 포함). 기존 `RunHistoryBadgeTests`가 정적 페이지 응답에서 배지를 찾도록 돼 있어 새 조각 엔드포인트를 직접 호출하도록 갱신했고, 회귀 테스트(정적 페이지엔 "실행 중" 텍스트가 없고 조각을 불러오는 hx-get만 있어야 함) + 조각 자체의 폴링 시작/중단 조건 테스트를 추가했다. 3개 테스트 추가, 199개 전부 통과.

### 추가 조치 (2026-07-29) — 컬럼 수가 다른 파일을 잘못 적재해도 "성공"으로만 보이던 문제

사용자가 실제로 다른 데이터셋 파일(§6 "도로명주소 한글" 배포본, 24컬럼)을 이 프로젝트의 §8 "주소DB" 포맷(11컬럼) 전용 로더로 "도로명주소"라고 확정해 실행했다 — dry-run/실적재 둘 다 "성공"으로 끝났지만 읽음/생성/갱신/스킵/에러 전부 0이었다. 원인: `iter_pipe_rows()`의 컬럼 수 화이트리스트 검증이 24컬럼짜리 줄을 전부 스킵했고(줄마다 경고 로그는 남겼지만 화면 요약엔 안 보임), 예외가 안 났으니 `RunStatus.SUCCESS`로 끝났다 — "성공"이라는 표시와 실제로는 아무 것도 처리되지 않은 상태가 겉보기에 구분이 안 됐다.

**조치**: `is_possibly_orphaned`와 같은 원리로, 상태값 자체는 바꾸지 않고 `SourceFileLoadRun`에 파생 프로퍼티 `is_suspiciously_empty`(`status == SUCCESS and read_count == 0`)를 추가했다. `_run_status_badge.html`에 이 조건일 때만 뜨는 별도 경고 배지("⚠ 처리된 행 없음", 툴팁으로 원인 후보 안내)를 얹었다 — 기존 "성공" 배지는 그대로 두고 경고를 나란히 보여주는 방식(FAILED/orphaned와 동일한 "색을 섞지 않는다" 원칙).

**검증**: 실제 문제가 됐던 업로드(rnaddrkor_sejong.txt, pk=205) 화면에서 "성공" 옆에 "⚠ 처리된 행 없음" 배지가 dry-run/실적재 두 이력 행 모두에 정확히 뜨는 것을 스크린샷으로 확인했다. 모델 프로퍼티 단위 테스트 4개(성공+읽음0/성공+읽음>0/실패+읽음0/실행중+읽음0) + 배지 렌더링 테스트 2개(정상 성공엔 경고 없음, 읽음0 성공엔 경고 있음) 추가 — 전체 208개 테스트 통과. 스키마 변경 없음(프로퍼티만 추가).

### 추가 조치 (2026-07-29) — 원천파일 삭제 기능 신규 추가

바로 위 문제(잘못된 데이터셋 파일 업로드)를 실제로 겪은 사용자가 "이 파일 자체를 지우고 싶다"고 요청했다 — 지금까지 원천파일관리 화면엔 **업로드/조회/데이터셋 확정/로더 실행만 있고 삭제 기능 자체가 없었다.**

**설계**: 새 POST 뷰 `delete_upload(pk)`을 추가한다. 삭제는 `upload.delete()` 한 줄로 끝난다 — `parent_upload`가 `CASCADE`라 zip을 지우면 추출된 자식 파일 행도 함께 지워지고, 이미 만들어 둔 `post_delete` 시그널(바로 위 "행 삭제 시 실제 파일도 같이 지우도록" 절 참고) 덕분에 부모/자식 각각의 실제 디스크 파일까지 자동으로 정리된다 - 이번에 새로 손댈 것이 없다.

**가드 조건 1개만 추가**: 로더가 `VALIDATING`/`LOADING` 중일 때(백그라운드 subprocess가 그 업로드 행을 참조하며 실행 중)는 삭제를 막는다 — 삭제하면 그 subprocess가 나중에 `finalize_load_run()`에서 이미 사라진 `SourceFileLoadRun`(부모 CASCADE로 같이 지워짐)을 찾다가 예외를 낸다. 이 경우는 에러 메시지를 보여주고 삭제하지 않는다. 그 외 모든 상태(UPLOADED/VALIDATED/VALIDATION_FAILED/LOADED/LOAD_FAILED)에서는 자유롭게 삭제 가능 — 로더가 성공적으로 데이터를 적재했더라도, `SourceFileUpload`↔`Address`/`RoadName` 사이엔 어떤 FK도 없어(로더는 파일을 읽어 도메인 테이블에 쓸 뿐 되돌아오는 참조를 만들지 않는다) 원천파일 행을 지워도 이미 적재된 도메인 데이터에는 아무 영향이 없다.

**UI**: 목록(`upload_list.html`)과 상세(`upload_detail.html`) 두 화면 모두에 "삭제" 버튼을 추가한다 — 파괴적 동작이라 `onsubmit="return confirm(...)"` 자바스크립트 확인창을 거친 뒤에만 POST가 나가게 한다(이 프로젝트에 아직 없던 첫 삭제 액션이라 확인 절차를 명시적으로 넣는다).

**검증**: 실제 문제 파일(202606_도로명주소 한글_전체분.zip, 자식 파일들 포함)을 화면에서 삭제 버튼으로 직접 지워, 목록에서 사라지고 `data/uploads/`에서 관련 파일이 실제로 없어지는 것까지 확인했다. 새 테스트 추가(정상 삭제 시 자식/파일까지 정리되는지, LOADING/VALIDATING 중엔 삭제가 막히는지, 확인 없이 GET으로는 삭제 안 되는지) — 스키마 변경 없음(뷰/템플릿 추가만).

### 추가 조치 (2026-07-29) — zip 부모 행의 상태만 보고는 자식 적재 여부를 알 수 없던 문제

위에서 실제로 zip 하나(202606_주소DB_전체분.zip)를 삭제하려던 중, 사용자가 "이 파일 상태가 '검증 완료'인데, 세종은 이미 적재 완료 아니야?"라고 물었다. 확인해 보니 **zip 부모 행 자체의 `status`는 압축 해제가 끝난 시점(그날 10:31)에 `VALIDATED`로 고정되고, 그 이후 자식이 몇 개나 실제로 적재되든 절대 바뀌지 않는다** — 적재는 자식 개별 파일 단위로만 일어나고 부모 행은 로더 실행 대상 자체가 아니기 때문이다(실제로 이 zip은 자식 49개 중 3개(세종 관련)가 이미 적재 완료 상태였다). 값 자체는 틀리지 않았지만(그 필드가 원래 담는 의미로는 정확함), 목록 화면만 봐서는 이 사실을 전혀 알 수 없었다.

**조치**: `SourceFileUpload`에 `extracted_children_count`/`loaded_children_count` 프로퍼티를 추가했다. 목록(`upload_list.html`)의 상태 배지 옆에 "{적재됨}/{전체} 적재" 작은 배지를 추가(zip이고 자식이 있을 때만, 적재된 게 있으면 파란 톤, 없으면 회색 톤)하고, 상세(`upload_detail.html`)의 "추출된 파일 (N건)" 제목 옆에도 "— M건 적재 완료" 텍스트를 추가했다(적재된 게 하나도 없으면 표시 안 함).

**검증**: 실제 zip(pk=74, 자식 49개 중 3개 적재됨)의 목록/상세 화면 스크린샷으로 "3/49 적재"·"— 3건 적재 완료"가 정확히 뜨는 것을 확인했다. 모델 프로퍼티 테스트 2개 + 화면 렌더링 테스트 5개(상세 페이지 있음/없음, 목록 배지 색상 있음/없음, 단일 파일엔 배지 자체가 안 뜸) 추가 — 전체 222개 테스트 통과. 스키마 변경 없음(프로퍼티만 추가).

### 추가 조치 (2026-07-30) — 적재 완료 후엔 로더를 다시 실행할 방법이 없던 문제 + `LogCapture`가 공통 헬퍼의 경고를 못 잡던 버그

사용자가 (건물DB의 "관련지번" 탭, §12 — 아직 모델/로더가 없는 데이터셋인데 `BUILDING`으로 잘못 확정됐던) 한 파일에 실적재를 실행했더니 "성공"+"⚠ 처리된 행 없음"으로 끝났고, 이걸 다시 실행하고 싶었지만 **화면에 로더 실행 버튼 자체가 사라져 있었다** — `upload_detail.html`이 `upload.status == 'VALIDATED'`일 때만 실행 폼을 보여주는데, 한 번이라도 실행하고 나면(dry-run 제외) `status`가 `LOADING`→`LOADED`/`LOAD_FAILED`로 영구히 바뀌어 그 뒤로는 절대 `VALIDATED`로 돌아오지 않기 때문이다. 정작 `start_load_run()` 서비스 함수 자체엔 `has_loader` 말고는 아무 상태 제약이 없다 — 순전히 템플릿의 조건문이 재실행을 막고 있었다.

같은 문제를 진단하던 중 **두 번째, 더 넓게 영향을 미치는 버그**를 발견했다: 이 실행의 `log_excerpt`/`log_file`이 완전히 비어 있었다(경고 한 줄도 없음). 원인은 `LogCapture(logger)`가 각 로더 커맨드 **자기 자신의 `__name__` 로거**에만 핸들러를 붙이는데, 컬럼 수 불일치 경고(`iter_delimited_rows`)와 부가정보 매칭 실패 경고(`process_additional_info_row`)는 둘 다 `_etl_common.py` **자신의** 별도 모듈 로거(`address.management.commands._etl_common`)를 통해 남기기 때문이다 — 이름이 다른 형제 로거라 핸들러가 못 잡는다. 6개 로더 전부가 이 패턴을 그대로 쓰고 있어, "컬럼 수가 안 맞아 전부 스킵됐다"처럼 가장 흔하고 가장 알고 싶은 실패 사유가 지금까지 어떤 로더에서도 로그에 안 남고 있었다(이번 파일은 우연히 컬럼 불일치가 유일한 스킵 사유라 read_count=0으로 드러났을 뿐, 그렇지 않았다면 완전히 조용히 묻혔을 것).

**조치 1 — 재실행 가능 상태 확장**: `SourceFileUpload`에 `can_trigger_run` 프로퍼티를 추가한다 — `has_loader and status not in (VALIDATING, LOADING)`. `VALIDATED`뿐 아니라 `UPLOADED`/`VALIDATION_FAILED`/`LOADED`/`LOAD_FAILED`에서도 실행 폼을 계속 보여주되, 실제로 백그라운드 subprocess가 그 파일을 참조하며 돌고 있는 `VALIDATING`/`LOADING` 중에는 막는다 — 삭제 기능(`delete_upload`)이 이미 같은 두 상태에서 같은 이유로 막고 있는 것과 동일한 원칙을 재사용한 것이다. `upload_detail.html`의 조건을 `upload.status == 'VALIDATED'` → `upload.can_trigger_run`으로 바꾸고, 안내 문구도 "검증이 완료된 상태(VALIDATED)에서만 실행할 수 있습니다" → "검증/적재가 진행 중일 때는 실행할 수 없습니다"로 고친다(이제 이 문구는 진행-중 상태에서만 보인다).

**조치 2 — `LogCapture`가 구독할 로거를 공통 부모로 변경**: `_etl_common.py`에 `COMMANDS_LOGGER = logging.getLogger('address.management.commands')`를 새로 두고, 6개 로더 커맨드 전부의 `LogCapture(logger)` 호출을 `LogCapture(COMMANDS_LOGGER)`로 바꾼다. 각 커맨드 자신의 `logger.warning(...)` 호출은 그대로 두어도 된다 — 자식 로거는 기본값(`propagate=True`)으로 항상 부모까지 레코드를 전달하므로, 부모 로거에 붙인 핸들러 하나가 그 커맨드 자신의 경고와 `_etl_common.py`의 경고를 모두 받는다. subprocess 단위로 완전히 분리된 파이썬 프로세스라(서비스안 §4.2), 두 로더가 동시에 실행돼도 서로의 로그가 섞일 위험은 없다.

## 후속 수정 (2026-07-30) — 같은 원천파일의 실적재 중복 실행 방지(내용 해시 기반 버전 관리)

`can_trigger_run`(바로 위 조치 1)이 재실행을 다시 허용하게 되면서, 사용자가 실제로 이미 성공적으로 실적재된 `rn_sejong.txt`를 화면에서 다시 "실제 적재 실행"해 확인해 보니 — 실행 자체는 (upsert라) 안전했지만(DB에 중복 행이 안 생김), **의도치 않은 재실행 자체를 막을 방법이 없다**는 문제를 지적했다. 지금 구조로는 (a) 같은 업로드 행을 다시 트리거하는 것도, (b) 완전히 같은 내용의 파일을 새로 업로드해서 트리거하는 것도 전혀 구분/차단되지 않는다.

### 설계

**"같은 파일"의 기준 — 파일명이 아니라 내용 해시(SHA-256)**: 파일명이 같아도 내용이 다를 수 있고(다음 달 배치가 같은 이름으로 올 수 있음), 내용이 같아도 파일명이 다를 수 있다(재다운로드/재업로드). 유일하게 신뢰할 수 있는 "동일 파일" 판정 기준은 바이트 단위 내용 해시다. `SourceFileUpload.content_hash`(SHA-256, 64자)를 신규 추가하고, 검증 시점(`_validate_and_estimate` - 단건 파일과 zip 자식 파일 전부 이 경로를 거침)에 파일 전체를 청크 단위로 읽어 계산한다.

**차단 지점 — `start_load_run()` 한 곳**: 이 서비스 함수가 UI(`trigger_run` 뷰)와 관리 커맨드 직접 실행(CLI) 양쪽이 공유하는 유일한 진입점은 아니다 — CLI에서 `manage.py load_xxx_data --file <경로>`를 직접 돌리는 건 애초에 `SourceFileUpload`/`start_load_run()`을 거치지 않는 별개 경로이므로 이번 차단 대상에서 명시적으로 제외한다(설계 범위: 앱의 UI 워크플로우만). `dry_run=False`(실적재)로 호출될 때만 확인하고, dry-run은 DB에 아무 것도 안 남기는 순수 검증 도구라 대상에서 제외한다 — **같은 `content_hash`를 가진 어떤 `SourceFileUpload`든(자기 자신 포함) `SourceFileLoadRun(is_dry_run=False, status=SUCCESS)` 이력이 이미 있으면** `ValueError`를 던져 `trigger_run` 뷰가 이미 쓰고 있는 기존 에러 메시지 경로(`messages.error`)로 그대로 표시되게 한다(새 UI 컴포넌트 필요 없음).

**절대 차단이 아니라 명시적 우회 옵션**: 이 프로젝트는 지금까지 "정상적인 재실행"을 막아 뒀다가 뒤늦게 푼 적이 이미 있다(바로 위 `can_trigger_run` 자체가 그 사례). 로더 버그를 고친 뒤 같은 파일을 의도적으로 다시 적재하고 싶은 경우가 실제로 있을 수 있으므로, `start_load_run(upload, dry_run, force=False)`에 `force` 인자를 추가하고 트리거 폼에 "이미 적재된 파일이어도 다시 적재(강제)" 체크박스를 하나 더 둔다 — 기본은 차단, 명시적으로 체크해야만 우회. `delete_upload`가 `VALIDATING`/`LOADING`만 막고 나머지는 다 허용하는 것과 같은 "위험한 기본 동작은 막되 탈출구는 남긴다"는 이 프로젝트의 일관된 태도를 그대로 따른다.

**기존 업로드 소급 적용 — 데이터 마이그레이션으로 백필**: 이미 업로드된 실 파일(15개 시도 주소/부가정보/지번/건물, 나머지 rn_*.txt 등)은 디스크에 그대로 남아 있으므로, 데이터 마이그레이션으로 기존 `SourceFileUpload` 전체에 대해 `content_hash`를 한 번 계산해 채운다(파일이 이미 지워졌거나 없는 행은 건너뜀) — 이 기능이 지금부터 업로드되는 파일만이 아니라 이미 있는 파일에도 곧바로 적용되게 하기 위함이다.

### 범위 밖

- CLI(`manage.py load_xxx_data --file`) 직접 실행에 대한 차단 — `SourceFileUpload`를 거치지 않는 별개 경로라 이 메커니즘이 애초에 적용될 수 없음(위 설계 참고)
- zip(`is_archive=True`) 행 자체의 해시 계산 — 실제로 로더가 실행되는 대상은 항상 추출된 개별 자식 파일이고 zip 자체는 애초에 `has_loader=False`(로더 실행 대상이 아님)라, zip 행은 `content_hash`를 비워 둔다(`_validate_and_estimate`가 zip 자체에는 호출되지 않음 - `process_uploaded_file`이 압축 해제만 하고 끝냄). 자식 파일의 해시만으로 이번 요구사항을 충분히 충족한다

**검증**: `manage.py test` 246개 전부 재통과 확인 후, `load_legal_region_data`/`load_building_data`에 각각 실제 컬럼 수 불일치 fixture로 `--load-run-id` 연동 테스트를 추가해 `log_excerpt`에 "컬럼 수 불일치" 문구가 실제로 담기는 것을 확인했다(이전엔 빈 문자열). `can_trigger_run` 프로퍼티 테스트(각 상태값에서의 참/거짓) + `upload_detail.html`이 `LOADED`/`LOAD_FAILED` 상태에서도 실행 버튼을 보여주는 뷰 테스트를 추가했다. jibun_sejong.txt(pk=238) 자체는 그대로 둔다 — 건물DB "관련지번" 탭에 대응하는 모델(`BuildingRelatedJibun`)이 아직 없어 재실행해도 여전히 0행이지만, 이건 이번 조치가 풀 문제가 아니라 그 별도의, 계속 보류 중인 모델링 작업의 몫이다. 스키마 변경 없음(프로퍼티/로거 배선만 변경).

### 구현 완료 (2026-07-30)

설계(§ "내용 해시 기반 중복 적재 방지")를 그대로 구현했다.

#### 생성/수정된 파일

- `source_data/models.py` — `SourceFileUpload.content_hash`(CharField(64), `db_index=True`) 신규, `previous_successful_load` 프로퍼티 신규(같은 해시를 가진 어떤 업로드든 실적재 성공 이력을 찾음)
- `source_data/services.py` — `compute_content_hash(path)`(SHA-256, 청크 스트리밍) 신규, `_validate_and_estimate()`가 검증마다 계산해 저장, `start_load_run(upload, dry_run, triggered_by=None, force=False)`에 차단 로직 추가
- `source_data/views.py` — `trigger_run`이 POST의 `force` 값을 읽어 그대로 전달
- `source_data/templates/source_data/upload_detail.html` — "강제 재적재" 체크박스 추가 + `previous_successful_load`가 있을 때 사전 안내 배너(중립 톤)
- `source_data/migrations/0004_sourcefileupload_content_hash.py`(스키마) + `0005_backfill_content_hash.py`(데이터, 기존 업로드 전체 소급 해시 계산 - 로직을 `services.py`와 별도로 복제해 마이그레이션이 향후 서비스 코드 변경과 독립적이게 함, Django 관례)
- `source_data/tests.py` — `ComputeContentHashTests`(3) + `PreviousSuccessfulLoadTests`(3) + `ViewSmokeTests`에 4개(차단/강제우회/dry-run 비영향/사전 안내 배너) 추가

#### 실제 데이터로 검증

마이그레이션 적용 후 실제 dev DB의 기존 업로드 120건(파일이 실제로 남아 있는 전부) 모두 `content_hash`가 백필됨을 확인했다. 이미 이번 세션에서 실적재를 두 번 실행했던 `rn_sejong.txt`(pk=276)로 실전 검증:

- `start_load_run(upload, dry_run=False)`(force 없이) → 실제로 `ValueError`가 발생하며 차단됨 - 메시지에 실제 이전 적재 파일명(`rn_sejong.txt`)과 시각(`2026-07-30 02:19`)이 정확히 표시됨.
- `start_load_run(upload, dry_run=True)` → 차단 없이 정상 시작(진단 도구는 영향받지 않아야 한다는 설계 그대로).
- `start_load_run(upload, dry_run=False, force=True)` → 차단 우회하고 정상 시작.
- 위 두 백그라운드 실행을 순서를 기다리지 않고 거의 동시에 트리거해(검증 방법 자체의 실수) SQLite 단일 라이터 제약으로 두 subprocess가 서로 잠금 경합을 일으켜 일부 행에서 일시적 에러가 났다(이 프로젝트가 이미 알고 있던 제약 - "SQLite는 동시 라이터를 지원하지 않아 여러 파일을 순차 실행해야 한다", etl-architecture-proposal.md/build progress에 기존 기록) - 이번에 새로 만든 차단/우회 로직 자체의 결함이 아님을 최종 행 수 재확인(`LegalRegionEnglishInfo` 610건, `RoadNameEnglishInfo` 15,080건, 세종 반곡동 영문명도 정확 - 변경 전과 동일)으로 확인했다. 향후 유사 검증 시 반드시 순차적으로(하나가 끝난 뒤 다음을) 실행할 것.

#### 테스트

`manage.py test` 291개(281+10) 전부 통과. `manage.py check`/`makemigrations --check --dry-run` 이상 없음(백필 마이그레이션 적용 완료 후 확인).
