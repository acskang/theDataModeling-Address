"""프로젝트 레벨 라우트(theDataModeling_Address/urls.py에 앱 없이 인라인으로 정의된
'/', '/dev/wiring-check/', '/dev/htmx-ping/') 테스트. 특정 앱 소관이 아니라
config 패키지에 둔다 - urls.py/views(htmx_ping)와 같은 위치.
설계 근거: doc/frontend-ui-ux/ui-design-system-proposal.md §4.1/§5(순서 2)."""

from django.test import Client, TestCase


class HomeViewTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_home_renders(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)

    def test_home_has_three_entry_cards(self):
        response = self.client.get('/')
        self.assertContains(response, '/dashboard/')
        self.assertContains(response, '/source-files/')
        self.assertContains(response, '/addresses/')
        self.assertContains(response, '대시보드')
        self.assertContains(response, '원천파일관리')
        self.assertContains(response, '주소검색')

    def test_home_no_longer_shows_wiring_check_content(self):
        response = self.client.get('/')
        self.assertNotContains(response, 'wiring check')


class DevRoutesTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_wiring_check_page_renders(self):
        response = self.client.get('/dev/wiring-check/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'wiring check')

    def test_dev_htmx_ping_responds(self):
        response = self.client.get('/dev/htmx-ping/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'pong (htmx OK)')

    def test_old_root_level_htmx_ping_path_is_gone(self):
        response = self.client.get('/htmx-ping/')
        self.assertEqual(response.status_code, 404)
