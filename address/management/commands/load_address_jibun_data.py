"""지번_시도.txt(주소DB) → AddressJibun 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md §5.5,
doc/data-model/source-schema-reference.md §9(실제 파일과 컬럼 수·순서 완전 일치 확인됨).

컬럼 매핑(11컬럼, 0-idx, §9):
    0  관리번호(25)   → Address 조회 키(FK)
    1  일련번호(3)    → AddressJibun.sequence_no
    2  법정동코드(10) → LegalRegion 조회 키(FK)
    3  시도명         → (미저장 - legal_region으로 도달 가능, Region/Road와 동일 원칙)
    4  시군구명       → (미저장)
    5  법정읍면동명   → (미저장)
    6  법정리명       → (미저장)
    7  산여부(0/1)    → AddressJibun.is_mountain
    8  지번본번(4)    → AddressJibun.jibun_main_no
    9  지번부번(4)    → AddressJibun.jibun_sub_no
    10 대표여부(0/1)  → AddressJibun.is_representative

적재 시맨틱스(etl-architecture-proposal.md §5.5): 이 원천엔 변경사유코드가 없다 - Address와
달리 분기 없이 (address, sequence_no) 자연키 기준 upsert만 수행한다(AddressAdditionalInfo와
동일한 부류). legal_region은 법정동코드로 조회하는데, LegalRegion 원천이 아직 확보되지
않아 지금은 모든 행이 스킵된다 - 로더 결함이 아니라 알려진 선행조건 미충족(§2)이다.
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import Address, AddressJibun, LegalRegion

from ._etl_common import (
    COMMANDS_LOGGER,
    LoadStats,
    LogCapture,
    finalize_load_run,
    iter_pipe_rows,
    parse_flag,
)

logger = logging.getLogger(__name__)

JIBUN_EXPECTED_COLUMN_COUNTS = {11}
JB_MANAGEMENT_NO = 0
JB_SEQUENCE_NO = 1
JB_LEGAL_REGION_CODE = 2
JB_IS_MOUNTAIN = 7
JB_JIBUN_MAIN_NO = 8
JB_JIBUN_SUB_NO = 9
JB_IS_REPRESENTATIVE = 10


class Command(BaseCommand):
    help = (
        '지번_시도.txt(주소DB)를 AddressJibun에 적재한다. 설계 근거: '
        'doc/data-model/etl-architecture-proposal.md §5.5'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='지번_시도.txt 파일 경로')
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
        for line_no, fields in iter_pipe_rows(path, JIBUN_EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            batch.append((line_no, fields))
            if len(batch) >= batch_size:
                self._process_batch(batch, dry_run, stats)
                batch = []
        if batch:
            self._process_batch(batch, dry_run, stats)
        label = 'load_address_jibun_data' + (' (dry-run)' if dry_run else '')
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
        management_no = fields[JB_MANAGEMENT_NO].strip()
        sequence_no = fields[JB_SEQUENCE_NO].strip()
        legal_region_code = fields[JB_LEGAL_REGION_CODE].strip()

        address = Address.objects.filter(management_no=management_no).first()
        if address is None:
            stats.skipped += 1
            logger.warning(
                '관리번호=%s: 대응하는 Address 없음 - Address가 먼저 적재되어 있어야 한다. '
                '행 스킵.',
                management_no,
            )
            return

        legal_region = LegalRegion.objects.filter(code=legal_region_code).first()
        if legal_region is None:
            stats.skipped += 1
            logger.warning(
                '관리번호=%s 일련번호=%s: LegalRegion(법정동코드=%s) 없음 - LegalRegion을 '
                '먼저 적재해야 한다. 행 스킵.',
                management_no, sequence_no, legal_region_code,
            )
            return

        defaults = {
            'legal_region': legal_region,
            'is_mountain': parse_flag(fields[JB_IS_MOUNTAIN]),
            'jibun_main_no': fields[JB_JIBUN_MAIN_NO].strip(),
            'jibun_sub_no': fields[JB_JIBUN_SUB_NO].strip(),
            'is_representative': parse_flag(fields[JB_IS_REPRESENTATIVE]),
        }

        existing = AddressJibun.objects.filter(address=address, sequence_no=sequence_no).first()
        AddressJibun.objects.update_or_create(
            address=address, sequence_no=sequence_no, defaults=defaults,
        )
        if existing is None:
            stats.created += 1
        else:
            stats.updated += 1
