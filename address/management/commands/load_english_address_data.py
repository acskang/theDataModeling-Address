"""rn_시도.txt(영문도로명주소DB) → LegalRegionEnglishInfo/RoadNameEnglishInfo 로더.

설계 근거: doc/data-model/english-name-design-proposal.md,
doc/data-model/source-schema-reference.md §15(실제 파일과 컬럼 수·순서 완전 일치 확인됨).

컬럼 매핑(18컬럼, 0-idx, §15):
    0  법정동코드(10)      → LegalRegionEnglishInfo 조회 키(FK)
    1  영문 시도명         → LegalRegionEnglishInfo.english_sido_name
    2  영문 시군구명       → LegalRegionEnglishInfo.english_sigungu_name
    3  영문 법정읍면동명   → LegalRegionEnglishInfo.english_emd_name
    4  영문 법정리명       → LegalRegionEnglishInfo.english_ri_name
    5  산여부              → (미저장 - PK 세분화 컬럼일 뿐, 영문명은 법정동코드에만 종속)
    6  지번본번            → (미저장)
    7  지번부번            → (미저장)
    8  도로명코드(12)      → RoadNameEnglishInfo 조회 키(FK)
    9  영문 도로명         → RoadNameEnglishInfo.english_name
    10 지하여부            → (미저장)
    11 건물본번            → (미저장)
    12 건물부번            → (미저장)
    13 건물관리번호(25)    → (미저장 - 이 원천엔 건물 전용 영문 필드가 없음)
    14 우편번호            → (미저장 - AddressAdditionalInfo/Building에 이미 있음)
    15 이동사유코드        → (미저장 - 전체분에서 항상 빈 문자열)
    16 공동주택여부        → (미저장 - Building/AddressAdditionalInfo에 이미 있음)
    17 대표지번여부        → (미저장 - PK 세분화 컬럼일 뿐)

적재 시맨틱스(english-name-design-proposal.md §1/§3): 원본 행은 지번/건물 단위로
반복되지만(법정동코드당 최대 수만 행) 영문명 자체는 법정동코드/도로명코드에만
종속되는 사실임을 실데이터로 확인했다(같은 코드끼리 영문명이 충돌한 적 없음) -
그래서 원본 행 그대로 upsert하지 않고, 파일 전체를 한 번 스캔해 법정동코드/
도로명코드별로 in-memory dict에 모은 뒤 그 dict 크기만큼만 upsert한다. 그 결과
`read`(원본 스캔 행 수)와 `created`+`updated`+`skipped`+`errors`(dedup된 코드 수
기준)가 다른 로더들과 달리 서로 다른 스케일이 된다 - 로더 결함이 아니라 의도된
동작이다. 변경사유코드 개념이 없어(항상 빈 문자열) 분기 없이 코드 기준 upsert만
한다.
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import LegalRegion, LegalRegionEnglishInfo, RoadName, RoadNameEnglishInfo

from ._etl_common import COMMANDS_LOGGER, LoadStats, LogCapture, finalize_load_run, iter_pipe_rows

logger = logging.getLogger(__name__)

ENGLISH_ADDRESS_EXPECTED_COLUMN_COUNTS = {18}
EA_LEGAL_REGION_CODE = 0
EA_ENGLISH_SIDO_NAME = 1
EA_ENGLISH_SIGUNGU_NAME = 2
EA_ENGLISH_EMD_NAME = 3
EA_ENGLISH_RI_NAME = 4
EA_ROAD_CODE = 8
EA_ENGLISH_ROAD_NAME = 9


class Command(BaseCommand):
    help = (
        'rn_시도.txt(영문도로명주소DB)를 LegalRegionEnglishInfo/RoadNameEnglishInfo에 '
        '적재한다. 설계 근거: doc/data-model/english-name-design-proposal.md'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='rn_시도.txt 파일 경로')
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
        legal_region_names = {}
        road_names = {}

        for line_no, fields in iter_pipe_rows(path, ENGLISH_ADDRESS_EXPECTED_COLUMN_COUNTS):
            stats.read += 1

            legal_region_code = fields[EA_LEGAL_REGION_CODE].strip()
            names = (
                fields[EA_ENGLISH_SIDO_NAME].strip(),
                fields[EA_ENGLISH_SIGUNGU_NAME].strip(),
                fields[EA_ENGLISH_EMD_NAME].strip(),
                fields[EA_ENGLISH_RI_NAME].strip(),
            )
            existing_names = legal_region_names.get(legal_region_code)
            if existing_names is not None and existing_names != names:
                logger.warning(
                    '%s:%d 법정동코드=%s의 영문명이 이전 행과 다름(%s -> %s) - 마지막 값으로 덮어씀.',
                    path, line_no, legal_region_code, existing_names, names,
                )
            legal_region_names[legal_region_code] = names

            road_code = fields[EA_ROAD_CODE].strip()
            english_road_name = fields[EA_ENGLISH_ROAD_NAME].strip()
            existing_road_name = road_names.get(road_code)
            if existing_road_name is not None and existing_road_name != english_road_name:
                logger.warning(
                    '%s:%d 도로명코드=%s의 영문 도로명이 이전 행과 다름(%r -> %r) - 마지막 값으로 덮어씀.',
                    path, line_no, road_code, existing_road_name, english_road_name,
                )
            road_names[road_code] = english_road_name

        legal_region_items = list(legal_region_names.items())
        for i in range(0, len(legal_region_items), batch_size):
            self._process_legal_region_batch(legal_region_items[i:i + batch_size], dry_run, stats)

        road_name_items = list(road_names.items())
        for i in range(0, len(road_name_items), batch_size):
            self._process_road_name_batch(road_name_items[i:i + batch_size], dry_run, stats)

        label = 'load_english_address_data' + (' (dry-run)' if dry_run else '')
        self.stdout.write(self.style.SUCCESS(stats.summary(label)))
        return stats

    def _process_legal_region_batch(self, batch, dry_run, stats):
        with transaction.atomic():
            for code, names in batch:
                try:
                    self._process_legal_region(code, names, stats)
                except Exception as exc:
                    stats.errors += 1
                    self.stderr.write(f'법정동코드={code} 처리 중 에러: {exc}')
            if dry_run:
                transaction.set_rollback(True)

    def _process_legal_region(self, code, names, stats):
        legal_region = LegalRegion.objects.filter(code=code).first()
        if legal_region is None:
            stats.skipped += 1
            logger.warning(
                '법정동코드=%s: 대응하는 LegalRegion 없음 - LegalRegion이 먼저 적재되어 '
                '있어야 한다. 행 스킵.',
                code,
            )
            return

        sido_name, sigungu_name, emd_name, ri_name = names
        existing = LegalRegionEnglishInfo.objects.filter(legal_region=legal_region).first()
        LegalRegionEnglishInfo.objects.update_or_create(
            legal_region=legal_region,
            defaults={
                'english_sido_name': sido_name,
                'english_sigungu_name': sigungu_name,
                'english_emd_name': emd_name,
                'english_ri_name': ri_name,
            },
        )
        if existing is None:
            stats.created += 1
        else:
            stats.updated += 1

    def _process_road_name_batch(self, batch, dry_run, stats):
        with transaction.atomic():
            for code, english_name in batch:
                try:
                    self._process_road_name(code, english_name, stats)
                except Exception as exc:
                    stats.errors += 1
                    self.stderr.write(f'도로명코드={code} 처리 중 에러: {exc}')
            if dry_run:
                transaction.set_rollback(True)

    def _process_road_name(self, code, english_name, stats):
        road_name = RoadName.objects.filter(code=code).first()
        if road_name is None:
            stats.skipped += 1
            logger.warning(
                '도로명코드=%s: 대응하는 RoadName 없음 - RoadName이 먼저 적재되어 있어야 '
                '한다. 행 스킵.',
                code,
            )
            return

        existing = RoadNameEnglishInfo.objects.filter(road_name=road_name).first()
        RoadNameEnglishInfo.objects.update_or_create(
            road_name=road_name, defaults={'english_name': english_name},
        )
        if existing is None:
            stats.created += 1
        else:
            stats.updated += 1
