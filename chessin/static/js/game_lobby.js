
// Enhanced auto-matching function
function startAutoMatching() {
    const matchingInterval = setInterval(function() {
        if (!document.querySelector('.waiting-message')) {
            console.log('No waiting game, stopping auto-match');
            clearInterval(matchingInterval);
            return;
        }
        fetch('/api/find-opponent/', {
            method: 'POST',
            headers: {
                'X-CSRFToken': getCsrfToken(),
                'Content-Type': 'application/json',
            }
        })
        .then(response => response.json())
        .then(data => {
            if (data.matched) {
                clearInterval(matchingInterval);
                window.location.href = `/chess-game/${data.game_id}/`;
            } else if (data.waiting) {
                console.log('Still waiting for opponent...');
            }
        })
        .catch(error => {
            console.error('Auto-matching error:', error);
        });
    }, 3000); // Check every 3 seconds
    return matchingInterval;
}

function getCsrfToken() {
    const cookieValue = document.cookie
        .split('; ')
        .find(row => row.startsWith('csrftoken='))
        ?.split('=')[1];
    return cookieValue || '';
}

// Initialize auto-matching when page loads
document.addEventListener('DOMContentLoaded', function() {
    const waitingGameElement = document.querySelector('.waiting-message');
    if (waitingGameElement) {
        console.log('Starting auto-matching for waiting game');
        startAutoMatching();
    }
});