"""
URL configuration for project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.contrib.auth.decorators import login_required
from chessin import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('chessin.root')),

    # ── Django templates ──────────────────────────
    path('', views.SignupPage, name='signup'),
    path('login/', views.LoginPage, name='login'),
    path('logout/', views.LogoutPage, name='logout'),

    path('home/', login_required(views.select_time_view), name='home'),
    
    path('select-time/', login_required(views.select_time_view), name='select-time'),
    path('game-lobby/', login_required(views.game_lobby_view), name='game-lobby'),
    path('join-game/<uuid:game_id>/', login_required(views.join_game_view), name='join-game'),

    path('chess-game/<uuid:game_id>/', login_required(views.chess_game_view), name='game_with_id'),

    path('start-game/', login_required(views.start_game_view), name='start-game'),
    

    path('api/game-status/', views.game_status_api, name='game-status-api'),
    path('chess-game/<uuid:game_id>/status/', login_required(views.game_status_view), name='game_status'),
    path('api/game-lobby/', views.game_lobby_api, name='game-lobby-api'),
    path('api/find-opponent/', views.find_opponent_api, name='find-opponent-api'),

    path('chess-game/new/', views.new_game_view, name='new_game'),
    path('chess-game/<uuid:game_id>/resign/', views.resign_view, name='resign'),

    path('get-current-user/', views.get_crurrent_user, name='get_current_user'),
    path('active-users/', views.get_all_active_users, name='active_users'),
    path('active-users/search/', views.search_active_users, name='search_active_users'),  # Add this line

]