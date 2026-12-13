from typing import List, Tuple
import logging
from .board import Board
from .move_handler import MoveHandler
from .cache_storage import CacheStorage
from .time_state import TimeStateManager

# Central logging is configured in project/settings.py.
logger = logging.getLogger(__name__)

class StateManager:
    def __init__(self, board : Board, move_handler : MoveHandler, cache_storage: CacheStorage = None):
        """Initialize the StateManager with a board and move handler."""
        self.board = board
        self.move_handler = move_handler
        self.cache_storage = cache_storage or CacheStorage()
        self.time_state_manager = TimeStateManager()

    # ==============================================
    # GET METHOD FLOW (Called during board state checks)
    # ==============================================
    def check_game_over(self):
        """Check game over conditions with validation."""
        from .exceptions import GameRuleError
        try:
            result = {
                'game_over': False,
                'reason': None,
                'winner': None
            }
            # Validate current board state first
            self._validate_game_state()
            if self.move_handler.is_in_checkmate(self.board.current_player):
                result.update({
                    'game_over': True,
                    'reason': 'checkmate',
                    'winner': 'black' if self.board.current_player == 'white' else 'white'
                })
            elif self.move_handler.is_stalemate(self.board.current_player):
                result.update({
                    'game_over': True,
                    'reason': 'stalemate',
                    'winner': None
                })
            elif self.is_insufficient_material():
                result.update({
                    'game_over': True,
                    'reason': 'insufficient material',
                    'winner': None
                })
            else:
                draw = self.check_draw_conditions()
                if draw.get('draw'):
                    result.update({
                        'game_over': True,
                        'reason': draw.get('reason', 'draw'),
                        'winner': None
                    })
            return result
        except Exception as e:
            logger.error("Error checking game over state", exc_info=True)
            raise GameRuleError("Failed to check game over state") from e

    def _validate_game_state(self):
        """Validate game state invariants."""
        from .exceptions import GameRuleError
        # Check current player is valid
        if self.board.current_player not in ('white', 'black'):
            raise GameRuleError(f"Invalid current player: {self.board.current_player}")
        # Check kings are present
        try:
            white_king = self.move_handler.find_king_position('white')
            black_king = self.move_handler.find_king_position('black')
        except ValueError as e:
            raise GameRuleError("Missing king") from e

    # ==============================================
    # POST METHOD FLOW (Called during move processing)
    # ==============================================
    def check_draw_conditions(self):
        if self.cache_storage.get_halfmove_clock() >= 75:
            return {'draw': True, 'reason': 'seventy-five-move rule'}
        if self.move_handler.is_fifty_move_rule():
            return {'draw': True, 'reason': 'fifty-move rule'}
        if self.move_handler.is_threefold_repetition():
            return {'draw': True, 'reason': 'threefold repetition'}
        if self.is_insufficient_material():
            return {'draw': True, 'reason': 'insufficient material'}
            
        board_hash = self.cache_storage.get_board_state_hash(
            self.board.initialize_board,
            self.board.current_player,
            self.board.castling_rights,
            self.board.en_passant_target
        )
        self.cache_storage.increment_board_state(board_hash)
        
        if self.cache_storage.get_board_state_count(board_hash) >= 10:
            return {'draw': True, 'reason': 'tenfold repetition'}
        if self.cache_storage.get_halfmove_clock() >= 50:
            return {'draw': True, 'reason': 'fifty-move rule'}
        return {'draw': False}

    def get_board_state_hash(self):
        return self.cache_storage.get_board_state_hash(
            self.board.initialize_board,
            self.board.current_player,
            self.board.castling_rights,
            self.board.en_passant_target
        )

    def clear_caches(self):
        """Clear all caches (king positions, move history, insufficient material cache)."""
        self.cache_storage.set_insufficient_material_cache(None)
        self.cache_storage.clear_move_history()
        self.cache_storage.clear_board_state_history()

    def is_insufficient_material(self):
        """Memoized check for insufficient material."""
        cached = self.cache_storage.get_insufficient_material_cache()
        if cached is not None:
            return cached
            
        result = self.move_handler.is_insufficient_material()
        self.cache_storage.set_insufficient_material_cache(result)
        return result

    def can_undo(self) -> bool:
        """Check if undo is possible"""
        return len(self.cache_storage.get_move_history()) > 0

    def can_redo(self) -> bool:
        """Check if redo is possible"""
        return len(self.cache_storage.get_redo_stack()) > 0

    # ==============================================
    # POST METHOD LOGIC (Undo/Mutation)
    # ==============================================
    def _validate_undo_redo_state(self):
        """Special validation for undo/redo states"""
        try:
            # Check kings are present and not adjacent
            white_king = self.move_handler.find_king_position('white')
            black_king = self.move_handler.find_king_position('black')
            # Kings shouldn't be adjacent
            if abs(white_king[0] - black_king[0]) <= 1 and abs(white_king[1] - black_king[1]) <= 1:
                from .exceptions import GameRuleError
                raise GameRuleError("Kings are adjacent after undo/redo")
            # Validate pawn positions
            for y in [0, 7]:  # First and last ranks
                for x in range(8):
                    piece = self.board.get_piece(x, y)
                    if piece and piece.lower() == 'p':
                        from .exceptions import GameRuleError
                        raise GameRuleError(f"Pawn on invalid rank at ({x},{y})")
            return True
        except Exception as e:
            logger.error(f"Invalid undo/redo state: {e}")
            return False

    def _restore_state(self, state):
        """Helper to restore board state from backup"""
        self.board.initialize_board = [row.copy() for row in state['board']]
        self.board.current_player = state['current_player']
        if 'halfmove_clock' in state:
            self.cache_storage.set_halfmove_clock(state['halfmove_clock'])
        if 'castling_rights' in state:
            self.board.castling_rights = {
                'white': dict(state['castling_rights']['white']),
                'black': dict(state['castling_rights']['black'])
            }
        if 'en_passant_target' in state:
            self.board.en_passant_target = state['en_passant_target']
        if 'moved_pieces' in state:
            self.board.moved_pieces = dict(state['moved_pieces'])
        self.cache_storage.clear_cache()
        if hasattr(self.board, 'update_attack_map'):
            self.board.update_attack_map()

    def redo_move(self):
        try:
            if not self.cache_storage.get_redo_stack():
                return False
            backup_state = {
                'board': [row.copy() for row in self.board.initialize_board],
                'current_player': self.board.current_player,
                'halfmove_clock': self.cache_storage.get_halfmove_clock(),
                'castling_rights': {
                    'white': dict(self.board.castling_rights['white']),
                    'black': dict(self.board.castling_rights['black'])
                },
                'en_passant_target': self.board.en_passant_target,
                'moved_pieces': dict(self.board.moved_pieces)
            }
            # Pop the next move from redo stack and apply it
            next_move = self.cache_storage._redo_stack.pop()
            # Save current state to move history for undo
            self.cache_storage.add_move_to_history({
                'board': [row.copy() for row in self.board.initialize_board],
                'current_player': self.board.current_player,
                'halfmove_clock': self.cache_storage.get_halfmove_clock(),
                'castling_rights': {
                    'white': dict(self.board.castling_rights['white']),
                    'black': dict(self.board.castling_rights['black'])
                },
                'en_passant_target': self.board.en_passant_target,
                'moved_pieces': dict(self.board.moved_pieces),
                'move': next_move.get('move')
            })
            # Restore the redo move state
            self.board.initialize_board = [row.copy() for row in next_move.get('board', self.board.initialize_board)]
            self.board.current_player = next_move.get('current_player', self.board.current_player)
            self.cache_storage.set_halfmove_clock(next_move.get('halfmove_clock', 0))
            self.board.castling_rights = next_move.get('castling_rights', self.board.castling_rights)
            self.board.en_passant_target = next_move.get('en_passant_target', self.board.en_passant_target)
            self.board.moved_pieces = next_move.get('moved_pieces', self.board.moved_pieces)
            self.cache_storage.clear_cache()
            if hasattr(self.board, 'update_attack_map'):
                self.board.update_attack_map()
            if not self._validate_undo_redo_state():
                self._restore_state(backup_state)
                return False
            return True
        except Exception as e:
            logger.error(f"Redo failed: {e}")
            if 'backup_state' in locals():
                self._restore_state(backup_state)
            return False

    def undo_move(self):
        if not self.cache_storage.get_move_history():
            return False
        try:
            last_move = self.cache_storage.pop_last_move()
            if not last_move:
                return False
            # Save current state to redo stack
            current_state = {
                'board': [row.copy() for row in self.board.initialize_board],
                'current_player': self.board.current_player,
                'halfmove_clock': self.cache_storage.get_halfmove_clock(),
                'castling_rights': {
                    'white': dict(self.board.castling_rights['white']),
                    'black': dict(self.board.castling_rights['black'])
                },
                'en_passant_target': self.board.en_passant_target,
                'moved_pieces': dict(self.board.moved_pieces),
                'move': last_move.get('move')
            }
            self.cache_storage.push_redo_move(current_state)
            # Restore previous state
            restored_state = {
                'board': last_move.get('board', [row.copy() for row in self.board.initialize_board]),
                'current_player': last_move.get('current_player', self.board.current_player),
                'halfmove_clock': last_move.get('halfmove_clock', 0),
                'castling_rights': last_move.get('castling_rights', {
                    'white': dict(self.board.castling_rights['white']),
                    'black': dict(self.board.castling_rights['black'])
                }),
                'en_passant_target': last_move.get('en_passant_target'),
                'moved_pieces': last_move.get('moved_pieces', {})
            }
            self._restore_state(restored_state)
            # Additional validation - check at least one king exists
            try:
                self.move_handler.find_king_position('white')
                self.move_handler.find_king_position('black')
            except ValueError:
                logger.error("Invalid undo state - missing king")
                self.redo_move()  # Revert the undo
                return False
            return True
        except Exception as e:
            logger.error(f"Undo failed: {e}")
            return False

    def record_move(self, move_data):
        # Add time state to the move data being stored
        move_data['time_state'] = {
            'white': self.board.time_state_manager.time_remaining['white'],
            'black': self.board.time_state_manager.time_remaining['black'],
            'active_color': self.board.time_state_manager.active_color
        }
        # ...existing record_move logic...