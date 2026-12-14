from django.contrib import admin

from .models import ActivityLog, Comment, Notification, Task


class CommentInline(admin.TabularInline):
    model = Comment
    extra = 0


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "priority", "assigned_to", "created_by", "due_date", "created_at")
    list_filter = ("status", "priority", "due_date")
    search_fields = ("title", "description")
    autocomplete_fields = ("assigned_to", "created_by")
    inlines = [CommentInline]


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "event_type", "message", "is_read", "created_at")
    list_filter = ("event_type", "is_read")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("task_title", "actor", "event_type", "description", "created_at")
    list_filter = ("event_type",)
    search_fields = ("task_title", "description")
