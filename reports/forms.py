from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from .models import Report, UserProfile
from core.models import Institution


class InstitutionUserRegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=30, required=True)
    last_name = forms.CharField(max_length=30, required=True)
    institution_code = forms.CharField(
        max_length=20, required=True,
        help_text='Enter your institution code provided by your institution admin.'
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'password1', 'password2']


class LoginForm(forms.Form):
    username = forms.CharField(max_length=150)
    password = forms.CharField(widget=forms.PasswordInput)


class ResourceUploadForm(forms.Form):
    """Up to 10 files per submit; files validated in the view (size, extension, count)."""
    title = forms.CharField(
        max_length=255,
        widget=forms.TextInput(attrs={
            'class': 'ti',
            'placeholder': 'e.g. Data Structures (file name is added when you upload multiple files)',
        }),
    )


class ScanUploadForm(forms.Form):
    title = forms.CharField(
        max_length=255,
        widget=forms.TextInput(attrs={
            'class': 'title-input',
            'placeholder': 'Document title',
            'id': 'scanTitle',
        }),
    )
    file = forms.FileField(
        required=False,
        widget=forms.FileInput(attrs={
            'class': 'form-input',
            'accept': '.pdf,.docx,.txt',
            'id': 'fileInput',
            'style': 'display:none',
        }),
    )
    paste_text = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'id': 'pasteText',
            'rows': 14,
            'placeholder': 'Paste the text you want to check for similarity…',
            'class': 'paste-textarea',
        }),
    )

    def clean(self):
        data = super().clean()
        f = data.get('file')
        paste = (data.get('paste_text') or '').strip()
        has_file = bool(f and getattr(f, 'name', ''))
        if has_file and paste:
            raise ValidationError('Use either file upload or pasted text, not both.')
        if not has_file and not paste:
            raise ValidationError('Upload a file or paste text to scan.')
        data['paste_text'] = paste
        return data


class UserRoleForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ['role', 'status']
