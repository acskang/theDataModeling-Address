# ETL 원칙

`business.juso.go.kr` 등에서 확보할 원천 데이터를 DB에 적재하는 ETL 파이프라인이 지켜야 할 원칙을 기록한다. **이 문서는 원칙만 기록하며, 이번 단계에서는 management command 등 실제 코드를 작성하지 않는다.** 구체적 구현은 각 모델(Region은 완료, Road/Address/Building/DetailAddress는 이후)의 적재 스텝에서 진행한다.

## 1. 인코딩 변환 (확정, 원칙 수준)

- 원천 데이터(TXT)는 EUC-KR(CP949 계열) 인코딩으로 제공된다.
- DB에 적재하기 전 **반드시 UTF-8로 변환**해야 한다. Django/PostgreSQL(또는 개발 환경의 DB) 쪽은 UTF-8을 전제로 하므로, EUC-KR 원본을 그대로 적재하면 한글 컬럼이 깨진다.
- 이 변환은 적재 파이프라인(management command)의 **첫 단계**에서 일괄 처리한다.
- 원본 파일은 훼손하지 않는다 — 다음 두 방식 중 하나를 택하되, 구체적 선택은 실제 ETL 구현 스텝에서 파일 크기·운영 방식을 보고 결정한다(**추후검증**):
  - 별도의 UTF-8 변환본 파일을 생성해 원본과 분리 보관
  - 원본을 직접 열되 스트리밍 방식으로 EUC-KR → UTF-8 디코딩/인코딩만 수행하고 디스크에 별도 변환본을 남기지 않음

## 2. 파일 포맷 (확정, 2026-07-28 — 실제 샘플 파일로 확인 완료)

아래는 더 이상 TODO가 아니라 실제로 다운로드한 샘플 파일을 확인해 확정한 사실이다:

- **구분자**: 파이프(`|`)
- **헤더 행**: 없음
- **개행 문자**: CRLF
- **인코딩**: CP949(EUC-KR 계열) — §1의 원칙과 일치, 실제 파일로 교차 확인됨

**컬럼 수 불일치 위험(확정된 관찰 사실)**: "변동분" 배포 파일은 [source-schema-reference.md](source-schema-reference.md)에 기록된 컬럼 수보다 실제로 컬럼이 1개 더 붙어 있는 경우가 관찰되었다(예: 관련지번_변동분.txt — 문서상 11개 컬럼인데 실제 12개 컬럼, 마지막에 이동사유코드 추가). 따라서 파싱 로직은 **스키마 문서의 컬럼 수를 그대로 신뢰하지 말고, 실제 파일의 컬럼 수를 파싱 시점에 검증**해야 한다(불일치 시 실패시키거나 별도 처리) — 이 검증 로직 자체의 구현은 ETL 스텝에서 진행하며, 이번 문서에는 원칙만 기록한다.

**추후검증으로 남은 항목**: 컬럼별 실제 자릿수가 [source-schema-reference.md](source-schema-reference.md)에 기록된 배경 지식과 정확히 일치하는지는 스키마별로 계속 확인이 필요하다(위 컬럼 수 불일치 사례처럼, 자릿수/컬럼 수가 문서와 다를 수 있음을 전제로 접근한다).

## 3. `on_delete`는 DB 제약이 아니라 ORM 레벨 정책이다 (확정, 2026-07-28 — 실제 스키마 확인으로 발견)

Django의 SQLite 백엔드에서 `on_delete`(`CASCADE`/`PROTECT` 등)는 **DB 네이티브 제약이 아니라 Django ORM 레벨에서만 강제된다** — 실제로 `sqlite3 db.sqlite3 ".schema"`로 확인한 DDL에는 `ON DELETE` 절이 전혀 없다(자세한 근거: [erd/03-physical-erd.md](erd/03-physical-erd.md) 머리말). 이는 `pg_dump`가 실제 `ON DELETE` 절을 보여주는 PostgreSQL과 다른 SQLite 고유의 동작이다.

**ETL 단계에서 반드시 유의할 점**: ETL 파이프라인이 raw SQL이나 외부 도구(`sqlite3` CLI, 별도 DB 클라이언트 등)로 데이터를 직접 적재/삭제하면 Django ORM을 거치지 않으므로, `LegalRegion.parent`의 `PROTECT`나 `AddressJibun.address`의 `CASCADE` 같은 보호가 전혀 적용되지 않는다. 예를 들어 raw SQL로 `address_legalregion`의 한 행을 삭제하면, 그 행을 참조하는 `address_addressjibun`/`address_building` 행이 있어도 DB가 이를 막지 않는다(고아 레코드 발생 위험). 따라서 ETL 적재/삭제 로직은 **반드시 Django ORM(모델 `.save()`/`.delete()` 또는 `bulk_create` 등 ORM API)을 거치도록 구현**해야 하며, 이 원칙은 실제 ETL 코드 구현 스텝에서 지켜야 할 제약으로 남겨 둔다.

## 범위 밖 사항

- 변환/적재 로직의 실제 구현(management command, 배치 처리 방식, 에러 핸들링 등)
- 원천 데이터 다운로드 자동화(`business.juso.go.kr`는 로그인 필요 사이트이므로 자동 접근 금지 — 사용자가 직접 다운로드)
- 파일 포맷 세부사항 확정(위 §2, 실제 파일 확보 후)
