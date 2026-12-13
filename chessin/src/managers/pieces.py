# pieces.py
from typing import List, Tuple, Callable, Optional, Any, Union
import logging

logger = logging.getLogger(__name__)


class Piece:
    """
    Piece ko board ka reference nahi milta — sirf zaroori query functions.
    Is liye piece board ko call nahi karta, sirf ye functions call karta hai.
    """
    def __init__(
        self,
        x: int,
        y: int,
        is_empty: Callable[[int, int], bool],
        is_enemy: Callable[[int, int, str], bool],
        get_piece: Callable[[int, int], Any],
        color: str,
    ):
        self.x = x
        self.y = y
        self.is_empty = is_empty
        self.is_enemy = is_enemy
        self.get_piece = get_piece
        self.color = color

    def get_moves(self) -> List[Tuple[int, int]]:
        """Har piece apna implementation dega."""
        raise NotImplementedError

# Constants for clarity
WHITE = 'white'
BLACK = 'black'
WHITE_DIRECTION = -1
BLACK_DIRECTION = 1
WHITE_START_ROW = 6
BLACK_START_ROW = 1
WHITE_PROMOTION_ROW = 0
BLACK_PROMOTION_ROW = 7
PROMOTION_PIECES = ['q', 'r', 'b', 'n']
class Pawn(Piece):
    def __init__(
        self,
        x: int,
        y: int,
        is_empty: Callable[[int, int], bool],
        is_enemy: Callable[[int, int, str], bool],
        get_piece: Callable[[int, int], Any],
        color: str,
        en_passant_target: Optional[Tuple[int, int]] = None,
    ):
        super().__init__(x, y, is_empty, is_enemy, get_piece, color)
        self.en_passant_target = en_passant_target

    def get_moves(self) -> List[Union[Tuple[int, int], Tuple[int, int, str]]]:
        x, y = self.x, self.y
        color = self.color
        direction = WHITE_DIRECTION if color == WHITE else BLACK_DIRECTION
        start_row = WHITE_START_ROW if color == WHITE else BLACK_START_ROW
        promotion_row = WHITE_PROMOTION_ROW if color == WHITE else BLACK_PROMOTION_ROW

        moves: List[Union[Tuple[int, int], Tuple[int, int, str]]] = []

        # Normal move (including promotion)
        new_y = y + direction
        if 0 <= new_y < 8 and self.is_empty(x, new_y):
            if new_y == promotion_row:
                moves.extend((x, new_y, promo) for promo in PROMOTION_PIECES)
            else:
                moves.append((x, new_y))

            # Double move from starting position
            if y == start_row:
                double_y = y + 2 * direction
                if 0 <= double_y < 8 and self.is_empty(x, double_y):
                    moves.append((x, double_y))

        # Captures (including promotion captures)
        for dx in (-1, 1):
            nx, ny = x + dx, y + direction
            if 0 <= nx < 8 and 0 <= ny < 8:
                if self.is_enemy(nx, ny, color):
                    if ny == promotion_row:
                        moves.extend((nx, ny, promo) for promo in PROMOTION_PIECES)
                    else:
                        moves.append((nx, ny))

        # En passant
        if self.en_passant_target:
            ep_x, ep_y = self.en_passant_target
            if (
                ep_y == y + direction
                and abs(ep_x - x) == 1
                and self.is_empty(ep_x, ep_y)
            ):
                moves.append((ep_x, ep_y))

        return moves

KNIGHT_DIRECTIONS = [
    (2, 1), (1, 2), (-1, 2), (-2, 1),
    (-2, -1), (-1, -2), (1, -2), (2, -1)]
class Knight(Piece):
    def get_moves(self) -> List[Tuple[int, int]]:
        moves: List[Tuple[int, int]] = []
        for dx, dy in KNIGHT_DIRECTIONS:
            nx, ny = self.x + dx, self.y + dy
            if 0 <= nx < 8 and 0 <= ny < 8:
                if self.is_empty(nx, ny) or self.is_enemy(nx, ny, self.color):
                    moves.append((nx, ny))
        return moves

ROOK_DIRECTIONS = [(1, 0), (0, 1), (-1, 0), (0, -1)]
class Rook(Piece):
    # def get_moves(self) -> List[Tuple[int, int]]:
    def get_moves(self):   # ✅ sirf self
        moves: List[Tuple[int, int]] = []
        for dx, dy in ROOK_DIRECTIONS:
            nx, ny = self.x + dx, self.y + dy
            while 0 <= nx < 8 and 0 <= ny < 8:
                if self.is_empty(nx, ny):
                    moves.append((nx, ny))
                elif self.is_enemy(nx, ny, self.color):
                    moves.append((nx, ny))
                    break
                else:
                    break  # apna piece — ruk jao
                nx += dx
                ny += dy
        return moves
    

BISHOP_DIRECTIONS = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
class Bishop(Piece):
     def get_moves(self) -> List[Tuple[int, int]]:
        moves: List[Tuple[int, int]] = []
        for dx, dy in BISHOP_DIRECTIONS:
            nx, ny = self.x + dx, self.y + dy
            while 0 <= nx < 8 and 0 <= ny < 8:
                if self.is_empty(nx, ny):
                    moves.append((nx, ny))
                elif self.is_enemy(nx, ny, self.color):
                    moves.append((nx, ny))
                    break
                else:
                    break  # apna piece — ruk jao
                nx += dx
                ny += dy
        return moves
     

QUEEN_DIRECTIONS = ROOK_DIRECTIONS + BISHOP_DIRECTIONS
class Queen(Piece):
    def get_moves(self) -> List[Tuple[int, int]]:
        moves: List[Tuple[int, int]] = []
        for dx, dy in QUEEN_DIRECTIONS:
            nx, ny = self.x + dx, self.y + dy
            while 0 <= nx < 8 and 0 <= ny < 8:
                if self.is_empty(nx, ny):
                    moves.append((nx, ny))
                elif self.is_enemy(nx, ny, self.color):
                    moves.append((nx, ny))
                    break
                else:
                    break
                nx += dx
                ny += dy
        return moves


KING_DIRECTIONS = [
    (1, 0), (0, 1), (-1, 0), (0, -1),
    (1, 1), (1, -1), (-1, 1), (-1, -1),
]

class King(Piece):
    def __init__(self, x, y, is_empty, is_enemy, get_piece, color,
                 castling_rights=None, is_square_attacked=None):
        super().__init__(x, y, is_empty, is_enemy, get_piece, color)
        self.castling_rights = castling_rights or {}
        self.is_square_attacked = is_square_attacked

    def get_moves(self):
        moves = []
        for dx, dy in KING_DIRECTIONS:
            nx, ny = self.x + dx, self.y + dy
            if 0 <= nx < 8 and 0 <= ny < 8:
                if self.is_empty(nx, ny) or self.is_enemy(nx, ny, self.color):
                    moves.append((nx, ny))

        # Castling
        if self.y == (7 if self.color == 'white' else 0):
            logger.debug(
                "[CASTLING][MOVE_GEN] King %s at (%s,%s); rights=%s; attack_check_available=%s",
                self.color, self.x, self.y, self.castling_rights,
                self.is_square_attacked is not None,
            )
        if self.castling_rights and self.is_square_attacked:
            home_row = 7 if self.color == 'white' else 0
            # if self.y == home_row and self.x == 4:
            if self.y == home_row:
                # King side
                kingside_right = self.castling_rights.get('king_side')
                kingside_path_clear = self.is_empty(5, home_row) and self.is_empty(6, home_row)
                kingside_safe = not any(
                    self.is_square_attacked(x, home_row, self.color) for x in (4, 5, 6)
                )
                logger.debug(
                    "[CASTLING][MOVE_GEN] %s kingside: right=%s path_clear=%s safe_squares=%s",
                    self.color, kingside_right, kingside_path_clear, kingside_safe,
                )
                if kingside_right and kingside_path_clear and kingside_safe:
                    moves.append((6, home_row))
                # Queen side
                queenside_right = self.castling_rights.get('queen_side')
                queenside_path_clear = all(self.is_empty(x, home_row) for x in (1, 2, 3))
                queenside_safe = not any(
                    self.is_square_attacked(x, home_row, self.color) for x in (4, 3, 2)
                )
                logger.debug(
                    "[CASTLING][MOVE_GEN] %s queenside: right=%s path_clear=%s safe_squares=%s",
                    self.color, queenside_right, queenside_path_clear, queenside_safe,
                )
                if queenside_right and queenside_path_clear and queenside_safe:
                    moves.append((2, home_row))
        elif self.y == (7 if self.color == 'white' else 0):
            logger.debug(
                "[CASTLING][MOVE_GEN] %s castling skipped: rights or attack-check callback missing",
                self.color,
            )
        return moves
