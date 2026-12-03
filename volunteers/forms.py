from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from .models import User, UserRole, Volunteer


class RegistrationForm(UserCreationForm):
    """Public registration form creating a Volunteer account."""

    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)
    phone = forms.CharField(max_length=20, required=False)
    skills = forms.CharField(
        max_length=255,
        required=False,
        help_text='Optional: e.g., First Aid, Crowd Management, Logistics',
    )
    availability = forms.CharField(
        max_length=120,
        required=False,
        initial='Weekends & Evenings',
    )

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'phone', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault('class', 'form-control')
            field.widget.attrs.setdefault('placeholder', field.label)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.phone = self.cleaned_data.get('phone', '')
        volunteer_role, _ = UserRole.objects.get_or_create(
            code=UserRole.VOLUNTEER,
            defaults={'name': 'Volunteer'},
        )
        user.role = volunteer_role
        if commit:
            user.save()
            profile, _ = Volunteer.objects.get_or_create(user=user)
            profile.skills = self.cleaned_data.get('skills', '')
            profile.availability = self.cleaned_data.get('availability', '') or 'Weekends & Evenings'
            profile.save()
        return user


class CustomLoginForm(AuthenticationForm):
    """Bootstrap-styled login form."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update(
            {'class': 'form-control form-control-lg', 'placeholder': 'Enter username'}
        )
        self.fields['password'].widget.attrs.update(
            {'class': 'form-control form-control-lg', 'placeholder': 'Enter password'}
        )


class ProfileUpdateForm(forms.ModelForm):
    """Allows users to update personal contact info and volunteer profile."""

    skills = forms.CharField(max_length=255, required=False)
    availability = forms.CharField(max_length=120, required=False)
    emergency_contact = forms.CharField(max_length=120, required=False)
    bio = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}), required=False)

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'phone', 'organization')

    def __init__(self, *args, **kwargs):
        self.volunteer_profile = kwargs.pop('volunteer_profile', None)
        super().__init__(*args, **kwargs)
        if self.volunteer_profile:
            self.fields['skills'].initial = self.volunteer_profile.skills
            self.fields['availability'].initial = self.volunteer_profile.availability
            self.fields['emergency_contact'].initial = self.volunteer_profile.emergency_contact
            self.fields['bio'].initial = self.volunteer_profile.bio
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def save(self, commit=True):
        user = super().save(commit=commit)
        if self.volunteer_profile and commit:
            self.volunteer_profile.skills = self.cleaned_data.get('skills', '')
            self.volunteer_profile.availability = self.cleaned_data.get('availability', '')
            self.volunteer_profile.emergency_contact = self.cleaned_data.get('emergency_contact', '')
            self.volunteer_profile.bio = self.cleaned_data.get('bio', '')
            self.volunteer_profile.save()
        return user


class AdminUserRoleForm(forms.ModelForm):
    """Allows administrators to assign user roles and account active state."""

    class Meta:
        model = User
        fields = ('role', 'is_active')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['role'].widget.attrs.update({'class': 'form-select form-select-sm'})
        self.fields['is_active'].widget.attrs.update({'class': 'form-check-input'})
