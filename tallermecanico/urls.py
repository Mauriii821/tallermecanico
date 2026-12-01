from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Taller Mecánico - Administración"
admin.site.site_title = "Taller Mecánico"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("app.urls")),
]
