# chessin/src/Services/GameLobby.py
import logging
from rest_framework import status
from rest_framework.response import Response
from django.shortcuts import get_object_or_404

from .User import User
from .Time import Time
from .GameState import GameState
from chessin.models import ActiveUser, Game

logger = logging.getLogger(__name__)


class GameLobby:

    def __init__(self, request=None):
        self.request = request
        self._user_service = User(request)
        self._time_service = Time(request)
        self._game_state_service = GameState()

    @property
    def user_service(self):
        if self._user_service is None:
            self._user_service = User(self.request)
        return self._user_service

    @property
    def time_service(self):
        if self._time_service is None:
            self._time_service = Time(self.request)
        return self._time_service

    @property
    def game_state_service(self):
        return self._game_state_service

    def actor_tag(self):
        return self.user_service.actor_tag()

    # ------------------------------------------------------------------
    # Session helpers
    # ------------------------------------------------------------------
    def get_lobby_context(self):
        ctx = self.user_service.get_user_context()
        return {
            'user_id': ctx['user_id'],
            'username': ctx['username'],
            'selected_time_control': self.time_service.get_selected_time_control(),
            'current_game_id': self.get_current_game_id(),
        }

    def get_current_game_id(self):
        if not self.request or not getattr(self.request, 'session', None):
            return None
        return self.request.session.get('game_id')

    def set_current_game_id(self, game_id):
        self.request.session['game_id'] = game_id

    def clear_current_game_id(self):
        if self.request and getattr(self.request, 'session', None):
            self.request.session.pop('game_id', None)

    # ------------------------------------------------------------------
    # ✅ JOIN GAME — ab logic service mein hai, model mein nahi
    # ------------------------------------------------------------------
    def _join_game(self, game, user):
        """
        Game join logic — DB update + cache init dono yahan.
        Model sirf `assign_black_player()` karta hai (field update).
        """
        if not game.assign_black_player(user):
            return False
        # GameState init — service layer ka kaam
        self.game_state_service.initialize_game_state(
            game.game_id, game.time_control)
        return True

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------
    def serialize_game(self, game):
        return {
            'game_id': game.game_id,
            'white_player': game.white_player.username,
            'black_player': game.black_player.username if game.black_player else None,
            'status': game.status,
            'time_control': game.time_control,
        }

    # ------------------------------------------------------------------
    # LOBBY DATA
    # ------------------------------------------------------------------
    def get_lobby_data(self):
        user = self.request.user
        available_games = Game.objects.waiting().exclude(white_player=user)
        my_games = Game.objects.for_user(user)
        waiting_game = my_games.waiting().first()
        active_users = ActiveUser.objects.exclude(user=user).select_related('user')

        return {
            'user_context': self.get_lobby_context(),
            'available_games': [self.serialize_game(g) for g in available_games],
            'my_games': [self.serialize_game(g) for g in my_games],
            'waiting_game': waiting_game.game_id if waiting_game else None,
            'active_users': [
                {'id': u.user.id, 'username': u.user.username,
                 'last_seen': u.last_seen.isoformat() if u.last_seen else None}
                for u in active_users
            ],
            'total_players_online': ActiveUser.objects.count(),
        }

    # ------------------------------------------------------------------
    # FIND OPPONENT
    # ------------------------------------------------------------------
    def find_opponent(self):
        user = self.request.user
        time_control = self.time_service.get_selected_time_control()
        if not time_control:
            return Response(
                {'error': 'Please select a time control first'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 1. Join available
        available = Game.objects.waiting().filter(
            time_control=time_control).exclude(white_player=user).first()
        if available and self._join_game(available, user):
            self.set_current_game_id(available.game_id)
            return Response({
                'matched': True, 'waiting': False,
                'game_id': available.game_id, 'player_color': 'black',
                'opponent': available.white_player.username,
                'white_player': available.white_player.username,
                'black_player': available.black_player.username,
                'white_player_id': available.white_player.id,
                'black_player_id': available.black_player.id,
                'user_context': self.get_lobby_context(),
            })

        # 2. Existing waiting
        waiting = Game.objects.waiting().filter(white_player=user).first()
        if waiting:
            self.set_current_game_id(waiting.game_id)
            return Response({
                'matched': False, 'waiting': True,
                'game_id': waiting.game_id, 'player_color': 'white',
                'opponent': waiting.black_player.username if waiting.black_player else None,
                'white_player': waiting.white_player.username,
                'black_player': waiting.black_player.username if waiting.black_player else None,
                'white_player_id': waiting.white_player.id,
                'black_player_id': waiting.black_player.id if waiting.black_player else None,
                'user_context': self.get_lobby_context(),
            })

        # 3. Create new
        game_id = Game.generate_game_id()
        Game.objects.create(
            game_id=game_id, white_player=user,
            status=Game.STATUS_WAITING, time_control=time_control)
        self.game_state_service.initialize_game_state(game_id, time_control)
        self.set_current_game_id(game_id)
        return Response({
            'matched': False, 'waiting': True,
            'game_id': game_id, 'player_color': 'white',
            'user_context': self.get_lobby_context(),
        }, status=status.HTTP_201_CREATED)

    start_game = find_opponent

    # ------------------------------------------------------------------
    # JOIN by game_id
    # ------------------------------------------------------------------
    def join_game(self, game_id):
        game = get_object_or_404(Game, game_id=game_id)
        if not self._join_game(game, self.request.user):
            return Response(
                {'error': 'Failed to join the game.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        self.set_current_game_id(game.game_id)
        return Response({
            'success': True, 'game_id': game.game_id,
            'player_color': 'black',
            'opponent': game.white_player.username,
            'user_context': self.get_lobby_context(),
        })

    # ------------------------------------------------------------------
    # STATUS POLLING
    # ------------------------------------------------------------------
    def get_user_game_status(self):
        user = self.request.user
        user_games = Game.objects.for_user(user)
        waiting = user_games.waiting().first()
        active = user_games.active().first()

        data = {
            'has_waiting_game': bool(waiting),
            'has_active_game': bool(active),
            'game_joined': False,
            'user_context': self.get_lobby_context(),
        }
        if active:
            data['game_url'] = f'/game/{active.game_id}/'
            data['game_id'] = active.game_id
        if waiting and waiting.black_player:
            data['game_joined'] = True
            data['game_url'] = f'/game/{waiting.game_id}/'
            data['game_id'] = waiting.game_id
        return Response(data)

    # ------------------------------------------------------------------
    # Active users / current user
    # ------------------------------------------------------------------
    def get_active_users(self, query=''):
        users = ActiveUser.objects.select_related('user').all()
        if query:
            users = users.filter(user__username__icontains=query)
        return Response([
            {'id': u.user.id, 'username': u.user.username,
             'last_seen': u.last_seen.isoformat() if u.last_seen else None}
            for u in users
        ])

    def get_current_user(self):
        return Response(self.user_service.get_user_data(self.request.user))