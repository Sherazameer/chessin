# chessin/src/Services/User.py
from rest_framework import status
from rest_framework.response import Response
from django.contrib.auth import get_user_model


class User:
    def __init__(self, request=None):
        self.request = request
        self.User = get_user_model()
        self.user_fields = [
            'id', 'username', 'email', 'first_name',
            'last_name', 'is_active', 'date_joined',
        ]

    # ========================================================================
    # VALIDATION
    # ========================================================================
    def validate_required_fields(self, data, required_fields):
        for field in required_fields:
            if not data.get(field):
                return Response(
                    {'error': f'Missing required field: {field}'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return None

    def check_user_exists(self, username, email, exclude_user_id=None):
        if exclude_user_id:
            if self.User.objects.filter(username=username).exclude(id=exclude_user_id).exists():
                return 'Username already exists'
            if email and self.User.objects.filter(email=email).exclude(id=exclude_user_id).exists():
                return 'Email already exists'
        else:
            if self.User.objects.filter(username=username).exists():
                return 'Username already exists'
            if email and self.User.objects.filter(email=email).exists():
                return 'Email already exists'
        return None

    def validate_password_strength(self, password):
        if not password:
            return 'Password is required'
        if len(password) < 8:
            return 'Password must be at least 8 characters long'
        return None

    # ========================================================================
    # OBJECT CREATION / SERIALIZATION
    # ========================================================================
    def create_user_object(self, data):
        return self.User.objects.create_user(
            username=data['username'],
            email=data['email'],
            password=data['password'],
            first_name=data.get('first_name', ''),
            last_name=data.get('last_name', ''),
            is_active=data.get('is_active', True),
        )

    def get_user_data(self, user):
        return {
            'id': user.id,
            'username': user.username,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email,
            'is_active': user.is_active,
            'date_joined': user.date_joined.isoformat(),
        }

    # ========================================================================
    # LEGACY HELPER
    # ========================================================================
    def check_permission(self, request, user):
        return request.user.is_staff or request.user.id == user.id

    # ========================================================================
    # ACTOR TAG
    # ========================================================================
    def actor_tag(self):
        if not self.request or not getattr(self.request, 'user', None) \
                or not self.request.user.is_authenticated:
            return 'anonymous', 'Anonymous request'

        if self.request.user.is_staff:
            return 'is_admin', f'API accessed by is_admin ({self.request.user.username})'

        return 'user', f'API accessed by user ({self.request.user.username})'

    # ========================================================================
    # CENTRAL PERMISSION GATE
    # ========================================================================
    def verify_permission(self, target_user, action='read'):
        if not self.request or not getattr(self.request, 'user', None) \
                or not self.request.user.is_authenticated:
            return Response(
                {'error': 'Authentication required'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        actor = self.request.user
        is_admin = bool(actor.is_staff)

        if action not in ('read', 'update', 'delete', 'create'):
            return Response(
                {'error': f'Unknown action: {action}'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if action == 'create':
            return None

        if target_user is None:
            return Response(
                {'error': 'Target user is required'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        is_self = (actor.id == target_user.id)

        if action == 'read':
            if is_self or is_admin:
                return None
            return Response(
                {'error': 'Permission denied - you can only read your own profile'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if action == 'update':
            if is_self or is_admin:
                return None
            return Response(
                {'error': 'Permission denied - you can only update your own profile'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if action == 'delete':
            if is_admin and is_self:
                return Response(
                    {'error': 'Admin cannot delete their own account via API'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if is_self or is_admin:
                return None
            return Response(
                {'error': 'Permission denied - you can only delete your own account'},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(
            {'error': 'Permission denied'},
            status=status.HTTP_403_FORBIDDEN,
        )

    # ========================================================================
    # RESPONSE WRAPPER
    # ========================================================================
    def ok(self, payload, status_code=status.HTTP_200_OK):
        tag, msg = self.actor_tag()

        if isinstance(payload, dict):
            merged = {**payload}
            merged.setdefault('message', msg)
            merged.setdefault('actor', tag)
            return Response(merged, status=status_code)

        if isinstance(payload, list):
            return Response(
                {'actor': tag, 'message': msg, 'data': payload},
                status=status_code,
            )

        return Response(
            {'actor': tag, 'message': msg, 'data': payload},
            status=status_code,
        )

    # ========================================================================
    # ⭐ NEW: CHESS-CONTEXT HELPERS  (shared with ChessService)
    # ========================================================================
    def get_user_context(self):
        """
        Current user ka poora context — jise ChessApi/ChessService use karega.

        Returns:
            {
                'user_id':   <int>,
                'username':  <str>,
                'email':     <str>,
                'is_staff':  <bool>,
                'is_active': <bool>,
                'is_authenticated': <bool>,
                'session_key': <str|null>,
            }
        """
        if not self.request or not getattr(self.request, 'user', None):
            return {
                'user_id': None, 'username': None, 'email': None,
                'is_staff': False, 'is_active': False,
                'is_authenticated': False, 'session_key': None,
            }

        user = self.request.user
        session = getattr(self.request, 'session', None)

        return {
            'user_id': user.id if user.is_authenticated else None,
            'username': user.username if user.is_authenticated else None,
            'email': user.email if user.is_authenticated else None,
            'is_staff': bool(user.is_staff) if user.is_authenticated else False,
            'is_active': bool(user.is_active) if user.is_authenticated else False,
            'is_authenticated': bool(user.is_authenticated),
            'session_key': session.session_key if session else None,
        }

    def get_selected_time_control(self):
        """Session se user ka selected time control laao."""
        if not self.request or not getattr(self.request, 'session', None):
            return None
        return self.request.session.get('selected_time_control')

    def get_current_game_id(self):
        """Session se user ka current game_id laao."""
        if not self.request or not getattr(self.request, 'session', None):
            return None
        return self.request.session.get('game_id')

    def get_user_game_context(self):
        """
        User + time control + current game_id — ek hi call mein.
        Yehi ChessService use karega taake pata chale:
          - user kaun hai
          - konsa time select kiya
          - kis game_id mein hai
        """
        ctx = self.get_user_context()
        ctx['selected_time_control'] = self.get_selected_time_control()
        ctx['current_game_id'] = self.get_current_game_id()
        return ctx