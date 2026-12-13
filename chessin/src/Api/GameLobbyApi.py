# chessin/src/Api/GameLobbyApi.py
from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import action

from chessin.src.Services.GameLobby import GameLobby
from chessin.src.authentication import DualAuthentication, CookieJWTAuthentication


class GameLobbyApiViewSet(viewsets.ViewSet):
    """
    Lobby API — pre-game matchmaking & online presence.

    Endpoints:
        GET    /api/lobby/                       → lobby data
        GET    /api/lobby/find-opponent/         → matchmaking
        POST   /api/lobby/start/                 → alias of find-opponent
        GET    /api/lobby/game-status/           → polling
        POST   /api/lobby/games/{game_id}/join/  → direct join
        GET    /api/lobby/active-users/          → online list
        GET    /api/lobby/current-user/          → self
    """

    authentication_classes = [DualAuthentication, CookieJWTAuthentication]
    permission_classes     = [IsAuthenticated]

    @property
    def lobby_service(self):
        if getattr(self, '_lobby_service', None) is None:
            self._lobby_service = GameLobby(self.request)
        return self._lobby_service

    # ------------------------------------------------------------------------
    # Response wrapper
    # ------------------------------------------------------------------------
    def _tagged(self, payload, status_code=status.HTTP_200_OK):
        tag, msg = self.lobby_service.actor_tag()
        if isinstance(payload, dict):
            merged = {**payload}
            merged.setdefault('message', msg)
            merged.setdefault('actor', tag)
            return Response(merged, status=status_code)
        if isinstance(payload, list):
            return Response(
                {'actor': tag, 'message': msg, 'data': payload},
                status=status_code,
            )
        return Response(
            {'actor': tag, 'message': msg, 'data': payload},
            status=status_code,
        )

    def _retag(self, resp):
        if not isinstance(resp, Response):
            return resp
        return self._tagged(resp.data, resp.status_code)

    def _serve(self, resp):
        return self._retag(resp) if isinstance(resp, Response) else resp

    # ========================================================================
    # GET /api/lobby/
    # ========================================================================
    def list(self, request):
        return self._tagged(self.lobby_service.get_lobby_data())

    # ========================================================================
    # GET /api/lobby/find-opponent/
    # ========================================================================
    @action(detail=False, methods=['get'], url_path='find-opponent')
    def find_opponent(self, request):
        return self._serve(self.lobby_service.find_opponent())

    # ========================================================================
    # POST /api/lobby/start/
    # ========================================================================
    @action(detail=False, methods=['post'], url_path='start')
    def start(self, request):
        return self._serve(self.lobby_service.find_opponent())

    # ========================================================================
    # GET /api/lobby/game-status/
    # ========================================================================
    @action(detail=False, methods=['get'], url_path='game-status')
    def game_status(self, request):
        return self._serve(self.lobby_service.get_user_game_status())

    # ========================================================================
    # POST /api/lobby/games/{game_id}/join/
    # ========================================================================
    @action(detail=True, methods=['post'], url_path='join')
    def join(self, request, pk=None):
        return self._serve(self.lobby_service.join_game(pk))

    # ========================================================================
    # GET /api/lobby/active-users/
    # ========================================================================
    @action(detail=False, methods=['get'], url_path='active-users')
    def active_users(self, request):
        q = request.query_params.get('q', '').strip()
        return self._serve(self.lobby_service.get_active_users(q))

    # ========================================================================
    # GET /api/lobby/current-user/
    # ========================================================================
    @action(detail=False, methods=['get'], url_path='current-user')
    def current_user(self, request):
        return self._serve(self.lobby_service.get_current_user())