const canvas = document.getElementById('gameCanvas');
const ctx = canvas.getContext('2d');
const scoreEl = document.getElementById('score');
const livesEl = document.getElementById('lives');
const activePlayerEl = document.getElementById('active-player');
const playerNameInput = document.getElementById('playerName');
const scoreListEl = document.getElementById('score-list');
const overlay = document.getElementById('overlay');
const overlayTitle = document.getElementById('overlayTitle');
const overlayDesc = document.getElementById('overlayDesc');
const startBtn = document.getElementById('startBtn');
const themeToggleBtn = document.getElementById('themeToggle');

const THEMES = {
    neon: {
        label: 'NEON',
        title: 'NEON CATCHER',
        desc: 'Catch <span style="color:#00f3ff;">CYAN</span> orbs. Dodge <span style="color:#ff007f;">RED</span> mines.',
        trail: 'rgba(10, 10, 26, 0.35)',
        playerGlow: '#00f3ff',
        playerFill: '#00f3ff',
        playerCore: '#ffffff',
        orbColor: '#00f3ff',
        mineColor: '#ff007f',
        titleColor: '#ff007f',
        gridColor: 'rgba(0, 243, 255, 0.06)'
    },
    sea: {
        label: 'DEEP SEA',
        title: 'DEEP SEA HUNTER',
        desc: 'Collect <span style="color:#ffd166;">GOLD</span> treasure. Dodge <span style="color:#ff595e;">SEA MINES</span>.',
        trail: 'rgba(7, 39, 59, 0.35)',
        playerGlow: '#ffd166',
        playerFill: '#c9972c',
        playerCore: '#fff3b0',
        orbColor: '#ffd166',
        mineColor: '#ff595e',
        titleColor: '#ffd166',
        gridColor: 'rgba(114, 239, 221, 0.08)'
    }
};

function readStorage(key) {
    try {
        return localStorage.getItem(key);
    } catch (_) {
        return null;
    }
}

function writeStorage(key, value) {
    try {
        localStorage.setItem(key, value);
    } catch (_) {
        // Ignore storage errors in restricted contexts
    }
}

let currentThemeKey = readStorage('catcherTheme') || 'neon';
if (!THEMES[currentThemeKey]) currentThemeKey = 'neon';

let score = 0;
let lives = 3;
let playerName = 'GUEST';
let gameRunning = false;
let animationId;
let isGameOver = false;

const player = { x: 255, y: 455, width: 90, height: 16, speed: 8 };
let items = [];
let particles = [];
let keys = {};

let highScores = [];
try {
    highScores = JSON.parse(readStorage('neonCatcherScores') || '[]');
    if (!Array.isArray(highScores)) highScores = [];
} catch (_) {
    highScores = [];
}

function applyTheme(themeKey) {
    currentThemeKey = THEMES[themeKey] ? themeKey : 'neon';
    writeStorage('catcherTheme', currentThemeKey);

    const theme = THEMES[currentThemeKey];
    document.documentElement.setAttribute('data-theme', currentThemeKey);
    document.body.classList.toggle('theme-sea', currentThemeKey === 'sea');

    if (themeToggleBtn) {
        themeToggleBtn.textContent = `THEME: ${theme.label}`;
        themeToggleBtn.setAttribute('aria-pressed', String(currentThemeKey === 'sea'));
    }
    if (overlayDesc) overlayDesc.innerHTML = theme.desc;
    if (overlayTitle) {
        overlayTitle.style.color = theme.titleColor;
        overlayTitle.style.textShadow = `0 0 15px ${theme.titleColor}`;
        if (!isGameOver) overlayTitle.textContent = theme.title;
    }

    items.forEach(item => {
        item.color = item.type === 'orb' ? theme.orbColor : theme.mineColor;
    });
    particles.forEach(p => {
        p.color = p.type === 'orb' ? theme.orbColor : theme.mineColor;
    });
}

function toggleTheme() {
    applyTheme(currentThemeKey === 'neon' ? 'sea' : 'neon');
}

function renderScoreboard() {
    scoreListEl.innerHTML = '';
    if (highScores.length === 0) {
        scoreListEl.innerHTML = '<li style="color:#666; justify-content:center; border:none;">No scores yet</li>';
        return;
    }
    highScores.forEach((entry, index) => {
        const li = document.createElement('li');
        const rankName = document.createElement('span');
        rankName.className = 'rank-name';
        rankName.textContent = `${index + 1}. ${entry.name}`;

        const pts = document.createElement('span');
        pts.className = 'pts';
        pts.textContent = String(entry.score);

        li.appendChild(rankName);
        li.appendChild(pts);
        scoreListEl.appendChild(li);
    });
}

function saveScore(name, finalScore) {
    if (finalScore <= 0) return;
    highScores.push({ name, score: finalScore });
    highScores.sort((a, b) => b.score - a.score);
    highScores = highScores.slice(0, 10);
    writeStorage('neonCatcherScores', JSON.stringify(highScores));
    renderScoreboard();
}

window.addEventListener('keydown', e => {
    keys[e.key] = true;
    if ((e.key === 't' || e.key === 'T') && document.activeElement !== playerNameInput) {
        toggleTheme();
    }
});
window.addEventListener('keyup', e => {
    keys[e.key] = false;
});
canvas.addEventListener('mousemove', e => {
    const rect = canvas.getBoundingClientRect();
    player.x = e.clientX - rect.left - player.width / 2;
    clampPlayer();
});

function clampPlayer() {
    if (player.x < 0) player.x = 0;
    if (player.x + player.width > canvas.width) player.x = canvas.width - player.width;
}

function drawBackdrop() {
    const theme = THEMES[currentThemeKey];
    ctx.fillStyle = theme.trail;
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    ctx.strokeStyle = theme.gridColor;
    ctx.lineWidth = 1;
    for (let x = 0; x <= canvas.width; x += 40) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, canvas.height);
        ctx.stroke();
    }
    for (let y = 0; y <= canvas.height; y += 40) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(canvas.width, y);
        ctx.stroke();
    }
}

function drawPlayer() {
    const theme = THEMES[currentThemeKey];
    ctx.save();
    ctx.shadowBlur = 18;
    ctx.shadowColor = theme.playerGlow;
    ctx.fillStyle = theme.playerFill;
    ctx.fillRect(player.x, player.y, player.width, player.height);

    ctx.shadowBlur = 0;
    ctx.fillStyle = theme.playerCore;
    ctx.fillRect(player.x + 6, player.y + 4, player.width - 12, player.height - 8);

    const centerX = player.x + player.width / 2;
    ctx.beginPath();
    ctx.moveTo(centerX, player.y - 8);
    ctx.lineTo(centerX - 6, player.y - 1);
    ctx.lineTo(centerX + 6, player.y - 1);
    ctx.closePath();
    ctx.fillStyle = theme.playerGlow;
    ctx.fill();
    ctx.restore();
}

function createParticles(x, y, type) {
    const theme = THEMES[currentThemeKey];
    const color = type === 'orb' ? theme.orbColor : theme.mineColor;
    for (let i = 0; i < 12; i++) {
        particles.push({
            x, y,
            vx: (Math.random() - 0.5) * 6,
            vy: (Math.random() - 0.5) * 6,
            alpha: 1,
            type,
            color
        });
    }
}

function spawnItem() {
    const theme = THEMES[currentThemeKey];
    const isGood = Math.random() > 0.3;
    const speedBonus = Math.min(score * 0.05, 5);
    const type = isGood ? 'orb' : 'mine';
    items.push({
        x: Math.random() * (canvas.width - 20) + 10,
        y: -15,
        radius: isGood ? 8 : 11,
        speed: (Math.random() * 2 + 2.5) + speedBonus,
        type,
        color: isGood ? theme.orbColor : theme.mineColor
    });
}

function update() {
    if (!gameRunning) return;

    if (keys['ArrowLeft'] || keys['a']) player.x -= player.speed;
    if (keys['ArrowRight'] || keys['d']) player.x += player.speed;
    clampPlayer();

    drawBackdrop();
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
            createParticles(item.x, item.y, item.type);
            if (item.type === 'orb') {
                score += 10;
                scoreEl.textContent = score;
            } else {
                lives--;
                livesEl.textContent = lives;
                if (lives <= 0) {
                    endGame();
                    return;
                }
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
    isGameOver = false;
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
    isGameOver = true;
    cancelAnimationFrame(animationId);
    saveScore(playerName, score);
    overlay.classList.remove('hidden');
    overlayTitle.textContent = `GAME OVER | SCORE: ${score}`;
    startBtn.textContent = 'PLAY AGAIN';
}

themeToggleBtn.addEventListener('click', toggleTheme);
startBtn.addEventListener('click', startGame);

applyTheme(currentThemeKey);
renderScoreboard();