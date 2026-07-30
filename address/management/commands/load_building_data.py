"""build_시도.txt(건물DB "건물정보" 탭) → Building 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md §5.6,
doc/data-model/source-schema-reference.md §11, 실제 정부 배포 가이드 PDF
([가이드]건물DB 활용방법.pdf, 붙임1(1/3) "건물정보")로 컬럼 순서를 재확인함
(사용자 제공 화면 캡처가 아니라 zip에 동봉된 공식 문서 원본).

컬럼 매핑(31컬럼, 0-idx):
    0  법정동코드(10)        → LegalRegion 조회 키(FK)
    1  시도명                → (미저장 - legal_region으로 도달 가능)
    2  시군구명              → (미저장)
    3  법정읍면동명          → (미저장)
    4  법정리명              → (미저장)
    5  산여부(0/1)           → Building.is_mountain
    6  지번본번(4)           → Building.jibun_main_no
    7  지번부번(4)           → Building.jibun_sub_no
    8  도로명코드(12)        → RoadSegment 조회 키(FK1)
    9  도로명                → (미저장 - road_segment로 도달 가능)
    10 지하여부(0~3)         → Building.is_underground
    11 건물본번(5)          → Building.building_main_no
    12 건물부번(5)          → Building.building_sub_no
    13 건축물대장건물명(40) → Building.building_register_name
    14 상세건물명(100)      → Building.detail_building_name
    15 건물관리번호(25)     → Building.building_mgmt_no (PK, 자연키)
    16 읍면동일련번호(2)    → RoadSegment 조회 키(FK2)
    17 행정동코드(10)       → Building.administrative_region_code (참고용)
    18 행정동명             → Building.administrative_region_name (참고용)
    19 우편번호(5)          → Building.postal_code
    20 우편일련번호(3)      → Building.postal_serial_no (NULL 가능)
    21 다량배달처명(40)     → Building.mass_delivery_place_name (NULL 가능)
    22 이동사유코드(2)      → Building.change_reason_code (적재 시맨틱스 분기 신호)
    23 고시일자(8)          → Building.notice_date
    24 변동전도로명주소(25) → Building.previous_road_address
    25 시군구용건물명(40)  → Building.sigungu_building_name
    26 공동주택여부(0/1)    → Building.is_apartment_complex
    27 기초구역번호(5)      → Building.basic_area_no
    28 상세주소여부(0/1)    → Building.has_detail_address
    29 비고1(15)            → Building.remark1
    30 비고2(15)            → Building.remark2

적재 시맨틱스(§5.6): 31(신규)/73(건물군내 일부 건물 생성)은 같은 그룹(신규 취급) -
기존 있으면 스킵. 34(변동)는 기존 없으면 스킵. 63(폐지)/72(건물군내 일부 건물 폐지)는
같은 그룹(폐지 취급) - 기존 없으면 스킵, 있으면 나머지 필드 갱신 + is_active=False
soft delete(물리 삭제 안 함 - Region/Road/Address와 동일 원칙, PDF 자체는 "삭제"라고
표현하지만 이 프로젝트의 일관된 정책을 그대로 따른다). "전체분" 실제 파일에서 이
컬럼이 항상 빈 문자열임을 확인했다(변경사유 개념 자체가 없는 스냅샷) - load_address_data
의 CODE_FULL_SNAPSHOT과 동일하게 매 행 경고 없이 조용히 upsert만 한다. legal_region은
법정동코드로 조회하는데, LegalRegion 원천이 아직 없어 지금 실행하면 전량 스킵된다
(로더 결함이 아니라 알려진 선행조건 미충족, §2/§5.5와 동일한 이유).
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import Building, LegalRegion, RoadSegment

from ._etl_common import (
    COMMANDS_LOGGER,
    LoadStats,
    LogCapture,
    finalize_load_run,
    iter_pipe_rows,
    parse_flag,
    parse_yyyymmdd,
)

logger = logging.getLogger(__name__)

BUILDING_EXPECTED_COLUMN_COUNTS = {31}
BLD_LEGAL_REGION_CODE = 0
BLD_IS_MOUNTAIN = 5
BLD_JIBUN_MAIN_NO = 6
BLD_JIBUN_SUB_NO = 7
BLD_ROAD_CODE = 8
BLD_IS_UNDERGROUND = 10
BLD_BUILDING_MAIN_NO = 11
BLD_BUILDING_SUB_NO = 12
BLD_BUILDING_REGISTER_NAME = 13
BLD_DETAIL_BUILDING_NAME = 14
BLD_MGMT_NO = 15
BLD_SEGMENT_NO = 16
BLD_ADMIN_REGION_CODE = 17
BLD_ADMIN_REGION_NAME = 18
BLD_POSTAL_CODE = 19
BLD_POSTAL_SERIAL_NO = 20
BLD_MASS_DELIVERY_PLACE_NAME = 21
BLD_CHANGE_REASON_CODE = 22
BLD_NOTICE_DATE = 23
BLD_PREVIOUS_ROAD_ADDRESS = 24
BLD_SIGUNGU_BUILDING_NAME = 25
BLD_IS_APARTMENT_COMPLEX = 26
BLD_BASIC_AREA_NO = 27
BLD_HAS_DETAIL_ADDRESS = 28
BLD_REMARK1 = 29
BLD_REMARK2 = 30

# PDF 붙임1/4.2.2절 갱신방법 표 그대로: 31·73은 신규 그룹, 63·72는 폐지 그룹.
CODES_NEW = {'31', '73'}
CODE_MODIFIED = '34'
CODES_ABOLISHED = {'63', '72'}
CODE_FULL_SNAPSHOT = ''


class Command(BaseCommand):
    help = (
        'build_시도.txt(건물DB 건물정보)를 Building에 적재한다. 설계 근거: '
        'doc/data-model/etl-architecture-proposal.md §5.6'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='build_시도.txt 파일 경로')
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
        for line_no, fields in iter_pipe_rows(path, BUILDING_EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            batch.append((line_no, fields))
            if len(batch) >= batch_size:
                self._process_batch(batch, dry_run, stats)
                batch = []
        if batch:
            self._process_batch(batch, dry_run, stats)
        label = 'load_building_data' + (' (dry-run)' if dry_run else '')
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
        building_mgmt_no = fields[BLD_MGMT_NO].strip()
        legal_region_code = fields[BLD_LEGAL_REGION_CODE].strip()
        road_code = fields[BLD_ROAD_CODE].strip()
        segment_no = fields[BLD_SEGMENT_NO].strip()
        change_reason_code = fields[BLD_CHANGE_REASON_CODE].strip()

        legal_region = LegalRegion.objects.filter(code=legal_region_code).first()
        if legal_region is None:
            stats.skipped += 1
            logger.warning(
                '건물관리번호=%s: LegalRegion(법정동코드=%s) 없음 - LegalRegion을 먼저 '
                '적재해야 한다. 행 스킵.',
                building_mgmt_no, legal_region_code,
            )
            return

        road_segment = RoadSegment.objects.filter(
            road_name__code=road_code, segment_no=segment_no,
        ).first()
        if road_segment is None:
            stats.skipped += 1
            logger.warning(
                '건물관리번호=%s: RoadSegment(도로명코드=%s, 읍면동일련번호=%s) 없음 - '
                'RoadName/RoadSegment를 먼저 적재해야 한다. 행 스킵.',
                building_mgmt_no, road_code, segment_no,
            )
            return

        postal_serial_no = fields[BLD_POSTAL_SERIAL_NO].strip()
        mass_delivery_place_name = fields[BLD_MASS_DELIVERY_PLACE_NAME].strip()

        defaults = {
            'legal_region': legal_region,
            'road_segment': road_segment,
            'is_underground': int(fields[BLD_IS_UNDERGROUND].strip()),
            'building_main_no': fields[BLD_BUILDING_MAIN_NO].strip(),
            'building_sub_no': fields[BLD_BUILDING_SUB_NO].strip(),
            'is_mountain': parse_flag(fields[BLD_IS_MOUNTAIN]),
            'jibun_main_no': fields[BLD_JIBUN_MAIN_NO].strip(),
            'jibun_sub_no': fields[BLD_JIBUN_SUB_NO].strip(),
            'building_register_name': fields[BLD_BUILDING_REGISTER_NAME].strip(),
            'detail_building_name': fields[BLD_DETAIL_BUILDING_NAME].strip(),
            'sigungu_building_name': fields[BLD_SIGUNGU_BUILDING_NAME].strip(),
            'is_apartment_complex': parse_flag(fields[BLD_IS_APARTMENT_COMPLEX]),
            'administrative_region_code': fields[BLD_ADMIN_REGION_CODE].strip(),
            'administrative_region_name': fields[BLD_ADMIN_REGION_NAME].strip(),
            'postal_code': fields[BLD_POSTAL_CODE].strip(),
            'postal_serial_no': postal_serial_no or None,
            'mass_delivery_place_name': mass_delivery_place_name or None,
            'change_reason_code': change_reason_code,
            'notice_date': parse_yyyymmdd(fields[BLD_NOTICE_DATE]),
            'previous_road_address': fields[BLD_PREVIOUS_ROAD_ADDRESS].strip(),
            'basic_area_no': fields[BLD_BASIC_AREA_NO].strip(),
            'has_detail_address': parse_flag(fields[BLD_HAS_DETAIL_ADDRESS]),
            'remark1': fields[BLD_REMARK1].strip(),
            'remark2': fields[BLD_REMARK2].strip(),
        }

        existing = Building.objects.filter(building_mgmt_no=building_mgmt_no).first()

        if change_reason_code in CODES_NEW:
            if existing is not None:
                stats.skipped += 1
                logger.warning(
                    '건물관리번호=%s: 변경사유코드=%s(신규)이지만 이미 존재 - 덮어쓰지 '
                    '않고 스킵.',
                    building_mgmt_no, change_reason_code,
                )
                return
            Building.objects.create(building_mgmt_no=building_mgmt_no, **defaults)
            stats.created += 1
            return

        if change_reason_code == CODE_MODIFIED:
            if existing is None:
                stats.skipped += 1
                logger.warning(
                    '건물관리번호=%s: 변경사유코드=34(변동)이지만 기존 레코드 없음 - 스킵.',
                    building_mgmt_no,
                )
                return
            for field, value in defaults.items():
                setattr(existing, field, value)
            existing.save()
            stats.updated += 1
            return

        if change_reason_code in CODES_ABOLISHED:
            if existing is None:
                stats.skipped += 1
                logger.warning(
                    '건물관리번호=%s: 변경사유코드=%s(폐지)이지만 기존 레코드 없음 - 스킵.',
                    building_mgmt_no, change_reason_code,
                )
                return
            for field, value in defaults.items():
                setattr(existing, field, value)
            existing.is_active = False
            existing.save()
            stats.updated += 1
            return

        if change_reason_code == CODE_FULL_SNAPSHOT:
            # 전체분 스냅샷 - 매 행 경고를 남기지 않고 조용히 upsert만 한다(load_address_data
            # 의 CODE_FULL_SNAPSHOT과 동일한 이유 - 실측: 로그 3.8MB/28k행).
            _, created = Building.objects.update_or_create(
                building_mgmt_no=building_mgmt_no, defaults=defaults,
            )
            if created:
                stats.created += 1
            else:
                stats.updated += 1
            return

        logger.warning(
            '건물관리번호=%s: 미확인 변경사유코드=%s - upsert로 처리(is_active 변경 없음). '
            '의미 확인 필요.',
            building_mgmt_no, change_reason_code,
        )
        _, created = Building.objects.update_or_create(
            building_mgmt_no=building_mgmt_no, defaults=defaults,
        )
        if created:
            stats.created += 1
        else:
            stats.updated += 1
