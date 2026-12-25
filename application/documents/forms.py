from django import forms


class FileUploadForm(forms.Form):
    file = forms.FileField(
        label="File",
        widget=forms.ClearableFileInput(
            attrs={
                "class": "form-control",
                "accept": ".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg",
            }
        ),
    )
