from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from address.models import EmdDivision, LegalRegion, RegionLevel, RoadName, RoadSegment
from source_data.models import RunStatus, SourceDataset, SourceFileLoadRun, SourceFileUpload
from theDataModeling_Address.test_utils import MediaIsolatedTestCase as TestCase

from .services import get_model_summary, is_any_run_active


def _make_upload(source_dataset):
    return SourceFileUpload.objects.create(
        original_filename='x.txt', file=SimpleUploadedFile('x.txt', b'1|2\n'),
        source_dataset=source_dataset,
    )


def _make_run(source_dataset, status, is_dry_run, finished_at):
    upload = _make_upload(source_dataset)
    return SourceFileLoadRun.objects.create(
        upload=upload, is_dry_run=is_dry_run, status=status,
        started_at=timezone.now() - timedelta(minutes=5), finished_at=finished_at,
    )


class GetModelSummaryTests(TestCase):
    def test_administrative_region_is_operational(self):
        """2026-07-30 - 국가데이터처 행정동 정보 CSV로 원천이 처음 확보되고
        로더까지 연결되면서 '데이터셋 매핑 없음'에서 '정상 운영'으로 바뀌었다."""
        summary = {row.model_label: row for row in get_model_summary()}
        admin_row = summary['행정동(AdministrativeRegion)']

        self.assertEqual(admin_row.source_status, '정상 운영')

    def test_region_mapping_is_operational(self):
        """2026-07-30 - 국가데이터처 법정동-행정동 연계정보 CSV로 RegionMapping의
        원천이 처음 확보되면서(§17) 이 프로젝트의 10개 도메인 모델 전부가
        '정상 운영' 상태가 됐다 - 'no_dataset_mapping' 상태를 실제로 쓰는 모델이
        이제 하나도 없다(그래도 SOURCE_STATUS_LABELS/템플릿에서 이 키 자체는 남겨
        둔다 - 앞으로 원천 없이 새 모델이 또 추가될 수 있는, 구조적으로 여전히
        유효한 상태이지 RunStatus.PENDING류의 죽은 값이 아니다)."""
        summary = {row.model_label: row for row in get_model_summary()}
        mapping_row = summary['법정동-행정동 매핑(RegionMapping)']

        self.assertEqual(mapping_row.source_status, '정상 운영')

    def test_previously_stale_models_now_operational(self):
        """Step 10(2026-07-29) 작성 당시 LegalRegion/Building은 "원천 미확보",
        AddressJibun은 "로더 미구현(원천 확보)", AddressAdditionalInfo는 "로더 있음
        (UI 실행 차단)"이었다 - 이후 세션들에서 4개 전부 실제로 로더 연결+세종 실데이터
        적재까지 끝났는데도 MODEL_ROWS가 갱신되지 않고 있던 걸 DetailAddress 로더
        추가 때 발견해 2026-07-30에 4개 다 'operational'로 갱신했다(services.py
        MODEL_ROWS 주석 참고). 빈 테스트 DB에서도 total_count=0인 채로 'operational'
        텍스트가 나와야 한다 - RoadName/Address 등 기존 'operational' 모델과 동일."""
        summary = {row.model_label: row for row in get_model_summary()}
        for label in ['법정동(LegalRegion)', '건물(Building)', '지번(AddressJibun)', '부가정보(AddressAdditionalInfo)']:
            self.assertEqual(summary[label].source_status, '정상 운영')
            self.assertEqual(summary[label].total_count, 0)

    def test_detail_address_is_operational_since_loader_added(self):
        """load_detail_address_data가 연결되고 실제 세종 16,702건이 적재되면서
        (2026-07-30) DetailAddress는 더 이상 "원천 미확보"가 아니다 - MODEL_ROWS의
        status_key를 'operational'로 갱신했다(dashboard/services.py). status_status는
        실행 시점 실제 행 수와 무관한 코드 상수라(get_model_summary 자체 주석 참고)
        빈 테스트 DB에서도 total_count=0인 채로 'operational' 텍스트가 나와야 한다 -
        RoadName/Address 등 다른 'operational' 모델과 동일한 동작."""
        summary = {row.model_label: row for row in get_model_summary()}
        row = summary['상세주소(DetailAddress)']
        self.assertEqual(row.source_status, '정상 운영')
        self.assertEqual(row.total_count, 0)

    def test_active_inactive_split(self):
        LegalRegion.objects.create(code='1100000000', name='서울특별시', level=RegionLevel.SIDO)
        LegalRegion.objects.create(
            code='1200000000', name='폐지시', level=RegionLevel.SIDO, is_active=False,
        )

        summary = {row.model_label: row for row in get_model_summary()}
        row = summary['법정동(LegalRegion)']

        self.assertEqual(row.total_count, 2)
        self.assertEqual(row.active_count, 1)
        self.assertEqual(row.inactive_count, 1)

    def test_model_without_is_active_reports_none(self):
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        RoadSegment.objects.create(road_name=road, segment_no='01', emd_division=EmdDivision.DONG)

        summary = {row.model_label: row for row in get_model_summary()}
        row = summary['도로명 구간(RoadSegment)']

        self.assertEqual(row.total_count, 1)
        self.assertIsNone(row.active_count)
        self.assertIsNone(row.inactive_count)

    def test_latest_loaded_at_only_counts_successful_non_dry_run(self):
        now = timezone.now()
        _make_run(SourceDataset.ROAD_NAME, RunStatus.FAILED, False, now)
        _make_run(SourceDataset.ROAD_NAME, RunStatus.SUCCESS, True, now)  # dry-run 제외
        expected = now - timedelta(days=1)
        _make_run(SourceDataset.ROAD_NAME, RunStatus.SUCCESS, False, expected)

        summary = {row.model_label: row for row in get_model_summary()}
        self.assertEqual(summary['도로명(RoadName)'].latest_loaded_at, expected)

    def test_latest_loaded_at_takes_max_across_multiple_datasets(self):
        older = timezone.now() - timedelta(days=5)
        newer = timezone.now() - timedelta(days=1)
        _make_run(SourceDataset.ADDRESS_JIBUN_REPRESENTATIVE, RunStatus.SUCCESS, False, older)
        _make_run(SourceDataset.ADDRESS_JIBUN_RELATED, RunStatus.SUCCESS, False, newer)

        summary = {row.model_label: row for row in get_model_summary()}
        self.assertEqual(summary['지번(AddressJibun)'].latest_loaded_at, newer)

    def test_address_additional_info_latest_loaded_at_aggregation_works(self):
        """AddressAdditionalInfo도 이제 정식 로더(load_address_additional_info_data)를
        갖지만(2026-07-30, test_previously_stale_models_now_operational 참고), 여전히
        source_data 파이프라인 밖(load_address_data의 --additional-info-file 동반 인자
        경로)에서 적재될 수 있어 latest_loaded_at이 항상 반영되지는 않는다(§1.4의
        알려진 한계, _dashboard_body.html의 각주 참고) - 그와 별개로, SourceFileLoadRun이
        실제로 생성된 경우엔 집계 쿼리 자체가 정상 동작하는지를 검증한다."""
        finished = timezone.now()
        _make_run(SourceDataset.ADDRESS_ADDITIONAL_INFO, RunStatus.SUCCESS, False, finished)

        summary = {row.model_label: row for row in get_model_summary()}
        row = summary['부가정보(AddressAdditionalInfo)']

        self.assertEqual(row.latest_loaded_at, finished)


class IsAnyRunActiveTests(TestCase):
    def test_false_when_no_runs(self):
        self.assertFalse(is_any_run_active())

    def test_true_when_a_run_is_running(self):
        _make_run(SourceDataset.ROAD_NAME, RunStatus.RUNNING, False, None)
        self.assertTrue(is_any_run_active())

    def test_false_when_runs_are_terminal(self):
        _make_run(SourceDataset.ROAD_NAME, RunStatus.SUCCESS, False, timezone.now())
        _make_run(SourceDataset.ROAD_NAME, RunStatus.FAILED, False, timezone.now())
        self.assertFalse(is_any_run_active())


class ViewSmokeTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_index_view(self):
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '모델별 데이터 현황')
        self.assertContains(response, 'ETL 실행 로그')

    def test_status_fragment_polls_when_run_active(self):
        _make_run(SourceDataset.ROAD_NAME, RunStatus.RUNNING, False, None)
        response = self.client.get('/dashboard/status-fragment/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'hx-trigger="load delay:3s"')

    def test_status_fragment_does_not_poll_when_idle(self):
        response = self.client.get('/dashboard/status-fragment/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'hx-trigger="load delay:3s"')

    def test_run_detail_view(self):
        run = _make_run(SourceDataset.ROAD_NAME, RunStatus.SUCCESS, False, timezone.now())
        response = self.client.get(f'/dashboard/runs/{run.pk}/')
        self.assertEqual(response.status_code, 200)

    def test_run_detail_view_404_for_missing_run(self):
        response = self.client.get('/dashboard/runs/999999/')
        self.assertEqual(response.status_code, 404)

    def test_run_log_download_returns_file_content(self):
        run = _make_run(SourceDataset.ROAD_NAME, RunStatus.SUCCESS, False, timezone.now())
        run.log_file.save('run.log', SimpleUploadedFile('run.log', b'hello log'), save=True)

        response = self.client.get(f'/dashboard/runs/{run.pk}/log-download/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), b'hello log')

    def test_run_log_download_404_without_log_file(self):
        run = _make_run(SourceDataset.ROAD_NAME, RunStatus.SUCCESS, False, timezone.now())
        response = self.client.get(f'/dashboard/runs/{run.pk}/log-download/')
        self.assertEqual(response.status_code, 404)

    def test_pagination_second_page(self):
        for _ in range(25):
            _make_run(SourceDataset.ROAD_NAME, RunStatus.SUCCESS, False, timezone.now())

        response = self.client.get('/dashboard/?page=2')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['runs']), 5)


class BadgeRenderingTests(TestCase):
    """상태 배지 시각 정비. 설계 근거: doc/frontend-ui-ux/ui-design-system-proposal.md
    §2.2(시맨틱 색상)/§4.2(대시보드 정비). get_model_summary() 등 집계 로직은
    건드리지 않았으므로 색상 매칭은 번역된 라벨 문자열 기준이다."""

    def setUp(self):
        self.client = Client()

    def test_operational_model_status_gets_success_badge(self):
        response = self.client.get('/dashboard/')
        self.assertContains(response, 'bg-success-bg text-success-ink">정상 운영')

    def test_success_run_gets_success_badge(self):
        run = _make_run(SourceDataset.ROAD_NAME, RunStatus.SUCCESS, False, timezone.now())
        response = self.client.get(f'/dashboard/runs/{run.pk}/')
        self.assertContains(response, 'bg-success-bg text-success-ink">성공')

    def test_failed_run_gets_danger_badge(self):
        run = _make_run(SourceDataset.ROAD_NAME, RunStatus.FAILED, False, timezone.now())
        response = self.client.get(f'/dashboard/runs/{run.pk}/')
        self.assertContains(response, 'bg-danger-bg text-danger-ink">실패')

    def test_running_run_gets_neutral_badge_with_spinner(self):
        run = _make_run(SourceDataset.ROAD_NAME, RunStatus.RUNNING, False, None)
        response = self.client.get(f'/dashboard/runs/{run.pk}/')
        self.assertContains(response, 'bg-border text-muted')
        self.assertContains(response, 'animate-spin')
        self.assertContains(response, '실행 중')

    def test_orphaned_run_gets_warning_badge_separate_from_danger(self):
        """FAILED(확정 실패, red)와 orphaned(응답없음 추정, amber)를 같은 색으로
        섞지 않는다는 설계 결정(§2.2)의 실제 검증 - orphaned 배지는 amber이고,
        같은 응답 안에 FAILED용 red 배지 클래스가 함께 나타나지 않아야 한다."""
        upload = _make_upload(SourceDataset.ROAD_NAME)
        run = SourceFileLoadRun.objects.create(
            upload=upload, is_dry_run=False, status=RunStatus.RUNNING,
            started_at=timezone.now() - timedelta(seconds=700),
        )
        response = self.client.get(f'/dashboard/runs/{run.pk}/')
        self.assertContains(response, 'bg-warning-bg text-warning-ink')
        self.assertContains(response, '응답없음(추정)')
        self.assertNotContains(response, 'bg-danger-bg text-danger-ink')

    def test_polling_indicator_shown_only_when_run_active(self):
        response = self.client.get('/dashboard/')
        self.assertNotContains(response, '자동 갱신 중')

        _make_run(SourceDataset.ROAD_NAME, RunStatus.RUNNING, False, None)
        response = self.client.get('/dashboard/')
        self.assertContains(response, '자동 갱신 중')
