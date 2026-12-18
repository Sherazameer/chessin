import logging
import json
import hashlib
import time
from typing import Optional
from .board import Board
from .move_handler import MoveHandler
from .move_validate import MoveValidate as MoveValidator
from .state_manager import StateManager
from .cache_storage import CacheStorage
from .time_state import TimeStateManager


logger = logging.getLogger(__name__)

class GameState:
    def __init__(self, time_control="5+0", game_id=None, auto_start_timer=True):
        self.game_id = game_id
        logger.info("GameState initialized game_id=%s time_control=%s", game_id, time_control)
        self.board = Board()
        self.cache_storage = CacheStorage()
        self.move_handler = MoveHandler(self.board, self.cache_storage)
        self.move_validator = MoveValidator(self.board, self.move_handler)
        self.state_manager = StateManager(self.board, self.move_handler, self.cache_storage)
        self.time_state_manager = TimeStateManager(time_control)
        if auto_start_timer:              # ✅ sirf naye game pe
         self.start_game_timer()  # Start timer when game begins
        self.draw_offer = None  # Track which player has offered a draw

    def start_game_timer(self):
        """Start the timer for the current player"""
        logger.debug(
            "[clock][game=%s] starting game clock current_player=%s remaining=%s",
            self.game_id, self.board.current_player,
            self.time_state_manager.time_remaining,
        )
        self.time_state_manager.start_timer(self.board.current_player)

    def switch_player_timer(self):
        """Switch timer to the other player with timeout handling"""
        switched = self.time_state_manager.switch_player(self.board.current_player)
        logger.debug(
            "[clock][game=%s] switch result=%s current_player=%s active=%s remaining=%s",
            self.game_id, switched, self.board.current_player,
            self.time_state_manager.active_color,
            self.time_state_manager.time_remaining,
        )
        if not switched:
            # Time ran out, end the game
            game_over_state = {
                'game_over': True,
                'reason': 'timeout',
                'winner': 'black' if self.board.current_player == 'white' else 'white'
            }
            if hasattr(self.state_manager, 'set_game_over'):
                self.state_manager.set_game_over(game_over_state)
            logger.info(
                "[clock][game=%s] timeout during player switch winner=%s",
                self.game_id, game_over_state['winner'],
            )
            self.stop_game_timer()

    def stop_game_timer(self):
        """Stop all timers"""
        self.time_state_manager.stop_timer()

    def reset_game_timer(self):
        """Reset all timers"""
        self.time_state_manager.reset()

    def offer_draw(self, player_color):
        """Player offers a draw"""
        if self.draw_offer is None:
            self.draw_offer = player_color
            return True
        return False

    def accept_draw(self, accepting_player):
        """Opponent accepts a draw offer"""
        if self.draw_offer and self.draw_offer != accepting_player:
            # Draw accepted
            self.draw_offer = None
            game_over_state = {
                'game_over': True,
                'reason': 'agreement',
                'winner': None
            }
            self.state_manager.set_game_over(game_over_state)  # Add this line
            return game_over_state
        return None

    def decline_draw(self):
        """Decline any pending draw offer"""
        self.draw_offer = None

    # ==============================================
    # GET METHOD FLOW (Called from views.py GET handler)
    # ==============================================
    def board_manager(self, x=None, y=None):
    # Update the active clock before returning the current game state.
     if self.time_state_manager.active_color and self.time_state_manager.last_move_time:
        logger.debug(
            "[clock][game=%s] board state refresh active=%s remaining_before=%.3fs",
            self.game_id, self.time_state_manager.active_color,
            self.time_state_manager.time_remaining[self.time_state_manager.active_color],
        )
        self.time_state_manager.update_time()

     game_over = self.state_manager.check_game_over()
     active = self.time_state_manager.active_color
     if (not game_over.get('game_over') and active
            and self.time_state_manager.time_remaining[active] <= 0):
        game_over = {
            'game_over': True,
            'reason': 'timeout',
            'winner': 'black' if active == 'white' else 'white'
        }
        self.time_state_manager.last_move_time = None
        logger.info(
            "[clock][game=%s] timeout detected while building board state active=%s winner=%s",
            self.game_id, active, game_over['winner'],
        )

    # ✅ if ke BAHAR — hamesha define hoga (bool)
     is_game_over = bool(game_over.get('game_over'))

     board_state = {
        'board': [row.copy() for row in self.board.initialize_board],
        'current_player': self.board.current_player,
        'piece_symbols': self.board.piece_symbols,
        'time_state': self.time_state_manager.get_time_state(),
        'castling_rights': self.board.castling_rights,
        'en_passant_target': self.board.en_passant_target,
        'in_check': self.move_handler.is_in_check(self.board.current_player),
        'game_over': is_game_over,
        'game_over_state': game_over if is_game_over else None,
        'halfmove_clock': self.cache_storage.get_halfmove_clock(),
        'move_history': self.cache_storage.get_move_history(),
        'board_state_history': self.cache_storage._board_state_history,
        'can_undo': self.state_manager.can_undo(),
        'can_redo': self.state_manager.can_redo(),
        'insufficient_material': self.cache_storage.get_insufficient_material_cache(),
        'draw_offer': self.draw_offer,
    }
     return board_state

    # ==============================================
    # GET METHOD LOGIC (Possible Moves)
    # ==============================================
    def possible_moves(self, x: Optional[int] = None, y: Optional[int] = None):
        """
        Returns possible moves for a piece at (x, y). Used by GET requests to fetch possible moves.
        """
        from .exceptions import BoardStateError
        try:
            # logger.debug(f"Getting possible moves for ({x},{y})")
            if x is not None and y is not None:
                if not (0 <= x < 8 and 0 <= y < 8):
                    raise BoardStateError(f"Invalid coordinates ({x},{y})")
                moves = self.move_handler._possible_moves(x, y)
                return moves
            return []
        except Exception as e:
            # logger.error(f"Error getting possible moves for ({x},{y}): {e}", exc_info=True)
            raise
    
    # ==============================================
    # POST METHOD FLOW (Called from views.py POST handler)
    # ==============================================
    def process_move(self, start_x: int, start_y: int, end_x: int, end_y: int, promotion: Optional[str] = None):
        """Process a move with comprehensive error handling and precise time tracking."""
        from .exceptions import InvalidMoveError
        # Basic validation
        if not all(0 <= coord < 8 for coord in [start_x, start_y, end_x, end_y]):
            raise InvalidMoveError("Coordinates out of bounds")
        piece = self.board.get_piece(start_x, start_y)
        # logger.debug(
        #     "Move requested game_id=%s player=%s piece=%s from=(%s,%s) to=(%s,%s) promotion=%s",
        #     self.game_id,
        #     self.board.current_player,
        #     piece,
        #     start_x,
        #     start_y,
        #     end_x,
        #     end_y,
        #     promotion,
        # )
        if not piece:
            raise InvalidMoveError("No piece at starting position")
        moving_player = self.board.current_player
        # Pre-validate move before full processing
        if not self.move_validator.validate_move(start_x, start_y, end_x, end_y, promotion):
            raise InvalidMoveError("Invalid move")
        try:
            if not all(isinstance(coord, int) and 0 <= coord < 8 
                      for coord in [start_x, start_y, end_x, end_y]):
                raise InvalidMoveError("Coordinates must be integers")
            if promotion and not isinstance(promotion, str):
                raise InvalidMoveError("Promotion must be a string")
            piece = self.board.get_piece(start_x, start_y)
            is_pawn = piece and piece.lower() == 'p'
            color = 'white' if piece and piece.isupper() else 'black'
            promotion_rank = 0 if color == 'white' else 7
            # Handle missing promotion for pawns reaching promotion rank
            if is_pawn and end_y == promotion_rank and not promotion:
                raise InvalidMoveError("Promotion required for pawn")
            move_data = {
                'startX': start_x,
                'startY': start_y,
                'endX': end_x,
                'endY': end_y,
                'promotion': promotion
            }
            # Record current time state before making the move
            current_time_state = {
                'white': self.time_state_manager.time_remaining['white'],
                'black': self.time_state_manager.time_remaining['black'],
                'active_color': self.time_state_manager.active_color
            }
            move_data['time_state'] = current_time_state
            logger.debug(
                "[clock][game=%s] move clock snapshot mover=%s snapshot=%s",
                self.game_id, moving_player, current_time_state,
            )
            # Clear king position cache before validating move
            self.move_handler.clear_cache()
            target_piece = self.board.get_piece(end_x, end_y)
            # logger.debug(f"    ================>Piece to move: {piece}, Target piece: {target_piece}")
            # Get current time before making move
            move_start = time.time()
            move_result = self.move_validator.make_move(move_data)
            if not move_result:
                raise InvalidMoveError("Move failed validation")
            # Calculate exact move processing time
            move_time = time.time() - move_start
            logger.debug(f"Move processed in {move_time:.4f}s")
            # After move is made, apply increment and bonus time
            self.time_state_manager.apply_increment(moving_player)
            self.time_state_manager.move_count += 1
            self.time_state_manager.apply_bonus_time()
            logger.debug(
                "[clock][game=%s] after move adjustments mover=%s move_count=%s remaining=%s",
                self.game_id, moving_player, self.time_state_manager.move_count,
                self.time_state_manager.time_remaining,
            )
            # Update game state
            self.move_handler.record_move(move_data)
            if piece and (piece.lower() == 'p' or (target_piece and target_piece != '')):
                self.cache_storage.reset_halfmove_clock()
            else:
                self.cache_storage.increment_halfmove_clock()
            self.cache_storage.add_move_to_history({
                'move': move_data,
                'board': [row.copy() for row in self.board.initialize_board],
                'current_player': self.board.current_player,
                'halfmove_clock': self.cache_storage.get_halfmove_clock()
            })
            self.cache_storage.clear_redo_stack()  # Clear redo stack only after successful move
            self.cache_storage.set_insufficient_material_cache(None)
            board_hash = self.cache_storage.get_board_state_hash(
                self.board.initialize_board,
                self.board.current_player,
                self.board.castling_rights,
                self.board.en_passant_target
            )
            self.cache_storage.increment_board_state(board_hash)
            self.move_handler.clear_cache()
            self.board.update_attack_map()  # Update attack map after every move
            self.switch_player_timer()  # Switch timer to the other player after successful move
            logger.info("Move processed: %s to %s", (start_x, start_y), (end_x, end_y))
            return self.board_manager()
        except Exception as e:
            # logger.error(f"Move processing failed: {e}", exc_info=True)
            self.move_handler.clear_cache()  # Ensure cache is cleared even on failure
            raise

    def undo(self):
        """Undo the last move and return the new board state"""
        try:
            # Stop current timer before undo
            self.time_state_manager.stop_timer()
            if self.state_manager.undo_move():
                # Restore time state from move history
                last_move = self.state_manager.cache_storage.get_move_history()[-1] if self.state_manager.cache_storage.get_move_history() else None
                if last_move and 'move' in last_move and 'time_state' in last_move['move']:
                    self.time_state_manager.restore_time_state(last_move['move']['time_state'])
                return self.board_manager()
            return None
        except Exception as e:
            # logger.error(f"Error undoing move: {e}", exc_info=True)
            raise

    def redo(self):
        """Redo the last undone move and return the new board state"""
        try:
            # Stop current timer before redo
            self.time_state_manager.stop_timer()
            if self.state_manager.redo_move():
                # Update time state based on the redone move
                move_history = self.state_manager.cache_storage.get_move_history()
                move_data = move_history[-1]['move'] if move_history and 'move' in move_history[-1] else None
                if move_data and 'time_state' in move_data:
                    self.time_state_manager.restore_time_state(move_data['time_state'])
                else:
                    self.time_state_manager.start_timer(self.board.current_player)
                return self.board_manager()
            return None
        except Exception as e:
            # logger.error(f"Error redoing move: {e}", exc_info=True)
            raise

    def resign(self):
        """Handle player resignation"""
        try:
            # Get the current player who is resigning
            resigning_player = self.board.current_player
            # Set game over state with the opponent as winner
            game_over_state = {
                'game_over': True,
                'reason': 'resignation',
                'winner': 'black' if resigning_player == 'white' else 'white'
            }
            # Return the updated board state
            board_state = self.board_manager()
            board_state['game_over'] = game_over_state
            return board_state
        except Exception as e:
            # logger.error(f"Error processing resignation: {e}", exc_info=True)
            raise






