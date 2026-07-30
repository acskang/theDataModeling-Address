"""주소_변동분.txt → Address, 부가정보_변동분.txt → AddressAdditionalInfo 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md §5.1/§5.2,
doc/data-model/source-schema-reference.md §8/§10(둘 다 실제 파일과 컬럼 수·순서 완전 일치 확인됨).

Address 컬럼 매핑(11컬럼, 0-idx, §8):
    0  관리번호(25)         → Address.management_no (PK, 자연키)
    1  도로명코드(12)       → RoadSegment 조회 키(FK1)
    2  읍면동일련번호(2)    → RoadSegment 조회 키(FK2) → Address.road_segment
    3  지하여부(0~3)        → Address.is_underground
    4  건물본번(5)          → Address.building_main_no
    5  건물부번(5)          → Address.building_sub_no
    6  기초구역번호(5)      → Address.basic_area_no
    7  변경사유코드(2)      → Address.change_reason_code (적재 시맨틱스 분기 신호)
    8  고시일자(8, YYYYMMDD, NULL 가능) → Address.notice_date
    9  변경전도로명주소(25, NULL 가능)  → Address.previous_road_address
    10 상세주소부여여부(0/1) → Address.has_detail_address

AddressAdditionalInfo 컬럼 매핑(9컬럼, 0-idx, §10):
    0 관리번호            → Address 조회 키(1:1 FK)
    1 행정동코드(10)      → administrative_region_code
    2 행정동명(20)        → administrative_region_name
    3 우편번호(5)         → postal_code
    4 우편번호일련번호(3, NULL 가능) → postal_serial_no
    5 다량배달처명(40, NULL 가능)   → mass_delivery_place_name
    6 건축물대장건물명(40) → building_register_name
    7 시군구건물명(40)     → sigungu_building_name
    8 공동주택여부(0/1)    → is_apartment_complex

적재 시맨틱스(etl-architecture-proposal.md §5.1): Address는 change_reason_code로 분기한다
— 31(신규)은 기존 행이 있으면 스킵, 34(수정)/63(폐지)은 기존 행이 없으면 스킵, 63은
추가로 is_active=False soft delete, 51/70/71/79(의미 미확인)는 upsert(is_active 불변).
AddressAdditionalInfo는 자체 변경사유코드가 없어(§5.2) 단순 upsert만 한다.
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import Address, RoadSegment

from ._etl_common import (
    ADDITIONAL_INFO_EXPECTED_COLUMN_COUNTS,
    COMMANDS_LOGGER,
    LoadStats,
    LogCapture,
    finalize_load_run,
    iter_pipe_rows,
    parse_flag,
    parse_yyyymmdd,
    process_additional_info_row,
)

logger = logging.getLogger(__name__)

ADDRESS_EXPECTED_COLUMN_COUNTS = {11}
ADDR_MANAGEMENT_NO = 0
ADDR_ROAD_CODE = 1
ADDR_SEGMENT_NO = 2
ADDR_IS_UNDERGROUND = 3
ADDR_BUILDING_MAIN_NO = 4
ADDR_BUILDING_SUB_NO = 5
ADDR_BASIC_AREA_NO = 6
ADDR_CHANGE_REASON_CODE = 7
ADDR_NOTICE_DATE = 8
ADDR_PREVIOUS_ROAD_ADDRESS = 9
ADDR_HAS_DETAIL_ADDRESS = 10

# 31/34/63은 행안부 안내 문구 기준 INSERT/UPDATE/DELETE. 그 외(51/70/71/79 등)는
# 실제 데이터에서 관찰되었으나 의미 미확인 - upsert로 폴백한다(§5.1 참고).
CODE_NEW = '31'
CODE_MODIFIED = '34'
CODE_ABOLISHED = '63'

# "전체분"(전체 스냅샷) 파일은 변경사유코드 컬럼 자체가 항상 빈 값이다 - 실제
# 202606_주소DB_전체분.zip의 주소_시도.txt로 확인(2026-07-29). 스냅샷이라
# "무엇이 바뀌었는지"라는 개념 자체가 없기 때문이며(etl-architecture-proposal.md
# §3에 이미 문서화된 예상 동작), 51/70/71/79처럼 의미를 모르는 이상값이 아니다.
# 이걸 "미확인 코드"로 취급해 매 행 경고 로그를 남기면(원래 동작) 파일당 실제로
# 수백만 자 분량의 로그가 쌓인다(실측: 27,919행 파일 하나에서 로그 3.8MB) - 아래
# 별도 분기로 조용히 upsert만 하고 경고를 남기지 않는다.
CODE_FULL_SNAPSHOT = ''


class Command(BaseCommand):
    help = (
        '주소_변동분.txt → Address, 부가정보_변동분.txt → AddressAdditionalInfo를 '
        '적재한다. 설계 근거: doc/data-model/etl-architecture-proposal.md'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='주소_변동분.txt 파일 경로')
        parser.add_argument(
            '--additional-info-file', default=None,
            help='부가정보_변동분.txt 파일 경로(생략 가능 - 생략 시 Address만 적재)',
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
                '기존 로직/시맨틱스는 건드리지 않고 완료 후 DB 기록만 추가한다. '
                '--additional-info-file도 함께 주어지면 두 결과(Address+'
                'AddressAdditionalInfo)를 합산해 하나의 실행 이력으로 기록한다.'
            ),
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        batch_size = options['batch_size']
        load_run_id = options['load_run_id']

        if load_run_id is not None:
            with LogCapture(COMMANDS_LOGGER) as capture:
                try:
                    combined = self._run(dry_run, batch_size, options['file'], options['additional_info_file'])
                except Exception:
                    finalize_load_run(load_run_id, False, LoadStats(), capture.excerpt(), capture.full_text)
                    raise
                finalize_load_run(load_run_id, True, combined, capture.excerpt(), capture.full_text)
            return

        self._run(dry_run, batch_size, options['file'], options['additional_info_file'])

    def _run(self, dry_run, batch_size, file_path, additional_info_file):
        addr_stats = self._load_address(file_path, dry_run, batch_size)
        addr_label = 'load_address_data(Address)' + (' (dry-run)' if dry_run else '')
        self.stdout.write(self.style.SUCCESS(addr_stats.summary(addr_label)))

        combined = addr_stats
        if additional_info_file:
            info_stats = self._load_additional_info(additional_info_file, dry_run, batch_size)
            info_label = (
                'load_address_data(AddressAdditionalInfo)' + (' (dry-run)' if dry_run else '')
            )
            self.stdout.write(self.style.SUCCESS(info_stats.summary(info_label)))
            combined = LoadStats()
            combined.read = addr_stats.read + info_stats.read
            combined.created = addr_stats.created + info_stats.created
            combined.updated = addr_stats.updated + info_stats.updated
            combined.skipped = addr_stats.skipped + info_stats.skipped
            combined.errors = addr_stats.errors + info_stats.errors
        return combined

    # -- Address -----------------------------------------------------------

    def _load_address(self, path, dry_run, batch_size):
        stats = LoadStats()
        batch = []
        for line_no, fields in iter_pipe_rows(path, ADDRESS_EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            batch.append((line_no, fields))
            if len(batch) >= batch_size:
                self._process_address_batch(batch, dry_run, stats)
                batch = []
        if batch:
            self._process_address_batch(batch, dry_run, stats)
        return stats

    def _process_address_batch(self, batch, dry_run, stats):
        with transaction.atomic():
            for line_no, fields in batch:
                try:
                    self._process_address_row(fields, stats)
                except Exception as exc:
                    stats.errors += 1
                    self.stderr.write(f'{line_no}행 처리 중 에러: {exc}')
            if dry_run:
                transaction.set_rollback(True)

    def _process_address_row(self, fields, stats):
        management_no = fields[ADDR_MANAGEMENT_NO].strip()
        road_code = fields[ADDR_ROAD_CODE].strip()
        segment_no = fields[ADDR_SEGMENT_NO].strip()
        change_reason_code = fields[ADDR_CHANGE_REASON_CODE].strip()

        road_segment = RoadSegment.objects.filter(
            road_name__code=road_code, segment_no=segment_no,
        ).first()
        if road_segment is None:
            stats.skipped += 1
            logger.warning(
                '관리번호=%s: RoadSegment(도로명코드=%s, 읍면동일련번호=%s) 없음 - '
                'RoadName/RoadSegment를 먼저 적재해야 한다. 행 스킵.',
                management_no, road_code, segment_no,
            )
            return

        defaults = {
            'road_segment': road_segment,
            'is_underground': int(fields[ADDR_IS_UNDERGROUND].strip()),
            'building_main_no': fields[ADDR_BUILDING_MAIN_NO].strip(),
            'building_sub_no': fields[ADDR_BUILDING_SUB_NO].strip(),
            'basic_area_no': fields[ADDR_BASIC_AREA_NO].strip(),
            'change_reason_code': change_reason_code,
            'notice_date': parse_yyyymmdd(fields[ADDR_NOTICE_DATE]),
            'previous_road_address': fields[ADDR_PREVIOUS_ROAD_ADDRESS].strip(),
            'has_detail_address': parse_flag(fields[ADDR_HAS_DETAIL_ADDRESS]),
        }

        existing = Address.objects.filter(management_no=management_no).first()

        if change_reason_code == CODE_NEW:
            if existing is not None:
                stats.skipped += 1
                logger.warning(
                    '관리번호=%s: 변경사유코드=31(신규)이지만 이미 존재 - 덮어쓰지 않고 스킵.',
                    management_no,
                )
                return
            Address.objects.create(management_no=management_no, **defaults)
            stats.created += 1
            return

        if change_reason_code == CODE_MODIFIED:
            if existing is None:
                stats.skipped += 1
                logger.warning(
                    '관리번호=%s: 변경사유코드=34(수정)이지만 기존 레코드 없음 - 스킵 '
                    '(전체분 미적재 상태에서는 정상적으로 발생 가능).',
                    management_no,
                )
                return
            for field, value in defaults.items():
                setattr(existing, field, value)
            existing.save()
            stats.updated += 1
            return

        if change_reason_code == CODE_ABOLISHED:
            if existing is None:
                stats.skipped += 1
                logger.warning(
                    '관리번호=%s: 변경사유코드=63(폐지)이지만 기존 레코드 없음 - 스킵.',
                    management_no,
                )
                return
            for field, value in defaults.items():
                setattr(existing, field, value)
            existing.is_active = False
            existing.save()
            stats.updated += 1
            return

        if change_reason_code == CODE_FULL_SNAPSHOT:
            # 전체분 스냅샷 - 매 행 경고를 남기지 않고 조용히 upsert만 한다(위 상수 설명 참고).
            _, created = Address.objects.update_or_create(
                management_no=management_no, defaults=defaults,
            )
            if created:
                stats.created += 1
            else:
                stats.updated += 1
            return

        logger.warning(
            '관리번호=%s: 미확인 변경사유코드=%s - upsert로 처리(is_active 변경 없음). '
            '의미 확인 필요.',
            management_no, change_reason_code,
        )
        _, created = Address.objects.update_or_create(
            management_no=management_no, defaults=defaults,
        )
        if created:
            stats.created += 1
        else:
            stats.updated += 1

    # -- AddressAdditionalInfo ----------------------------------------------

    def _load_additional_info(self, path, dry_run, batch_size):
        stats = LoadStats()
        batch = []
        for line_no, fields in iter_pipe_rows(path, ADDITIONAL_INFO_EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            batch.append((line_no, fields))
            if len(batch) >= batch_size:
                self._process_additional_info_batch(batch, dry_run, stats)
                batch = []
        if batch:
            self._process_additional_info_batch(batch, dry_run, stats)
        return stats

    def _process_additional_info_batch(self, batch, dry_run, stats):
        with transaction.atomic():
            for line_no, fields in batch:
                try:
                    process_additional_info_row(fields, stats)
                except Exception as exc:
                    stats.errors += 1
                    self.stderr.write(f'{line_no}행 처리 중 에러: {exc}')
            if dry_run:
                transaction.set_rollback(True)
