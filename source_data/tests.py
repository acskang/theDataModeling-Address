import hashlib
import io
import os
import tempfile
import zipfile
from datetime import timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from theDataModeling_Address.test_utils import MediaIsolatedTestCase as TestCase

from .models import RunStatus, SourceDataset, SourceFileLoadRun, SourceFileUpload, UploadStatus
from .services import (
    MAX_ZIP_MEMBERS, compute_content_hash, estimate_dataset, extract_zip_upload, is_data_member,
    process_uploaded_file, validate_source_file,
)


def _build_zip_bytes(members):
    """cp949로 인코딩된 파일명을 zip 내부에 CP437처럼 보이도록 채워 넣는다 -
    행안부 zip이 실제로 그런 구조라(UTF-8 플래그 없음), decode_zip_member_name의
    cp437→cp949 복원 로직을 검증하려면 테스트에서도 같은 구조를 재현해야 한다."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as zf:
        for name, content in members.items():
            mangled = name.encode('cp949').decode('cp437')
            zf.writestr(zipfile.ZipInfo(mangled), content)
    return buffer.getvalue()


def compute_content_hash_for_bytes(content):
    """테스트 픽스처용 - services.compute_content_hash와 동일한 알고리즘(SHA-256)을
    파일 경로가 아니라 이미 메모리에 있는 bytes에 바로 적용한다(픽스처가 실제 파일을
    새로 안 만들어도 되게)."""
    return hashlib.sha256(content).hexdigest()


class SourceFileUploadModelTests(TestCase):
    def test_create_and_default_status(self):
        upload = SourceFileUpload.objects.create(
            original_filename='주소_변동분.txt',
            file=SimpleUploadedFile('주소_변동분.txt', b'1|2\n'),
        )
        self.assertEqual(upload.status, UploadStatus.UPLOADED)

    def test_has_loader_true_for_road_name(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
            source_dataset=SourceDataset.ROAD_NAME,
        )
        self.assertTrue(upload.has_loader)
        self.assertEqual(upload.loader_command_name, 'load_road_data')

    def test_has_loader_true_for_address_additional_info(self):
        """2026-07-29부터 load_address_additional_info_data로 부가정보 단독 실행이
        가능해졌다(예전엔 load_address_data의 --file이 Address 포맷을 전제해서
        단독 실행 경로가 없었다 - etl-architecture-proposal.md §5.2, 구현 완료 절 참고)."""
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
            source_dataset=SourceDataset.ADDRESS_ADDITIONAL_INFO,
        )
        self.assertTrue(upload.has_loader)
        self.assertEqual(upload.loader_command_name, 'load_address_additional_info_data')

    def test_has_loader_true_for_address_jibun(self):
        """2026-07-29부터 load_address_jibun_data로 지번(대표/관련 둘 다)도
        로더가 연결됐다 - 다만 LegalRegion 원천이 없어 지금 실행하면 전량
        스킵된다(로더 결함이 아니라 알려진 선행조건 미충족, §5.5)."""
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
            source_dataset=SourceDataset.ADDRESS_JIBUN_REPRESENTATIVE,
        )
        self.assertTrue(upload.has_loader)
        self.assertEqual(upload.loader_command_name, 'load_address_jibun_data')

    def test_has_loader_true_for_building(self):
        """2026-07-29부터 load_building_data로 건물DB도 로더가 연결됐다 - 다만
        LegalRegion 원천이 없어 지금 실행하면 전량 스킵된다(§5.6)."""
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
            source_dataset=SourceDataset.BUILDING,
        )
        self.assertTrue(upload.has_loader)
        self.assertEqual(upload.loader_command_name, 'load_building_data')

    def test_has_loader_true_for_legal_region(self):
        """2026-07-30부터 load_legal_region_data로 법정동코드도 로더가 연결됐다
        (code.go.kr에서 원천을 확보 - §5.7). 이제 AddressJibun/Building을 막고
        있던 선행조건(LegalRegion 없음)이 풀린다."""
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
            source_dataset=SourceDataset.LEGAL_REGION,
        )
        self.assertTrue(upload.has_loader)
        self.assertEqual(upload.loader_command_name, 'load_legal_region_data')

    def test_has_loader_false_when_dataset_unconfirmed(self):
        """load_detail_address_data가 연결되면서(2026-07-30) SourceDataset 8개 값
        전부가 로더를 갖게 됐다 - "로더 없는 확정 데이터셋" 예시가 더 이상 없다.
        데이터셋 미확정 상태(source_dataset='')가 유일하게 남은 실제 has_loader=False
        상태다."""
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
            source_dataset='',
        )
        self.assertFalse(upload.has_loader)

    def test_parent_child_cascade_delete(self):
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'x'),
            is_archive=True,
        )
        child = SourceFileUpload.objects.create(
            original_filename='주소_변동분.txt', file=SimpleUploadedFile('a.txt', b'x'),
            parent_upload=parent,
        )
        parent.delete()
        self.assertFalse(SourceFileUpload.objects.filter(pk=child.pk).exists())

    def test_extracted_and_loaded_children_counts(self):
        """zip 부모 행 자체의 status는 압축 해제 시점에 VALIDATED로 고정되고 이후
        자식이 얼마나 적재되든 안 바뀐다 - 목록 화면에서 이걸 알 수 없었던 문제
        (2026-07-29 사용자 발견)를 보완하는 프로퍼티."""
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'x'),
            is_archive=True, status=UploadStatus.VALIDATED,
        )
        SourceFileUpload.objects.create(
            original_filename='a.txt', file=SimpleUploadedFile('a.txt', b'x'),
            parent_upload=parent, status=UploadStatus.LOADED,
        )
        SourceFileUpload.objects.create(
            original_filename='b.txt', file=SimpleUploadedFile('b.txt', b'x'),
            parent_upload=parent, status=UploadStatus.VALIDATED,
        )
        SourceFileUpload.objects.create(
            original_filename='c.txt', file=SimpleUploadedFile('c.txt', b'x'),
            parent_upload=parent, status=UploadStatus.LOADED,
        )

        self.assertEqual(parent.extracted_children_count, 3)
        self.assertEqual(parent.loaded_children_count, 2)
        self.assertEqual(parent.status, UploadStatus.VALIDATED)

    def test_standalone_file_has_zero_children_counts(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
        )
        self.assertEqual(upload.extracted_children_count, 0)
        self.assertEqual(upload.loaded_children_count, 0)

    def test_can_trigger_run_true_for_every_terminal_status_with_loader(self):
        """2026-07-30 버그 수정: 예전엔 화면이 status == 'VALIDATED'일 때만 실행
        폼을 보여줘서, 한 번이라도 실행하면(dry-run 제외) LOADED/LOAD_FAILED로
        영구히 바뀌어 재실행이 불가능했다. start_load_run() 자체엔 has_loader
        말고 상태 제약이 없으므로, VALIDATING/LOADING 두 진행-중 상태만 빼고는
        전부 재실행 가능해야 한다."""
        for status in (
            UploadStatus.UPLOADED, UploadStatus.VALIDATED, UploadStatus.VALIDATION_FAILED,
            UploadStatus.LOADED, UploadStatus.LOAD_FAILED,
        ):
            upload = SourceFileUpload.objects.create(
                original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
                source_dataset=SourceDataset.BUILDING, status=status,
            )
            self.assertTrue(upload.can_trigger_run, f'status={status}')

    def test_can_trigger_run_false_while_validating_or_loading(self):
        for status in (UploadStatus.VALIDATING, UploadStatus.LOADING):
            upload = SourceFileUpload.objects.create(
                original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
                source_dataset=SourceDataset.BUILDING, status=status,
            )
            self.assertFalse(upload.can_trigger_run, f'status={status}')

    def test_can_trigger_run_false_without_loader(self):
        """SourceDataset 8개 값 전부가 이제 로더를 갖는다(2026-07-30) - source_dataset=''
        (미확정)이 유일하게 남은 has_loader=False 상태라 이걸로 교체했다."""
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
            source_dataset='', status=UploadStatus.VALIDATED,
        )
        self.assertFalse(upload.can_trigger_run)


class FileCleanupOnDeleteTests(TestCase):
    """SourceFileUpload 행 삭제 시 실제 디스크 파일도 같이 지워지는지 확인한다 -
    post_delete 신호가 없으면 data/uploads/에 고아 파일이 남는다(실제로 51개가 이렇게
    생겨서 수동으로 정리했던 문제, source-file-management-design-proposal.md 참고)."""

    def test_single_delete_removes_file_from_disk(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )
        path = upload.file.path
        self.assertTrue(os.path.exists(path))

        upload.delete()

        self.assertFalse(os.path.exists(path))

    def test_bulk_queryset_delete_removes_files_from_disk(self):
        """일괄삭제(QuerySet.delete())는 Django가 fast-delete로 최적화하면 신호를
        건너뛸 수 있다 - post_delete 수신자가 등록돼 있으면 그 최적화가 자동으로
        해제되는지가 이 테스트의 핵심 확인 대상이다(단건 삭제만 테스트하면 이 경로가
        검증되지 않는다 - 실제로 이번 leftover 문제도 일괄삭제 경로에서 발생했었다)."""
        u1 = SourceFileUpload.objects.create(
            original_filename='a.txt', file=SimpleUploadedFile('a.txt', b'1|2\n'),
        )
        u2 = SourceFileUpload.objects.create(
            original_filename='b.txt', file=SimpleUploadedFile('b.txt', b'1|2\n'),
        )
        paths = [u1.file.path, u2.file.path]
        for path in paths:
            self.assertTrue(os.path.exists(path))

        SourceFileUpload.objects.filter(pk__in=[u1.pk, u2.pk]).delete()

        for path in paths:
            self.assertFalse(os.path.exists(path))

    def test_parent_cascade_delete_also_removes_child_files(self):
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'x'),
            is_archive=True,
        )
        child = SourceFileUpload.objects.create(
            original_filename='주소_변동분.txt', file=SimpleUploadedFile('a.txt', b'1|2\n'),
            parent_upload=parent,
        )
        parent_path, child_path = parent.file.path, child.file.path

        parent.delete()

        self.assertFalse(os.path.exists(parent_path))
        self.assertFalse(os.path.exists(child_path))


class ZipExtractionTests(TestCase):
    def test_cp949_filename_decoded_correctly(self):
        content = '1|2|3\n'.encode('cp949')
        zip_bytes = _build_zip_bytes({'주소_변동분.txt': content})
        upload = SourceFileUpload.objects.create(
            original_filename='batch.zip',
            file=SimpleUploadedFile('batch.zip', zip_bytes),
            is_archive=True,
        )

        children = extract_zip_upload(upload)

        self.assertEqual(len(children), 1)
        self.assertEqual(children[0].original_filename, '주소_변동분.txt')

    def test_zip_extraction_creates_children_with_parent_link_and_estimates_dataset(self):
        members = {
            '주소_변동분.txt': ('|'.join(['x'] * 11) + '\n').encode('cp949'),
            '부가정보_변동분.txt': ('|'.join(['y'] * 9) + '\n').encode('cp949'),
        }
        zip_bytes = _build_zip_bytes(members)
        upload = SourceFileUpload.objects.create(
            original_filename='batch.zip',
            file=SimpleUploadedFile('batch.zip', zip_bytes),
            is_archive=True,
        )

        children = extract_zip_upload(upload)

        self.assertEqual(len(children), 2)
        for child in children:
            self.assertEqual(child.parent_upload_id, upload.pk)
            self.assertTrue(child.encoding_valid)
            self.assertTrue(child.delimiter_valid)
        by_name = {c.original_filename: c for c in children}
        self.assertEqual(by_name['주소_변동분.txt'].column_count, 11)
        self.assertEqual(by_name['주소_변동분.txt'].source_dataset, SourceDataset.ADDRESS)
        self.assertEqual(by_name['부가정보_변동분.txt'].column_count, 9)
        self.assertEqual(
            by_name['부가정보_변동분.txt'].source_dataset, SourceDataset.ADDRESS_ADDITIONAL_INFO,
        )

    def test_zip_with_51_members_succeeds_like_real_jeonchebun_batch(self):
        """실제 '전체분' 배치(시도별로 쪼개진 51개 파일)를 업로드했다가 검증 실패했던
        건 - 원인은 MAX_ZIP_MEMBERS가 20이라 51개짜리 정상 배치도 걸러졌던 것이었다.
        100으로 올린 뒤 이 규모가 정상 통과하는지 확인하는 회귀 테스트."""
        members = {f'주소_시도{i}.txt': ('|'.join(['x'] * 11) + '\n').encode('cp949') for i in range(51)}
        zip_bytes = _build_zip_bytes(members)
        upload = SourceFileUpload.objects.create(
            original_filename='202606_주소DB_전체분.zip',
            file=SimpleUploadedFile('batch.zip', zip_bytes),
            is_archive=True,
        )

        process_uploaded_file(upload)

        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATED)
        self.assertEqual(upload.validation_error, '')
        self.assertEqual(upload.extracted_files.count(), 51)

    def test_zip_exceeding_member_limit_records_reason_and_creates_no_children(self):
        members = {
            f'x{i}.txt': b'1|2\n' for i in range(MAX_ZIP_MEMBERS + 1)
        }
        zip_bytes = _build_zip_bytes(members)
        upload = SourceFileUpload.objects.create(
            original_filename='huge.zip', file=SimpleUploadedFile('huge.zip', zip_bytes),
            is_archive=True,
        )

        process_uploaded_file(upload)

        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATION_FAILED)
        self.assertIn(str(MAX_ZIP_MEMBERS + 1), upload.validation_error)
        self.assertIn(str(MAX_ZIP_MEMBERS), upload.validation_error)
        self.assertEqual(upload.extracted_files.count(), 0)

    def test_non_data_files_like_guide_pdf_are_skipped(self):
        members = {
            '주소_서울특별시.txt': ('|'.join(['x'] * 11) + '\n').encode('cp949'),
            '[가이드]주소DB 활용방법.pdf': b'%PDF-1.4 fake pdf content',
            '[자료건수]주소DB(2026년 06월 30일 기준).txt': '자료 건수 안내'.encode('cp949'),
        }
        zip_bytes = _build_zip_bytes(members)
        upload = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', zip_bytes),
            is_archive=True,
        )

        children = extract_zip_upload(upload)

        self.assertEqual(len(children), 1)
        self.assertEqual(children[0].original_filename, '주소_서울특별시.txt')

    def test_bad_zip_file_records_reason(self):
        upload = SourceFileUpload.objects.create(
            original_filename='not-a-zip.zip',
            file=SimpleUploadedFile('not-a-zip.zip', b'this is not a zip file'),
            is_archive=True,
        )

        process_uploaded_file(upload)

        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATION_FAILED)
        self.assertTrue(upload.validation_error)


class TxtValidationErrorMessageTests(TestCase):
    def test_bad_encoding_records_reason(self):
        upload = SourceFileUpload.objects.create(
            original_filename='bad_encoding.txt',
            file=SimpleUploadedFile('bad_encoding.txt', b'\xff\xfe\x00\x01invalid'),
        )

        process_uploaded_file(upload)

        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATION_FAILED)
        self.assertIn('인코딩', upload.validation_error)

    def test_missing_delimiter_records_reason(self):
        upload = SourceFileUpload.objects.create(
            original_filename='no_pipe.txt',
            file=SimpleUploadedFile('no_pipe.txt', '그냥한줄'.encode('cp949')),
        )

        process_uploaded_file(upload)

        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATION_FAILED)
        self.assertIn('구분자', upload.validation_error)

    def test_successful_validation_keeps_reason_empty(self):
        upload = SourceFileUpload.objects.create(
            original_filename='ok.txt',
            file=SimpleUploadedFile('ok.txt', ('|'.join(['x'] * 11) + '\n').encode('cp949')),
        )

        process_uploaded_file(upload)

        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATED)
        self.assertEqual(upload.validation_error, '')


class DataMemberFilterTests(TestCase):
    def test_real_data_txt_file_is_kept(self):
        self.assertTrue(is_data_member('주소_서울특별시.txt'))

    def test_guide_pdf_is_excluded(self):
        self.assertFalse(is_data_member('[가이드]주소DB 활용방법.pdf'))

    def test_bracketed_info_txt_is_excluded(self):
        self.assertFalse(is_data_member('[자료건수]주소DB(2026년 06월 30일 기준).txt'))

    def test_non_txt_extension_is_excluded(self):
        self.assertFalse(is_data_member('readme.hwp'))


class EstimateDatasetTests(TestCase):
    def test_filename_hint_takes_priority_over_ambiguous_column_count(self):
        self.assertEqual(
            estimate_dataset('관련지번_변동분.txt', 12), SourceDataset.ADDRESS_JIBUN_RELATED,
        )
        self.assertEqual(
            estimate_dataset('지번_변동분.txt', 11), SourceDataset.ADDRESS_JIBUN_REPRESENTATIVE,
        )
        self.assertEqual(estimate_dataset('주소_변동분.txt', 11), SourceDataset.ADDRESS)
        self.assertEqual(estimate_dataset('개선_도로명코드_변경분.txt', 17), SourceDataset.ROAD_NAME)

    def test_ambiguous_column_count_without_filename_hint_returns_none(self):
        self.assertIsNone(estimate_dataset('data.txt', 11))

    def test_unique_column_count_without_filename_hint(self):
        """9(ADDRESS_ADDITIONAL_INFO)는 2026-07-30부터 ADMINISTRATIVE_REGION과
        컬럼 수가 겹쳐 더 이상 단독 예시가 아니다(아래 test_column_count_9_is_
        ambiguous_without_filename_hint 참고) - 여전히 후보가 하나뿐인 31(BUILDING)로
        교체."""
        self.assertEqual(estimate_dataset('data.txt', 31), SourceDataset.BUILDING)

    def test_unknown_column_count_returns_none(self):
        self.assertIsNone(estimate_dataset('data.txt', 999))

    def test_unique_column_count_3_maps_to_legal_region(self):
        """법정동코드 전체자료(3컬럼) - 2026-07-30 신규."""
        self.assertEqual(estimate_dataset('data.txt', 3), SourceDataset.LEGAL_REGION)

    def test_unique_column_count_16_maps_to_detail_address(self):
        """DETAIL_ADDRESS의 실제 확정 컬럼 수는 16(source-schema-reference.md §5) -
        예전에 18로 잘못 등록돼 있던 걸 이번에 정정한 회귀 테스트
        (english-name-design-proposal.md §4)."""
        self.assertEqual(estimate_dataset('data.txt', 16), SourceDataset.DETAIL_ADDRESS)

    def test_unique_column_count_18_maps_to_english_address(self):
        """영문도로명주소DB(18컬럼) - 2026-07-30 신규. 18은 예전에 DETAIL_ADDRESS가
        잘못 차지하고 있던 컬럼 수라, 정정 후 이 값이 실제로 ENGLISH_ADDRESS를
        가리키는지 확인한다."""
        self.assertEqual(estimate_dataset('data.txt', 18), SourceDataset.ENGLISH_ADDRESS)

    def test_filename_hint_rn_prefix_maps_to_english_address(self):
        """rn_seoul.txt처럼 한글 키워드가 없는 파일명은 'rn_' 필드명 힌트로 잡아야
        한다 - 컬럼 수가 다른(우연히 컬럼 수 후보가 여러 개인) 경우에도 힌트가
        우선한다."""
        self.assertEqual(estimate_dataset('rn_seoul.txt', 18), SourceDataset.ENGLISH_ADDRESS)

    def test_column_count_9_is_ambiguous_without_filename_hint(self):
        """9는 ADDRESS_ADDITIONAL_INFO와 ADMINISTRATIVE_REGION 둘 다에 해당하는
        컬럼 수라(2026-07-30, 행정동 정보 추가) 파일명 힌트 없이는 모호해야 한다."""
        self.assertIsNone(estimate_dataset('data.csv', 9))

    def test_filename_hint_administrative_region_resolves_ambiguous_column_count(self):
        self.assertEqual(
            estimate_dataset('국가데이터처_행정동 정보_20250704.csv', 9),
            SourceDataset.ADMINISTRATIVE_REGION,
        )

    def test_filename_hint_region_mapping_takes_priority_over_legal_region(self):
        """실제로 발생한 사례(etl-architecture-proposal.md §5.11) - 파일명에
        "법정동"과 "연계정보"가 둘 다 있으면 더 구체적인 "연계정보"가 이겨야
        LEGAL_REGION으로 잘못 분류되지 않는다."""
        self.assertEqual(
            estimate_dataset('국가데이터처_법정동 연계정보_20250602.csv', 9),
            SourceDataset.REGION_MAPPING,
        )


class TabDelimitedValidationTests(TestCase):
    """법정동코드 전체자료(탭 구분자 + 헤더)가 이 프로젝트 최초로 파이프 전제를
    깨서 validate_source_file()에 탭 자동 감지를 추가했다(2026-07-30). 설계 근거:
    etl-architecture-proposal.md §5.7."""

    def _write_file(self, content_bytes):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            f.write(content_bytes)
        return path

    def test_tab_delimited_file_passes_validation(self):
        content = '법정동코드\t법정동명\t폐지여부\n1100000000\t서울특별시\t존재\n'.encode('cp949')
        path = self._write_file(content)
        try:
            result = validate_source_file(path)
        finally:
            os.remove(path)

        self.assertTrue(result.delimiter_valid)
        self.assertEqual(result.column_count, 3)

    def test_pipe_delimited_file_still_works(self):
        content = ('|'.join(['x'] * 11) + '\n').encode('cp949')
        path = self._write_file(content)
        try:
            result = validate_source_file(path)
        finally:
            os.remove(path)

        self.assertTrue(result.delimiter_valid)
        self.assertEqual(result.column_count, 11)

    def test_file_with_neither_delimiter_fails_validation(self):
        content = '그냥한줄짜리텍스트\n또다른줄\n'.encode('cp949')
        path = self._write_file(content)
        try:
            result = validate_source_file(path)
        finally:
            os.remove(path)

        self.assertFalse(result.delimiter_valid)

    def test_tab_file_uploaded_through_app_is_validated_not_failed(self):
        """실제로 겪은 사례 재현 - 법정동코드 파일을 업로드하면 검증 완료(더 이상
        검증 실패)까지 통과해야 한다."""
        content = '법정동코드\t법정동명\t폐지여부\n1100000000\t서울특별시\t존재\n'.encode('cp949')
        upload = SourceFileUpload.objects.create(
            original_filename='법정동코드 전체자료.txt',
            file=SimpleUploadedFile('법정동코드 전체자료.txt', content),
        )
        process_uploaded_file(upload)
        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATED)
        self.assertEqual(upload.source_dataset, SourceDataset.LEGAL_REGION)


class CommaDelimitedValidationTests(TestCase):
    """행정동 정보(쉼표 CSV)가 이 프로젝트 최초의 CSV 원천임을 실제 파일로 확인해서
    validate_source_file()에 쉼표 자동 감지를 추가했다(2026-07-30). 설계 근거:
    etl-architecture-proposal.md §5.10. 이 가벼운 검증은 나이브 split(',')로도
    충분하다 - 실제 파일의 따옴표 필드 문제는 처음 200줄 샘플 밖(1,582번째 줄)에서만
    나타남을 실측으로 확인했다(로더 자체는 iter_csv_rows를 따로 씀)."""

    def _write_file(self, content_bytes):
        fd, path = tempfile.mkstemp(suffix='.csv')
        with os.fdopen(fd, 'wb') as f:
            f.write(content_bytes)
        return path

    def test_comma_delimited_file_passes_validation(self):
        content = (
            '행정동번호,개정일자,연결번호,행정동코드,행정동명,배경여부,최상위행정동코드,부모행정동코드,순번\n'
            '1,2025-04-01,1,11,서울특별시,N,11,,1\n'
        ).encode('cp949')
        path = self._write_file(content)
        try:
            result = validate_source_file(path)
        finally:
            os.remove(path)

        self.assertTrue(result.delimiter_valid)
        self.assertEqual(result.column_count, 9)

    def test_tab_and_pipe_still_take_priority_over_comma(self):
        """한 파일에 쉼표가 우연히 섞여 있어도(예: 값 안의 텍스트) 파이프/탭이
        먼저 발견되면 그쪽을 구분자로 써야 한다."""
        content = 'a|b,c|d\n'.encode('cp949')
        path = self._write_file(content)
        try:
            result = validate_source_file(path)
        finally:
            os.remove(path)

        self.assertEqual(result.column_count, 3)

    def test_csv_file_uploaded_through_app_is_validated_not_failed(self):
        """실제로 겪은 사례 재현 - 행정동 정보 CSV를 업로드하면 검증 완료까지
        통과해야 한다(이전엔 '구분자를 찾을 수 없음'으로 검증 실패했었다)."""
        content = (
            '행정동번호,개정일자,연결번호,행정동코드,행정동명,배경여부,최상위행정동코드,부모행정동코드,순번\n'
            '1,2025-04-01,1,11,서울특별시,N,11,,1\n'
        ).encode('cp949')
        upload = SourceFileUpload.objects.create(
            original_filename='국가데이터처_행정동 정보_20250704.csv',
            file=SimpleUploadedFile('국가데이터처_행정동 정보_20250704.csv', content),
        )
        process_uploaded_file(upload)
        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATED)
        self.assertEqual(upload.source_dataset, SourceDataset.ADMINISTRATIVE_REGION)


class ComputeContentHashTests(TestCase):
    """설계 근거: source-file-management-design-proposal.md 후속 수정(내용 해시
    기반 중복 적재 방지)."""

    def _write_file(self, content_bytes):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            f.write(content_bytes)
        return path

    def test_same_content_produces_same_hash(self):
        path1 = self._write_file(b'1|2|3\n')
        path2 = self._write_file(b'1|2|3\n')
        try:
            self.assertEqual(compute_content_hash(path1), compute_content_hash(path2))
        finally:
            os.remove(path1)
            os.remove(path2)

    def test_different_content_produces_different_hash(self):
        path1 = self._write_file(b'1|2|3\n')
        path2 = self._write_file(b'4|5|6\n')
        try:
            self.assertNotEqual(compute_content_hash(path1), compute_content_hash(path2))
        finally:
            os.remove(path1)
            os.remove(path2)

    def test_validate_and_estimate_populates_content_hash(self):
        content = b'1|2\n'
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', content),
        )
        process_uploaded_file(upload)
        upload.refresh_from_db()
        self.assertEqual(upload.content_hash, compute_content_hash_for_bytes(content))


class PreviousSuccessfulLoadTests(TestCase):
    """SourceFileUpload.previous_successful_load - 설계 근거:
    source-file-management-design-proposal.md 후속 수정."""

    def test_none_when_no_hash(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
        )
        self.assertIsNone(upload.previous_successful_load)

    def test_none_when_hash_set_but_no_successful_real_load(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'x'),
            content_hash=compute_content_hash_for_bytes(b'x'),
        )
        SourceFileLoadRun.objects.create(
            upload=upload, is_dry_run=True, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        self.assertIsNone(upload.previous_successful_load)

    def test_finds_successful_load_across_different_upload_with_same_hash(self):
        """재업로드(다른 SourceFileUpload 행, 같은 내용) 시나리오 - content_hash가
        같으면 자기 자신이 아닌 다른 업로드의 실적재 이력도 찾아야 한다."""
        content = b'1|2\n'
        first_upload = SourceFileUpload.objects.create(
            original_filename='v1.txt', file=SimpleUploadedFile('v1.txt', content),
            content_hash=compute_content_hash_for_bytes(content),
        )
        run = SourceFileLoadRun.objects.create(
            upload=first_upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        second_upload = SourceFileUpload.objects.create(
            original_filename='v2_reupload.txt', file=SimpleUploadedFile('v2_reupload.txt', content),
            content_hash=compute_content_hash_for_bytes(content),
        )
        self.assertEqual(second_upload.previous_successful_load, run)


class OrphanDetectionTests(TestCase):
    def setUp(self):
        self.upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1' * 1024),
            source_dataset=SourceDataset.ROAD_NAME,
        )

    def test_not_orphaned_when_just_started(self):
        run = SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.RUNNING,
            started_at=timezone.now(),
        )
        self.assertFalse(run.is_possibly_orphaned)

    def test_orphaned_when_running_past_threshold(self):
        run = SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.RUNNING,
            started_at=timezone.now() - timedelta(seconds=700),
        )
        self.assertTrue(run.is_possibly_orphaned)

    def test_not_orphaned_when_status_is_terminal(self):
        run = SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now() - timedelta(seconds=10000),
            finished_at=timezone.now(),
        )
        self.assertFalse(run.is_possibly_orphaned)


class SuspiciouslyEmptyRunDetectionTests(TestCase):
    """읽은 행이 0건인데 상태가 SUCCESS인 경우 - 실제로 컬럼 수가 다른 엉뚱한
    데이터셋 파일을 업로드했을 때 전량 스킵되고도 "성공"으로 표시되던 문제
    (2026-07-29 발견, source-file-management-design-proposal.md 후속 수정)."""

    def setUp(self):
        self.upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1' * 1024),
            source_dataset=SourceDataset.ADDRESS,
        )

    def test_success_with_zero_reads_is_suspiciously_empty(self):
        run = SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(), read_count=0,
        )
        self.assertTrue(run.is_suspiciously_empty)

    def test_success_with_reads_is_not_suspiciously_empty(self):
        run = SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
            read_count=100, created_count=100,
        )
        self.assertFalse(run.is_suspiciously_empty)

    def test_failed_with_zero_reads_is_not_suspiciously_empty(self):
        """FAILED는 이미 danger 배지로 따로 표시되니 이 신호까지 겹칠 필요가 없다."""
        run = SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.FAILED,
            started_at=timezone.now(), finished_at=timezone.now(), read_count=0,
        )
        self.assertFalse(run.is_suspiciously_empty)

    def test_running_with_zero_reads_is_not_suspiciously_empty(self):
        """아직 실행 중이라 읽음이 0인 건 당연하다 - 진행 중 상태는 대상이 아니다."""
        run = SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.RUNNING,
            started_at=timezone.now(), read_count=0,
        )
        self.assertFalse(run.is_suspiciously_empty)


class ViewSmokeTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_upload_list_view(self):
        response = self.client.get('/source-files/')
        self.assertEqual(response.status_code, 200)

    def test_upload_list_view_with_status_filter(self):
        response = self.client.get('/source-files/?status=UPLOADED')
        self.assertEqual(response.status_code, 200)

    def test_upload_form_get(self):
        response = self.client.get('/source-files/upload/')
        self.assertEqual(response.status_code, 200)

    def test_upload_form_post_creates_and_validates_upload(self):
        content = ('|'.join(['x'] * 11) + '\n').encode('cp949')
        response = self.client.post('/source-files/upload/', {
            'file': SimpleUploadedFile('주소_변동분.txt', content),
        })

        self.assertEqual(SourceFileUpload.objects.count(), 1)
        upload = SourceFileUpload.objects.first()
        self.assertEqual(upload.status, UploadStatus.VALIDATED)
        self.assertEqual(upload.source_dataset, SourceDataset.ADDRESS)
        self.assertRedirects(response, f'/source-files/{upload.pk}/')

    def test_upload_detail_view(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )
        response = self.client.get(f'/source-files/{upload.pk}/')
        self.assertEqual(response.status_code, 200)

    def test_upload_detail_view_shows_failure_reason_when_present(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            status=UploadStatus.VALIDATION_FAILED, validation_error='구분자(|)를 찾을 수 없음',
        )
        response = self.client.get(f'/source-files/{upload.pk}/')
        self.assertContains(response, '실패 사유')
        self.assertContains(response, '구분자(|)를 찾을 수 없음')

    def test_upload_detail_view_hides_failure_reason_row_when_absent(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            status=UploadStatus.VALIDATED,
        )
        response = self.client.get(f'/source-files/{upload.pk}/')
        self.assertNotContains(response, '실패 사유')

    def test_confirm_dataset_view(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            estimated_dataset=SourceDataset.ROAD_NAME, source_dataset=SourceDataset.ROAD_NAME,
        )
        self.client.post(f'/source-files/{upload.pk}/confirm-dataset/', {
            'source_dataset': SourceDataset.ADDRESS,
        })

        upload.refresh_from_db()
        self.assertEqual(upload.source_dataset, SourceDataset.ADDRESS)
        self.assertEqual(upload.estimated_dataset, SourceDataset.ROAD_NAME)
        self.assertTrue(upload.is_dataset_confirmed)

    @patch('source_data.services.subprocess.Popen')
    def test_trigger_run_view_starts_run_without_real_subprocess(self, mock_popen):
        mock_popen.return_value.pid = 12345
        upload = SourceFileUpload.objects.create(
            original_filename='road.txt', file=SimpleUploadedFile('road.txt', b'1|2\n'),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.VALIDATED,
        )

        self.client.post(f'/source-files/{upload.pk}/run/', {'dry_run': '1'})

        self.assertEqual(SourceFileLoadRun.objects.count(), 1)
        run = SourceFileLoadRun.objects.first()
        self.assertTrue(run.is_dry_run)
        self.assertEqual(run.status, RunStatus.RUNNING)
        mock_popen.assert_called_once()
        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.VALIDATED)  # dry-run이라 안 바뀜

    @patch('source_data.services.subprocess.Popen')
    def test_trigger_run_real_load_transitions_upload_to_loading(self, mock_popen):
        mock_popen.return_value.pid = 12345
        upload = SourceFileUpload.objects.create(
            original_filename='road.txt', file=SimpleUploadedFile('road.txt', b'1|2\n'),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.VALIDATED,
        )

        self.client.post(f'/source-files/{upload.pk}/run/', {'dry_run': '0'})

        upload.refresh_from_db()
        self.assertEqual(upload.status, UploadStatus.LOADING)

    @patch('source_data.services.subprocess.Popen')
    def test_trigger_run_blocks_real_load_of_already_loaded_content(self, mock_popen):
        """설계 근거: source-file-management-design-proposal.md 후속 수정(내용 해시
        기반 중복 적재 방지). 같은 content_hash를 가진 "다른" 업로드 행(재업로드를
        재현)이 이미 실적재 성공했으면, 이 업로드의 실적재는 기본적으로 차단돼야
        한다 - dry-run은 영향받지 않는다."""
        mock_popen.return_value.pid = 12345
        content = b'1|2\n'
        first_upload = SourceFileUpload.objects.create(
            original_filename='road_v1.txt', file=SimpleUploadedFile('road_v1.txt', content),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.LOADED,
            content_hash=compute_content_hash_for_bytes(content),
        )
        SourceFileLoadRun.objects.create(
            upload=first_upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        second_upload = SourceFileUpload.objects.create(
            original_filename='road_v2_reupload.txt', file=SimpleUploadedFile('road_v2_reupload.txt', content),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.VALIDATED,
            content_hash=compute_content_hash_for_bytes(content),
        )

        response = self.client.post(f'/source-files/{second_upload.pk}/run/', {'dry_run': '0'}, follow=True)

        self.assertContains(response, '이미 성공적으로 적재된 적이 있다')
        self.assertContains(response, 'road_v1.txt')
        second_upload.refresh_from_db()
        self.assertEqual(second_upload.status, UploadStatus.VALIDATED)  # LOADING으로 안 바뀜
        mock_popen.assert_not_called()

    @patch('source_data.services.subprocess.Popen')
    def test_trigger_run_force_bypasses_duplicate_block(self, mock_popen):
        mock_popen.return_value.pid = 12345
        content = b'1|2\n'
        first_upload = SourceFileUpload.objects.create(
            original_filename='road_v1.txt', file=SimpleUploadedFile('road_v1.txt', content),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.LOADED,
            content_hash=compute_content_hash_for_bytes(content),
        )
        SourceFileLoadRun.objects.create(
            upload=first_upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        second_upload = SourceFileUpload.objects.create(
            original_filename='road_v2_reupload.txt', file=SimpleUploadedFile('road_v2_reupload.txt', content),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.VALIDATED,
            content_hash=compute_content_hash_for_bytes(content),
        )

        self.client.post(f'/source-files/{second_upload.pk}/run/', {'dry_run': '0', 'force': '1'})

        second_upload.refresh_from_db()
        self.assertEqual(second_upload.status, UploadStatus.LOADING)
        mock_popen.assert_called_once()

    @patch('source_data.services.subprocess.Popen')
    def test_trigger_run_dry_run_not_blocked_by_previous_successful_load(self, mock_popen):
        mock_popen.return_value.pid = 12345
        content = b'1|2\n'
        first_upload = SourceFileUpload.objects.create(
            original_filename='road_v1.txt', file=SimpleUploadedFile('road_v1.txt', content),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.LOADED,
            content_hash=compute_content_hash_for_bytes(content),
        )
        SourceFileLoadRun.objects.create(
            upload=first_upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        second_upload = SourceFileUpload.objects.create(
            original_filename='road_v2_reupload.txt', file=SimpleUploadedFile('road_v2_reupload.txt', content),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.VALIDATED,
            content_hash=compute_content_hash_for_bytes(content),
        )

        self.client.post(f'/source-files/{second_upload.pk}/run/', {'dry_run': '1'})

        self.assertEqual(SourceFileLoadRun.objects.filter(upload=second_upload).count(), 1)
        mock_popen.assert_called_once()

    def test_upload_detail_shows_previous_successful_load_notice(self):
        content = b'1|2\n'
        first_upload = SourceFileUpload.objects.create(
            original_filename='road_v1.txt', file=SimpleUploadedFile('road_v1.txt', content),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.LOADED,
            content_hash=compute_content_hash_for_bytes(content),
        )
        SourceFileLoadRun.objects.create(
            upload=first_upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        second_upload = SourceFileUpload.objects.create(
            original_filename='road_v2_reupload.txt', file=SimpleUploadedFile('road_v2_reupload.txt', content),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.VALIDATED,
            content_hash=compute_content_hash_for_bytes(content),
        )

        response = self.client.get(f'/source-files/{second_upload.pk}/')

        self.assertContains(response, '이미 적재된 적이 있습니다')
        self.assertContains(response, '강제 재적재')

    def test_upload_detail_shows_trigger_form_again_after_loaded(self):
        """2026-07-30 버그 수정: 예전엔 status == 'VALIDATED'일 때만 실행 폼을
        보여줘서, 한 번 실행해 LOADED가 되면 재실행 버튼이 화면에서 영영
        사라졌다. can_trigger_run으로 바뀐 뒤엔 LOADED/LOAD_FAILED에서도
        폼이 다시 보여야 한다."""
        for status in (UploadStatus.LOADED, UploadStatus.LOAD_FAILED):
            upload = SourceFileUpload.objects.create(
                original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
                source_dataset=SourceDataset.ROAD_NAME, status=status,
            )
            response = self.client.get(f'/source-files/{upload.pk}/')
            self.assertContains(response, 'Dry-run 실행', msg_prefix=f'status={status}')
            self.assertContains(response, '실제 적재 실행', msg_prefix=f'status={status}')

    def test_upload_detail_hides_trigger_form_while_loading_or_validating(self):
        for status in (UploadStatus.VALIDATING, UploadStatus.LOADING):
            upload = SourceFileUpload.objects.create(
                original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
                source_dataset=SourceDataset.ROAD_NAME, status=status,
            )
            response = self.client.get(f'/source-files/{upload.pk}/')
            self.assertNotContains(response, 'Dry-run 실행', msg_prefix=f'status={status}')
            self.assertContains(response, '검증/적재가 진행 중일 때는 실행할 수 없습니다', msg_prefix=f'status={status}')

    def test_trigger_run_without_loader_shows_error(self):
        """DETAIL_ADDRESS에 load_detail_address_data가 연결되면서(2026-07-30)
        SourceDataset 8개 값 전부가 로더를 갖게 됐다 - "로더 없는 확정 데이터셋"
        예시가 더 이상 존재하지 않는다. 데이터셋 미확정 상태(source_dataset='',
        `has_loader`가 실제로 False가 되는 유일한 남은 실제 상태)로 교체했다."""
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            source_dataset='', status=UploadStatus.VALIDATED,
        )

        self.client.post(f'/source-files/{upload.pk}/run/', {'dry_run': '1'})

        self.assertEqual(SourceFileLoadRun.objects.count(), 0)

    def test_status_fragment_view(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )
        response = self.client.get(f'/source-files/{upload.pk}/status-fragment/')
        self.assertEqual(response.status_code, 200)


class DeleteUploadViewTests(TestCase):
    """원천파일 삭제 기능. 설계 근거: doc/design/source-file-management-design-proposal.md
    후속 수정("원천파일 삭제 기능 신규 추가") - 사용자가 실제로 잘못 올린
    202606_도로명주소 한글_전체분.zip을 지우고 싶다고 요청해서 추가됐다."""

    def setUp(self):
        self.client = Client()

    def test_delete_removes_upload_and_file(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            status=UploadStatus.VALIDATED,
        )
        path = upload.file.path

        response = self.client.post(f'/source-files/{upload.pk}/delete/')

        self.assertRedirects(response, '/source-files/')
        self.assertFalse(SourceFileUpload.objects.filter(pk=upload.pk).exists())
        self.assertFalse(os.path.exists(path))

    def test_delete_parent_zip_cascades_to_children_and_their_files(self):
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'x'),
            is_archive=True, status=UploadStatus.VALIDATED,
        )
        child = SourceFileUpload.objects.create(
            original_filename='주소_변동분.txt', file=SimpleUploadedFile('a.txt', b'1|2\n'),
            parent_upload=parent, status=UploadStatus.VALIDATED,
        )
        parent_path, child_path = parent.file.path, child.file.path

        response = self.client.post(f'/source-files/{parent.pk}/delete/')

        self.assertRedirects(response, '/source-files/')
        self.assertFalse(SourceFileUpload.objects.filter(pk=parent.pk).exists())
        self.assertFalse(SourceFileUpload.objects.filter(pk=child.pk).exists())
        self.assertFalse(os.path.exists(parent_path))
        self.assertFalse(os.path.exists(child_path))

    def test_delete_blocked_while_validating(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            status=UploadStatus.VALIDATING,
        )

        response = self.client.post(f'/source-files/{upload.pk}/delete/')

        self.assertRedirects(response, f'/source-files/{upload.pk}/')
        self.assertTrue(SourceFileUpload.objects.filter(pk=upload.pk).exists())

    def test_delete_blocked_while_loading(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            status=UploadStatus.LOADING,
        )

        response = self.client.post(f'/source-files/{upload.pk}/delete/')

        self.assertRedirects(response, f'/source-files/{upload.pk}/')
        self.assertTrue(SourceFileUpload.objects.filter(pk=upload.pk).exists())

    def test_delete_allowed_after_successful_load(self):
        """적재까지 끝난 뒤에도 삭제할 수 있어야 한다 - SourceFileUpload는 Address 등
        도메인 모델을 참조하는 FK가 없어 이미 적재된 데이터에 영향이 없다."""
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            status=UploadStatus.LOADED,
        )

        response = self.client.post(f'/source-files/{upload.pk}/delete/')

        self.assertRedirects(response, '/source-files/')
        self.assertFalse(SourceFileUpload.objects.filter(pk=upload.pk).exists())

    def test_get_request_not_allowed(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            status=UploadStatus.VALIDATED,
        )

        response = self.client.get(f'/source-files/{upload.pk}/delete/')

        self.assertEqual(response.status_code, 405)
        self.assertTrue(SourceFileUpload.objects.filter(pk=upload.pk).exists())

    def test_delete_button_shown_on_list_and_detail_pages(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
            status=UploadStatus.VALIDATED,
        )

        list_response = self.client.get('/source-files/')
        detail_response = self.client.get(f'/source-files/{upload.pk}/')

        self.assertContains(list_response, f'/source-files/{upload.pk}/delete/')
        self.assertContains(detail_response, f'/source-files/{upload.pk}/delete/')


class UploadStatusBadgeTests(TestCase):
    """UploadStatus(7종) 배지 매핑. 설계 근거:
    doc/frontend-ui-ux/ui-design-system-proposal.md §4.3, templates/components/_upload_status_badge.html.
    공유 파셜(templates/components/)을 쓰므로 dashboard의 RunStatus 배지 파셜과 같은 원본
    HTML을 재사용한다 - 색상 클래스 문자열은 두 앱에서 동일하다."""

    def setUp(self):
        self.client = Client()

    def _make_upload(self, status):
        return SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'), status=status,
        )

    def _status_badge_class(self, status):
        upload = self._make_upload(status)
        response = self.client.get(f'/source-files/{upload.pk}/')
        return response

    def test_uploaded_gets_neutral_badge(self):
        response = self._status_badge_class(UploadStatus.UPLOADED)
        self.assertContains(response, 'bg-border text-muted">업로드됨')

    def test_validating_gets_progress_badge(self):
        response = self._status_badge_class(UploadStatus.VALIDATING)
        self.assertContains(response, 'bg-border text-muted')
        self.assertContains(response, 'animate-spin')
        self.assertContains(response, '검증 중')

    def test_validated_gets_success_badge(self):
        response = self._status_badge_class(UploadStatus.VALIDATED)
        self.assertContains(response, 'bg-success-bg text-success-ink">검증 완료')

    def test_validation_failed_gets_danger_badge(self):
        response = self._status_badge_class(UploadStatus.VALIDATION_FAILED)
        self.assertContains(response, 'bg-danger-bg text-danger-ink">검증 실패')

    def test_loading_gets_progress_badge(self):
        response = self._status_badge_class(UploadStatus.LOADING)
        self.assertContains(response, 'bg-border text-muted')
        self.assertContains(response, 'animate-spin')
        self.assertContains(response, '적재 중')

    def test_loaded_gets_loaded_badge_distinct_from_validated(self):
        """LOADED는 VALIDATED와 같은 초록(success) 배지가 아니라 별도 색(primary
        톤)이어야 한다 - 49건짜리 추출 파일 목록에서 실제 적재 여부를 구분하기
        위한 후속 수정(2026-07-29)."""
        response = self._status_badge_class(UploadStatus.LOADED)
        self.assertContains(response, 'bg-primary/10 text-primary">적재 완료')
        self.assertNotContains(response, 'bg-success-bg text-success-ink">적재 완료')

    def test_load_failed_gets_danger_badge(self):
        response = self._status_badge_class(UploadStatus.LOAD_FAILED)
        self.assertContains(response, 'bg-danger-bg text-danger-ink">적재 실패')

    def test_orphaned_upload_gets_warning_badge_separate_from_danger(self):
        upload = self._make_upload(UploadStatus.LOADING)
        SourceFileLoadRun.objects.create(
            upload=upload, is_dry_run=False, status=RunStatus.RUNNING,
            started_at=timezone.now() - timedelta(seconds=700),
        )
        response = self.client.get(f'/source-files/{upload.pk}/')
        self.assertContains(response, 'bg-warning-bg text-warning-ink')
        self.assertContains(response, '응답없음(추정)')
        self.assertNotContains(response, 'bg-danger-bg text-danger-ink')

    def test_upload_list_uses_same_badge_partial(self):
        self._make_upload(UploadStatus.LOADED)
        response = self.client.get('/source-files/')
        self.assertContains(response, 'bg-primary/10 text-primary">적재 완료')


class RunHistoryBadgeTests(TestCase):
    """실행 이력 표(_run_history_fragment.html)가 dashboard와 같은
    _run_status_badge.html 파셜을 쓰는지 확인. 이 표는 2026-07-29 후속 수정으로
    upload_detail.html의 정적 렌더가 아니라 htmx로 별도 조회하는 조각이 됐으므로,
    그 조각 엔드포인트를 직접 호출해서 검증한다(status_fragment 테스트와 동일 패턴)."""

    def setUp(self):
        self.client = Client()
        self.upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )

    def test_success_run_shown_with_success_badge(self):
        SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
            read_count=10, created_count=10,
        )
        response = self.client.get(f'/source-files/{self.upload.pk}/run-history-fragment/')
        self.assertContains(response, 'bg-success-bg text-success-ink">성공')
        self.assertNotContains(response, '처리된 행 없음')

    def test_success_with_zero_reads_shown_with_extra_warning_badge(self):
        """실제로 겪은 사례(컬럼 수가 다른 파일을 잘못된 데이터셋으로 확정해 전량
        스킵됨) - "성공" 배지는 그대로 두되 경고 배지를 추가로 보여줘야 한다."""
        SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(), read_count=0,
        )
        response = self.client.get(f'/source-files/{self.upload.pk}/run-history-fragment/')
        self.assertContains(response, 'bg-success-bg text-success-ink">성공')
        self.assertContains(response, 'bg-warning-bg text-warning-ink')
        self.assertContains(response, '처리된 행 없음')

    def test_failed_run_shown_with_danger_badge(self):
        SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.FAILED,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        response = self.client.get(f'/source-files/{self.upload.pk}/run-history-fragment/')
        self.assertContains(response, 'bg-danger-bg text-danger-ink">실패')

    def test_upload_detail_page_defers_history_to_htmx_fragment(self):
        """정적 페이지 응답 자체엔 실행 이력 행이 없고, 조각을 불러오는 hx-get만
        있어야 한다 - 페이지 최초 로드 시점에 멈춰 있던 예전 문제(성공/실패해도
        새로고침 전까진 "실행 중"으로 보이던 것)의 재발을 막는 회귀 테스트."""
        SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.RUNNING, started_at=timezone.now(),
        )
        response = self.client.get(f'/source-files/{self.upload.pk}/')
        self.assertContains(response, 'run-history-fragment/')
        self.assertNotContains(response, '실행 중')


class RunHistoryFragmentAutoRefreshTests(TestCase):
    """실행 이력 조각 자체가 실행 중일 때만 자기 자신을 다시 불러오는지 확인
    (status_fragment와 동일한 자기-재기동 조건)."""

    def setUp(self):
        self.client = Client()
        self.upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )

    def test_polls_again_while_running(self):
        SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.RUNNING, started_at=timezone.now(),
        )
        response = self.client.get(f'/source-files/{self.upload.pk}/run-history-fragment/')
        self.assertContains(response, 'hx-get="/source-files/%d/run-history-fragment/"' % self.upload.pk)

    def test_stops_polling_once_terminal(self):
        SourceFileLoadRun.objects.create(
            upload=self.upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        response = self.client.get(f'/source-files/{self.upload.pk}/run-history-fragment/')
        self.assertNotContains(response, 'hx-get')


class PollingIndicatorAndParentChildDisplayTests(TestCase):
    """htmx 폴링 표시(§3, dashboard와 일관) + zip 부모-자식 관계 시각 구분(요청 3번).
    설계 근거: ui-design-system-proposal.md §4.3."""

    def setUp(self):
        self.client = Client()

    def test_status_fragment_shows_polling_indicator_when_running(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )
        SourceFileLoadRun.objects.create(
            upload=upload, is_dry_run=False, status=RunStatus.RUNNING, started_at=timezone.now(),
        )
        response = self.client.get(f'/source-files/{upload.pk}/status-fragment/')
        self.assertContains(response, '자동 갱신 중')

    def test_status_fragment_no_polling_indicator_when_terminal(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )
        SourceFileLoadRun.objects.create(
            upload=upload, is_dry_run=False, status=RunStatus.SUCCESS,
            started_at=timezone.now(), finished_at=timezone.now(),
        )
        response = self.client.get(f'/source-files/{upload.pk}/status-fragment/')
        self.assertNotContains(response, '자동 갱신 중')

    def test_parent_detail_page_shows_child_with_tree_marker(self):
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'PK\x03\x04'),
            is_archive=True,
        )
        SourceFileUpload.objects.create(
            original_filename='child.txt', file=SimpleUploadedFile('child.txt', b'1|2\n'),
            parent_upload=parent,
        )
        response = self.client.get(f'/source-files/{parent.pk}/')
        self.assertContains(response, '↳')
        self.assertContains(response, 'child.txt')

    def test_parent_detail_page_shows_loaded_children_summary(self):
        """부모 zip의 status 자체는 계속 VALIDATED로 고정돼 있어도, 자식 중 일부가
        적재 완료됐으면 화면에서 알 수 있어야 한다(2026-07-29 사용자 발견)."""
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'PK\x03\x04'),
            is_archive=True, status=UploadStatus.VALIDATED,
        )
        SourceFileUpload.objects.create(
            original_filename='loaded.txt', file=SimpleUploadedFile('loaded.txt', b'1|2\n'),
            parent_upload=parent, status=UploadStatus.LOADED,
        )
        SourceFileUpload.objects.create(
            original_filename='pending.txt', file=SimpleUploadedFile('pending.txt', b'1|2\n'),
            parent_upload=parent, status=UploadStatus.VALIDATED,
        )
        response = self.client.get(f'/source-files/{parent.pk}/')
        self.assertContains(response, '1건 적재 완료')

    def test_parent_detail_page_hides_loaded_summary_when_nothing_loaded(self):
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'PK\x03\x04'),
            is_archive=True, status=UploadStatus.VALIDATED,
        )
        SourceFileUpload.objects.create(
            original_filename='pending.txt', file=SimpleUploadedFile('pending.txt', b'1|2\n'),
            parent_upload=parent, status=UploadStatus.VALIDATED,
        )
        response = self.client.get(f'/source-files/{parent.pk}/')
        self.assertNotContains(response, '건 적재 완료')

    def test_list_page_shows_loaded_ratio_badge_for_zip_with_loaded_children(self):
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'PK\x03\x04'),
            is_archive=True, status=UploadStatus.VALIDATED,
        )
        SourceFileUpload.objects.create(
            original_filename='loaded.txt', file=SimpleUploadedFile('loaded.txt', b'1|2\n'),
            parent_upload=parent, status=UploadStatus.LOADED,
        )
        SourceFileUpload.objects.create(
            original_filename='pending.txt', file=SimpleUploadedFile('pending.txt', b'1|2\n'),
            parent_upload=parent, status=UploadStatus.VALIDATED,
        )
        response = self.client.get('/source-files/')
        self.assertContains(response, '1/2 적재')
        self.assertContains(response, 'bg-primary/10 text-primary')

    def test_list_page_shows_muted_ratio_badge_when_nothing_loaded(self):
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'PK\x03\x04'),
            is_archive=True, status=UploadStatus.VALIDATED,
        )
        SourceFileUpload.objects.create(
            original_filename='pending.txt', file=SimpleUploadedFile('pending.txt', b'1|2\n'),
            parent_upload=parent, status=UploadStatus.VALIDATED,
        )
        response = self.client.get('/source-files/')
        self.assertContains(response, '0/1 적재')

    def test_list_page_no_ratio_badge_for_standalone_file(self):
        """상태 필터 드롭다운 자체에 "적재 중/적재 완료/적재 실패" 옵션이 항상 있어서
        '적재' 단어 자체는 이 화면에 늘 존재한다 - 새로 추가한 비율 배지만 콕 집어
        확인해야 한다(그 배지에만 있는 ml-1 클래스로 식별)."""
        SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )
        response = self.client.get('/source-files/')
        self.assertNotContains(response, 'ml-1')

    def test_child_detail_page_links_back_to_parent(self):
        parent = SourceFileUpload.objects.create(
            original_filename='batch.zip', file=SimpleUploadedFile('batch.zip', b'PK\x03\x04'),
            is_archive=True,
        )
        child = SourceFileUpload.objects.create(
            original_filename='child.txt', file=SimpleUploadedFile('child.txt', b'1|2\n'),
            parent_upload=parent,
        )
        response = self.client.get(f'/source-files/{child.pk}/')
        self.assertContains(response, '상위 압축파일')
        self.assertContains(response, 'batch.zip')

    def test_upload_without_parent_shows_no_parent_breadcrumb(self):
        upload = SourceFileUpload.objects.create(
            original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        )
        response = self.client.get(f'/source-files/{upload.pk}/')
        self.assertNotContains(response, '상위 압축파일')
