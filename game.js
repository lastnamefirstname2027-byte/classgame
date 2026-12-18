const canvas = document.getElementById('gameCanvas');
const ctx = canvas.getContext('2d');
const scoreEl = document.getElementById('score');
const livesEl = document.getElementById('lives');
const activePlayerEl = document.getElementById('active-player');
const playerNameInput = document.getElementById('playerName');
const scoreListEl = document.getElementById('score-list');
const overlay = document.getElementById('overlay');
const startBtn = document.getElementById('startBtn');

let score = 0;
let lives = 3;
let playerName = 'GUEST';
let gameRunning = false;
let animationId;

const player = { x: 255, y: 455, width: 90, height: 16, speed: 8 };
let items = [];
let particles = [];
let keys = {};

// Load leaderboard from localStorage
let highScores = JSON.parse(localStorage.getItem('neonCatcherScores')) || [];

function renderScoreboard() {
    scoreListEl.innerHTML = '';
    if (highScores.length === 0) {
        scoreListEl.innerHTML = '<li style="color:#666; justify-content:center; border:none;">No scores yet</li>';
        return;
    }
    highScores.forEach((entry, index) => {
        const li = document.createElement('li');
        li.innerHTML = `<span class="rank-name">${index + 1}. ${entry.name}</span><span class="pts">${entry.score}</span>`;
        scoreListEl.appendChild(li);
    });
}

function saveScore(name, finalScore) {
    if (finalScore <= 0) return;
    highScores.push({ name, score: finalScore });
    highScores.sort((a, b) => b.score - a.score);
    highScores = highScores.slice(0, 10); // Keep top 10
    localStorage.setItem('neonCatcherScores', JSON.stringify(highScores));
    renderScoreboard();
}

// Controls
window.addEventListener('keydown', e => keys[e.key] = true);
window.addEventListener('keyup', e => keys[e.key] = false);
canvas.addEventListener('mousemove', e => {
    const rect = canvas.getBoundingClientRect();
    player.x = e.clientX - rect.left - player.width / 2;
    clampPlayer();
});

function clampPlayer() {
    if (player.x < 0) player.x = 0;
    if (player.x + player.width > canvas.width) player.x = canvas.width - player.width;
}

function drawPlayer() {
    ctx.save();
    // Outer neon glow
    ctx.shadowBlur = 18;
    ctx.shadowColor = '#00f3ff';
    ctx.fillStyle = '#00f3ff';
    ctx.fillRect(player.x, player.y, player.width, player.height);

    // Bright white inner core for high visibility
    ctx.shadowBlur = 0;
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(player.x + 6, player.y + 4, player.width - 12, player.height - 8);

    // Small top pointer arrow so player center is unmistakable
    const centerX = player.x + player.width / 2;
    ctx.beginPath();
    ctx.moveTo(centerX, player.y - 8);
    ctx.lineTo(centerX - 6, player.y - 1);
    ctx.lineTo(centerX + 6, player.y - 1);
    ctx.closePath();
    ctx.fillStyle = '#00f3ff';
    ctx.fill();
    ctx.restore();
}

function createParticles(x, y, color) {
    for (let i = 0; i < 12; i++) {
        particles.push({
            x, y,
            vx: (Math.random() - 0.5) * 6,
            vy: (Math.random() - 0.5) * 6,
            alpha: 1,
            color
        });
    }
}

function spawnItem() {
    const isGood = Math.random() > 0.3;
    const speedBonus = Math.min(score * 0.05, 5);
    items.push({
        x: Math.random() * (canvas.width - 20) + 10,
        y: -15,
        radius: isGood ? 8 : 11,
        speed: (Math.random() * 2 + 2.5) + speedBonus,
        type: isGood ? 'orb' : 'mine',
        color: isGood ? '#00f3ff' : '#ff007f'
    });
}

function update() {
    if (!gameRunning) return;

    if (keys['ArrowLeft'] || keys['a']) player.x -= player.speed;
    if (keys['ArrowRight'] || keys['d']) player.x += player.speed;
    clampPlayer();

    // Clear canvas with trail effect
    ctx.fillStyle = 'rgba(10, 10, 26, 0.35)';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Draw highly visible player paddle
    drawPlayer();

    if (Math.random() < 0.04) spawnItem();

    for (let i = items.length - 1; i >= 0; i--) {
        const item = items[i];
        item.y += item.speed;

        ctx.beginPath();
        ctx.arc(item.x, item.y, item.radius, 0, Math.PI * 2);
        ctx.fillStyle = item.color;
        ctx.shadowBlur = 12;
        ctx.shadowColor = item.color;
        ctx.fill();
        ctx.shadowBlur = 0;

        if (
            item.y + item.radius >= player.y &&
            item.y - item.radius <= player.y + player.height &&
            item.x >= player.x &&
            item.x <= player.x + player.width
        ) {
            createParticles(item.x, item.y, item.color);
            if (item.type === 'orb') {
                score += 10;
                scoreEl.textContent = score;
            } else {
                lives--;
                livesEl.textContent = lives;
                if (lives <= 0) endGame();
            }
            items.splice(i, 1);
            continue;
        }

        if (item.y > canvas.height + 20) {
            items.splice(i, 1);
        }
    }

    for (let i = particles.length - 1; i >= 0; i--) {
        const p = particles[i];
        p.x += p.vx;
        p.y += p.vy;
        p.alpha -= 0.03;
        if (p.alpha <= 0) {
            particles.splice(i, 1);
            continue;
        }
        ctx.globalAlpha = p.alpha;
        ctx.fillStyle = p.color;
        ctx.fillRect(p.x, p.y, 4, 4);
        ctx.globalAlpha = 1;
    }

    animationId = requestAnimationFrame(update);
}

function startGame() {
    const enteredName = playerNameInput.value.trim();
    playerName = enteredName ? enteredName.toUpperCase() : 'GUEST';
    activePlayerEl.textContent = playerName;

    score = 0;
    lives = 3;
    items = [];
    particles = [];
    scoreEl.textContent = score;
    livesEl.textContent = lives;
    overlay.classList.add('hidden');
    gameRunning = true;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    update();
}

function endGame() {
    gameRunning = false;
    cancelAnimationFrame(animationId);
    saveScore(playerName, score);
    overlay.classList.remove('hidden');
    overlay.querySelector('h1').textContent = `GAME OVER | SCORE: ${score}`;
    startBtn.textContent = 'PLAY AGAIN';
}

startBtn.addEventListener('click', startGame);

// Render initial leaderboard on load
renderScoreboard();