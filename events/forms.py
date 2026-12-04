from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from volunteers.models import UserRole
from .models import Event, Zone


class EventForm(forms.ModelForm):
    """Form for creating and updating volunteer events."""

    class Meta:
        model = Event
        fields = (
            'title',
            'description',
            'location',
            'city',
            'latitude',
            'longitude',
            'start_date',
            'end_date',
            'status',
            'people_helped_estimate',
        )
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            field.widget.attrs.setdefault('class', css_class)


class ZoneForm(forms.ModelForm):
    """Form for creating and assigning operational zones."""

    class Meta:
        model = Zone
        fields = ('name', 'code', 'location_description', 'lead', 'is_active')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        User = get_user_model()
        self.fields['lead'].queryset = User.objects.filter(
            is_active=True,
            role__code__in=[UserRole.ZONE_LEAD, UserRole.ORGANIZER, UserRole.ADMIN],
        ).order_by('first_name', 'username')
        self.fields['lead'].required = False
        for name, field in self.fields.items():
            if name == 'is_active':
                field.widget.attrs.setdefault('class', 'form-check-input')
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs.setdefault('class', 'form-select')
            else:
                field.widget.attrs.setdefault('class', 'form-control')
