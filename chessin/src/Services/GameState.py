"""
Game state cache layer — ek hi jagah se GameState create/save/load ho.
"""
import time
import logging
from django.core.cache import cache
from django.shortcuts import get_object_or_404

from chessin.models import Game
# ✅ FIX: Engine ko alias karke import karo taake Service class se clash na ho
from chessin.src.managers.game_state import GameState as EngineGameState

logger = logging.getLogger(__name__)


class GameState:

    CACHE_TIMEOUT = 3600

    # ------------------------------------------------------------------
    # Cache key
    # ------------------------------------------------------------------
    @staticmethod
    def cache_key(game_id):
        return f"chess_game_{game_id}"

    # ------------------------------------------------------------------
    # Load
    # ------------------------------------------------------------------
    def get_game_state(self, game_id):
        """Cache se load karo; na mile to fresh banao + save karo. Always save after hydrate to persist updated timers."""
        cached = cache.get(self.cache_key(game_id))

        if cached and isinstance(cached, dict):
            logger.debug(
                "[clock][game=%s] cache hit active=%s remaining=%s saved_at=%s",
                game_id, cached.get('time_active_color'),
                cached.get('time_remaining'), cached.get('time_last_move_time'),
            )
            gs = self._hydrate(game_id, cached)
            tsm = gs.time_state_manager
            if tsm.active_color and tsm.last_move_time:
                updated = tsm.update_time()
                logger.debug(
                    "[clock][game=%s] cache-load elapsed charge alive=%s remaining=%s",
                    game_id, updated, tsm.time_remaining,
                )
            # ✅ Always save after hydrate so last_move_time/time_remaining persist after update_time()
            self.save_game_state(game_id, gs)
            return gs

        logger.debug("[clock][game=%s] cache miss; creating fresh game state", game_id)
        game = get_object_or_404(Game, game_id=game_id)
        # ✅ FIX: Engine ko call karo
        gs = EngineGameState(time_control=game.time_control, game_id=game_id)
        self.save_game_state(game_id, gs)
        return gs

    def _hydrate(self, game_id, data):
        """Cache dict → GameState object."""
        # ✅ FIX: Engine ko call karo
        gs = EngineGameState(
            time_control=data.get('time_control', '5+0'),
            game_id=game_id,
            auto_start_timer=False,   # ✅ hydrate pe timer start mat karo
        )
        gs.board.initialize_board = data.get(
            'board_state', gs.board.initialize_board)
        gs.board.current_player = data.get('current_player', 'white')
        gs.board.castling_rights = data.get(
            'castling_rights', gs.board.castling_rights)
        gs.board.en_passant_target = data.get('en_passant_target')
        gs.board.moved_pieces = data.get('moved_pieces', {})

        tsm = gs.time_state_manager
        tsm.time_remaining = data.get(
            'time_remaining', tsm.time_remaining.copy())
        tsm.active_color = data.get('time_active_color', 'white')
        tsm.last_move_time = data.get('time_last_move_time')
        if tsm.last_move_time is None and tsm.active_color:
            tsm.last_move_time = time.time()  # Resume the active clock.
        tsm.move_count = data.get('time_move_count', 0)

        gs.draw_offer = data.get('draw_offer')

        cs = gs.cache_storage
        cs._move_history = data.get('move_history', [])
        cs._redo_stack = data.get('redo_stack', [])
        cs._halfmove_clock = data.get('halfmove_clock', 0)
        logger.debug(
            "[clock][game=%s] hydrated active=%s remaining=%s timestamp=%s move_count=%s",
            game_id, tsm.active_color, tsm.time_remaining,
            tsm.last_move_time, tsm.move_count,
        )
        return gs

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    def save_game_state(self, game_id, gs):
        """GameState object → cache dict."""
        data = {
            'time_control': gs.time_state_manager.time_control,
            'board_state': gs.board.initialize_board,
            'current_player': gs.board.current_player,
            'castling_rights': gs.board.castling_rights,
            'en_passant_target': gs.board.en_passant_target,
            'moved_pieces': getattr(gs.board, 'moved_pieces', {}),
            'time_remaining': gs.time_state_manager.time_remaining.copy(),
            'time_active_color': gs.time_state_manager.active_color,

            'time_last_move_time': gs.time_state_manager.last_move_time,
            'time_move_count': gs.time_state_manager.move_count,
            'draw_offer': gs.draw_offer,
            'move_history': gs.cache_storage.get_move_history(),
            'redo_stack': getattr(gs.cache_storage, '_redo_stack', []),
            'halfmove_clock': gs.cache_storage.get_halfmove_clock(),
        }
        cache.set(self.cache_key(game_id), data, timeout=self.CACHE_TIMEOUT)
        logger.debug(
            "[clock][game=%s] cache save active=%s remaining=%s timestamp=%s move_count=%s",
            game_id, data['time_active_color'], data['time_remaining'],
            data['time_last_move_time'], data['time_move_count'],
        )

    # ------------------------------------------------------------------
    # Initialize (naya game)
    # ------------------------------------------------------------------
    def initialize_game_state(self, game_id, time_control):
        # ✅ FIX: Engine ko call karo
        gs = EngineGameState(time_control=time_control, game_id=game_id)
        self.save_game_state(game_id, gs)
        return gs

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------
    def delete_game_state(self, game_id):
        cache.delete(self.cache_key(game_id))