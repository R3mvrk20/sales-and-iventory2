from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("settings/", views.settings_page, name="settings"),
    path("activity/", views.activity_log, name="activity_log"),
    path("backup/", views.backup_page, name="backup"),
    path("backup/download/", views.backup_download, name="backup_download"),
    path("backup/save/", views.backup_save, name="backup_save"),
    path("backup/restore/", views.backup_restore, name="backup_restore"),
]
