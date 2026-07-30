"""매뉴얼 뷰어 뷰. 설계 근거: doc/design/manual-viewer-design-proposal.md §2, §5."""

from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .services import group_documents, list_documents, render_document, search_documents


def _initial_file_id(request, docs):
    """?doc= 쿼리파라미터가 허용목록에 있으면 그 문서를, 아니면 전체 목록의
    첫 문서를 초기 문서로 쓴다(설계안 §5.1 - 최초 로드 시 첫 문서 자동 표시)."""
    requested = request.GET.get('doc')
    known_ids = {d.file_id for d in docs}
    if requested and requested in known_ids:
        return requested
    return docs[0].file_id if docs else None


@require_GET
def index(request):
    docs = list_documents()
    groups = group_documents(docs)
    file_id = _initial_file_id(request, docs)
    return render(request, 'manual/index.html', {
        'groups': groups,
        'initial_file_id': file_id,
        'initial_html': render_document(file_id) if file_id else None,
    })


@require_GET
def search(request):
    """htmx hx-get 대상 - 사이드바의 #manual-doc-list 부분만 교체한다(설계안 §8.3).
    검색어가 없으면 기존 그룹별 전체 목록으로 되돌아간다(검색창을 지웠을 때 원래
    목차로 복귀하는 동작)."""
    query = request.GET.get('q', '')
    if not query.strip():
        docs = list_documents()
        return render(request, 'manual/_doc_list.html', {'groups': group_documents(docs)})
    results = search_documents(query)
    return render(request, 'manual/_search_results.html', {'query': query, 'results': results})


@require_GET
def document_fragment(request, file):
    """htmx hx-get 대상 - 렌더링된 문서 HTML 조각만 반환한다. 허용목록에 없으면 404
    (요청 문자열로 직접 경로를 조합하지 않는다 - services.render_document()가
    list_documents()의 허용목록과 정확히 문자열 일치하는 항목만 연다)."""
    html = render_document(file)
    if html is None:
        raise Http404('문서를 찾을 수 없습니다.')
    return render(request, 'manual/_document.html', {'document_html': html, 'file_id': file})
