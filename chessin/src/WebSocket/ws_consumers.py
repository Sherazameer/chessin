# chessin/src/websocket/websocket_consumers.py
"""
WsConsumer — single WebSocket endpoint for all real-time chess.

Endpoint: /ws/chess/?token=<jwt>   (or session cookie)

Message envelope (client → server):
    {
        "type": "game.move",
        "payload": { "startX": 6, "startY": 4, "endX": 4, "endY": 4 }
    }

Message envelope (server → client):
    {
        "type": "game.move.result",
        "payload": { ... }
    }
"""
import json
import logging

from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async

from chessin.models import ActiveUser, Game

logger = logging.getLogger(__name__)


# ===========================================================================
# DB helpers (async-safe)
# ===========================================================================
@database_sync_to_async
def _mark_active(user, channel_name):
    ActiveUser.objects.mark_active(user, channel_name=channel_name)


@database_sync_to_async
def _mark_inactive(user):
    ActiveUser.objects.mark_inactive(user)


# ===========================================================================
# Consumer
# ===========================================================================
class WsConsumer(AsyncWebsocketConsumer):

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    async def connect(self):
        self.user = self.scope.get('user')
        if not self.user or not self.user.is_authenticated:
            logger.info("WS rejected: unauthenticated")
            await self.close(code=4001)
            return

        self.user_group = f"user_{self.user.id}"
        self.game_group = None  # set when joining a game

        # Personal channel for user-level events (lobby updates, invites)
        await self.channel_layer.group_add(self.user_group, self.channel_name)

        # Presence tracking
        await _mark_active(self.user, self.channel_name)

        await self.accept()
        logger.info("WS connected: user=%s channel=%s", self.user.username, self.channel_name)

        await self._send({
            'type': 'connection.established',
            'payload': {
                'user_id': self.user.id,
                'username': self.user.username,
            },
        })

    async def disconnect(self, close_code):
        logger.info("WS disconnected: user=%s code=%s", getattr(self.user, 'username', '?'), close_code)

        if getattr(self, 'user_group', None):
            await self.channel_layer.group_discard(self.user_group, self.channel_name)

        if getattr(self, 'game_group', None):
            await self.channel_layer.group_discard(self.game_group, self.channel_name)

        if getattr(self, 'user', None) and self.user.is_authenticated:
            await _mark_inactive(self.user)

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------
    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except (ValueError, TypeError):
            await self._send({'type': 'error', 'payload': {'message': 'Invalid JSON'}})
            return

        msg_type = data.get('type')
        payload = data.get('payload') or {}

        handler_name = self._HANDLERS.get(msg_type)
        if not handler_name:
            await self._send({
                'type': 'error',
                'payload': {'message': f'Unknown type: {msg_type}'},
            })
            return

        try:
            await getattr(self, handler_name)(payload)
        except Exception as exc:
            logger.exception("WS handler failed: type=%s", msg_type)
            await self._send({
                'type': 'error',
                'payload': {'message': str(exc)},
            })

    _HANDLERS = {
        'presence.ping':      'handle_presence_ping',
        'lobby.find_opponent':'handle_find_opponent',
        'game.join':          'handle_game_join',
        'game.leave':         'handle_game_leave',
        'game.move':          'handle_game_move',
        'game.resign':        'handle_game_resign',
        'game.chat':          'handle_game_chat',
    }

    # ==================================================================
    # HANDLERS
    # ==================================================================
    async def handle_presence_ping(self, payload):
        """Client sends periodic ping — DB timestamp already updates on connect."""
        await self._send({'type': 'presence.pong', 'payload': {}})

    # ------------------------------------------------------------------
    # LOBBY — find opponent via WebSocket
    # ------------------------------------------------------------------
    async def handle_find_opponent(self, payload):
        """Run matchmaking and notify the matched users."""
        time_control = payload.get('time_control')
        result = await database_sync_to_async(
            lambda: self._sync_find_opponent(time_control)
        )()

        data = result.get('data') or {}
        await self._send({
            'type': 'lobby.find_opponent.result',
            'payload': data,
        })

        if data.get('matched'):
            for user_id, color in (
                (data.get('white_player_id'), 'white'),
                (data.get('black_player_id'), 'black'),
            ):
                if not user_id:
                    continue
                payload_for_user = {
                    'game_id': data.get('game_id'),
                    'player_color': color,
                    'opponent': (
                        data.get('black_player') if color == 'white'
                        else data.get('white_player')
                    ),
                }
                await self.channel_layer.group_send(
                    f'user_{user_id}',
                    {
                        'type': 'broadcast.lobby_matched',
                        'payload': payload_for_user,
                    },
                )

    def _sync_find_opponent(self, time_control=None):
        from ..Services.GameLobby import GameLobby
        service = GameLobby(request=None)
        # See NOTE below — for WS we need a lightweight request shim
        return self._call_with_shim(service, 'find_opponent', {
            'time_control': time_control,
        })

    # ------------------------------------------------------------------
    # GAME JOIN — subscribe to game group
    # ------------------------------------------------------------------
    async def handle_game_join(self, payload):
        game_id = payload.get('game_id')
        if not game_id:
            await self._send({'type': 'error', 'payload': {'message': 'game_id required'}})
            return

        ok = await database_sync_to_async(self._sync_can_access_game)(game_id)
        if not ok:
            await self._send({'type': 'error', 'payload': {'message': 'Not authorized'}})
            return

        # Leave old game group
        if self.game_group:
            await self.channel_layer.group_discard(self.game_group, self.channel_name)

        self.game_group = f"game_{game_id}"
        await self.channel_layer.group_add(self.game_group, self.channel_name)

        await self._send({
            'type': 'game.joined',
            'payload': {'game_id': game_id},
        })

    def _sync_can_access_game(self, game_id):
        game = Game.objects.filter(game_id=game_id).first()
        if not game:
            return False
        return self.user in (game.white_player, game.black_player)

    async def handle_game_leave(self, payload):
        if self.game_group:
            await self.channel_layer.group_discard(self.game_group, self.channel_name)
            self.game_group = None
        await self._send({'type': 'game.left', 'payload': {}})

    # ------------------------------------------------------------------
    # MAKE MOVE — validate + broadcast
    # ------------------------------------------------------------------
    async def handle_game_move(self, payload):
        game_id = payload.get('game_id')
        move = payload.get('move')

        if not game_id or not move:
            await self._send({'type': 'error',
                              'payload': {'message': 'game_id and move required'}})
            return

        # Ensure we are in the game group
        if self.game_group != f"game_{game_id}":
            await self.channel_layer.group_add(f"game_{game_id}", self.channel_name)
            self.game_group = f"game_{game_id}"

        result = await database_sync_to_async(self._sync_make_move)(game_id, move)

        # Broadcast to whole game group (both players see the move)
        await self.channel_layer.group_send(
            f"game_{game_id}",
            {
                'type': 'broadcast.move',
                'payload': result,
                'sender_channel': self.channel_name,
            },
        )

    def _sync_make_move(self, game_id, move):
        from ..Services.Chess import Chess
        service = Chess(request=None)
        service.request = self._make_shim_request()
        resp = service.make_move(game_id, move)
        data = getattr(resp, 'data', {}) or {}
        return {
            'success': getattr(resp, 'status_code', 500) < 400,
            'board_state': data.get('board_state'),
            'user_context': data.get('user_context'),
            'error': data.get('error'),
        }

    # ------------------------------------------------------------------
    # RESIGN
    # ------------------------------------------------------------------
    async def handle_game_resign(self, payload):
        game_id = payload.get('game_id')
        if not game_id:
            await self._send({'type': 'error', 'payload': {'message': 'game_id required'}})
            return

        result = await database_sync_to_async(self._sync_resign)(game_id)
        await self.channel_layer.group_send(
            f"game_{game_id}",
            {'type': 'broadcast.resign', 'payload': result},
        )

    def _sync_resign(self, game_id):
        from ..Services.Chess import Chess
        service = Chess(request=None)
        service.request = self._make_shim_request()
        resp = service.resign_game(game_id)
        return {
            'success': getattr(resp, 'status_code', 500) < 400,
            'data': getattr(resp, 'data', {}),
        }

    # ------------------------------------------------------------------
    # CHAT / arbitrary relay
    # ------------------------------------------------------------------
    async def handle_game_chat(self, payload):
        game_id = payload.get('game_id')
        text = (payload.get('text') or '')[:500]
        if not game_id or not text:
            return

        await self.channel_layer.group_send(
            f"game_{game_id}",
            {
                'type': 'broadcast.chat',
                'payload': {
                    'from': self.user.username,
                    'text': text,
                },
                'sender_channel': self.channel_name,
            },
        )

    # ==================================================================
    # BROADCAST HANDLERS (called by channel_layer.group_send)
    # ==================================================================
    async def broadcast_move(self, event):
        await self._send({
            'type': 'game.move.result',
            'payload': event['payload'],
            'is_self': event.get('sender_channel') == self.channel_name,
        })

    async def broadcast_resign(self, event):
        await self._send({
            'type': 'game.resign.result',
            'payload': event['payload'],
        })

    async def broadcast_lobby_matched(self, event):
        await self._send({
            'type': 'lobby.opponent_matched',
            'payload': event['payload'],
        })

    async def broadcast_chat(self, event):
        await self._send({
            'type': 'game.chat',
            'payload': event['payload'],
        })

    # ==================================================================
    # INTERNAL HELPERS
    # ==================================================================
    async def _send(self, data):
        await self.send(text_data=json.dumps(data))

    def _make_shim_request(self):
        """
        WS has no Django Request — build a lightweight shim
        with `.user` and `.session` so services don't break.
        """
        from django.contrib.sessions.backends.db import SessionStore
        user = self.user
        session = SessionStore()

        class _Shim:
            pass

        shim = _Shim()
        shim.user = user
        shim.session = session
        shim.COOKIES = {}
        shim.META = {}
        shim.headers = {}
        return shim

    def _call_with_shim(self, service, method_name, payload=None):
        """Attach shim request to service, call method, normalize response."""
        shim = self._make_shim_request()
        payload = payload or {}
        if payload.get('time_control'):
            shim.session['selected_time_control'] = payload['time_control']

        for attr in ('_user_service', '_time_service', '_lobby_service', '_chess_service'):
            sub = getattr(service, attr, None)
            if sub is not None:
                sub.request = shim
        service.request = shim
        resp = getattr(service, method_name)()
        return {
            'status': getattr(resp, 'status_code', 200),
            'data': getattr(resp, 'data', {}),
        }