import csv
import io
import os
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.utils import timezone

from source_data.models import RunStatus, SourceDataset, SourceFileLoadRun, SourceFileUpload, UploadStatus
from theDataModeling_Address.test_utils import MediaIsolatedTestCase

from .models import (
    Address,
    AddressAdditionalInfo,
    AddressJibun,
    AdministrativeRegion,
    Building,
    DetailAddress,
    EmdDivision,
    LegalRegion,
    LegalRegionEnglishInfo,
    RegionLevel,
    RegionMapping,
    RoadName,
    RoadNameEnglishInfo,
    RoadSegment,
    UndergroundDetailType,
)
from .forms import AddressSearchForm
from .services import format_address_display


class LegalRegionModelTests(TestCase):
    def test_create_legal_region(self):
        region = LegalRegion.objects.create(
            code='1100000000', name='서울특별시', level=RegionLevel.SIDO,
        )
        self.assertEqual(LegalRegion.objects.count(), 1)
        self.assertTrue(region.is_active)

    def test_parent_child_relationship(self):
        sido = LegalRegion.objects.create(
            code='1100000000', name='서울특별시', level=RegionLevel.SIDO,
        )
        sigungu = LegalRegion.objects.create(
            code='1111000000', name='종로구', level=RegionLevel.SIGUNGU, parent=sido,
        )
        self.assertEqual(sigungu.parent, sido)
        self.assertIn(sigungu, sido.children.all())

    def test_code_unique_constraint(self):
        LegalRegion.objects.create(
            code='1100000000', name='서울특별시', level=RegionLevel.SIDO,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LegalRegion.objects.create(
                    code='1100000000', name='서울특별시(중복)', level=RegionLevel.SIDO,
                )


class AdministrativeRegionModelTests(TestCase):
    def test_create_administrative_region(self):
        region = AdministrativeRegion.objects.create(
            code='1100000000', name='서울특별시', level=RegionLevel.SIDO,
        )
        self.assertEqual(AdministrativeRegion.objects.count(), 1)
        self.assertTrue(region.is_active)

    def test_parent_child_relationship(self):
        sido = AdministrativeRegion.objects.create(
            code='1100000000', name='서울특별시', level=RegionLevel.SIDO,
        )
        dong = AdministrativeRegion.objects.create(
            code='1111051500', name='청운효자동', level=RegionLevel.EMD, parent=sido,
        )
        self.assertEqual(dong.parent, sido)
        self.assertIn(dong, sido.children.all())

    def test_code_unique_constraint(self):
        AdministrativeRegion.objects.create(
            code='1100000000', name='서울특별시', level=RegionLevel.SIDO,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AdministrativeRegion.objects.create(
                    code='1100000000', name='서울특별시(중복)', level=RegionLevel.SIDO,
                )


class RegionMappingModelTests(TestCase):
    def setUp(self):
        self.legal = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )
        self.administrative = AdministrativeRegion.objects.create(
            code='1111051500', name='청운효자동', level=RegionLevel.EMD,
        )

    def test_create_mapping(self):
        mapping = RegionMapping.objects.create(
            legal_region=self.legal, administrative_region=self.administrative,
        )
        self.assertTrue(mapping.is_active)
        self.assertEqual(RegionMapping.objects.count(), 1)

    def test_unique_constraint(self):
        RegionMapping.objects.create(
            legal_region=self.legal, administrative_region=self.administrative,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RegionMapping.objects.create(
                    legal_region=self.legal, administrative_region=self.administrative,
                )


class RoadNameModelTests(TestCase):
    def test_create_road_name(self):
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.assertEqual(RoadName.objects.count(), 1)
        self.assertTrue(road.is_active)

    def test_code_unique_constraint(self):
        RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RoadName.objects.create(
                    code='111103123456', name='세종대로(중복)',
                    sido_name='서울특별시', sigungu_name='종로구',
                )


class RoadSegmentModelTests(TestCase):
    def setUp(self):
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )

    def test_create_road_segment(self):
        segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
            emd_code='101', emd_name='청운효자동',
        )
        self.assertEqual(RoadSegment.objects.count(), 1)
        self.assertEqual(segment.road_name, self.road)

    def test_unique_constraint_road_name_segment_no(self):
        RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RoadSegment.objects.create(
                    road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
                )

    def test_road_name_with_multiple_segments(self):
        RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
            emd_code='101', emd_name='청운효자동',
        )
        RoadSegment.objects.create(
            road_name=self.road, segment_no='02', emd_division=EmdDivision.DONG,
            emd_code='102', emd_name='사직동',
        )
        self.assertEqual(self.road.segments.count(), 2)


class AddressModelTests(TestCase):
    def setUp(self):
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )

    def test_create_address(self):
        address = Address.objects.create(
            management_no='1' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
        )
        self.assertEqual(Address.objects.count(), 1)
        self.assertTrue(address.is_active)

    def test_management_no_unique_constraint(self):
        Address.objects.create(
            management_no='1' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Address.objects.create(
                    management_no='1' * 25, road_segment=self.segment,
                    is_underground=Address.UndergroundType.GROUND,
                )

    def test_road_segment_to_road_name_traversal(self):
        address = Address.objects.create(
            management_no='2' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
        )
        self.assertEqual(address.road_segment, self.segment)
        self.assertEqual(address.road_segment.road_name, self.road)
        self.assertEqual(address.road_segment.road_name.name, '세종대로')


class AddressJibunModelTests(TestCase):
    def setUp(self):
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(
            road_name=road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.address = Address.objects.create(
            management_no='3' * 25, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND,
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )

    def test_create_address_jibun(self):
        jibun = AddressJibun.objects.create(
            address=self.address, sequence_no='001', legal_region=self.legal_region,
            jibun_main_no='0001', is_representative=True,
        )
        self.assertEqual(AddressJibun.objects.count(), 1)
        self.assertTrue(jibun.is_representative)

    def test_unique_constraint_address_sequence_no(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='001', legal_region=self.legal_region,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AddressJibun.objects.create(
                    address=self.address, sequence_no='001', legal_region=self.legal_region,
                )

    def test_representative_jibun_uniqueness(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='001', legal_region=self.legal_region,
            is_representative=True,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AddressJibun.objects.create(
                    address=self.address, sequence_no='002', legal_region=self.legal_region,
                    is_representative=True,
                )


class AddressAdditionalInfoModelTests(TestCase):
    def setUp(self):
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(
            road_name=road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.address = Address.objects.create(
            management_no='4' * 25, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND,
        )

    def test_create_one_to_one(self):
        info = AddressAdditionalInfo.objects.create(address=self.address, postal_code='03050')
        self.assertEqual(self.address.additional_info, info)
        self.assertEqual(AddressAdditionalInfo.objects.count(), 1)

    def test_cascade_delete_with_address(self):
        AddressAdditionalInfo.objects.create(address=self.address, postal_code='03050')
        self.address.delete()
        self.assertEqual(AddressAdditionalInfo.objects.count(), 0)


class BuildingModelTests(TestCase):
    def setUp(self):
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )

    def test_create_building(self):
        building = Building.objects.create(
            building_mgmt_no='1' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
        )
        self.assertEqual(Building.objects.count(), 1)
        self.assertTrue(building.is_active)

    def test_building_mgmt_no_unique_constraint(self):
        Building.objects.create(
            building_mgmt_no='1' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Building.objects.create(
                    building_mgmt_no='1' * 25, legal_region=self.legal_region,
                    road_segment=self.segment, is_underground=Address.UndergroundType.GROUND,
                )

    def test_legal_region_and_road_segment_fk_lookup(self):
        building = Building.objects.create(
            building_mgmt_no='2' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
        )
        self.assertEqual(building.legal_region, self.legal_region)
        self.assertEqual(building.road_segment, self.segment)
        self.assertEqual(building.road_segment.road_name, self.road)
        self.assertIn(building, self.legal_region.buildings.all())
        self.assertIn(building, self.segment.buildings.all())

    def test_matching_addresses_finds_soft_linked_address(self):
        building = Building.objects.create(
            building_mgmt_no='3' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0010', building_sub_no='0000',
        )
        address = Address.objects.create(
            management_no='4' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0010', building_sub_no='0000',
        )
        self.assertIn(address, building.matching_addresses())
        self.assertEqual(building.matching_addresses().count(), 1)

    def test_matching_addresses_empty_when_no_match(self):
        building = Building.objects.create(
            building_mgmt_no='5' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0099', building_sub_no='0000',
        )
        Address.objects.create(
            management_no='6' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0010', building_sub_no='0000',
        )
        self.assertEqual(building.matching_addresses().count(), 0)


class DetailAddressModelTests(TestCase):
    def setUp(self):
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(
            road_name=road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )
        self.building = Building.objects.create(
            building_mgmt_no='1' * 25, legal_region=legal_region, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND,
        )

    def test_create_detail_address(self):
        detail = DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1, floor_seq_no=3, ho_seq_no=301,
            building=self.building, is_underground_detail=UndergroundDetailType.NORMAL,
        )
        self.assertEqual(DetailAddress.objects.count(), 1)
        self.assertEqual(detail.ho_suffix_seq_no, 0)

    def test_unique_constraint_natural_key(self):
        DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1, floor_seq_no=3, ho_seq_no=301,
            building=self.building, is_underground_detail=UndergroundDetailType.NORMAL,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DetailAddress.objects.create(
                    sigungu_code='11110', dong_seq_no=1, floor_seq_no=3, ho_seq_no=301,
                    building=self.building, is_underground_detail=UndergroundDetailType.NORMAL,
                )

    def test_dong_level_only_uses_zero_sentinel(self):
        detail = DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1,
            building=self.building, is_underground_detail=UndergroundDetailType.NORMAL,
        )
        self.assertEqual(detail.floor_seq_no, 0)
        self.assertEqual(detail.ho_seq_no, 0)
        self.assertEqual(detail.ho_suffix_seq_no, 0)
        self.assertIsNotNone(detail.floor_seq_no)

    def test_building_fk_lookup(self):
        detail = DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1, floor_seq_no=3, ho_seq_no=301,
            building=self.building, is_underground_detail=UndergroundDetailType.NORMAL,
        )
        self.assertEqual(detail.building, self.building)
        self.assertIn(detail, self.building.detail_addresses.all())


class FormatAddressDisplayTests(TestCase):
    """address/services.py::format_address_display.
    설계 근거: doc/data-model/address-display-service-design-proposal.md."""

    def setUp(self):
        self.road = RoadName.objects.create(
            code='111102005001', name='영화사로', sido_name='서울특별시', sigungu_name='광진구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )

    def _make_address(self, management_no, **kwargs):
        kwargs.setdefault('road_segment', self.segment)
        kwargs.setdefault('is_underground', Address.UndergroundType.GROUND)
        kwargs.setdefault('building_main_no', '87')
        kwargs.setdefault('building_sub_no', '0')
        return Address.objects.create(management_no=management_no, **kwargs)

    def test_representative_jibun_emd_level_omits_body_dong_uses_reference(self):
        legal_region = LegalRegion.objects.create(
            code='1121510500', name='구의동', level=RegionLevel.EMD,
        )
        address = self._make_address('1' * 25)
        AddressJibun.objects.create(
            address=address, sequence_no='001', legal_region=legal_region, is_representative=True,
        )

        result = format_address_display(address)

        self.assertEqual(result.body, '서울특별시 광진구 영화사로 87')
        self.assertEqual(result.reference, '구의동')
        self.assertEqual(result.full, '서울특별시 광진구 영화사로 87 (구의동)')

    def test_representative_jibun_ri_level_includes_body_dong_uses_ri_reference(self):
        emd_region = LegalRegion.objects.create(
            code='4681025000', name='손불면', level=RegionLevel.EMD,
        )
        ri_region = LegalRegion.objects.create(
            code='4681025021', name='죽암리', level=RegionLevel.RI, parent=emd_region,
        )
        address = self._make_address('2' * 25)
        AddressJibun.objects.create(
            address=address, sequence_no='001', legal_region=ri_region, is_representative=True,
        )

        result = format_address_display(address)

        self.assertEqual(result.body, '서울특별시 광진구 손불면 영화사로 87')
        self.assertEqual(result.reference, '죽암리')

    def test_no_representative_jibun_omits_legal_region_parts(self):
        address = self._make_address('3' * 25)

        result = format_address_display(address)

        self.assertEqual(result.body, '서울특별시 광진구 영화사로 87')
        self.assertEqual(result.reference, '')
        self.assertEqual(result.full, '서울특별시 광진구 영화사로 87')

    def test_building_sub_no_zero_is_not_shown(self):
        address = self._make_address('4' * 25, building_main_no='87', building_sub_no='0')

        result = format_address_display(address)

        self.assertIn('영화사로 87', result.body)
        self.assertNotIn('-0', result.body)

    def test_building_sub_no_nonzero_is_shown(self):
        address = self._make_address('5' * 25, building_main_no='87', building_sub_no='3')

        result = format_address_display(address)

        self.assertIn('영화사로 87-3', result.body)

    def test_underground_prefix(self):
        address = self._make_address(
            '6' * 25, building_main_no='10', building_sub_no='0',
            is_underground=Address.UndergroundType.UNDERGROUND,
        )

        result = format_address_display(address)

        self.assertIn('지하 10', result.body)

    def test_apartment_complex_included_in_reference(self):
        legal_region = LegalRegion.objects.create(
            code='1121510600', name='잠실동', level=RegionLevel.EMD,
        )
        address = self._make_address('7' * 25)
        AddressJibun.objects.create(
            address=address, sequence_no='001', legal_region=legal_region, is_representative=True,
        )
        AddressAdditionalInfo.objects.create(
            address=address, is_apartment_complex=True, sigungu_building_name='한강아파트',
        )

        result = format_address_display(address)

        self.assertEqual(result.reference, '잠실동, 한강아파트')

    def test_missing_additional_info_does_not_raise(self):
        legal_region = LegalRegion.objects.create(
            code='1121510700', name='자양동', level=RegionLevel.EMD,
        )
        address = self._make_address('8' * 25)
        AddressJibun.objects.create(
            address=address, sequence_no='001', legal_region=legal_region, is_representative=True,
        )
        self.assertFalse(AddressAdditionalInfo.objects.filter(address=address).exists())

        result = format_address_display(address)

        self.assertEqual(result.reference, '자양동')


class LoadRunIdIntegrationTests(MediaIsolatedTestCase):
    """load_road_data --load-run-id가 source_data.SourceFileLoadRun을 실제로
    갱신하는지 검증. 설계 근거: doc/design/source-file-management-design-proposal.md,
    address/management/commands/_etl_common.py의 finalize_load_run."""

    def _write_road_file(self, rows):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            for row in rows:
                f.write(('|'.join(row) + '\n').encode('cp949'))
        return path

    def _make_upload_and_run(self, is_dry_run):
        upload = SourceFileUpload.objects.create(
            original_filename='road.txt', file=SimpleUploadedFile('road.txt', b'1|2\n'),
            source_dataset=SourceDataset.ROAD_NAME, status=UploadStatus.LOADING,
        )
        run = SourceFileLoadRun.objects.create(
            upload=upload, is_dry_run=is_dry_run, status=RunStatus.RUNNING,
            started_at=timezone.now(),
        )
        return upload, run

    def test_load_run_id_records_success_and_updates_upload_status(self):
        row = [
            '111102005001', '세종대로', 'Sejong-daero', '03', '서울특별시', 'Seoul',
            '종로구', 'Jongno-gu', '도렴동', 'Doryeom-dong', '1', '116', '0', '', '신규', '', '',
        ]
        path = self._write_road_file([row])
        upload, run = self._make_upload_and_run(is_dry_run=False)

        try:
            call_command('load_road_data', file=path, load_run_id=run.pk)
        finally:
            os.remove(path)

        run.refresh_from_db()
        upload.refresh_from_db()
        self.assertEqual(run.status, RunStatus.SUCCESS)
        self.assertEqual(run.read_count, 1)
        self.assertEqual(run.created_count, 1)
        self.assertIsNotNone(run.finished_at)
        self.assertEqual(upload.status, UploadStatus.LOADED)
        self.assertEqual(RoadName.objects.filter(code='111102005001').count(), 1)

    def test_load_run_id_dry_run_does_not_change_upload_status(self):
        row = [
            '111102005099', '테스트로', 'Test-ro', '01', '서울특별시', 'Seoul',
            '종로구', 'Jongno-gu', '도렴동', 'Doryeom-dong', '1', '116', '0', '', '신규', '', '',
        ]
        path = self._write_road_file([row])
        upload, run = self._make_upload_and_run(is_dry_run=True)
        upload.status = UploadStatus.VALIDATED
        upload.save(update_fields=['status'])

        try:
            call_command('load_road_data', file=path, load_run_id=run.pk, dry_run=True)
        finally:
            os.remove(path)

        run.refresh_from_db()
        upload.refresh_from_db()
        self.assertEqual(run.status, RunStatus.SUCCESS)
        self.assertEqual(upload.status, UploadStatus.VALIDATED)
        self.assertEqual(RoadName.objects.filter(code='111102005099').count(), 0)

    def test_load_run_id_records_failure_on_missing_file(self):
        upload, run = self._make_upload_and_run(is_dry_run=False)

        with self.assertRaises(FileNotFoundError):
            call_command('load_road_data', file='/nonexistent/path.txt', load_run_id=run.pk)

        run.refresh_from_db()
        upload.refresh_from_db()
        self.assertEqual(run.status, RunStatus.FAILED)
        self.assertEqual(upload.status, UploadStatus.LOAD_FAILED)

    def test_column_count_mismatch_warning_from_etl_common_is_captured(self):
        """2026-07-30 버그 수정: iter_pipe_rows()의 컬럼 수 불일치 경고는
        _etl_common.py 자신의 로거로 남는데, 예전엔 LogCapture(각 커맨드 자신의
        logger)가 이 형제 로거를 못 잡아 log_excerpt가 항상 비어 있었다. 지금은
        LogCapture(COMMANDS_LOGGER)가 공통 부모를 구독하므로 이 경고가 잡혀야 한다."""
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            f.write('컬럼|하나|만있음\n'.encode('cp949'))
        upload, run = self._make_upload_and_run(is_dry_run=False)

        try:
            call_command('load_road_data', file=path, load_run_id=run.pk)
        finally:
            os.remove(path)

        run.refresh_from_db()
        self.assertEqual(run.read_count, 0)
        self.assertIn('컬럼 수 불일치', run.log_excerpt)


class LoadAddressAdditionalInfoDataTests(TestCase):
    """load_address_additional_info_data 단독 커맨드 - "부가정보 파일 단독 실행
    불가" 문제를 해소한 신규 로더. 설계 근거: etl-architecture-proposal.md §5.2,
    source_data.models.LOADER_COMMAND_MAP."""

    def setUp(self):
        road = RoadName.objects.create(
            code='9' * 12, name='테스트로9', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(
            road_name=road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.address = Address.objects.create(
            management_no='9' * 25, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0010', building_sub_no='0000',
        )

    def _write_file(self, rows):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            for row in rows:
                f.write(('|'.join(row) + '\n').encode('cp949'))
        return path

    def test_creates_additional_info_for_existing_address(self):
        row = [
            self.address.management_no, '1111010100', '청운동', '03050', '',
            '', '건물명', '시군구건물명', '0',
        ]
        path = self._write_file([row])
        try:
            call_command('load_address_additional_info_data', file=path)
        finally:
            os.remove(path)

        info = AddressAdditionalInfo.objects.get(address=self.address)
        self.assertEqual(info.postal_code, '03050')
        self.assertFalse(info.is_apartment_complex)

    def test_skips_row_with_no_matching_address(self):
        row = ['0' * 25, '1111010100', '청운동', '03050', '', '', '건물명', '시군구건물명', '0']
        path = self._write_file([row])
        try:
            call_command('load_address_additional_info_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(AddressAdditionalInfo.objects.count(), 0)

    def test_dry_run_does_not_persist(self):
        row = [
            self.address.management_no, '1111010100', '청운동', '03050', '',
            '', '건물명', '시군구건물명', '0',
        ]
        path = self._write_file([row])
        try:
            call_command('load_address_additional_info_data', file=path, dry_run=True)
        finally:
            os.remove(path)

        self.assertEqual(AddressAdditionalInfo.objects.count(), 0)


class LoadAddressDataAdditionalInfoCompanionRegressionTests(TestCase):
    """load_address_data.py 리팩터(부가정보 행 처리를 _etl_common.process_additional_info_row
    공유 함수로 추출) 이후에도 --additional-info-file 경로가 그대로 동작하는지 확인 -
    리팩터 전엔 이 경로에 대한 자동 테스트가 전혀 없었다(수동 dry-run 검증뿐)."""

    def _write_file(self, rows):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            for row in rows:
                f.write(('|'.join(row) + '\n').encode('cp949'))
        return path

    def test_additional_info_file_loaded_alongside_address_file(self):
        road = RoadName.objects.create(
            code='8' * 12, name='테스트로8', sido_name='서울특별시', sigungu_name='종로구',
        )
        RoadSegment.objects.create(road_name=road, segment_no='01', emd_division=EmdDivision.DONG)
        addr_row = [
            '7' * 25, '8' * 12, '01', '0', '0010', '0000', '12345', '31', '', '', '0',
        ]
        info_row = ['7' * 25, '1111010100', '청운동', '03050', '', '', '건물명', '시군구건물명', '0']

        addr_path = self._write_file([addr_row])
        info_path = self._write_file([info_row])
        try:
            call_command('load_address_data', file=addr_path, additional_info_file=info_path)
        finally:
            os.remove(addr_path)
            os.remove(info_path)

        address = Address.objects.get(management_no='7' * 25)
        info = AddressAdditionalInfo.objects.get(address=address)
        self.assertEqual(info.postal_code, '03050')


class LoadAddressDataFullSnapshotEmptyChangeCodeTests(TestCase):
    """실제 "전체분" 배치(202606_주소DB_전체분.zip)를 열어보니 변경사유코드 컬럼이
    항상 빈 값이었다 - 원래 코드는 이를 "미확인 코드"로 취급해 행마다 경고 로그를
    남겼는데(27,919행짜리 파일 하나에서 로그 3.8MB 실측), 이러면 16개 시도 파일
    전체(약 376MB)에서 로그만 수백MB가 쌓인다. CODE_FULL_SNAPSHOT 분기가 조용히
    upsert만 하는지 확인한다."""

    def setUp(self):
        road = RoadName.objects.create(
            code='5' * 12, name='테스트로5', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=road, segment_no='01', emd_division=EmdDivision.DONG,
        )

    def _write_file(self, rows):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            for row in rows:
                f.write(('|'.join(row) + '\n').encode('cp949'))
        return path

    def test_empty_change_reason_code_creates_address_silently(self):
        row = ['4' * 25, '5' * 12, '01', '0', '0010', '0000', '12345', '', '', '', '0']
        path = self._write_file([row])
        try:
            call_command('load_address_data', file=path)
        finally:
            os.remove(path)

        self.assertTrue(Address.objects.filter(management_no='4' * 25).exists())

    def test_empty_change_reason_code_updates_on_rerun(self):
        row = ['4' * 25, '5' * 12, '01', '0', '0010', '0000', '12345', '', '', '', '0']
        path = self._write_file([row])
        try:
            call_command('load_address_data', file=path)
        finally:
            os.remove(path)

        row2 = ['4' * 25, '5' * 12, '01', '0', '0099', '0000', '12345', '', '', '', '0']
        path2 = self._write_file([row2])
        try:
            call_command('load_address_data', file=path2)
        finally:
            os.remove(path2)

        self.assertEqual(Address.objects.filter(management_no='4' * 25).count(), 1)
        address = Address.objects.get(management_no='4' * 25)
        self.assertEqual(address.building_main_no, '0099')

    def test_empty_change_reason_code_does_not_log_warning(self):
        """이 분기가 실제로 조용한지가 이 기능의 핵심이다(2.34M행 규모에서 로그
        폭증을 막는 것) - 로거 자체를 patch해서 warning()이 한 번도 안 불렸는지 확인."""
        row = ['4' * 25, '5' * 12, '01', '0', '0010', '0000', '12345', '', '', '', '0']
        path = self._write_file([row])
        try:
            with patch('address.management.commands.load_address_data.logger') as mock_logger:
                call_command('load_address_data', file=path)
                mock_logger.warning.assert_not_called()
        finally:
            os.remove(path)


class LoadAddressJibunDataTests(TestCase):
    """load_address_jibun_data 신규 로더. LegalRegion 원천 미확보 상태(현재 실제
    상태)를 재현해 에러 없이 스킵되는지까지 검증. 설계 근거:
    etl-architecture-proposal.md §5.5."""

    def setUp(self):
        road = RoadName.objects.create(
            code='6' * 12, name='테스트로6', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(
            road_name=road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.address = Address.objects.create(
            management_no='6' * 25, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0010', building_sub_no='0000',
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )

    def _write_file(self, rows):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            for row in rows:
                f.write(('|'.join(row) + '\n').encode('cp949'))
        return path

    def _row(self, sequence_no='1', jibun_main_no='10', is_representative='1'):
        return [
            self.address.management_no, sequence_no, '1111010100', '서울특별시',
            '종로구', '청운동', '', '0', jibun_main_no, '0', is_representative,
        ]

    def test_creates_jibun_when_address_and_legal_region_exist(self):
        path = self._write_file([self._row()])
        try:
            call_command('load_address_jibun_data', file=path)
        finally:
            os.remove(path)

        jibun = AddressJibun.objects.get(address=self.address, sequence_no='1')
        self.assertEqual(jibun.legal_region, self.legal_region)
        self.assertEqual(jibun.jibun_main_no, '10')
        self.assertTrue(jibun.is_representative)
        self.assertFalse(jibun.is_mountain)

    def test_updates_existing_jibun_on_rerun(self):
        path = self._write_file([self._row(jibun_main_no='10')])
        try:
            call_command('load_address_jibun_data', file=path)
        finally:
            os.remove(path)

        path2 = self._write_file([self._row(jibun_main_no='99')])
        try:
            call_command('load_address_jibun_data', file=path2)
        finally:
            os.remove(path2)

        self.assertEqual(AddressJibun.objects.filter(address=self.address).count(), 1)
        jibun = AddressJibun.objects.get(address=self.address, sequence_no='1')
        self.assertEqual(jibun.jibun_main_no, '99')

    def test_skips_row_with_no_matching_address(self):
        row = self._row()
        row[0] = '0' * 25
        path = self._write_file([row])
        try:
            call_command('load_address_jibun_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(AddressJibun.objects.count(), 0)

    def test_skips_row_with_no_matching_legal_region_known_blocker(self):
        """LegalRegion 미확보 상태를 재현한다 - 실제로 지금 이 프로젝트의 실제
        상태다(etl-architecture-proposal.md §2/§5.5). 로더가 에러 없이 스킵하는지가
        핵심이지, 이 스킵 자체는 로더 결함이 아니다."""
        self.legal_region.delete()
        path = self._write_file([self._row()])
        try:
            call_command('load_address_jibun_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(AddressJibun.objects.count(), 0)

    def test_dry_run_does_not_persist(self):
        path = self._write_file([self._row()])
        try:
            call_command('load_address_jibun_data', file=path, dry_run=True)
        finally:
            os.remove(path)

        self.assertEqual(AddressJibun.objects.count(), 0)


class LoadBuildingDataTests(TestCase):
    """load_building_data 신규 로더. 컬럼 순서는 zip에 동봉된 정부 공식 가이드 PDF
    (붙임1 "건물정보")로 확인했다. LegalRegion 원천 미확보 상태(현재 실제 상태)를
    재현해 에러 없이 스킵되는지까지 검증. 설계 근거: etl-architecture-proposal.md §5.6."""

    def setUp(self):
        self.road = RoadName.objects.create(
            code='4' * 12, name='테스트로4', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )

    def _write_file(self, rows):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            for row in rows:
                f.write(('|'.join(row) + '\n').encode('cp949'))
        return path

    def _row(self, mgmt_no=None, change_reason_code='', building_main_no='10'):
        mgmt_no = mgmt_no or '1' * 25
        return [
            '1111010100', '서울특별시', '종로구', '청운동', '', '0', '899', '0',
            '4' * 12, '테스트로4', '0', building_main_no, '0', '건축물대장명', '상세건물명',
            mgmt_no, '01', '1111055600', '청운동', '30145', '', '', change_reason_code,
            '20260101', '', '시군구건물명', '0', '30145', '1', '', '',
        ]

    def test_creates_building_when_legal_region_and_road_segment_exist(self):
        path = self._write_file([self._row()])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)

        building = Building.objects.get(building_mgmt_no='1' * 25)
        self.assertEqual(building.legal_region, self.legal_region)
        self.assertEqual(building.road_segment, self.segment)
        self.assertEqual(building.building_main_no, '10')
        self.assertTrue(building.is_active)

    def test_full_snapshot_blank_code_updates_on_rerun(self):
        path = self._write_file([self._row(building_main_no='10')])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)

        path2 = self._write_file([self._row(building_main_no='99')])
        try:
            call_command('load_building_data', file=path2)
        finally:
            os.remove(path2)

        self.assertEqual(Building.objects.filter(building_mgmt_no='1' * 25).count(), 1)
        building = Building.objects.get(building_mgmt_no='1' * 25)
        self.assertEqual(building.building_main_no, '99')

    def test_skips_row_with_no_matching_legal_region_known_blocker(self):
        """LegalRegion 미확보 상태를 재현한다 - 실제로 지금 이 프로젝트의 실제
        상태다(etl-architecture-proposal.md §2/§5.6)."""
        self.legal_region.delete()
        path = self._write_file([self._row()])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(Building.objects.count(), 0)

    def test_skips_row_with_no_matching_road_segment(self):
        self.segment.delete()
        path = self._write_file([self._row()])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(Building.objects.count(), 0)

    def test_code_31_creates_and_skips_if_already_exists(self):
        path = self._write_file([self._row(change_reason_code='31')])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)
        self.assertEqual(Building.objects.filter(building_mgmt_no='1' * 25).count(), 1)

        path2 = self._write_file([self._row(change_reason_code='31', building_main_no='99')])
        try:
            call_command('load_building_data', file=path2)
        finally:
            os.remove(path2)
        building = Building.objects.get(building_mgmt_no='1' * 25)
        self.assertEqual(building.building_main_no, '10')

    def test_code_73_treated_as_new(self):
        path = self._write_file([self._row(change_reason_code='73')])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)

        self.assertTrue(Building.objects.filter(building_mgmt_no='1' * 25).exists())

    def test_code_34_updates_existing_and_skips_if_missing(self):
        path = self._write_file([self._row(change_reason_code='31')])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)

        path2 = self._write_file([self._row(change_reason_code='34', building_main_no='55')])
        try:
            call_command('load_building_data', file=path2)
        finally:
            os.remove(path2)
        building = Building.objects.get(building_mgmt_no='1' * 25)
        self.assertEqual(building.building_main_no, '55')

        path3 = self._write_file([self._row(mgmt_no='2' * 25, change_reason_code='34')])
        try:
            call_command('load_building_data', file=path3)
        finally:
            os.remove(path3)
        self.assertFalse(Building.objects.filter(building_mgmt_no='2' * 25).exists())

    def test_code_63_abolishes_existing_and_skips_if_missing(self):
        path = self._write_file([self._row(change_reason_code='31')])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)

        path2 = self._write_file([self._row(change_reason_code='63')])
        try:
            call_command('load_building_data', file=path2)
        finally:
            os.remove(path2)
        building = Building.objects.get(building_mgmt_no='1' * 25)
        self.assertFalse(building.is_active)

    def test_code_72_treated_as_abolished(self):
        path = self._write_file([self._row(change_reason_code='31')])
        try:
            call_command('load_building_data', file=path)
        finally:
            os.remove(path)

        path2 = self._write_file([self._row(change_reason_code='72')])
        try:
            call_command('load_building_data', file=path2)
        finally:
            os.remove(path2)
        building = Building.objects.get(building_mgmt_no='1' * 25)
        self.assertFalse(building.is_active)

    def test_dry_run_does_not_persist(self):
        path = self._write_file([self._row()])
        try:
            call_command('load_building_data', file=path, dry_run=True)
        finally:
            os.remove(path)

        self.assertEqual(Building.objects.count(), 0)


class LoadLegalRegionDataTests(TestCase):
    """load_legal_region_data 신규 로더. 원천은 code.go.kr(§14) - 이 프로젝트
    최초로 탭 구분자+헤더가 있는 파일. 설계 근거: etl-architecture-proposal.md §5.7."""

    def _write_file(self, rows, header=True):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            if header:
                f.write('법정동코드\t법정동명\t폐지여부\n'.encode('cp949'))
            for code, name, status in rows:
                f.write(f'{code}\t{name}\t{status}\n'.encode('cp949'))
        return path

    def test_loads_full_hierarchy_regardless_of_file_order(self):
        """SIDO/SIGUNGU/EMD/RI를 일부러 역순으로 섞어 파일에 넣어도(파일 정렬에
        의존하지 않는지 확인) 전부 정상 적재되고 부모가 정확히 연결돼야 한다."""
        rows = [
            ('1111010100', '서울특별시 종로구 청운동', '존재'),  # EMD - 부모보다 먼저 등장
            ('1100000000', '서울특별시', '존재'),  # SIDO
            ('1111000000', '서울특별시 종로구', '존재'),  # SIGUNGU
        ]
        path = self._write_file(rows)
        try:
            call_command('load_legal_region_data', file=path)
        finally:
            os.remove(path)

        sido = LegalRegion.objects.get(code='1100000000')
        sigungu = LegalRegion.objects.get(code='1111000000')
        emd = LegalRegion.objects.get(code='1111010100')
        self.assertEqual(sido.level, RegionLevel.SIDO)
        self.assertIsNone(sido.parent)
        self.assertEqual(sigungu.level, RegionLevel.SIGUNGU)
        self.assertEqual(sigungu.parent, sido)
        self.assertEqual(emd.level, RegionLevel.EMD)
        self.assertEqual(emd.parent, sigungu)
        self.assertEqual(emd.name, '청운동')

    def test_general_gu_within_si_uses_code_not_word_count_for_level(self):
        """용인시 처인구처럼 "시 안에 일반구가 있는" 지역은 이름의 공백 개수만으론
        레벨을 못 가른다(실측: 4단어인데 EMD인 경우와 RI인 경우가 둘 다 있음) -
        반드시 코드 자릿수로 판별해야 한다는 것의 회귀 테스트."""
        rows = [
            ('4100000000', '경기도', '존재'),
            ('4146100000', '경기도 용인시 처인구', '존재'),
            ('4146110100', '경기도 용인시 처인구 김량장동', '존재'),  # EMD, 3단어
        ]
        path = self._write_file(rows)
        try:
            call_command('load_legal_region_data', file=path)
        finally:
            os.remove(path)

        sigungu = LegalRegion.objects.get(code='4146100000')
        emd = LegalRegion.objects.get(code='4146110100')
        self.assertEqual(sigungu.level, RegionLevel.SIGUNGU)
        self.assertEqual(sigungu.name, '처인구')
        self.assertEqual(emd.level, RegionLevel.EMD)
        self.assertEqual(emd.name, '김량장동')
        self.assertEqual(emd.parent, sigungu)

    def test_abolished_status_sets_is_active_false(self):
        rows = [('2100000000', '부산직할시', '폐지')]
        path = self._write_file(rows)
        try:
            call_command('load_legal_region_data', file=path)
        finally:
            os.remove(path)

        region = LegalRegion.objects.get(code='2100000000')
        self.assertFalse(region.is_active)

    def test_rerun_updates_existing_row(self):
        rows = [('1100000000', '서울특별시', '존재')]
        path = self._write_file(rows)
        try:
            call_command('load_legal_region_data', file=path)
        finally:
            os.remove(path)

        rows2 = [('1100000000', '서울특별시', '폐지')]
        path2 = self._write_file(rows2)
        try:
            call_command('load_legal_region_data', file=path2)
        finally:
            os.remove(path2)

        self.assertEqual(LegalRegion.objects.filter(code='1100000000').count(), 1)
        self.assertFalse(LegalRegion.objects.get(code='1100000000').is_active)

    def test_skips_row_with_missing_parent(self):
        """부모(SIGUNGU)가 같은 파일에 없으면(다른 배치에서 이미 적재돼 있어야
        하는 상황을 재현) 스킵돼야 한다 - 에러로 중단시키지 않는다."""
        rows = [('1111010100', '서울특별시 종로구 청운동', '존재')]  # 부모(1111000000) 없음
        path = self._write_file(rows)
        try:
            call_command('load_legal_region_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(LegalRegion.objects.count(), 0)

    def test_sejong_style_code_without_sido_shell_is_promoted_to_sido(self):
        """실제 법정동코드 전체자료(53,387행)를 dry-run으로 돌려서 발견한 사례 -
        세종특별자치시의 코드는 "3611000000"(시군구 자릿수가 非0)인데, 시도 전용
        코드("3600000000")가 파일 전체에 아예 없다(세종은 원래 시/군/구 계층이
        없는 단일 계층 특별자치시라 그런 코드가 발급된 적이 없는 것으로 보임).
        자릿수만으로 판별하면 존재하지 않는 부모를 찾다가 이 행과 그 자식 전부
        (실측 159행)가 스킵됐었다 - SIDO로 승격해서 정상 적재돼야 한다."""
        rows = [
            ('3611000000', '세종특별자치시', '존재'),
            ('3611010100', '세종특별자치시 반곡동', '존재'),
        ]
        path = self._write_file(rows)
        try:
            call_command('load_legal_region_data', file=path)
        finally:
            os.remove(path)

        sejong = LegalRegion.objects.get(code='3611000000')
        bangok = LegalRegion.objects.get(code='3611010100')
        self.assertEqual(sejong.level, RegionLevel.SIDO)
        self.assertIsNone(sejong.parent)
        self.assertEqual(bangok.parent, sejong)

    def test_dry_run_does_not_persist_anything(self):
        rows = [
            ('1100000000', '서울특별시', '존재'),
            ('1111000000', '서울특별시 종로구', '존재'),
            ('1111010100', '서울특별시 종로구 청운동', '존재'),
        ]
        path = self._write_file(rows)
        try:
            call_command('load_legal_region_data', file=path, dry_run=True)
        finally:
            os.remove(path)

        self.assertEqual(LegalRegion.objects.count(), 0)


class LoadAdministrativeRegionDataTests(TestCase):
    """load_administrative_region_data 신규 로더. 설계 근거:
    etl-architecture-proposal.md §5.10, source-schema-reference.md §16. 이 프로젝트
    최초의 RFC 4180 따옴표 CSV 원천이라 iter_csv_rows(csv 모듈)가 값 안의 쉼표/
    줄바꿈을 실제로 올바르게 처리하는지가 핵심 검증 대상이다."""

    def _write_csv(self, rows, header=(
        '행정동번호', '개정일자', '연결번호', '행정동코드', '행정동명',
        '배경여부', '최상위행정동코드', '부모행정동코드', '순번',
    )):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(header)
        writer.writerows(rows)
        fd, path = tempfile.mkstemp(suffix='.csv')
        with os.fdopen(fd, 'wb') as f:
            f.write(buffer.getvalue().encode('cp949'))
        return path

    def _row(self, num, date, code, name, parent_code='', bg='N', top_code=''):
        return [str(num), date, str(num), code, name, bg, top_code, parent_code, str(num)]

    def test_loads_latest_snapshot_hierarchy_only(self):
        """§16 - 이 원천은 여러 개정일자의 이력을 누적 수록한다. 오래된 스냅샷의
        행은 무시하고 가장 최근 개정일자의 행만 적재돼야 한다.

        시군구 행의 부모 코드는 부모행정동코드(컬럼7)가 아니라 최상위행정동코드
        (컬럼6, top_code)에 들어있다 - 실제 dry-run으로 발견한 사실(모듈 docstring
        참고). 읍면동 행은 반대로 부모행정동코드(컬럼7, parent_code)가 맞다."""
        rows = [
            self._row(1, '2018-01-01', '11', '서울특별시(구)'),
            self._row(2, '2018-01-01', '11010', '종로구(구)', top_code='11'),
            self._row(10, '2025-04-01', '11', '서울특별시'),
            self._row(11, '2025-04-01', '11010', '종로구', top_code='11'),
            self._row(12, '2025-04-01', '11010510', '청운동', parent_code='11010'),
        ]
        path = self._write_csv(rows)
        try:
            call_command('load_administrative_region_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(AdministrativeRegion.objects.count(), 3)
        sido = AdministrativeRegion.objects.get(code='11')
        self.assertEqual(sido.name, '서울특별시')
        self.assertEqual(sido.level, RegionLevel.SIDO)
        self.assertIsNone(sido.parent)
        sigungu = AdministrativeRegion.objects.get(code='11010')
        self.assertEqual(sigungu.level, RegionLevel.SIGUNGU)
        self.assertEqual(sigungu.parent, sido)
        emd = AdministrativeRegion.objects.get(code='11010510')
        self.assertEqual(emd.level, RegionLevel.EMD)
        self.assertEqual(emd.parent, sigungu)

    def test_blank_code_row_is_skipped(self):
        """§16 - 행정동코드가 빈 "~로 이동" 유형의 안내 행은 실제 행정동이 아니므로
        건너뛴다."""
        rows = [
            self._row(1, '2025-04-01', '11', '서울특별시'),
            self._row(2, '2025-04-01', '', '청원구로 이동', bg='N'),
        ]
        path = self._write_csv(rows)
        try:
            call_command('load_administrative_region_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(AdministrativeRegion.objects.count(), 1)

    def test_skips_row_with_missing_parent(self):
        """시군구 행이므로 부모 코드는 top_code(최상위행정동코드) 자리에 와야
        조회 로직이 실제로 그 값을 참조한다 - 존재하지 않는 시도 코드를 줘서
        스킵되는지 확인한다."""
        rows = [
            self._row(1, '2025-04-01', '11010', '종로구', top_code='11'),
        ]
        path = self._write_csv(rows)
        try:
            call_command('load_administrative_region_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(AdministrativeRegion.objects.count(), 0)

    def test_unrecognized_code_length_skips(self):
        rows = [
            self._row(1, '2025-04-01', '1234', '알수없는레벨'),
        ]
        path = self._write_csv(rows)
        try:
            call_command('load_administrative_region_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(AdministrativeRegion.objects.count(), 0)

    def test_rerun_updates_existing(self):
        path1 = self._write_csv([self._row(1, '2025-04-01', '11', '서울특별시')])
        try:
            call_command('load_administrative_region_data', file=path1)
        finally:
            os.remove(path1)

        path2 = self._write_csv([self._row(1, '2025-05-01', '11', '서울특별시(개정)')])
        try:
            call_command('load_administrative_region_data', file=path2)
        finally:
            os.remove(path2)

        self.assertEqual(AdministrativeRegion.objects.count(), 1)
        self.assertEqual(AdministrativeRegion.objects.get(code='11').name, '서울특별시(개정)')

    def test_dry_run_does_not_persist(self):
        path = self._write_csv([self._row(1, '2025-04-01', '11', '서울특별시')])
        try:
            call_command('load_administrative_region_data', file=path, dry_run=True)
        finally:
            os.remove(path)

        self.assertEqual(AdministrativeRegion.objects.count(), 0)

    def test_quoted_field_with_embedded_comma_and_newline_parses_correctly(self):
        """§16 - RFC 4180 따옴표 필드(값 안의 쉼표/줄바꿈)를 실제로 쓰는 원천이다 -
        csv 모듈이 이걸 논리적으로 한 행 그대로 읽어내는지가 이 로더의 핵심
        검증 대상."""
        rows = [
            self._row(1, '2025-04-01', '11', '서울특별시'),
            self._row(2, '2025-04-01', '11010', '종로구', top_code='11'),
            self._row(3, '2025-04-01', '11010520', '두류1,2동', parent_code='11010'),
            self._row(4, '2025-04-01', '', '청주시\n\n청원구 및 서원구 일대로 이동'),
        ]
        path = self._write_csv(rows)
        try:
            call_command('load_administrative_region_data', file=path)
        finally:
            os.remove(path)

        # 쉼표 포함 동명칭이 컬럼이 쪼개지지 않고 그대로 저장돼야 한다.
        self.assertEqual(
            AdministrativeRegion.objects.get(code='11010520').name, '두류1,2동',
        )
        # 줄바꿈 포함 안내문 행은 행정동코드가 비어 있어 애초에 스킵돼야 한다.
        self.assertEqual(AdministrativeRegion.objects.count(), 3)


class LoadRegionMappingDataTests(TestCase):
    """load_region_mapping_data 신규 로더. 설계 근거: etl-architecture-proposal.md
    §5.11, source-schema-reference.md §17. "행정동코드"가 아니라 "행정구역코드"로
    AdministrativeRegion을 조회해야 한다는 게 실측으로 확인된 핵심 함정이다."""

    def setUp(self):
        self.legal_region = LegalRegion.objects.create(
            code='4723037025', name='평천리', level=RegionLevel.RI,
        )
        self.other_legal_region = LegalRegion.objects.create(
            code='4723037026', name='황강리', level=RegionLevel.RI,
        )
        self.admin_region = AdministrativeRegion.objects.create(
            code='37070370', name='임고면', level=RegionLevel.EMD,
        )

    def _write_csv(self, rows, header=(
        '시도명', '시군구명', '행정동명', '법정동명', '행정구역코드',
        '행정동코드', '법정동코드', '개정일자', '연결번호',
    )):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(header)
        writer.writerows(rows)
        fd, path = tempfile.mkstemp(suffix='.csv')
        with os.fdopen(fd, 'wb') as f:
            f.write(buffer.getvalue().encode('cp949'))
        return path

    def _row(self, num, date, admin_area_code, legal_code, admin_code_col6='9999999999'):
        return [
            '경상북도', '영천시', '임고면', '평천리', admin_area_code,
            admin_code_col6, legal_code, date, str(num),
        ]

    def test_creates_mapping_from_latest_snapshot_only(self):
        rows = [
            self._row(1, '2018-01-01', '99999999', self.legal_region.code),
            self._row(2, '2025-04-01', self.admin_region.code, self.legal_region.code),
        ]
        path = self._write_csv(rows)
        try:
            call_command('load_region_mapping_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(RegionMapping.objects.count(), 1)
        mapping = RegionMapping.objects.get()
        self.assertEqual(mapping.legal_region, self.legal_region)
        self.assertEqual(mapping.administrative_region, self.admin_region)
        self.assertTrue(mapping.is_active)

    def test_skips_when_legal_region_missing(self):
        rows = [self._row(1, '2025-04-01', self.admin_region.code, '0000000000')]
        path = self._write_csv(rows)
        try:
            call_command('load_region_mapping_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(RegionMapping.objects.count(), 0)

    def test_skips_when_administrative_region_missing(self):
        rows = [self._row(1, '2025-04-01', '00000000', self.legal_region.code)]
        path = self._write_csv(rows)
        try:
            call_command('load_region_mapping_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(RegionMapping.objects.count(), 0)

    def test_uses_administrative_area_code_not_the_other_admin_code_column(self):
        """§17 - "행정동코드"(10자리, 컬럼6)가 아니라 "행정구역코드"(컬럼4)로
        AdministrativeRegion을 조회해야 한다 - 컬럼6에 진짜 AdministrativeRegion.code와
        다른 값을 넣어도 매핑이 정상 생성되는지로 이를 검증한다."""
        rows = [self._row(
            1, '2025-04-01', self.admin_region.code, self.legal_region.code,
            admin_code_col6='4723037000',
        )]
        path = self._write_csv(rows)
        try:
            call_command('load_region_mapping_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(RegionMapping.objects.count(), 1)

    def test_n_to_m_mapping_creates_separate_rows(self):
        """법정동 하나가 여러 행정동에 매핑되는 실제 N:M 사례(§17) 재현."""
        other_admin_region = AdministrativeRegion.objects.create(
            code='37070380', name='고경면', level=RegionLevel.EMD,
        )
        rows = [
            self._row(1, '2025-04-01', self.admin_region.code, self.legal_region.code),
            self._row(2, '2025-04-01', other_admin_region.code, self.legal_region.code),
        ]
        path = self._write_csv(rows)
        try:
            call_command('load_region_mapping_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(RegionMapping.objects.count(), 2)
        self.assertEqual(
            set(RegionMapping.objects.filter(legal_region=self.legal_region)
                .values_list('administrative_region', flat=True)),
            {self.admin_region.pk, other_admin_region.pk},
        )

    def test_rerun_upserts_without_duplicating(self):
        path1 = self._write_csv([self._row(1, '2025-04-01', self.admin_region.code, self.legal_region.code)])
        try:
            call_command('load_region_mapping_data', file=path1)
        finally:
            os.remove(path1)

        path2 = self._write_csv([self._row(1, '2025-05-01', self.admin_region.code, self.legal_region.code)])
        try:
            call_command('load_region_mapping_data', file=path2)
        finally:
            os.remove(path2)

        self.assertEqual(RegionMapping.objects.count(), 1)

    def test_dry_run_does_not_persist(self):
        path = self._write_csv([self._row(1, '2025-04-01', self.admin_region.code, self.legal_region.code)])
        try:
            call_command('load_region_mapping_data', file=path, dry_run=True)
        finally:
            os.remove(path)

        self.assertEqual(RegionMapping.objects.count(), 0)


class LoadDetailAddressDataTests(TestCase):
    """load_detail_address_data 신규 로더. 설계 근거: etl-architecture-proposal.md
    §5.8, source-schema-reference.md §5(2026-07-30 확정 16컬럼 스키마). Building 존재
    여부에 따라 갈리는 하드 FK 매칭(소프트 링크 아님)이 핵심 - Address/AddressJibun
    과 달리 이번엔 실제로 Building이 이미 있으므로 스킵되지 않는 정상 케이스도
    함께 검증한다."""

    def setUp(self):
        self.road = RoadName.objects.create(
            code='7' * 12, name='테스트로7', sido_name='세종특별자치시', sigungu_name='',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.legal_region = LegalRegion.objects.create(
            code='3611010100', name='반곡동', level=RegionLevel.EMD,
        )
        self.building = Building.objects.create(
            building_mgmt_no='7' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )

    def _write_file(self, rows):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            for row in rows:
                f.write(('|'.join(row) + '\n').encode('cp949'))
        return path

    def _row(self, dong_seq_no='1', floor_seq_no='1', ho_seq_no='1', floor_name='1', ho_name='101'):
        return [
            '36110', dong_seq_no, floor_seq_no, ho_seq_no, '0',
            '', floor_name, ho_name, '', '0',
            self.building.building_mgmt_no,
            '3611010100', '7' * 12, '0', '12', '0',
        ]

    def test_creates_detail_address_when_building_exists(self):
        path = self._write_file([self._row()])
        try:
            call_command('load_detail_address_data', file=path)
        finally:
            os.remove(path)

        detail = DetailAddress.objects.get(
            sigungu_code='36110', dong_seq_no=1, floor_seq_no=1, ho_seq_no=1, ho_suffix_seq_no=0,
        )
        self.assertEqual(detail.building, self.building)
        self.assertEqual(detail.floor_name, '1')
        self.assertEqual(detail.ho_name, '101')
        self.assertEqual(detail.is_underground_detail, UndergroundDetailType.NORMAL)

    def test_key_columns_not_stored_as_fields(self):
        """11~16번 컬럼(법정동코드/도로명코드/지하여부/건물본번/건물부번)은 이미
        building FK로 도달 가능하므로 별도 필드에 저장하지 않는다 - road_address_mgmt_no/
        change_reason_code는 이 16컬럼 원천에 컬럼 자체가 없어 기본값(빈 문자열)으로
        남아야 한다(§5.8)."""
        path = self._write_file([self._row()])
        try:
            call_command('load_detail_address_data', file=path)
        finally:
            os.remove(path)

        detail = DetailAddress.objects.get(sigungu_code='36110', dong_seq_no=1, floor_seq_no=1, ho_seq_no=1)
        self.assertEqual(detail.road_address_mgmt_no, '')
        self.assertEqual(detail.change_reason_code, '')

    def test_updates_existing_on_rerun(self):
        path = self._write_file([self._row(floor_name='1')])
        try:
            call_command('load_detail_address_data', file=path)
        finally:
            os.remove(path)

        path2 = self._write_file([self._row(floor_name='2')])
        try:
            call_command('load_detail_address_data', file=path2)
        finally:
            os.remove(path2)

        self.assertEqual(DetailAddress.objects.count(), 1)
        detail = DetailAddress.objects.get(sigungu_code='36110', dong_seq_no=1, floor_seq_no=1, ho_seq_no=1)
        self.assertEqual(detail.floor_name, '2')

    def test_skips_row_with_no_matching_building(self):
        row = self._row()
        row[10] = '0' * 25
        path = self._write_file([row])
        try:
            call_command('load_detail_address_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(DetailAddress.objects.count(), 0)

    def test_dry_run_does_not_persist(self):
        path = self._write_file([self._row()])
        try:
            call_command('load_detail_address_data', file=path, dry_run=True)
        finally:
            os.remove(path)

        self.assertEqual(DetailAddress.objects.count(), 0)


class LoadEnglishAddressDataTests(TestCase):
    """load_english_address_data 신규 로더. 설계 근거:
    doc/data-model/english-name-design-proposal.md, source-schema-reference.md §15.
    원본 행은 지번/건물 단위로 반복되지만 영문명 자체는 법정동코드/도로명코드에만
    종속되므로, 여러 행이 같은 코드를 가리켜도 dedup되어 대상당 1건만 생성/갱신되는지가
    핵심 검증 대상이다."""

    def setUp(self):
        self.legal_region = LegalRegion.objects.create(
            code='3611010100', name='반곡동', level=RegionLevel.EMD,
        )
        self.road = RoadName.objects.create(
            code='361102000002', name='한누리대로', sido_name='세종특별자치시', sigungu_name='',
        )

    def _write_file(self, rows):
        fd, path = tempfile.mkstemp(suffix='.txt')
        with os.fdopen(fd, 'wb') as f:
            for row in rows:
                f.write(('|'.join(row) + '\n').encode('cp949'))
        return path

    def _row(
        self, legal_region_code=None, road_code=None,
        jibun_main_no='1', english_road_name='Hannuri-daero',
    ):
        return [
            legal_region_code or self.legal_region.code, 'Sejong-si', '', 'Bangok-dong', '',
            '0', jibun_main_no, '0',
            road_code or self.road.code, english_road_name,
            '0', '1', '0', '1' * 25, '30130', '', '0', '1',
        ]

    def test_creates_both_legal_region_and_road_name_english_info(self):
        path = self._write_file([self._row()])
        try:
            call_command('load_english_address_data', file=path)
        finally:
            os.remove(path)

        legal_info = LegalRegionEnglishInfo.objects.get(legal_region=self.legal_region)
        self.assertEqual(legal_info.english_sido_name, 'Sejong-si')
        self.assertEqual(legal_info.english_emd_name, 'Bangok-dong')
        road_info = RoadNameEnglishInfo.objects.get(road_name=self.road)
        self.assertEqual(road_info.english_name, 'Hannuri-daero')

    def test_repeated_rows_for_same_codes_dedup_to_one_record_each(self):
        """같은 법정동코드/도로명코드를 가리키는 여러 행(지번본번만 다름)이 있어도
        각각 정확히 1건만 생성돼야 한다 - 원본 행 그대로 upsert하면 안 됨."""
        rows = [self._row(jibun_main_no=str(n)) for n in range(1, 6)]
        path = self._write_file(rows)
        try:
            call_command('load_english_address_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(LegalRegionEnglishInfo.objects.count(), 1)
        self.assertEqual(RoadNameEnglishInfo.objects.count(), 1)

    def test_skips_when_legal_region_missing(self):
        row = self._row(legal_region_code='0' * 10)
        path = self._write_file([row])
        try:
            call_command('load_english_address_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(LegalRegionEnglishInfo.objects.count(), 0)
        self.assertEqual(RoadNameEnglishInfo.objects.count(), 1)

    def test_skips_when_road_name_missing(self):
        row = self._row(road_code='9' * 12)
        path = self._write_file([row])
        try:
            call_command('load_english_address_data', file=path)
        finally:
            os.remove(path)

        self.assertEqual(LegalRegionEnglishInfo.objects.count(), 1)
        self.assertEqual(RoadNameEnglishInfo.objects.count(), 0)

    def test_rerun_updates_existing(self):
        path = self._write_file([self._row(english_road_name='Old Name')])
        try:
            call_command('load_english_address_data', file=path)
        finally:
            os.remove(path)

        path2 = self._write_file([self._row(english_road_name='New Name')])
        try:
            call_command('load_english_address_data', file=path2)
        finally:
            os.remove(path2)

        self.assertEqual(RoadNameEnglishInfo.objects.count(), 1)
        road_info = RoadNameEnglishInfo.objects.get(road_name=self.road)
        self.assertEqual(road_info.english_name, 'New Name')

    def test_dry_run_does_not_persist(self):
        path = self._write_file([self._row()])
        try:
            call_command('load_english_address_data', file=path, dry_run=True)
        finally:
            os.remove(path)

        self.assertEqual(LegalRegionEnglishInfo.objects.count(), 0)
        self.assertEqual(RoadNameEnglishInfo.objects.count(), 0)


class AddressMatchingBuildingsTests(TestCase):
    """Address.matching_buildings() - Building.matching_addresses()의 역방향.
    설계 근거: doc/design/address-search-design-proposal.md §4.2."""

    def setUp(self):
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )

    def test_matching_buildings_finds_soft_linked_building(self):
        address = Address.objects.create(
            management_no='1' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0010', building_sub_no='0000',
        )
        building = Building.objects.create(
            building_mgmt_no='2' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0010', building_sub_no='0000',
        )
        self.assertIn(building, address.matching_buildings())
        self.assertEqual(address.matching_buildings().count(), 1)

    def test_matching_buildings_empty_when_no_match(self):
        address = Address.objects.create(
            management_no='3' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0099', building_sub_no='0000',
        )
        Building.objects.create(
            building_mgmt_no='4' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0010', building_sub_no='0000',
        )
        self.assertEqual(address.matching_buildings().count(), 0)

    def test_matching_is_symmetric_via_shared_helper(self):
        """리팩터(공유 헬퍼 _address_building_soft_link_kwargs) 회귀 테스트 - 양방향이
        서로를 정확히 가리켜야 한다(매칭 키가 두 곳에 따로 하드코딩되어 어긋나는 일이
        없어야 함)."""
        address = Address.objects.create(
            management_no='5' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0020', building_sub_no='0001',
        )
        building = Building.objects.create(
            building_mgmt_no='6' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0020', building_sub_no='0001',
        )
        self.assertIn(building, address.matching_buildings())
        self.assertIn(address, building.matching_addresses())


class AddressMatchingDetailAddressesTests(TestCase):
    """Address.matching_detail_addresses() - DetailAddress는 Address가 아니라
    Building에 하드 FK로 붙어 있어 matching_buildings()를 한 번 더 거친다.
    설계 근거: doc/design/address-search-design-proposal.md §8.1."""

    def setUp(self):
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )
        self.address = Address.objects.create(
            management_no='7' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0030', building_sub_no='0000',
        )
        self.building = Building.objects.create(
            building_mgmt_no='7' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0030', building_sub_no='0000',
        )

    def test_finds_detail_address_via_matching_building(self):
        detail_address = DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1, building=self.building,
            is_underground_detail=UndergroundDetailType.NORMAL,
        )
        self.assertIn(detail_address, self.address.matching_detail_addresses())
        self.assertEqual(self.address.matching_detail_addresses().count(), 1)

    def test_empty_when_matching_building_has_no_detail_address(self):
        self.assertEqual(self.address.matching_detail_addresses().count(), 0)

    def test_empty_when_no_matching_building_at_all(self):
        self.building.delete()
        DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1,
            building=Building.objects.create(
                building_mgmt_no='9' * 25, legal_region=self.legal_region, road_segment=self.segment,
                is_underground=Address.UndergroundType.GROUND,
                building_main_no='0099', building_sub_no='0000',
            ),
            is_underground_detail=UndergroundDetailType.NORMAL,
        )
        self.assertEqual(self.address.matching_detail_addresses().count(), 0)

    def test_collects_across_multiple_matching_buildings_in_one_query(self):
        """matching_buildings()가 여러 건일 수 있으므로(소프트 링크), 그 전부의
        상세주소를 building 수만큼 쿼리를 반복하지 않고 한 번에 모아야 한다."""
        other_building = Building.objects.create(
            building_mgmt_no='8' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0030', building_sub_no='0000',
        )
        detail_1 = DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1, building=self.building,
            is_underground_detail=UndergroundDetailType.NORMAL,
        )
        detail_2 = DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=2, building=other_building,
            is_underground_detail=UndergroundDetailType.NORMAL,
        )
        results = set(self.address.matching_detail_addresses())
        self.assertEqual(results, {detail_1, detail_2})


class AddressMatchingAdministrativeRegionsTests(TestCase):
    """Address.matching_administrative_regions() - 대표지번의 legal_region을
    RegionMapping으로 조회한다. 설계 근거: address-search-design-proposal.md §10.2."""

    def setUp(self):
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )
        self.admin_region = AdministrativeRegion.objects.create(
            code='11010', name='종로1.2.3.4가동', level=RegionLevel.EMD,
        )
        self.address = Address.objects.create(
            management_no='7' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='0030', building_sub_no='0000',
        )

    def test_finds_mapped_administrative_region_via_representative_jibun(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        RegionMapping.objects.create(legal_region=self.legal_region, administrative_region=self.admin_region)

        self.assertIn(self.admin_region, self.address.matching_administrative_regions())
        self.assertEqual(self.address.matching_administrative_regions().count(), 1)

    def test_empty_when_no_representative_jibun(self):
        self.assertEqual(self.address.matching_administrative_regions().count(), 0)

    def test_empty_when_mapping_missing(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        # RegionMapping을 의도적으로 만들지 않는다.
        self.assertEqual(self.address.matching_administrative_regions().count(), 0)

    def test_inactive_mapping_excluded(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        RegionMapping.objects.create(
            legal_region=self.legal_region, administrative_region=self.admin_region, is_active=False,
        )
        self.assertEqual(self.address.matching_administrative_regions().count(), 0)

    def test_n_to_m_returns_multiple(self):
        other_admin_region = AdministrativeRegion.objects.create(
            code='11020', name='다른행정동', level=RegionLevel.EMD,
        )
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        RegionMapping.objects.create(legal_region=self.legal_region, administrative_region=self.admin_region)
        RegionMapping.objects.create(legal_region=self.legal_region, administrative_region=other_admin_region)

        results = set(self.address.matching_administrative_regions())
        self.assertEqual(results, {self.admin_region, other_admin_region})


class AddressSearchViewTests(TestCase):
    """GET /addresses/ - doc/design/address-search-design-proposal.md §1~§3."""

    def setUp(self):
        self.client = Client()
        # 동명 도로명("세종대로")이 서로 다른 시/군/구에 존재 - 시도/시군구 스코핑이
        # 실제로 결과를 좁히는지 검증하기 위한 픽스처(설계안 §1.1의 동명 도로명 문제).
        self.road_jongno = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment_jongno = RoadSegment.objects.create(
            road_name=self.road_jongno, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.road_haeundae = RoadName.objects.create(
            code='222203123456', name='세종대로', sido_name='부산광역시', sigungu_name='해운대구',
        )
        self.segment_haeundae = RoadSegment.objects.create(
            road_name=self.road_haeundae, segment_no='01', emd_division=EmdDivision.DONG,
        )

        self.address_main12_sub3 = Address.objects.create(
            management_no='1' * 25, road_segment=self.segment_jongno,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='3',
        )
        self.address_main12_sub5 = Address.objects.create(
            management_no='2' * 25, road_segment=self.segment_jongno,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='5',
        )
        self.address_other_city = Address.objects.create(
            management_no='3' * 25, road_segment=self.segment_haeundae,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='3',
        )
        self.address_abolished = Address.objects.create(
            management_no='4' * 25, road_segment=self.segment_jongno,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='99', building_sub_no='0', is_active=False,
        )

    def test_missing_sido_sigungu_is_invalid(self):
        response = self.client.get('/addresses/', {'road_name': '세종'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '시도와 시군구는 필수입니다')

    def test_scoped_by_sido_sigungu_excludes_other_city_same_road_name(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertIn(self.address_main12_sub3, addresses)
        self.assertIn(self.address_main12_sub5, addresses)
        self.assertNotIn(self.address_other_city, addresses)

    def test_road_name_partial_match(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'road_name': '세종',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertIn(self.address_main12_sub3, addresses)

        response_no_match = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'road_name': '존재하지않는도로',
        })
        self.assertIsNone(response_no_match.context['results'] or None)

    def test_building_no_main_and_sub_exact_match(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'building_no': '12-3',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertEqual(addresses, [self.address_main12_sub3])

    def test_building_no_main_only_matches_any_sub_no(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'building_no': '12',
        })
        addresses = {address for address, _, _, _ in response.context['results']}
        self.assertEqual(addresses, {self.address_main12_sub3, self.address_main12_sub5})

    def test_default_excludes_abolished_address(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertNotIn(self.address_abolished, addresses)

    def test_include_abolished_checkbox_includes_it(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'include_abolished': 'on',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertIn(self.address_abolished, addresses)

    def test_results_use_format_address_display(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'building_no': '12-3',
        })
        _, display, _, _ = response.context['results'][0]
        self.assertEqual(display, format_address_display(self.address_main12_sub3))
        self.assertContains(response, display.body)


class AddressSearchBuildingNameTests(TestCase):
    """건물명(아파트명) 검색 - 설계 근거: doc/design/address-search-design-proposal.md §7.
    검색 대상은 Building(소프트 링크)이 아니라 AddressAdditionalInfo(하드 1:1 FK)다 -
    실제 dev DB(세종)에서 sigungu_building_name/building_register_name 둘 다 채워지는
    경우가 다르게 관찰됐으므로 두 필드를 각각 검증한다."""

    def setUp(self):
        self.client = Client()
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.address_with_register_name = Address.objects.create(
            management_no='1' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )
        AddressAdditionalInfo.objects.create(
            address=self.address_with_register_name,
            building_register_name='래미안강남', is_apartment_complex=True,
        )
        self.address_with_sigungu_name = Address.objects.create(
            management_no='2' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='13', building_sub_no='0',
        )
        AddressAdditionalInfo.objects.create(
            address=self.address_with_sigungu_name,
            sigungu_building_name='수루배마을9단지', is_apartment_complex=True,
        )
        self.address_no_apartment = Address.objects.create(
            management_no='3' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='14', building_sub_no='0',
        )
        AddressAdditionalInfo.objects.create(address=self.address_no_apartment)

    def test_matches_building_register_name(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'building_name': '래미안',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertEqual(addresses, [self.address_with_register_name])

    def test_matches_sigungu_building_name(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'building_name': '수루배마을',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertEqual(addresses, [self.address_with_sigungu_name])

    def test_no_match_shows_genuine_empty_message(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'building_name': '존재하지않는아파트',
        })
        self.assertContains(response, '검색 결과가 없습니다')

    def test_result_row_shows_matched_building_name_column(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'building_name': '래미안',
        })
        self.assertContains(response, '매칭 건물명')
        self.assertContains(response, '래미안강남')

    def test_building_name_column_hidden_when_not_searched(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구',
        })
        self.assertNotContains(response, '매칭 건물명')


class AddressSearchAdditionalInfoMissingTests(TestCase):
    """§7.4 - AddressAdditionalInfo 자체가 없는 지역(Address만 로드되고 부가정보
    파일은 아직 안 실린 실제 가능한 상태)에서 건물명 검색은 "검색 결과 없음"이
    아니라 별도의 "원천 미확보" 문구를 보여줘야 한다."""

    def setUp(self):
        self.client = Client()
        self.road = RoadName.objects.create(
            code='222203123456', name='테스트로', sido_name='부산광역시', sigungu_name='해운대구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        # AddressAdditionalInfo를 의도적으로 만들지 않는다.
        Address.objects.create(
            management_no='9' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )

    def test_building_name_search_shows_additional_info_missing_message(self):
        response = self.client.get('/addresses/', {
            'sido': '부산광역시', 'sigungu': '해운대구', 'building_name': '아무이름',
        })
        self.assertContains(response, '건물명(부가정보) 데이터가 아직 적재되지 않았습니다')
        self.assertNotContains(response, '검색 결과가 없습니다')

    def test_plain_search_without_building_name_unaffected(self):
        response = self.client.get('/addresses/', {
            'sido': '부산광역시', 'sigungu': '해운대구',
        })
        self.assertNotContains(response, '데이터가 아직 적재되지 않았습니다')
        self.assertEqual(len(response.context['results']), 1)


class AddressSearchEnglishQueryTests(TestCase):
    """영문 검색(도로명/지역명) - 설계 근거: doc/design/address-search-design-proposal.md §9."""

    def setUp(self):
        self.client = Client()
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        RoadNameEnglishInfo.objects.create(road_name=self.road, english_name='Sejong-daero')
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )
        LegalRegionEnglishInfo.objects.create(
            legal_region=self.legal_region, english_sido_name='Seoul',
            english_sigungu_name='Jongno-gu', english_emd_name='Cheongun-dong',
        )
        self.address_with_road_english = Address.objects.create(
            management_no='1' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )
        self.address_with_region_english = Address.objects.create(
            management_no='2' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='13', building_sub_no='0',
        )
        AddressJibun.objects.create(
            address=self.address_with_region_english, sequence_no='1',
            legal_region=self.legal_region, is_representative=True, jibun_main_no='10',
        )

    def test_matches_english_road_name(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'english_query': 'Sejong',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertIn(self.address_with_road_english, addresses)

    def test_matches_english_region_name(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'english_query': 'Cheongun',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertIn(self.address_with_region_english, addresses)
        self.assertNotIn(self.address_with_road_english, addresses)

    def test_no_match_shows_genuine_empty_message(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'english_query': '존재하지않는영문검색어XYZ',
        })
        self.assertContains(response, '검색 결과가 없습니다')

    def test_result_row_shows_matched_english_names_column(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'english_query': 'Sejong',
        })
        self.assertContains(response, '매칭 영문명')
        self.assertContains(response, 'Sejong-daero')

    def test_english_column_hidden_when_not_searched(self):
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구',
        })
        self.assertNotContains(response, '매칭 영문명')

    def test_result_does_not_duplicate_when_matching_both_paths(self):
        """distinct()가 실제로 동작하는지 - 도로/지역 양쪽 경로 다 매칭되는 주소가
        결과 목록에 한 번만 나와야 한다(§9.1의 OR 쿼리가 중복 JOIN을 만들 수 있음)."""
        AddressJibun.objects.create(
            address=self.address_with_road_english, sequence_no='1',
            legal_region=self.legal_region, is_representative=True, jibun_main_no='20',
        )
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'english_query': 'Se',
        })
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertEqual(addresses.count(self.address_with_road_english), 1)


class AddressSearchEnglishInfoMissingTests(TestCase):
    """§9.2 - 영문 데이터(도로/지역 둘 다) 자체가 없는 지역에서 영문 검색은 "검색
    결과 없음"이 아니라 별도의 "원천 미확보" 문구를 보여줘야 한다."""

    def setUp(self):
        self.client = Client()
        self.road = RoadName.objects.create(
            code='333303123456', name='테스트로', sido_name='대전광역시', sigungu_name='유성구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        # RoadNameEnglishInfo/LegalRegionEnglishInfo를 의도적으로 만들지 않는다.
        Address.objects.create(
            management_no='9' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )

    def test_english_search_shows_english_info_missing_message(self):
        response = self.client.get('/addresses/', {
            'sido': '대전광역시', 'sigungu': '유성구', 'english_query': 'anything',
        })
        self.assertContains(response, '영문 데이터가 아직 적재되지 않았습니다')
        self.assertNotContains(response, '검색 결과가 없습니다')

    def test_plain_search_without_english_query_unaffected(self):
        response = self.client.get('/addresses/', {
            'sido': '대전광역시', 'sigungu': '유성구',
        })
        self.assertNotContains(response, '영문 데이터가 아직 적재되지 않았습니다')
        self.assertEqual(len(response.context['results']), 1)


class AddressSearchSidoWithoutSigunguTests(TestCase):
    """세종특별자치시처럼 RoadName.sigungu_name이 전부 빈 문자열인 시도(시군구
    하위 구분 자체가 없는 실제 행정구역) - 세종 주소를 실제로 업로드한 뒤 시군구
    드롭다운이 아예 안 뜨고 검색도 막혔던 문제(2026-07-29 발견)의 회귀 테스트.
    설계 근거: doc/design/address-search-design-proposal.md 후속 수정."""

    def setUp(self):
        self.client = Client()
        self.road = RoadName.objects.create(
            code='333303123456', name='한누리대로', sido_name='세종특별자치시', sigungu_name='',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.address = Address.objects.create(
            management_no='9' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )

    def test_sigungu_options_fragment_shows_explanatory_placeholder_not_blank_option(self):
        response = self.client.get('/addresses/sigungu-options/', {'sido': '세종특별자치시'})
        self.assertContains(response, '해당 시도는 시군구 구분이 없음')
        self.assertEqual(response.content.count(b'<option'), 1)

    def test_search_form_does_not_require_sigungu_for_this_sido(self):
        form = AddressSearchForm({'sido': '세종특별자치시', 'sigungu': ''})
        self.assertTrue(form.is_valid(), form.errors)

    def test_search_succeeds_with_blank_sigungu(self):
        response = self.client.get('/addresses/', {'sido': '세종특별자치시', 'sigungu': ''})
        self.assertNotContains(response, '시도와 시군구는 필수입니다')
        addresses = [address for address, _, _, _ in response.context['results']]
        self.assertIn(self.address, addresses)

    def test_other_sido_still_requires_sigungu(self):
        form = AddressSearchForm({'sido': '서울특별시', 'sigungu': ''})
        self.assertFalse(form.is_valid())


class AddressSearchEmptyStateTests(TestCase):
    """빈 상태(empty state) 5가지 중 검색 화면에 속하는 3가지.
    설계 근거: doc/design/address-search-design-proposal.md §5."""

    def setUp(self):
        self.client = Client()

    def test_no_roadname_data_shows_source_missing_banner(self):
        self.assertEqual(RoadName.objects.count(), 0)
        response = self.client.get('/addresses/')
        self.assertContains(response, '도로명 데이터가 아직 적재되지 않았습니다')

    def test_not_searched_yet_shows_guidance_not_empty_result(self):
        RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        response = self.client.get('/addresses/')
        self.assertContains(response, '시도/시군구를 선택하고 검색해 주세요')
        self.assertNotContains(response, '검색 결과가 없습니다')

    def test_genuine_no_results_shows_no_results_message(self):
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        RoadSegment.objects.create(road_name=road, segment_no='01', emd_division=EmdDivision.DONG)
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'road_name': '존재하지않는도로명',
        })
        self.assertContains(response, '검색 결과가 없습니다')


class AddressDetailViewTests(TestCase):
    """GET /addresses/<id>/ - doc/design/address-search-design-proposal.md §4."""

    def setUp(self):
        self.client = Client()
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )
        self.address = Address.objects.create(
            management_no='1' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )
        self.legal_region = LegalRegion.objects.create(
            code='1111010100', name='청운동', level=RegionLevel.EMD,
        )

    def test_detail_view_renders(self):
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.address.management_no)

    def test_detail_view_404_for_missing_address(self):
        response = self.client.get('/addresses/999999/')
        self.assertEqual(response.status_code, 404)

    def test_display_section_uses_format_address_display_not_reimplemented(self):
        """'표시 주소' 섹션은 format_address_display()의 결과(body/reference/full)를
        그대로 렌더링해야 한다 - 템플릿이 건물부번 0-생략/지하 접두어 같은 표기 규칙을
        직접 재구현하면 안 된다(원래 '12-0' 버그의 근본 원인이었던 패턴). '원본 필드'
        섹션은 반대로 가공하지 않은 저장값을 그대로 보여줘야 하므로 building_sub_no='0'이
        여기서는 억제되지 않고 그대로 나와야 한다 - 두 섹션의 책임이 서로 겹치지 않는지
        검증한다."""
        response = self.client.get(f'/addresses/{self.address.pk}/')
        expected = format_address_display(self.address)

        self.assertContains(response, expected.full)
        self.assertContains(response, expected.body)

        content = response.content.decode()
        display_section_start = content.index('표시 주소')
        raw_section_start = content.index('원본 필드')
        display_section = content[display_section_start:raw_section_start]
        raw_section = content[raw_section_start:]

        # '표시 주소' 섹션은 서비스가 이미 0을 생략한 body만 담아야 하므로 부번(0)이
        # 하이픈으로 이어붙여진 형태("12-0")가 나타나면 안 된다.
        self.assertNotIn('12-0', display_section)
        # '원본 필드' 섹션은 저장값 그대로라 building_sub_no='0'이 억제되지 않고 나와야 한다.
        self.assertIn('건물부번(원본)', raw_section)

    def test_additional_info_shows_sigungu_building_name(self):
        """§7.6 - 건물명 검색이 대상으로 삼는 두 필드 중 detail.html에 빠져 있던
        sigungu_building_name도 이제 표시돼야 한다."""
        AddressAdditionalInfo.objects.create(
            address=self.address, sigungu_building_name='수루배마을9단지', is_apartment_complex=True,
        )
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '시군구용건물명')
        self.assertContains(response, '수루배마을9단지')

    def test_shows_english_road_and_region_names(self):
        """§9.3 - 원본 필드 표에 영문 도로명/영문 지역명 행이 실제 값과 함께
        표시돼야 한다."""
        RoadNameEnglishInfo.objects.create(road_name=self.road, english_name='Sejong-daero')
        LegalRegionEnglishInfo.objects.create(
            legal_region=self.legal_region, english_sido_name='Seoul',
            english_sigungu_name='Jongno-gu', english_emd_name='Cheongun-dong',
        )
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '영문 도로명')
        self.assertContains(response, 'Sejong-daero')
        self.assertContains(response, '영문 지역명')
        self.assertContains(response, 'Cheongun-dong')

    def test_english_info_absent_shows_dash(self):
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '영문 도로명')
        self.assertContains(response, '영문 지역명')

    def test_no_representative_jibun_shows_cannot_display_administrative_region_message(self):
        """설계 근거: §10.3 - 대표지번이 없으면 위 "지번" 섹션과 같은 원인이라
        여기서 다시 판별하지 않고 참조 문구만 보여준다."""
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '지번 정보가 없어 행정동을 확인할 수 없습니다')

    def test_no_region_mapping_source_shows_source_missing_message(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        self.assertEqual(RegionMapping.objects.count(), 0)
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '행정동 매핑 데이터가 아직 적재되지 않았습니다')

    def test_region_mapping_exists_but_no_match_shows_no_match_message(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        other_legal_region = LegalRegion.objects.create(
            code='1111020200', name='다른동', level=RegionLevel.EMD,
        )
        admin_region = AdministrativeRegion.objects.create(
            code='11020', name='다른행정동', level=RegionLevel.EMD,
        )
        RegionMapping.objects.create(legal_region=other_legal_region, administrative_region=admin_region)

        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '매핑된 행정동이 없습니다')

    def test_matching_administrative_region_is_listed(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        admin_region = AdministrativeRegion.objects.create(
            code='11010', name='종로1.2.3.4가동', level=RegionLevel.EMD,
        )
        RegionMapping.objects.create(legal_region=self.legal_region, administrative_region=admin_region)

        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '종로1.2.3.4가동')
        self.assertNotContains(response, '매핑된 행정동이 없습니다')
        self.assertNotContains(response, '행정동 매핑 데이터가 아직 적재되지 않았습니다')

    def test_shows_administrative_region_raw_reference_from_additional_info(self):
        """§10.1 - AddressAdditionalInfo의 참고용 원본 텍스트도 함께 표시돼
        RegionMapping 조회 결과와 대조할 수 있어야 한다."""
        AddressJibun.objects.create(
            address=self.address, sequence_no='1', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        AddressAdditionalInfo.objects.create(
            address=self.address, administrative_region_code='1111051500',
            administrative_region_name='청운효자동',
        )
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '참고용 원본')
        self.assertContains(response, '청운효자동')

    def test_no_jibuns_shows_pending_message(self):
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, 'LegalRegion 미적재로 지번 데이터 적재가 보류 중')

    def test_jibuns_present_are_listed(self):
        AddressJibun.objects.create(
            address=self.address, sequence_no='001', legal_region=self.legal_region,
            is_representative=True, jibun_main_no='10',
        )
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '청운동')
        self.assertNotContains(response, 'LegalRegion 미적재로 지번 데이터 적재가 보류 중')

    def test_no_building_source_shows_source_missing_message(self):
        self.assertEqual(Building.objects.count(), 0)
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '건물 데이터가 아직 적재되지 않았습니다')

    def test_building_source_exists_but_no_match_shows_no_match_message(self):
        Building.objects.create(
            building_mgmt_no='9' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='99', building_sub_no='0',
        )
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '매칭되는 건물 정보가 없습니다')

    def test_matching_building_is_listed(self):
        building = Building.objects.create(
            building_mgmt_no='8' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, building.building_mgmt_no)
        self.assertNotContains(response, '매칭되는 건물 정보가 없습니다')
        self.assertNotContains(response, '건물 데이터가 아직 적재되지 않았습니다')

    def test_no_matching_buildings_shows_cannot_display_detail_address_message(self):
        """설계안 §8.2 - 매칭되는 건물 자체가 없으면 상세주소 섹션은 별도로 원인을
        재판별하지 않고, 위 "매칭되는 건물" 섹션을 참조하는 안내만 보여준다."""
        self.assertEqual(Building.objects.count(), 0)
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '매칭되는 건물이 없어 상세주소를 표시할 수 없습니다')

    def test_no_detail_address_source_shows_source_missing_message(self):
        """설계안 §8.2 - 매칭 건물은 있는데 DetailAddress 테이블 자체가 비어 있으면
        "원천 미확보"이지, 정상적인 "상세주소 없음"이 아니다."""
        Building.objects.create(
            building_mgmt_no='8' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )
        self.assertEqual(DetailAddress.objects.count(), 0)
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '상세주소 데이터가 아직 적재되지 않았습니다')

    def test_detail_address_source_exists_but_no_match_shows_no_detail_address_message(self):
        """설계안 §8.2 - DetailAddress가 다른 건물엔 있지만 이 건물(들)엔 없는 건
        정상(단독주택 등 동/층/호 구분이 없는 다수의 건물) - 원천 미확보 문구와
        구분돼야 한다."""
        building = Building.objects.create(
            building_mgmt_no='8' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )
        other_building = Building.objects.create(
            building_mgmt_no='9' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='99', building_sub_no='0',
        )
        DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1, building=other_building,
            is_underground_detail=UndergroundDetailType.NORMAL,
        )
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, '이 건물에 대한 상세주소가 없습니다')
        self.assertNotContains(response, '상세주소 데이터가 아직 적재되지 않았습니다')

    def test_matching_detail_address_is_listed(self):
        building = Building.objects.create(
            building_mgmt_no='8' * 25, legal_region=self.legal_region, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND,
            building_main_no='12', building_sub_no='0',
        )
        detail_address = DetailAddress.objects.create(
            sigungu_code='11110', dong_seq_no=1, floor_seq_no=1, ho_seq_no=1,
            floor_name='1', ho_name='101', building=building,
            is_underground_detail=UndergroundDetailType.NORMAL,
        )
        response = self.client.get(f'/addresses/{self.address.pk}/')
        self.assertContains(response, building.building_mgmt_no)
        self.assertContains(response, detail_address.floor_name)
        self.assertContains(response, detail_address.ho_name)
        self.assertNotContains(response, '상세주소 데이터가 아직 적재되지 않았습니다')
        self.assertNotContains(response, '이 건물에 대한 상세주소가 없습니다')


class SigunguOptionsViewTests(TestCase):
    """htmx cascading select 프래그먼트. 설계 근거: address-search-design-proposal.md §1.1."""

    def setUp(self):
        self.client = Client()
        RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        RoadName.objects.create(
            code='111104123456', name='왕십리로', sido_name='서울특별시', sigungu_name='성동구',
        )
        RoadName.objects.create(
            code='222203123456', name='해운대로', sido_name='부산광역시', sigungu_name='해운대구',
        )

    def test_returns_only_sigungu_for_selected_sido(self):
        response = self.client.get('/addresses/sigungu-options/', {'sido': '서울특별시'})
        self.assertContains(response, '종로구')
        self.assertContains(response, '성동구')
        self.assertNotContains(response, '해운대구')

    def test_returns_all_sigungu_when_no_sido_given(self):
        response = self.client.get('/addresses/sigungu-options/')
        self.assertContains(response, '종로구')
        self.assertContains(response, '해운대구')


class SearchResultBadgeTests(TestCase):
    """검색 결과 목록 '상태' 열의 배지. 설계 근거: ui-design-system-proposal.md §4.4
    (검색 결과 '상태' 열에 Success/Neutral 배지 적용)."""

    def setUp(self):
        self.client = Client()
        self.road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        self.segment = RoadSegment.objects.create(
            road_name=self.road, segment_no='01', emd_division=EmdDivision.DONG,
        )

    def test_active_address_gets_success_badge(self):
        Address.objects.create(
            management_no='1' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND, building_main_no='1',
        )
        response = self.client.get('/addresses/', {'sido': '서울특별시', 'sigungu': '종로구'})
        self.assertContains(response, 'bg-success-bg text-success-ink">유효')

    def test_abolished_address_gets_neutral_badge(self):
        Address.objects.create(
            management_no='2' * 25, road_segment=self.segment,
            is_underground=Address.UndergroundType.GROUND, building_main_no='2', is_active=False,
        )
        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'include_abolished': 'on',
        })
        self.assertContains(response, 'bg-border text-muted">폐지')


class EmptyStateVisualTreatmentTests(TestCase):
    """5가지 빈 상태 중 "원천/선행조건 미확보" 계열(검색 배너, 지번 보류, 건물 미확보)은
    회색 박스로 승격하고, "진짜 결과 없음" 계열(검색 결과 없음, 매칭 건물 없음)은
    text-muted 평문으로 남겨 서로 다른 스타일로 구분되는지 확인한다.
    설계 근거: ui-design-system-proposal.md §4.4."""

    def setUp(self):
        self.client = Client()

    def test_search_source_missing_banner_is_gray_not_yellow(self):
        response = self.client.get('/addresses/')
        self.assertContains(response, 'bg-panel border border-border text-muted')
        self.assertNotContains(response, 'bg-yellow-50')
        self.assertNotContains(response, 'text-yellow-800')

    def test_jibun_pending_message_uses_gray_box(self):
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(road_name=road, segment_no='01', emd_division=EmdDivision.DONG)
        address = Address.objects.create(
            management_no='3' * 25, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND, building_main_no='3',
        )
        response = self.client.get(f'/addresses/{address.pk}/')
        content = response.content.decode()
        jibun_section = content[content.index('>지번<'):content.index('매칭되는 건물')]
        self.assertIn('bg-panel border border-border text-muted', jibun_section)

    def test_building_source_missing_uses_gray_box(self):
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(road_name=road, segment_no='01', emd_division=EmdDivision.DONG)
        address = Address.objects.create(
            management_no='4' * 25, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND, building_main_no='4',
        )
        response = self.client.get(f'/addresses/{address.pk}/')
        content = response.content.decode()
        building_section = content[content.index('매칭되는 건물'):]
        self.assertIn('bg-panel border border-border text-muted', building_section)
        self.assertIn('건물 데이터가 아직 적재되지 않았습니다', building_section)

    def test_genuine_no_match_stays_plain_text_not_gray_box(self):
        """매칭 건물이 없는 진짜 빈 결과는(Building 자체는 존재) 회색 박스로
        승격하지 않는다 - '원천 미확보'와 시각적으로 섞이면 안 된다."""
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(road_name=road, segment_no='01', emd_division=EmdDivision.DONG)
        address = Address.objects.create(
            management_no='5' * 25, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND, building_main_no='99',
        )
        legal_region = LegalRegion.objects.create(code='1111010100', name='청운동', level=RegionLevel.EMD)
        Building.objects.create(
            building_mgmt_no='6' * 25, legal_region=legal_region, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND, building_main_no='10',
        )
        response = self.client.get(f'/addresses/{address.pk}/')
        content = response.content.decode()
        building_section = content[content.index('매칭되는 건물'):]
        self.assertNotIn('bg-panel border border-border text-muted', building_section)
        self.assertIn('text-muted">매칭되는 건물 정보가 없습니다', building_section)

    def test_search_before_and_no_results_stay_plain_text(self):
        """검색 전 안내/진짜 결과 없음은 "원천 미확보" 계열과 달리 회색 박스로
        승격하지 않는다(§2.4의 빈 상태 규칙 text-muted 그대로)."""
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        RoadSegment.objects.create(road_name=road, segment_no='01', emd_division=EmdDivision.DONG)

        response = self.client.get('/addresses/')
        self.assertNotContains(response, 'bg-panel border border-border text-muted')

        response = self.client.get('/addresses/', {
            'sido': '서울특별시', 'sigungu': '종로구', 'road_name': '존재하지않는도로',
        })
        self.assertNotContains(response, 'bg-panel border border-border text-muted')


class DetailSectionDistinctionStyleTests(TestCase):
    """'표시 주소'와 '원본 필드' 두 섹션의 시각적 구분(테두리색/배경/'디버그' 라벨).
    설계 근거: ui-design-system-proposal.md §4.4."""

    def setUp(self):
        self.client = Client()
        road = RoadName.objects.create(
            code='111103123456', name='세종대로', sido_name='서울특별시', sigungu_name='종로구',
        )
        segment = RoadSegment.objects.create(road_name=road, segment_no='01', emd_division=EmdDivision.DONG)
        self.address = Address.objects.create(
            management_no='7' * 25, road_segment=segment,
            is_underground=Address.UndergroundType.GROUND, building_main_no='7',
        )

    def test_raw_field_section_has_debug_marker_and_display_section_does_not(self):
        response = self.client.get(f'/addresses/{self.address.pk}/')
        content = response.content.decode()
        # "원본 필드" 카드의 여는 태그(border-l-4가 실려 있는 지점) 자체를 경계로 삼는다 -
        # 본문 텍스트 "원본 필드"로 자르면 그 태그 자체가 표시 주소 쪽에 남아버린다.
        raw_section_start = content.index('<div class="bg-canvas border-l-4')
        display_section = content[:raw_section_start]
        raw_section = content[raw_section_start:]

        self.assertIn('border-l-4 border-border', raw_section)
        self.assertIn('bg-border text-muted">디버그', raw_section)
        self.assertNotIn('border-l-4', display_section)
        self.assertNotIn('디버그', display_section)
