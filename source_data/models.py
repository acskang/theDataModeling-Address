"""원천파일 업로드 관리. 설계 근거: doc/design/source-file-management-design-proposal.md.

address 앱의 도메인 모델(Region/Road/Address 등)과 성격이 달라(운영/데이터 관리 도구)
별도 앱으로 분리했다(설계안 §0).
"""

from django.conf import settings
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone


class SourceDataset(models.TextChoices):
    """이미 문서화된 스키마 인벤토리(source-schema-reference.md/etl-source-mapping.md)
    기준 9개 값. 로더가 아직 없는 대상도 스키마 자체는 이미 확정 문서화돼 있어 식별용
    값을 미리 등록해 둔다 - "로더 연결 여부"는 SourceFileUpload.has_loader로 별도
    판단한다(설계안 §1.1)."""

    ROAD_NAME = 'ROAD_NAME', '도로명코드'
    ADDRESS = 'ADDRESS', '도로명주소'
    ADDRESS_ADDITIONAL_INFO = 'ADDRESS_ADDITIONAL_INFO', '부가정보'
    ADDRESS_JIBUN_REPRESENTATIVE = 'ADDRESS_JIBUN_REPRESENTATIVE', '지번(대표)'
    ADDRESS_JIBUN_RELATED = 'ADDRESS_JIBUN_RELATED', '지번(관련)'
    LEGAL_REGION = 'LEGAL_REGION', '법정동코드'
    BUILDING = 'BUILDING', '건물정보'
    DETAIL_ADDRESS = 'DETAIL_ADDRESS', '상세주소'
    ENGLISH_ADDRESS = 'ENGLISH_ADDRESS', '영문도로명주소'
    ADMINISTRATIVE_REGION = 'ADMINISTRATIVE_REGION', '행정동'
    REGION_MAPPING = 'REGION_MAPPING', '법정동-행정동 매핑'


# 데이터셋 → 로더 management command 이름. 여기 없는 데이터셋은 로더가 없다
# (has_loader=False). ADDRESS_ADDITIONAL_INFO는 원래 load_address_data의 --file이
# Address 포맷을 전제해서 "부가정보 파일 단독" 실행이 불가능했다(예전 TODO) -
# load_address_additional_info_data(2026-07-29 신규)로 해소했다. AddressJibun/
# Building은 각각 load_address_jibun_data/load_building_data로 연결됐지만 둘 다
# LegalRegion이 없어 전량 스킵되던 상태였다 - LegalRegion 원천을 code.go.kr에서
# 확보해 load_legal_region_data(2026-07-30 신규)로 이제 그 선행조건이 풀린다
# (etl-architecture-proposal.md §5.7).
LOADER_COMMAND_MAP = {
    SourceDataset.ROAD_NAME: 'load_road_data',
    SourceDataset.ADDRESS: 'load_address_data',
    SourceDataset.ADDRESS_ADDITIONAL_INFO: 'load_address_additional_info_data',
    SourceDataset.ADDRESS_JIBUN_REPRESENTATIVE: 'load_address_jibun_data',
    SourceDataset.ADDRESS_JIBUN_RELATED: 'load_address_jibun_data',
    SourceDataset.BUILDING: 'load_building_data',
    SourceDataset.LEGAL_REGION: 'load_legal_region_data',
    SourceDataset.DETAIL_ADDRESS: 'load_detail_address_data',
    SourceDataset.ENGLISH_ADDRESS: 'load_english_address_data',
    SourceDataset.ADMINISTRATIVE_REGION: 'load_administrative_region_data',
    SourceDataset.REGION_MAPPING: 'load_region_mapping_data',
}


class UploadStatus(models.TextChoices):
    UPLOADED = 'UPLOADED', '업로드됨'
    VALIDATING = 'VALIDATING', '검증 중'
    VALIDATED = 'VALIDATED', '검증 완료'
    VALIDATION_FAILED = 'VALIDATION_FAILED', '검증 실패'
    LOADING = 'LOADING', '적재 중'
    LOADED = 'LOADED', '적재 완료'
    LOAD_FAILED = 'LOAD_FAILED', '적재 실패'


class SourceFileUpload(models.Model):
    """업로드된 원천파일 1건. zip이면 is_archive=True로 그 자체가 한 행을 갖고,
    내부에서 추출된 개별 txt는 parent_upload로 그 zip을 가리키는 자식 행이 된다
    (설계안 §1.2 - 자기참조로 표현, 별도 Batch 모델 없음)."""

    original_filename = models.CharField('원본 파일명', max_length=255)
    file = models.FileField('저장 파일', upload_to='uploads/')
    content_hash = models.CharField(
        '내용 해시(SHA-256)', max_length=64, blank=True, db_index=True,
        help_text=(
            '검증 시점에 파일 전체를 청크 단위로 읽어 계산한다(파일명이 아니라 '
            '바이트 내용 기준 - 후속 수정, source-file-management-design-proposal.md '
            '참고). 같은 해시를 가진 파일이 이미 성공적으로 실적재됐으면 다시 '
            '실적재하는 것을 기본적으로 막는다.'
        ),
    )
    is_archive = models.BooleanField('압축파일 여부', default=False)
    parent_upload = models.ForeignKey(
        'self',
        verbose_name='원본 압축파일',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='extracted_files',
        help_text=(
            'zip에서 추출된 자식 파일이면 그 zip 행을 가리킨다. LegalRegion.parent'
            '(PROTECT)와 달리 CASCADE인 이유: 부모가 파생물을 보호하는 관계가 아니라 '
            '부모(zip)가 사라지면 자식(추출물)도 의미가 없어지는 관계이기 때문.'
        ),
    )
    estimated_dataset = models.CharField(
        '자동 추정 데이터셋', max_length=40, choices=SourceDataset.choices, blank=True,
        help_text='시스템의 최초 추정값 - 사용자가 source_dataset을 수정해도 이 값은 보존한다.',
    )
    source_dataset = models.CharField(
        '확정 데이터셋', max_length=40, choices=SourceDataset.choices, blank=True,
    )
    is_dataset_confirmed = models.BooleanField('데이터셋 확인 완료', default=False)
    column_count = models.IntegerField('실측 컬럼 수', null=True, blank=True)
    encoding_valid = models.BooleanField('CP949 디코딩 성공', null=True, blank=True)
    delimiter_valid = models.BooleanField('파이프 구분자 존재', null=True, blank=True)
    status = models.CharField(
        '상태', max_length=20, choices=UploadStatus.choices, default=UploadStatus.UPLOADED,
    )
    validation_error = models.TextField(
        '검증/적재 실패 사유', blank=True,
        help_text=(
            '검증 실패(zip 멤버 수/용량 초과, BadZipFile, 인코딩/구분자 실패)의 구체적 '
            '사유. 성공 시 빈 문자열로 되돌린다 - 재검증해서 통과하면 이전 실패 사유가 '
            '남아 있지 않도록.'
        ),
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='업로드한 사용자',
        null=True, blank=True, on_delete=models.PROTECT, related_name='source_file_uploads',
    )
    uploaded_at = models.DateTimeField('업로드일시', auto_now_add=True)
    validated_at = models.DateTimeField('검증일시', null=True, blank=True)

    class Meta:
        verbose_name = '원천파일 업로드'
        verbose_name_plural = '원천파일 업로드'
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.original_filename

    @property
    def loader_command_name(self):
        return LOADER_COMMAND_MAP.get(self.source_dataset)

    @property
    def has_loader(self):
        return self.loader_command_name is not None

    @property
    def can_trigger_run(self):
        """로더 실행 폼을 보여줄지 여부 - start_load_run() 자체엔 has_loader 말고
        상태 제약이 없다(2026-07-30 발견: 화면이 VALIDATED에서만 폼을 보여줘서, 한
        번 실행하고 나면(dry-run 제외) status가 LOADING→LOADED/LOAD_FAILED로
        영구히 바뀌어 재실행이 불가능했던 버그). VALIDATING/LOADING(백그라운드
        subprocess가 실제로 이 행을 참조하며 도는 중)만 막는다 - delete_upload가
        같은 두 상태를 같은 이유로 막는 것과 동일한 원칙."""
        return self.has_loader and self.status not in (UploadStatus.VALIDATING, UploadStatus.LOADING)

    @property
    def latest_load_run(self):
        return self.load_runs.order_by('-started_at').first()

    @property
    def latest_run_possibly_orphaned(self):
        run = self.latest_load_run
        return run is not None and run.is_possibly_orphaned

    @property
    def extracted_children_count(self):
        """zip(is_archive=True)에서 추출된 자식 파일 총 수. 단일 파일(is_archive=False)은
        extracted_files가 항상 비어 있어 0이다."""
        return self.extracted_files.count()

    @property
    def loaded_children_count(self):
        """추출된 자식 파일 중 실제로 적재 완료(LOADED)된 수 - zip 부모 행 자체의
        status는 압축 해제가 끝난 시점에 VALIDATED로 고정되고 그 이후 자식들이
        얼마나 적재되든 절대 바뀌지 않는다(적재는 자식 개별 파일 단위로만 일어남).
        그래서 목록 화면에서 부모 행의 상태만 보면 "이 zip 안에 이미 적재된 게
        있는지" 전혀 알 수 없었다(2026-07-29 사용자 발견) - 이 프로퍼티로 요약을
        보여준다."""
        return self.extracted_files.filter(status=UploadStatus.LOADED).count()

    @property
    def previous_successful_load(self):
        """같은 content_hash(바이트 내용 기준 - 후속 수정 참고)를 가진 어떤
        SourceFileUpload든(자기 자신 포함) 이미 실적재(is_dry_run=False)에 성공한
        이력이 있으면 그 SourceFileLoadRun을 반환한다(가장 최근 것). 없으면 None -
        content_hash가 아직 계산 안 된 행(과거 데이터, 백필 전)도 None을 반환해
        구조적으로 차단하지 않는다."""
        if not self.content_hash:
            return None
        return (
            SourceFileLoadRun.objects
            .filter(
                upload__content_hash=self.content_hash,
                is_dry_run=False, status=RunStatus.SUCCESS,
            )
            .order_by('-finished_at')
            .first()
        )


@receiver(post_delete, sender=SourceFileUpload)
def _delete_file_on_upload_delete(sender, instance, **kwargs):
    """행이 지워질 때 실제 디스크 파일도 같이 지운다 - Django FileField는 모델 행을
    지워도 파일을 자동으로 지우지 않는다(공식 동작). 이 신호가 없으면 단건
    instance.delete()든 SourceFileUpload.objects.filter(...).delete() 같은 일괄삭제든
    data/uploads/에 고아 파일이 계속 남는다 - 실제로 이번에 51개가 이렇게 생겨서 수동
    정리했던 문제(source-file-management-design-proposal.md 후속 수정 참고)의 재발을
    구조적으로 막는다. post_delete 수신자가 등록돼 있으면 Django의 삭제 Collector가
    일괄삭제에서도 신호를 보장하기 위해 빠른 경로(fast-delete) 최적화를 자동으로
    포기하므로, 일괄삭제에서도 이 함수가 매 행마다 호출된다."""
    if instance.file:
        instance.file.delete(save=False)


class RunStatus(models.TextChoices):
    """PENDING을 두지 않는다 - 실행 서비스 함수가 SourceFileLoadRun을 만드는
    시점에 곧바로 RUNNING으로 시작하므로(subprocess 기동 전 잠깐의 대기 상태를
    별도로 표현할 실익이 없음), 아무 코드 경로도 대입하지 않는 값을 enum에 남겨
    두지 않는다."""

    RUNNING = 'RUNNING', '실행 중'
    SUCCESS = 'SUCCESS', '성공'
    FAILED = 'FAILED', '실패'


# 방치(고아) 상태 판단 임계값 - 실측 근거(etl-architecture-proposal.md "구현 완료"):
# 도로명 파일(약 9.95MB, 87,677행) dry-run 실측 약 102초 → 약 10.25초/MB.
# 주소 파일 30만행 슬라이스(약 19MB) dry-run 실측 약 230초 → 약 12.1초/MB.
# 두 로더 모두 대략 10~12초/MB 수준이라, 여유를 둬 15초/MB를 기준 처리율로 삼고
# 여기에 안전배수(부하 변동 등을 고려)를 추가로 곱한다.
ORPHAN_BASE_SECONDS_PER_MB = 15
ORPHAN_SAFETY_MULTIPLIER = 3
# 아주 작은 파일도 프로세스 기동/DB 연결 등 고정비용이 있어 그 밑으로는 오탐
# 위험이 크다 - 최소 10분은 항상 보장한다.
ORPHAN_MINIMUM_SECONDS = 600


class SourceFileLoadRun(models.Model):
    """SourceFileUpload 1건에 대한 로더 실행 1회의 이력. 별도 모델로 분리한 이유
    (SourceFileUpload에 '최신 결과' 필드만 두는 안 대신): 재실행이 실제로 정상적인
    워크플로우다 - 예: RoadSegment가 없어 Address 로딩이 전량 스킵된 뒤 RoadName을
    먼저 적재하고 같은 파일을 다시 실행하는 흐름(etl-architecture-proposal.md에서
    실제로 겪은 상황)이 흔해서, 최신 값만 남기면 과거 실행의 기록(왜 스킵됐었는지)이
    사라진다. dry-run도 여기 기록되며 SourceFileUpload.status는 바꾸지 않는다."""

    upload = models.ForeignKey(
        SourceFileUpload, verbose_name='원천파일', on_delete=models.CASCADE,
        related_name='load_runs',
    )
    is_dry_run = models.BooleanField('dry-run 여부')
    status = models.CharField('실행 상태', max_length=20, choices=RunStatus.choices)
    started_at = models.DateTimeField('시작일시')
    finished_at = models.DateTimeField('종료일시', null=True, blank=True)
    read_count = models.PositiveIntegerField('읽은 행', default=0)
    created_count = models.PositiveIntegerField('생성', default=0)
    updated_count = models.PositiveIntegerField('갱신', default=0)
    skipped_count = models.PositiveIntegerField('스킵', default=0)
    error_count = models.PositiveIntegerField('에러', default=0)
    log_excerpt = models.TextField(
        '로그 미리보기', blank=True,
        help_text=(
            '전체 로그가 아니라 앞/뒤 일부만 - 실제로 30만 행 dry-run에서 경고 로그가 '
            '30만 줄 나온 적이 있어(etl-architecture-proposal.md 구현완료 절 실측), '
            '전체를 TextField에 담으면 DB 행이 수십MB가 될 수 있다. 전체는 log_file 참고.'
        ),
    )
    log_file = models.FileField('전체 로그 파일', upload_to='logs/', blank=True)
    pid = models.IntegerField('프로세스 PID', null=True, blank=True)
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='실행한 사용자',
        null=True, blank=True, on_delete=models.PROTECT, related_name='source_file_load_runs',
    )

    class Meta:
        verbose_name = '원천파일 적재 실행 이력'
        verbose_name_plural = '원천파일 적재 실행 이력'
        ordering = ['-started_at']

    def __str__(self):
        kind = 'dry-run' if self.is_dry_run else '실적재'
        return f'{self.upload.original_filename} - {kind} ({self.status})'

    @property
    def orphan_threshold_seconds(self):
        """실측 처리율(위 상수 근거) 기반 방치 판단 임계값(초). 파일 크기를
        못 읽으면(삭제 등) 최소값으로 폴백한다."""
        try:
            size_mb = self.upload.file.size / (1024 * 1024)
        except (OSError, ValueError):
            return ORPHAN_MINIMUM_SECONDS
        estimated = size_mb * ORPHAN_BASE_SECONDS_PER_MB * ORPHAN_SAFETY_MULTIPLIER
        return max(ORPHAN_MINIMUM_SECONDS, estimated)

    @property
    def is_possibly_orphaned(self):
        """상태값 자체를 바꾸지 않는 조회 시점의 파생 판단이다 - 진짜 자동 복구는
        아니다(사람이 보고 판단하라는 신호일 뿐). RUNNING 상태에서 started_at
        기준 orphan_threshold_seconds를 넘기면 '응답 없음(추정)'으로 본다."""
        if self.status != RunStatus.RUNNING:
            return False
        elapsed = (timezone.now() - self.started_at).total_seconds()
        return elapsed > self.orphan_threshold_seconds

    @property
    def is_suspiciously_empty(self):
        """상태값은 SUCCESS인데 읽은 행이 0건인 경우 - 프로세스는 에러 없이 끝났지만
        실제로는 아무 것도 처리하지 못했다는 뜻이다(2026-07-29 발견: 컬럼 수가 다른
        엉뚱한 데이터셋 파일을 업로드하면 화이트리스트 검증에서 모든 줄이 스킵되고
        읽음/생성/갱신/스킵/에러가 전부 0으로 "성공" 처리됨 - 실제로 겪은 사례,
        source-file-management-design-proposal.md 후속 수정 참고). is_possibly_orphaned와
        같은 원리로 상태값 자체는 바꾸지 않고 조회 시점에 별도로 알려주는 신호다."""
        return self.status == RunStatus.SUCCESS and self.read_count == 0
