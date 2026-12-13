# chessin/src/websocket/websocket_auth.py
"""
JWT + Session WebSocket authentication.

Priority:
    1. ?token=<jwt>            (query string — for mobile/clients)
    2. session cookie          (browser — after HTTP login)
    3. AnonymousUser           (rejected by consumer.connect)
"""
from urllib.parse import parse_qs

from channels.middleware import BaseMiddleware
from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth import get_user_model

import logging

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# JWT token → User
# ---------------------------------------------------------------------------
@database_sync_to_async
def get_user_from_jwt(token):
    try:
        from rest_framework_simplejwt.tokens import AccessToken
        User = get_user_model()
        validated = AccessToken(token)
        user_id = validated['user_id']
        return User.objects.get(id=user_id, is_active=True)
    except Exception as exc:
        logger.debug("WS JWT auth failed: %s", exc)
        return AnonymousUser()


# ---------------------------------------------------------------------------
# Session cookie → User
# ---------------------------------------------------------------------------
@database_sync_to_async
def get_user_from_session(session_key):
    try:
        from django.contrib.sessions.models import Session
        from django.utils import timezone
        User = get_user_model()

        session = Session.objects.get(
            session_key=session_key,
            expire_date__gt=timezone.now(),
        )
        data = session.get_decoded()
        user_id = data.get('_auth_user_id')
        if not user_id:
            return AnonymousUser()
        return User.objects.get(id=user_id, is_active=True)
    except Exception as exc:
        logger.debug("WS session auth failed: %s", exc)
        return AnonymousUser()


# ---------------------------------------------------------------------------
# Cookie parsing (scope['headers'])
# ---------------------------------------------------------------------------
def _get_cookies(scope):
    cookies = {}
    for name, value in scope.get('headers', []):
        if name == b'cookie':
            for pair in value.decode().split(';'):
                if '=' in pair:
                    k, v = pair.strip().split('=', 1)
                    cookies[k] = v
    return cookies


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
class JWTAuthMiddleware(BaseMiddleware):
    """
    Attaches `scope['user']` from:
        - ?token=<jwt> query string
        - sessionid cookie
    """

    async def __call__(self, scope, receive, send):
        scope['user'] = AnonymousUser()

        # 1. Query-string JWT
        qs = scope.get('query_string', b'').decode()
        params = parse_qs(qs)
        token = params.get('token', [None])[0]

        if token:
            scope['user'] = await get_user_from_jwt(token)
        else:
            # 2. Session cookie
            cookies = _get_cookies(scope)
            session_key = cookies.get('sessionid')
            if session_key:
                scope['user'] = await get_user_from_session(session_key)

        return await super().__call__(scope, receive, send)