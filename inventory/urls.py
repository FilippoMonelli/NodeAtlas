from django.urls import path

from . import api

urlpatterns = [
    path("api/inventory/boards/", api.board_collection, name="api-inventory-boards"),
    path("api/inventory/summary/", api.summary, name="api-inventory-summary"),
    path("api/inventory/map/", api.board_map, name="api-inventory-map"),
    path("api/inventory/events/", api.event_collection, name="api-inventory-events"),
    path("api/inventory/assets/", api.asset_collection, name="api-inventory-assets"),
    path("api/inventory/assets/<int:asset_id>/", api.asset_detail, name="api-inventory-asset"),
    path("api/inventory/assets/<int:asset_id>/history/", api.asset_history, name="api-inventory-asset-history"),
    path("api/inventory/relations/", api.relation_collection, name="api-inventory-relations"),
    path("api/inventory/relations/<int:relation_id>/", api.relation_detail, name="api-inventory-relation"),
]
