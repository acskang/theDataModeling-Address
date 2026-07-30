"""매뉴얼 뷰어 테스트. 설계 근거: doc/design/manual-viewer-design-proposal.md."""

from django.test import TestCase
from django.urls import reverse

from . import services


class ListDocumentsTests(TestCase):
    def test_scans_known_doc_files(self):
        docs = services.list_documents()
        file_ids = {d.file_id for d in docs}
        self.assertIn('biz-concept-gpt.md', file_ids)
        self.assertIn('data-model/erd/README.md', file_ids)
        self.assertIn('data-model/erd/03-physical-erd.md', file_ids)

    def test_ungrouped_top_level_file_has_no_group(self):
        docs = services.list_documents()
        biz = next(d for d in docs if d.file_id == 'biz-concept-gpt.md')
        self.assertIsNone(biz.group)

    def test_nested_file_grouped_by_first_level_directory(self):
        docs = services.list_documents()
        erd_readme = next(d for d in docs if d.file_id == 'data-model/erd/README.md')
        self.assertEqual(erd_readme.group, 'data-model')

    def test_title_extracted_from_first_heading_line(self):
        docs = services.list_documents()
        erd_readme = next(d for d in docs if d.file_id == 'data-model/erd/README.md')
        self.assertTrue(erd_readme.title)
        self.assertFalse(erd_readme.title.startswith('#'))


class GroupDocumentsTests(TestCase):
    def test_readme_sorted_before_other_files_in_same_group(self):
        docs = services.list_documents()
        groups = services.group_documents(docs)
        data_model_group = next(docs for label, docs in groups if label == '데이터 모델')
        erd_files = [d.file_id for d in data_model_group if d.file_id.startswith('data-model/erd/')]
        self.assertEqual(erd_files[0], 'data-model/erd/README.md')

    def test_empty_groups_not_shown(self):
        docs = services.list_documents()
        groups = services.group_documents(docs)
        labels = [label for label, _ in groups]
        self.assertNotIn('구현 프롬프트', labels)
        self.assertNotIn('테스트 케이스', labels)

    def test_all_documents_preserved_across_groups(self):
        docs = services.list_documents()
        groups = services.group_documents(docs)
        grouped_count = sum(len(group_docs) for _, group_docs in groups)
        self.assertEqual(grouped_count, len(docs))


class GetDocumentPathTests(TestCase):
    def test_known_file_id_returns_existing_path(self):
        path = services.get_document_path('biz-concept-gpt.md')
        self.assertIsNotNone(path)
        self.assertTrue(path.is_file())

    def test_unknown_file_id_returns_none(self):
        self.assertIsNone(services.get_document_path('no-such-file.md'))

    def test_path_traversal_attempt_returns_none(self):
        """허용목록은 rglob()으로 실제 존재하는 파일에서만 만들어지므로 '../'가 섞인
        문자열은 애초에 그 목록에 들어갈 수 없다 - 경로 조합이 아니라 허용목록 대조이므로
        방어가 저절로 성립한다는 것을 회귀 테스트로 못박아 둔다."""
        self.assertIsNone(services.get_document_path('../../../../etc/passwd'))
        self.assertIsNone(services.get_document_path('/etc/passwd'))


class RenderDocumentTests(TestCase):
    def test_unknown_file_returns_none(self):
        self.assertIsNone(services.render_document('no-such-file.md'))

    def test_renders_heading_and_table(self):
        html = services.render_document('data-model/erd/README.md')
        self.assertIsNotNone(html)
        self.assertIn('<h1', html)

    def test_relative_link_rewritten_to_htmx_attributes(self):
        html = services.render_document('data-model/erd/03-physical-erd.md')
        self.assertIn('hx-get="/manual/data-model/erd/02-logical-erd.md/"', html)
        self.assertIn('hx-get="/manual/data-model/region-design-proposal.md/"', html)
        self.assertIn('hx-target="#manual-viewer"', html)
        self.assertIn('hx-push-url="?doc=data-model/region-design-proposal.md"', html)

    def test_unknown_relative_link_left_untouched(self):
        html = services.render_document('biz-concept-gpt.md')
        self.assertNotIn('hx-get', html)


class SearchDocumentsTests(TestCase):
    def test_matches_by_title(self):
        results = services.search_documents('전체 DB 물리적 ERD')
        file_ids = {doc.file_id for doc, _ in results}
        self.assertIn('data-model/erd/03-physical-erd.md', file_ids)

    def test_matches_by_body_content_not_just_title(self):
        results = services.search_documents('RegionMapping')
        file_ids = {doc.file_id for doc, _ in results}
        self.assertIn('data-model/erd/04-entity-mapping-table.md', file_ids)

    def test_case_insensitive(self):
        results = services.search_documents('regionmapping')
        file_ids = {doc.file_id for doc, _ in results}
        self.assertIn('data-model/erd/04-entity-mapping-table.md', file_ids)

    def test_snippet_wraps_match_in_mark_tag(self):
        results = services.search_documents('RegionMapping')
        _, snippet = next(pair for pair in results if pair[0].file_id == 'data-model/erd/04-entity-mapping-table.md')
        self.assertIn('<mark', str(snippet))
        self.assertIn('RegionMapping', str(snippet))

    def test_blank_query_returns_empty_list(self):
        self.assertEqual(services.search_documents(''), [])
        self.assertEqual(services.search_documents('   '), [])

    def test_no_match_returns_empty_list(self):
        self.assertEqual(services.search_documents('이런문자열은어떤문서에도없다xyz123'), [])


class SearchViewTests(TestCase):
    def test_query_returns_only_matching_documents(self):
        response = self.client.get(reverse('manual:search'), {'q': 'RegionMapping'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-model/erd/04-entity-mapping-table.md')
        self.assertNotContains(response, 'biz-concept-gpt.md')

    def test_blank_query_returns_full_grouped_list(self):
        response = self.client.get(reverse('manual:search'), {'q': ''})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '데이터 모델')
        self.assertContains(response, 'biz-concept-gpt.md')

    def test_no_match_shows_no_results_message(self):
        response = self.client.get(reverse('manual:search'), {'q': '이런문자열은어떤문서에도없다xyz123'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '검색 결과가 없습니다')

    def test_result_links_use_same_hx_attributes_as_sidebar(self):
        response = self.client.get(reverse('manual:search'), {'q': 'RegionMapping'})
        self.assertContains(response, 'hx-target="#manual-viewer"')
        self.assertContains(response, 'hx-push-url="?doc=')


class IndexViewTests(TestCase):
    def test_index_returns_200_and_shows_groups(self):
        response = self.client.get(reverse('manual:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '매뉴얼')
        self.assertContains(response, '데이터 모델')

    def test_index_auto_loads_first_document(self):
        response = self.client.get(reverse('manual:index'))
        docs = services.list_documents()
        groups = services.group_documents(docs)
        first_doc = groups[0][1][0]
        self.assertContains(response, first_doc.title)

    def test_index_with_doc_query_param_loads_that_document(self):
        response = self.client.get(reverse('manual:index'), {'doc': 'data-model/erd/README.md'})
        self.assertContains(response, '<h1')

    def test_index_with_unknown_doc_query_param_falls_back_to_first(self):
        response = self.client.get(reverse('manual:index'), {'doc': 'no-such-file.md'})
        self.assertEqual(response.status_code, 200)


class DocumentFragmentViewTests(TestCase):
    def test_known_file_returns_rendered_fragment(self):
        response = self.client.get(reverse('manual:document', args=['data-model/erd/README.md']))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<h1')
        self.assertNotContains(response, '<nav')

    def test_unknown_file_returns_404(self):
        response = self.client.get(reverse('manual:document', args=['no-such-file.md']))
        self.assertEqual(response.status_code, 404)

    def test_path_traversal_attempt_returns_404(self):
        response = self.client.get('/manual/../../etc/passwd/')
        self.assertIn(response.status_code, (301, 302, 404))
