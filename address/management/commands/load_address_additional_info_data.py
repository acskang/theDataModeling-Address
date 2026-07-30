"""부가정보_시도.txt(주소DB) → AddressAdditionalInfo 단독 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md §5.2,
doc/data-model/source-schema-reference.md §10.

`load_address_data --additional-info-file`는 항상 Address 파일과 짝을 지어야만 실행
가능해서(--file이 필수라 Address 포맷을 전제), "부가정보 파일만 단독으로 있는"
source_data 업로드 건은 로더를 실행할 방법이 없었다(source_data/models.py
LOADER_COMMAND_MAP 주석의 기존 TODO). 이 명령은 그 TODO를 해소한다 - 행 단위 처리
로직은 load_address_data.py의 AddressAdditionalInfo 경로와 완전히 동일한 공유 함수
(_etl_common.process_additional_info_row)를 그대로 재사용한다(중복 구현 아님).
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from ._etl_common import (
    ADDITIONAL_INFO_EXPECTED_COLUMN_COUNTS,
    COMMANDS_LOGGER,
    LoadStats,
    LogCapture,
    finalize_load_run,
    iter_pipe_rows,
    process_additional_info_row,
)

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        '부가정보_시도.txt(주소DB)를 단독으로 AddressAdditionalInfo에 적재한다(Address '
        '파일 없이). 설계 근거: doc/data-model/etl-architecture-proposal.md §5.2'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='부가정보_시도.txt 파일 경로')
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
        batch = []
        for line_no, fields in iter_pipe_rows(path, ADDITIONAL_INFO_EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            batch.append((line_no, fields))
            if len(batch) >= batch_size:
                self._process_batch(batch, dry_run, stats)
                batch = []
        if batch:
            self._process_batch(batch, dry_run, stats)
        label = 'load_address_additional_info_data' + (' (dry-run)' if dry_run else '')
        self.stdout.write(self.style.SUCCESS(stats.summary(label)))
        return stats

    def _process_batch(self, batch, dry_run, stats):
        with transaction.atomic():
            for line_no, fields in batch:
                try:
                    process_additional_info_row(fields, stats)
                except Exception as exc:
                    stats.errors += 1
                    self.stderr.write(f'{line_no}행 처리 중 에러: {exc}')
            if dry_run:
                transaction.set_rollback(True)
