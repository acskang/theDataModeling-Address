"""개선_도로명코드_변경분.txt(주소DB 변동분) → RoadName/RoadSegment 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md, doc/data-model/etl-source-mapping.md §2.

실제 컬럼 매핑(17컬럼, 0-idx) — source-schema-reference.md §1의 21컬럼 문서화 스키마와
컬럼 수·순서가 다르다는 것을 실제 파일로 확인하고 확정한 매핑이다:

    0  도로명코드(12)                → RoadName.code
    1  도로명                        → RoadName.name
    2  영문도로명                    → (미저장, 영문 컬럼은 이 프로젝트 범위 밖)
    3  읍면동일련번호(2)             → RoadSegment.segment_no
    4  시도명                        → RoadName.sido_name
    5  영문시도명                    → (미저장)
    6  시군구명                      → RoadName.sigungu_name
    7  영문시군구명                  → (미저장)
    8  읍면동명                      → RoadSegment.emd_name
    9  영문읍면동명                  → (미저장)
    10 읍면동구분(0/1/2)             → RoadSegment.emd_division
    11 읍면동코드(3)                 → RoadSegment.emd_code
    12 사용여부 후보(0/1 단일문자)   → TODO, 미저장(추정 단계, 확정 아님)
    13 변경이력사유 후보            → TODO, 미저장(추정 단계, 확정 아님)
    14 변경이력정보("신규" 또는 14자리 포인터) → RoadSegment.change_history_info(이번 스텝 확정)
    15 효력발생일 후보(항상 빈값)   → TODO, 미저장
    16 말소일자 후보(항상 빈값)     → TODO, 미저장

    (대응 컬럼 없음) → RoadSegment.road_range_start/road_range_end — 17컬럼 어디에도
    없어 매핑하지 않는다. blank로 저장된다. 전체분 파일 확보 시 재검토 필요(TODO).

적재 시맨틱스(doc/data-model/etl-architecture-proposal.md §5.3): 이 원천에는 Address의
변경사유코드(31/34/63)에 대응하는 확정된 액션 코드 컬럼이 없다(12번 컬럼은 이분법 상태
플래그 후보일 뿐 3종 액션 코드가 아니다) — 따라서 INSERT/UPDATE/DELETE 분기를 시도하지
않고 자연키(`RoadName.code`, `(RoadName, segment_no)`) 기준 upsert만 수행한다. 이 폴백
때문에 폐지된 도로명/구간은 이번 로더로 감지되지 않는다(알려진 한계, TODO).
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import RoadName, RoadSegment

from ._etl_common import COMMANDS_LOGGER, LoadStats, LogCapture, finalize_load_run, iter_pipe_rows

logger = logging.getLogger(__name__)

EXPECTED_COLUMN_COUNTS = {17}

COL_ROAD_CODE = 0
COL_ROAD_NAME = 1
COL_SEGMENT_NO = 3
COL_SIDO_NAME = 4
COL_SIGUNGU_NAME = 6
COL_EMD_NAME = 8
COL_EMD_DIVISION = 10
COL_EMD_CODE = 11
COL_CHANGE_HISTORY_INFO = 14


class Command(BaseCommand):
    help = (
        '개선_도로명코드_변경분.txt(주소DB 변동분)를 읽어 RoadName/RoadSegment를 '
        'upsert 적재한다. 설계 근거: doc/data-model/etl-architecture-proposal.md'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--file', required=True, help='개선_도로명코드_변경분.txt 파일 경로',
        )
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
            help=(
                '지정하면 완료/실패 시 source_data.SourceFileLoadRun(해당 pk)을 결과로 '
                '갱신한다 - source_data 앱의 백그라운드 실행 트리거가 붙이는 인자. '
                '기존 로직/시맨틱스는 건드리지 않고 완료 후 DB 기록만 추가한다.'
            ),
        )

    def handle(self, *args, **options):
        path = options['file']
        dry_run = options['dry_run']
        batch_size = options['batch_size']
        load_run_id = options['load_run_id']

        if load_run_id is not None:
            with LogCapture(COMMANDS_LOGGER) as capture:
                try:
                    stats = self._run(path, dry_run, batch_size)
                except Exception:
                    finalize_load_run(load_run_id, False, LoadStats(), capture.excerpt(), capture.full_text)
                    raise
                finalize_load_run(load_run_id, True, stats, capture.excerpt(), capture.full_text)
            return

        self._run(path, dry_run, batch_size)

    def _run(self, path, dry_run, batch_size):
        self.stdout.write(
            'road_range_start/road_range_end(도로구간 시작/끝 기초번호)는 이번 확보된 '
            '변동분 파일(17컬럼)에서 대응 컬럼을 찾지 못해 매핑하지 않는다 - blank로 '
            '저장된다. 전체분 파일 확보 시 재검토 필요(TODO).'
        )

        stats = LoadStats()
        batch = []
        for line_no, fields in iter_pipe_rows(path, EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            batch.append((line_no, fields))
            if len(batch) >= batch_size:
                self._process_batch(batch, dry_run, stats)
                batch = []
        if batch:
            self._process_batch(batch, dry_run, stats)

        label = 'load_road_data' + (' (dry-run)' if dry_run else '')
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
        road_code = fields[COL_ROAD_CODE].strip()
        segment_no = fields[COL_SEGMENT_NO].strip()
        emd_division_raw = fields[COL_EMD_DIVISION].strip()

        if not road_code or not segment_no or not emd_division_raw:
            stats.skipped += 1
            logger.warning(
                '필수 컬럼 누락(도로명코드/읍면동일련번호/읍면동구분) - 행 스킵: %r', fields,
            )
            return

        road, road_created = RoadName.objects.update_or_create(
            code=road_code,
            defaults={
                'name': fields[COL_ROAD_NAME].strip(),
                'sido_name': fields[COL_SIDO_NAME].strip(),
                'sigungu_name': fields[COL_SIGUNGU_NAME].strip(),
            },
        )
        _, segment_created = RoadSegment.objects.update_or_create(
            road_name=road,
            segment_no=segment_no,
            defaults={
                'emd_division': int(emd_division_raw),
                'emd_code': fields[COL_EMD_CODE].strip(),
                'emd_name': fields[COL_EMD_NAME].strip(),
                'change_history_info': fields[COL_CHANGE_HISTORY_INFO].strip(),
            },
        )

        if road_created or segment_created:
            stats.created += 1
        else:
            stats.updated += 1
