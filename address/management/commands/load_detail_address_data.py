"""adrdc_시도.txt(상세주소DB "전체분보기") → DetailAddress 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md §5.8,
doc/data-model/source-schema-reference.md §5(2026-07-30 사용자 제공 실제 화면 캡처로
확정된 16컬럼 스키마, 실제 파일과 컬럼 수·순서 완전 일치 확인됨).

컬럼 매핑(16컬럼, 0-idx, §5):
    0  시군구코드(5)       → DetailAddress.sigungu_code
    1  동일련번호          → DetailAddress.dong_seq_no
    2  층일련번호          → DetailAddress.floor_seq_no
    3  호일련번호          → DetailAddress.ho_seq_no
    4  호접미사일련번호    → DetailAddress.ho_suffix_seq_no
    5  동명칭              → DetailAddress.dong_name
    6  층명칭              → DetailAddress.floor_name
    7  호명칭              → DetailAddress.ho_name
    8  호접미사명칭        → DetailAddress.ho_suffix_name
    9  지하구분(0/1)       → DetailAddress.is_underground_detail
    10 건물관리번호(25)    → Building 조회 키(하드 FK, building_mgmt_no unique=True)
    11 법정동코드(10)      → (미저장 - "연계Key1", building FK로 이미 도달 가능)
    12 도로명코드(12)      → (미저장 - "연계Key2")
    13 지하여부(1)         → (미저장 - "연계Key3")
    14 건물본번(5)         → (미저장 - "연계Key4")
    15 건물부번(5)         → (미저장 - "연계Key5")

적재 시맨틱스(etl-architecture-proposal.md §5.8): §3(상세주소 표시, 18컬럼)의
17번(도로명주소관리번호)/18번(이동사유코드)이 이 16컬럼 스키마엔 컬럼 자체가 없다 -
값이 비어 있는 게 아니라 원천에 그 개념이 없으므로 DetailAddress.road_address_mgmt_no/
change_reason_code는 건드리지 않고 모델 기본값(빈 문자열)으로 남긴다. 이동사유코드가
없으므로 분기 없이 자연키(sigungu_code, dong_seq_no, floor_seq_no, ho_seq_no,
ho_suffix_seq_no) 기준 upsert만 수행한다(AddressAdditionalInfo/LegalRegion과 동일한
부류). building은 소프트 링크가 아니라 building_mgmt_no로 직접 조회하는 하드 FK -
Building이 아직 로드되지 않은 지역이면 모든 행이 스킵된다(로더 결함 아님, 알려진
선행조건 미충족, §5.6/§5.5와 동일한 패턴).
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import Building, DetailAddress

from ._etl_common import (
    COMMANDS_LOGGER,
    LoadStats,
    LogCapture,
    finalize_load_run,
    iter_pipe_rows,
)

logger = logging.getLogger(__name__)

DETAIL_ADDRESS_EXPECTED_COLUMN_COUNTS = {16}
DA_SIGUNGU_CODE = 0
DA_DONG_SEQ_NO = 1
DA_FLOOR_SEQ_NO = 2
DA_HO_SEQ_NO = 3
DA_HO_SUFFIX_SEQ_NO = 4
DA_DONG_NAME = 5
DA_FLOOR_NAME = 6
DA_HO_NAME = 7
DA_HO_SUFFIX_NAME = 8
DA_IS_UNDERGROUND_DETAIL = 9
DA_BUILDING_MGMT_NO = 10


class Command(BaseCommand):
    help = (
        'adrdc_시도.txt(상세주소DB 전체분보기)를 DetailAddress에 적재한다. 설계 근거: '
        'doc/data-model/etl-architecture-proposal.md §5.8'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='adrdc_시도.txt 파일 경로')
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
        for line_no, fields in iter_pipe_rows(path, DETAIL_ADDRESS_EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            batch.append((line_no, fields))
            if len(batch) >= batch_size:
                self._process_batch(batch, dry_run, stats)
                batch = []
        if batch:
            self._process_batch(batch, dry_run, stats)
        label = 'load_detail_address_data' + (' (dry-run)' if dry_run else '')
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
        sigungu_code = fields[DA_SIGUNGU_CODE].strip()
        dong_seq_no = int(fields[DA_DONG_SEQ_NO].strip())
        floor_seq_no = int(fields[DA_FLOOR_SEQ_NO].strip())
        ho_seq_no = int(fields[DA_HO_SEQ_NO].strip())
        ho_suffix_seq_no = int(fields[DA_HO_SUFFIX_SEQ_NO].strip())
        building_mgmt_no = fields[DA_BUILDING_MGMT_NO].strip()

        building = Building.objects.filter(building_mgmt_no=building_mgmt_no).first()
        if building is None:
            stats.skipped += 1
            logger.warning(
                '시군구코드=%s 동일련번호=%s: 건물관리번호=%s에 대응하는 Building 없음 - '
                'Building이 먼저 적재되어 있어야 한다. 행 스킵.',
                sigungu_code, dong_seq_no, building_mgmt_no,
            )
            return

        defaults = {
            'dong_name': fields[DA_DONG_NAME].strip(),
            'floor_name': fields[DA_FLOOR_NAME].strip(),
            'ho_name': fields[DA_HO_NAME].strip(),
            'ho_suffix_name': fields[DA_HO_SUFFIX_NAME].strip(),
            'is_underground_detail': int(fields[DA_IS_UNDERGROUND_DETAIL].strip()),
            'building': building,
        }

        existing = DetailAddress.objects.filter(
            sigungu_code=sigungu_code, dong_seq_no=dong_seq_no,
            floor_seq_no=floor_seq_no, ho_seq_no=ho_seq_no,
            ho_suffix_seq_no=ho_suffix_seq_no,
        ).first()
        DetailAddress.objects.update_or_create(
            sigungu_code=sigungu_code, dong_seq_no=dong_seq_no,
            floor_seq_no=floor_seq_no, ho_seq_no=ho_seq_no,
            ho_suffix_seq_no=ho_suffix_seq_no, defaults=defaults,
        )
        if existing is None:
            stats.created += 1
        else:
            stats.updated += 1
