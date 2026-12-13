import { currentBoardState, getCookie, handleGameOver, whiteTimeElement, blackTimeElement } from './index.js';

let timeUpdateInterval = null;
let lastUpdateTime = null;
let lastServerTimeUpdate = 0;
let lastUpdateTimestamp = 0;

export function startTimeUpdate() {
    stopTimeUpdate();
    lastUpdateTimestamp = performance.now();
    
    const update = () => {
        if (currentBoardState?.time_state) {
            if (performance.now() - lastServerTimeUpdate < 1000) {
                updateTimeDisplay(currentBoardState.time_state);
            }
        }
        timeUpdateInterval = requestAnimationFrame(update);
    };
    update();
}

export function stopTimeUpdate() {
    if (timeUpdateInterval) {
        cancelAnimationFrame(timeUpdateInterval);
        timeUpdateInterval = null;
    }
}

export function formatTime(seconds) {
    seconds = Math.max(0, Math.floor(seconds));
    const hours = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;
    
    if (hours > 0) {
        return `${hours}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
    }
    return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export function updateTimeDisplay(timeState) {
    if (!timeState || !whiteTimeElement || !blackTimeElement) return;
    
    lastServerTimeUpdate = performance.now();
    const serverWhiteTime = timeState.white?.time_remaining ?? 300;
    const serverBlackTime = timeState.black?.time_remaining ?? 300;
    
    const now = performance.now();
    const elapsed = (now - lastUpdateTimestamp) / 1000;
    lastUpdateTimestamp = now;
    
    let whiteTime = serverWhiteTime;
    let blackTime = serverBlackTime;
    
    if (timeState.white?.is_active) {
        whiteTime = Math.max(0, whiteTime - elapsed);
    } else if (timeState.black?.is_active) {
        blackTime = Math.max(0, blackTime - elapsed);
    }
    
    whiteTimeElement.textContent = formatTime(whiteTime);
    blackTimeElement.textContent = formatTime(blackTime);
    whiteTimeElement.dataset.seconds = whiteTime;
    blackTimeElement.dataset.seconds = blackTime;
    
    whiteTimeElement.className = timeState.white?.is_active ? 
        (whiteTime <= 10 ? 'active-clock critical' : 'active-clock') : '';
    blackTimeElement.className = timeState.black?.is_active ? 
        (blackTime <= 10 ? 'active-clock critical' : 'active-clock') : '';
    
    if (whiteTime <= 0) handleTimeout('white');
    if (blackTime <= 0) handleTimeout('black');
}

export function handleTimeout(color) {
    if (currentBoardState?.game_over?.reason === 'timeout') return;
    
    const winner = color === 'white' ? 'black' : 'white';
    const gameOverState = {
        game_over: true,
        reason: 'timeout',
        winner: winner
    };
    
    currentBoardState = { ...currentBoardState, game_over: gameOverState };
    handleGameOver(gameOverState);
    
    fetch('/chess-game/resign/', {
        method: 'POST',
        headers: { 'X-CSRFToken': getCookie('csrftoken') },
    }).catch(err => console.error('Timeout notification failed', err));
}

