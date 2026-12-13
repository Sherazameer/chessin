import { startTimeUpdate, updateTimeDisplay, stopTimeUpdate } from "./time-control.js";
import { checkDrawOffer, handleDrawOffer, handleDrawAccept, handleDrawDecline } from "./draw-handler.js";

import { getCookie, debounce,  isValidPawnMove, handlePawnPromotion } from "./utils.js";
export { currentBoardState, renderBoard,    setLoadingState, getCookie, 
    handleGameOver, whiteTimeElement, blackTimeElement };
    
export { handlePawnPromotion, debounce, isValidPawnMove } from "./utils.js";

const SQUARE_LIGHT_CLASS = 'white';
const SQUARE_DARK_CLASS = 'black';

// DOM Elements
const boardElement = document.getElementById('chess-board');
const statusElement = document.getElementById('status');
let pieceSymbols = {}; // Populated from backend
let currentBoardState = null;
let selectedPiece = null;
let possibleMoves = [];
let isUndoInProgress = false;
let isRedoInProgress = false;

// Time display elements
let whiteTimeElement = document.getElementById('white-time');
let blackTimeElement = document.getElementById('black-time');

document.addEventListener('DOMContentLoaded', () => {
    initializeGame();
    initializeChatIfPresent();
    
    const gameId = document.getElementById('game-id')?.textContent;
    if (gameId) {
        startTurnPolling(gameId);
    }
});

function initializeGame() {
    const initialBoardData = document.getElementById('initial-board-data');
    let initialBoard;
    try {
        initialBoard = JSON.parse(initialBoardData.textContent);
        if (!initialBoard || Object.keys(initialBoard).length === 0) {
            // If no board data, create a new game with default time control
            fetch('/select-time/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'X-CSRFToken': getCookie('csrftoken'),
                },
                body: 'time_control=5+0'  // Default time control
            })
            .then(response => {
                if (response.redirected) {
                    window.location.href = response.url;
                }
            });
            return;
        }
        if (!initialBoard.board || !initialBoard.piece_symbols) {
            throw new Error('Invalid board data');
        }
        pieceSymbols = initialBoard.piece_symbols;
        renderBoard(initialBoard);
        document.getElementById('undo-btn')?.addEventListener('click', debounce(handleUndo, 200));
        document.getElementById('redo-btn')?.addEventListener('click', debounce(handleRedo, 200));
        document.getElementById('new-game-btn')?.addEventListener('click', confirmNewGameWithTime);
        document.getElementById('resign-btn')?.addEventListener('click', handleResign);
        document.getElementById('draw-btn')?.addEventListener('click', handleDrawClaim);
        updateTimeDisplay(initialBoard.time_state);
        startTimeUpdate();
        document.querySelectorAll('.time-option').forEach(btn => {
            btn.addEventListener('click', applyTimeControl);
        });
        document.getElementById('offer-draw-btn')?.addEventListener('click', handleDrawOffer);
        document.getElementById('accept-draw-btn')?.addEventListener('click', handleDrawAccept);
        document.getElementById('decline-draw-btn')?.addEventListener('click', handleDrawDecline);
    } catch (error) {
        console.error('Initialization error:', error);
        // Redirect to time selection if initialization fails
        window.location.href = '/select-time/';
    }
}


function renderBoard(boardState) {
    stopTimeUpdate(); // Stop previous timer
    if (!boardState || JSON.stringify(currentBoardState) === JSON.stringify(boardState)) {
        return;
    }
    
    console.debug('Rendering board with state:', boardState);
    currentBoardState = boardState;
    boardElement.innerHTML = '';
    
    // Remove any existing game over message
    const existingMessage = document.querySelector('.game-over-message');
    if (existingMessage) {
        existingMessage.remove();
    }
    
    for (let y = 0; y < 8; y++) {
        for (let x = 0; x < 8; x++) {
            const piece = boardState.board[y][x];
            const square = createSquare(x, 7 - y, piece, boardState);
            boardElement.appendChild(square);
        }
    }
    updateTurnIndicator(boardState); // Add this line
    updateControlButtons();
    displayMoveHistory();
    updateTimeDisplay(boardState.time_state);
    startTimeUpdate();
    checkDrawOffer(boardState);
}

function createSquare(x, frontendY, piece, boardState) {
    const square = document.createElement('div');
    square.className = `square ${getSquareColor(x, frontendY)}`;
    square.dataset.x = x;
    square.dataset.y = frontendY;

    if (piece) {
        square.textContent = pieceSymbols[piece];
    }

    addSpecialStates(square, x, frontendY, piece, boardState);
    square.addEventListener('click', handleSquareClick);
    
    return square;
}

function addSpecialStates(square, x, frontendY, piece, boardState) {
    const backendY = 7 - frontendY;
    // Highlight selected piece
    if (selectedPiece && selectedPiece[0] === x && selectedPiece[1] === backendY) {
        square.classList.add('selected');
    }
    // Highlight king in check or checkmate
    if (piece) {
        const isKing = piece.toLowerCase() === 'k';
        // Determine piece color
        const pieceColor = piece === piece.toUpperCase() ? 'white' : 'black';
        const isCurrentPlayerKing = boardState.current_player === pieceColor;
        if (isKing && boardState.in_check && isCurrentPlayerKing) {
            square.classList.add('in-check');
            if (boardState.game_over && boardState.game_over.reason === 'checkmate') {
                square.classList.add('in-checkmate');
            }
        }
    }
}


function getSquareColor(x, y) {
    return (x + y) % 2 === 0 ? SQUARE_LIGHT_CLASS : SQUARE_DARK_CLASS;
}


// Game Logic
function handleMoveSelection(x, backendY) {
    const [startX, startY] = selectedPiece;
    const piece = currentBoardState.board[startY][startX];
    // Validate pawn moves
    if (piece && piece.toLowerCase() === 'p' && !isValidPawnMove(piece, startX, startY, x, backendY, currentBoardState)) {
        alert("Invalid pawn move");
        resetSelection();
        return;
    }
    // Prevent moving to same square
    if (startX === x && startY === backendY) {
        resetSelection();
        return;
    }
    const isPawn = piece && piece.toLowerCase() === 'p';
    const isPromotionMove = isPawn && (
        (piece === 'P' && backendY === 0) || (piece === 'p' && backendY === 7)
    );
    if (isPromotionMove) {
        handlePawnPromotion(startX, startY, x, backendY, (promotion) => {
            submitMove(startX, startY, x, backendY, promotion);
            resetSelection();
        });
    } else {
        submitMove(startX, startY, x, backendY, null);
        resetSelection();
    }
}

function handlePieceSelection(x, backendY, event) {
    // Check if it's the current player's turn
    const playerColor = document.querySelector('.current-player-info strong')?.textContent?.toLowerCase();
    if (currentBoardState && currentBoardState.current_player !== playerColor) {
        updateStatusDisplay(`It's ${currentBoardState.current_player}'s turn. Please wait.`, false);
        return;
    }
    const piece = currentBoardState.board[backendY][x];
    if (piece && 
        ((piece === piece.toUpperCase() && currentBoardState.current_player === 'white') ||
         (piece === piece.toLowerCase() && currentBoardState.current_player === 'black'))) {
        event.target.classList.add('selected');
        selectedPiece = [x, backendY];
        fetchPossibleMoves(x, backendY);
    }
}

function submitMove(startX, startY, endX, endY, promotion) {
    const game = getGameEndpoint();
    if (!game) return;
    const moveData = {
        startX,
        startY,
        endX,
        endY,
        game_id: game.gameId // Add game_id to all requests
    };
    if (promotion) {
        moveData.promotion = promotion;
    }
    setLoadingState(true);
    fetch(game.endpoint, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCookie('csrftoken'),
        },
        body: JSON.stringify({ move: moveData }),
    })
    .then(response => response.json())
    .then(data => {
        setLoadingState(false);
        if (data.error) {
            if (data.requires_promotion) {
                handlePawnPromotion(startX, startY, endX, endY, (promotion) => {
                    submitMove(startX, startY, endX, endY, promotion);
                });
            } else {
                updateStatusDisplay(`Error: ${data.error}`, false);
                alert(data.error);
            }
        } else {
            renderBoard(data.board_state);
            updateStatusDisplay(`Current player: ${data.board_state.current_player}`, data.board_state.in_check);
            // Update time display
            updateTimeDisplay(data.board_state.time_state);
            startTimeUpdate();
        }
    })
    .catch(error => {
        setLoadingState(false);
        console.error('Error submitting move:', error);
        updateStatusDisplay('Move processing error', false);
        alert('Error processing move');
    });
}

// Game Controls
function handleUndo() {
    if (isUndoInProgress || !currentBoardState || !(currentBoardState.can_undo || currentBoardState.canUndo)) {
        return;
    }
    isUndoInProgress = true;
    updateControlButtons();
    setLoadingState(true);
    fetch('/chess-game/undo/', {
        method: 'POST',
        headers: {
            'X-CSRFToken': getCookie('csrftoken'),
        },
    })
    .then(response => {
        setLoadingState(false);
        if (!response.ok) throw new Error('Network response was not ok');
        return response.json();
    })
    .then(data => {
        if (data.success) {
            renderBoard(data.board_state);
            resetSelection();
            updateStatusDisplay(`Undo successful. Current player: ${data.board_state.current_player}`, data.board_state.in_check);
            // Update time display
            updateTimeDisplay(data.board_state.time_state);
            startTimeUpdate();
        } else {
            alert(data.message || 'Undo failed');
            // Optionally, reload board state from backend for consistency
        }
    })
    .catch(error => {
        setLoadingState(false);
        console.error('Undo error:', error);
        alert('Failed to undo move. Please try again.');
    })
    .finally(() => {
        isUndoInProgress = false;
        updateControlButtons();
    });
}

function handleRedo() {
    if (isRedoInProgress || !currentBoardState || !(currentBoardState.can_redo || currentBoardState.canRedo)) {
        return;
    }
    isRedoInProgress = true;
    updateControlButtons();
    setLoadingState(true);
    fetch('/chess-game/redo/', {
        method: 'POST',
        headers: {
            'X-CSRFToken': getCookie('csrftoken'),
        },
    })
    .then(response => {
        setLoadingState(false);
        if (!response.ok) throw new Error('Network response was not ok');
        return response.json();
    })
    .then(data => {
        if (data.success) {
            renderBoard(data.board_state);
            resetSelection();
            updateStatusDisplay(`Redo successful. Current player: ${data.board_state.current_player}`, data.board_state.in_check);
            // Update time display
            updateTimeDisplay(data.board_state.time_state);
            startTimeUpdate();
        } else {
            alert(data.message || 'Redo failed');
            // Optionally, reload board state from backend for consistency
        }
    })
    .catch(error => {
        setLoadingState(false);
        console.error('Redo error:', error);
        alert('Failed to redo move. Please try again.');
    })
    .finally(() => {
        isRedoInProgress = false;
        updateControlButtons();
    });
}

function handleResign() {
    if (confirm('Are you sure you want to resign?')) {
        const gameId = document.getElementById('game-id')?.textContent;
        setLoadingState(true);
        fetch(`/chess-game/${gameId}/resign/`, {  // Use correct URL pattern
            method: 'POST',
            headers: {
                'X-CSRFToken': getCookie('csrftoken'),
            },
        })
        .then(response => response.json())
        .then(data => {
            setLoadingState(false);
            console.debug('Resign response:', data);
            if (data.success) {
                renderBoard(data.board_state);
                if (data.game_over) {
                    handleGameOver(data.game_over);
                }
                // Update time display
                updateTimeDisplay(data.board_state.time_state);
                startTimeUpdate();
            } else {
                alert(data.message || 'Resignation failed');
            }
        })
        .catch(error => {
            setLoadingState(false);
            console.error('Resign error:', error);
            alert('Resignation failed');
        });
    }
}

function startNewGame() {
    if (confirm('Start a new game? Current game will be lost.')) {
        console.info('Starting new game');
        setLoadingState(true);
        fetch('/chess-game/new/', {
            method: 'POST',
            headers: {
                'X-CSRFToken': getCookie('csrftoken'),
            },
        })
        .then(response => response.json())
        .then(data => {
            setLoadingState(false);
            console.debug('New game response:', data);
            if (data.success) {
                // Remove any existing game over message
                const gameOverMsg = document.querySelector('.game-over-message');
                if (gameOverMsg) {
                    document.body.removeChild(gameOverMsg);
                }
                resetSelection();
                renderBoard(data.board_state);
                // Update time display
                updateTimeDisplay(data.board_state.time_state);
                startTimeUpdate();
            } else {
                alert(data.message || 'Failed to start new game');
            }
        })
        .catch(error => {
            setLoadingState(false);
            console.error('New game error:', error);
            alert('Failed to start new game');
        });
    }
}

function handleDrawClaim() {
    if (confirm('Claim draw by threefold repetition?')) {
        fetch('/chess-game/claim-draw/', {
            method: 'POST',
            headers: {
                'X-CSRFToken': getCookie('csrftoken'),
            },
        })
        .then(response => response.json())
        .then((data) => {
            if (data.success) {
                renderBoard(data.board_state || currentBoardState);
            } else {
                alert(data.message || 'Draw claim rejected');
            }
        })
        .catch(error => {
            console.error('Draw claim error:', error);
            alert('Failed to claim draw');
        });
    }
}

function applyTimeControl(event) {
    const timeControl = event.target.dataset.timeControl;
    if (!timeControl) return;
    // Highlight selected option
    document.querySelectorAll('.time-option').forEach(btn => {
        btn.classList.remove('active');
    });
    event.target.classList.add('active');
    setLoadingState(true);
    fetch('/chess-game/set-time-control/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCookie('csrftoken'),
        },
        body: JSON.stringify({ time_control: timeControl }),
    })
    .then(response => response.json())
    .then(data => {
        setLoadingState(false);
        if (data.success) {
            renderBoard(data.board_state);
            updateTimeDisplay(data.board_state.time_state);
        } else {
            alert(data.message || 'Failed to update time control');
        }
    })
    .catch(error => {
        setLoadingState(false);
        console.error('Error setting time control:', error);
        alert('Error setting time control');
    });
}

function confirmNewGameWithTime() {
    const timeControl = document.getElementById('time-control-select').value;
    if (confirm(`Start a new ${timeControl} game? Current game will be lost.`)) {
        startNewGame();
    }
}





function setLoadingState(loading) {
    if (loading) {
        boardElement.style.cursor = 'wait';
        statusElement.textContent = 'Processing move...';
    } else {
        boardElement.style.cursor = 'default';
    }
}

function handleGameOver(gameOverState) {
    if (!gameOverState || !gameOverState.game_over) return;
    let message;
    let isCheckmate = false;
    switch(gameOverState.reason) {
        case 'checkmate':
            message = `Checkmate! ${gameOverState.winner} wins!`;
            isCheckmate = true;
            break;
        case 'stalemate':
            message = 'Game drawn by stalemate';
            break;
        case 'insufficient material':
            message = 'Game drawn by insufficient material';
            break;
        default:
            message = `Game ended: ${gameOverState.reason}`;
    }
    const gameOverDiv = document.createElement('div');
    gameOverDiv.className = 'game-over-message';
    gameOverDiv.innerHTML = `
        <p>${message}</p>
        <button id="new-game-btn">New Game</button>
    `;
    // Highlight king in checkmate if applicable
    if (isCheckmate) {
        const kingSymbol = gameOverState.winner === 'white' ? 'k' : 'K';
        document.querySelectorAll('.square').forEach(square => {
            if (square.textContent === pieceSymbols[kingSymbol]) {
                square.classList.add('in-checkmate');
            }
        });
    }
    document.body.appendChild(gameOverDiv);
    boardElement.style.pointerEvents = 'none';
    document.getElementById('new-game-btn').addEventListener('click', () => {
        startNewGame();
        boardElement.style.pointerEvents = 'auto';
    });
}

function getGameEndpoint() {
    const gameIdElement = document.getElementById('game-id');
    const gameId = gameIdElement?.textContent?.trim();
    const endpoint = gameIdElement?.dataset.gameUrl?.trim()
        || (gameId ? `/chess-game/${encodeURIComponent(gameId)}/` : null);

    if (!endpoint) {
        console.error('No game endpoint found');
        return null;
    }
    return { gameId, endpoint };
}

function fetchPossibleMoves(x, y) {
    const game = getGameEndpoint();
    if (!game) return;
    setLoadingState(true);
    fetch(`${game.endpoint}?x=${x}&y=${y}`, {
        headers: {
            'X-Requested-With': 'XMLHttpRequest',
            'X-CSRFToken': getCookie('csrftoken')
        }
    })
    .then(response => {
        setLoadingState(false);
        if (response.status === 401) {
            window.location.href = '/login/';
            return;
        }
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        return response.json();
    })
    .then(data => {
        if (!data) return;
        if (data.error) {
            console.error('Error fetching possible moves:', data.error);
            updateStatusDisplay(`Error: ${data.error}`, false);
        } else {
            possibleMoves = data.possible_moves || [];
            highlightPossibleMoves(possibleMoves, currentBoardState);
        }
    })
    .catch(error => {
        setLoadingState(false);
        console.error('Error fetching possible moves:', error);
        updateStatusDisplay('Error fetching possible moves', false);
    });
}

function handleSquareClick(event) {
    // First, check if it's the current player's turn
    const gameId = document.getElementById('game-id')?.textContent;
    const playerColor = document.querySelector('.current-player-info strong')?.textContent?.toLowerCase();
    if (currentBoardState && currentBoardState.current_player !== playerColor) {
        // Not this player's turn
        updateStatusDisplay(`It's ${currentBoardState.current_player}'s turn. Please wait.`, false);
        return;
    }

    const x = parseInt(event.target.dataset.x);
    const frontendY = parseInt(event.target.dataset.y);
    const backendY = 7 - frontendY;

    // If a piece is already selected
    if (selectedPiece) {
        // Check if the clicked square is a possible move
        const isPossibleMove = possibleMoves.some(move => 
            move[0] === x && move[1] === backendY
        );
        if (isPossibleMove) {
            handleMoveSelection(x, backendY);
        } else {
            // If clicking on another piece of the same color, select that piece instead
            const piece = currentBoardState.board[backendY][x];
            if (piece && 
                ((piece === piece.toUpperCase() && currentBoardState.current_player === 'white') ||
                 (piece === piece.toLowerCase() && currentBoardState.current_player === 'black'))) {
                resetSelection();
                handlePieceSelection(x, backendY, event);
            } else {
                resetSelection();
            }
        }
    } else {
        // If no piece is selected, try to select the clicked piece if it belongs to current player
        handlePieceSelection(x, backendY, event);
    }
}

function resetSelection() {
    selectedPiece = null;
    possibleMoves = [];
    // Remove all selection and possible move highlights
    document.querySelectorAll('.square').forEach(square => {
        square.classList.remove('selected', 'possible-move');
    });
}

function highlightPossibleMoves(moves, boardState) {
    // First remove any existing highlights
    document.querySelectorAll('.square').forEach(square => {
        square.classList.remove('possible-move');
    });
    // Highlight new possible moves
    moves.forEach(move => {
        const [x, backendY] = move;
        const frontendY = 7 - backendY;
        const square = document.querySelector(`.square[data-x="${x}"][data-y="${frontendY}"]`);
        if (square) {
            square.classList.add('possible-move');
        }
    });
}


function updateStatusDisplay(message, inCheck) {
    if (statusElement) {
        statusElement.textContent = message;
        if (inCheck) {
            statusElement.textContent += " (Check!)";
        }
    }
}

function updateControlButtons() {
    const undoBtn = document.getElementById('undo-btn');
    const redoBtn = document.getElementById('redo-btn');
    if (undoBtn && redoBtn) {
        undoBtn.disabled = isUndoInProgress || 
            !currentBoardState || 
            !(currentBoardState.can_undo ?? currentBoardState.canUndo ?? false);
        redoBtn.disabled = isRedoInProgress || 
            !currentBoardState || 
            !(currentBoardState.can_redo ?? currentBoardState.canRedo ?? false);
    }
}

function displayMoveHistory() {
    if (!currentBoardState?.move_history) return;
    const historyElement = document.getElementById('move-history');
    if (!historyElement) return;
    
    let html = '<ol>';
    let movePairs = [];
    
    // Group moves into pairs (white + black)
    for (let i = 0; i < currentBoardState.move_history.length; i += 2) {
        const whiteMove = currentBoardState.move_history[i];
        const blackMove = currentBoardState.move_history[i + 1];
        movePairs.push({ white: whiteMove, black: blackMove });
    }
    
    movePairs.forEach((pair, index) => {
        const moveNumber = index + 1;
        html += `<li><span class="move-number">${moveNumber}.</span>`;
        
        if (pair.white) {
            html += `<span class="white-move">${formatMove(pair.white)}</span>`;
        }
        
        if (pair.black) {
            html += `<span class="black-move">${formatMove(pair.black)}</span>`;
        }
        
        html += '</li>';
    });
    
    html += '</ol>';
    historyElement.innerHTML = html;
}

function formatMove(moveData) {
    if (!moveData.move) return '';
    const piece = moveData.board[moveData.move.startY][moveData.move.startX];
    const pieceSymbol = pieceSymbols[piece] || '';
    const isCapture = moveData.board[moveData.move.endY][moveData.move.endX] !== null;
    // Basic algebraic notation
    let notation = '';
    // For pawns, we don't include the piece symbol
    if (piece.toLowerCase() !== 'p') {
        notation += pieceSymbol;
    }
    // Add capture indicator
    if (isCapture) {
        if (piece.toLowerCase() === 'p') {
            // For pawn captures, include the file
            notation += String.fromCharCode(97 + moveData.move.startX);
        }
        notation += 'x';
    }
    // Add destination square
    notation += String.fromCharCode(97 + moveData.move.endX) + (8 - moveData.move.endY);
    return notation;
}

function initializeChatIfPresent() {
    const chatBox = document.getElementById('chat-box');
    const chatInput = document.getElementById('chat-input');
    const chatSendBtn = document.getElementById('chat-send-btn');
    if (!chatBox || !chatInput || !chatSendBtn) return;

    let wsScheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
    let wsPath = wsScheme + '://' + window.location.host + '/ws/lobby/';
    const chatSocket = new WebSocket(wsPath);

    chatSocket.onopen = function() {
        console.log('Chat WebSocket connection established');
    };
    chatSocket.onmessage = function(e) {
        let data;
        try {
            data = JSON.parse(e.data);
        } catch (err) {
            console.error('Invalid chat message:', e.data);
            return;
        }
        if (data.type === 'chat') {
            addChatMessage(data.username, data.message, data.timestamp);
        } else if (data.type === 'system') {
            addChatMessage('System', data.message, data.timestamp, true);
        }
    };
    chatSocket.onclose = function(e) {
        console.warn('Chat WebSocket closed:', e);
    };
    chatSocket.onerror = function(e) {
        console.error('Chat WebSocket error:', e);
    };

    chatSendBtn.addEventListener('click', sendChatMessage);
    chatInput.addEventListener('keydown', function(e) {
        if (e.key === 'Enter') sendChatMessage();
    });

    function sendChatMessage() {
        const message = chatInput.value.trim();
        if (!message) return;
        chatSocket.send(JSON.stringify({ type: 'chat', message: message }));
        chatInput.value = '';
    }

    function addChatMessage(username, message, timestamp, isSystem = false) {
        const msgDiv = document.createElement('div');
        msgDiv.className = isSystem ? 'chat-message system' : 'chat-message';
        msgDiv.innerHTML = `<span class="chat-username">${username}:</span> <span class="chat-text">${message}</span>`;
        chatBox.appendChild(msgDiv);
        chatBox.scrollTop = chatBox.scrollHeight;
    }
}


// Real-time Opponent Detection
function startOpponentDetection(gameId) {
    const statusCheckInterval = setInterval(() => {
        fetch(`/chess-game/${gameId}/status/`, {  // Use the correct URL
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': getCookie('csrftoken')
            }
        })
        .then(response => {
            if (!response.ok) {
                throw new Error('Status check failed');
            }
            return response.json();
        })
        .then(data => {
            console.log('Game status response:', data);
            
            // Update opponent name display
            const opponentElement = document.querySelector('.player.black .player-name');
            if (opponentElement && data.black_player) {
                opponentElement.textContent = data.black_player;
            }
            
            // Update current player info
            const currentPlayerInfo = document.querySelector('.current-player-info');
            if (currentPlayerInfo) {
                currentPlayerInfo.innerHTML = `
                    <p>You are playing as: <strong>${data.player_color}</strong></p>
                    <p>Opponent: <strong>${data.opponent || 'Waiting...'}</strong></p>
                `;
            }
            
            // Update game status
            const statusElement = document.getElementById('game-status');
            if (statusElement) {
                statusElement.textContent = data.status;
            }
            
            // If opponent joined, stop waiting for opponent and continue without reloading.
            if (data.black_player && data.status === 'active') {
                updateStatusDisplay(`Opponent ${data.black_player} joined! Game starting...`, false);
                clearInterval(statusCheckInterval);
            }
        })
        .catch(error => {
            console.log('Status check error:', error);
        });
    }, 3000);
    return statusCheckInterval;
}

// Call this when the game page loads for a waiting game
document.addEventListener('DOMContentLoaded', () => {
    const gameId = document.getElementById('game-id')?.textContent;
    const blackPlayerElement = document.querySelector('.player.black .player-name');
    // Start opponent detection if game is waiting for opponent
    if (gameId && blackPlayerElement && blackPlayerElement.textContent.includes('Waiting')) {
        console.log('Starting opponent detection for game:', gameId);
        startOpponentDetection(gameId);
    }
});

function startTurnPolling(gameId) {
    return setInterval(() => {
        fetch(`/chess-game/${gameId}/status/`, {
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': getCookie('csrftoken')
            }
        })
        .then(response => {
            if (!response.ok) {
                throw new Error(`Status check failed: ${response.status}`);
            }
            return response.json();
        })
        .then(data => {
            if (data.board_state && data.current_player !== currentBoardState?.current_player) {
                // Update only the board and UI elements, without a page reload.
                console.log('Turn changed detected, updating board...');
                renderBoard(data.board_state);
                updateStatusDisplay(
                    `Current player: ${data.board_state.current_player}`,
                    data.board_state.in_check
                );
            }
        })
        .catch(error => {
            console.log('Turn polling error:', error);
        });
    }, 5000);
}

function updateTurnIndicator(boardState) {
    const turnIndicator = document.getElementById('turn-indicator');
    const turnText = document.getElementById('current-turn');
    const whitePlayer = document.getElementById('white-player');
    const blackPlayer = document.getElementById('black-player');
    
    if (!turnIndicator || !turnText) return;
    
    const currentTurn = boardState.current_player;
    turnText.textContent = currentTurn.charAt(0).toUpperCase() + currentTurn.slice(1);
    
    // Update visual indicators
    if (currentTurn === 'white') {
        turnIndicator.className = 'turn-indicator white-turn';
        whitePlayer.classList.add('player-turn');
        whitePlayer.classList.remove('player-waiting');
        blackPlayer.classList.add('player-waiting');
        blackPlayer.classList.remove('player-turn');
    } else {
        turnIndicator.className = 'turn-indicator black-turn';
        blackPlayer.classList.add('player-turn');
        blackPlayer.classList.remove('player-waiting');
        whitePlayer.classList.add('player-waiting');
        whitePlayer.classList.remove('player-turn');
    }
    
    // Disable/enable board interaction based on turn
    const playerColor = document.querySelector('.current-player-info strong')?.textContent?.toLowerCase();
    if (currentTurn === playerColor) {
        boardElement.style.pointerEvents = 'auto';
        updateStatusDisplay(`Your turn! Make a move.`, boardState.in_check);
    } else {
        boardElement.style.pointerEvents = 'none';
        updateStatusDisplay(`Waiting for ${currentTurn}'s move...`, false);
    }
}