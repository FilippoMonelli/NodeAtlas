from django.contrib.auth import views as auth_views
from django.urls import path

from . import api, views

urlpatterns = [
    path("", views.board_list, name="board-list"),
    path("esporta/", views.boards_export, name="boards-export"),
    path("importa/", views.boards_import, name="boards-import"),
    path("b/<slug:public_id>/", views.board_editor, name="board-editor"),
    path("b/<slug:public_id>/condividi/", views.board_share, name="board-share"),
    path("b/<slug:public_id>/duplica/", views.board_duplicate, name="board-duplicate"),
    path("b/<slug:public_id>/importa/", views.board_import, name="board-import"),
    path("b/<slug:public_id>/importa/template.ods", views.board_import_template, name="board-import-template"),
    path("b/<slug:public_id>/elimina/", views.board_delete, name="board-delete"),
    path("profilo/", views.profile, name="profile"),
    path("profilo/immagine/", views.profile_avatar, name="profile-avatar"),
    path("profilo/tema/", views.profile_theme, name="profile-theme"),
    path("profilo/elenco/", views.profile_board_list, name="profile-board-list"),
    path("accedi/", auth_views.LoginView.as_view(), name="login"),
    path("esci/", auth_views.LogoutView.as_view(), name="logout"),
    path("api/health", api.health, name="api-health"),
    path("api/boards/", api.board_collection, name="api-boards"),
    path("api/boards/<slug:public_id>/", api.board_detail, name="api-board"),
    path("api/boards/<slug:public_id>/subprojects/", api.subproject_status, name="api-subprojects"),
    path("api/boards/<slug:public_id>/subproject-candidates/", api.subproject_candidates, name="api-subproject-candidates"),
    path("api/boards/<slug:public_id>/versions/", api.version_collection, name="api-versions"),
    path("api/boards/<slug:public_id>/versions/<int:version_id>/", api.version_detail, name="api-version"),
    path("api/boards/<slug:public_id>/versions/<int:version_id>/restore/", api.version_restore, name="api-version-restore"),
]
