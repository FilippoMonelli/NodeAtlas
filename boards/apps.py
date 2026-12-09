from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class BoardsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "boards"
    verbose_name = gettext_lazy("Lavagne")
