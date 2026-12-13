# chessin/src/Services/WsService.py
"""
WsService — WebSocket-friendly wrapper around GameLobbyService / ChessService.

Problem: Existing services depend on Django `request.session` for
         time_control and game_id. WebSocket has no session.

Solution: WsService accepts explicit params (game_id, time_control),
          does NOT use session, and returns plain dicts.

All heavy lifting still lives in GameLobbyService / ChessService —
WsService only provides the "request-less" bridge.
"""
import logging
from django.utils import timezone
from chessin.models import Game, ActiveUser

logger = logging.getLogger(__name__)


class WsService:

    def __init__(self, user):
        self.user = user

    # ==================================================================
    # LOBBY
    # ==================================================================
    def find_opponent(self, time_control):
        """Matchmake using explicit time_control (no session)."""
        user = self.user

        # 1. Join available
        available = Game.objects.waiting().filter(
            time_control=time_control).exclude(white_player=user).first()
        if available and available.assign_black_player(user):
            from .GameState import GameState
            GameState().initialize_game_state(
                available.game_id, available.time_control)
            return {
                'matched': True,
                'game_id': available.game_id,
                'player_color': 'black',
                'opponent': available.white_player.username,
                'opponent_id': available.white_player.id,
            }

        # 2. Existing waiting
        waiting = Game.objects.waiting().filter(white_player=user).first()
        if waiting:
            return {
                'matched': False,
                'waiting': True,
                'game_id': waiting.game_id,
                'player_color': 'white',
            }

        # 3. Create new
        game_id = Game.generate_game_id()
        Game.objects.create(
            game_id=game_id,
            white_player=user,
            status=Game.STATUS_WAITING,
            time_control=time_control,
        )
        from .GameState import GameState
        GameState().initialize_game_state(game_id, time_control)
        return {
            'matched': False,
            'waiting': True,
            'game_id': game_id,
            'player_color': 'white',
        }

    def get_game_members(self, game_id):
        """Return {white_id, black_id, white_username, black_username} or None."""
        game = Game.objects.filter(game_id=game_id).first()
        if not game:
            return None
        return {
            'white_id': game.white_player_id,
            'black_id': game.black_player_id,
            'white_username': game.white_player.username,
            'black_username': game.black_player.username if game.black_player else None,
        }