const canvas = document.getElementById('gameCanvas');
const ctx = canvas.getContext('2d');
const scoreEl = document.getElementById('score');
const livesEl = document.getElementById('lives');
const overlay = document.getElementById('overlay');
const startBtn = document.getElementById('startBtn');

let score = 0;
let lives = 3;
let gameRunning = false;
let animationId;

const player = { x: 260, y: 460, width: 80, height: 14, speed: 8 };
let items = [];
let particles = [];
let keys = {};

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
    const isGood = Math.random() > 0.3; // 70% orbs, 30% mines
    const speedBonus = Math.min(score * 0.05, 5); // Gradually gets faster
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
    ctx.fillStyle = 'rgba(10, 10, 26, 0.3)';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Draw player paddle
    ctx.fillStyle = '#00f3ff';
    ctx.shadowBlur = 15;

    // Spawn new items randomly
    if (Math.random() < 0.04) spawnItem();

    // Update & draw items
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

        // Collision with player paddle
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

        // Remove if off-screen
        if (item.y > canvas.height + 20) {
            items.splice(i, 1);
        }
    }

    // Update & draw particles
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
    overlay.classList.remove('hidden');
    overlay.querySelector('h1').textContent = `GAME OVER | SCORE: ${score}`;
    startBtn.textContent = 'PLAY AGAIN';
}

startBtn.addEventListener('click', startGame);    ctx.shadowColor = '#00f3ff';
    ctx.fillRect(player.x, player.y, player.width, player.height);
    ctx.shadowBlur = 0;
    clampPlayer();

    // Clear canvas with slight trail effect

