# theDataModeling-Address 전체 DB 3단계 ERD

`address` 앱에 실제 구현된 전체 데이터 모델(법정동/행정동, 도로명, 주소, 건물, 상세주소 — 법정동/도로명의 영문명 포함, 전체 12개 테이블)을 개념/논리/물리 3단계로 정리한 통합 ERD 문서다. 1~3번(2026-07-28 작성)은 2026-07-30에 영문명 테이블 2개(`LegalRegionEnglishInfo`/`RoadNameEnglishInfo`)를 반영해 갱신했다 — 4~10번(사전류)과 항상 같은 12개 테이블 기준으로 맞춰져 있다.

이 통합 ERD는 `doc/data-model/*-design-proposal*.md`(모델별 설계안, 왜 이렇게 설계했는지의 근거)를 **대체하지 않는다** — 개별 설계안은 각 모델을 만들 때의 판단 과정(비교·추천·승인)을 담고, 이 통합 ERD는 지금까지 구현된 전체 모델을 한 번에 조망하기 위한 것이다. 두 문서군은 서로를 마크다운 링크로 참조한다.

작성 방법은 `/home/cskang/ganzsJava/theAddress` 프로젝트(별도 Java 프로젝트)의 ERD 작성 관례를 그대로 따랐다 — 그 관례를 분석해 정리해 둔 문서가 [../../design/erd-and-manual-viewer-reference.md](../../design/erd-and-manual-viewer-reference.md)다.

1. [개념적 ERD](01-conceptual-erd.md) — 비개발자용. 업무 개념과 관계만.
2. [논리적 ERD](02-logical-erd.md) — 설계 검토용. 전체 속성/추상 타입/카디널리티/UK.
3. [물리적 ERD](03-physical-erd.md) — DBA/구현용. 실제 테이블·컬럼·제약·인덱스 그대로, 소프트 링크 전체 목록 포함.
4. [엔티티 매핑표](04-entity-mapping-table.md) — 전체 테이블을 "구분(모듈) / 논리 모델(한글+영문명) / 물리 모델(영문 테이블명)" 한 줄씩으로 요약.
5. [속성(컬럼) 매핑표](05-column-mapping-table.md) — 4번의 12개 테이블 각각의 전체 컬럼을 "속성(PK/FK/UK 등) / 한글+영문명 / 영문 컬럼명"으로 상세 나열. 라이브 코드(`verbose_name`/`constraints`)에서 직접 추출.
6. [용어사전](06-term-dictionary.md) — 5번의 모든 컬럼에서 나온 업무 한글 용어 76개를 중복 없이 "용어명(한글) / 용어명(영문) / 설명"으로 정의. 테이블마다 다르게 쓰인 동의어("발견된 용어 불일치")도 기록.
7. [단어사전](07-word-dictionary.md) — 6번의 용어를 구성하는 최소 단위 64개 단어를 "한글 / 영문 / 품사"로 정의.
8. [약어사전](08-abbreviation-dictionary.md) — 7번의 고유 영문 단어 63개(64개 중 DATE 중복 제외) 각각에 이 프로젝트가 쓸 표준 약어를 "원단어 / 약어"로 정의. 실제 컬럼명과 다른 부분("발견된 약어 불일치")도 기록.
9. [네이밍 스탠다드](09-naming-standards.md) — 6·7·8번이 실제 물리 컬럼명으로 이어지는 절차(Logical Name → Word Split → Dictionary → Abbreviation → Rule)를 실제 예시 3개로 복원. ERwin 참고 관례와 다른 점(소문자, Prefix 추가, FK 예외 경로)도 정리.
10. [도메인사전](10-domain-dictionary.md) — 12개 테이블 전체 컬럼을 (타입/길이/NULL) 조합 26개 도메인으로 표준화. **SQLite 기준 문서라는 점과 DBMS를 바꾸면 값이 달라진다는 점을 실측(길이 미강제 등)으로 명시**.

**권장 읽는 순서**: 전체 구조를 빠르게 파악하려면 1 → 2 → 3 순으로. 특정 필드의 실제 타입/제약을 확인하려면 3을 바로 참고. 어떤 판단으로 이렇게 설계했는지가 궁금하면 각 문서의 "설계 근거" 링크를 따라 개별 설계안 문서로 이동.

## 개별 설계안 문서와의 관계

| 모듈 | 이 ERD의 모듈 | 개별 설계안 |
|---|---|---|
| 행정구역 | 모듈 A | [region-design-proposal.md](../region-design-proposal.md) |
| 도로명 | 모듈 B | [road-design-proposal.md](../road-design-proposal.md) |
| 주소 | 모듈 C | [address-design-proposal-v2.md](../address-design-proposal-v2.md)(v1은 폐기됨) |
| 건물 | 모듈 D | [building-design-proposal.md](../building-design-proposal.md) |
| 상세주소 | 모듈 E | [detail-address-design-proposal.md](../detail-address-design-proposal.md) |
| 법정동/도로명 영문명 | 모듈 A/B에 병합 | [english-name-design-proposal.md](../english-name-design-proposal.md) |

원천 스키마 자체는 [../source-schema-reference.md](../source-schema-reference.md), ETL 원칙은 [../etl-principles.md](../etl-principles.md) 참고.
