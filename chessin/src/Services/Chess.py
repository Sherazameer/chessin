# chessin/src/Services/Chess.py
"""
Chess — active game layer.

Flow context:
    User → TimeService → GameLobby → **Chess**

Responsibility:
    - Read/validate game state (via GameState)
    - Make moves
    - Possible moves
    - Game detail / status
    - Resign
    - New game preview (no DB row)

Never touches:
    - Session (that's GameLobby / TimeService)
    - Matchmaking (that's GameLobby)
    - Cache serialization details (that's GameState)
"""
import logging

from rest_framework import status
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .User import User
from .GameLobby import GameLobby
from .GameState import GameState
from chessin.models import Game
from ..managers.exceptions import InvalidMoveError

logger = logging.getLogger(__name__)


class Chess:

    def __init__(self, request=None):
        self.request = request
        self._user_service = User(request)
        self._lobby_service = GameLobby(request)
        self._game_state_service = GameState()

    # ------------------------------------------------------------------
    # Lazy properties
    # ------------------------------------------------------------------
    @property
    def user_service(self):
        if self._user_service is None:
            self._user_service = User(self.request)
        return self._user_service

    @property
    def lobby_service(self):
        if self._lobby_service is None:
            self._lobby_service = GameLobby(self.request)
        return self._lobby_service

    @property
    def game_state_service(self):
        return self._game_state_service

    def actor_tag(self):
        return self.user_service.actor_tag()

    # ------------------------------------------------------------------
    # Context helper
    # ------------------------------------------------------------------
    def get_game_context(self, game_id, player_color=None):
        ctx = self.lobby_service.get_lobby_context()
        ctx['current_game_id'] = game_id
        if player_color is not None:
            ctx['player_color'] = player_color
        return ctx

    # ------------------------------------------------------------------
    # Access guards
    # ------------------------------------------------------------------
    def _get_game_or_error(self, game_id):
        return get_object_or_404(Game, game_id=game_id)

    def _check_membership(self, game, user):
        """Return None if user is member, else error Response."""
        if user not in (game.white_player, game.black_player):
            return Response({'error': 'Not authorized'},
                            status=status.HTTP_403_FORBIDDEN)
        return None

    # ------------------------------------------------------------------
    # Move validation (input-level only)
    # ------------------------------------------------------------------
    def validate_move_data(self, move):
        if not move:
            return Response({'error': 'Move data required'},
                            status=status.HTTP_400_BAD_REQUEST)
        required = ['startX', 'startY', 'endX', 'endY']
        if not all(k in move for k in required):
            return Response({'error': 'Invalid move data'},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            for k in required:
                int(move[k])
        except (TypeError, ValueError):
            return Response({'error': 'Coordinates must be integers'},
                            status=status.HTTP_400_BAD_REQUEST)
        return None

    # ==================================================================
    # GAME DETAIL
    # ==================================================================
    def get_game_detail(self, game_id):
        game = self._get_game_or_error(game_id)
        err = self._check_membership(game, self.request.user)
        if err:
            return err

        gs = self.game_state_service.get_game_state(game_id)
        self.game_state_service.save_game_state(game_id, gs)

        user = self.request.user
        player_color = game.get_player_color(user)
        opponent = game.get_opponent(user)

        board_state = gs.board_manager()
        board_state['time_remaining'] = board_state.pop('time_state', {})

        return Response({
            'game_id': game.game_id,
            'status': game.status,
            'white_player': game.white_player.username,
            'black_player': game.black_player.username if game.black_player else None,
            'opponent': opponent.username if opponent else None,
            'player_color': player_color,
            'time_control': game.time_control,
            'current_player': gs.board.current_player,
            'is_white_player': user == game.white_player,
            'is_black_player': user == game.black_player,
            'board_state': board_state,
            'user_context': self.get_game_context(game_id, player_color),
        })

    # ==================================================================
    # MAKE MOVE
    # ==================================================================
    def make_move(self, game_id, move):
        game = self._get_game_or_error(game_id)
        err = self._check_membership(game, self.request.user)
        if err:
            return err

        err = self.validate_move_data(move)
        if err:
            return err

        gs = self.game_state_service.get_game_state(game_id)
        player_color = game.get_player_color(self.request.user)

        if player_color != gs.board.current_player:
            return Response({'success': False, 'error': 'Not your turn'},
                            status=status.HTTP_400_BAD_REQUEST)

        try:
            board_state = gs.process_move(
                start_x=int(move['startX']),
                start_y=int(move['startY']),
                end_x=int(move['endX']),
                end_y=int(move['endY']),
                promotion=move.get('promotion'),
            )
            self.game_state_service.save_game_state(game_id, gs)

            # If game ended by move, mark DB row completed
            game_over = board_state.get('game_over') or {}
            if game_over.get('game_over'):
                self._finalize_game_from_board(game, board_state)

            return Response({
                'success': True,
                'board_state': board_state,
                'user_context': self.get_game_context(game_id, player_color),
            })
        except InvalidMoveError as exc:
            return Response({'success': False, 'error': str(exc)},
                            status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception('[Chess] Unexpected move error')
            return Response({'success': False, 'error': 'Internal server error'},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _finalize_game_from_board(self, game, board_state):
        """When board reports game-over, sync DB row."""
        try:
            winner_color = (board_state.get('game_over') or {}).get('winner')
            winner_user = None
            if winner_color == 'white':
                winner_user = game.white_player
            elif winner_color == 'black':
                winner_user = game.black_player

            game.status = Game.STATUS_COMPLETED
            game.winner = winner_user
            game.completed_at = timezone.now()
            game.save(update_fields=[
                'status', 'winner', 'completed_at', 'updated_at'])

            self.game_state_service.delete_game_state(game.game_id)
            self.lobby_service.clear_current_game_id()
        except Exception:
            logger.exception('[Chess] finalize_game_from_board failed')

    # ==================================================================
    # POSSIBLE MOVES
    # ==================================================================
    def get_possible_moves(self, game_id, x, y):
        game = self._get_game_or_error(game_id)
        err = self._check_membership(game, self.request.user)
        if err:
            return err

        try:
            x, y = int(x), int(y)
        except (TypeError, ValueError):
            return Response({'error': 'Invalid coordinates'},
                            status=status.HTTP_400_BAD_REQUEST)

        if not (0 <= x < 8 and 0 <= y < 8):
            return Response({'error': 'Coordinates out of range'},
                            status=status.HTTP_400_BAD_REQUEST)

        gs = self.game_state_service.get_game_state(game_id)
        try:
            return Response({'possible_moves': gs.possible_moves(x, y)})
        except Exception:
            logger.exception('[Chess] Possible-moves error')
            return Response({'error': 'Failed to get possible moves'},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # ==================================================================
    # STATUS
    # ==================================================================
    def get_game_status(self, game_id):
        game = self._get_game_or_error(game_id)
        err = self._check_membership(game, self.request.user)
        if err:
            return err

        gs = self.game_state_service.get_game_state(game_id)
        user = self.request.user
        player_color = game.get_player_color(user)
        opponent = game.get_opponent(user)

        return Response({
            'game_id': game.game_id,
            'status': game.status,
            'white_player': game.white_player.username,
            'black_player': game.black_player.username if game.black_player else None,
            'current_player': gs.board.current_player,
            'opponent': opponent.username if opponent else None,
            'player_color': player_color,
            'time_control': game.time_control,
            'user_context': self.get_game_context(game_id, player_color),
        })

    # ==================================================================
    # RESIGN
    # ==================================================================
    def resign_game(self, game_id):
        game = self._get_game_or_error(game_id)
        err = self._check_membership(game, self.request.user)
        if err:
            return err

        if game.is_completed():
            return Response({'error': 'Game already completed'},
                            status=status.HTTP_400_BAD_REQUEST)

        winner = game.get_opponent(self.request.user)
        game.status = Game.STATUS_COMPLETED
        game.winner = winner
        game.completed_at = timezone.now()
        game.save(update_fields=[
            'status', 'winner', 'completed_at', 'updated_at'])

        self.game_state_service.delete_game_state(game_id)
        self.lobby_service.clear_current_game_id()

        return Response({
            'success': True,
            'game_id': game.game_id,
            'status': game.status,
            'winner': winner.username if winner else None,
            'user_context': self.get_game_context(game_id, None),
        })

    # ==================================================================
    # NEW GAME PREVIEW (no DB row — just a fresh board)
    # ==================================================================
    def new_game(self):
        from chessin.src.managers.game_state import GameState as EngineGameState
        gs = EngineGameState()
        return Response({
            'success': True,
            'board_state': gs.board_manager(),
            'user_context': self.get_game_context(None),
        })