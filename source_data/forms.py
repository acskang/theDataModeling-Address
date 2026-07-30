from django import forms

from .models import SourceFileUpload


class SourceFileUploadForm(forms.Form):
    file = forms.FileField(label='원천파일(zip 또는 txt)')


class ConfirmDatasetForm(forms.ModelForm):
    class Meta:
        model = SourceFileUpload
        fields = ['source_dataset']
