"""Root URL configuration for TaskFlow."""
from django.contrib import admin
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic import RedirectView

from tasks.views import health_check

admin.site.site_header = "TaskFlow Administration"
admin.site.site_title = "TaskFlow Admin"
admin.site.index_title = "Task Management System"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("accounts/", include("django.contrib.auth.urls")),
    # Plain JSON endpoint used by the Docker healthcheck and to prove that
    # the web container can reach the database container.
    path("health/", health_check, name="health"),
    # Browsers request /favicon.ico on their own; point them at the SVG icon
    # instead of filling the container log with "Not Found" warnings.
    path("favicon.ico", RedirectView.as_view(url=static("img/favicon.svg"), permanent=True)),
    path("", include("tasks.urls")),
]
