"""원천파일 관리 뷰. 설계 근거: doc/design/source-file-management-design-proposal.md §5.

기존 프로젝트 관례(Django 서버 렌더 템플릿 + htmx, templates/base.html 확장) 그대로 따른다.
"""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from .forms import ConfirmDatasetForm, SourceFileUploadForm
from .models import SourceDataset, SourceFileUpload, UploadStatus
from .services import process_uploaded_file, start_load_run


def _current_user(request):
    return request.user if request.user.is_authenticated else None


@require_GET
def upload_list(request):
    uploads = SourceFileUpload.objects.filter(parent_upload__isnull=True)
    selected_status = request.GET.get('status', '')
    if selected_status:
        uploads = uploads.filter(status=selected_status)
    return render(request, 'source_data/upload_list.html', {
        'uploads': uploads,
        'status_choices': UploadStatus.choices,
        'selected_status': selected_status,
    })


def upload_form(request):
    if request.method == 'POST':
        form = SourceFileUploadForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded_file = form.cleaned_data['file']
            upload = SourceFileUpload.objects.create(
                original_filename=uploaded_file.name,
                file=uploaded_file,
                is_archive=uploaded_file.name.lower().endswith('.zip'),
                uploaded_by=_current_user(request),
            )
            process_uploaded_file(upload)
            return redirect('source_data:upload_detail', pk=upload.pk)
    else:
        form = SourceFileUploadForm()
    return render(request, 'source_data/upload_form.html', {'form': form})


@require_GET
def upload_detail(request, pk):
    upload = get_object_or_404(SourceFileUpload, pk=pk)
    confirm_form = ConfirmDatasetForm(instance=upload)
    return render(request, 'source_data/upload_detail.html', {
        'upload': upload,
        'children': upload.extracted_files.all(),
        'confirm_form': confirm_form,
        'dataset_choices': SourceDataset.choices,
        'latest_run': upload.latest_load_run,
    })


@require_POST
def confirm_dataset(request, pk):
    upload = get_object_or_404(SourceFileUpload, pk=pk)
    form = ConfirmDatasetForm(request.POST, instance=upload)
    if form.is_valid():
        confirmed = form.save(commit=False)
        confirmed.is_dataset_confirmed = True
        confirmed.save()
        messages.success(request, '데이터셋이 확정되었습니다.')
    else:
        messages.error(request, '데이터셋 확정에 실패했습니다.')
    return redirect('source_data:upload_detail', pk=pk)


@require_POST
def delete_upload(request, pk):
    """삭제는 upload.delete() 한 줄로 끝난다 - parent_upload가 CASCADE라 zip을
    지우면 추출된 자식 파일 행도 함께 지워지고, post_delete 시그널
    (models._delete_file_on_upload_delete)이 부모/자식 각각의 실제 디스크 파일까지
    자동으로 정리한다. VALIDATING/LOADING 중에는 막는다 - 백그라운드 subprocess가
    이 행을 참조하며 실행 중이라, 지우면 나중에 finalize_load_run()이 이미 CASCADE로
    사라진 SourceFileLoadRun을 찾다가 예외를 낸다. 그 외 상태(적재까지 끝난 경우
    포함)는 SourceFileUpload가 Address/RoadName 등 도메인 모델을 참조하는 FK가
    전혀 없어(로더는 파일을 읽어 쓰기만 할 뿐 되돌아오는 참조가 없음) 자유롭게
    삭제해도 이미 적재된 데이터에 영향이 없다."""
    upload = get_object_or_404(SourceFileUpload, pk=pk)
    if upload.status in (UploadStatus.VALIDATING, UploadStatus.LOADING):
        messages.error(request, '검증/적재가 진행 중인 파일은 삭제할 수 없습니다. 완료된 뒤 다시 시도하세요.')
        return redirect('source_data:upload_detail', pk=pk)
    filename = upload.original_filename
    upload.delete()
    messages.success(request, f'"{filename}"을(를) 삭제했습니다.')
    return redirect('source_data:upload_list')


@require_POST
def trigger_run(request, pk):
    upload = get_object_or_404(SourceFileUpload, pk=pk)
    dry_run = request.POST.get('dry_run') == '1'
    force = request.POST.get('force') == '1'
    try:
        start_load_run(upload, dry_run=dry_run, triggered_by=_current_user(request), force=force)
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect('source_data:upload_detail', pk=pk)


@require_GET
def status_fragment(request, pk):
    upload = get_object_or_404(SourceFileUpload, pk=pk)
    return render(request, 'source_data/_status_fragment.html', {
        'upload': upload,
        'latest_run': upload.latest_load_run,
    })


@require_GET
def run_history_fragment(request, pk):
    """실행 이력 표 - status_fragment와 별개 엔드포인트지만 같은 자기-재기동 패턴을
    쓴다(설계 근거: 후속 수정, "로더 실행" 요약 배지는 htmx로 자동 갱신되는데 이
    표는 페이지 최초 로드 시점 스냅샷에 멈춰 있어 실행이 끝나도 계속 "실행 중"으로
    보이던 문제). 위 status_fragment를 재사용하지 않고 별도로 둔 이유: 화면에서
    두 카드가 서로 다른 <div>(로더 실행/실행 이력)라 레이아웃을 안 바꾸면서
    독립적으로 갱신되게 하려면 각자 자기 자신을 폴링하는 편이 더 단순하다."""
    upload = get_object_or_404(SourceFileUpload, pk=pk)
    return render(request, 'source_data/_run_history_fragment.html', {
        'upload': upload,
        'runs': upload.load_runs.all(),
        'latest_run': upload.latest_load_run,
    })
