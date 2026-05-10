from django import forms
from django.contrib.auth.models import User
from .models import Institution, Subscription, SubscriptionPackage


class CreateInstitutionAdminForm(forms.Form):
    """Form for SuperAdmin to create the first admin user for an institution."""
    username = forms.CharField(max_length=150, widget=forms.TextInput(attrs={
        'class': 'form-input', 'placeholder': 'Username for the admin'
    }))
    email = forms.EmailField(widget=forms.EmailInput(attrs={
        'class': 'form-input', 'placeholder': 'admin@institution.com'
    }))
    first_name = forms.CharField(max_length=30, widget=forms.TextInput(attrs={
        'class': 'form-input', 'placeholder': 'First name'
    }))
    last_name = forms.CharField(max_length=30, widget=forms.TextInput(attrs={
        'class': 'form-input', 'placeholder': 'Last name'
    }))
    password = forms.CharField(widget=forms.PasswordInput(attrs={
        'class': 'form-input', 'placeholder': 'Temporary password'
    }))

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError('This username is already taken.')
        return username


class InstitutionRegistrationForm(forms.ModelForm):
    class Meta:
        model = Institution
        fields = ['name', 'registration_no', 'pan_no', 'email', 'phone', 'address', 'website']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Institution name'}),
            'registration_no': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Registration number'}),
            'pan_no': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'PAN number'}),
            'email': forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'Contact email'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Phone number'}),
            'address': forms.Textarea(attrs={'class': 'form-input', 'rows': 2, 'placeholder': 'Address'}),
            'website': forms.URLInput(attrs={'class': 'form-input', 'placeholder': 'https://...'}),
        }


class InstitutionEditForm(forms.ModelForm):
    class Meta:
        model = Institution
        fields = ['name', 'email', 'phone', 'address', 'website', 'status']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input'}),
            'email': forms.EmailInput(attrs={'class': 'form-input'}),
            'phone': forms.TextInput(attrs={'class': 'form-input'}),
            'address': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
            'website': forms.URLInput(attrs={'class': 'form-input'}),
            'status': forms.Select(attrs={'class': 'form-input'}),
        }


class SubscriptionCreateForm(forms.ModelForm):
    package = forms.ModelChoiceField(
        queryset=SubscriptionPackage.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-input'})
    )

    class Meta:
        model = Subscription
        fields = ['package', 'billing_cycle', 'payment_reference', 'notes']
        widgets = {
            'billing_cycle': forms.Select(attrs={'class': 'form-input'}),
            'payment_reference': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Payment reference'}),
            'notes': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }
