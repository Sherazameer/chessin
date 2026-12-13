# chessin/db_models/db_account.py
from django.db import models
from django.conf import settings
from django.utils import timezone


class Account(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='account'
    )
    phone = models.CharField(max_length=20)
    address = models.TextField()
    post = models.CharField(max_length=100)
    date_joined = models.DateTimeField(default=timezone.now)
    
    class Meta:
        db_table = 'accounts'
        verbose_name = 'Account'
        verbose_name_plural = 'Accounts'
    
    def __str__(self):
        return f"Account for {self.user.username}"