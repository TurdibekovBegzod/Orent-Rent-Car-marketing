from datetime import timedelta

from django.apps import AppConfig


def _session_ends(sender, request, user, **kwargs):
    """Every sign-in (the panel's and the admin's) gets a session that ends SESSION_MINUTES after it, however busy the
    person is: then the server forgets it and asks for the login again. A fixed time, not one that moves with each
    request (set_expiry with a datetime is kept as is when the session is saved again)."""
    from django.conf import settings
    from django.utils import timezone

    if request is not None and hasattr(request, "session"):
        request.session.set_expiry(timezone.now() + timedelta(minutes=settings.SESSION_MINUTES))


class PanelConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "panel"
    verbose_name = "Boshqaruv paneli"

    def ready(self) -> None:
        from django.contrib.auth.signals import user_logged_in

        user_logged_in.connect(_session_ends, dispatch_uid="panel.session_ends")
