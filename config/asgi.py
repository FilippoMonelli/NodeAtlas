"""
ASGI entry point: HTTP goes to Django as usual. With the dashboard feature (config/features.py), WebSocket
(/ws/...) goes to the real-time updates of the dashboard and of the kiosk screen (dashboard/realtime.py).
Served by gunicorn with Uvicorn workers (see Dockerfile).
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django_app = get_asgi_application()  # before importing anything that touches the models

from config import features  # noqa: E402

application = django_app
if features.enabled("dashboard"):
    from channels.auth import AuthMiddlewareStack
    from channels.routing import ProtocolTypeRouter, URLRouter
    from channels.security.websocket import AllowedHostsOriginValidator

    from dashboard.routing import websocket_urlpatterns

    application = ProtocolTypeRouter({
        "http": django_app,
        # Origin checked against ALLOWED_HOSTS (no cross-site WebSocket), session read from the cookie.
        "websocket": AllowedHostsOriginValidator(AuthMiddlewareStack(URLRouter(websocket_urlpatterns))),
    })
