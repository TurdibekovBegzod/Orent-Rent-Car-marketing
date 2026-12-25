from django.urls import path

from . import views

app_name = "instagram"

urlpatterns = [
    path("webhook/", views.webhook, name="webhook"),
]
