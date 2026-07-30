"""Address 앱 ETL 로더 공통 헬퍼. Django management command가 아니다(선행 언더스코어).

설계 근거: doc/data-model/etl-architecture-proposal.md, doc/data-model/etl-principles.md,
doc/design/source-file-management-design-proposal.md(LogCapture, --load-run-id 연동).
"""

import csv
import datetime
import io
import logging

from address.models import Address, AddressAdditionalInfo

logger = logging.getLogger(__name__)

# LogCapture가 실제로 구독해야 할 로거 - 각 로더 커맨드 자신의 __name__ 로거뿐 아니라
# 이 파일(_etl_common)이 내는 경고(컬럼 수 불일치, 부가정보 매칭 실패 등)까지 함께
# 잡기 위해 두 로거의 공통 부모(address.management.commands)를 구독한다. 자식 로거는
# propagate=True(기본값)라 자신에게 남긴 경고도 이 부모까지 그대로 올라온다
# (2026-07-30 - 지금까지 각 로더가 LogCapture(자기 자신의 logger)만 써서 이 파일의
# 경고가 log_excerpt/log_file 어디에도 안 남던 버그 수정, etl-architecture-proposal.md
# 관련 없음, source-file-management-design-proposal.md 후속 수정 참고).
COMMANDS_LOGGER = logging.getLogger('address.management.commands')

# 부가정보_시도.txt(주소DB, §10, 9컬럼) 컬럼 위치 - load_address_data.py의 Address
# companion 경로와 신규 load_address_additional_info_data.py 단독 경로 둘 다에서
# 쓴다(2026-07-29 리팩터 - 두 번째 호출부가 생겨 공통 헬퍼로 옮김. 로직 자체는
# 변경 없음).
ADDITIONAL_INFO_EXPECTED_COLUMN_COUNTS = {9}
AI_MANAGEMENT_NO = 0
AI_ADMIN_REGION_CODE = 1
AI_ADMIN_REGION_NAME = 2
AI_POSTAL_CODE = 3
AI_POSTAL_SERIAL_NO = 4
AI_MASS_DELIVERY_PLACE_NAME = 5
AI_BUILDING_REGISTER_NAME = 6
AI_SIGUNGU_BUILDING_NAME = 7
AI_IS_APARTMENT_COMPLEX = 8


def process_additional_info_row(fields, stats):
    """부가정보 한 행을 처리한다(§10 - 자체 변경사유코드 없음, 순수 upsert).
    대응하는 Address가 없으면(먼저 적재되어 있어야 함) 스킵."""
    management_no = fields[AI_MANAGEMENT_NO].strip()
    address = Address.objects.filter(management_no=management_no).first()
    if address is None:
        stats.skipped += 1
        logger.warning(
            '관리번호=%s: 대응하는 Address 없음 - AddressAdditionalInfo는 Address가 '
            '먼저 적재되어 있어야 한다. 행 스킵.',
            management_no,
        )
        return

    postal_serial_no = fields[AI_POSTAL_SERIAL_NO].strip()
    mass_delivery_place_name = fields[AI_MASS_DELIVERY_PLACE_NAME].strip()

    defaults = {
        'administrative_region_code': fields[AI_ADMIN_REGION_CODE].strip(),
        'administrative_region_name': fields[AI_ADMIN_REGION_NAME].strip(),
        'postal_code': fields[AI_POSTAL_CODE].strip(),
        'postal_serial_no': postal_serial_no or None,
        'mass_delivery_place_name': mass_delivery_place_name or None,
        'building_register_name': fields[AI_BUILDING_REGISTER_NAME].strip(),
        'sigungu_building_name': fields[AI_SIGUNGU_BUILDING_NAME].strip(),
        'is_apartment_complex': parse_flag(fields[AI_IS_APARTMENT_COMPLEX]),
    }

    existing = AddressAdditionalInfo.objects.filter(address=address).first()
    AddressAdditionalInfo.objects.update_or_create(address=address, defaults=defaults)
    if existing is None:
        stats.created += 1
    else:
        stats.updated += 1


class LogCapture:
    """--load-run-id가 주어졌을 때 명령 실행 중 발생한 경고/에러 로그를 메모리에
    모아 SourceFileLoadRun.log_excerpt/log_file에 기록하기 위한 헬퍼. 전체 로그를
    DB TextField에 그대로 담지 않는 이유는 source_data 설계안(SourceFileLoadRun
    §1.6)에 근거가 있다 - 실제로 30만 행 dry-run에서 경고가 30만 줄 나온 적이 있다."""

    def __init__(self, logger_obj):
        self._logger = logger_obj
        self._stream = io.StringIO()
        self._handler = logging.StreamHandler(self._stream)
        self._handler.setLevel(logging.WARNING)

    def __enter__(self):
        self._logger.addHandler(self._handler)
        return self

    def __exit__(self, exc_type, exc, tb):
        self._logger.removeHandler(self._handler)

    @property
    def full_text(self):
        return self._stream.getvalue()

    def excerpt(self, head=100, tail=100):
        lines = self.full_text.splitlines()
        if len(lines) <= head + tail:
            return '\n'.join(lines)
        return '\n'.join(lines[:head] + ['... (중략) ...'] + lines[-tail:])


class LoadStats:
    """적재 실행 1회에 대한 읽음/생성/갱신/스킵/에러 건수 집계."""

    def __init__(self):
        self.read = 0
        self.created = 0
        self.updated = 0
        self.skipped = 0
        self.errors = 0

    def summary(self, label):
        return (
            f'[{label}] 읽은 행={self.read} 생성={self.created} 갱신={self.updated} '
            f'스킵={self.skipped} 에러={self.errors}'
        )


def iter_delimited_rows(path, expected_column_counts, delimiter='|', skip_header=False):
    """CP949로 스트리밍 디코딩하며 구분 원본 파일을 한 줄씩 읽는다 - 구분자와 헤더
    유무를 인자로 받는 일반화 버전(2026-07-30, LegalRegion 원천이 이 프로젝트 최초로
    "파이프+헤더없음" 전제를 깨서 추가 - etl-architecture-proposal.md §5.7).

    expected_column_counts에 없는 컬럼 수의 행은 화이트리스트 방식(etl-architecture-
    proposal.md §1)에 따라 해당 라인만 스킵하고 라인 번호 포함 경고 로그를 남긴다 —
    파일 전체를 에러로 중단시키지 않는다. CRLF는 기본 텍스트 모드(universal newline)로
    이미 정규화되므로 별도 처리가 필요 없다(etl-principles.md §2).
    """
    with open(path, encoding='cp949') as f:
        if skip_header:
            next(f, None)
        for line_no, raw_line in enumerate(f, start=1):
            line = raw_line.rstrip('\n')
            if not line:
                continue
            fields = line.split(delimiter)
            if len(fields) not in expected_column_counts:
                logger.warning(
                    '%s:%d 컬럼 수 불일치(예상 %s, 실제 %d) - 라인 스킵',
                    path, line_no, sorted(expected_column_counts), len(fields),
                )
                continue
            yield line_no, fields


def iter_pipe_rows(path, expected_column_counts):
    """CP949로 스트리밍 디코딩하며 파이프(|) 구분 원본 파일을 한 줄씩 읽는다(헤더
    없음 전제) - iter_delimited_rows(delimiter='|', skip_header=False)의 얇은
    래퍼. 기존 4개 로더(load_road_data 등)는 전부 이 함수를 그대로 쓰므로 동작이
    바뀌지 않는다."""
    yield from iter_delimited_rows(path, expected_column_counts, delimiter='|', skip_header=False)


def iter_csv_rows(path, expected_column_counts, encoding='cp949', skip_header=True):
    """RFC 4180 방식 따옴표 필드(값 안의 쉼표/줄바꿈을 큰따옴표로 감쌈)를 실제로
    쓰는 CSV 원천을 위한 파서(2026-07-30, 행정동 정보 - etl-architecture-
    proposal.md §5.10) - `csv` 표준 모듈을 그대로 쓴다. `iter_delimited_rows`(단순
    `line.split(구분자)`, 한 줄=한 레코드 전제)로는 따옴표 안의 쉼표/줄바꿈이 있는
    행을 절대 올바르게 못 나눈다 - 실측으로 확인된 이 원천의 실제 특성이라 별도
    함수로 둔다(기존 파이프/탭 전용 함수는 건드리지 않음).

    `newline=''`으로 열어야 `csv` 모듈이 따옴표 안의 줄바꿈을 스스로 처리한다
    (Python `csv` 모듈 공식 권장 사항) - CRLF를 텍스트 모드가 미리 정규화해버리면
    `csv.reader`가 따옴표 안 줄바꿈 위치를 잘못 판단할 수 있기 때문.
    """
    with open(path, encoding=encoding, newline='') as f:
        reader = csv.reader(f)
        if skip_header:
            next(reader, None)
        for line_no, fields in enumerate(reader, start=1):
            if not fields:
                continue
            if len(fields) not in expected_column_counts:
                logger.warning(
                    '%s:%d 컬럼 수 불일치(예상 %s, 실제 %d) - 라인 스킵',
                    path, line_no, sorted(expected_column_counts), len(fields),
                )
                continue
            yield line_no, fields


def parse_yyyymmdd(value):
    """YYYYMMDD(8자리) 문자열을 date로 변환한다. 빈 값이면 None."""
    value = value.strip()
    if not value:
        return None
    return datetime.datetime.strptime(value, '%Y%m%d').date()


def parse_flag(value):
    """'0'/'1' 형태의 단일 문자 플래그를 bool로 변환한다."""
    return value.strip() == '1'


def finalize_load_run(load_run_id, success, stats, log_excerpt, log_full_text):
    """--load-run-id로 지정된 source_data.SourceFileLoadRun을 실행 결과로 갱신한다.
    address 앱이 source_data 앱의 모델을 참조하는 유일한 지점이라, 함수 안에서만
    import한다(모듈 최상단에서 import하지 않음) - --load-run-id를 아무도 넘기지
    않으면 이 함수 자체가 호출되지 않으므로, source_data가 설치돼 있지 않아도
    load_road_data/load_address_data는 독립적으로 그대로 동작한다."""
    from django.core.files.base import ContentFile
    from django.utils import timezone

    from source_data.models import RunStatus, SourceFileLoadRun, UploadStatus

    run = SourceFileLoadRun.objects.select_related('upload').get(pk=load_run_id)
    run.status = RunStatus.SUCCESS if success else RunStatus.FAILED
    run.read_count = stats.read
    run.created_count = stats.created
    run.updated_count = stats.updated
    run.skipped_count = stats.skipped
    run.error_count = stats.errors
    run.log_excerpt = log_excerpt
    if log_full_text:
        run.log_file.save(f'run-{run.pk}.log', ContentFile(log_full_text), save=False)
    run.finished_at = timezone.now()
    run.save()

    if not run.is_dry_run:
        run.upload.status = UploadStatus.LOADED if success else UploadStatus.LOAD_FAILED
        run.upload.save(update_fields=['status'])
