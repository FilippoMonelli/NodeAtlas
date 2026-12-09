"""Signals other apps listen to (the inventory follows the drawing of the network boards)."""

from django.dispatch import Signal

# Sent inside the save transaction, after a board's content is saved: board, data, origin, author.
# `origin` is "imported" for bulk imports and archive imports, "" for edits.
board_saved = Signal()
