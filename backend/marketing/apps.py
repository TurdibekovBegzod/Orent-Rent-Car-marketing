from django.apps import AppConfig


class MarketingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "marketing"
    verbose_name = "Marketing ulanishlari"

    def ready(self) -> None:
        from django.conf import settings
        from django.core import checks

        @checks.register(checks.Tags.security)
        def encryption_key(app_configs, **kwargs):  # noqa: ANN001 — Django's check signature
            """FIELD_ENCRYPTION_KEY, if given, must be a Fernet key: the deploy stops before a key that opens nothing."""
            from cryptography.fernet import Fernet

            key = str(getattr(settings, "FIELD_ENCRYPTION_KEY", "") or "").strip()
            if not key:
                return []
            try:
                Fernet(key.encode())
            except (ValueError, TypeError):
                return [checks.Error("FIELD_ENCRYPTION_KEY Fernet kaliti emas (44 belgili base64).",
                                     hint='python -c "from cryptography.fernet import Fernet; '
                                          'print(Fernet.generate_key().decode())"', id="marketing.E001")]
            return []
