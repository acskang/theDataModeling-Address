"""법정동-행정동 연계정보(국가데이터처, CSV) → RegionMapping 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md §5.11,
doc/data-model/source-schema-reference.md §17.

`load_administrative_region_data.py`와 같은 배포처·형식(쉼표 CSV, 여러 개정일자
누적)이라 `iter_csv_rows`를 그대로 재사용한다.

컬럼 매핑(9컬럼, 0-idx, §17):
    0  시도명           → (미저장 - LegalRegion/AdministrativeRegion으로 도달 가능)
    1  시군구명         → (미저장)
    2  행정동명         → (미저장 - AdministrativeRegion.name과 중복)
    3  법정동명         → (미저장 - LegalRegion.name과 중복)
    4  행정구역코드     → AdministrativeRegion 조회 키
    5  행정동코드       → (미저장 - AdministrativeRegion.code와 자릿수 체계가 다른
                           별개 코드, 이 프로젝트 어떤 테이블과도 안 맞음, 용도 불명)
    6  법정동코드       → LegalRegion 조회 키
    7  개정일자         → 최신 스냅샷 선별에만 사용, 필드로 저장 안 함
    8  연결번호         → (미저장)

**실측으로 "행정동코드(5번)"가 아니라 "행정구역코드(4번)"를 써야 함을 로더 작성
전에 미리 확인했다** - source-schema-reference.md §17에서 두 컬럼 다 우리
AdministrativeRegion과 대조해 봤고, 행정구역코드만 실제로 일치했다(행정동코드는
10자리라 AdministrativeRegion.code의 2/5/8자리 체계와 자릿수 자체가 다름). §5.10의
부모 코드 컬럼 혼동과 같은 종류의 함정이라 이번엔 로더를 쓰기 전에 대조부터 했다.

적재 시맨틱스: 이 파일도 여러 개정일자(49개)를 누적 수록하므로 최신 날짜만 선별.
법정동↔행정동 자연키(legal_region, administrative_region) 조합으로 upsert하고
(모델에 이미 있는 UniqueConstraint), 변경사유 개념이 없어 무분기, is_active는
항상 True로 유지한다(load_administrative_region_data.py와 동일한 이유 - §16/§17
둘 다 신뢰할 수 있는 폐지 신호가 없음). 자기참조 계층이 아니므로(법정동/행정동은
이미 둘 다 별도 로더로 적재돼 있어야 하는 선행조건일 뿐, RegionMapping 자신은
계층을 갖지 않음) LegalRegion/AdministrativeRegion처럼 전체를 한 트랜잭션으로
묶을 필요가 없다 - 다른 일반 로더들과 같은 배치 커밋 방식을 쓴다.
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import AdministrativeRegion, LegalRegion, RegionMapping

from ._etl_common import COMMANDS_LOGGER, LoadStats, LogCapture, finalize_load_run, iter_csv_rows

logger = logging.getLogger(__name__)

REGION_MAPPING_EXPECTED_COLUMN_COUNTS = {9}
RM_ADMINISTRATIVE_AREA_CODE = 4
RM_LEGAL_REGION_CODE = 6
RM_REVISION_DATE = 7


class Command(BaseCommand):
    help = (
        '법정동-행정동 연계정보(국가데이터처 CSV)를 RegionMapping에 적재한다. 설계 근거: '
        'doc/data-model/etl-architecture-proposal.md §5.11'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='법정동-행정동 연계정보.csv 파일 경로')
        parser.add_argument(
            '--dry-run', action='store_true',
            help='DB에 반영하지 않는다(배치 끝에서 트랜잭션을 롤백) - 파싱/제약조건 검증만 수행',
        )
        parser.add_argument(
            '--batch-size', type=int, default=1000,
            help='트랜잭션 배치 크기(기본 1000)',
        )
        parser.add_argument(
            '--load-run-id', type=int, default=None,
            help='지정하면 완료/실패 시 source_data.SourceFileLoadRun(해당 pk)을 결과로 갱신한다.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        batch_size = options['batch_size']
        load_run_id = options['load_run_id']
        file_path = options['file']

        if load_run_id is not None:
            with LogCapture(COMMANDS_LOGGER) as capture:
                try:
                    stats = self._load(file_path, dry_run, batch_size)
                except Exception:
                    finalize_load_run(load_run_id, False, LoadStats(), capture.excerpt(), capture.full_text)
                    raise
                finalize_load_run(load_run_id, True, stats, capture.excerpt(), capture.full_text)
            return

        self._load(file_path, dry_run, batch_size)

    def _load(self, path, dry_run, batch_size):
        stats = LoadStats()

        latest_date = None
        for _, fields in iter_csv_rows(path, REGION_MAPPING_EXPECTED_COLUMN_COUNTS):
            date = fields[RM_REVISION_DATE].strip()
            if latest_date is None or date > latest_date:
                latest_date = date

        batch = []
        for line_no, fields in iter_csv_rows(path, REGION_MAPPING_EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            if fields[RM_REVISION_DATE].strip() != latest_date:
                continue
            batch.append((line_no, fields))
            if len(batch) >= batch_size:
                self._process_batch(batch, dry_run, stats)
                batch = []
        if batch:
            self._process_batch(batch, dry_run, stats)

        label = 'load_region_mapping_data' + (' (dry-run)' if dry_run else '')
        self.stdout.write(self.style.SUCCESS(stats.summary(label)))
        return stats

    def _process_batch(self, batch, dry_run, stats):
        with transaction.atomic():
            for line_no, fields in batch:
                try:
                    self._process_row(fields, stats)
                except Exception as exc:
                    stats.errors += 1
                    self.stderr.write(f'{line_no}행 처리 중 에러: {exc}')
            if dry_run:
                transaction.set_rollback(True)

    def _process_row(self, fields, stats):
        admin_area_code = fields[RM_ADMINISTRATIVE_AREA_CODE].strip()
        legal_region_code = fields[RM_LEGAL_REGION_CODE].strip()

        legal_region = LegalRegion.objects.filter(code=legal_region_code).first()
        if legal_region is None:
            stats.skipped += 1
            logger.warning(
                '법정동코드=%s: 대응하는 LegalRegion 없음 - 행 스킵.', legal_region_code,
            )
            return

        administrative_region = AdministrativeRegion.objects.filter(code=admin_area_code).first()
        if administrative_region is None:
            stats.skipped += 1
            logger.warning(
                '행정구역코드=%s: 대응하는 AdministrativeRegion 없음 - 행 스킵.', admin_area_code,
            )
            return

        _, created = RegionMapping.objects.update_or_create(
            legal_region=legal_region, administrative_region=administrative_region,
            defaults={'is_active': True},
        )
        if created:
            stats.created += 1
        else:
            stats.updated += 1
