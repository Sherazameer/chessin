// draw-handler.js - Modified imports
import { currentBoardState, renderBoard, setLoadingState, getCookie } from './index.js';

// Draw Offer Functions
export function handleDrawOffer() {
    console.log('[handleDrawOffer] called. currentBoardState:', currentBoardState);
    console.log('[handleDrawOffer] game_over state:', currentBoardState?.game_over);
    
    if (!currentBoardState || (currentBoardState.game_over && currentBoardState.game_over.game_over)) {
        console.log('[handleDrawOffer] No currentBoardState or game is over.');
        return;
    }
    
    console.log('[handleDrawOffer] Sending draw offer for player:', currentBoardState.current_player);
    
    setLoadingState(true);
    fetch('/chess-game/offer-draw/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCookie('csrftoken'),
        },
        body: JSON.stringify({
            player_color: currentBoardState.current_player
        }),
    })
    .then(response => {
        if (!response.ok) throw new Error('Network response was not ok');
        return response.json();
    })
    .then(data => {
        setLoadingState(false);
        console.log('[handleDrawOffer] Response:', data);
        if (data.success) {
            // Only show alert if we're not getting a full board state update
            if (!data.board_state) {
                alert('Draw offer sent to opponent');
            }
            const indicator = document.getElementById('draw-offer-indicator');
            if (indicator) {
                indicator.style.display = 'block';
                console.log('[handleDrawOffer] Draw offer indicator shown.');
            }
            // Update the board state with the new draw offer information
            if (data.board_state) {
                renderBoard(data.board_state);
            }
        } else {
            console.warn('[handleDrawOffer] Failed to send draw offer:', data.message);
            alert(data.message || 'Failed to send draw offer');
        }
    })
    .catch(error => {
        setLoadingState(false);
        console.error('[handleDrawOffer] Draw offer error:', error);
        alert('Error sending draw offer');
    });
}

export function handleDrawAccept() {
    console.log('[handleDrawAccept] called. currentBoardState:', currentBoardState);
    
    if (!currentBoardState || !currentBoardState.draw_offer) {
        alert('No draw offer to accept');
        return;
    }
    
    // Only allow accepting if it's the opponent's turn
    if (currentBoardState.current_player === currentBoardState.draw_offer) {
        alert("You cannot accept your own draw offer");
        return;
    }
    
    setLoadingState(true);
    fetch('/chess-game/accept-draw/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCookie('csrftoken'),
        },
        body: JSON.stringify({
            player_color: currentBoardState.current_player
        }),
    })
    .then(response => {
        if (!response.ok) throw new Error('Network response was not ok');
        return response.json();
    })
    .then(data => {
        setLoadingState(false);
        console.log('[handleDrawAccept] Response:', data);
        if (data.success) {
            const modal = document.getElementById('draw-offer-modal');
            if (modal) modal.style.display = 'none';
            const indicator = document.getElementById('draw-offer-indicator');
            if (indicator) indicator.style.display = 'none';
            console.log('[handleDrawAccept] Draw accepted, modal and indicator hidden.');
            renderBoard(data.board_state);
        } else {
            console.warn('[handleDrawAccept] Failed to accept draw:', data.message);
            alert(data.message || 'Failed to accept draw');
        }
    })
    .catch(error => {
        setLoadingState(false);
        console.error('[handleDrawAccept] Draw accept error:', error);
        alert('Error accepting draw');
    });
}

export function handleDrawDecline() {
    console.log('[handleDrawDecline] called. currentBoardState:', currentBoardState);
    fetch('/chess-game/decline-draw/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCookie('csrftoken'),
        },
    })
    .then(response => response.json())
    .then(data => {
        console.log('[handleDrawDecline] Response:', data);
        if (data.success) {
            const modal = document.getElementById('draw-offer-modal');
            if (modal) modal.style.display = 'none';
            const indicator = document.getElementById('draw-offer-indicator');
            if (indicator) indicator.style.display = 'none';
            console.log('[handleDrawDecline] Draw declined, modal and indicator hidden.');
            alert('Draw offer declined');
        } else {
            console.warn('[handleDrawDecline] Failed to decline draw:', data.message);
            alert(data.message || 'Failed to decline draw');
        }
    })
    .catch(error => {
        console.error('[handleDrawDecline] Draw decline error:', error);
        alert('Error declining draw');
    });
}
export function checkDrawOffer(boardState) {
    console.log('[checkDrawOffer] called. boardState:', boardState);
    const modal = document.getElementById('draw-offer-modal');
    const indicator = document.getElementById('draw-offer-indicator');
    
    if (!boardState || !boardState.draw_offer) {
        if (modal) modal.style.display = 'none';
        if (indicator) indicator.style.display = 'none';
        console.log('[checkDrawOffer] No draw offer present. Modal and indicator hidden.');
        return;
    }
    
    // Show modal to the opponent (in single player, always show when draw is offered)
    if (modal) modal.style.display = 'block';
    if (indicator) indicator.style.display = 'none';
    console.log('[checkDrawOffer] Draw offer present. Modal shown.');
}