from typing import List, Tuple, Dict, Set, Optional
from enum import Enum, auto
from collections import defaultdict
from .pieces import Rook, Pawn, Knight, Bishop, Queen, King    # board → piece import ✅




# === CONSTANTS ===
BOARD_WIDTH = 8
BOARD_HEIGHT = 8
KING_SIDE_ROOK_X = 7
QUEEN_SIDE_ROOK_X = 0

class Color(Enum):
    WHITE = 'white'
    BLACK = 'black'

class PieceType(Enum):
    PAWN = 'p'
    KNIGHT = 'n'
    BISHOP = 'b'
    ROOK = 'r'
    QUEEN = 'q'
    KING = 'k'

# === BOARD CLASS ===
class Board:
    # === INITIALIZATION AND CORE STATE ===
    def __init__(self, move_handler=None):
        self._piece_classes = {'p': Pawn, 'n': Knight, 'b': Bishop, 'r': Rook, 'q': Queen, 'k': King}
        self.initialize_board: List[List[str]] = [
            ['r', 'n', 'b', 'q', 'k', 'b', 'n', 'r'],
            ['p', 'p', 'p', 'p', 'p', 'p', 'p', 'p'],
            [''] * BOARD_WIDTH,
            [''] * BOARD_WIDTH,
            [''] * BOARD_WIDTH,
            [''] * BOARD_WIDTH,
            ['P', 'P', 'P', 'P', 'P', 'P', 'P', 'P'],
            ['R', 'N', 'B', 'Q', 'K', 'B', 'N', 'R']
        ]
        self.piece_symbols: Dict[str, str] = {
            'P': '♙', 'N': '♘', 'B': '♗', 'R': '♖', 'Q': '♕', 'K': '♔',
            'p': '♟', 'n': '♞', 'b': '♝', 'r': '♜', 'q': '♛', 'k': '♚'
        }
        self.current_player: str = 'white'
        self.castling_rights: Dict[str, Dict[str, bool]] = {
            'white': {'kingside': True, 'queenside': True},
            'black': {'kingside': True, 'queenside': True}
        }
        self.en_passant_target: Optional[Tuple[int, int]] = None
        self.moved_pieces: Dict[Tuple[int, int], bool] = {}
        self.move_handler = move_handler
        self._attack_map: Dict[str, Dict[Tuple[int, int], Set[Tuple[int, int]]]] = {
            'white': defaultdict(set),
            'black': defaultdict(set)
        }
        # False matlab attack map abhi is board position ke liye ready nahi.
        self._attacks_ready = False

    # === BOARD STATE QUERIES ===
    def get_piece(self, x: int, y: int) -> str:
        """Get piece at (x,y) using chess coordinates (row, column)"""
        if not (0 <= x < BOARD_WIDTH and 0 <= y < BOARD_HEIGHT):
            from .exceptions import BoardStateError
            raise BoardStateError(f"Invalid board coordinates ({x},{y})")
        return self.initialize_board[y][x]

    def get_piece_class(self, piece_type: str):
        """Return piece class for a symbol like 'p'/'P'."""
        if not piece_type or not isinstance(piece_type, str):
            return None
        return self._piece_classes.get(piece_type.lower())

    def is_empty(self, x: int, y: int) -> bool:
        """Check if square is empty with bounds checking"""
        try:
            return not self.get_piece(x, y)
        except Exception:
            return False

    def is_enemy(self, x: int, y: int, color: str) -> bool:
        """Check if piece belongs to opponent with bounds checking"""
        if not (0 <= x < BOARD_WIDTH and 0 <= y < BOARD_HEIGHT):
            return False
        piece = self.initialize_board[y][x]
        if not piece:
            return False
        return (piece.islower() and color == 'white') or (piece.isupper() and color == 'black')

    def get_next_player(self) -> str:
        """Return the next player based on the current player."""
        return 'black' if self.current_player == 'white' else 'white'

    def get_color(self, x: int, y: int) -> str:
        """Get color of piece at position (x,y). Empty square returns ''."""
        piece = self.get_piece(x, y)
        if not piece:
            return ''
        return 'white' if piece.isupper() else 'black'

    def has_moved(self, x: int, y: int) -> bool:
        """Check if the piece at (x, y) has moved."""
        return self.moved_pieces.get((x, y), False)

    # === MOVEMENT AND GAME LOGIC ===
    def mark_as_moved(self, x: int, y, piece=None):
        """Mark the piece at (x, y) as moved and update castling rights.

        piece optional hai kyunki move ke baad square khali ho chuka hota hai.
        Caller asli piece pass kare to castling rights sahi update honge.
        """
        self.moved_pieces[(x, y)] = True
        if piece is None:
            piece = self.get_piece(x, y)
        if not piece:
            return
        color = 'white' if piece.isupper() else 'black'
        piece_type = piece.lower()
        if piece_type == 'k':
            self.castling_rights[color]['kingside'] = False
            self.castling_rights[color]['queenside'] = False
        elif piece_type == 'r':
            if x == KING_SIDE_ROOK_X:
                self.castling_rights[color]['kingside'] = False
            elif x == QUEEN_SIDE_ROOK_X:
                self.castling_rights[color]['queenside'] = False

    # === MOVEMENT AND GAME LOGIC ===
    def can_castle_kingside(self, x: int, y: int) -> bool:
        """
        Check if kingside castling is possible for the king at (x, y).
        Args:
            x: The x-coordinate of the king
            y: The y-coordinate of the king
        Returns:
            bool: True if kingside castling is legal, False otherwise
        """
        if not self.is_valid_position(x, y):
            from .exceptions import BoardStateError
            raise BoardStateError(f"Invalid position ({x}, {y})")
        if not self.get_piece(x, y).lower() == 'k':
            return False
        if self.has_moved(x, y):
            return False
        if self.has_moved(KING_SIDE_ROOK_X, y):
            return False
        color = 'white' if self.get_piece(x, y).isupper() else 'black'
        if not self.castling_rights[color]['kingside']:
            return False
        if self.is_square_under_attack(x, y, color):
            return False
        for i in range(x + 1, KING_SIDE_ROOK_X):
            if not self.is_empty(i, y):
                return False
            if self.is_square_under_attack(i, y, color):
                return False
        return True

    def can_castle_queenside(self, x: int, y: int) -> bool:
        """
        Check if queenside castling is possible for the king at (x, y).
        Args:
            x: The x-coordinate of the king
            y: The y-coordinate of the king
        Returns:
            bool: True if queenside castling is legal, False otherwise
        """
        if not self.is_valid_position(x, y):
            from .exceptions import BoardStateError
            raise BoardStateError(f"Invalid position ({x}, {y})")
        if not self.get_piece(x, y).lower() == 'k':
            return False
        if self.has_moved(x, y):
            return False
        if self.has_moved(QUEEN_SIDE_ROOK_X, y):
            return False
        color = 'white' if self.get_piece(x, y).isupper() else 'black'
        if not self.castling_rights[color]['queenside']:
            return False
        if self.is_square_under_attack(x, y, color):
            return False
        for i in range(QUEEN_SIDE_ROOK_X + 1, x):
            if not self.is_empty(i, y):
                return False
            # b-file (x=1) par king nahi chalta, lekin c aur d par attack nahi hona chahiye.
            if i != QUEEN_SIDE_ROOK_X + 1 and self.is_square_under_attack(i, y, color):
                return False
        return True

    def is_valid_position(self, x: int, y: int) -> bool:
        """Check if coordinates are within board bounds."""
        return 0 <= x < BOARD_WIDTH and 0 <= y < BOARD_HEIGHT

    #11 Define methods to manage the board state

    def copy(self):
        """Optimized board copy method"""
        new_board = Board()
        new_board.initialize_board = [row[:] for row in self.initialize_board]
        new_board.current_player = self.current_player
        new_board.castling_rights = {
            'white': dict(self.castling_rights['white']),
            'black': dict(self.castling_rights['black'])
        }
        new_board.en_passant_target = self.en_passant_target
        new_board.moved_pieces = dict(self.moved_pieces)
        return new_board

    def _validate_board_state(self, board):
        """Enhanced board state validation with castling-specific checks"""
        from .exceptions import BoardStateError
        
        try:
            # Check king counts
            white_kings = sum(row.count('K') for row in board.initialize_board)
            black_kings = sum(row.count('k') for row in board.initialize_board)
            if white_kings != 1 or black_kings != 1:
                raise BoardStateError(f"Invalid king count - white: {white_kings}, black: {black_kings}")
            
            # Check pawn positions
            for x in range(8):
                if board.initialize_board[0][x].lower() == 'p' or board.initialize_board[7][x].lower() == 'p':
                    raise BoardStateError("Pawn on invalid rank")
            
            # Additional castling-specific validations
            for color in ['white', 'black']:
                king_symbol = 'K' if color == 'white' else 'k'
                king_pos = None
                
                # Find king position
                for y in range(8):
                    for x in range(8):
                        if board.get_piece(x, y) == king_symbol:
                            if king_pos is not None:
                                raise BoardStateError(f"Multiple {color} kings found")
                            king_pos = (x, y)
                
                if not king_pos:
                    raise BoardStateError(f"{color} king not found")
                
                # Validate castling rights consistency
                if board.has_moved(*king_pos) and any(board.castling_rights[color].values()):
                    raise BoardStateError(f"Inconsistent castling rights for {color}")
                    
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Board state validation failed: {e}")
            raise BoardStateError("Board state validation failed") from e

    ##12 Define methods to render the board
    def render_board(self) -> str:
        """Render the board as a string with symbols and row/column labels."""
        column_labels = "    a   b   c   d   e   f   g   h"
        board_display = [column_labels]

        for row_index, row in enumerate(self.initialize_board):
            row_label = str(8 - row_index)  # Row labels (1-8 from bottom to top)
            row_content = " ".join(self.piece_symbols.get(piece, '.') for piece in row)
            board_display.append(f"{row_label}  {row_content}")

        board_display.append(column_labels)  # Add column labels at the bottom
        return "\n".join(board_display)

    def update_attack_map(self):
        """Update cached attack squares for both colors."""
        self._attacks_ready = False
        self._attack_map.clear()
        for y in range(8):
            for x in range(8):
                piece = self.get_piece(x, y)
                if piece:
                    color = 'white' if piece.isupper() else 'black'
                    moves = self._get_attacks(x, y, piece)
                    for (nx, ny) in moves:
                        key = (nx, ny)
                        if key not in self._attack_map:
                            self._attack_map[key] = {'white': set(), 'black': set()}
                        self._attack_map[key][color].add((x, y))
        self._attacks_ready = True

    def _get_attacks(self, x, y, piece):
        """Return all squares attacked by the piece at (x, y)."""
        # This should call the piece's attack logic, not move logic (e.g. pawns attack diagonally)
        # For simplicity, use similar logic as is_square_under_attack, but for a single piece
        attacks = []
        p = piece.upper()
        color = 'white' if piece.isupper() else 'black'
        directions = {
            'N': [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)],
            'K': [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)],
            'B': [(1, 1), (1, -1), (-1, 1), (-1, -1)],
            'R': [(1, 0), (0, 1), (-1, 0), (0, -1)],
            'Q': [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
        }
        if p == 'P':
            if color == 'white':
                for dx in [-1, 1]:
                    nx, ny = x + dx, y - 1
                    if 0 <= nx < 8 and 0 <= ny < 8:
                        attacks.append((nx, ny))
            else:
                for dx in [-1, 1]:
                    nx, ny = x + dx, y + 1
                    if 0 <= nx < 8 and 0 <= ny < 8:
                        attacks.append((nx, ny))
        elif p == 'N':
            for dx, dy in directions['N']:
                nx, ny = x + dx, y + dy
                if 0 <= nx < 8 and 0 <= ny < 8:
                    attacks.append((nx, ny))
        elif p == 'K':
            for dx, dy in directions['K']:
                nx, ny = x + dx, y + dy
                if 0 <= nx < 8 and 0 <= ny < 8:
                    attacks.append((nx, ny))
        elif p == 'B' or p == 'Q':
            for dx, dy in directions['B']:
                nx, ny = x + dx, y + dy
                while 0 <= nx < 8 and 0 <= ny < 8:
                    attacks.append((nx, ny))
                    if not self.is_empty(nx, ny):
                        break
                    nx += dx
                    ny += dy
        if p == 'R' or p == 'Q':
            for dx, dy in directions['R']:
                nx, ny = x + dx, y + dy
                while 0 <= nx < 8 and 0 <= ny < 8:
                    attacks.append((nx, ny))
                    if not self.is_empty(nx, ny):
                        break
                    nx += dx
                    ny += dy
        return attacks

    def is_square_under_attack(self, x: int, y: int, color: str) -> bool:
        """Optimized version using cached attack map."""
        if not self._attacks_ready:
            self.update_attack_map()
        attackers = self._attack_map.get((x, y), {}).get('black' if color == 'white' else 'white', set())
        return len(attackers) > 0

    def update_bitboard(self):
        """Update the bitboard representation"""
        bitboard = getattr(self, 'bitboard', None)
        if bitboard is None:
            return
        bitboard.update_from_board(self)