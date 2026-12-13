import hashlib
import json
from functools import lru_cache
from typing import Dict, Tuple, List, Optional
import logging

logger = logging.getLogger(__name__)

MAX_MOVE_HISTORY = 100

class CacheStorage:
    def __init__(self):
        self._king_positions = {}  # Cache for king positions
        self._opponent_moves_cache = {}  # Cache for opponent moves
        self._board_state_history = {}   # Track board states for repetition
        self._move_history = []    # Track moves for repetition checks
        self._redo_stack = []  # New stack for redo functionality
        self._halfmove_clock = 0   # For 50-move rule
        self._insufficient_material_cache = None
        
    # Cache management methods
    def clear_cache(self):
        """Clear all caches."""
        self._king_positions.clear()
        self._opponent_moves_cache.clear()
        self._insufficient_material_cache = None
        
    # King position cache
    def get_king_position(self, color: str) -> Optional[Tuple[int, int]]:
        """Get cached king position."""
        return self._king_positions.get(color)
        
    def set_king_position(self, color: str, position: Tuple[int, int]):
        """Cache king position."""
        self._king_positions[color] = position
        
    def clear_king_position(self, color: str):
        """Clear cached king position."""
        if color in self._king_positions:
            del self._king_positions[color]
            
    # Opponent moves cache
    def get_opponent_moves(self, cache_key: Tuple[str, str]) -> Optional[List[Tuple[int, int]]]:
        """Get cached opponent moves."""
        return self._opponent_moves_cache.get(cache_key)
        
    def set_opponent_moves(self, cache_key: Tuple[str, str], moves: List[Tuple[int, int]]):
        """Cache opponent moves."""
        self._opponent_moves_cache[cache_key] = moves
        
    # Board state history
    def get_board_state_count(self, board_hash: str) -> int:
        """Get count of how many times a board state has occurred."""
        return self._board_state_history.get(board_hash, 0)
        
    def increment_board_state(self, board_hash: str):
        """Increment count for a board state."""
        self._board_state_history[board_hash] = self.get_board_state_count(board_hash) + 1
        
    def clear_board_state_history(self):
        """Clear board state history."""
        self._board_state_history.clear()
        
    # Move history
    def add_move_to_history(self, move_data: dict):
        """Add move to history with size limit"""
        if len(self._move_history) >= MAX_MOVE_HISTORY:
            self._move_history.pop(0)  # Remove oldest move if limit reached
        self._move_history.append(move_data)
        # Don't clear redo stack here - moved to process_move in GameState

    def get_move_history(self) -> List[dict]:
        """Get move history."""
        return self._move_history.copy()

    def pop_last_move(self):
        """Remove and return last move from history"""
        if self._move_history:
            return self._move_history.pop()
        return None

    def push_redo_move(self, move_data):
        """Add move to redo stack"""
        self._redo_stack.append(move_data)

    def get_redo_stack(self):
        """Get redo stack"""
        return self._redo_stack.copy()
    
    def clear_history(self):
        self._move_history = []
        self._redo_stack = []

    def clear_move_history(self):
        """Clear move history."""
        self._move_history.clear()
        
    def clear_redo_stack(self):
        """Explicitly clear redo stack."""
        self._redo_stack.clear()

    # Halfmove clock
    def get_halfmove_clock(self) -> int:
        """Get halfmove clock value."""
        return self._halfmove_clock
        
    def set_halfmove_clock(self, value: int):
        """Set halfmove clock value."""
        self._halfmove_clock = value
        
    def increment_halfmove_clock(self):
        """Increment halfmove clock."""
        self._halfmove_clock += 1
        
    def reset_halfmove_clock(self):
        """Reset halfmove clock to 0."""
        self._halfmove_clock = 0
        
    # Insufficient material cache
    def get_insufficient_material_cache(self) -> Optional[bool]:
        """Get insufficient material cache value."""
        return self._insufficient_material_cache
        
    def set_insufficient_material_cache(self, value: bool):
        """Set insufficient material cache value."""
        self._insufficient_material_cache = value
        
    # Board state hashing
    @staticmethod
    def get_board_state_hash(board_state: List[List[str]], 
                           current_player: str, 
                           castling_rights: Dict[str, Dict[str, bool]], 
                           en_passant_target: Optional[Tuple[int, int]]) -> str:
        """Generate a unique hash for the current board state."""
        state = (
            str(board_state) +
            str(current_player) +
            str(castling_rights) +
            str(en_passant_target)
        )
        return hashlib.sha256(state.encode()).hexdigest()
    
    @lru_cache(maxsize=128)
    def is_insufficient_material(self) -> bool:
        """Memoized insufficient material check (stub, implement logic as needed)"""
        # Example: Only kings left
        pieces = [piece for row in getattr(self, 'board', [[]]*8) for piece in row if piece]
        if set(pieces) <= {'K', 'k'}:
            return True
        # Add more logic for bishop/knight only, etc.
        return False
