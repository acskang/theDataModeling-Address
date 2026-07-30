"""법정동코드 전체자료(행정표준코드관리시스템, code.go.kr) → LegalRegion 로더.

설계 근거: doc/data-model/etl-architecture-proposal.md §5.7,
doc/data-model/source-schema-reference.md §14.

이 원천은 이 프로젝트 최초로 "파이프 구분자 + 헤더 없음" 전제가 깨진 파일이다 -
탭 구분자 + 헤더 1줄(법정동코드/법정동명/폐지여부). 컬럼 매핑(3컬럼, 0-idx):
    0  법정동코드(10)  → LegalRegion.code (자연키)
    1  법정동명        → 계층 전체를 공백으로 이어붙인 문자열 - 이 행 자체의
                         이름은 마지막 공백 뒤 토큰(rsplit(' ', 1)[-1])
    2  폐지여부        → "존재"/"폐지" → LegalRegion.is_active

레벨/부모는 컬럼이 아니라 10자리 코드 자릿수(2+3+3+2 = 시도+시군구+읍면동+리)로
직접 판별한다 - 법정동명의 공백 개수로는 판별할 수 없다(용인시 처인구처럼 "시
안에 일반구가 있는" 지역은 같은 공백 개수가 서로 다른 레벨을 가리킬 수 있음을
실측으로 확인했다, §5.7 참고).

적재 시맨틱스: 변경사유 개념 자체가 없는 원천이라(폐지여부는 이분값일 뿐) 분기
없이 code 기준 upsert만 한다. 자기참조 계층이라 SIDO→SIGUNGU→EMD→RI 순서로
처리해야 자식이 부모를 조회로 찾을 수 있다 - 파일 자체가 코드 오름차순 정렬돼
있음을 확인했지만(§5.7) 그 정렬에 의존하지 않고 레벨별로 명시적으로 나눠 처리한다.
다른 로더와 달리 배치 단위 커밋을 쓰지 않고 전체를 하나의 트랜잭션으로 묶는다 -
dry-run에서 배치마다 롤백하면 자식 레벨이 방금 만든(아직 커밋 전) 부모를 못
찾는 문제가 생기기 때문(§5.7).
"""

import logging

from django.core.management.base import BaseCommand
from django.db import transaction

from address.models import LegalRegion, RegionLevel

from ._etl_common import (
    COMMANDS_LOGGER,
    LoadStats,
    LogCapture,
    finalize_load_run,
    iter_delimited_rows,
)

logger = logging.getLogger(__name__)

LEGAL_REGION_EXPECTED_COLUMN_COUNTS = {3}
LR_CODE = 0
LR_NAME = 1
LR_STATUS = 2

STATUS_ACTIVE = '존재'

# 레벨 순서대로 처리해야 자식이 부모를 조회로 찾을 수 있다.
LEVEL_ORDER = [RegionLevel.SIDO, RegionLevel.SIGUNGU, RegionLevel.EMD, RegionLevel.RI]


def _derive_level_and_parent_code(code):
    """10자리 법정동코드(2+3+3+2 = 시도+시군구+읍면동+리)의 자릿수로 레벨과 부모
    코드를 판별한다. 부모 코드는 자기보다 한 단계 상위의 자릿수 그룹을 '0'으로
    채워서 만든다. SIDO는 부모가 없다(None)."""
    if code[8:10] != '00':
        return RegionLevel.RI, code[:8] + '00'
    if code[5:8] != '000':
        return RegionLevel.EMD, code[:5] + '00000'
    if code[2:5] != '000':
        return RegionLevel.SIGUNGU, code[:2] + '00000000'
    return RegionLevel.SIDO, None


class Command(BaseCommand):
    help = (
        '법정동코드 전체자료(code.go.kr)를 LegalRegion에 적재한다. 설계 근거: '
        'doc/data-model/etl-architecture-proposal.md §5.7'
    )

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='법정동코드 전체자료.txt 파일 경로')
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
        all_rows = []
        for line_no, fields in iter_delimited_rows(
            path, LEGAL_REGION_EXPECTED_COLUMN_COUNTS, delimiter='\t', skip_header=True,
        ):
            stats.read += 1
            all_rows.append((line_no, fields[LR_CODE].strip(), fields))

        # 세종특별자치시 실측 사례: 코드가 "3611000000"(시군구 자릿수가 非0)인데도
        # 이 프로젝트가 그 행 자체의 최상위 행이다 - 시도 전용 코드("3600000000")가
        # 파일 어디에도 없다(세종은 원래부터 시/군/구 계층 없이 단일 계층으로
        # 설계된 특별자치시라 그런 "빈 시도 셸" 코드가 애초에 발급되지 않은 것으로
        # 보인다). 자릿수만으로 SIGUNGU로 판별하면 존재하지 않는 부모를 찾다가
        # 전량 스킵된다(실측: 159행) - 그래서 예상 부모 코드가 파일 전체에 아예
        # 없으면 이 행을 SIDO로 승격한다. §5.7 갱신.
        all_codes = {code for _, code, _ in all_rows}

        rows_by_level = {level: [] for level in LEVEL_ORDER}
        for line_no, code, fields in all_rows:
            level, parent_code = _derive_level_and_parent_code(code)
            if level == RegionLevel.SIGUNGU and parent_code not in all_codes:
                level, parent_code = RegionLevel.SIDO, None
            rows_by_level[level].append((line_no, code, parent_code, fields))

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

        label = 'load_legal_region_data' + (' (dry-run)' if dry_run else '')
        self.stdout.write(self.style.SUCCESS(stats.summary(label)))
        return stats

    def _process_row(self, code, level, parent_code, fields, stats):
        name = fields[LR_NAME].strip().rsplit(' ', 1)[-1]
        is_active = fields[LR_STATUS].strip() == STATUS_ACTIVE

        parent = None
        if parent_code is not None:
            parent = LegalRegion.objects.filter(code=parent_code).first()
            if parent is None:
                stats.skipped += 1
                logger.warning(
                    '법정동코드=%s: 부모(코드=%s)를 찾을 수 없음 - 행 스킵.',
                    code, parent_code,
                )
                return

        _, created = LegalRegion.objects.update_or_create(
            code=code,
            defaults={'name': name, 'level': level, 'parent': parent, 'is_active': is_active},
        )
        if created:
            stats.created += 1
        else:
            stats.updated += 1
