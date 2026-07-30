# Address 도메인 ERD 초안

`address` 앱(Django app)이 다룰 주소 도메인의 엔티티와 관계를 정리한 초안이다. 이 문서는 **엔티티와 관계 수준**까지만 다루며, 컬럼(속성) 설계는 각 엔티티를 실제로 구현하는 다음 단계들에서 진행한다.

## ERD

```mermaid
erDiagram
    Region ||--o{ Road : "has"
    Road ||--o{ Address : "has"
    Address ||--o{ Building : "has"
    Building ||--o{ BuildingUnit : "has"
    BuildingUnit ||--o{ DetailAddress : "has"
```

BuildingUnit—DetailAddress는 1:1일 수도, 1:N일 수도 있다(예: 한 호실에 상세주소가 하나뿐일 수도, 여러 개일 수도 있음). 정확한 카디널리티는 DetailAddress의 속성을 설계할 때 확정한다.

## 엔티티 설명

- **Region (행정구역: 법정동/행정동)** — 도로명·지번 주소 체계의 상위 기준이 되는 행정구역 단위. 법정동과 행정동이 분리되는 한국 주소 체계 특성상, 다른 모든 주소 엔티티가 소속될 상위 컨텍스트로 필요하다.
- **Road (도로명)** — 도로명주소 체계의 핵심 축. 하나의 Region 안에 여러 도로가 존재하고, 각 Address는 특정 도로에 속하므로 Region과 Address를 잇는 중간 계층으로 필요하다.
- **Address (지번주소/도로명주소)** — 지번주소와 도로명주소를 함께 표현하는, 이 도메인의 핵심 엔티티. 이후 Building 이하 모든 엔티티가 이 Address를 기준으로 연결된다.
- **Building (건물)** — 하나의 Address 위에 존재하는 물리적 건물. 건축물대장 등 건물 단위 데이터와 연결되는 지점이며, 단독주택처럼 건물이 곧 최종 단위인 경우와 공동주택처럼 세부 단위(동/호)가 더 필요한 경우를 모두 수용하기 위해 Address와 분리했다.
- **BuildingUnit (동/호)** — 공동주택 등에서 건물 내부의 동/층/호 단위. 경매·부동산 분석 등 실제 업무에서 다뤄야 할 최소 단위가 건물 전체가 아니라 특정 동/호인 경우가 많아 별도 엔티티로 분리했다.
- **DetailAddress (상세주소)** — 도로명주소법상 상세주소(동/층/호 표기, 참고항목 등) 및 우편번호 등 최종 표기 단위. 사용자에게 보여줄 완결된 주소 문자열을 구성하는 최하위 엔티티다.

## 범위 및 향후 연결 계획

이 Address Master는 향후 Property 등 부동산 도메인과 FK로 연결될 예정이며, 이번 프로젝트 범위에는 포함하지 않는다. Real Estate/Auction 도메인과의 연결 구조는 `doc/biz-concept-gpt.md`에 정리된 전체 서비스 구상을 참고하되, 별도 단계에서 설계한다.
