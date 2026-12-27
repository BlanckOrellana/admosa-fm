from django import forms
from django.utils.translation import gettext_lazy


class FileUploadForm(forms.Form):
    file = forms.FileField(
        label=gettext_lazy("File"),
        widget=forms.ClearableFileInput(
            attrs={
                "class": "form-control",
                "accept": ".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg",
            }
        ),
    )
