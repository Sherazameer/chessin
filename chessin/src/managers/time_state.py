
import time
import logging
from typing import Dict, Optional

class TimeStateManager:
    def __init__(self, time_control="5+0"):
        """
        Initialize with a time control string like "5+0" (5 minutes, no increment)
        or "3+2" (3 minutes + 2 second increment)
        """
        self.time_control = time_control
        self.parse_time_control(time_control)
        self.time_remaining = dict(self.time_limits)
        self.last_move_time = None
        self.active_color = None
        self.logger = logging.getLogger(__name__)
        self.move_count = 0
        # Remove threading timer
        self.current_timer = None

    def parse_time_control(self, time_control):
        """Parse time control string into time limits and increment"""
        base_time = 300  # Default 5 minutes
        increment = 0
        self.bonus_time = 0
        self.bonus_move_threshold = None
        try:
            if time_control == '90+30':
                base_time = 5400  # 90 minutes
                increment = 30
                self.bonus_time = 1800  # 30 minutes
                self.bonus_move_threshold = 40
            elif time_control == '120+30':
                base_time = 7200  # 120 minutes
                increment = 30
            elif '+' in time_control:
                parts = time_control.split('+')
                base_part = parts[0]
                increment = int(parts[1])
                if ':' in base_part:
                    minutes, seconds = map(int, base_part.split(':'))
                    base_time = minutes * 60 + seconds
                else:
                    base_time = int(base_part) * 60
            else:
                base_time = int(time_control) * 60
            self.time_limits = {'white': base_time, 'black': base_time}
            self.increment = increment
        except (ValueError, AttributeError):
            self.logger.warning(f"Invalid time control format: {time_control}. Using default 5+0")
            self.time_limits = {'white': 300, 'black': 300}
            self.increment = 0
            self.bonus_time = 0
            self.bonus_move_threshold = None

    def apply_increment(self, color):
        """Apply time increment after a move is made"""
        if hasattr(self, 'increment') and self.increment > 0:
            self.time_remaining[color] += self.increment
            self.logger.debug(f"Applied {self.increment}s increment to {color}. New time: {self.time_remaining[color]}")

    def apply_bonus_time(self):
        """Apply bonus time after reaching move threshold (for classical time control)"""
        if self.bonus_time and self.bonus_move_threshold and self.move_count == self.bonus_move_threshold:
            for color in ['white', 'black']:
                self.time_remaining[color] += self.bonus_time
            self.logger.debug(f"Applied bonus time after move {self.move_count}")

    def start_timer(self, color):
        """Start the timer for the given color - simplified without threading"""
        self.logger.debug(f"Starting timer for {color}")
        self.active_color = color
        self.last_move_time = time.time()

    def update_time(self):
        """Update time based on elapsed time since last move"""
        if not self.active_color or not self.last_move_time:
            return True
        now = time.time()
        elapsed = now - self.last_move_time
        remaining = max(0, self.time_remaining[self.active_color] - elapsed)
        self.time_remaining[self.active_color] = remaining
        return remaining > 0  # Return whether time remains

    def stop_timer(self):
        """Stop the current timer and update time"""
        if self.active_color and self.last_move_time:
            elapsed = time.time() - self.last_move_time
            self.logger.debug(f"Final update for {self.active_color}: elapsed={elapsed:.2f}s, remaining before={self.time_remaining[self.active_color]:.2f}s")
            self.time_remaining[self.active_color] = max(0, self.time_remaining[self.active_color] - elapsed)
            self.logger.debug(f"Time remaining for {self.active_color}: {self.time_remaining[self.active_color]:.2f}s after stop")
            self.last_move_time = None
            self.active_color = None

    def switch_player(self, new_color):
        """Switch to new player with time tracking"""
        # Final time update for current player
        if self.active_color and self.last_move_time:
            now = time.time()
            elapsed = now - self.last_move_time
            remaining = self.time_remaining[self.active_color] - elapsed
            self.time_remaining[self.active_color] = max(0, remaining)
            self.logger.debug(f"Switching from {self.active_color} after {elapsed:.3f}s")
            # If time ran out, don't switch
            if remaining <= 0:
                # Keep the expired color so GameState can report the correct
                # timeout winner; the clock itself no longer needs a start time.
                self.last_move_time = None
                return False
        # Switch to new player only if they have time
        self.active_color = new_color
        if self.time_remaining[new_color] > 0:
            self.last_move_time = time.time()
            return True
        return False

    def get_time_state(self, color=None):
        """Return consistent time state structure"""
        if color:
            time_val = self.time_remaining.get(color, self.time_limits[color])
            self.logger.debug(f"get_time_state({color}): {time_val} ({type(time_val)})")
            return {
                'time_remaining': time_val,
                'time_limit': self.time_limits[color],
                'is_active': self.active_color == color
            }
        state = {
            'white': self.get_time_state('white'),
            'black': self.get_time_state('black')
        }
        self.logger.debug(f"get_time_state(): {state}")
        return state

    def reset(self):
        """Reset all timers and state"""
        self.logger.debug("Resetting all timers and state")
        self.stop_timer()
        self.time_remaining = dict(self.time_limits)
        self.active_color = None
        self.last_move_time = None
        self.move_count = 0

    def restore_time_state(self, time_state):
        """Restore time state from history"""
        self.time_remaining['white'] = time_state['white']
        self.time_remaining['black'] = time_state['black']
        self.active_color = time_state['active_color']
        self.last_move_time = time.time()