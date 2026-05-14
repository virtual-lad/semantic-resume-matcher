from django.urls import path

from . import views

app_name = "matching"

urlpatterns = [
    path("text/", views.text_match, name="text_match"),
]
