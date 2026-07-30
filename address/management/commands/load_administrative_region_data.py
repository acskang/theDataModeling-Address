"""행정동 정보(국가데이터처, CSV) → AdministrativeRegion 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md §5.10,
doc/data-model/source-schema-reference.md §16.

이 원천은 이 프로젝트 최초의 RFC 4180 방식 따옴표 CSV라 iter_csv_rows(csv 모듈
기반)를 쓴다 - iter_pipe_rows/iter_delimited_rows(단순 line.split)로는 값 안의
쉼표/줄바꿈을 올바르게 못 나눈다.

컬럼 매핑(9컬럼, 0-idx, §16):
    0  행정동번호       → (미저장 - 이 파일 자체의 내부 행 식별자)
    1  개정일자         → 최신 스냅샷 선별에만 사용, 필드로 저장 안 함
    2  연결번호         → (미저장)
    3  행정동코드       → AdministrativeRegion.code(자연키)
    4  행정동명         → AdministrativeRegion.name
    5  배경여부         → (미저장 - 신뢰할 수 있는 신호가 아님을 실측으로 확인, §16)
    6  최상위행정동코드 → 시군구 레벨 행의 부모(시도) 조회 키 - 아래 참고
    7  부모행정동코드   → 읍면동 레벨 행의 부모(시군구) 조회 키 - 아래 참고
    8  순번             → (미저장)

**부모 조회 키가 레벨마다 다른 컬럼이라는 걸 실제 dry-run으로 발견했다** - 설계
단계에서는 "부모행정동코드(컬럼7) 하나만 쓰면 된다"고 가정했으나(최상위행정동코드는
부모 체인으로 도달 가능한 중복 정보로 보고 저장 안 하기로 했었음), 실제 파일을
`--dry-run`으로 돌려 보니 시군구 레벨 행 전체(4,032건)가 "부모를 찾을 수 없음"으로
스킵됐다. 원인 확인: 시군구 레벨 행의 "부모행정동코드"는 실제로는 **자기 자신의
코드와 똑같은 값**이 들어 있어(예: 연제구 행정동코드=21130, 부모행정동코드=21130) -
부모가 아니라 자기 자신을 가리키는 것처럼 보이는 원천 데이터 자체의 특이한 규칙이다.
반면 "최상위행정동코드"는 시군구 행에서 실제로 그 시도의 2자리 코드를 정확히
담고 있었다(연제구 → "21"). 읍면동 레벨 행은 반대로 "부모행정동코드"가 올바르게
5자리 시군구 코드를 담고 있다(최상위행정동코드는 여기선 시도 코드를 가리켜 한 단계
더 위로 건너뜀). 그래서 레벨별로 다른 컬럼을 부모 조회 키로 써야 한다 - 시군구는
최상위행정동코드(컬럼6), 읍면동은 부모행정동코드(컬럼7). 최신 스냅샷 전체(시군구
264건, 읍면동 3,556건)로 이 규칙이 예외 없이 성립함을 실측 확인했다(부모를 못 찾는
행 0건). dry-run이 실제로 DB에 아무 것도 안 남기고 이 문제를 미리 잡아낸 사례.

적재 시맨틱스(§5.10): 이 파일은 단일 스냅샷이 아니라 142개 개정일자의 전체 이력을
누적 수록한 것이라, 파일 전체를 스캔해 가장 최근 개정일자를 구한 뒤 그 날짜의
행만(그리고 그중 행정동코드가 비어 있지 않은 행만) 적재 대상으로 삼는다. 레벨은
LegalRegion처럼 자릿수를 계산하지 않고 최신 스냅샷의 실제 코드 길이(2/5/8자리 =
시도/시군구/읍면동)로 직접 판별한다. 변경사유 개념이 없어(신뢰할 수 있는 폐지 신호
없음) 분기 없이 코드 기준 upsert만 하고 is_active는 항상 True로 유지한다 -
LegalRegion과 마찬가지로 자기참조 계층이라 전체를 하나의 트랜잭션으로 묶는다(자식이
dry-run 중에도 방금 만든 부모를 조회로 찾아야 하기 때문).
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import AdministrativeRegion, RegionLevel

from ._etl_common import COMMANDS_LOGGER, LoadStats, LogCapture, finalize_load_run, iter_csv_rows

logger = logging.getLogger(__name__)

ADMINISTRATIVE_REGION_EXPECTED_COLUMN_COUNTS = {9}
AR_REVISION_DATE = 1
AR_CODE = 3
AR_NAME = 4
AR_TOP_LEVEL_PARENT_CODE = 6
AR_PARENT_CODE = 7

LEVEL_BY_CODE_LENGTH = {
    2: RegionLevel.SIDO,
    5: RegionLevel.SIGUNGU,
    8: RegionLevel.EMD,
}
LEVEL_ORDER = [RegionLevel.SIDO, RegionLevel.SIGUNGU, RegionLevel.EMD]

# 레벨별로 실제 부모 코드가 들어있는 컬럼이 다르다(위 모듈 docstring의 dry-run
# 발견 사항 참고) - 시군구는 최상위행정동코드(시도 2자리), 읍면동은 부모행정동코드
# (시군구 5자리)가 진짜 부모를 가리킨다.
PARENT_CODE_COLUMN_BY_LEVEL = {
    RegionLevel.SIGUNGU: AR_TOP_LEVEL_PARENT_CODE,
    RegionLevel.EMD: AR_PARENT_CODE,
}


class Command(BaseCommand):
    help = (
        '행정동 정보(국가데이터처 CSV)를 AdministrativeRegion에 적재한다. 설계 근거: '
        'doc/data-model/etl-architecture-proposal.md §5.10'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='행정동 정보.csv 파일 경로')
        parser.add_argument(
            '--dry-run', action='store_true',
            help='DB에 반영하지 않는다(전체를 하나의 트랜잭션으로 묶어 끝에서 롤백)',
        )
        parser.add_argument(
            '--load-run-id', type=int, default=None,
            help='지정하면 완료/실패 시 source_data.SourceFileLoadRun(해당 pk)을 결과로 갱신한다.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        load_run_id = options['load_run_id']
        file_path = options['file']

        if load_run_id is not None:
            with LogCapture(COMMANDS_LOGGER) as capture:
                try:
                    stats = self._load(file_path, dry_run)
                except Exception:
                    finalize_load_run(load_run_id, False, LoadStats(), capture.excerpt(), capture.full_text)
                    raise
                finalize_load_run(load_run_id, True, stats, capture.excerpt(), capture.full_text)
            return

        self._load(file_path, dry_run)

    def _load(self, path, dry_run):
        stats = LoadStats()

        latest_date = None
        for _, fields in iter_csv_rows(path, ADMINISTRATIVE_REGION_EXPECTED_COLUMN_COUNTS):
            date = fields[AR_REVISION_DATE].strip()
            if latest_date is None or date > latest_date:
                latest_date = date

        rows_by_level = {level: [] for level in LEVEL_ORDER}
        for line_no, fields in iter_csv_rows(path, ADMINISTRATIVE_REGION_EXPECTED_COLUMN_COUNTS):
            stats.read += 1
            if fields[AR_REVISION_DATE].strip() != latest_date:
                continue
            code = fields[AR_CODE].strip()
            if not code:
                continue
            level = LEVEL_BY_CODE_LENGTH.get(len(code))
            if level is None:
                stats.skipped += 1
                logger.warning(
                    '%s:%d 행정동코드=%s: 알 수 없는 코드 길이(%d) - 행 스킵.',
                    path, line_no, code, len(code),
                )
                continue
            parent_column = PARENT_CODE_COLUMN_BY_LEVEL.get(level)
            parent_code = fields[parent_column].strip() if parent_column is not None else ''
            rows_by_level[level].append((line_no, code, parent_code or None, fields))

        with transaction.atomic():
            for level in LEVEL_ORDER:
                for line_no, code, parent_code, fields in rows_by_level[level]:
                    try:
                        self._process_row(code, level, parent_code, fields, stats)
                    except Exception as exc:
                        stats.errors += 1
                        self.stderr.write(f'{line_no}행 처리 중 에러: {exc}')
            if dry_run:
                transaction.set_rollback(True)

        label = 'load_administrative_region_data' + (' (dry-run)' if dry_run else '')
        self.stdout.write(self.style.SUCCESS(stats.summary(label)))
        return stats

    def _process_row(self, code, level, parent_code, fields, stats):
        name = fields[AR_NAME].strip()

        parent = None
        if parent_code is not None:
            parent = AdministrativeRegion.objects.filter(code=parent_code).first()
            if parent is None:
                stats.skipped += 1
                logger.warning(
                    '행정동코드=%s: 부모(코드=%s)를 찾을 수 없음 - 행 스킵.',
                    code, parent_code,
                )
                return

        _, created = AdministrativeRegion.objects.update_or_create(
            code=code, defaults={'name': name, 'level': level, 'parent': parent, 'is_active': True},
        )
        if created:
            stats.created += 1
        else:
            stats.updated += 1
