from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Task

User = get_user_model()


class UserChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, user):
        full_name = user.get_full_name()
        return f"{full_name} ({user.username})" if full_name else user.username


class TaskForm(forms.ModelForm):
    assigned_to = UserChoiceField(
        queryset=User.objects.filter(is_active=True).order_by("first_name", "username"),
        required=False,
        empty_label="— Unassigned —",
        label="Assign to",
    )

    class Meta:
        model = Task
        fields = ["title", "description", "status", "priority", "due_date", "assigned_to"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Prepare the sprint report", "autofocus": True}),
            "description": forms.Textarea(attrs={"rows": 5, "placeholder": "What needs to be done? Add details, links or acceptance criteria."}),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 3:
            raise forms.ValidationError("The title must be at least 3 characters long.")
        return title

    def clean_due_date(self):
        due_date = self.cleaned_data.get("due_date")
        is_new = self.instance.pk is None
        if is_new and due_date and due_date < timezone.localdate():
            raise forms.ValidationError("The due date cannot be in the past.")
        return due_date


class TaskFilterForm(forms.Form):
    SCOPE_CHOICES = [
        ("all", "All tasks"),
        ("assigned", "Assigned to me"),
        ("created", "Created by me"),
        ("overdue", "Overdue"),
    ]
    SORT_CHOICES = [
        ("newest", "Newest first"),
        ("oldest", "Oldest first"),
        ("due_date", "Due date"),
        ("priority", "Priority"),
        ("title", "Title (A–Z)"),
    ]

    q = forms.CharField(required=False, label="Search", widget=forms.TextInput(attrs={"placeholder": "Search title or description…"}))
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + Task.Status.choices)
    priority = forms.ChoiceField(required=False, choices=[("", "All priorities")] + Task.Priority.choices)
    scope = forms.ChoiceField(required=False, choices=SCOPE_CHOICES)
    sort = forms.ChoiceField(required=False, choices=SORT_CHOICES)


class CommentForm(forms.Form):
    body = forms.CharField(
        label="Add a comment",
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Write an update or ask a question…"}),
    )
