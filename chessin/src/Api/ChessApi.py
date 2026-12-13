# chessin/src/Api/ChessApi.py
"""
ChessApi — REST layer for active game.

Flow: User → Time → Lobby → **Chess**

Endpoints:
    GET    /api/chess/games/{game_id}/
    PATCH  /api/chess/games/{game_id}/
    GET    /api/chess/games/{game_id}/possible-moves/?x=..&y=..
    GET    /api/chess/games/{game_id}/status/
    POST   /api/chess/games/{game_id}/resign/
    POST   /api/chess/new-game/
"""
from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import action

from chessin.src.Services.Chess import Chess
from chessin.src.authentication import DualAuthentication, CookieJWTAuthentication


class ChessApiViewSet(viewsets.ViewSet):
    authentication_classes = [DualAuthentication, CookieJWTAuthentication]
    permission_classes     = [IsAuthenticated]
    lookup_field           = 'game_id'

    # ------------------------------------------------------------------
    # Service (lazy)
    # ------------------------------------------------------------------
    @property
    def chess_service(self):
        if getattr(self, '_chess_service', None) is None:
            self._chess_service = Chess(self.request)
        return self._chess_service

    # ------------------------------------------------------------------
    # Response wrapper
    # ------------------------------------------------------------------
    def _tagged(self, payload, status_code=status.HTTP_200_OK):
        tag, msg = self.chess_service.actor_tag()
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

    # ==================================================================
    # RETRIEVE  —  GET /api/chess/games/{game_id}/
    # ==================================================================
    def retrieve(self, request, game_id=None):
        return self._serve(self.chess_service.get_game_detail(game_id))

    # ==================================================================
    # MAKE MOVE  —  PATCH /api/chess/games/{game_id}/
    # ==================================================================
    def partial_update(self, request, game_id=None):
        move = request.data.get('move') if isinstance(request.data, dict) else None
        return self._serve(self.chess_service.make_move(game_id, move))

    update = partial_update

    # ==================================================================
    # POSSIBLE MOVES  —  GET .../possible-moves/?x=..&y=..
    # ==================================================================
    @action(detail=True, methods=['get'], url_path='possible-moves')
    def possible_moves(self, request, game_id=None):
        return self._serve(self.chess_service.get_possible_moves(
            game_id,
            request.query_params.get('x'),
            request.query_params.get('y'),
        ))

    # ==================================================================
    # STATUS  —  GET .../status/
    # ==================================================================
    @action(detail=True, methods=['get'], url_path='status')
    def status(self, request, game_id=None):
        return self._serve(self.chess_service.get_game_status(game_id))

    # ==================================================================
    # RESIGN  —  POST .../resign/
    # ==================================================================
    @action(detail=True, methods=['post'], url_path='resign')
    def resign(self, request, game_id=None):
        return self._serve(self.chess_service.resign_game(game_id))

    # ==================================================================
    # NEW GAME PREVIEW  —  POST /api/chess/new-game/
    # ==================================================================
    @action(detail=False, methods=['post'], url_path='new-game')
    def new_game(self, request):
        return self._serve(self.chess_service.new_game())