# chessin/src/models/active_user.py
from django.db import models
from django.contrib.auth.models import User
from .base import BaseModel


class ActiveUserQuerySet(models.QuerySet):
    def online(self):
        return self.select_related('user')

    def exclude_user(self, user):
        return self.exclude(user=user)


class ActiveUserManager(models.Manager.from_queryset(ActiveUserQuerySet)):
    def get_user_by_channel(self, channel_name):
        return self.filter(channel_name=channel_name).first()

    def mark_active(self, user, channel_name=None):
        """Get or create ActiveUser — side-effect-safe."""
        obj, created = self.get_or_create(
            user=user,
            defaults={'channel_name': channel_name or ''},
        )
        if not created and channel_name and obj.channel_name != channel_name:
            obj.channel_name = channel_name
            obj.save(update_fields=['channel_name', 'updated_at'])
        return obj

    def mark_inactive(self, user):
        self.filter(user=user).delete()


class ActiveUser(BaseModel):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='active_user')
    channel_name = models.CharField(max_length=255, blank=True)
    last_seen = models.DateTimeField(auto_now=True)

    objects = ActiveUserManager()

    class Meta:
        ordering = ['-last_seen']

    def __str__(self):
        return f"{self.user.username} (last seen: {self.last_seen})"