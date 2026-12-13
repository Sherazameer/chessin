# app/core/Api/AuthApi.py
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from django.contrib.auth import authenticate, login as django_login, logout as django_logout
from django.contrib.auth import get_user_model
from django.views.decorators.csrf import csrf_exempt

import logging

logger = logging.getLogger(__name__)
# User = get_user_model()

ACCESS_TOKEN_MAX_AGE  = 3600               # 1 hour  (matches SIMPLE_JWT)
REFRESH_TOKEN_MAX_AGE = 7 * 24 * 3600     # 7 days


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _set_jwt_cookies(response, refresh):
    response.set_cookie(
        key='access_token', value=str(refresh.access_token),
        httponly=True, secure=False, samesite='Lax',
        max_age=ACCESS_TOKEN_MAX_AGE, path='/',
    )
    response.set_cookie(
        key='refresh_token', value=str(refresh),
        httponly=True, secure=False, samesite='Lax',
        max_age=REFRESH_TOKEN_MAX_AGE, path='/',
    )
    return response


def _clear_auth_cookies(response):
    for name in ('access_token', 'refresh_token', 'sessionid'):
        response.delete_cookie(name, path='/')
    return response


# ----------------------------------------------------------------------
# LOGIN
# ----------------------------------------------------------------------
@csrf_exempt
@api_view(['POST'])
@authentication_classes([])          # no auth needed; CSRF exempt via DRF
@permission_classes([AllowAny])
def login(request):
    User = get_user_model()   # ✅ function ke andar (agar zaroorat ho)

    if not isinstance(request.data, dict):
        return Response(
            {'error': 'Invalid payload. Content-Type: application/json required'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    username = (request.data.get('username') or '').strip()
    password = request.data.get('password') or ''

    if not username or not password:
        return Response(
            {'error': 'Username and password required'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = authenticate(username=username, password=password)
    if user is None:
        return Response(
            {'error': 'Invalid credentials'},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        return Response(
            {'error': 'Account is disabled'},
            status=status.HTTP_403_FORBIDDEN,
        )

    # Session — django_login cycles the key (fixation protection)
    django_login(request, user)
    request.session['user_id']         = user.id
    request.session['username']        = user.username
    request.session['is_authenticated'] = True
    request.session.save()

    refresh = RefreshToken.for_user(user)
    logger.debug(
        "Login: user=%s session=%s access_len=%d",
        user.username, request.session.session_key, len(str(refresh.access_token)),
    )

    response = Response({
        'access':       str(refresh.access_token),
        'refresh':      str(refresh),
        'user_id':      user.id,
        'username':     user.username,
        'redirect_url': '/select-time/',
    })
    return _set_jwt_cookies(response, refresh)


# ----------------------------------------------------------------------
# REGISTER
# ----------------------------------------------------------------------
@csrf_exempt
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def register(request):
    User = get_user_model()   # ✅

    from chessin.src.Services.User import User

    if not isinstance(request.data, dict):
        return Response(
            {'error': 'Invalid payload. Content-Type: application/json required'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    username         = (request.data.get('username') or '').strip()
    email            = (request.data.get('email')    or '').strip()
    password         = request.data.get('password')  or ''
    password_confirm = request.data.get('password_confirm')
    first_name       = request.data.get('first_name', '')
    last_name        = request.data.get('last_name', '')

    if not username or not email or not password:
        return Response(
            {'error': 'username, email and password required'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Only require password_confirm if the client sent it
    if password_confirm is not None and password != password_confirm:
        return Response(
            {'error': 'Passwords do not match'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user_service = User(request)

    pwd_err = user_service.validate_password_strength(password)
    if pwd_err:
        return Response({'error': pwd_err}, status=status.HTTP_400_BAD_REQUEST)

    duplicate = user_service.check_user_exists(username, email)
    if duplicate:
        return Response({'error': duplicate}, status=status.HTTP_400_BAD_REQUEST)

    user = User.objects.create_user(
        username=username, email=email, password=password,
        first_name=first_name, last_name=last_name,
    )

    # Auto-login after successful registration
    django_login(request, user)
    request.session['user_id']          = user.id
    request.session['username']         = user.username
    request.session['email']            = user.email
    request.session['is_authenticated'] = True
    request.session.save()

    refresh = RefreshToken.for_user(user)
    response = Response({
        'access':       str(refresh.access_token),
        'refresh':      str(refresh),
        'user_id':      user.id,
        'username':     user.username,
        'email':        user.email,
        'redirect_url': '/select-time/',
    }, status=status.HTTP_201_CREATED)
    return _set_jwt_cookies(response, refresh)


# ----------------------------------------------------------------------
# LOGOUT
# ----------------------------------------------------------------------
@csrf_exempt
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def logout(request):
    # django_logout() only flushes if request.user.is_authenticated.
    # With authentication_classes([]), request.user is AnonymousUser,
    # so we flush manually — always safe.
    try:
        if hasattr(request, 'session'):
            request.session.flush()
    except Exception as e:
        logger.warning("Logout session flush error: %s", e)

    response = Response({'message': 'Logged out successfully'})
    return _clear_auth_cookies(response)


# ----------------------------------------------------------------------
# REFRESH
# ----------------------------------------------------------------------
@csrf_exempt
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def refresh_token(request):
    User = get_user_model()   # ✅

    data = request.data if isinstance(request.data, dict) else {}

    token = data.get('refresh') or request.COOKIES.get('refresh_token')
    if not token:
        return Response(
            {'error': 'refresh token required'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        refresh = RefreshToken(token)
    except TokenError as e:
        return Response(
            {'error': f'Invalid refresh token: {e}'},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    # Verify user still exists and is active
    user_id = refresh.payload.get('user_id')
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User no longer exists'},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        return Response(
            {'error': 'Account is disabled'},
            status=status.HTTP_403_FORBIDDEN,
        )

    new_access = str(refresh.access_token)
    response = Response({'access': new_access})
    response.set_cookie(
        'access_token', new_access,
        httponly=True, samesite='Lax', secure=False,
        max_age=ACCESS_TOKEN_MAX_AGE, path='/',
    )
    return response