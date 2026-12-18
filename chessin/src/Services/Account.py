# Account.py
from rest_framework import status
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.apps import apps
import logging

# logger = logging.getLogger(__name__)
# User = get_user_model()

class Account:
    def __init__(self, request=None):
        self.User = get_user_model()   # ✅ andar call karo
        self.request = request

    def actor_tag(self):
        """Returns the actor tag and a human-readable access message."""
        if not self.request or not self.request.user.is_authenticated:
            return 'anonymous', 'Anonymous request'
        if self.request.user.is_staff:
            return 'is_admin', f'API accessed by is_admin ({self.request.user.username})'
        return 'user', f'API accessed by user ({self.request.user.username})'

    def get_account_model(self):
        """Safely get the Account model"""
        try:
            return apps.get_model('chessin', 'Account')
        except LookupError:
            from chessin.models.db_account import Account
            return Account

    def validate_account_fields(self, data, required_fields):
        for field in required_fields:
            if field not in data or not data[field]:
                return Response({'error': f'Missing required field: {field}'}, status=status.HTTP_400_BAD_REQUEST)
        return None

    def verify_user_permission(self, user_id=None, action='read', target_is_self=None):
        """Central permission gate for account actions."""
        if not self.request or not self.request.user.is_authenticated:
            return Response(
                {'error': 'Authentication required'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        actor = self.request.user
        is_admin = actor.is_staff

        # Account creation is always for the authenticated actor.
        if action == 'create':
            return None

        # List/self lookups are scoped by the view; admins may see all there.
        if user_id is None:
            return None

        is_self = actor.id == user_id

        if action == 'read':
            if is_self or is_admin:
                return None
            return Response(
                {'error': 'Permission denied - you can only access your own account'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if action == 'update':
            if is_self or is_admin:
                return None
            return Response(
                {'error': 'Permission denied - you can only update your own account'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if action == 'delete':
            if is_self and not is_admin:
                return None
            if is_admin and not is_self:
                return None
            if is_admin and is_self:
                return Response(
                    {'error': 'Admin cannot delete their own account via API'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response({'error': 'Unknown action'}, status=status.HTTP_400_BAD_REQUEST)

    def check_account_exists(self, user):
        try:
            Account = self.get_account_model()
            return Account.objects.filter(user=user).exists()
        except Exception:
            return False

    def create_account_object(self, data, user):
        Account = self.get_account_model()
        return Account.objects.create(
            user=user,
            phone=data.get('phone', ''),
            address=data.get('address', ''),
            post=data.get('post', '')
        )

    def get_account_data(self, account):
        return {
            'id': account.id,
            'user_id': account.user.id,
            'username': account.user.username,
            'phone': account.phone,
            'address': account.address,
            'post': account.post,
            'date_joined': account.user.date_joined,  # ✅ user se
            'account_created': account.date_joined,
        }

    def get_account_by_user(self, user):
        try:
            Account = self.get_account_model()
            return Account.objects.get(user=user)
        except Exception:
            return None