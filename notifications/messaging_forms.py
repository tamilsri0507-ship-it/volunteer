from django import forms
from django.contrib.auth import get_user_model
from events.models import Event
from volunteers.models import UserRole
from .models import DirectMessage


class DirectMessageForm(forms.ModelForm):
    """Form for volunteer-organizer messaging."""

    class Meta:
        model = DirectMessage
        fields = ('recipient', 'event', 'subject', 'body')
        widgets = {
            'body': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Write your message...'}),
        }

    def __init__(self, *args, **kwargs):
        self.sender = kwargs.pop('sender', None)
        super().__init__(*args, **kwargs)
        User = get_user_model()
        qs = User.objects.filter(is_active=True)
        if self.sender:
            qs = qs.exclude(pk=self.sender.pk)
            if self.sender.is_volunteer:
                qs = qs.filter(role__code__in=[UserRole.ORGANIZER, UserRole.ZONE_LEAD, UserRole.ADMIN])
        self.fields['recipient'].queryset = qs.order_by('first_name', 'username')
        self.fields['event'].queryset = Event.objects.all().order_by('title')
        self.fields['event'].required = False
        for field in self.fields.values():
            css_class = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            field.widget.attrs.setdefault('class', css_class)
