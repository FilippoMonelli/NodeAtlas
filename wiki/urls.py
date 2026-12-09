from django.urls import path

from . import views

urlpatterns = [
    path("", views.space_list, name="wiki-home"),
    path("new-page/", views.new_from_board, name="wiki-new-from-board"),
    path("api/link-boards/", views.link_boards, name="wiki-link-boards"),
    path("api/link-boards/<slug:board_id>/nodes/", views.link_nodes, name="wiki-link-nodes"),
    path("api/boards/<slug:board_id>/pages/", views.board_pages, name="wiki-board-pages"),
    path("<slug:space_id>/", views.space_detail, name="wiki-space"),
    path("<slug:space_id>/settings/", views.space_settings, name="wiki-space-settings"),
    path("<slug:space_id>/share/", views.space_share, name="wiki-space-share"),
    path("<slug:space_id>/delete/", views.space_delete, name="wiki-space-delete"),
    path("<slug:space_id>/new/", views.page_new, name="wiki-page-new"),
    path("<slug:space_id>/preview/", views.preview, name="wiki-preview"),
    path("<slug:space_id>/pages/<slug:slug>/", views.page_detail, name="wiki-page"),
    path("<slug:space_id>/pages/<slug:slug>/edit/", views.page_edit, name="wiki-page-edit"),
    path("<slug:space_id>/pages/<slug:slug>/delete/", views.page_delete, name="wiki-page-delete"),
    path("<slug:space_id>/pages/<slug:slug>/history/", views.page_history, name="wiki-page-history"),
    path("<slug:space_id>/pages/<slug:slug>/history/<int:version_id>/", views.version_detail, name="wiki-version"),
    path("<slug:space_id>/pages/<slug:slug>/history/<int:version_id>/restore/", views.version_restore, name="wiki-version-restore"),
    path("<slug:space_id>/pages/<slug:slug>/files/", views.attachment_upload, name="wiki-file-upload"),
    path("<slug:space_id>/pages/<slug:slug>/files/<int:file_id>/", views.attachment_get, name="wiki-file"),
    path("<slug:space_id>/pages/<slug:slug>/files/<int:file_id>/delete/", views.attachment_delete, name="wiki-file-delete"),
]
