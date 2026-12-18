import hashlib
import json
import logging
from functools import lru_cache
from typing import Tuple, List, Union, Dict, Type
from .board import Board
from .cache_storage import CacheStorage

logger = logging.getLogger(__name__)

class MoveHandler:
    #01 Initialize the MoveHandler with a board instance
    def __init__(self, board: Board, cache_storage: CacheStorage = None):
        self.board = board
        self.cache_storage = cache_storage or CacheStorage()

    # ==============================================
    # GET METHOD LOGIC (Move Generation, State Queries)
    # ==============================================
    def _create_piece(self, piece_symbol: str, x: int, y: int, board=None):
      """Create piece instance using Board's registered piece classes."""
      from .exceptions import PieceError
      board = board or self.board

      if not piece_symbol or not isinstance(piece_symbol, str):
        raise PieceError("Invalid piece symbol")
      
      try:
         piece_type = piece_symbol.lower()
         piece_class = board.get_piece_class(piece_type)      # ✅ board.py se
         if piece_class is None:
            raise PieceError(f"Unknown piece type: {piece_type}")

         color = 'white' if piece_symbol.isupper() else 'black'

        # Board-aware constructor (pieces.py signature ke mutabiq)
         kwargs = dict(
            x=x, y=y,
            is_empty=board.is_empty,
            is_enemy=board.is_enemy,
            get_piece=board.get_piece,
            color=color,
        )

        # Pawn-specific kwargs
         if piece_type == 'p':
            kwargs['en_passant_target'] = board.en_passant_target

        # King-specific kwargs (castling) — NOTE: yeh ab 'p' ke bahar hai
         if piece_type == 'k':
            cr = board.castling_rights[color]
            kwargs['castling_rights'] = {
                'king_side': cr['kingside'],
                'queen_side': cr['queenside'],
            }
            kwargs['is_square_attacked'] = board.is_square_under_attack
            # logger.debug(
            #     "[CASTLING][PIECE_SETUP] Creating %s king at (%s,%s); board_rights=%s; "
            #     "king_kwargs=%s",
            #     color, x, y, board.castling_rights[color],
            #     {key: value for key, value in kwargs.items()
            #      if key in ('castling_rights', 'is_square_attacked')},
            # )

         return piece_class(**kwargs)

      except PieceError:
         raise
      except TypeError as e:
        # logger.error(f"Piece constructor mismatch: {e}", exc_info=True)
        raise PieceError(f"Piece constructor mismatch for {piece_type}") from e
      except Exception as e:
        # logger.error(f"Error creating piece: {e}", exc_info=True)
        raise PieceError("Failed to create piece instance") from e
        
        
    #03 Clear all caches to reset state
    def clear_cache(self):
        """Clear all caches."""
        self.cache_storage.clear_cache()
        self._possible_moves.cache_clear()
        # In do caches ko clear na karne se purani position ke moves wapas aa jaate the.
        self.get_all_possible_moves.cache_clear()
        self.is_insufficient_material.cache_clear()
        if hasattr(self, '_move_cache'):
            self._move_cache.clear()

    #04 Check if piece should be skipped based on current player
    def _should_skip_piece(self, piece_symbol: str) -> bool:
        """Check if piece should be skipped based on current player."""
        if not piece_symbol or not isinstance(piece_symbol, str):
            return True
        current_player = self.board.current_player
        color = 'white' if piece_symbol.isupper() else 'black'
        return current_player != color

    #10 Get all possible moves for current player
    @lru_cache(maxsize=128)
    def get_all_possible_moves(self) -> List[Union[Tuple[int, int, int, int], Tuple[int, int, int, int, str]]]:
        """Get all possible moves for current player with validation."""
        from .exceptions import BoardStateError
        try:
            moves = []
            for y in range(8):
                for x in range(8):
                    piece_symbol = self.board.get_piece(x, y)
                    if not piece_symbol:  # Skip empty squares
                        continue
                    if self._should_skip_piece(piece_symbol):
                        continue
                    piece = self._create_piece(piece_symbol, x, y)
                    if not piece:
                        continue
                    piece_type = piece_symbol.lower()
                    try:
                        new_moves = piece.get_moves()
                        self._process_moves(moves, x, y, new_moves, piece_type)
                    except Exception as e:
                        # logger.error(f"Error getting moves for {piece_symbol} at ({x},{y}): {e}")
                        continue
            return moves
        except Exception as e:
            # logger.error("Error in get_all_possible_moves", exc_info=True)
            raise BoardStateError("Failed to get all possible moves") from e
    
    #05 Process and format moves with validation
    def _process_moves(self, moves: list, x: int, y: int, new_moves: list, piece_type: str):
        """Process and format moves with validation."""
        for move in new_moves:
            try:
                if piece_type == 'p' and len(move) == 3:
                    nx, ny, promo = move
                    if promo.lower() in ['q', 'r', 'b', 'n']:
                        moves.append((x, y, nx, ny, promo))
                elif len(move) == 2:
                    nx, ny = move
                    moves.append((x, y, nx, ny))
                else:
                    logging.warning(f"Invalid move format: {move}")
            except (TypeError, ValueError) as e:
                logging.error(f"Error processing move {move}: {e}")
    
    # ==============================================
    # GET METHOD FLOW (Called from GameState.possible_moves())
    # ==============================================
    @lru_cache(maxsize=256)
    def _possible_moves(self, x: int, y: int, ignore_turn: bool = False) -> list:
        """Get possible moves for piece at (x,y) with enhanced caching."""
        piece_symbol = self.board.get_piece(x, y)
        if not piece_symbol or (not ignore_turn and self._should_skip_piece(piece_symbol)):
            return []
        # Add board state to cache key for more accurate caching
        cache_key = (x, y, hash(str(self.board.initialize_board)), 
                    self.board.en_passant_target, self.board.current_player)
        if hasattr(self, '_move_cache') and cache_key in self._move_cache:
            return self._move_cache[cache_key]
        piece = self._create_piece(piece_symbol, x, y)
        if not piece:
            return []
        self.board.update_attack_map()
        moves = piece.get_moves()
        if not hasattr(self, '_move_cache'):
            self._move_cache = {}
        self._move_cache[cache_key] = moves
        if moves:
            logger.debug(f"===>Found {len(moves)} possible moves for {piece_symbol} at ({x},{y})")
        return moves
    
    #20 Get all opponent moves with recursion control and caching
    def get_all_opponent_moves(self, opponent_color: str, depth: int = 0) -> List[Tuple[int, int]]:
        """Get all opponent moves with recursion control and caching."""
        if depth > 5:  # Reduced from 10 to prevent deep recursion
            logging.error("Max recursion depth in get_all_opponent_moves")
            return []
        cache_key = (opponent_color, json.dumps(self.board.initialize_board, sort_keys=True))
        cached = self.cache_storage.get_opponent_moves(cache_key)
        if cached is not None:
            return cached
        opponent_moves = []
        for y in range(8):
            for x in range(8):
                piece_symbol = self.board.get_piece(x, y)
                if not piece_symbol or ('white' if piece_symbol.isupper() else 'black') != opponent_color:
                    continue

                for move in self._possible_moves(x, y, ignore_turn=True):
                    nx, ny = move[0], move[1]
                    temp_board = self._simulate_move(x, y, nx, ny, piece_symbol)
                    # depth ko board ki jagah pass mat karo. Alag cache use karo
                    # taake asli game ka king-position cache kharab na ho.
                    if not MoveHandler(temp_board).is_in_check(opponent_color):
                        opponent_moves.append((nx, ny))
        self.cache_storage.set_opponent_moves(cache_key, opponent_moves)
        return opponent_moves

    #12 Find king position with caching
    def find_king_position(self, color: str, board: Board = None) -> Tuple[int, int]:
        """Find king position with caching."""
        board = board or self.board
        use_cache = board is self.board
        if use_cache:
            cached_pos = self.cache_storage.get_king_position(color)
            if cached_pos is not None:
                return cached_pos
        king_symbol = 'K' if color == 'white' else 'k'
        for y, row in enumerate(board.initialize_board):
            for x, piece in enumerate(row):
                if piece == king_symbol:
                    if use_cache:
                        self.cache_storage.set_king_position(color, (x, y))
                    return (x, y)
        raise ValueError(f"{color} king not found")
    
    #13 Check if king is in check by verifying if any opponent piece can attack the king, including path blocking for sliding pieces.
    def is_in_check(self, color: str, board: 'Board' = None) -> bool:  # <-- GET: Check check state
        """Check if king is in check, optionally using a custom board state (for simulating pins, etc)."""
        board = board or self.board  # Use provided board or default to self.board
        try:
            self.cache_storage.clear_king_position(color)
            king_x, king_y = self.find_king_position(color, board)
        except ValueError:
            return False
        
        opponent_color = 'black' if color == 'white' else 'white'
        for y in range(8):
            for x in range(8):
                piece = board.get_piece(x, y)
                if not piece or ('white' if piece.isupper() else 'black') != opponent_color:
                    continue
                
                piece_obj = self._create_piece(piece, x, y, board=board)
                if not piece_obj:
                    continue
                
                moves = piece_obj.get_moves()
                for move in moves:
                    nx, ny = move[0], move[1]
                    if (nx, ny) == (king_x, king_y):
                        if piece.lower() in ['b', 'r', 'q']:
                            if not self._is_path_clear(x, y, nx, ny, board):
                                continue
                        return True
        return False
    
    #14 Check if path between two positions is clear for sliding pieces
    def _is_path_clear(self, x1: int, y1: int, x2: int, y2: int, board: 'Board' = None) -> bool:
        """Check if path between two positions is clear (for sliding pieces)."""
        board = board or self.board
        dx = 1 if x2 > x1 else -1 if x2 < x1 else 0
        dy = 1 if y2 > y1 else -1 if y2 < y1 else 0
        x, y = x1 + dx, y1 + dy
        while (x, y) != (x2, y2):
            if not board.is_empty(x, y):
                return False
            x += dx
            y += dy
        return True
    #15 Check for checkmate by verifying if king is in check and has no legal moves, including king escape and blocking/capture moves.
    def is_in_checkmate(self, color: str) -> bool:
        """Check for checkmate by verifying if king is in check and has no legal moves, including king escape and blocking/capture moves.

        Neeche isi naam ka doosra method hai. Python class mein baad wala method
        yahi naam rakh kar is method ki jagah chalega.
        """
        # logger.debug(f"[Checkmate] Checking if {color} is in checkmate.")
        # Double-check: if not in check and no legal moves, it's stalemate, not checkmate
        if not self.is_in_check(color) and not self._has_legal_moves(color):
            # logger.debug(f"[Checkmate] {color} is not in check and has no legal moves. This is stalemate, not checkmate.")
            return False

        # Check if king has any escape squares
        try:
            king_x, king_y = self.find_king_position(color)
        except ValueError:
            # logger.debug(f"[Checkmate] {color} king not found. Not checkmate.")
            return False
        king_piece = self._create_piece('K' if color == 'white' else 'k', king_x, king_y)
        king_moves = king_piece.get_moves() if king_piece else []
        for move in king_moves:
            nx, ny = move[0], move[1]
            temp_board = self._simulate_move(king_x, king_y, nx, ny, 'K' if color == 'white' else 'k')
            in_check = MoveHandler(temp_board).is_in_check(color)
            # logger.debug(f"[Checkmate] King tries to move to ({nx},{ny}). In check after move? {in_check}")
            if not in_check:
                # logger.debug(f"[Checkmate] {color} king can escape to ({nx},{ny}). Not checkmate.")
                return False  # King can escape
        # Check if any piece can block or capture the attacker
        for y in range(8):
            for x in range(8):
                piece = self.board.get_piece(x, y)
                if not piece or ('white' if piece.isupper() else 'black') != color:
                    continue
                moves = self._possible_moves(x, y)
                for move in moves:
                    nx, ny = move[0], move[1]
                    temp_board = self._simulate_move(x, y, nx, ny, piece)
                    in_check = MoveHandler(temp_board).is_in_check(color)
                    # logger.debug(f"[Checkmate] {piece} at ({x},{y}) tries to move to ({nx},{ny}). In check after move? {in_check}")
                    if not in_check:
                        # logger.debug(f"[Checkmate] {piece} at ({x},{y}) can block/capture at ({nx},{ny}). Not checkmate.")
                        return False  # Can block or capture
        # logger.debug(f"[Checkmate] {color} is in checkmate. No legal moves found.")
        return True  # No legal moves found

    # ==============================================
    # POST METHOD LOGIC (Move Simulation, State Mutation)
    # ==============================================
    def _simulate_move(self, x: int, y: int, nx: int, ny: int, piece_symbol: str) -> Board:
        """Create a new board with the move simulated, with coordinate and piece validation."""
        from .exceptions import BoardStateError, PieceError
        if not all(0 <= coord < 8 for coord in [x, y, nx, ny]):
            raise BoardStateError(f"Coordinates out of bounds: ({x},{y}) -> ({nx},{ny})")
        piece = self.board.get_piece(x, y)
        if not piece:
            raise PieceError(f"No piece at ({x},{y}) to move")
        if piece != piece_symbol:
            raise PieceError(f"Piece mismatch at ({x},{y}): expected {piece_symbol}, found {piece}")
        try:
            temp_board = self.board.copy()
            color = 'white' if piece_symbol.isupper() else 'black'
            temp_handler = MoveHandler(temp_board, self.cache_storage)
            temp_handler.cache_storage.clear_king_position(color)
            temp_board.initialize_board[y][x] = ''
            temp_board.initialize_board[ny][nx] = piece_symbol
            temp_board.mark_as_moved(x, y)
            if piece_symbol.lower() == 'k':
                temp_handler.cache_storage.set_king_position(color, (nx, ny))
            return temp_board
        except Exception as e:
            # logger.error(f"Failed to simulate move: {e}", exc_info=True)
            raise BoardStateError("Move simulation failed") from e
    
    #16 Check if move is within board bounds (pseudo-legal)
    def _is_pseudo_legal(self, x: int, y: int, nx: int, ny: int) -> bool:
        """Check if move is within board bounds (pseudo-legal)."""
        return all(0 <= v < 8 for v in [x, y, nx, ny])
    #17 Check if player has any legal moves with early exit
    def _has_legal_moves(self, color: str) -> bool:
        """Check if player has any legal moves with early exit."""
        for y in range(8):
            for x in range(8):
                piece = self.board.get_piece(x, y)
                if not piece or ('white' if piece.isupper() else 'black') != color:
                    continue

                for move in self._possible_moves(x, y):
                    nx, ny = move[0], move[1]
                    if self._is_pseudo_legal(x, y, nx, ny):
                        temp_board = self._simulate_move(x, y, nx, ny, piece)
                        if not MoveHandler(temp_board).is_in_check(color):
                            return True
        return False
    #18 Check for stalemate by verifying if king is not in check and has no legal moves.
    def is_stalemate(self, color: str) -> bool:
        """Check for stalemate."""
        return not self.is_in_check(color) and not self._has_legal_moves(color)
    #19 Check if a move would leave the king in check
    def would_move_leave_king_in_check(self, x: int, y: int, nx: int, ny: int) -> bool:
        """Check if making this move would leave the king in check."""
        piece = self.board.get_piece(x, y)
        if not piece:
            return False
        color = 'white' if piece.isupper() else 'black'
        temp_board = self._simulate_move(x, y, nx, ny, piece)
        temp_handler = MoveHandler(temp_board, self.cache_storage)
        # Clear king position cache using cache_storage
        temp_handler.cache_storage.clear_king_position(color)
        return temp_handler.is_in_check(color)


  # HIGHLIGHT: This POST method uses GET method (_possible_moves) internally
    def get_all_legal_moves(self, color: str) -> List[Tuple[int, int, int, int]]:# <-- POST: Uses GET (_possible_moves)
        """Optimized version of get_all_legal_moves."""
        legal_moves = []
        king_pos = self.find_king_position(color)
        for y in range(8):
            for x in range(8):
                piece = self.board.get_piece(x, y)
                if not piece or ('white' if piece.isupper() else 'black') != color:
                    continue
                for move in self._possible_moves(x, y):# <-- GET method called
                    nx, ny = move[0], move[1]
                    # Skip king moves that would capture opponent king
                    if piece.lower() == 'k' and self.board.get_piece(nx, ny) and \
                       self.board.get_piece(nx, ny).lower() == 'k':
                        continue
                    temp_board = self._simulate_move(x, y, nx, ny, piece)
                    if not MoveHandler(temp_board).is_in_check(color):
                        if len(move) == 3:  # Promotion move
                            legal_moves.append((x, y, nx, ny, move[2]))
                        else:
                            legal_moves.append((x, y, nx, ny))
        return legal_moves

    @lru_cache(maxsize=32)
    #22 Check if the game is in insufficient material state
    def is_insufficient_material(self) -> bool:
        """Comprehensive insufficient material check, including king+bishop vs king+bishop (same color)."""
        white_pieces = []
        black_pieces = []
        white_bishop_pos = None
        black_bishop_pos = None
        for y in range(8):
            for x in range(8):
                piece = self.board.get_piece(x, y)
                if not piece:
                    continue
                if piece.isupper():
                    white_pieces.append(piece.lower())
                    if piece.lower() == 'b':
                        white_bishop_pos = (x, y)
                else:
                    black_pieces.append(piece.lower())
                    if piece.lower() == 'b':
                        black_bishop_pos = (x, y)
        # King vs King
        if len(white_pieces) == 1 and len(black_pieces) == 1:
            return True
        # King + minor piece vs King
        for pieces, opponent_pieces in [(white_pieces, black_pieces), (black_pieces, white_pieces)]:
            if len(pieces) == 2 and any(p in ['b', 'n'] for p in pieces):
                if len(opponent_pieces) == 1:
                    return True
        # King + bishop vs King + bishop (same color squares)
        if (len(white_pieces) == 2 and white_pieces.count('b') == 1 and
            len(black_pieces) == 2 and black_pieces.count('b') == 1 and
            white_bishop_pos and black_bishop_pos):
            if (white_bishop_pos[0] + white_bishop_pos[1]) % 2 == (black_bishop_pos[0] + black_bishop_pos[1]) % 2:
                return True
        return False

    #07 Validate a move with comprehensive checks
    def _validate_en_passant(self, x: int, y: int, nx: int, ny: int) -> bool:
        """Check if en passant move is valid, including correct rank for capturing pawn."""
        if not self.board.en_passant_target:
            return False
        piece = self.board.get_piece(x, y)
        if not piece or piece.lower() != 'p':
            return False
        color = 'white' if piece.isupper() else 'black'
        # White pawn must be on rank 5 (y == 3), black on rank 4 (y == 4)
        if (color == 'white' and y != 3) or (color == 'black' and y != 4):
            return False
        return (nx, ny) == self.board.en_passant_target and abs(nx - x) == 1
    
    #08 Comprehensive castling validation (merged logic)
    def validate_castling(self, start_x: int, start_y: int, end_x: int) -> bool:
        """Comprehensive castling validation with improved checks"""
        piece = self.board.get_piece(start_x, start_y)
        # logger.debug(
        #     "[CASTLING][VALIDATE] Attempt from (%s,%s) to (%s,%s); piece=%r; rights=%s",
        #     start_x, start_y, end_x, start_y, piece,
        #     self.board.castling_rights,
        # )
        if piece is None or piece.lower() != 'k' or abs(start_x - end_x) != 2:
            # logger.warning("[CASTLING][VALIDATE] Rejected: invalid king or castling distance")
            return False
        
        color = 'white' if piece.isupper() else 'black'

        # King must not have moved
        if self.board.has_moved(start_x, start_y):
            # logger.warning("[CASTLING][VALIDATE] Rejected: king at (%s,%s) has moved", start_x, start_y)
            return False
        
        # King must not be in check
        if self.is_in_check(color):
            # logger.warning("[CASTLING][VALIDATE] Rejected: %s king is currently in check", color)
            return False
        
        direction = 1 if end_x > start_x else -1
        rook_x = 7 if direction == 1 else 0
        
        # Rook checks
        rook_piece = self.board.get_piece(rook_x, start_y)
        expected_rook = 'R' if color == 'white' else 'r'
        if rook_piece != expected_rook or self.board.has_moved(rook_x, start_y):
            # logger.warning(
            #     "[CASTLING][VALIDATE] Rejected: rook invalid/moved at (%s,%s); found=%r expected=%r moved=%s",
            #     rook_x, start_y, rook_piece, expected_rook,
            #     self.board.has_moved(rook_x, start_y),
            # )
            return False
        
        # Path must be clear
        for x_coord in range(min(start_x, rook_x) + 1, max(start_x, rook_x)):
            if not self.board.is_empty(x_coord, start_y):
                # logger.warning(
                #     "[CASTLING][VALIDATE] Rejected: path blocked at (%s,%s) by %r",
                #     x_coord, start_y, self.board.get_piece(x_coord, start_y),
                # )
                return False
        
        # Check all squares the king moves through (including destination)
        for step in range(0, abs(end_x - start_x) + 1):
            check_x = start_x + (direction * step)
            if self.board.is_square_under_attack(check_x, start_y, color):
                # logger.warning(
                #     "[CASTLING][VALIDATE] Rejected: king route square (%s,%s) is attacked",
                #     check_x, start_y,
                # )
                return False
        # Additional explicit check for queenside b1/b8 square
        if direction == -1:
            if self.board.is_square_under_attack(start_x - 1, start_y, color):
                # logger.warning(
                #     "[CASTLING][VALIDATE] Rejected: queenside transit square (%s,%s) is attacked",
                #     start_x - 1, start_y,
                # )
                return False
        # logger.info(
        #     "[CASTLING][VALIDATE] Accepted %s-side castling for %s from (%s,%s) to (%s,%s)",
        #     'king' if direction == 1 else 'queen', color,
        #     start_x, start_y, end_x, start_y,
        # )
        return True


    # ==============================================
    # POST METHOD FLOW (Called from GameState.process_move())
    # ==============================================
    def record_move(self, move_data):
        """Record a move with full state information"""
        piece = self.board.get_piece(move_data['startX'], move_data['startY'])
        target_piece = self.board.get_piece(move_data['endX'], move_data['endY'])
        full_move_data = {
            'move': move_data,
            'board': [row.copy() for row in self.board.initialize_board],
            'current_player': self.board.current_player,
            'halfmove_clock': self.cache_storage.get_halfmove_clock(),
            'castling_rights': {
                'white': dict(self.board.castling_rights['white']),
                'black': dict(self.board.castling_rights['black'])
            },
            'en_passant_target': self.board.en_passant_target
        }
        self.cache_storage.add_move_to_history(full_move_data)
        if piece and (piece.lower() == 'p' or (target_piece and target_piece != '')):
            self.cache_storage.reset_halfmove_clock()
        else:
            self.cache_storage.increment_halfmove_clock()

    def _get_board_state_hash(self) -> str:
        """Generate a unique hash for the current board state."""
        state = (
            str(self.board.initialize_board) +
            str(self.board.current_player) +
            str(self.board.castling_rights) +
            str(self.board.en_passant_target)
        )
        return hashlib.sha256(state.encode()).hexdigest()

    def is_threefold_repetition(self) -> bool:
        """Enhanced threefold repetition check"""
        state = (
            str(self.board.initialize_board),
            self.board.current_player,
            str(self.board.castling_rights),
            str(self.board.en_passant_target)
        )
        state_hash = hashlib.sha256(str(state).encode()).hexdigest()
        return self.cache_storage.get_board_state_count(state_hash) >= 3

    def is_fifty_move_rule(self) -> bool:
        """Check if 50 moves have occurred without capture or pawn move."""
        return self.cache_storage.get_halfmove_clock() >= 50

    def is_in_checkmate(self, color: str) -> bool:
        """Optimized checkmate detection"""
        if not self.is_in_check(color):
            return False
        try:
            king_x, king_y = self.find_king_position(color)
            king_moves = self._possible_moves(king_x, king_y)
            for move in king_moves:
                nx, ny = move[0], move[1]
                if not self.would_move_leave_king_in_check(king_x, king_y, nx, ny):
                    return False
        except ValueError:
            return False
        return not self._has_legal_moves(color)