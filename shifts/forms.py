from django import forms
from events.models import Event, Zone
from .models import Shift


class ShiftForm(forms.ModelForm):
    """Form for creating and editing shifts with capacity & schedule validation."""

    class Meta:
        model = Shift
        fields = (
            'event',
            'zone',
            'title',
            'description',
            'date',
            'start_time',
            'end_time',
            'max_capacity',
            'status',
        )
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if self.user and not self.user.is_admin_role:
            self.fields['event'].queryset = Event.objects.filter(organizer=self.user).order_by('start_date')
        else:
            self.fields['event'].queryset = Event.objects.all().order_by('start_date')

        self.fields['zone'].queryset = Zone.objects.filter(is_active=True).order_by('name')

        for field in self.fields.values():
            css_class = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            field.widget.attrs.setdefault('class', css_class)
