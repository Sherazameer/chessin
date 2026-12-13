# chessin/src/router/at_urls.py
"""
API URL configuration — single router, DRY root endpoint.

URL tree:
    /api/                          → API root (auto-generated)
    /api/auth/login/               → AuthApi.login
    /api/auth/register/            → AuthApi.register
    /api/auth/logout/              → AuthApi.logout
    /api/auth/refresh/             → AuthApi.refresh_token
    /api/auth/users/               → UserApiViewSet
    /api/auth/accounts/            → AccountApi
    /api/time/                     → TimeApiViewSet
    /api/lobby/                    → GameLobbyApiViewSet
    /api/chess/games/              → ChessApiViewSet
    /api/chess/new-game/           → ChessApiViewSet.new_game (via alias)
"""
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from django.http import JsonResponse

from chessin.src.Api import (
    AccountApi, AuthApi, UserApi,
    TimeApi, GameLobbyApi, ChessApi,
)


# ---------------------------------------------------------------------------
# DRF ViewSets — single source of truth
# ---------------------------------------------------------------------------
router = DefaultRouter()
router.register(r'auth/users',    UserApi.UserApiViewSet,          basename='users')
router.register(r'auth/accounts', AccountApi.AccountApi,           basename='accounts')
router.register(r'time',          TimeApi.TimeApiViewSet,          basename='time')
router.register(r'lobby',         GameLobbyApi.GameLobbyApiViewSet, basename='lobby')
router.register(r'chess/games',   ChessApi.ChessApiViewSet,        basename='chess-games')


# ---------------------------------------------------------------------------
# Function-based auth views (no ViewSet — just plain functions)
# ---------------------------------------------------------------------------
auth_patterns = [
    path('login/',    AuthApi.login,         name='api-login'),
    path('register/', AuthApi.register,      name='api-register'),
    path('logout/',   AuthApi.logout,        name='api-logout'),
    path('refresh/',  AuthApi.refresh_token, name='api-refresh'),
]


# ---------------------------------------------------------------------------
# API root — auto-generated from router + auth patterns
# ---------------------------------------------------------------------------
def api_root(request):
    """
    Auto-discover endpoints from DRF router + auth patterns.

    Koi manual list nahi — naya ViewSet/action add karo, root auto-updates.
    """
    endpoints = {
        'auth': {
            url.name: '/' + str(url.pattern)
            for url in auth_patterns
        },
        'router': {
            pattern.name: '/' + str(pattern.pattern)
            for pattern in router.get_urls()
            if hasattr(pattern, 'name') and pattern.name
        },
    }
    return JsonResponse({
        'message': 'Chess API v1',
        'endpoints': endpoints,
    })


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------
urlpatterns = [
    path('', api_root, name='api-root'),          # → /api/
    path('auth/', include(auth_patterns)),        # → /api/auth/
    path('', include(router.urls)),               # → /api/users/, /api/time/, etc.
]