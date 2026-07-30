"""원천파일 검증/식별/추출/실행 트리거 로직. 설계 근거:
doc/design/source-file-management-design-proposal.md §2~§4.
"""

import hashlib
import subprocess
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass

from django.conf import settings as django_settings
from django.core.files.base import ContentFile
from django.utils import timezone

from .models import RunStatus, SourceDataset, SourceFileLoadRun, SourceFileUpload, UploadStatus

# 해시 계산 시 한 번에 읽는 청크 크기 - 130MB급 파일(서울 주소 파일)도 메모리에
# 통째로 올리지 않고 스트리밍으로 처리하기 위함.
HASH_CHUNK_BYTES = 1024 * 1024

# zip 폭탄 방지용 최소 상한 - 이번 스텝에서 구체적 값을 확정하되(설계안 §2.2
# TODO였던 임계값), 필요시 조정 가능하도록 모듈 상수로 둔다. 이 함수는
# zipfile.ZipFile.extractall()을 쓰지 않고 각 멤버를 직접 읽어 Django의
# upload_to 경로로 저장하므로, 고전적인 zip-slip(경로 탈출)은 애초에 해당하지
# 않는다 - 저장 경로가 zip 내부 경로가 아니라 Django가 생성하는 경로이기 때문.
#
# 100으로 상향(2026-07-29, 원래 20): 실제 "전체분"(전국 전체) 배치를 업로드해 보니
# 시도별로 쪼개진 파일 구성 때문에 51개가 정상이었다 - 지금까지 테스트해 온
# "변동분"(delta) 배치는 데이터셋당 파일 1개뿐이라 이 경우가 한 번도 검증되지
# 않았었다(20은 근거 없는 임시값). 51 + 여유분(향후 다른 데이터셋도 전체분에서
# 시도별로 쪼개질 가능성)을 감안해 100으로 올린다 - 진짜 zip 폭탄(수천 개 이상의
# 파일)은 여전히 걸러내면서 실제 배치 구조는 통과시키는 값.
MAX_ZIP_MEMBERS = 100
MAX_ZIP_TOTAL_BYTES = 2 * 1024 * 1024 * 1024  # 2GB

VALIDATION_SAMPLE_LINES = 200

# 컬럼 수 → 후보 데이터셋(설계안 §3 표 그대로). 여기 없는 컬럼 수(14/24 등)는
# 후보가 없어 "미상"으로 취급된다.
#
# 2026-07-30 수정: DETAIL_ADDRESS가 18로 잘못 등록돼 있었다 - 실제 확정 컬럼 수는
# 16(source-schema-reference.md §5, load_detail_address_data.py 구현 시점에 실측
# 확인)인데, 이 딕셔너리는 그 이전 §3 추정치(18)를 그대로 쓰고 있었다. 실제 원천
# (adrdc_시도.txt)이 16컬럼이라 이 항목은 지금까지 한 번도 올바르게 발동한 적이
# 없었다(16≠18) - 그러다 컬럼 수가 우연히 같은(18) ENGLISH_ADDRESS가 나타나며
# 처음으로 잘못 발동해 발견됐다(english-name-design-proposal.md §4). 16으로 정정.
COLUMN_COUNT_CANDIDATES = {
    3: [SourceDataset.LEGAL_REGION],
    9: [
        SourceDataset.ADDRESS_ADDITIONAL_INFO, SourceDataset.ADMINISTRATIVE_REGION,
        SourceDataset.REGION_MAPPING,
    ],
    11: [SourceDataset.ADDRESS, SourceDataset.ADDRESS_JIBUN_REPRESENTATIVE],
    12: [SourceDataset.ADDRESS_JIBUN_RELATED],
    16: [SourceDataset.DETAIL_ADDRESS],
    17: [SourceDataset.ROAD_NAME],
    18: [SourceDataset.ENGLISH_ADDRESS],
    21: [SourceDataset.ROAD_NAME],
    31: [SourceDataset.BUILDING],
}

# 파일명 키워드 힌트 - 순서가 중요하다. 더 구체적인(긴) 키워드를 먼저 검사해야
# 부분 문자열 충돌을 피한다: "관련지번"은 "지번"을 포함하고, "상세주소"는 "주소"를
# 포함한다 - 짧은 키워드를 먼저 검사하면 "관련지번_변동분.txt"가 "지번"에,
# "상세주소_표시.txt"가 "주소"에 잘못 걸린다. 'rn_'(영문도로명주소, 2026-07-30 추가)만
# 유일하게 한글 키워드가 없는 파일명이다(rn_seoul.txt 등) - 컬럼 수 교차검증 이전에
# 확실히 잡기 위해 별도 등록. 기존 실제 파일명 어디에도 "rn_" 부분 문자열이 없어
# 충돌 위험이 없음을 확인했다.
#
# '연계정보'(법정동-행정동 매핑, 2026-07-30 추가)를 '법정동'보다 먼저 둔다 - 실제
# 파일명("국가데이터처_법정동 연계정보_20250602.csv")이 "법정동"도 포함하고 있어,
# 이 순서가 아니면 실제 컬럼 수(9, LEGAL_REGION의 3과 다름)와 무관하게 파일명
# 힌트만으로 LEGAL_REGION으로 잘못 분류된다(실제로 한 번 이렇게 잘못 분류됐었다 -
# etl-architecture-proposal.md §5.11).
FILENAME_HINTS = [
    ('관련지번', SourceDataset.ADDRESS_JIBUN_RELATED),
    ('지번', SourceDataset.ADDRESS_JIBUN_REPRESENTATIVE),
    ('부가정보', SourceDataset.ADDRESS_ADDITIONAL_INFO),
    ('도로명', SourceDataset.ROAD_NAME),
    ('상세주소', SourceDataset.DETAIL_ADDRESS),
    ('연계정보', SourceDataset.REGION_MAPPING),
    ('법정동', SourceDataset.LEGAL_REGION),
    ('건물', SourceDataset.BUILDING),
    ('주소', SourceDataset.ADDRESS),
    ('rn_', SourceDataset.ENGLISH_ADDRESS),
    ('행정동', SourceDataset.ADMINISTRATIVE_REGION),
]


@dataclass
class ValidationResult:
    encoding_valid: bool
    delimiter_valid: bool
    column_count: int | None


def validate_source_file(path, sample_lines=VALIDATION_SAMPLE_LINES):
    """파일 전체가 아니라 처음 `sample_lines`줄만 읽어 CP949 디코딩 가능 여부,
    구분자 존재 여부, 가장 흔한 컬럼 수를 확인한다(설계안 §2.1) - 파일 크기와
    무관하게 빠르므로 동기로 처리해도 된다.

    파이프(|)를 먼저 찾고, 없으면 탭, 그다음 쉼표를 확인한다(2026-07-30 확장,
    쉼표 - 행정동 정보 원천이 이 프로젝트 최초의 CSV 원천임을 실제 파일로 확인해서
    추가함, source-schema-reference.md §16). 이 가벼운 샘플링 검증은 나이브
    `line.split(구분자)`로 충분하다 - 실제 파일의 따옴표 필드 안 쉼표/줄바꿈 문제는
    1,582번째 줄부터 나타나서 처음 `sample_lines`줄 샘플 안에서는 걸리지 않는다
    (실측 확인). 실제 적재는 `iter_csv_rows`(csv 모듈 기반)를 따로 쓴다 - 검증과
    적재가 서로 다른 엄밀함의 파서를 쓰는 첫 사례(etl-architecture-proposal.md
    §5.10). 파이프(|)를 먼저 찾고 순서대로 확인 - 한 파일 안에 여러 구분자가 섞여
    있는 경우는 실제로 없었다(지금까지 확인한 모든 원천이 하나로 일관됨)."""
    encoding_valid = True
    delimiter = None
    counts = Counter()
    try:
        with open(path, encoding='cp949') as f:
            for i, raw_line in enumerate(f):
                if i >= sample_lines:
                    break
                line = raw_line.rstrip('\n')
                if not line:
                    continue
                if delimiter is None:
                    if '|' in line:
                        delimiter = '|'
                    elif '\t' in line:
                        delimiter = '\t'
                    elif ',' in line:
                        delimiter = ','
                if delimiter:
                    counts[len(line.split(delimiter))] += 1
    except UnicodeDecodeError:
        encoding_valid = False

    column_count = counts.most_common(1)[0][0] if counts else None
    return ValidationResult(
        encoding_valid=encoding_valid, delimiter_valid=delimiter is not None, column_count=column_count,
    )


def compute_content_hash(path):
    """파일 전체 바이트 내용의 SHA-256 hex digest - 파일명이 아니라 내용으로 "같은
    파일"을 판정하기 위함(후속 수정, source-file-management-design-proposal.md
    참고). validate_source_file()과 달리 샘플이 아니라 파일 전체를 읽어야 한다 -
    청크 단위 스트리밍이라 130MB급 실제 파일(서울 주소 파일)도 메모리 부담 없다."""
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(HASH_CHUNK_BYTES), b''):
            digest.update(chunk)
    return digest.hexdigest()


def estimate_dataset(filename, column_count):
    """파일명 키워드를 1차 신호로, 컬럼 수를 교차검증 보조 신호로 쓴다(설계안 §3).
    파일명 힌트가 없고 컬럼 수 후보가 여럿이거나 없으면 None(사용자 확인 필요)."""
    for keyword, dataset in FILENAME_HINTS:
        if keyword in filename:
            return dataset

    candidates = COLUMN_COUNT_CANDIDATES.get(column_count, [])
    if len(candidates) == 1:
        return candidates[0]
    return None


def decode_zip_member_name(raw_name):
    """zipfile이 CP437로 잘못 디코딩해 둔 이름을 원래 바이트로 복원한 뒤 CP949로
    다시 디코딩한다(설계안 §2.2) - 행안부 zip은 내부 파일명이 UTF-8 플래그 없는
    CP949라 표준 zipfile이 기본적으로 잘못 해석한다."""
    try:
        return raw_name.encode('cp437').decode('cp949')
    except (UnicodeDecodeError, UnicodeEncodeError):
        return raw_name


def is_data_member(decoded_name):
    """실제 데이터 파일이 아닌 부속 파일(가이드 PDF, 자료건수 안내 txt 등)을 걸러낸다.
    실제로 확인된 두 비데이터 파일('[가이드]주소DB 활용방법.pdf', '[자료건수]주소DB(...)
    .txt')이 공통으로 가진 특징이 대괄호 접두어라 이를 기준으로 삼는다 - 실제 데이터
    파일(주소_*.txt, 지번_*.txt, 부가정보_*.txt, 개선_도로명코드_*.txt 등)은 전부 .txt
    확장자이고 대괄호 접두어가 없다. 확장자 필터만으로는 '[자료건수]...txt'처럼 .txt인
    비데이터 파일을 못 걸러내므로 두 조건을 함께 쓴다."""
    return decoded_name.lower().endswith('.txt') and not decoded_name.startswith('[')


def _validate_and_estimate(upload):
    result = validate_source_file(upload.file.path)
    upload.content_hash = compute_content_hash(upload.file.path)
    upload.column_count = result.column_count
    upload.encoding_valid = result.encoding_valid
    upload.delimiter_valid = result.delimiter_valid
    dataset = estimate_dataset(upload.original_filename, result.column_count)
    upload.estimated_dataset = dataset or ''
    upload.source_dataset = dataset or ''
    if result.encoding_valid and result.delimiter_valid:
        upload.status = UploadStatus.VALIDATED
        upload.validation_error = ''
    else:
        upload.status = UploadStatus.VALIDATION_FAILED
        reasons = []
        if not result.encoding_valid:
            reasons.append('CP949로 디코딩할 수 없음(인코딩 불일치)')
        if not result.delimiter_valid:
            reasons.append('구분자(파이프| 또는 탭)를 찾을 수 없음')
        upload.validation_error = ', '.join(reasons)
    upload.validated_at = timezone.now()
    upload.save()


def extract_zip_upload(upload):
    """zip인 SourceFileUpload 내부 파일마다 자식 SourceFileUpload를 만들고 각각
    검증까지 수행한다(설계안 §1.2). 가이드 PDF/자료건수 안내 txt 같은 비데이터 부속
    파일은 자식으로 만들지 않고 건너뛴다(is_data_member) - zip 멤버 수/용량 상한도
    걸러낸 뒤의 실제 데이터 파일만 기준으로 계산한다. 반환값: 생성된 자식 행 목록."""
    children = []
    with zipfile.ZipFile(upload.file.path) as zf:
        members = []
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = decode_zip_member_name(info.filename)
            if is_data_member(name):
                members.append((name, info))

        if len(members) > MAX_ZIP_MEMBERS:
            raise ValueError(
                f'zip 내부 데이터 파일이 너무 많다({len(members)}개, 상한 {MAX_ZIP_MEMBERS}개)',
            )
        total_size = sum(info.file_size for _, info in members)
        if total_size > MAX_ZIP_TOTAL_BYTES:
            raise ValueError('zip 압축 해제 시 총 용량이 상한을 초과한다')

        for name, info in members:
            data = zf.read(info)
            child = SourceFileUpload(
                original_filename=name, is_archive=False, parent_upload=upload,
            )
            child.file.save(name, ContentFile(data), save=False)
            child.save()
            _validate_and_estimate(child)
            children.append(child)
    return children


def process_uploaded_file(upload):
    """업로드 직후 호출 - zip이면 추출 후 자식마다 검증, 단건 txt면 바로 검증한다.
    둘 다 처음 200줄만 보는 빠른 작업이라 동기로 처리한다(설계안 §4.1)."""
    upload.status = UploadStatus.VALIDATING
    upload.save(update_fields=['status'])

    if upload.is_archive:
        try:
            extract_zip_upload(upload)
            upload.status = UploadStatus.VALIDATED
            upload.validation_error = ''
        except zipfile.BadZipFile:
            upload.status = UploadStatus.VALIDATION_FAILED
            upload.validation_error = '올바른 zip 파일이 아니다(손상되었거나 zip 형식이 아님)'
        except ValueError as exc:
            upload.status = UploadStatus.VALIDATION_FAILED
            upload.validation_error = str(exc)
        upload.validated_at = timezone.now()
        upload.save()
    else:
        _validate_and_estimate(upload)


def start_load_run(upload, dry_run, triggered_by=None, force=False):
    """management command를 별도 OS 프로세스로 백그라운드 실행한다(설계안 §4.2 -
    Celery 대신 subprocess 채택). 이 함수는 실행이 끝날 때까지 기다리지 않고
    바로 SourceFileLoadRun 행을 반환한다 - 진행상황은 그 행을 폴링해서 본다
    (설계안 §4.3, in-memory Popen 핸들에 의존하지 않는다).

    force=False(기본값)이고 실적재(dry_run=False)일 때, 같은 content_hash를 가진
    어떤 SourceFileUpload든(자기 자신 포함) 이미 실적재 성공 이력이 있으면 차단한다
    - 후속 수정(source-file-management-design-proposal.md) 참고. dry-run은 DB에
    아무 것도 안 남기므로 차단 대상이 아니다. CLI로 로더를 직접 실행하는 경로는
    이 함수 자체를 거치지 않으므로 이 차단의 영향을 받지 않는다(설계상 범위 밖)."""
    if not upload.has_loader:
        raise ValueError(
            f'{upload.get_source_dataset_display()}는 아직 로더가 연결되지 않아 실행할 수 없다.',
        )

    if not dry_run and not force:
        previous = upload.previous_successful_load
        if previous is not None:
            raise ValueError(
                f'이 파일과 내용이 동일한 파일이 이미 성공적으로 적재된 적이 있다'
                f'({previous.upload.original_filename}, '
                f'{previous.finished_at:%Y-%m-%d %H:%M}). 그래도 다시 적재하려면 '
                f'"강제 재적재" 옵션을 사용하라.',
            )

    run = SourceFileLoadRun.objects.create(
        upload=upload, is_dry_run=dry_run, status=RunStatus.RUNNING,
        started_at=timezone.now(), triggered_by=triggered_by,
    )

    if not dry_run:
        upload.status = UploadStatus.LOADING
        upload.save(update_fields=['status'])

    args = [
        sys.executable, str(django_settings.BASE_DIR / 'manage.py'),
        upload.loader_command_name, '--file', upload.file.path,
        '--load-run-id', str(run.pk),
    ]
    if dry_run:
        args.append('--dry-run')

    process = subprocess.Popen(
        args, cwd=django_settings.BASE_DIR,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    run.pid = process.pid
    run.save(update_fields=['pid'])
    return run
