// utils.js
export function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.startsWith(name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

export function debounce(func, timeout = 300) {
    let timer;
    return (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => { func.apply(this, args); }, timeout);
    };
}

export function isValidPawnMove(piece, startX, startY, endX, endY, boardState) {
    // Implementation of pawn move validation
    return true;
}

export function handlePawnPromotion(startX, startY, endX, endY, callback) {
    const promotionDiv = document.createElement('div');
    promotionDiv.className = 'promotion-dialog';
    promotionDiv.innerHTML = `
        <h4>Promote pawn to:</h4>
        <div class="promotion-grid">
            <button data-piece="Q">♕</button>
            <button data-piece="R">♖</button>
            <button data-piece="B">♗</button>
            <button data-piece="N">♘</button>
        </div>
    `;
    document.body.appendChild(promotionDiv);
    
    promotionDiv.querySelectorAll('button').forEach(btn => {
        btn.addEventListener('click', () => {
            callback(btn.dataset.piece);
            document.body.removeChild(promotionDiv);
        });
    });
}