# 영문명(English Name) 설계안 — LegalRegionEnglishInfo / RoadNameEnglishInfo (2026-07-30)

사용자가 영문도로명주소DB(source-schema-reference.md §15) 원천 파일 업로드 후 "기존 주소DB에 연관된 영문명 로더까지 다 만들어 달라"고 요청했다. 새 모델 설계가 필요한 단계라 [[feedback-doc-before-code]] 원칙대로 모델·로더 코드보다 이 문서를 먼저 쓴다.

## 1. 무엇을 저장할 것인가 — 원본 행 그대로가 아니라 정규화

§15가 이미 실측으로 확인한 대로, 영문도로명주소DB 원본은 **지번(§9)과 같은 granularity**(한 행 = 법정동+산여부+지번본번/부번+건물)로 반복되지만, 그 안에서 실제로 **새로운 정보**는 딱 두 종류뿐이다:

1. 영문 시도명/시군구명/법정읍면동명/법정리명(#2~#5) — **법정동코드(#1)에만 종속**
2. 영문 도로명(#10) — **도로명코드(#9)에만 종속**

나머지 컬럼(#6~#8 산여부/지번본번/지번부번, #11~#13 지하여부/건물본번/건물부번, #14 건물관리번호, #15 우편번호, #16 이동사유코드, #17 공동주택여부, #18 대표지번여부)은 전부 (a) 원본 파일의 PK를 구성하기 위한 세분화 컬럼이거나 (b) 이미 `Building`/`AddressAdditionalInfo`/`Address`에 저장된 값의 중복이다 — 어느 쪽도 "영문명"이라는 이번 요청의 핵심과 무관하다.

**실증(추측이 아님)**: `rn_세종특별자치시.txt`(32,978행, 법정동코드 140개 고유)와 `rn_서울특별시.txt`(612,822행, 법정동코드 470개 고유)를 전수 스캔해 같은 법정동코드끼리 영문 지역명이 충돌하는 사례, 같은 도로명코드끼리 영문 도로명이 충돌하는 사례가 **각각 0건**임을 확인했다. 즉 이 정규화는 이론적 추정이 아니라 실데이터로 검증된 결정이다.

이 판단은 Region(법정동코드 단위로 시도/시군구/읍면동/리 반복 저장 안 함)·Road(도로명코드 단위로 시도명/시군구명 반복 저장은 하되 그건 RoadName 자체가 이미 그 레벨이라 별개) 스텝부터 일관된 이 프로젝트의 정규화 원칙과 같은 결이다.

## 2. 모델 — 왜 기존 모델에 필드를 추가하지 않고 별도 테이블 2개를 신설하는가

| 안 | 장점 | 단점 |
|---|---|---|
| `LegalRegion`/`RoadName`에 영문 필드를 직접 추가 | 새 테이블/조인 없음 | **원천 파일 경계와 어긋난다** — 영문도로명주소DB는 법정동코드 전체자료/주소DB와 완전히 별개로 배포되는 파일이다. 기존 `load_legal_region_data`/`load_road_data`가 매번 전체 필드를 upsert하는데, 영문 필드까지 그 upsert 대상에 있으면 "영문 파일이 아직 안 실린 지역을 법정동코드 파일이 다시 적재할 때 영문 필드를 실수로 비우지 않게" 방어 로직을 그 기존(이미 검증된) 로더들에 추가해야 한다 |
| **별도 테이블(`LegalRegionEnglishInfo`/`RoadNameEnglishInfo`), `OneToOneField(primary_key=True)`(추천, 확정)** | `AddressAdditionalInfo`가 이미 세운 "파일 경계 = 테이블 경계" 선례와 완전히 같은 논리 - 영문명 로더가 독립적으로 실행/재실행돼도 `load_legal_region_data`/`load_road_data`는 전혀 건드릴 필요가 없다 | 조인 하나씩 늘어나지만 이미 `AddressAdditionalInfo` 패턴으로 검증된 비용이라 새로운 리스크 아님 |

**PK는 surrogate id가 아니라 `OneToOneField(primary_key=True)`** — Region/Road/AddressJibun의 "항상 surrogate PK" 관례와 다르지만, `AddressAdditionalInfo`도 같은 이유(1:1 테이블 스플릿, 새 surrogate id가 아무 의미도 안 만듦)로 이미 이 예외를 뒀다 - 같은 판단을 반복 적용한다.

**두 모델을 하나로 합치지 않는 이유**: `LegalRegion`과 `RoadName`은 서로 다른 자연키(법정동코드 vs 도로명코드)를 갖는 독립된 엔티티다. 하나의 모델에 두 개의 nullable FK를 두는 것은 "이 행이 법정동용인지 도로명용인지" 애매한 상태를 허용하게 돼 유니크 제약도 지저분해진다 - `RegionMapping`이 N:M을 위해 별도 모델인 것과 달리 여기는 두 개의 독립된 1:1 관계이므로 모델도 독립적으로 둔다.

```python
class LegalRegionEnglishInfo(models.Model):
    legal_region = models.OneToOneField(LegalRegion, on_delete=models.CASCADE, primary_key=True, related_name='english_info')
    english_sido_name = models.CharField(max_length=40, blank=True)
    english_sigungu_name = models.CharField(max_length=40, blank=True)
    english_emd_name = models.CharField(max_length=40, blank=True)
    english_ri_name = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class RoadNameEnglishInfo(models.Model):
    road_name = models.OneToOneField(RoadName, on_delete=models.CASCADE, primary_key=True, related_name='english_info')
    english_name = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
```

`on_delete=CASCADE`(PROTECT 아님) — `AddressAdditionalInfo`와 같은 이유: 이 두 모델은 부모(LegalRegion/RoadName)가 사라지면 존재 의미가 없는 진짜 1:1 부속 정보이지, Building/Address가 참조하는 "보호돼야 할 부모"가 아니다.

## 3. 로더 — 전체 행이 아니라 코드 단위로 in-memory dedup 후 적재

원본 32,978~612,822행을 한 줄씩 그대로 upsert하면 세종 기준 140+1,137=1,277개의 실제 대상에 대해 32,978번 중복 upsert가 발생한다 - 이미 §1에서 실증한 "코드당 값이 항상 같다"는 사실을 이용해, **파일을 한 번 스캔하며 `{법정동코드: (4개 영문명)}`/`{도로명코드: 영문도로명}` 두 개의 in-memory dict로 모은 뒤, 그 dict 크기만큼만 실제 upsert**한다(LegalRegion 로더가 자기참조 계층 때문에 전체 파일을 메모리에 올리는 것과 같은 성격의 최적화 - 이 프로젝트에 새로운 패턴은 아니다).

- **`read` 통계는 원본 파일 스캔 행 수**(다른 로더와 동일하게 실제 읽은 줄 수), **`created`/`updated`/`skipped`/`errors`는 최종 upsert 대상(dedup된 코드 수) 기준**이라는 게 이 로더만의 특이점 - 다른 로더들은 `read == created+updated+skipped+errors`가 성립하지만 이 로더는 안 그렇다(read가 훨씬 큼). ETL 실행 로그 화면에 그대로 노출되므로, 로더 자체의 docstring과 이 문서에 명시해 향후 혼란을 막는다.
- **매칭**: `legal_region = LegalRegion.objects.filter(code=...).first()`, `road_name = RoadName.objects.filter(code=...).first()` - 없으면 스킵+경고(다른 로더들의 "선행 FK 없으면 스킵" 패턴과 동일). 세종/서울 둘 다 실제로 `LegalRegion`/`RoadName`이 이미 로드돼 있어(전자는 세종만, 후자는 전국) 스킵 없이 실제로 적재될 것으로 예상.
- **변경사유 분기 없음** — 이동사유코드가 전체분 파일에서 항상 빈 문자열임을 실측 확인했으므로(§15) `AddressAdditionalInfo`/`LegalRegion`과 같은 무분기 upsert.
- **트랜잭션**: dedup된 대상 수가 세종 기준 1,277개, 서울도 470+13,943=14,413개 수준이라(원본 행 수보다 훨씬 작음) 배치 커밋(1000개 단위) + dry-run 롤백의 기존 패턴을 그대로 쓴다(LegalRegion처럼 전체를 한 트랜잭션으로 묶을 필요 없음 - 자기참조 계층이 아니므로).

## 4. SourceDataset / 자동 분류 — 새 값 추가 + 기존 컬럼 수 매핑 버그 수정

새 `SourceDataset.ENGLISH_ADDRESS`('영문도로명주소') 추가, `LOADER_COMMAND_MAP`에 연결.

**실제 업로드 중 발견한 버그**: 사용자가 올린 zip의 자식 파일(`rn_세종특별자치시.txt` 등, 18컬럼, 파일명에 한글 키워드 없음)이 자동으로 `DETAIL_ADDRESS`(상세주소)로 잘못 분류돼 있었다 - `source_data/services.py`의 `COLUMN_COUNT_CANDIDATES`에 `18: [SourceDataset.DETAIL_ADDRESS]`가 남아 있었기 때문이다. 이건 **오래된 버그**였다 - `DetailAddress`의 실제 확정 컬럼 수는 16(source-schema-reference.md §5, 2026-07-30 오전에 이미 확정)인데 이 딕셔너리는 여전히 예전 §3 추정치(18)를 쓰고 있었다. 실제 `DetailAddress` 원천(`adrdc_세종.txt`)이 16컬럼이라 이 잘못된 항목은 지금까지 한 번도 올바르게 발동한 적이 없었고(16≠18이라 매칭 자체가 안 됨), 이번에 우연히 컬럼 수가 같은(18) 새 데이터셋이 나타나면서 처음으로 잘못 발동했다. `16: [SourceDataset.DETAIL_ADDRESS]`로 정정하고 `18: [SourceDataset.ENGLISH_ADDRESS]`를 추가한다.

추가로 `FILENAME_HINTS`에 `('rn_', SourceDataset.ENGLISH_ADDRESS)`를 등록 — 이 데이터셋만 유일하게 파일명에 한글 키워드가 없어서(`rn_seoul.txt` 등, 영문 지명) 컬럼 수 교차검증 이전에 파일명 1차 신호로 확실하게 잡을 방법이 필요하다. 다른 실존 파일명(주소_/지번_/부가정보_/build_/jibun_/개선_도로명코드/법정동코드) 어디에도 "rn_" 부분 문자열이 없어 충돌 위험이 없음을 확인했다.

## 5. 화면 — 이번 단계 범위 밖

관리자(`admin.py`) 등록만 하고, 검색/상세 화면에 영문명을 노출하는 것은 요청 범위 밖으로 남긴다(요청은 "로더까지"였다). 필요해지면 §4.1(주소 상세)/§8(상세주소 표) 같은 후속 스텝으로.

## 범위 밖 사항

- 검색/상세 화면에 영문명 표시 (§5)
- `AddressJibun`/`Building` 등 다른 엔티티에 영문명을 연결하는 것 - 이 원천엔 그런 정보(예: 영문 건물명)가 없음
- "영문도로명주소 변동분" 형식 검증 - 이번엔 전체분만 확보

## 구현 완료 (2026-07-30)

설계안(§1~§4)을 편차 없이 그대로 구현했다.

### 생성/수정된 파일

- `address/models.py` — `LegalRegionEnglishInfo`(`RegionMapping` 뒤) / `RoadNameEnglishInfo`(`RoadSegment` 뒤) 신규
- `address/migrations/0008_legalregionenglishinfo_roadnameenglishinfo.py` — 신규 마이그레이션
- `address/admin.py` — `LegalRegionEnglishInfoInline`/`RoadNameEnglishInfoInline`(둘 다 `StackedInline`, `AddressAdditionalInfoInline`과 같은 패턴 - 인라인 전용, 독립 등록 안 함)을 각각 `LegalRegionAdmin`/`RoadNameAdmin`에 추가
- `address/management/commands/load_english_address_data.py`(신규) — §3 그대로 구현
- `source_data/models.py` — `SourceDataset.ENGLISH_ADDRESS` 신규, `LOADER_COMMAND_MAP`에 연결
- `source_data/services.py` — `COLUMN_COUNT_CANDIDATES`의 `18: [DETAIL_ADDRESS]`를 `16: [DETAIL_ADDRESS]`로 정정(§4의 실제 버그 수정) + `18: [ENGLISH_ADDRESS]` 추가, `FILENAME_HINTS`에 `('rn_', ENGLISH_ADDRESS)` 추가
- `source_data/migrations/0003_alter_sourcefileupload_estimated_dataset_and_more.py` — `choices` 갱신에 따른 마이그레이션(DB 스키마 영향 없음)
- `address/tests.py` — `LoadEnglishAddressDataTests`(6개) 신규
- `source_data/tests.py` — `EstimateDatasetTests`에 3개 추가(16→DETAIL_ADDRESS 회귀, 18→ENGLISH_ADDRESS, 'rn_' 파일명 힌트)

### 실제 발견한 버그 — `DETAIL_ADDRESS`가 18컬럼으로 잘못 등록돼 있었음

사용자가 업로드한 zip의 자식 파일 16개(`rn_세종특별자치시.txt` 등, 18컬럼, 파일명에 한글 키워드 없음)가 전부 자동으로 `DETAIL_ADDRESS`(상세주소)로 잘못 분류돼 있었다. 원인: `COLUMN_COUNT_CANDIDATES`가 `DetailAddress`의 예전 §3 추정치(18컬럼)를 그대로 쓰고 있었는데, 실제 확정 컬럼 수는 16(§5, `load_detail_address_data.py` 구현 시점에 실측 확정)이었다 - 즉 이 항목은 처음부터 틀려 있었고(16≠18) 실제 `DetailAddress` 원천으로는 한 번도 올바르게 발동한 적이 없었다. 우연히 컬럼 수가 같은(18) 새 데이터셋이 나타나면서 처음으로 (잘못) 발동해 발견됐다. 16개 업로드 모두 실제 `confirm-dataset` 엔드포인트(POST, raw ORM 아님)로 `ENGLISH_ADDRESS`로 재확정했다.

### 실제 데이터로 검증 (2개 시도, dry-run + 실적재 둘 다)

| 파일 | 원본 행 수 | dedup 후 생성 건수 | 스킵/에러 |
|---|---|---|---|
| `rn_세종특별자치시.txt` | 32,978 | 1,277 (법정동 140 + 도로명 1,137) | 0 / 0 |
| `rn_서울특별시.txt` | 612,822 | 14,413 (법정동 470 + 도로명 13,943) | 0 / 0 |

두 지역 모두 `start_load_run()` 서비스로(CLI 우회 아님) dry-run → 실적재 순서로 실행해 첫 시도에 전량 성공했다 — `LegalRegion`(전국 단위로 이미 로드됨)과 세종/서울의 `RoadName`(전국 단위로 이미 로드됨)이 모두 갖춰져 있어 선행조건 미충족으로 인한 스킵이 하나도 없었다(`AddressJibun`/`Building`/`DetailAddress` 최초 구현 때와 다른 지점 - 이번엔 두 선행조건이 이미 오래전에 해소돼 있었다). 결과 표본 확인: `3611010100`(반곡동) → `Sejong-si / '' / Bangok-dong / ''`, `361101000015`(당진영덕고속도로) → `Dangjin Yeongdeok Expressway`. 최종 dev DB 상태: `LegalRegionEnglishInfo` 610건(세종 140+서울 470), `RoadNameEnglishInfo` 15,080건(세종 1,137+서울 13,943).

실화면(Playwright)으로 `rn_sejong.txt` 업로드 상세 페이지를 확인 — 데이터셋이 "영문도로명주소"로 정상 표시되고, "로더 실행"에 읽음 32978/생성 1277(이 로더만의 read≠created 비대칭이 실제로 그대로 보임)이 정확히 표시됨을 확인했다.

### 테스트

`manage.py test` 281개(272+9: address 6 + source_data 3) 전부 통과. `manage.py check` 이상 없음. `makemigrations --check --dry-run` "No changes detected"(마이그레이션 2개 모두 적용 완료 후 확인).

나머지 14개 시도(서울/세종 제외)의 `rn_*.txt`는 실제 로더 실행까지는 하지 않았다(업로드/검증/데이터셋 확정만 완료) — 원천파일관리 화면에서 나머지도 실행하면 된다.
