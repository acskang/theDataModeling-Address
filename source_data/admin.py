from django.contrib import admin

from .models import SourceFileLoadRun, SourceFileUpload


class SourceFileLoadRunInline(admin.TabularInline):
    model = SourceFileLoadRun
    extra = 0
    fields = (
        'is_dry_run', 'status', 'started_at', 'finished_at',
        'read_count', 'created_count', 'updated_count', 'skipped_count', 'error_count',
    )
    readonly_fields = fields
    can_delete = False


@admin.register(SourceFileUpload)
class SourceFileUploadAdmin(admin.ModelAdmin):
    list_display = (
        'original_filename', 'is_archive', 'source_dataset', 'is_dataset_confirmed',
        'status', 'uploaded_at',
    )
    list_filter = ('status', 'source_dataset', 'is_archive', 'is_dataset_confirmed')
    search_fields = ('original_filename',)
    inlines = [SourceFileLoadRunInline]


@admin.register(SourceFileLoadRun)
class SourceFileLoadRunAdmin(admin.ModelAdmin):
    list_display = (
        'upload', 'is_dry_run', 'status', 'started_at', 'finished_at',
        'read_count', 'created_count', 'updated_count', 'skipped_count', 'error_count',
    )
    list_filter = ('status', 'is_dry_run')
    search_fields = ('upload__original_filename',)
