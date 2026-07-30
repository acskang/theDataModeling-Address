"""프로젝트 공통 테스트 유틸리티. 특정 앱 소관이 아니라 config 패키지에 둔다
(urls.py/tests.py와 같은 위치).
"""

import shutil
import tempfile

from django.test import TestCase, override_settings


class MediaIsolatedTestCase(TestCase):
    """MEDIA_ROOT를 테스트 클래스 전용 임시 디렉터리로 격리한다.

    Django TestCase는 DB 쓰기는 트랜잭션으로 롤백하지만, FileField가 실제로 디스크에
    쓰는 파일은 롤백 대상이 아니다 - 이 클래스를 안 쓰고 SourceFileUpload/
    SourceFileLoadRun처럼 FileField를 가진 모델을 테스트에서 만들면, manage.py test를
    돌릴 때마다 실제 MEDIA_ROOT(data/uploads/)에 파일이 영구히 쌓인다(2026-07-29,
    ui-design-system-proposal.md §5 순서4 구현완료 절에서 실측 발견 - 179개가 5분
    만에 쌓임). SourceFileUpload/SourceFileLoadRun을 만드는 모든 테스트 클래스는
    `TestCase` 대신 이 클래스를 상속한다 - source_data/dashboard/address 3개 앱에
    걸쳐 있다(SimpleUploadedFile을 직접 쓰거나, 그런 헬퍼 함수를 호출하는 클래스 전부).
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media_root = tempfile.mkdtemp(prefix='tdma-test-media-')
        cls._media_root_override = override_settings(MEDIA_ROOT=cls._media_root)
        cls._media_root_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._media_root_override.disable()
        shutil.rmtree(cls._media_root, ignore_errors=True)
        super().tearDownClass()
