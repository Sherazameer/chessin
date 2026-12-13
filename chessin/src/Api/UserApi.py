from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.decorators import action
from django.contrib.auth import get_user_model
from chessin.src.Services.User import User
from chessin.src.authentication import DualAuthentication, CookieJWTAuthentication

# User = get_user_model()   ← hata diya (sahi)


class UserApiViewSet(viewsets.ViewSet):
    authentication_classes = [DualAuthentication, CookieJWTAuthentication]
    permission_classes     = [IsAuthenticated]

    @property
    def user_service(self):
        if getattr(self, '_user_service', None) is None:
            self._user_service = User(self.request)
        return self._user_service

    def get_permissions(self):
        if self.action == 'create':
            return [AllowAny()]
        return [IsAuthenticated()]

    # ========================================================================
    # Response wrapper
    # ========================================================================
    def _tagged(self, payload, status_code=status.HTTP_200_OK):
        tag, msg = self.user_service.actor_tag()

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

    def _retag(self, resp):
        if not isinstance(resp, Response):
            return resp
        return self._tagged(resp.data, resp.status_code)

    # ========================================================================
    # GET /api/auth/users/   (staff only)
    # ========================================================================
    def list(self, request):
        User = get_user_model()   # ✅ local variable

        if not request.user.is_staff:
            return self._tagged(
                {'error': 'Permission denied - staff only'},
                status.HTTP_403_FORBIDDEN,
            )

        users = User.objects.all()
        return self._tagged([self.user_service.get_user_data(u) for u in users])

    # ========================================================================
    # POST /api/auth/users/   (self-register — open)
    # ========================================================================
    def create(self, request):
        data = request.data if isinstance(request.data, dict) else {}

        err = self.user_service.validate_required_fields(
            data, ['username', 'email', 'password'])
        if err:
            return self._tagged(
                {'error': err.data.get('error', 'Validation failed')},
                err.status_code,
            )

        pwd_confirm = data.get('password_confirm')
        if pwd_confirm is not None and pwd_confirm != data['password']:
            return self._tagged(
                {'error': 'Passwords do not match'},
                status.HTTP_400_BAD_REQUEST,
            )

        dup = self.user_service.check_user_exists(data['username'], data['email'])
        if dup:
            return self._tagged({'error': dup}, status.HTTP_400_BAD_REQUEST)

        pwd_err = self.user_service.validate_password_strength(data['password'])
        if pwd_err:
            return self._tagged({'error': pwd_err}, status.HTTP_400_BAD_REQUEST)

        user = self.user_service.create_user_object(data)
        return self._tagged({
            'message': 'User created successfully',
            'user': self.user_service.get_user_data(user),
        }, status.HTTP_201_CREATED)

    # ========================================================================
    # GET /api/auth/users/{id}/
    # ========================================================================
    def retrieve(self, request, pk=None):
        User = get_user_model()   # ✅ local variable
        try:
            user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return self._tagged({'error': 'User not found'}, status.HTTP_404_NOT_FOUND)

        err = self.user_service.verify_permission(user, action='read')
        if err:
            return self._retag(err)

        return self._tagged(self.user_service.get_user_data(user))

    # ========================================================================
    # PUT /api/auth/users/{id}/
    # ========================================================================
    def update(self, request, pk=None):
        User = get_user_model()   # ✅ local variable
        try:
            user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return self._tagged({'error': 'User not found'}, status.HTTP_404_NOT_FOUND)

        err = self.user_service.verify_permission(user, action='update')
        if err:
            return self._retag(err)

        data = request.data

        # --- password (optional) ---
        new_password = data.get('password')
        if new_password:
            pwd_err = self.user_service.validate_password_strength(new_password)
            if pwd_err:
                return self._tagged({'error': pwd_err}, status.HTTP_400_BAD_REQUEST)
            user.set_password(new_password)

        # --- uniqueness check ---
        new_username = data.get('username', user.username)
        new_email = data.get('email', user.email)
        dup = self.user_service.check_user_exists(
            new_username, new_email, exclude_user_id=user.id)
        if dup:
            return self._tagged({'error': dup}, status.HTTP_400_BAD_REQUEST)

        # --- apply fields ---
        user.username = new_username
        user.email = new_email
        user.first_name = data.get('first_name', user.first_name)
        user.last_name = data.get('last_name', user.last_name)

        # --- is_active: only admin ---
        if 'is_active' in data:
            if not request.user.is_staff:
                return self._tagged(
                    {'error': 'Only admin can change is_active'},
                    status.HTTP_403_FORBIDDEN,
                )
            value = data['is_active']
            user.is_active = (
                value if isinstance(value, bool)
                else str(value).lower() in ('true', '1', 'yes')
            )

        user.save()

        return self._tagged({
            'message': 'User updated successfully',
            'user': self.user_service.get_user_data(user),
        }, status.HTTP_200_OK)

    # ========================================================================
    # PATCH /api/auth/users/{id}/
    # ========================================================================
    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    # ========================================================================
    # DELETE /api/auth/users/{id}/
    # ========================================================================
    def destroy(self, request, pk=None):
        User = get_user_model()   # ✅ local variable
        try:
            user = User.objects.get(id=pk)
        except User.DoesNotExist:
            return self._tagged({'error': 'User not found'}, status.HTTP_404_NOT_FOUND)

        err = self.user_service.verify_permission(user, action='delete')
        if err:
            return self._retag(err)

        user.delete()
        return self._tagged(
            {'message': 'User deleted successfully'},
            status.HTTP_204_NO_CONTENT,
        )

    # ========================================================================
    # GET /api/auth/users/me/
    # ========================================================================
    @action(detail=False, methods=['get'])
    def me(self, request):
        return self._tagged(self.user_service.get_user_data(request.user))