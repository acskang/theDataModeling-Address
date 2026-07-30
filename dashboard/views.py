"""대시보드 뷰. 설계 근거: doc/design/dashboard-design-proposal.md §5~§7."""

from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from source_data.models import SourceFileLoadRun

from .services import get_model_summary, is_any_run_active

RUNS_PER_PAGE = 20


def _dashboard_context(request):
    runs_qs = SourceFileLoadRun.objects.select_related('upload').order_by('-started_at')
    paginator = Paginator(runs_qs, RUNS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get('page'))
    return {
        'summary_rows': get_model_summary(),
        'runs': page_obj,
        'page_obj': page_obj,
        'is_paginated': page_obj.has_other_pages(),
        'poll': is_any_run_active(),
    }


@require_GET
def index(request):
    return render(request, 'dashboard/index.html', _dashboard_context(request))


@require_GET
def status_fragment(request):
    """htmx 폴링 대상 - 진행 중인 실행이 있을 때만 다음 폴링을 다시 건다
    (source_data의 _status_fragment.html과 같은 자기-재기동 패턴, 설계안 §3)."""
    return render(request, 'dashboard/_dashboard_body.html', _dashboard_context(request))


@require_GET
def run_detail(request, pk):
    run = get_object_or_404(SourceFileLoadRun.objects.select_related('upload'), pk=pk)
    return render(request, 'dashboard/run_detail.html', {'run': run})


@require_GET
def run_log_download(request, pk):
    """log_file을 MEDIA_URL 공개 서빙 없이 뷰를 거쳐 스트리밍한다 - 정적 서빙을
    열면 같은 MEDIA_ROOT 아래 원본 원천파일까지 노출될 위험이 있어(source-file-
    management-design-proposal.md §1.4) 그 결정을 다시 열지 않는다(설계안 §5.2)."""
    run = get_object_or_404(SourceFileLoadRun, pk=pk)
    if not run.log_file:
        raise Http404('로그 파일이 없습니다.')
    return FileResponse(
        run.log_file.open('rb'), as_attachment=True, filename=f'run-{run.pk}.log',
    )
