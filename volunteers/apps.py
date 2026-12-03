from django.apps import AppConfig
from django.db.models.signals import post_migrate


class VolunteersConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'volunteers'

    def ready(self):
        from .signals import ensure_default_roles
        import volunteers.signals  # noqa: F401

        post_migrate.connect(ensure_default_roles, sender=self)
