# config/asgi.py
import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

# Django ko pehle initialize karo (models import se pehle)
django_asgi_app = get_asgi_application()

# Ab apna custom JWT middleware import karo (jo hum neeche banayenge)
from chessin.src.WebSocket.ws_auth import JWTAuthMiddleware
from chessin.src.WebSocket.ws_routing import websocket_urlpatterns

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": AllowedHostsOriginValidator(
        JWTAuthMiddleware(URLRouter(websocket_urlpatterns))
    ),
})