from django.apps import AppConfig


class AcademicoConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "academico"

    def ready(self):
        from . import seguridad  # noqa: F401  (registra las señales de ingreso, salida e intentos fallidos)
