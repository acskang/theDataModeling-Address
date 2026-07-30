"""대시보드 집계 로직. 설계 근거: doc/design/dashboard-design-proposal.md §1~§4.

address.services(format_address_display)와 같은 패턴 - 여러 모델을 가로지르는
조합 로직은 뷰가 아니라 함수로 둔다. dashboard는 자체 모델이 없고 address/
source_data 양쪽을 읽기 전용으로 내려다보기만 한다(설계안 §0).
"""

from dataclasses import dataclass
from datetime import datetime

from django.db.models import Count, Max, Q

from address.models import (
    Address,
    AddressAdditionalInfo,
    AddressJibun,
    AdministrativeRegion,
    Building,
    DetailAddress,
    LegalRegion,
    RegionMapping,
    RoadName,
    RoadSegment,
)
from source_data.models import RunStatus, SourceDataset, SourceFileLoadRun

# 상태 분류 - 설계안 §1.2 표에서 출발했으나 2026-07-30 재감사로 갱신됨(아래 MODEL_ROWS
# 주석 참고). 새 DB 필드가 아니라 코드 상수로만 존재한다 - 즉 실행 시점 실제 로더 연결
# 여부/행 수와 무관하게 이 파일을 직접 고쳐야만 바뀐다(자동 갱신 아님, 재감사 필요).
SOURCE_STATUS_LABELS = {
    'operational': '정상 운영',
    'no_dataset_mapping': '데이터셋 매핑 없음',
}

# (계열, 모델, 표시 라벨, is_active 존재 여부, 대응 SourceDataset 목록, 상태 키)
# - 대응 SourceDataset이 여러 개인 모델(AddressJibun)은 그중 가장 늦은 시각을 취한다.
# - 대응 SourceDataset이 없는 모델(AdministrativeRegion/RegionMapping)은 빈 목록.
#
# 2026-07-30 재감사: Step 10(2026-07-29) 작성 당시엔 LegalRegion/Building/AddressJibun/
# AddressAdditionalInfo가 각각 원천 미확보/원천 미확보/LegalRegion 의존성 미해소/UI
# 실행 차단 상태였다 - 이후 세션들에서 4개 전부 실제로 해소됐는데도(로더 연결 +
# 세종 실데이터 적재 완료) 이 표는 그 시점 이후 한 번도 갱신되지 않고 있었다
# (DetailAddress 로더를 새로 붙이며 그 행만 고치다가 발견 - etl-architecture-
# proposal.md §5.8 "구현 완료" 참고). 4개 행 전부 실제 DB 상태(row count/loader
# wiring)를 직접 조회해 확인한 뒤 'operational'로 갱신했다. 그 결과 'source_unconfirmed'/
# 'loader_missing_dependency'/'loader_exists_ui_blocked' 세 키를 참조하는 행이 하나도
# 남지 않아 - RunStatus.PENDING을 제거했던 것과 같은 원칙("아무도 대입하지 않는
# 값은 남기지 않는다")으로 SOURCE_STATUS_LABELS에서도 함께 삭제했다.
MODEL_ROWS = [
    ('Region', LegalRegion, '법정동(LegalRegion)', True, [SourceDataset.LEGAL_REGION], 'operational'),
    (
        'Region', AdministrativeRegion, '행정동(AdministrativeRegion)', True,
        [SourceDataset.ADMINISTRATIVE_REGION], 'operational',
    ),
    (
        'Region', RegionMapping, '법정동-행정동 매핑(RegionMapping)', True,
        [SourceDataset.REGION_MAPPING], 'operational',
    ),
    ('Road', RoadName, '도로명(RoadName)', True, [SourceDataset.ROAD_NAME], 'operational'),
    ('Road', RoadSegment, '도로명 구간(RoadSegment)', False, [SourceDataset.ROAD_NAME], 'operational'),
    ('Address', Address, '도로명주소(Address)', True, [SourceDataset.ADDRESS], 'operational'),
    (
        'Address', AddressJibun, '지번(AddressJibun)', False,
        [SourceDataset.ADDRESS_JIBUN_REPRESENTATIVE, SourceDataset.ADDRESS_JIBUN_RELATED],
        'operational',
    ),
    (
        'Address', AddressAdditionalInfo, '부가정보(AddressAdditionalInfo)', False,
        [SourceDataset.ADDRESS_ADDITIONAL_INFO], 'operational',
    ),
    ('Building', Building, '건물(Building)', True, [SourceDataset.BUILDING], 'operational'),
    ('DetailAddress', DetailAddress, '상세주소(DetailAddress)', False, [SourceDataset.DETAIL_ADDRESS], 'operational'),
]


@dataclass(frozen=True)
class ModelSummaryRow:
    family: str
    model_label: str
    total_count: int
    active_count: int | None
    inactive_count: int | None
    latest_loaded_at: datetime | None
    source_status: str


def _latest_loaded_at_by_dataset():
    """데이터셋별 가장 최근 '성공한 실적재(dry-run 아님)' 시각을 한 쿼리로 모은다
    (설계안 §2.2 - 모델 개수만큼 쿼리를 반복하지 않는다)."""
    rows = (
        SourceFileLoadRun.objects
        .filter(status=RunStatus.SUCCESS, is_dry_run=False)
        .values('upload__source_dataset')
        .annotate(latest=Max('finished_at'))
    )
    return {row['upload__source_dataset']: row['latest'] for row in rows}


def get_model_summary() -> list[ModelSummaryRow]:
    latest_by_dataset = _latest_loaded_at_by_dataset()
    summary = []

    for family, model, label, has_active, datasets, status_key in MODEL_ROWS:
        if has_active:
            agg = model.objects.aggregate(
                total=Count('id'), active=Count('id', filter=Q(is_active=True)),
            )
            total = agg['total']
            active = agg['active']
            inactive = total - active
        else:
            total = model.objects.count()
            active = None
            inactive = None

        latest = None
        for dataset in datasets:
            candidate = latest_by_dataset.get(dataset)
            if candidate is not None and (latest is None or candidate > latest):
                latest = candidate

        summary.append(ModelSummaryRow(
            family=family,
            model_label=label,
            total_count=total,
            active_count=active,
            inactive_count=inactive,
            latest_loaded_at=latest,
            source_status=SOURCE_STATUS_LABELS[status_key],
        ))

    return summary


def is_any_run_active() -> bool:
    """진행 중인 실행(dry-run 포함)이 하나라도 있는지 - 대시보드 전체 폴링
    여부를 결정하는 유일한 판단 기준이다(설계안 §3)."""
    return SourceFileLoadRun.objects.filter(status=RunStatus.RUNNING).exists()
