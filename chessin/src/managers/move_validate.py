from typing import Optional, Dict, Any
import logging
from .board import Board
from .move_handler import MoveHandler
from .exceptions import InvalidMoveError, CheckError

logger = logging.getLogger(__name__)

PROMOTION_RANK_WHITE = 0
PROMOTION_RANK_BLACK = 7
# White ki peeche wali line y=7 hai, black ki y=0. Promotion rank iska ulta hai.
HOME_RANK_WHITE = 7
HOME_RANK_BLACK = 0
VALID_PROMOTIONS = ['q', 'r', 'b', 'n']


class MoveValidate:
    #01 Initialize the MoveValidate class with a board and move handler
    def __init__(self, board: Board, move_handler: MoveHandler):
        self.board = board
        self.move_handler = move_handler

    def _capture_move_snapshot(self):
        """Board ki copy, taake illegal move poora wapas ho sake."""
        return {
            'board': [row[:] for row in self.board.initialize_board],
            'castling_rights': {
                'white': dict(self.board.castling_rights['white']),
                'black': dict(self.board.castling_rights['black']),
            },
            'en_passant_target': self.board.en_passant_target,
            'moved_pieces': dict(self.board.moved_pieces),
            'current_player': self.board.current_player,
        }

    def _restore_move_snapshot(self, snapshot):
        """Illegal move ke baad board bilkul pehli state par lao."""
        self.board.initialize_board = [row[:] for row in snapshot['board']]
        self.board.castling_rights = {
            'white': dict(snapshot['castling_rights']['white']),
            'black': dict(snapshot['castling_rights']['black']),
        }
        self.board.en_passant_target = snapshot['en_passant_target']
        self.board.moved_pieces = dict(snapshot['moved_pieces'])
        self.board.current_player = snapshot['current_player']
        self.board._attacks_ready = False

    # ==============================================
    # POST METHOD FLOW (Called from GameState.process_move())
     # POST METHOD FLOW (Main move processing)
    # ==============================================
    def make_move(self, move_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process a move with comprehensive error handling."""
        from .exceptions import InvalidMoveError, CheckError, BoardStateError
        try:
            # Validate move_data structure
            required_keys = ['startX', 'startY', 'endX', 'endY']
            if not all(k in move_data for k in required_keys):
                raise InvalidMoveError("Missing required move data")
            start_x, start_y = move_data['startX'], move_data['startY']
            end_x, end_y = move_data['endX'], move_data['endY']
            promotion = move_data.get('promotion')
            # logger.debug(f"Processing move from ({start_x},{start_y}) to ({end_x},{end_y})")
            # logging.debug(f"Promotion choice: {promotion}")

            self.validate_move(start_x, start_y, end_x, end_y, promotion)

            piece = self.board.get_piece(start_x, start_y)
            if not piece:
                raise InvalidMoveError("No piece at starting position")
            target_piece = self.board.get_piece(end_x, end_y)
            is_castling = piece.lower() == 'k' and abs(end_x - start_x) == 2
            is_en_passant = piece.lower() == 'p' and (end_x, end_y) == self.board.en_passant_target
            color = 'white' if piece.isupper() else 'black'
            if is_castling:
                logger.info(
                    "[CASTLING][EXECUTE] %s king move (%s,%s)->(%s,%s); rights_before=%s",
                    color, start_x, start_y, end_x, end_y, self.board.castling_rights,
                )

            # Handle promotion
            final_piece = self._handle_promotion(piece, end_y, promotion, color)

            # Agar move baad mein illegal nikle to yahi snapshot wapas lagao.
            snapshot = self._capture_move_snapshot()
            self.board._attacks_ready = False

            # Execute move
            self.board.initialize_board[start_y][start_x] = ''
            self.board.initialize_board[end_y][end_x] = final_piece
            self.board.mark_as_moved(start_x, start_y, piece)

            if is_en_passant:
                self._handle_en_passant(start_x, start_y, end_x, end_y)

            if is_castling:
                self._handle_castling(start_x, start_y, end_x, end_y, piece)

            # Update en passant target
            if final_piece.lower() == 'p' and abs(start_y - end_y) == 2:
                mid_y = (start_y + end_y) // 2
                self.board.en_passant_target = (end_x, mid_y)
            else:
                self.board.en_passant_target = None

            self._update_castling_rights(piece, start_x, start_y, color)
            self._clear_castling_if_rook_captured(target_piece, end_x, end_y)

            # Check if move leaves king in check
            if self.move_handler.is_in_check(color):
                # Poori state wapas. Sirf do squares wapas karne se en passant
                # ka maara hua pawn gayab reh jaata tha aur castling bigad jaati thi.
                self._restore_move_snapshot(snapshot)
                raise CheckError('Move leaves your king in check!')

            self.board.current_player = 'black' if self.board.current_player == 'white' else 'white'
            # HIGHLIGHT: This POST method mutates board state and returns new state
            return {'success': True, 'board_state': self.board.initialize_board}
        except (InvalidMoveError, CheckError) as e:
            # logger.debug(f"Move validation failed: {e}")
            raise
        except Exception as e:
            # logger.error(f"Unexpected error processing move: {e}", exc_info=True)
            if 'snapshot' in locals():
                self._restore_move_snapshot(snapshot)
            raise InvalidMoveError("Failed to process move") from e
        
    def _handle_promotion(self, piece: str, end_y: int, promotion: Optional[str], color: str) -> str:
        """Handle pawn promotion logic."""
        promotion_rank = PROMOTION_RANK_WHITE if color == 'white' else PROMOTION_RANK_BLACK
        if piece.lower() == 'p' and end_y == promotion_rank:
            promotion = promotion or 'q'  # Default to queen
            if promotion.lower() not in VALID_PROMOTIONS:
                promotion = 'q'  # Fallback to queen
            promoted_piece = promotion.upper() if color == 'white' else promotion.lower()
            # logger.debug(f"Promoting pawn to {promoted_piece}")
            return promoted_piece
        return piece

    def _handle_castling(self, start_x: int, start_y: int, end_x: int, end_y: int, piece: str):
        """Handle castling move."""
        direction = 1 if end_x > start_x else -1
        rook_start_x = 7 if direction == 1 else 0
        rook_end_x = end_x - direction
        rook_piece = self.board.get_piece(rook_start_x, start_y)
        logger.debug(
            "[CASTLING][ROOK_MOVE] King=%r; rook %r from (%s,%s) to (%s,%s)",
            piece, rook_piece, rook_start_x, start_y, rook_end_x, start_y,
        )
        self.board.initialize_board[start_y][rook_start_x] = ''
        self.board.initialize_board[start_y][rook_end_x] = rook_piece
        self.board.mark_as_moved(rook_start_x, start_y, rook_piece)

    def _handle_castling_revert(self, start_x: int, start_y: int, end_x: int, end_y: int):
        """Revert castling move if king is in check after castling."""
        direction = 1 if end_x > start_x else -1
        rook_start_x = 7 if direction == 1 else 0
        rook_end_x = end_x - direction
        rook_piece = self.board.get_piece(rook_end_x, start_y)
        self.board.initialize_board[start_y][rook_start_x] = rook_piece
        self.board.initialize_board[start_y][rook_end_x] = ''
        self.board.mark_as_moved(rook_start_x, start_y)

    def _handle_en_passant(self, start_x: int, start_y: int, end_x: int, end_y: int):
        """Handle en passant capture."""
        enemy_pawn_y = start_y
        self.board.initialize_board[enemy_pawn_y][end_x] = ''

    def _update_castling_rights(self, piece: str, start_x: int, start_y: int, color: str):
        """Update castling rights after move."""
        if piece.lower() == 'k':
            self.board.castling_rights[color]['kingside'] = False
            self.board.castling_rights[color]['queenside'] = False
        elif piece.lower() == 'r':
            home_rank = HOME_RANK_WHITE if color == 'white' else HOME_RANK_BLACK
            if start_x == 7 and start_y == home_rank:
                self.board.castling_rights[color]['kingside'] = False
            elif start_x == 0 and start_y == home_rank:
                self.board.castling_rights[color]['queenside'] = False

    def _clear_castling_if_rook_captured(self, target_piece, end_x, end_y):
        """Agar rook apne ghar ke kone par maara jaye to us taraf ki castling khatam."""
        if not target_piece or target_piece.lower() != 'r':
            return
        captured_color = 'white' if target_piece.isupper() else 'black'
        home_rank = HOME_RANK_WHITE if captured_color == 'white' else HOME_RANK_BLACK
        if end_y != home_rank:
            return
        if end_x == 7:
            self.board.castling_rights[captured_color]['kingside'] = False
        elif end_x == 0:
            self.board.castling_rights[captured_color]['queenside'] = False


    # ==============================================
    # GET METHOD LOGIC (Move validation)
    # ==============================================
    def validate_move(self, start_x, start_y, end_x, end_y, promotion=None):
        """Validate a move with comprehensive checks."""
        from .exceptions import InvalidMoveError
        try:
            # Basic validation
            if not all(0 <= coord < 8 for coord in [start_x, start_y, end_x, end_y]):
                raise InvalidMoveError("Move out of board bounds")
            if start_x == end_x and start_y == end_y:
                raise InvalidMoveError("Cannot move to the same square")
            piece = self.board.get_piece(start_x, start_y)
            if not piece:
                raise InvalidMoveError("No piece at the starting square")
            # Turn validation
            current_color = 'white' if piece.isupper() else 'black'
            if current_color != self.board.current_player:
                raise InvalidMoveError(f"It's not {current_color}'s turn")
            is_pawn = piece.lower() == 'p'
            promotion_rank = PROMOTION_RANK_WHITE if current_color == 'white' else PROMOTION_RANK_BLACK

            # Promotion validation - flexible
            if is_pawn and end_y == promotion_rank:
                if promotion is None:
                    raise InvalidMoveError("Promotion required when pawn reaches last rank")
                if promotion.lower() not in VALID_PROMOTIONS:
                    raise InvalidMoveError("Invalid promotion piece (must be Q, R, B, or N)")
            if promotion:
                if not (is_pawn and end_y == promotion_rank):
                    raise InvalidMoveError("Promotion only allowed for pawns reaching last rank")
                if promotion.lower() not in VALID_PROMOTIONS:
                    raise InvalidMoveError("Invalid promotion piece (must be Q, R, B, or N)")
            # Get possible moves (cached)
            possible_moves = self.move_handler._possible_moves(start_x, start_y)
            # For pawn promotion moves, accept any valid move to the last rank
            if is_pawn and end_y == promotion_rank:
                move_to_check = (end_x, end_y)
                if not any(move[:2] == move_to_check for move in possible_moves):
                    raise InvalidMoveError("Invalid pawn promotion move")
            else:
                move_to_check = (end_x, end_y, promotion.lower()) if promotion else (end_x, end_y)
                if move_to_check not in possible_moves:
                    raise InvalidMoveError("Move not allowed by piece rules")
            # Special case validations
            if piece.lower() == 'k' and abs(end_x - start_x) == 2:
                # logger.debug(
                #     "[CASTLING][MOVE_CHECK] Candidate from (%s,%s) to (%s,%s); generated_moves=%s",
                #     start_x, start_y, end_x, end_y, possible_moves,
                # )
                if not self.move_handler.validate_castling(start_x, start_y, end_x):
                    # logger.warning("[CASTLING][MOVE_CHECK] Rejected by validate_castling")
                    raise InvalidMoveError("Invalid castling move")
            if piece.lower() == 'k':
                temp_board = self.board.copy()
                temp_board.initialize_board[start_y][start_x] = ''
                temp_board.initialize_board[end_y][end_x] = piece
                if MoveHandler(temp_board).is_in_check(self.board.current_player):
                    raise InvalidMoveError("Cannot move king into check")
            # Draw yahan move ko illegal nahi banata. Game over check move ke baad hota hai.
            if self.move_handler.is_threefold_repetition():
                logger.info("Position already repeated; draw is decided after the move")
            if self.move_handler.is_fifty_move_rule():
                logger.info("Fifty-move count already reached; draw is decided after the move")
            if self.move_handler.would_move_leave_king_in_check(start_x, start_y, end_x, end_y):
                raise InvalidMoveError("Move leaves your king in check")
            # Additional pawn-specific validation
            if piece.lower() == 'p':
                color = 'white' if piece.isupper() else 'black'
                direction = -1 if color == 'white' else 1
                if (color == 'white' and end_y > start_y) or (color == 'black' and end_y < start_y):
                    raise InvalidMoveError("Pawns cannot move backward")
                # Check valid pawn moves
                if start_x == end_x:  # Forward move
                    distance = abs(end_y - start_y)
                    if distance > 2 or (distance == 2 and not (
                        (color == 'white' and start_y == 6) or 
                        (color == 'black' and start_y == 1)
                    )):
                        raise InvalidMoveError("Invalid pawn move distance")
                elif abs(start_x - end_x) == 1:  # Capture
                    if abs(end_y - start_y) != 1:
                        raise InvalidMoveError("Invalid pawn capture")
                else:
                    raise InvalidMoveError("Invalid pawn move")
            # En passant validation
            # En passant ka nishana destination square hai, starting square nahi.
            if (piece.lower() == 'p' and self.board.en_passant_target
                    and (end_x, end_y) == self.board.en_passant_target and start_x != end_x):
                if not self._validate_en_passant(start_x, start_y, end_x, end_y):
                    raise InvalidMoveError("Invalid en passant move")
            return True
        except Exception as e:
            # logger.error(f"Move validation failed: {e}", exc_info=True)
            if not isinstance(e, InvalidMoveError):
                raise InvalidMoveError("Move validation error") from e
            raise

    def _validate_en_passant(self, x: int, y: int, nx: int, ny: int) -> bool:
        """More robust en passant validation"""
        if not self.board.en_passant_target:
            return False
        piece = self.board.get_piece(x, y)
        if not piece or piece.lower() != 'p':
            return False
        ep_x, ep_y = self.board.en_passant_target
        color = 'white' if piece.isupper() else 'black'
        return (ny == ep_y and nx == ep_x and abs(x - ep_x) == 1 and y == (3 if color == 'white' else 4))













