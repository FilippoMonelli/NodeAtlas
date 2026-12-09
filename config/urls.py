from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from config import features

# Admin panel titles: in boards/admin.py

urlpatterns = [
    path("admin/", admin.site.urls),
    path("docs/", include("wiki.urls")),
    # optional features (config/features.py), before the boards: those catch the remaining paths
    *[path(prefix, include(module)) for prefix, module in features.collect(settings.FEATURES, "urls")],
    path("", include("inventory.urls")),
    path("", include("boards.urls")),
]
