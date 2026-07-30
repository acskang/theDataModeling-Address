"""기존 SourceFileUpload 행에 content_hash를 소급 계산한다(후속 수정,
doc/design/source-file-management-design-proposal.md 참고) - 이 기능이 지금부터
업로드되는 파일만이 아니라 이미 디스크에 있는 실제 파일에도 곧바로 적용되게 하기
위함. 파일이 이미 지워졌거나 없는 행(orphan)은 조용히 건너뛴다 - 이 마이그레이션의
목적과 무관한 문제라 실패시키지 않는다. services.compute_content_hash를 재사용하지
않고 로직을 그대로 복제한 이유: 마이그레이션은 미래에 services.py가 바뀌어도
독립적으로 재현 가능해야 한다(Django 마이그레이션 관례)."""

import hashlib

from django.db import migrations

HASH_CHUNK_BYTES = 1024 * 1024


def backfill_content_hash(apps, schema_editor):
    SourceFileUpload = apps.get_model('source_data', 'SourceFileUpload')
    for upload in SourceFileUpload.objects.exclude(file='').iterator():
        try:
            digest = hashlib.sha256()
            with open(upload.file.path, 'rb') as f:
                for chunk in iter(lambda: f.read(HASH_CHUNK_BYTES), b''):
                    digest.update(chunk)
        except (FileNotFoundError, ValueError):
            continue
        upload.content_hash = digest.hexdigest()
        upload.save(update_fields=['content_hash'])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('source_data', '0004_sourcefileupload_content_hash'),
    ]

    operations = [
        migrations.RunPython(backfill_content_hash, noop_reverse),
    ]
