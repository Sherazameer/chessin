import uuid
from django.db import models
from django.contrib.auth.models import User
from django.db.models import Q
from .base import BaseModel


class GameQuerySet(models.QuerySet):
    """Reusable query methods — sirf queries, koi business logic nahi."""

    def waiting(self):
        return self.filter(status='waiting', black_player__isnull=True)

    def active(self):
        return self.filter(status='active')

    def for_user(self, user):
        return self.filter(Q(white_player=user) | Q(black_player=user))


class GameManager(models.Manager.from_queryset(GameQuerySet)):
    """Manager — sirf query helpers. Logic service mein jayegi."""
    pass


class Game(BaseModel):
    """
    Pure data model — sirf schema aur simple field helpers.

    Business logic (matchmaking, cache init, GameState creation)
    → GameLobbyService / GameStateService mein hai.
    """

    STATUS_WAITING = 'waiting'
    STATUS_ACTIVE = 'active'
    STATUS_COMPLETED = 'completed'

    STATUS_CHOICES = [
        (STATUS_WAITING, 'Waiting for opponent'),
        (STATUS_ACTIVE, 'Active'),
        (STATUS_COMPLETED, 'Completed'),
    ]

    game_id = models.CharField(max_length=36, unique=True)
    white_player = models.ForeignKey(
        User, related_name='white_games', on_delete=models.CASCADE)
    black_player = models.ForeignKey(
        User, related_name='black_games', on_delete=models.CASCADE,
        null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default=STATUS_WAITING)
    time_control = models.CharField(max_length=10, default='5+0')
    completed_at = models.DateTimeField(null=True, blank=True)
    winner = models.ForeignKey(
        User, related_name='won_games', on_delete=models.CASCADE,
        null=True, blank=True)

    objects = GameManager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Game {self.game_id} ({self.white_player} vs {self.black_player})"

    # ---- Simple field helpers (koi side-effect nahi) ----
    @staticmethod
    def generate_game_id():
        return str(uuid.uuid4())

    def has_opponent(self):
        return self.black_player is not None

    def is_waiting(self):
        return self.status == self.STATUS_WAITING

    def is_active(self):
        return self.status == self.STATUS_ACTIVE

    def is_completed(self):
        return self.status == self.STATUS_COMPLETED

    def get_opponent(self, current_user):
        if current_user == self.white_player:
            return self.black_player
        if current_user == self.black_player:
            return self.white_player
        return None

    def get_player_color(self, user):
        if user == self.white_player:
            return 'white'
        if user == self.black_player:
            return 'black'
        return None

    def assign_black_player(self, user):
        """
        Field setter — sirf DB fields update karta hai.
        Cache/GameState init GameLobbyService karega.
        """
        if self.black_player is not None:
            return False
        if user == self.white_player:
            return False
        self.black_player = user
        self.status = self.STATUS_ACTIVE
        self.save(update_fields=['black_player', 'status', 'updated_at'])
        return True