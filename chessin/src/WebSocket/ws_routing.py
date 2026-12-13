from django.urls import path
from chessin.src.WebSocket.ws_consumers import WsConsumer

websocket_urlpatterns = [
    path('ws/chess/', WsConsumer.as_asgi()),
]