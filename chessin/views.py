from django.shortcuts import render, redirect, get_object_or_404  # Add get_object_or_404
from .src.managers.game_state import GameState
from .src.managers.exceptions import InvalidMoveError
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.contrib.auth.models import User  
from django.http import JsonResponse
from django.core.cache import cache
from django.contrib import messages
from django.utils import timezone
from django.urls import reverse
from .models import ActiveUser
from .models import Game
import threading
import logging
import uuid
import json
import time

# logger = logging.getLogger(__name__)
undo_redo_lock = threading.Lock()

# ==============================================
# SIGNUP HANDLER
# ==============================================
def SignupPage(request):
    if request.method == 'POST':
        uname, email = request.POST.get('username'), request.POST.get('email')
        pass1, pass2 = request.POST.get('password1'), request.POST.get('password2')

        if not all([uname, email, pass1, pass2]):
            messages.error(request, "All fields are required!")
            return redirect('signup')
        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, "Invalid email format!")
            return redirect('signup')
        if len(pass1) < 8:
            messages.error(request, "Password must be at least 8 characters!")
            return redirect('signup')
        if pass1 != pass2:
            messages.error(request, "Passwords do not match!")
            return redirect('signup')
        if User.objects.filter(username__iexact=uname).exists():
            messages.error(request, "Username already exists!")
            return redirect('signup')
        user = User.objects.create_user(username=uname, email=email, password=pass1)
        login(request, user)  # Automatically log in after registration
        messages.success(request, "Account created successfully! You are now logged in.")
        return redirect('home')
    return render(request, 'signup.html')


# ==============================================
# LOGIN HANDLER
# ==============================================
def LoginPage(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            ActiveUser.objects.get_or_create(user=user)
            # Always redirect to time selection page after login
            return redirect('select-time')
        messages.error(request, "Invalid username or password!")
        return redirect('login')
    return render(request, 'login.html')
# ==============================================
# LOGOUT HANDLER
# ==============================================
def LogoutPage(request):
    if request.user.is_authenticated:
        ActiveUser.objects.filter(user=request.user).delete()
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect('login')  # Redirect to login page after logout



# ==============================================
# TIME SELECTION HANDLER (Updated)
# ==============================================
@login_required
def select_time_view(request):
    # logger.debug(f"select_time_view called. Method: {request.method}, User: {request.user}")
    
    if request.method == 'POST':
        time_control = request.POST.get('time_control', '5+0')
        
        valid_time_controls = ['10+0', '10+5', '15+10', '3+2', '5+0', '1+1', '2+1']
        
        if time_control not in valid_time_controls:
            messages.error(request, "Invalid time control selected")
            return redirect('select-time')
        
        # Store time control in session
        request.session['selected_time_control'] = time_control
        
        # Redirect to game lobby instead of creating game immediately
        # logger.debug(f"Time control {time_control} selected, redirecting to game lobby")
        return redirect('game-lobby')
    
    # GET request handling
    if 'selected_time_control' in request.session:
        del request.session['selected_time_control']
    
    return render(request, 'select_time.html')


# ==============================================
# JOIN GAME HANDLER (POST METHOD)
# ==============================================
@login_required
def join_game_view(request, game_id):
    game = get_object_or_404(Game, game_id=game_id)
    if game.join_game(request.user):
        request.session['game_id'] = game.game_id
        # Ensure game state is properly initialized for both players
        game_state = get_game_state(game.game_id)
        save_game_state(game.game_id, game_state)
        messages.success(request, f"Successfully joined game against {game.white_player.username}")
        return redirect('game_with_id', game_id=game.game_id)
    messages.error(request, "Failed to join the game. It may already have an opponent.")
    return redirect('game-lobby')


# ==============================================
# GAME LOBBY VIEW HANDLER (Updated)
# ==============================================
@login_required
def game_lobby_view(request):
    # Enhanced game lobby view
    available_games = Game.objects.filter(
        status='waiting', 
        black_player__isnull=True
    ).exclude(white_player=request.user)
    # Use manager method to fetch user's games
    my_games = Game.objects.for_user(request.user)
    waiting_game = my_games.filter(status='waiting', black_player__isnull=True).first()
    active_users = ActiveUser.objects.exclude(user=request.user).select_related('user')

    # Check if there are potential opponents
    potential_opponents = User.objects.exclude(id=request.user.id).exists()

    context = {
        'available_games': available_games,
        'my_games': my_games,
        'waiting_game': waiting_game,
        'active_users': active_users,
        'potential_opponents': potential_opponents,
        'total_players_online': ActiveUser.objects.count(),
    }
    return render(request, 'game_lobby.html', context)

# ==============================================
# GAME LOBBY API ENDPOINT (for AJAX polling)
# ==============================================
@login_required
def game_lobby_api(request):
    """Return available games and user's games as JSON for polling."""
    available_games = Game.objects.filter(
        status='waiting', 
        black_player__isnull=True
    ).exclude(white_player=request.user)
    # Use manager method to fetch user's games
    my_games = Game.objects.for_user(request.user)
    waiting_game = my_games.filter(status='waiting', black_player__isnull=True).first()

    # Serialize games (minimal info for lobby)
    available_games_data = [
        {
            'game_id': g.game_id,
            'white_player': g.white_player.username,
            'time_control': g.time_control
        } for g in available_games
    ]
    my_games_data = [
        {
            'game_id': g.game_id,
            'white_player': g.white_player.username,
            'black_player': g.black_player.username if g.black_player else None,
            'status': g.status,
            'time_control': g.time_control
        } for g in my_games
    ]
    return JsonResponse({
        'available_games': available_games_data,
        'my_games': my_games_data,
        'waiting_game': waiting_game.game_id if waiting_game else None
    })

# ==============================================
# START GAME HANDLER (NEW)
# ==============================================
@login_required
def start_game_view(request):
    """Start a game after finding opponent in lobby"""
    # logger.debug(f"start_game_view called. Method: {request.method}, User: {request.user}")
    if request.method == 'POST':
        # Check if user has selected a time control
        if 'selected_time_control' not in request.session:
            messages.error(request, "Please select a time control first")
            return redirect('select-time')

        time_control = request.session['selected_time_control']

        # FIRST: Check if user already has a waiting game
        user_waiting_game = Game.objects.filter(
            white_player=request.user,
            status='waiting',
            black_player__isnull=True
        ).first()
        if user_waiting_game:
            # User already has a waiting game, redirect to it
            request.session['game_id'] = user_waiting_game.game_id
            return redirect('game_with_id', game_id=user_waiting_game.game_id)

        # SECOND: Try to find ANY available game (remove time control restriction for testing)
        available_game = Game.objects.filter(
            status='waiting',
            black_player__isnull=True
        ).exclude(white_player=request.user).first()

        if available_game:
            # Join existing game as black player
            if available_game.join_game(request.user):
                request.session['game_id'] = available_game.game_id
                # logger.debug(f"Joined existing game: {available_game.game_id}")
                # Initialize game state for both players
                game_state = GameState(time_control=available_game.time_control, game_id=available_game.game_id)
                save_game_state(available_game.game_id, game_state)
                messages.success(request, f"Joined game against {available_game.white_player.username}")
                return redirect('game_with_id', game_id=available_game.game_id)
            else:
                messages.error(request, "Failed to join the game. Please try again.")
                return redirect('game-lobby')
        else:
            # Create a new game and wait for opponent
            game_id = str(uuid.uuid4())
            try:
                game = Game.objects.create(
                    game_id=game_id,
                    white_player=request.user,
                    status='waiting',
                    time_control=time_control
                )
                # logger.debug(f"New waiting game created: {game_id}")
                request.session['game_id'] = game_id
                # Initialize game state
                game_state = GameState(time_control=time_control, game_id=game_id)
                save_game_state(game_id, game_state)
                messages.info(request, "Game created! Waiting for an opponent to join...")
                return redirect('game_with_id', game_id=game_id)
            except Exception as e:
                # logger.error(f"Failed to create game: {str(e)}")
                messages.error(request, "Failed to create game. Please try again.")
                return redirect('game-lobby')
    return redirect('game-lobby')

# ==============================================
# CHESS GAME VIEW HANDLER
# ==============================================
@login_required
@csrf_exempt

def chess_game_view(request, game_id=None):
    """Handle chess game requests with proper multiplayer support."""
    try:
        if not game_id:
            return JsonResponse({'error': 'Game ID required'}, status=400)

        game = get_object_or_404(Game, game_id=game_id)

        # Verify user is part of this game
        if request.user not in [game.white_player, game.black_player]:
            return JsonResponse({'error': 'Not authorized'}, status=403)

        # Always get and save game state for this game
        game_instance = get_game_state(game_id)
        save_game_state(game_id, game_instance)

        if request.method == 'GET':
            return _handle_get_request(request, game_instance, game)
        elif request.method == 'POST':
            result = _handle_post_request(request, game_instance, game)
            save_game_state(game_id, game_instance)
            return result
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    except Exception as e:
        # logger.error(f"[CHESS_GAME_VIEW] Error: {str(e)}", exc_info=True)
        return JsonResponse({'error': 'Internal server error'}, status=500)

# ==============================================
# POST METHOD HANDLER
# ==============================================
def _handle_post_request(request, game_instance, game):
    """Handle POST requests with move data."""
    # logger.debug(f"[POST_HANDLER] Entry - User: {request.user}")
    try:
        # Verify it's the current player's turn
        player_color = 'white' if request.user == game.white_player else 'black'
        if player_color != game_instance.board.current_player:
            return JsonResponse({
                'success': False, 
                'error': 'Not your turn'
            }, status=400)
        data = json.loads(request.body)
        # logger.debug(f"[POST_HANDLER] Raw request data: {data}")
        move = data.get('move')
        if not move:
            # logger.warning("[POST_HANDLER] No move data provided")
            raise ValueError('Move data required')
        required_keys = ['startX', 'startY', 'endX', 'endY']
        if not all(k in move for k in required_keys):
            raise ValueError('Invalid move data')
        # Validate coordinates are integers
        try:
            start_x = int(move['startX'])
            start_y = int(move['startY'])
            end_x = int(move['endX'])
            end_y = int(move['endY'])
        except ValueError as e:
            raise ValueError('Coordinates must be integers')
        promotion = move.get('promotion')
        board_state = game_instance.process_move(
            start_x=start_x,
            start_y=start_y,
            end_x=end_x, 
            end_y=end_y,
            promotion=promotion
        )
        return JsonResponse({'success': True, 'board_state': board_state})
    except InvalidMoveError as e:
        # logger.warning(f"[POST_HANDLER] Invalid move error: {str(e)}")
        return JsonResponse({'success': False, 'error': str(e)}, status=400)
    except Exception as e:
        # logger.error(f"[POST_HANDLER] Unexpected error: {str(e)}", exc_info=True)
        return JsonResponse({'success': False, 'error': 'Internal server error'}, status=500)

# ==============================================
# GET METHOD HANDLER
# ==============================================
def _handle_get_request(request, game_instance, game):
    """Handle GET requests for possible moves or initial board."""
    # logger.debug(f"[GET_HANDLER] Entry - User: {request.user}")
    x, y = request.GET.get('x'), request.GET.get('y')
    
    # Handle possible moves request
    if x and y:
        try:
            x, y = int(x), int(y)
            moves = game_instance.possible_moves(x, y)
            return JsonResponse({'possible_moves': moves})
        except ValueError as e:
            return JsonResponse({'error': 'Invalid coordinates'}, status=400)
        except Exception as e:
            return JsonResponse({'error': 'Failed to get possible moves'}, status=500)
    else:
        # For AJAX requests without coordinates, return error
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'error': 'Missing coordinates'}, status=400)
        
        # Only return HTML for full page loads
        try:
            board_state = game_instance.board_manager()
            # logger.debug(f"[GET_HANDLER] Board state retrieved. Current player: {board_state.get('current_player', 'Unknown')}")
            
            # Determine opponent information
            if request.user == game.white_player:
                opponent = game.black_player.username if game.black_player else "Waiting for opponent"
                player_color = 'white'
            else:
                opponent = game.white_player.username
                player_color = 'black'
            
            context = {
                'initial_board': json.dumps(board_state),
                'game_id': game.game_id,
                'user_id': request.user.id,
                'user': request.user,
                'username': request.user.username,
                'game': game,  # Pass the game object
                'opponent': opponent,
                'player_color': player_color,
                'is_white_player': request.user == game.white_player,
                'is_black_player': request.user == game.black_player
            }
            return render(request, 'index.html', context)
        except Exception as e:
            # logger.error(f"[GET_HANDLER] Error rendering game page: {str(e)}")
            messages.error(request, "Failed to load game. Please try again.")
            return redirect('select-time')

# ==============================================
# GAME STATE MANAGEMENT FUNCTIONS
# ==============================================
def get_game_state(game_id):
    """Get or create game state for specific game"""
    cache_key = f"chess_game_{game_id}"
    cached_data = cache.get(cache_key)
    
    if cached_data and isinstance(cached_data, dict):  # Add type check
        # Reconstruct GameState from cached data
        game_state = GameState(time_control=cached_data.get('time_control', '5+0'), game_id=game_id)
        # Restore board state
        game_state.board.initialize_board = cached_data.get('board_state', game_state.board.initialize_board)
        game_state.board.current_player = cached_data.get('current_player', 'white')
        game_state.board.castling_rights = cached_data.get('castling_rights', game_state.board.castling_rights)
        game_state.board.en_passant_target = cached_data.get('en_passant_target')
        game_state.board.moved_pieces = cached_data.get('moved_pieces', {})
        # Restore time state
        game_state.time_state_manager.time_remaining = cached_data.get('time_remaining', game_state.time_state_manager.time_remaining.copy())
        game_state.time_state_manager.active_color = cached_data.get('time_active_color', 'white')
        game_state.time_state_manager.last_move_time = time.time()
        # Restore other state
        game_state.draw_offer = cached_data.get('draw_offer')
        game_state.cache_storage._move_history = cached_data.get('move_history', [])
        game_state.cache_storage._redo_stack = cached_data.get('redo_stack', [])
        game_state.cache_storage._halfmove_clock = cached_data.get('halfmove_clock', 0)
        return game_state
    else:
        # Create new game state
        game = get_object_or_404(Game, game_id=game_id)
        game_state = GameState(time_control=game.time_control, game_id=game_id)
        save_game_state(game_id, game_state)
        return game_state

# ==============================================
# SAVE GAME STATE FUNCTION
# ==============================================
def save_game_state(game_id, game_state):
    """Save game state to cache as serializable data"""
    cache_key = f"chess_game_{game_id}"
    # Extract only serializable data
    cache_data = {
        'time_control': game_state.time_state_manager.time_control,
        'board_state': game_state.board.initialize_board,
        'current_player': game_state.board.current_player,
        'castling_rights': game_state.board.castling_rights,
        'en_passant_target': game_state.board.en_passant_target,
        'moved_pieces': getattr(game_state.board, 'moved_pieces', {}),
        'time_remaining': game_state.time_state_manager.time_remaining.copy(),
        'time_active_color': game_state.time_state_manager.active_color,
        'draw_offer': game_state.draw_offer,
        'move_history': game_state.cache_storage.get_move_history(),
        'redo_stack': getattr(game_state.cache_storage, '_redo_stack', []),
        'halfmove_clock': game_state.cache_storage.get_halfmove_clock(),
    }
    cache.set(cache_key, cache_data, timeout=3600)


# Add to views.py
from django.http import JsonResponse

@login_required
def game_status_api(request):
    """Lightweight API endpoint to check game status"""
    try:
        # Use manager method to fetch user's games
        user_games = Game.objects.for_user(request.user)
        waiting_game = user_games.filter(status='waiting', black_player__isnull=True).first()
        active_game = user_games.filter(status='active').first()
        
        response_data = {
            'has_waiting_game': bool(waiting_game),
            'has_active_game': bool(active_game),
            'game_joined': False
        }
        
        if active_game:
            response_data['game_url'] = reverse('game_with_id', args=[active_game.game_id])
        
        # Check if a waiting game just got an opponent
        if waiting_game and waiting_game.black_player:
            response_data['game_joined'] = True
            response_data['game_url'] = reverse('game_with_id', args=[waiting_game.game_id])
        
        return JsonResponse(response_data)
        
    except Exception as e:
        # logger.error(f"Game status API error: {str(e)}")
        return JsonResponse({'error': 'Internal server error'}, status=500)
    

@login_required
def find_opponent_api(request):
    """API to find and match with opponents"""
    try:
        time_control = request.session.get('selected_time_control', '5+0')
        # Find available games with same time control
        available_game = Game.objects.filter(
            status='waiting',
            black_player__isnull=True,
            time_control=time_control
        ).exclude(white_player=request.user).first()
        if available_game:
            # Auto-join the game
            if available_game.join_game(request.user):
                return JsonResponse({
                    'matched': True,
                    'game_id': available_game.game_id,
                    'opponent': available_game.white_player.username,
                    'message': f'Matched with {available_game.white_player.username}'
                })
        # Check if user already has a waiting game
        user_waiting_game = Game.objects.filter(
            white_player=request.user,
            status='waiting',
            black_player__isnull=True
        ).first()
        if user_waiting_game:
            return JsonResponse({
                'matched': False,
                'waiting': True,
                'game_id': user_waiting_game.game_id,
                'message': 'Waiting for opponent to join...'
            })
        # No games available, create new one
        game_id = str(uuid.uuid4())
        game = Game.objects.create(
            game_id=game_id,
            white_player=request.user,
            status='waiting',
            time_control=time_control
        )
        return JsonResponse({
            'matched': False,
            'waiting': True,
            'game_id': game_id,
            'message': 'Game created. Waiting for opponent...'
        })
    except Exception as e:
        # logger.error(f"Opponent matching error: {str(e)}")
        return JsonResponse({'error': 'Failed to find opponent'}, status=500)


@login_required
def game_status_view(request, game_id):
    """API endpoint to check game status and opponent information"""
    try:
        game = get_object_or_404(Game, game_id=game_id)
        
        # Verify user is part of this game
        if request.user not in [game.white_player, game.black_player]:
            return JsonResponse({'error': 'Not authorized'}, status=403)
        
        # Determine opponent information
        if request.user == game.white_player:
            opponent = game.black_player.username if game.black_player else None
            player_color = 'white'
        else:
            opponent = game.white_player.username
            player_color = 'black'
        
        # Get current game state
        game_state = get_game_state(game_id)
        
        return JsonResponse({
            'status': game.status,
            'white_player': game.white_player.username,
            'black_player': game.black_player.username if game.black_player else None,
            'current_player': game_state.board.current_player,
            'opponent': opponent,
            'player_color': player_color,
            'game_id': str(game_id),
            'time_control': game.time_control,
            'board_state': game_state.board_manager()
        })
    except Exception as e:
        # logger.error(f"Game status error: {str(e)}")
        return JsonResponse({'error': 'Internal server error'}, status=500)

# ==============================================
# NEW GAME HANDLER (POST METHOD)
# ==============================================
@csrf_exempt
def new_game_view(request):
    """Handle new game requests"""
    try:
        if request.method != 'POST':
            return JsonResponse({'error': 'Method not allowed'}, status=405)
            
        global game_instance
        game_instance = GameState()  # Create fresh game instance
        return JsonResponse({
            'success': True,
            'board_state': game_instance.board_manager()
        })
    except Exception as e:
        logging.error(f"New game error: {str(e)}")
        return JsonResponse({'error': 'Failed to start new game'}, status=500)



# ==============================================
# RESIGN HANDLER (POST METHOD)
# ==============================================
@csrf_exempt
def resign_view(request, game_id):
    """Handle resign requests"""
    try:
        game = get_object_or_404(Game, game_id=game_id)
        # Update game status
        game.status = 'completed'
        game.winner = request.user  # Or opponent, depending on who resigned
        game.completed_at = timezone.now()
        game.save()
        # Assume board_state is available from game logic
        board_state = {}  # Replace with actual board state
        return JsonResponse({
            'success': True,
            'board_state': board_state,
            'game_over': board_state.get('game_over', {})
        })
    except Exception as e:
        # logger.error(f"Resign error: {str(e)}", exc_info=True)
        return JsonResponse({'error': 'Failed to resign'}, status=500)


# ==============================================
# GET CURRENT USER
# ==============================================
def get_crurrent_user(request):
    if request.user.is_authenticated:
        return render(request, 'current_user.html', {'user': request.user})
    else:
        return render(request, 'current_user.html', {'user': None})
    

# ==============================================
# GET ALL ACTIVE USERS (with search capability)
# ==============================================
def get_all_active_users(request):
    query = request.GET.get('q', '')
    if query:
        active_users = ActiveUser.objects.filter(user__username__icontains=query).select_related('user')
    else:
        active_users = ActiveUser.objects.select_related('user').all()
    
    logging.debug(f"Active users count: {active_users.count()}")
    return render(request, 'active_users.html', {
        'active_users': active_users,
        'search_query': query
    })

# ==============================================
# SEARCH ACTIVE USERS (redirect to main view)
# ==============================================
def search_active_users(request):
    # This can simply redirect to the main view with the query parameter
    query = request.GET.get('q', '')
    return redirect(f"{reverse('active_users')}?q={query}")

