from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class WikiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "wiki"
    verbose_name = gettext_lazy("Documentazione")
