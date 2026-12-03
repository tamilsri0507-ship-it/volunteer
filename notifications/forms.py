from django import forms
from events.models import Event, Zone
from .models import Announcement


class AnnouncementForm(forms.ModelForm):
    """Form for publishing organizer/admin announcements."""

    class Meta:
        model = Announcement
        fields = ('title', 'priority', 'event', 'zone', 'message')
        widgets = {
            'message': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if self.user and not self.user.is_admin_role:
            self.fields['event'].queryset = Event.objects.filter(organizer=self.user)
        else:
            self.fields['event'].queryset = Event.objects.all()
        self.fields['zone'].queryset = Zone.objects.filter(is_active=True)
        self.fields['event'].required = False
        self.fields['zone'].required = False
        for field in self.fields.values():
            css_class = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            field.widget.attrs.setdefault('class', css_class)
