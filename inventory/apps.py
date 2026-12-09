from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class InventoryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "inventory"
    verbose_name = gettext_lazy("Inventario")

    def ready(self):
        from django.db.models.signals import post_save

        from boards.models import Board
        from boards.signals import board_saved

        from .sync import on_board_model_saved, on_board_saved

        board_saved.connect(on_board_saved, dispatch_uid="inventory-sync")
        # Boards created or saved directly (Board.objects.create, admin): the inventory follows them too.
        post_save.connect(on_board_model_saved, sender=Board, dispatch_uid="inventory-sync-model")
