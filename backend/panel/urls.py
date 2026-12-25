from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("", views.panel_page, name="page"),
    path("login/", views.login_page, name="login"),
]

auth_urlpatterns = [
    path("state", views.auth_state, name="auth-state"),
    path("me", views.auth_me, name="auth-me"),
    path("login", views.auth_login, name="auth-login"),
    path("logout", views.auth_logout, name="auth-logout"),
    path("password", views.auth_password, name="auth-password"),
]
