from django.urls import path

from . import views

app_name = "resumes"

urlpatterns = [
    path("", views.ResumeListView.as_view(), name="list"),
    path("upload/", views.upload, name="upload"),
    path("<int:pk>/", views.ResumeDetailView.as_view(), name="detail"),
    path("<int:pk>/delete/", views.delete, name="delete"),
    path("<int:pk>/matches/", views.matches, name="matches"),
]
