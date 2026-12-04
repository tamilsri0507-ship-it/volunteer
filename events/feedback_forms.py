from django import forms
from .models import EventFeedback


class EventFeedbackForm(forms.ModelForm):
    """Star rating and comment form for completed/attended events."""

    RATING_CHOICES = [
        (5, '5 Stars – Excellent'),
        (4, '4 Stars – Very Good'),
        (3, '3 Stars – Good'),
        (2, '2 Stars – Fair'),
        (1, '1 Star – Needs Improvement'),
    ]

    rating = forms.TypedChoiceField(
        choices=RATING_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = EventFeedback
        fields = ('rating', 'comment')
        widgets = {
            'comment': forms.Textarea(
                attrs={
                    'rows': 3,
                    'class': 'form-control',
                    'placeholder': 'Share your experience, highlights, or suggestions...',
                }
            ),
        }
