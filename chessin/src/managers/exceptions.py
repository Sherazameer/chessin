class ChessError(Exception):
    """Base chess exception"""
    pass

class InvalidMoveError(ChessError):
    """Invalid move attempt"""
    pass

class CheckError(ChessError):
    """Check-related errors"""
    pass

class BoardStateError(ChessError):
    """Invalid board state"""
    pass

class PieceError(ChessError):
    """Piece-related errors"""
    pass

class GameRuleError(ChessError):
    """Violation of chess rules"""
    pass
