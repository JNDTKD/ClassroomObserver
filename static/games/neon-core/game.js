/* ============================================================================
   星核幸存者 · NEON CORE
   A tiny offline roguelite survival game. No dependencies, no assets, no build.
   ========================================================================== */
(() => {
  'use strict';

  /* ==========================================================================
     Utilities
     ========================================================================== */

  const $ = (id) => document.getElementById(id);
  const TAU = Math.PI * 2;

  const clamp = (v, min, max) => (v < min ? min : v > max ? max : v);
  const lerp = (a, b, t) => a + (b - a) * t;
  const rand = (min = 0, max = 1) => min + Math.random() * (max - min);
  const randInt = (min, max) => Math.floor(min + Math.random() * (max - min + 1));

  const fmtTime = (seconds) => {
    const total = Math.max(0, Math.floor(seconds));
    return String(Math.floor(total / 60)).padStart(2, '0') + ':' + String(total % 60).padStart(2, '0');
  };
  const fmtScore = (value) => {
    const n = Math.max(0, Math.floor(Number(value) || 0));
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  };

  const dist2 = (ax, ay, bx, by) => {
    const dx = bx - ax;
    const dy = by - ay;
    return dx * dx + dy * dy;
  };

  const angleLerp = (a, b, t) => a + Math.atan2(Math.sin(b - a), Math.cos(b - a)) * t;

  function hexToRgb(hex) {
    const value = String(hex).replace('#', '');
    const full = value.length === 3 ? value.split('').map((c) => c + c).join('') : value;
    const num = parseInt(full, 16);
    if (Number.isNaN(num)) return '255,255,255';
    return `${(num >> 16) & 255},${(num >> 8) & 255},${num & 255}`;
  }

  function shuffle(array) {
    for (let i = array.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [array[i], array[j]] = [array[j], array[i]];
    }
    return array;
  }

  const storage = {
    get(key, fallback) {
      try {
        const value = window.localStorage.getItem(key);
        return value === null ? fallback : value;
      } catch (error) {
        return fallback;
      }
    },
    set(key, value) {
      try {
        window.localStorage.setItem(key, String(value));
      } catch (error) {
        /* localStorage can be unavailable for file:// pages in some browsers */
      }
    },
  };

  /* ==========================================================================
     Game data
     ========================================================================== */

  const BEST_KEY = 'neoncore.best.v1';
  const SOUND_KEY = 'neoncore.sound.v1';
  const BOSS_TIME = 120;
  const MAX_ENEMIES = 130;
  const MAX_PARTICLES = 700;
  const MAX_TEXTS = 70;

  const BASE = {
    maxHp: 100,
    speed: 268,
    damage: 15,
    fireInterval: 0.36,
    shots: 1,
    pierce: 0,
    crit: 0.05,
    critMult: 2,
    bulletSpeed: 940,
    bulletRadius: 5,
    bulletLife: 1.5,
    pickupRadius: 105,
    dashCd: 2.6,
    dashSpeed: 1080,
    dashTime: 0.16,
    empCd: 5.2,
    empRadius: 150,
    empDamage: 28,
  };

  const xpForLevel = (level) => 9 + (level - 1) * 8;

  const ICONS = {
    bolt: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13 2.5 5.5 13H10l-1 8.5L17.5 11H13l1-8.5Z"/></svg>',
    coil: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 15a8 8 0 1 1 16 0"/><path d="m12 15 4-4"/><path d="M3 19h18"/><circle cx="12" cy="15" r="1.4" fill="currentColor" stroke="none"/></svg>',
    multi: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21V10"/><path d="M12 10 6 4"/><path d="M12 10l6-6"/><path d="M6 4H3v3M18 4h3v3"/></svg>',
    pierce: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12h18"/><path d="m15 6 6 6-6 6"/><circle cx="8" cy="12" r="2.4"/></svg>',
    shield: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 5 6v5c0 4.4 2.8 7.9 7 10 4.2-2.1 7-5.6 7-10V6l-7-3Z"/><path d="m9 12 2 2 4-4"/></svg>',
    engine: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 6 6 6-6 6"/><path d="m13 6 6 6-6 6"/></svg>',
    magnet: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 4v8a7 7 0 0 0 14 0V4h-4v8a3 3 0 0 1-6 0V4H5Z"/><path d="M5 8h4M15 8h4"/></svg>',
    target: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>',
    wave: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="2"/><path d="M7.6 7.6a6.2 6.2 0 0 0 0 8.8M16.4 16.4a6.2 6.2 0 0 0 0-8.8"/><path d="M4.5 4.5a10.6 10.6 0 0 0 0 15M19.5 19.5a10.6 10.6 0 0 0 0-15"/></svg>',
    repair: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><path d="M12 8v8M8 12h8"/></svg>',
  };

  const UPGRADE_DEFS = [
    {
      id: 'damage',
      name: '脉冲增幅',
      icon: 'bolt',
      color: '#ff5c8a',
      max: 5,
      desc: '子弹伤害 +25%',
      apply: (p) => { p.damageMult *= 1.25; },
    },
    {
      id: 'rate',
      name: '超频线圈',
      icon: 'coil',
      color: '#5ee7ff',
      max: 5,
      desc: '自动开火速度 +18%',
      apply: (p) => { p.fireRateMult *= 1.18; },
    },
    {
      id: 'multi',
      name: '分裂弹道',
      icon: 'multi',
      color: '#ffd166',
      max: 4,
      desc: '每次射击额外发射 1 枚子弹',
      apply: (p) => { p.shots += 1; },
    },
    {
      id: 'pierce',
      name: '贯穿射线',
      icon: 'pierce',
      color: '#b79bff',
      max: 3,
      desc: '子弹可额外穿透 1 个敌人',
      apply: (p) => { p.pierce += 1; },
    },
    {
      id: 'hp',
      name: '星核护盾',
      icon: 'shield',
      color: '#62f2b0',
      max: 5,
      desc: '生命上限 +25，并立即回复 25 点生命',
      apply: (p) => { p.maxHp += 25; p.hp = Math.min(p.maxHp, p.hp + 25); },
    },
    {
      id: 'speed',
      name: '跃迁引擎',
      icon: 'engine',
      color: '#7ce8ff',
      max: 4,
      desc: '移动速度 +12%，冲刺冷却 -12%',
      apply: (p) => { p.speedMult *= 1.12; p.dashCdMult *= 0.88; },
    },
    {
      id: 'magnet',
      name: '引力磁场',
      icon: 'magnet',
      color: '#cf8cff',
      max: 4,
      desc: '拾取范围 +35%，经验获取 +10%',
      apply: (p) => { p.pickupRadius *= 1.35; p.xpMult *= 1.1; },
    },
    {
      id: 'crit',
      name: '暴击透镜',
      icon: 'target',
      color: '#ffa94d',
      max: 5,
      desc: '暴击率 +8%，暴击造成 2 倍伤害',
      apply: (p) => { p.crit += 0.08; },
    },
    {
      id: 'emp',
      name: '电磁脉冲',
      icon: 'wave',
      color: '#4ed6ff',
      max: 4,
      desc: '脉冲冷却 -18%，范围 +15%，伤害 +25%',
      apply: (p) => { p.empCdMult *= 0.82; p.empRadius *= 1.15; p.empDamage *= 1.25; },
    },
    {
      id: 'regen',
      name: '纳米修复',
      icon: 'repair',
      color: '#74f7c8',
      max: 4,
      desc: '每秒回复 0.6 点生命',
      apply: (p) => { p.regen += 0.6; },
    },
  ];

  const ENEMY_DEFS = {
    stalker: {
      name: '追猎者',
      color: '#ff4fa3',
      hp: 28,
      speed: 66,
      r: 12,
      damage: 12,
      xp: 3,
      score: 10,
    },
    darter: {
      name: '疾行者',
      color: '#ffb020',
      hp: 16,
      speed: 148,
      r: 10,
      damage: 9,
      xp: 3,
      score: 12,
    },
    bulwark: {
      name: '重装者',
      color: '#9a6bff',
      hp: 96,
      speed: 47,
      r: 21,
      damage: 20,
      xp: 7,
      score: 32,
    },
    spitter: {
      name: '炮击者',
      color: '#4df2a8',
      hp: 38,
      speed: 58,
      r: 14,
      damage: 10,
      shotDamage: 10,
      xp: 6,
      score: 26,
    },
    boss: {
      name: '终焉核心',
      color: '#ff3f68',
      hp: 3300,
      speed: 36,
      r: 46,
      damage: 30,
      shotDamage: 11,
      xp: 0,
      score: 5000,
    },
  };

  for (const key of Object.keys(ENEMY_DEFS)) {
    const def = ENEMY_DEFS[key];
    def.rgb = hexToRgb(def.color);
    def.glow = `rgba(${def.rgb},0.18)`;
    def.soft = `rgba(${def.rgb},0.12)`;
    def.bright = `rgba(${def.rgb},0.6)`;
  }
  for (const upgrade of UPGRADE_DEFS) {
    upgrade.rgb = hexToRgb(upgrade.color);
  }

  /* ==========================================================================
     DOM / canvas setup
     ========================================================================== */

  const canvas = $('game');
  const ctx = canvas.getContext('2d', { alpha: false });

  const el = {
    hud: $('hud'),
    menu: $('menu'),
    levelup: $('levelup'),
    pause: $('pause'),
    result: $('result'),
    score: $('hud-score'),
    kills: $('hud-kills'),
    time: $('hud-time'),
    objective: $('hud-objective'),
    chips: $('chips'),
    bossBar: $('boss-bar'),
    bossFill: $('boss-fill'),
    level: $('hud-level'),
    levelBadge: $('level-badge'),
    hpBar: $('hp-bar'),
    hpFill: $('hp-fill'),
    hpText: $('hp-text'),
    xpFill: $('xp-fill'),
    btnSound: $('btn-sound'),
    btnSoundMenu: $('btn-sound-menu'),
    btnPause: $('btn-pause'),
    btnDash: $('btn-dash'),
    dashRing: $('dash-ring'),
    btnStart: $('btn-start'),
    menuBest: $('menu-best'),
    cards: $('upgrade-cards'),
    levelupSub: $('levelup-sub'),
    btnResume: $('btn-resume'),
    btnRestart: $('btn-restart'),
    btnPauseMenu: $('btn-pause-menu'),
    resEyebrow: $('res-eyebrow'),
    resTitle: $('res-title'),
    resSub: $('res-sub'),
    resTime: $('res-time'),
    resKills: $('res-kills'),
    resLevel: $('res-level'),
    resScore: $('res-score'),
    resBest: $('res-best'),
    resNewbest: $('res-newbest'),
    btnAgain: $('btn-again'),
    btnResultMenu: $('btn-result-menu'),
    toast: $('toast'),
  };

  const overlays = {
    menu: el.menu,
    levelup: el.levelup,
    pause: el.pause,
    result: el.result,
  };
  const soundButtons = [el.btnSound, el.btnSoundMenu];

  let W = 1;
  let H = 1;
  let DPR = 1;
  let bgCanvas = null;
  let stars = [];
  let lastFrame = performance.now();

  const savedBest = parseInt(storage.get(BEST_KEY, '0'), 10);
  const best = Number.isFinite(savedBest) && savedBest > 0 ? savedBest : 0;

  const G = {
    state: 'menu',
    visual: 0,
    time: 0,
    kills: 0,
    killScore: 0,
    level: 1,
    xp: 0,
    xpNext: xpForLevel(1),
    pendingLevels: 0,
    best,
    finalScore: 0,
    resultWin: false,
    godMode: false,

    player: null,
    enemies: [],
    bullets: [],
    enemyBullets: [],
    orbs: [],
    particles: [],
    rings: [],
    texts: [],

    boss: null,
    bossSpawned: false,
    bossDefeated: false,
    flags: {},
    upgradeLevels: {},
    currentOptions: [],
    upgradeLockUntil: 0,
    spawnTimer: 0.6,
    shake: 0,
    hurtFlash: 0,
  };

  const reducedMotion = !!(
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );

  /* ==========================================================================
     Small UI helpers
     ========================================================================== */

  let toastTimer = 0;

  function setText(node, value) {
    if (node._neonText !== value) {
      node._neonText = value;
      node.textContent = value;
    }
  }

  function setWidth(node, fraction) {
    const pct = (clamp(Number.isFinite(fraction) ? fraction : 0, 0, 1) * 100).toFixed(1) + '%';
    if (node._neonWidth !== pct) {
      node._neonWidth = pct;
      node.style.width = pct;
    }
  }

  function blurActive() {
    const active = document.activeElement;
    if (active && typeof active.blur === 'function') active.blur();
  }

  function showOverlay(name) {
    for (const key of Object.keys(overlays)) {
      overlays[key].classList.toggle('hidden', key !== name);
    }
  }

  function showToast(message, kind = 'info', duration = 2200) {
    const node = el.toast;
    node.textContent = message;
    node.classList.remove('show', 'danger');
    // Restart the entrance transition even when the same message repeats.
    void node.offsetWidth;
    if (kind === 'danger') node.classList.add('danger');
    node.classList.add('show');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => node.classList.remove('show'), duration);
  }

  function hideToast() {
    window.clearTimeout(toastTimer);
    el.toast.classList.remove('show');
  }

  function pulseElement(node, className) {
    node.classList.remove(className);
    void node.offsetWidth;
    node.classList.add(className);
  }

  function refreshChips() {
    const parts = [];
    for (const def of UPGRADE_DEFS) {
      const level = G.upgradeLevels[def.id] || 0;
      if (level > 0) {
        parts.push(
          `<span class="chip" style="--c:${def.color};--cr:${def.rgb}" title="${def.name} Lv.${level}">${ICONS[def.icon]}<b>×${level}</b></span>`
        );
      }
    }
    el.chips.innerHTML = parts.join('');
  }

  function updateSoundUI() {
    for (const btn of soundButtons) {
      btn.classList.toggle('muted', !audio.on);
      btn.setAttribute('aria-pressed', String(audio.on));
      btn.setAttribute('aria-label', audio.on ? '关闭音效' : '开启音效');
      btn.title = audio.on ? '关闭音效 (M)' : '开启音效 (M)';
    }
  }

  function toggleSound() {
    const next = !audio.on;
    audio.unlock();
    audio.setOn(next);
    storage.set(SOUND_KEY, next ? '1' : '0');
    if (next) {
      sfx.toggleOn();
      if (G.state === 'playing') music.start();
    } else {
      music.stop();
    }
    updateSoundUI();
  }

  function bindButton(node, action, silent = false) {
    node.addEventListener('click', () => {
      audio.unlock();
      if (!silent) sfx.click();
      action();
      if (document.activeElement === node) node.blur();
    });
  }

  /* ==========================================================================
     Canvas sizing / cached background
     ========================================================================== */

  function resize() {
    const oldW = W;
    const oldH = H;
    W = Math.max(1, window.innerWidth);
    H = Math.max(1, window.innerHeight);
    // Keep the canvas crisp, but avoid a massive backing store on very large /
    // high-DPI displays. A 5-megapixel budget keeps the game smooth everywhere.
    const areaCap = Math.sqrt(5000000 / Math.max(1, W * H));
    DPR = Math.max(0.75, Math.min(window.devicePixelRatio || 1, 2, areaCap));

    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';

    buildBackground();
    buildStars();

    if (G.player && oldW > 1 && oldH > 1) {
      G.player.x = clamp((G.player.x * W) / oldW, 20, W - 20);
      G.player.y = clamp((G.player.y * H) / oldH, 20, H - 20);
    }
  }

  function buildBackground() {
    bgCanvas = document.createElement('canvas');
    bgCanvas.width = Math.max(1, Math.round(W * DPR));
    bgCanvas.height = Math.max(1, Math.round(H * DPR));
    const b = bgCanvas.getContext('2d');
    b.setTransform(DPR, 0, 0, DPR, 0, 0);

    const base = b.createLinearGradient(0, 0, W, H);
    base.addColorStop(0, '#050a1c');
    base.addColorStop(0.45, '#040713');
    base.addColorStop(1, '#07041a');
    b.fillStyle = base;
    b.fillRect(0, 0, W, H);

    const span = Math.max(W, H);
    const blobs = [
      { x: W * 0.14, y: H * 0.12, r: span * 0.68, c0: 'rgba(28,110,210,0.20)', c1: 'rgba(20,70,160,0.04)' },
      { x: W * 0.86, y: H * 0.9, r: span * 0.74, c0: 'rgba(190,35,130,0.15)', c1: 'rgba(90,20,120,0.03)' },
      { x: W * 0.68, y: H * 0.1, r: span * 0.5, c0: 'rgba(105,70,255,0.09)', c1: 'rgba(70,40,180,0)' },
      { x: W * 0.2, y: H * 0.92, r: span * 0.5, c0: 'rgba(20,90,180,0.06)', c1: 'rgba(10,50,150,0)' },
    ];
    for (const blob of blobs) {
      const grad = b.createRadialGradient(blob.x, blob.y, 0, blob.x, blob.y, blob.r);
      grad.addColorStop(0, blob.c0);
      grad.addColorStop(0.5, blob.c1);
      grad.addColorStop(1, 'rgba(0,0,0,0)');
      b.fillStyle = grad;
      b.fillRect(0, 0, W, H);
    }

    // Faint, static dust far behind the animated layer.
    for (let i = 0; i < 80; i++) {
      b.fillStyle = `rgba(170,210,255,${rand(0.04, 0.14).toFixed(3)})`;
      b.beginPath();
      b.arc(rand(0, W), rand(0, H), rand(0.4, 1.3), 0, TAU);
      b.fill();
    }
  }

  function buildStars() {
    stars = [];
    const count = Math.round(clamp((W * H) / 26000, 28, 80));
    for (let i = 0; i < count; i++) {
      stars.push({
        x: rand(0, W),
        y: rand(0, H),
        r: rand(0.55, 1.9),
        tw: rand(0.5, 2.2),
        phase: rand(0, TAU),
        base: rand(0.18, 0.55),
        pink: Math.random() < 0.16,
      });
    }
  }

  function renderBackground() {
    ctx.drawImage(bgCanvas, 0, 0, W, H);

    const cell = 58;
    const offX = -((G.visual * 8) % cell);
    const offY = -((G.visual * 4.5) % cell);
    ctx.lineWidth = 1;
    ctx.strokeStyle = 'rgba(96,158,255,0.055)';
    ctx.beginPath();
    for (let x = offX; x <= W + cell; x += cell) {
      const px = Math.round(x) + 0.5;
      ctx.moveTo(px, 0);
      ctx.lineTo(px, H);
    }
    for (let y = offY; y <= H + cell; y += cell) {
      const py = Math.round(y) + 0.5;
      ctx.moveTo(0, py);
      ctx.lineTo(W, py);
    }
    ctx.stroke();

    const big = cell * 4;
    const bigX = -((G.visual * 8) % big);
    const bigY = -((G.visual * 4.5) % big);
    ctx.strokeStyle = 'rgba(100,170,255,0.08)';
    ctx.beginPath();
    for (let x = bigX; x <= W + big; x += big) {
      const px = Math.round(x) + 0.5;
      ctx.moveTo(px, 0);
      ctx.lineTo(px, H);
    }
    for (let y = bigY; y <= H + big; y += big) {
      const py = Math.round(y) + 0.5;
      ctx.moveTo(0, py);
      ctx.lineTo(W, py);
    }
    ctx.stroke();

    // Twinkling stars.
    for (const star of stars) {
      const alpha = star.base * (0.62 + 0.38 * Math.sin(G.visual * star.tw + star.phase));
      ctx.fillStyle = star.pink
        ? `rgba(255,150,215,${alpha.toFixed(3)})`
        : `rgba(175,220,255,${alpha.toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(star.x, star.y, star.r, 0, TAU);
      ctx.fill();
    }
  }

  /* ==========================================================================
     Audio (fully procedural, WebAudio API)
     ========================================================================== */

  const audio = {
    ctx: null,
    master: null,
    noiseBuf: null,
    on: storage.get(SOUND_KEY, '1') !== '0',
    lastAt: {},

    init() {
      if (this.ctx) return;
      const AudioCtor = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtor) return;
      this.ctx = new AudioCtor();
      this.master = this.ctx.createGain();
      this.master.gain.value = this.on ? 0.7 : 0;
      this.master.connect(this.ctx.destination);

      const length = Math.floor(this.ctx.sampleRate * 0.45);
      const buffer = this.ctx.createBuffer(1, length, this.ctx.sampleRate);
      const data = buffer.getChannelData(0);
      for (let i = 0; i < length; i++) data[i] = Math.random() * 2 - 1;
      this.noiseBuf = buffer;
    },

    unlock() {
      try {
        this.init();
        if (this.ctx && this.ctx.state === 'suspended') {
          const resumed = this.ctx.resume();
          if (resumed && typeof resumed.catch === 'function') resumed.catch(() => {});
        }
      } catch (error) {
        /* Audio is optional. Never let it break the game. */
      }
    },

    ready() {
      return !!(this.ctx && this.on && this.ctx.state === 'running');
    },

    allow(key, gap) {
      if (!this.ready()) return false;
      const now = this.ctx.currentTime;
      if (this.lastAt[key] !== undefined && now - this.lastAt[key] < gap) return false;
      this.lastAt[key] = now;
      return true;
    },

    setOn(on) {
      this.on = on;
      if (this.master && this.ctx) {
        const now = this.ctx.currentTime;
        this.master.gain.cancelScheduledValues(now);
        this.master.gain.setTargetAtTime(on ? 0.7 : 0, now, 0.02);
      }
    },

    tone(freq, duration, options = {}) {
      if (!this.ctx || !this.on) return;
      const { type = 'sine', vol = 0.04, end = null, delay = 0, attack = 0.006 } = options;
      try {
        const start = this.ctx.currentTime + delay;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(Math.max(20, freq), start);
        if (end !== null && end !== freq) {
          osc.frequency.exponentialRampToValueAtTime(Math.max(20, end), start + duration);
        }
        gain.gain.setValueAtTime(0.0001, start);
        gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, vol), start + attack);
        gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
        osc.connect(gain);
        gain.connect(this.master);
        osc.start(start);
        osc.stop(start + duration + 0.03);
      } catch (error) {
        /* ignore scheduling edge cases */
      }
    },

    noise(duration, options = {}) {
      if (!this.ctx || !this.on || !this.noiseBuf) return;
      const { vol = 0.03, filter = 1200, type = 'lowpass', delay = 0, q = 0.8 } = options;
      try {
        const start = this.ctx.currentTime + delay;
        const source = this.ctx.createBufferSource();
        source.buffer = this.noiseBuf;
        source.loop = true;
        const biquad = this.ctx.createBiquadFilter();
        biquad.type = type;
        biquad.frequency.value = filter;
        biquad.Q.value = q;
        const gain = this.ctx.createGain();
        gain.gain.setValueAtTime(Math.max(0.0002, vol), start);
        gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
        source.connect(biquad);
        biquad.connect(gain);
        gain.connect(this.master);
        source.start(start);
        source.stop(start + duration + 0.03);
      } catch (error) {
        /* ignore scheduling edge cases */
      }
    },
  };

  const sfx = {
    click() {
      if (audio.allow('click', 0.035)) audio.tone(520, 0.05, { type: 'triangle', vol: 0.02, end: 680 });
    },
    start() {
      if (!audio.ready()) return;
      audio.tone(330, 0.12, { type: 'triangle', vol: 0.04, end: 440 });
      audio.tone(440, 0.14, { type: 'triangle', vol: 0.04, end: 660, delay: 0.09 });
      audio.tone(660, 0.2, { type: 'triangle', vol: 0.035, end: 990, delay: 0.19 });
    },
    toggleOn() {
      audio.tone(520, 0.08, { type: 'sine', vol: 0.03, end: 760 });
    },
    shoot() {
      if (audio.allow('shoot', 0.028)) {
        audio.tone(rand(690, 780), 0.065, { type: 'triangle', vol: 0.022, end: 420 });
      }
    },
    hit() {
      if (audio.allow('hit', 0.03)) audio.noise(0.028, { vol: 0.014, filter: 2400, type: 'highpass' });
    },
    kill() {
      if (audio.allow('kill', 0.04)) {
        audio.noise(0.11, { vol: 0.036, filter: 850 });
        audio.tone(rand(150, 190), 0.14, { type: 'sine', vol: 0.038, end: 56 });
      }
    },
    pickup() {
      if (audio.allow('pickup', 0.032)) {
        audio.tone(rand(760, 900), 0.075, { type: 'sine', vol: 0.024, end: 1120 });
      }
    },
    heal() {
      audio.tone(620, 0.12, { type: 'sine', vol: 0.045 });
      audio.tone(930, 0.18, { type: 'sine', vol: 0.04, delay: 0.09 });
    },
    hurt() {
      audio.noise(0.28, { vol: 0.1, filter: 720 });
      audio.tone(190, 0.3, { type: 'sawtooth', vol: 0.06, end: 55 });
    },
    dash() {
      audio.noise(0.16, { vol: 0.05, filter: 1600, type: 'bandpass', q: 1.2 });
      audio.tone(420, 0.16, { type: 'sine', vol: 0.035, end: 920 });
    },
    emp() {
      audio.tone(120, 0.45, { type: 'sine', vol: 0.09, end: 40 });
      audio.tone(620, 0.22, { type: 'triangle', vol: 0.025, end: 150 });
      audio.noise(0.25, { vol: 0.04, filter: 650 });
    },
    levelup() {
      [523.25, 659.25, 783.99, 1046.5].forEach((freq, index) => {
        audio.tone(freq, 0.22, { type: 'triangle', vol: 0.055, delay: index * 0.085 });
      });
      audio.tone(1567.98, 0.3, { type: 'sine', vol: 0.02, delay: 0.34 });
    },
    upgrade() {
      audio.tone(880, 0.08, { type: 'triangle', vol: 0.04 });
      audio.tone(1320, 0.16, { type: 'triangle', vol: 0.04, delay: 0.07 });
    },
    spitter() {
      if (audio.allow('spitter', 0.12)) audio.tone(310, 0.18, { type: 'sine', vol: 0.022, end: 560 });
    },
    warn() {
      if (audio.allow('warn', 0.5)) {
        audio.tone(130, 0.36, { type: 'sawtooth', vol: 0.055, end: 95 });
        audio.tone(96, 0.55, { type: 'sawtooth', vol: 0.055, end: 62, delay: 0.38 });
      }
    },
    bossSpawn() {
      audio.noise(0.7, { vol: 0.09, filter: 380 });
      audio.tone(88, 0.9, { type: 'sawtooth', vol: 0.07, end: 38 });
      audio.tone(176, 0.7, { type: 'square', vol: 0.02, end: 70, delay: 0.1 });
    },
    bossPhase() {
      audio.tone(160, 0.65, { type: 'sawtooth', vol: 0.08, end: 50 });
      audio.noise(0.5, { vol: 0.07, filter: 520 });
    },
    bossShot() {
      if (audio.allow('bossShot', 0.16)) audio.tone(210, 0.16, { type: 'square', vol: 0.024, end: 120 });
    },
    bossDie() {
      audio.noise(0.7, { vol: 0.12, filter: 420 });
      audio.tone(120, 1.1, { type: 'sawtooth', vol: 0.09, end: 30 });
      audio.tone(60, 1.4, { type: 'sine', vol: 0.12, end: 24, delay: 0.1 });
    },
    win() {
      [392, 523.25, 659.25, 783.99, 1046.5].forEach((freq, index) => {
        audio.tone(freq, 0.45, { type: 'triangle', vol: 0.06, delay: index * 0.13 });
      });
      audio.tone(261.63, 0.9, { type: 'triangle', vol: 0.035, delay: 0.15 });
      audio.tone(329.63, 0.9, { type: 'triangle', vol: 0.03, delay: 0.2 });
    },
    lose() {
      [392, 329.63, 261.63, 196].forEach((freq, index) => {
        audio.tone(freq, 0.5, { type: 'sawtooth', vol: 0.045, delay: index * 0.17 });
      });
      audio.noise(0.5, { vol: 0.03, filter: 500, delay: 0.3 });
    },
  };

  const music = {
    timer: null,
    nextTime: 0,
    step: 0,
    stepDur: 60 / 104 / 2,
    bass: [
      73.42, 0, 73.42, 87.31, 0, 73.42, 65.41, 0,
      73.42, 0, 110.0, 73.42, 0, 87.31, 73.42, 0,
      61.74, 0, 61.74, 73.42, 0, 61.74, 49.0, 0,
      61.74, 0, 73.42, 61.74, 0, 82.41, 73.42, 0,
    ],

    start() {
      if (this.timer || !audio.ctx || !audio.on) return;
      this.step = 0;
      this.nextTime = audio.ctx.currentTime + 0.15;
      this.timer = window.setInterval(() => this.schedule(), 80);
    },

    stop() {
      if (this.timer) {
        window.clearInterval(this.timer);
        this.timer = null;
      }
    },

    schedule() {
      const c = audio.ctx;
      if (!c || !audio.on || c.state !== 'running') return;
      if (this.nextTime < c.currentTime - 0.5) this.nextTime = c.currentTime + 0.08;
      while (this.nextTime < c.currentTime + 0.35) {
        this.playStep(this.step, this.nextTime);
        this.nextTime += this.stepDur;
        this.step = (this.step + 1) % 32;
      }
    },

    playStep(index, t) {
      const note = this.bass[index];
      if (note) this.toneAt(note, t, 0.22, 0.021, 'sawtooth', note * 0.99, 310);
      if (index % 8 === 0) this.thumpAt(t, 0.034);
      else if (index % 8 === 4) this.thumpAt(t, 0.02);
      if (index % 2 === 1) this.hatAt(t, 0.006);
      if (index % 16 === 0) this.toneAt(293.66, t, 1.15, 0.007, 'sine', 293.66, 1000);
      if (index % 16 === 8) this.toneAt(440.0, t, 0.8, 0.005, 'sine', 440.0, 1200);
    },

    toneAt(freq, t, dur, vol, type, end, cutoff) {
      const c = audio.ctx;
      if (!c) return;
      try {
        const osc = c.createOscillator();
        const filter = c.createBiquadFilter();
        const gain = c.createGain();
        filter.type = 'lowpass';
        filter.frequency.value = cutoff;
        osc.type = type;
        osc.frequency.setValueAtTime(freq, t);
        osc.frequency.exponentialRampToValueAtTime(Math.max(20, end), t + dur);
        gain.gain.setValueAtTime(0.0001, t);
        gain.gain.exponentialRampToValueAtTime(vol, t + 0.015);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + dur);
        osc.connect(filter);
        filter.connect(gain);
        gain.connect(audio.master);
        osc.start(t);
        osc.stop(t + dur + 0.03);
      } catch (error) {
        /* ignore scheduling edge cases */
      }
    },

    thumpAt(t, vol) {
      const c = audio.ctx;
      if (!c) return;
      try {
        const osc = c.createOscillator();
        const gain = c.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(105, t);
        osc.frequency.exponentialRampToValueAtTime(42, t + 0.16);
        gain.gain.setValueAtTime(0.0001, t);
        gain.gain.exponentialRampToValueAtTime(vol, t + 0.006);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.17);
        osc.connect(gain);
        gain.connect(audio.master);
        osc.start(t);
        osc.stop(t + 0.2);
      } catch (error) {
        /* ignore scheduling edge cases */
      }
    },

    hatAt(t, vol) {
      const c = audio.ctx;
      if (!c || !audio.noiseBuf) return;
      try {
        const source = c.createBufferSource();
        source.buffer = audio.noiseBuf;
        source.loop = true;
        const filter = c.createBiquadFilter();
        filter.type = 'highpass';
        filter.frequency.value = 6800;
        const gain = c.createGain();
        gain.gain.setValueAtTime(vol, t);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.04);
        source.connect(filter);
        filter.connect(gain);
        gain.connect(audio.master);
        source.start(t);
        source.stop(t + 0.06);
      } catch (error) {
        /* ignore scheduling edge cases */
      }
    },
  };

  /* ==========================================================================
     Input
     ========================================================================== */

  const keys = new Set();
  const MOVE_CODES = new Set([
    'KeyW', 'KeyA', 'KeyS', 'KeyD',
    'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight',
  ]);
  const stick = { active: false, id: null, ox: 0, oy: 0, x: 0, y: 0 };

  function resetStick() {
    stick.active = false;
    stick.id = null;
    stick.x = 0;
    stick.y = 0;
  }

  function getMoveInput() {
    let x = 0;
    let y = 0;
    if (keys.has('KeyA') || keys.has('ArrowLeft')) x -= 1;
    if (keys.has('KeyD') || keys.has('ArrowRight')) x += 1;
    if (keys.has('KeyW') || keys.has('ArrowUp')) y -= 1;
    if (keys.has('KeyS') || keys.has('ArrowDown')) y += 1;

    if (stick.active) {
      const mag = Math.hypot(stick.x, stick.y);
      if (mag > 0.14) {
        x += stick.x;
        y += stick.y;
      }
    }

    const length = Math.hypot(x, y);
    if (length > 1) {
      x /= length;
      y /= length;
    }
    return { x, y, mag: Math.min(1, Math.hypot(x, y)) };
  }

  /* ==========================================================================
     Run / player setup
     ========================================================================== */

  function createPlayer() {
    return {
      x: W * 0.5,
      y: H * 0.58,
      r: 13,

      hp: BASE.maxHp,
      maxHp: BASE.maxHp,

      speedMult: 1,
      damageMult: 1,
      fireRateMult: 1,
      shots: BASE.shots,
      pierce: BASE.pierce,
      crit: BASE.crit,
      critMult: BASE.critMult,
      dashCdMult: 1,
      xpMult: 1,
      pickupRadius: BASE.pickupRadius,
      regen: 0,
      empCdMult: 1,
      empRadius: BASE.empRadius,
      empDamage: BASE.empDamage,

      empTimer: 1.1,
      fireTimer: 0.2,
      dashCdLeft: 0,
      dashTime: 0,
      dashDir: { x: 1, y: 0 },
      invuln: 1.2,

      aim: -Math.PI / 2,
      ringAngle: 0,
      moving: false,
      trailTimer: 0,
    };
  }

  function clearWorld() {
    G.enemies.length = 0;
    G.bullets.length = 0;
    G.enemyBullets.length = 0;
    G.orbs.length = 0;
    G.particles.length = 0;
    G.rings.length = 0;
    G.texts.length = 0;
  }

  function resetRun() {
    hideToast();
    G.time = 0;
    G.kills = 0;
    G.killScore = 0;
    G.level = 1;
    G.xp = 0;
    G.xpNext = xpForLevel(1);
    G.pendingLevels = 0;
    G.finalScore = 0;
    G.resultWin = false;
    G.godMode = false;

    clearWorld();
    G.boss = null;
    G.bossSpawned = false;
    G.bossDefeated = false;
    G.flags = {};
    G.upgradeLevels = {};
    G.currentOptions = [];
    G.upgradeLockUntil = 0;
    G.spawnTimer = 0.65;
    G.shake = 0;
    G.hurtFlash = 0;

    G.player = createPlayer();
    keys.clear();
    resetStick();
    refreshChips();

    el.bossBar.classList.add('hidden');
    el.bossFill._neonWidth = '';
    el.result.classList.remove('win', 'lose');

    // A small opening pack so the action starts right away.
    for (let i = 0; i < 4; i++) spawnEnemy('stalker');
  }

  function startGame() {
    audio.unlock();
    resetRun();
    G.state = 'playing';
    showOverlay(null);
    el.hud.classList.remove('hidden');
    blurActive();
    lastFrame = performance.now();
    updateSoundUI();
    updateHud();
    music.start();
    sfx.start();
    showToast('自动开火已启动 · 活下去', 'info', 2200);
  }

  function showMenu() {
    G.state = 'menu';
    music.stop();
    keys.clear();
    resetStick();
    hideToast();
    clearWorld();
    G.player = null;
    G.boss = null;
    G.flags = {};
    G.currentOptions = [];
    el.hud.classList.add('hidden');
    el.bossBar.classList.add('hidden');
    showOverlay('menu');
    setText(el.menuBest, fmtScore(G.best));
    updateSoundUI();
    blurActive();
    lastFrame = performance.now();
  }

  function pauseGame() {
    if (G.state !== 'playing') return;
    G.state = 'paused';
    music.stop();
    resetStick();
    showOverlay('pause');
    blurActive();
  }

  function resumeGame() {
    if (G.state !== 'paused') return;
    G.state = 'playing';
    showOverlay(null);
    blurActive();
    lastFrame = performance.now();
    music.start();
  }

  /* ==========================================================================
     Level-up flow
     ========================================================================== */

  function openLevelUp() {
    if (G.state !== 'playing') return;

    const pool = UPGRADE_DEFS.filter((u) => (G.upgradeLevels[u.id] || 0) < u.max);
    if (pool.length === 0) {
      // Extremely unlikely, but never trap the player in an empty choice screen.
      G.pendingLevels = 0;
      G.player.maxHp += 10;
      G.player.hp = Math.min(G.player.maxHp, G.player.hp + 10);
      showToast('核心超频：生命上限 +10', 'info', 2000);
      return;
    }

    shuffle(pool);
    const options = pool.slice(0, 3);
    G.currentOptions = options;
    G.state = 'levelup';
    music.stop();
    resetStick();
    blurActive();

    el.cards.innerHTML = options.map((u, index) => {
      const level = G.upgradeLevels[u.id] || 0;
      const levelText = level === 0 ? '新强化' : `Lv.${level} → Lv.${level + 1}`;
      let pips = '';
      for (let i = 0; i < u.max; i++) {
        pips += `<i class="${i <= level ? 'on' : ''}"></i>`;
      }
      return `<button class="card" type="button" data-index="${index}" style="--accent:${u.color};--cr:${u.rgb}" aria-label="${u.name}：${u.desc}">
        <span class="card-head">
          <span class="card-ic">${ICONS[u.icon]}</span>
          <span class="card-lv">${levelText}</span>
        </span>
        <span class="card-title">${u.name}</span>
        <span class="card-desc">${u.desc}</span>
        <span class="card-foot">
          <span class="pips">${pips}</span>
          <span class="card-key">${index + 1}</span>
        </span>
      </button>`;
    }).join('');

    const extra = G.pendingLevels > 1 ? ` · 还有 ${G.pendingLevels - 1} 次选择` : '';
    el.levelupSub.textContent = `等级 ${G.level} · 选择一项强化继续战斗${extra}`;
    showOverlay('levelup');
    pulseElement(el.levelBadge, 'pop');
    G.upgradeLockUntil = performance.now() + 160;
    sfx.levelup();
  }

  function chooseUpgrade(index) {
    if (G.state !== 'levelup') return;
    if (performance.now() < G.upgradeLockUntil) return;

    const upgrade = G.currentOptions[index];
    if (!upgrade) return;
    const owned = G.upgradeLevels[upgrade.id] || 0;
    if (owned >= upgrade.max) return;

    const player = G.player;
    upgrade.apply(player);
    G.upgradeLevels[upgrade.id] = owned + 1;
    if (player.hp > player.maxHp) player.hp = player.maxHp;
    if (player.hp <= 0) player.hp = 1;

    G.pendingLevels = Math.max(0, G.pendingLevels - 1);
    G.currentOptions = [];
    refreshChips();
    sfx.upgrade();

    if (G.pendingLevels > 0) {
      // Keep the game in its frozen level-up state for the next choice.
      G.state = 'playing';
      showOverlay(null);
      openLevelUp();
      return;
    }

    G.state = 'playing';
    showOverlay(null);
    blurActive();
    lastFrame = performance.now();
    player.invuln = Math.max(player.invuln, 0.7);
    updateHud();
    music.start();
  }

  /* ==========================================================================
     Result / finish flow
     ========================================================================== */

  function finishGame(win) {
    if (G.state === 'over') return;

    const finalScore = Math.max(
      0,
      Math.floor(G.killScore + (G.level - 1) * 100 + Math.floor(G.time) * 5 + (win ? 5000 : 0))
    );
    G.finalScore = finalScore;
    G.resultWin = win;
    const isBest = finalScore > G.best;
    if (isBest) {
      G.best = finalScore;
      storage.set(BEST_KEY, G.best);
    }

    G.state = 'over';
    music.stop();
    resetStick();
    keys.clear();
    hideToast();

    el.result.classList.toggle('win', win);
    el.result.classList.toggle('lose', !win);
    setText(el.resEyebrow, win ? 'MISSION COMPLETE' : 'CORE LOST');
    setText(el.resTitle, win ? '防线肃清' : '星核陨落');
    setText(
      el.resSub,
      win
        ? '终焉核心已被摧毁，霓虹防线恢复运转。'
        : `你坚持了 ${fmtTime(G.time)}。保持移动、用冲刺穿过弹幕，再挑战一次。`
    );
    setText(el.resTime, fmtTime(G.time));
    setText(el.resKills, fmtScore(G.kills));
    setText(el.resLevel, String(G.level));
    setText(el.resScore, fmtScore(finalScore));
    setText(el.resBest, fmtScore(G.best));
    el.resNewbest.classList.toggle('hidden', !isBest);
    setText(el.menuBest, fmtScore(G.best));

    showOverlay('result');
    blurActive();
    updateSoundUI();
    lastFrame = performance.now();

    if (win) sfx.win();
    else sfx.lose();
  }

  /* ==========================================================================
     Effect helpers
     ========================================================================== */

  function addRing(x, y, maxR, color, life = 0.4, width = 2.5, r0 = 8) {
    G.rings.push({ x, y, r0, maxR, color, life, t: 0, width, dead: false });
    if (G.rings.length > 80) G.rings.splice(0, G.rings.length - 80);
  }

  function burst(x, y, color, count = 8, speed = 150, size = 2.5, life = 0.5, sparkChance = 0.28) {
    for (let i = 0; i < count; i++) {
      const angle = rand(0, TAU);
      const velocity = speed * rand(0.25, 1);
      G.particles.push({
        x, y,
        vx: Math.cos(angle) * velocity,
        vy: Math.sin(angle) * velocity,
        life: life * rand(0.55, 1),
        maxLife: life,
        size: size * rand(0.55, 1.25),
        color,
        drag: rand(1.8, 3.4),
        kind: Math.random() < sparkChance ? 'spark' : 'dot',
        dead: false,
      });
    }
    if (G.particles.length > MAX_PARTICLES) {
      G.particles.splice(0, G.particles.length - MAX_PARTICLES);
    }
  }

  function addText(x, y, text, color = '#d6f7ff', size = 12, life = 0.6) {
    G.texts.push({ x, y, text, color, size, life, maxLife: life, vy: -34, dead: false });
    if (G.texts.length > MAX_TEXTS) G.texts.splice(0, G.texts.length - MAX_TEXTS);
  }

  /* ==========================================================================
     Core gameplay: player actions
     ========================================================================== */

  function triggerDash() {
    if (G.state !== 'playing') return;
    const p = G.player;
    if (!p || p.dashCdLeft > 0 || p.hp <= 0) return;

    const input = getMoveInput();
    let dx;
    let dy;
    if (input.mag > 0.05) {
      dx = input.x / input.mag;
      dy = input.y / input.mag;
    } else {
      dx = Math.cos(p.aim);
      dy = Math.sin(p.aim);
    }

    p.dashDir.x = dx;
    p.dashDir.y = dy;
    p.dashTime = BASE.dashTime;
    p.dashCdLeft = BASE.dashCd * p.dashCdMult;
    p.invuln = Math.max(p.invuln, BASE.dashTime + 0.16);

    burst(p.x, p.y, '#7cecff', 10, 140, 2.4, 0.36, 0.1);
    addRing(p.x, p.y, 58, '#7cecff', 0.28, 2);
    sfx.dash();
  }

  function getNearestEnemies(count) {
    const p = G.player;
    const list = [];
    for (const enemy of G.enemies) {
      if (enemy.dead) continue;
      if (enemy.x < -enemy.r || enemy.x > W + enemy.r || enemy.y < -enemy.r || enemy.y > H + enemy.r) {
        continue;
      }
      const dx = enemy.x - p.x;
      const dy = enemy.y - p.y;
      // The boss gets target priority so adds cannot body-block the whole fight.
      const weight = enemy.type === 'boss' ? 0.62 : 1;
      list.push({ enemy, d: (dx * dx + dy * dy) * weight });
    }
    list.sort((a, b) => a.d - b.d);
    return list.slice(0, count).map((item) => item.enemy);
  }

  function firePlayer(targets) {
    const p = G.player;
    p.fireTimer = BASE.fireInterval / p.fireRateMult;

    for (let i = 0; i < p.shots; i++) {
      const target = targets[i % targets.length];
      let angle = Math.atan2(target.y - p.y, target.x - p.x) + rand(-0.012, 0.012);

      if (i >= targets.length) {
        const k = i - targets.length + 1;
        const direction = k % 2 === 1 ? 1 : -1;
        angle += direction * Math.ceil(k / 2) * 0.11;
      }

      const crit = Math.random() < p.crit;
      const damage = BASE.damage * p.damageMult * (crit ? BASE.critMult : 1);
      const speed = BASE.bulletSpeed;
      G.bullets.push({
        x: p.x + Math.cos(angle) * 18,
        y: p.y + Math.sin(angle) * 18,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        r: BASE.bulletRadius * (crit ? 1.1 : 1),
        damage,
        crit,
        pierceLeft: p.pierce,
        life: BASE.bulletLife,
        hit: new Set(),
        dead: false,
      });
    }

    burst(
      p.x + Math.cos(p.aim) * 19,
      p.y + Math.sin(p.aim) * 19,
      '#8df4ff',
      1,
      60,
      1.5,
      0.16,
      0
    );
    sfx.shoot();
  }

  function triggerEmp() {
    const p = G.player;
    const radius = p.empRadius;
    const damage = p.empDamage;

    G.shake = Math.max(G.shake, 4);
    addRing(p.x, p.y, radius, '#5fe8ff', 0.5, 3, 26);
    addRing(p.x, p.y, radius * 0.7, '#a6bcff', 0.36, 1.5, 18);
    sfx.emp();

    for (const enemy of G.enemies) {
      if (enemy.dead) continue;
      const dx = enemy.x - p.x;
      const dy = enemy.y - p.y;
      const distance = Math.hypot(dx, dy) || 1;
      if (distance > radius + enemy.r) continue;

      if (enemy.type !== 'boss') {
        const push = 120 + 220 * Math.max(0, 1 - distance / (radius + enemy.r));
        enemy.kx += (dx / distance) * push;
        enemy.ky += (dy / distance) * push;
      }
      damageEnemy(enemy, damage, false, true);
    }

    // EMP also wipes hostile projectiles inside its radius.
    for (const bullet of G.enemyBullets) {
      if (!bullet.dead && dist2(bullet.x, bullet.y, p.x, p.y) < radius * radius) {
        bullet.dead = true;
        burst(bullet.x, bullet.y, bullet.color, 2, 70, 1.7, 0.22, 0);
      }
    }
  }

  function updatePlayer(dt) {
    const p = G.player;

    p.ringAngle += dt * 1.6;
    if (p.invuln > 0) p.invuln = Math.max(0, p.invuln - dt);
    if (p.dashCdLeft > 0) p.dashCdLeft = Math.max(0, p.dashCdLeft - dt);
    if (p.fireTimer > 0) p.fireTimer = Math.max(0, p.fireTimer - dt);
    if (p.empTimer > 0) p.empTimer = Math.max(0, p.empTimer - dt);
    if (p.regen > 0 && p.hp > 0) p.hp = Math.min(p.maxHp, p.hp + p.regen * dt);

    const input = getMoveInput();
    p.moving = input.mag > 0.08;

    if (p.dashTime > 0) {
      p.dashTime = Math.max(0, p.dashTime - dt);
      p.x += p.dashDir.x * BASE.dashSpeed * dt;
      p.y += p.dashDir.y * BASE.dashSpeed * dt;
      p.invuln = Math.max(p.invuln, 0.05);

      G.particles.push({
        x: p.x + rand(-6, 6),
        y: p.y + rand(-6, 6),
        vx: -p.dashDir.x * rand(20, 70) + rand(-20, 20),
        vy: -p.dashDir.y * rand(20, 70) + rand(-20, 20),
        life: 0.28,
        maxLife: 0.28,
        size: rand(1.6, 3.1),
        color: '#a9f8ff',
        drag: 2.6,
        kind: 'spark',
        dead: false,
      });
    } else if (p.moving) {
      p.x += input.x * BASE.speed * p.speedMult * dt;
      p.y += input.y * BASE.speed * p.speedMult * dt;

      p.trailTimer -= dt;
      if (p.trailTimer <= 0) {
        p.trailTimer = 0.035;
        G.particles.push({
          x: p.x - Math.cos(p.aim) * 9 + rand(-3, 3),
          y: p.y - Math.sin(p.aim) * 9 + rand(-3, 3),
          vx: -input.x * 40 + rand(-18, 18),
          vy: -input.y * 40 + rand(-18, 18),
          life: 0.3,
          maxLife: 0.3,
          size: rand(1.3, 2.5),
          color: '#69eaff',
          drag: 2.2,
          kind: 'dot',
          dead: false,
        });
      }
    } else {
      p.trailTimer = 0;
    }

    p.x = clamp(p.x, 18, W - 18);
    p.y = clamp(p.y, 18, H - 18);

    // Auto-aim at the closest visible enemy, otherwise look where we move.
    const targetList = getNearestEnemies(Math.max(1, p.shots));
    const nearest = targetList[0];
    let desiredAim;
    if (nearest) {
      desiredAim = Math.atan2(nearest.y - p.y, nearest.x - p.x);
    } else if (p.moving) {
      desiredAim = Math.atan2(input.y, input.x);
    } else {
      desiredAim = p.aim;
    }
    p.aim = angleLerp(p.aim, desiredAim, 1 - Math.exp(-16 * dt));

    if (p.fireTimer <= 0 && targetList.length > 0) {
      firePlayer(targetList);
    }

    if (p.empTimer <= 0) {
      const radius = p.empRadius;
      let hasTarget = false;
      for (const enemy of G.enemies) {
        if (enemy.dead) continue;
        if (dist2(enemy.x, enemy.y, p.x, p.y) < (radius + enemy.r) * (radius + enemy.r)) {
          hasTarget = true;
          break;
        }
      }
      if (!hasTarget) {
        for (const bullet of G.enemyBullets) {
          if (!bullet.dead && dist2(bullet.x, bullet.y, p.x, p.y) < radius * radius) {
            hasTarget = true;
            break;
          }
        }
      }

      if (hasTarget) {
        triggerEmp();
        p.empTimer = BASE.empCd * p.empCdMult;
      } else {
        p.empTimer = 0.2;
      }
    }

    if (G.particles.length > MAX_PARTICLES) {
      G.particles.splice(0, G.particles.length - MAX_PARTICLES);
    }
  }

  /* ==========================================================================
     Spawning / enemy AI
     ========================================================================== */

  function pickEnemyType() {
    const t = G.time;
    const weights = {
      stalker: 60,
      darter: t >= 15 ? 22 : 0,
      bulwark: t >= 35 ? 10 : 0,
      spitter: t >= 55 ? 9 : 0,
    };
    if (t >= 90) {
      weights.stalker = 46;
      weights.darter = 25;
      weights.bulwark = 15;
      weights.spitter = 14;
    }
    if (t >= 110) {
      weights.stalker = 38;
      weights.darter = 27;
      weights.bulwark = 19;
      weights.spitter = 16;
    }

    let total = 0;
    for (const key in weights) total += weights[key];
    let roll = Math.random() * total;
    for (const key in weights) {
      roll -= weights[key];
      if (roll <= 0) return key;
    }
    return 'stalker';
  }

  function spawnEnemy(type) {
    const def = ENEMY_DEFS[type];
    const edge = randInt(0, 3);
    const gap = 34;
    let x;
    let y;

    if (edge === 0) {
      x = rand(0, W);
      y = -def.r - gap;
    } else if (edge === 1) {
      x = W + def.r + gap;
      y = rand(0, H);
    } else if (edge === 2) {
      x = rand(0, W);
      y = H + def.r + gap;
    } else {
      x = -def.r - gap;
      y = rand(0, H);
    }

    const t = Math.min(G.time, BOSS_TIME);
    const hpScale = 1 + Math.pow(t / BOSS_TIME, 1.15) * 1.4;
    const damageScale = 1 + t / 360;
    const speedScale = 1 + t / 600;

    const enemy = {
      type,
      def,
      x,
      y,
      r: def.r,
      hp: def.hp * hpScale,
      maxHp: def.hp * hpScale,
      speed: def.speed * speedScale * rand(0.94, 1.06),
      damage: def.damage * damageScale,
      shotDamage: (def.shotDamage || 0) * damageScale,
      xp: def.xp,
      score: def.score,
      angle: 0,
      seed: rand(TAU),
      hitFlash: 0,
      kx: 0,
      ky: 0,
      age: 0,
      fireCd: rand(1.2, 2.5),
      dead: false,
    };

    G.enemies.push(enemy);
    return enemy;
  }

  function spawnBoss() {
    if (G.bossSpawned) return;
    G.bossSpawned = true;

    const def = ENEMY_DEFS.boss;
    const enemy = {
      type: 'boss',
      def,
      x: W * 0.5,
      y: -def.r - 30,
      r: def.r,
      hp: def.hp,
      maxHp: def.hp,
      speed: def.speed,
      damage: def.damage,
      shotDamage: def.shotDamage,
      xp: 0,
      score: def.score,
      angle: Math.PI / 2,
      seed: rand(TAU),
      hitFlash: 0,
      kx: 0,
      ky: 0,
      age: 0,
      fireCd: 0,
      dead: false,
      phase: 1,
      ringCd: 0.6,
      fanCd: 1.6,
    };

    G.enemies.push(enemy);
    G.boss = enemy;

    // Boss arrival purge: ordinary enemies are consumed in the shockwave.
    // Their stardust still drops, so the arena is clear but nothing is wasted.
    for (const other of G.enemies) {
      if (other === enemy || other.dead) continue;
      other.dead = true;
      dropXp(other.x, other.y, other.xp);
      addRing(other.x, other.y, other.r * 2.4, other.def.color, 0.35, 2, other.r * 0.5);
      burst(other.x, other.y, other.def.color, 8, 240, 2.6, 0.55, 0.35);
    }
    for (const bullet of G.enemyBullets) {
      if (bullet.dead) continue;
      bullet.dead = true;
      burst(bullet.x, bullet.y, bullet.color, 2, 120, 1.8, 0.25, 0);
    }

    G.shake = Math.max(G.shake, 20);
    showToast('终焉核心降临 · 残余敌人已湮灭', 'danger', 3000);
    addRing(enemy.x, 26, 300, '#ff5375', 0.8, 4, 30);
    addRing(W * 0.5, H * 0.5, Math.max(W, H) * 0.72, '#ff6b8b', 0.75, 4, Math.min(W, H) * 0.12);
    burst(enemy.x, 22, '#ff5375', 24, 250, 4, 0.9, 0.35);
    sfx.bossSpawn();
  }

  function checkMilestones() {
    const t = G.time;
    const flags = G.flags;

    if (!flags.darter && t >= 15) {
      flags.darter = true;
      showToast('新敌人出现 · 疾行者', 'info', 1800);
    }
    if (!flags.bulwark && t >= 35) {
      flags.bulwark = true;
      showToast('新敌人出现 · 重装者', 'info', 1800);
    }
    if (!flags.spitter && t >= 55) {
      flags.spitter = true;
      showToast('新敌人出现 · 炮击者', 'info', 1800);
    }
    if (!flags.bossWarn && t >= BOSS_TIME - 10) {
      flags.bossWarn = true;
      showToast('警告：终焉核心将在 10 秒后降临', 'danger', 2600);
      sfx.warn();
    }
  }

  function spawnDirector(dt) {
    if (!G.bossSpawned && G.time >= BOSS_TIME) spawnBoss();

    G.spawnTimer -= dt;
    if (G.spawnTimer > 0) return;

    let alive = 0;
    for (const enemy of G.enemies) if (!enemy.dead) alive++;
    if (alive >= MAX_ENEMIES) {
      G.spawnTimer = 0.35;
      return;
    }

    let interval;
    let batch;

    if (G.boss && !G.boss.dead) {
      const phase = G.boss.phase || 1;
      interval = phase === 1 ? 3.2 : phase === 2 ? 2.7 : 2.3;
      batch = phase === 3 ? 3 : 2;
    } else {
      interval = Math.max(0.72, 1.3 - G.time * 0.0048);
      batch = 1 + Math.floor(G.time / 60);
    }

    G.spawnTimer = interval * rand(0.85, 1.15);
    for (let i = 0; i < batch; i++) {
      if (G.enemies.length >= MAX_ENEMIES) break;
      spawnEnemy(pickEnemyType());
    }
  }

  function updateBoss(enemy, dt, dx, dy, distance, ux, uy) {
    const def = enemy.def;
    const ratio = clamp(enemy.hp / enemy.maxHp, 0, 1);
    const phase = ratio > 0.66 ? 1 : ratio > 0.33 ? 2 : 3;

    if (phase > enemy.phase) {
      enemy.phase = phase;
      showToast(phase === 2 ? '终焉核心进入狂暴形态' : '终焉核心进入终焉形态', 'danger', 2200);
      sfx.bossPhase();
      G.shake = Math.max(G.shake, 14);
      addRing(enemy.x, enemy.y, Math.min(W, H) * 0.5, '#ff5b7d', 0.6, 4, 40);
      burst(enemy.x, enemy.y, '#ff6b8b', 34, 320, 4, 0.85, 0.35);
      enemy.ringCd = 0.7;
      enemy.fanCd = 1.0;
    }

    // Glide in quickly so the boss clears the top HUD before opening fire.
    const entering = enemy.age < 2.6;
    const moveSpeed = entering ? 108 : enemy.speed * (1 + (phase - 1) * 0.1);

    enemy.x += (ux * moveSpeed - uy * Math.sin(G.visual * 1.1) * 20) * dt;
    enemy.y += (uy * moveSpeed + ux * Math.sin(G.visual * 1.1) * 20) * dt;

    if (entering) return;

    enemy.ringCd -= dt;
    enemy.fanCd -= dt;

    const bulletScale = phase === 1 ? 1 : phase === 2 ? 1.1 : 1.2;
    const bulletDamage = enemy.shotDamage * bulletScale;

    if (enemy.ringCd <= 0) {
      const count = phase === 1 ? 12 : phase === 2 ? 16 : 20;
      const offset = G.visual * (phase === 3 ? 0.8 : 0.5);
      const speed = phase === 1 ? 180 : phase === 2 ? 195 : 210;
      for (let i = 0; i < count; i++) {
        const angle = offset + (i * TAU) / count;
        addEnemyBullet(
          enemy.x + Math.cos(angle) * enemy.r * 0.7,
          enemy.y + Math.sin(angle) * enemy.r * 0.7,
          angle,
          speed,
          bulletDamage,
          7,
          def.color
        );
      }
      enemy.ringCd = phase === 1 ? 2.7 : phase === 2 ? 2.2 : 1.65;
      addRing(enemy.x, enemy.y, enemy.r * 2.2, '#ff4f78', 0.35, 2.5, enemy.r);
      sfx.bossShot();
    }

    if (enemy.fanCd <= 0) {
      const count = phase === 1 ? 3 : 5;
      const baseAngle = Math.atan2(dy, dx);
      const speed = phase === 1 ? 280 : phase === 2 ? 310 : 330;
      const spread = 0.16;
      for (let i = 0; i < count; i++) {
        const angle = baseAngle + (i - (count - 1) / 2) * spread;
        addEnemyBullet(
          enemy.x + Math.cos(angle) * enemy.r * 0.8,
          enemy.y + Math.sin(angle) * enemy.r * 0.8,
          angle,
          speed,
          bulletDamage,
          6.5,
          '#ffa36b'
        );
      }
      enemy.fanCd = phase === 1 ? 2.5 : phase === 2 ? 2.0 : 1.45;
      sfx.bossShot();
    }
  }

  function updateEnemies(dt) {
    const p = G.player;

    for (const enemy of G.enemies) {
      if (enemy.dead) continue;

      enemy.age += dt;
      if (enemy.hitFlash > 0) enemy.hitFlash = Math.max(0, enemy.hitFlash - dt);

      const dx = p.x - enemy.x;
      const dy = p.y - enemy.y;
      const distance = Math.hypot(dx, dy) || 1;
      const ux = dx / distance;
      const uy = dy / distance;
      enemy.angle = Math.atan2(dy, dx);

      if (enemy.type === 'boss') {
        updateBoss(enemy, dt, dx, dy, distance, ux, uy);
      } else {
        let vx = 0;
        let vy = 0;

        if (enemy.type === 'stalker') {
          vx = ux * enemy.speed;
          vy = uy * enemy.speed;
        } else if (enemy.type === 'darter') {
          const wobble = Math.sin(G.time * 5.2 + enemy.seed) * 0.62;
          vx = ux * enemy.speed - uy * wobble * enemy.speed;
          vy = uy * enemy.speed + ux * wobble * enemy.speed;
        } else if (enemy.type === 'bulwark') {
          vx = ux * enemy.speed;
          vy = uy * enemy.speed;
        } else if (enemy.type === 'spitter') {
          let drive = 0;
          if (distance > 330) drive = 1;
          else if (distance < 240) drive = -1;
          const strafe = Math.sin(G.time * 1.3 + enemy.seed) * 0.5;
          const radial = drive * enemy.speed;
          const tangent = strafe * enemy.speed;
          vx = ux * radial - uy * tangent;
          vy = uy * radial + ux * tangent;

          enemy.fireCd -= dt;
          const visible = enemy.x > 0 && enemy.x < W && enemy.y > 0 && enemy.y < H;
          if (enemy.fireCd <= 0 && enemy.age > 0.8 && visible) {
            enemy.fireCd = rand(2.2, 2.9);
            const angle = enemy.angle + rand(-0.06, 0.06);
            addEnemyBullet(
              enemy.x + ux * enemy.r * 0.7,
              enemy.y + uy * enemy.r * 0.7,
              angle,
              235,
              enemy.shotDamage,
              6,
              enemy.def.color
            );
            addRing(enemy.x, enemy.y, enemy.r * 1.9, enemy.def.color, 0.22, 1.5, enemy.r * 0.4);
            sfx.spitter();
          }
        }

        enemy.x += (vx + enemy.kx) * dt;
        enemy.y += (vy + enemy.ky) * dt;
        const decay = Math.exp(-6.5 * dt);
        enemy.kx *= decay;
        enemy.ky *= decay;
      }

      // Contact with the player.
      if (p.hp > 0) {
        const cdx = p.x - enemy.x;
        const cdy = p.y - enemy.y;
        const reach = enemy.r + p.r - 4;
        if (cdx * cdx + cdy * cdy < reach * reach && p.invuln <= 0) {
          const length = Math.hypot(cdx, cdy) || 1;
          p.x = clamp(p.x + (cdx / length) * 26, 18, W - 18);
          p.y = clamp(p.y + (cdy / length) * 26, 18, H - 18);
          if (enemy.type !== 'boss') {
            enemy.kx -= (cdx / length) * 160;
            enemy.ky -= (cdy / length) * 160;
          }
          hurtPlayer(enemy.damage);
        }
      }
    }
  }

  /* ==========================================================================
     Combat resolution
     ========================================================================== */

  function damageEnemy(enemy, amount, crit = false, silent = false) {
    if (enemy.dead) return;
    enemy.hp -= amount;
    enemy.hitFlash = 0.07;

    if (!silent) {
      addText(
        enemy.x + rand(-6, 6),
        enemy.y - enemy.r - 10,
        crit ? `${Math.round(amount)}!` : String(Math.round(amount)),
        crit ? '#ffe36e' : '#d6f7ff',
        crit ? 16 : 11,
        crit ? 0.62 : 0.48
      );
    }

    if (enemy.hp <= 0) killEnemy(enemy);
  }

  function dropXp(x, y, total) {
    const parts = total >= 5 ? 2 : 1;
    const value = total / parts;
    for (let i = 0; i < parts; i++) {
      const color = value >= 5 ? '#c79bff' : value >= 3 ? '#6fe2ff' : '#78f5c0';
      G.orbs.push({
        type: 'xp',
        x: x + rand(-6, 6),
        y: y + rand(-6, 6),
        vx: rand(-34, 34),
        vy: rand(-34, 34),
        r: clamp(3.2 + value * 0.55, 3.6, 6.4),
        value,
        color,
        age: 0,
        pulled: false,
        speed: 0,
        seed: rand(TAU),
        dead: false,
      });
    }
  }

  function dropHeal(x, y) {
    G.orbs.push({
      type: 'heal',
      x: x + rand(-6, 6),
      y: y + rand(-6, 6),
      vx: rand(-26, 26),
      vy: rand(-26, 26),
      r: 8,
      value: 18,
      color: '#72f5b8',
      age: 0,
      pulled: false,
      speed: 0,
      seed: rand(TAU),
      dead: false,
    });
  }

  function killEnemy(enemy) {
    if (enemy.dead) return;
    enemy.dead = true;

    if (enemy.type === 'boss') {
      G.boss = null;
      G.bossDefeated = true;
      G.kills += 1;
      G.killScore += enemy.score;
      G.shake = Math.max(G.shake, 22);
      addRing(enemy.x, enemy.y, Math.max(W, H) * 0.7, '#ff6b8b', 0.9, 5, 30);
      addRing(enemy.x, enemy.y, 240, '#ffd166', 0.65, 3, 20);
      burst(enemy.x, enemy.y, '#ff6b8b', 70, 430, 4.6, 1.1, 0.5);
      burst(enemy.x, enemy.y, '#ffd166', 42, 300, 3.4, 0.9, 0.4);
      sfx.bossDie();
      return;
    }

    G.kills += 1;
    G.killScore += enemy.score;

    const def = enemy.def;
    const big = enemy.type === 'bulwark';
    burst(enemy.x, enemy.y, def.color, big ? 20 : 10, big ? 210 : 165, big ? 3.2 : 2.5, 0.55, 0.34);
    addRing(enemy.x, enemy.y, enemy.r * (big ? 3.2 : 2.2), def.color, 0.32, big ? 3 : 2, enemy.r * 0.5);

    dropXp(enemy.x, enemy.y, enemy.xp);
    const hpRatio = G.player.hp / G.player.maxHp;
    if (Math.random() < (hpRatio < 0.4 ? 0.1 : 0.04)) {
      dropHeal(enemy.x, enemy.y);
    }

    if (big) G.shake = Math.max(G.shake, 5);
    sfx.kill();
  }

  function updateBullets(dt) {
    for (const bullet of G.bullets) {
      if (bullet.dead) continue;

      bullet.x += bullet.vx * dt;
      bullet.y += bullet.vy * dt;
      bullet.life -= dt;

      if (
        bullet.life <= 0 ||
        bullet.x < -40 || bullet.x > W + 40 ||
        bullet.y < -40 || bullet.y > H + 40
      ) {
        bullet.dead = true;
        continue;
      }

      for (const enemy of G.enemies) {
        if (enemy.dead || bullet.hit.has(enemy)) continue;
        const radii = bullet.r + enemy.r;
        if (dist2(bullet.x, bullet.y, enemy.x, enemy.y) > radii * radii) continue;

        bullet.hit.add(enemy);
        damageEnemy(enemy, bullet.damage, bullet.crit);
        burst(bullet.x, bullet.y, bullet.crit ? '#ffe07a' : '#a9f7ff', 2, 90, 1.7, 0.24, 0.25);
        sfx.hit();

        if (bullet.pierceLeft <= 0) {
          bullet.dead = true;
          break;
        }
        bullet.pierceLeft -= 1;
      }
    }
  }

  function addEnemyBullet(x, y, angle, speed, damage, radius, color) {
    G.enemyBullets.push({
      x, y,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      r: radius,
      damage,
      color,
      life: 7,
      age: 0,
      dead: false,
    });
  }

  function updateEnemyBullets(dt) {
    const p = G.player;
    for (const bullet of G.enemyBullets) {
      if (bullet.dead) continue;

      bullet.x += bullet.vx * dt;
      bullet.y += bullet.vy * dt;
      bullet.age += dt;
      bullet.life -= dt;

      if (
        bullet.life <= 0 ||
        bullet.x < -60 || bullet.x > W + 60 ||
        bullet.y < -60 || bullet.y > H + 60
      ) {
        bullet.dead = true;
        continue;
      }

      const radii = bullet.r + p.r - 2;
      if (p.hp > 0 && dist2(bullet.x, bullet.y, p.x, p.y) < radii * radii) {
        bullet.dead = true;
        burst(bullet.x, bullet.y, bullet.color, 5, 110, 2, 0.3, 0.2);
        if (p.invuln <= 0) hurtPlayer(bullet.damage);
      }
    }
  }

  function hurtPlayer(amount) {
    if (G.state !== 'playing' || !G.player) return;
    const p = G.player;
    if (p.invuln > 0 || p.hp <= 0 || G.godMode) return;

    p.hp = Math.max(0, p.hp - amount);
    p.invuln = 0.8;
    G.shake = Math.max(G.shake, 12);
    G.hurtFlash = Math.min(1, G.hurtFlash + 0.85);

    addText(p.x + rand(-5, 5), p.y - 28, `-${Math.round(amount)}`, '#ff6b8b', 16, 0.7);
    burst(p.x, p.y, '#ff5d7a', 18, 200, 3, 0.5, 0.3);
    addRing(p.x, p.y, 88, '#ff5d7a', 0.36, 2.5, 14);
    sfx.hurt();

    // Give a tiny breather by clearing nearby projectiles.
    for (const bullet of G.enemyBullets) {
      if (!bullet.dead && dist2(bullet.x, bullet.y, p.x, p.y) < 112 * 112) {
        bullet.dead = true;
        burst(bullet.x, bullet.y, bullet.color, 2, 70, 1.6, 0.22, 0);
      }
    }
  }

  /* ==========================================================================
     Orbs / pickups
     ========================================================================== */

  function addXp(amount) {
    G.xp += amount;
    while (G.xp >= G.xpNext) {
      G.xp -= G.xpNext;
      G.level += 1;
      G.xpNext = xpForLevel(G.level);
      G.pendingLevels += 1;
    }
  }

  function collectOrb(orb) {
    orb.dead = true;
    const p = G.player;

    if (orb.type === 'heal') {
      const healed = Math.min(orb.value, p.maxHp - p.hp);
      p.hp = Math.min(p.maxHp, p.hp + orb.value);
      if (healed > 0) {
        addText(p.x, p.y - 30, `+${Math.round(healed)}`, '#8bffca', 14, 0.7);
      }
      addRing(p.x, p.y, 48, '#72f5b8', 0.34, 2, 10);
      burst(p.x, p.y, '#72f5b8', 10, 125, 2.6, 0.5, 0.1);
      sfx.heal();
    } else {
      addXp(orb.value * p.xpMult);
      burst(orb.x, orb.y, orb.color, 3, 80, 2, 0.28, 0);
      sfx.pickup();
    }
  }

  function updateOrbs(dt) {
    const p = G.player;

    for (const orb of G.orbs) {
      if (orb.dead) continue;

      orb.age += dt;
      orb.x += orb.vx * dt;
      orb.y += orb.vy * dt;
      const drift = Math.exp(-2.6 * dt);
      orb.vx *= drift;
      orb.vy *= drift;

      const dx = p.x - orb.x;
      const dy = p.y - orb.y;
      const distance = Math.hypot(dx, dy) || 1;
      if (distance < p.pickupRadius || orb.age > 10) orb.pulled = true;

      if (orb.pulled) {
        orb.speed = Math.min(orb.speed + 2100 * dt, 920);
        const step = Math.min(distance, orb.speed * dt);
        orb.x += (dx / distance) * step;
        orb.y += (dy / distance) * step;
      }

      if (dist2(orb.x, orb.y, p.x, p.y) < (orb.r + p.r + 8) * (orb.r + p.r + 8)) {
        collectOrb(orb);
      }
    }
  }

  /* ==========================================================================
     Visual effect updates
     ========================================================================== */

  function updateRings(dt) {
    for (const ring of G.rings) {
      ring.t += dt;
      if (ring.t >= ring.life) ring.dead = true;
    }
    G.rings = G.rings.filter((ring) => !ring.dead);
  }

  function updateParticles(dt) {
    for (const particle of G.particles) {
      particle.life -= dt;
      if (particle.life <= 0) {
        particle.dead = true;
        continue;
      }
      particle.x += particle.vx * dt;
      particle.y += particle.vy * dt;
      const drag = Math.exp(-particle.drag * dt);
      particle.vx *= drag;
      particle.vy *= drag;
    }
    G.particles = G.particles.filter((particle) => !particle.dead);
  }

  function updateTexts(dt) {
    for (const text of G.texts) {
      text.life -= dt;
      if (text.life <= 0) {
        text.dead = true;
        continue;
      }
      text.y += text.vy * dt;
      text.vy *= Math.exp(-1.6 * dt);
    }
    G.texts = G.texts.filter((text) => !text.dead);
  }

  /* ==========================================================================
     Main update loop
     ========================================================================== */

  function update(dt) {
    G.time += dt;
    G.hurtFlash = Math.max(0, G.hurtFlash - dt * 2.6);
    G.shake *= Math.exp(-6.5 * dt);
    if (G.shake < 0.06) G.shake = 0;

    updatePlayer(dt);
    updateEnemies(dt);
    updateBullets(dt);
    updateEnemyBullets(dt);
    updateOrbs(dt);
    updateRings(dt);
    updateParticles(dt);
    updateTexts(dt);

    checkMilestones();
    spawnDirector(dt);

    G.enemies = G.enemies.filter((enemy) => !enemy.dead);
    G.bullets = G.bullets.filter((bullet) => !bullet.dead);
    G.enemyBullets = G.enemyBullets.filter((bullet) => !bullet.dead);
    G.orbs = G.orbs.filter((orb) => !orb.dead);

    if (G.boss && G.boss.dead) G.boss = null;

    if (G.bossDefeated) {
      finishGame(true);
      return;
    }
    if (G.player.hp <= 0) {
      finishGame(false);
      return;
    }
    if (G.pendingLevels > 0) {
      openLevelUp();
    }
  }

  /* ==========================================================================
     Rendering: world objects
     ========================================================================== */

  function drawOrbs() {
    const time = G.visual;
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';

    for (const orb of G.orbs) {
      if (orb.dead) continue;
      const pulse = 0.88 + 0.12 * Math.sin(time * 4.2 + orb.seed);

      if (orb.type === 'heal') {
        ctx.globalAlpha = 0.2;
        ctx.fillStyle = orb.color;
        ctx.beginPath();
        ctx.arc(orb.x, orb.y, orb.r * 2.4, 0, TAU);
        ctx.fill();

        ctx.globalAlpha = 0.95;
        ctx.fillStyle = orb.color;
        const arm = orb.r * 0.34;
        const long = orb.r * 0.95;
        ctx.fillRect(orb.x - long, orb.y - arm, long * 2, arm * 2);
        ctx.fillRect(orb.x - arm, orb.y - long, arm * 2, long * 2);
        ctx.globalAlpha = 1;
        ctx.fillStyle = '#eafff5';
        ctx.fillRect(orb.x - orb.r * 0.55, orb.y - orb.r * 0.2, orb.r * 1.1, orb.r * 0.4);
        ctx.fillRect(orb.x - orb.r * 0.2, orb.y - orb.r * 0.55, orb.r * 0.4, orb.r * 1.1);
      } else {
        // Stardust is diamond-shaped and cool-toned so it never reads as a
        // round, warm-colored enemy bullet.
        ctx.globalAlpha = 0.22;
        ctx.fillStyle = orb.color;
        ctx.beginPath();
        ctx.arc(orb.x, orb.y, orb.r * 2.5 * pulse, 0, TAU);
        ctx.fill();

        const half = orb.r * pulse * 0.82;
        ctx.save();
        ctx.translate(orb.x, orb.y);
        ctx.rotate(Math.PI / 4);
        ctx.globalAlpha = 0.95;
        ctx.fillRect(-half, -half, half * 2, half * 2);
        ctx.globalAlpha = 1;
        ctx.fillStyle = '#f6fffb';
        const core = half * 0.33;
        ctx.fillRect(-core, -core, core * 2, core * 2);
        ctx.restore();
      }
    }

    ctx.restore();
  }

  function enemyBodyPath(enemy) {
    const r = enemy.r;
    ctx.beginPath();

    if (enemy.type === 'stalker') {
      ctx.moveTo(r * 1.15, 0);
      ctx.lineTo(0, -r * 0.9);
      ctx.lineTo(-r * 0.85, 0);
      ctx.lineTo(0, r * 0.9);
      ctx.closePath();
    } else if (enemy.type === 'darter') {
      ctx.moveTo(r * 1.35, 0);
      ctx.lineTo(-r * 0.7, -r * 0.95);
      ctx.lineTo(-r * 0.15, 0);
      ctx.lineTo(-r * 0.7, r * 0.95);
      ctx.closePath();
    } else if (enemy.type === 'bulwark') {
      for (let i = 0; i < 6; i++) {
        const angle = (i * TAU) / 6;
        const px = Math.cos(angle) * r;
        const py = Math.sin(angle) * r;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
    } else if (enemy.type === 'spitter') {
      ctx.arc(0, 0, r, 0, TAU);
    }
  }

  function drawEnemies() {
    const time = G.visual;
    ctx.save();

    for (const enemy of G.enemies) {
      if (enemy.dead) continue;

      if (enemy.type === 'boss') {
        drawBoss(enemy, time);
        continue;
      }

      const def = enemy.def;
      const flash = enemy.hitFlash > 0;
      const rotation = enemy.type === 'bulwark'
        ? time * 0.42 + enemy.seed
        : enemy.angle;

      ctx.save();
      ctx.translate(enemy.x, enemy.y);
      ctx.rotate(rotation);
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';

      // Soft outer glow via a wide translucent stroke (cheaper than shadowBlur).
      enemyBodyPath(enemy);
      ctx.strokeStyle = flash ? 'rgba(255,255,255,0.5)' : def.glow;
      ctx.lineWidth = 7;
      ctx.stroke();

      enemyBodyPath(enemy);
      ctx.fillStyle = flash ? 'rgba(255,255,255,0.38)' : 'rgba(7,11,27,0.9)';
      ctx.fill();
      ctx.strokeStyle = flash ? '#ffffff' : def.color;
      ctx.lineWidth = 2;
      ctx.stroke();

      if (!flash) {
        if (enemy.type === 'stalker') {
          ctx.beginPath();
          ctx.arc(enemy.r * 0.14, 0, enemy.r * 0.3, 0, TAU);
          ctx.fillStyle = def.color;
          ctx.fill();
          ctx.beginPath();
          ctx.arc(enemy.r * 0.14, 0, enemy.r * 0.12, 0, TAU);
          ctx.fillStyle = 'rgba(255,255,255,0.9)';
          ctx.fill();
        } else if (enemy.type === 'darter') {
          ctx.strokeStyle = def.bright;
          ctx.lineWidth = 1.3;
          ctx.beginPath();
          ctx.moveTo(enemy.r * 0.45, 0);
          ctx.lineTo(-enemy.r * 0.2, 0);
          ctx.moveTo(-enemy.r * 0.3, -enemy.r * 0.48);
          ctx.lineTo(-enemy.r * 0.08, -enemy.r * 0.16);
          ctx.moveTo(-enemy.r * 0.3, enemy.r * 0.48);
          ctx.lineTo(-enemy.r * 0.08, enemy.r * 0.16);
          ctx.stroke();
        } else if (enemy.type === 'bulwark') {
          ctx.beginPath();
          for (let i = 0; i < 6; i++) {
            const angle = (i * TAU) / 6;
            const px = Math.cos(angle) * enemy.r * 0.56;
            const py = Math.sin(angle) * enemy.r * 0.56;
            if (i === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          }
          ctx.closePath();
          ctx.strokeStyle = def.bright;
          ctx.lineWidth = 1.3;
          ctx.stroke();

          ctx.beginPath();
          ctx.arc(0, 0, enemy.r * 0.22, 0, TAU);
          ctx.fillStyle = def.color;
          ctx.fill();
          ctx.beginPath();
          ctx.arc(0, 0, enemy.r * 0.08, 0, TAU);
          ctx.fillStyle = 'rgba(255,255,255,0.9)';
          ctx.fill();
        } else if (enemy.type === 'spitter') {
          ctx.beginPath();
          ctx.arc(0, 0, enemy.r * 0.58, 0, TAU);
          ctx.strokeStyle = def.bright;
          ctx.lineWidth = 1.2;
          ctx.stroke();

          ctx.fillStyle = def.color;
          ctx.fillRect(enemy.r * 0.5, -enemy.r * 0.2, enemy.r * 0.72, enemy.r * 0.4);

          ctx.beginPath();
          ctx.arc(0, 0, enemy.r * 0.26, 0, TAU);
          ctx.fillStyle = def.color;
          ctx.fill();
          ctx.beginPath();
          ctx.arc(0, 0, enemy.r * 0.1, 0, TAU);
          ctx.fillStyle = 'rgba(255,255,255,0.9)';
          ctx.fill();
        }
      }

      ctx.restore();

      // Health bar for wounded regular enemies.
      if (enemy.hp < enemy.maxHp) {
        const width = Math.max(26, enemy.r * 2.2);
        const x = enemy.x - width / 2;
        const y = enemy.y - enemy.r - 12;
        const ratio = clamp(enemy.hp / enemy.maxHp, 0, 1);
        ctx.fillStyle = 'rgba(3,7,20,0.75)';
        ctx.fillRect(x, y, width, 3);
        ctx.fillStyle = def.color;
        ctx.fillRect(x, y, width * ratio, 3);
      }
    }

    ctx.restore();
  }

  function drawBoss(enemy, time) {
    const r = enemy.r;
    const flash = enemy.hitFlash > 0;

    ctx.save();
    ctx.translate(enemy.x, enemy.y);

    const aura = ctx.createRadialGradient(0, 0, r * 0.4, 0, 0, r * 2.7);
    aura.addColorStop(0, 'rgba(255,63,104,0.22)');
    aura.addColorStop(0.55, 'rgba(255,63,104,0.07)');
    aura.addColorStop(1, 'rgba(255,63,104,0)');
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(0, 0, r * 2.7, 0, TAU);
    ctx.fill();

    // Rotating dashed orbit.
    ctx.save();
    ctx.rotate(time * 0.25);
    ctx.setLineDash([10, 9]);
    ctx.lineWidth = 2;
    ctx.strokeStyle = 'rgba(255,90,130,0.38)';
    ctx.beginPath();
    ctx.arc(0, 0, r * 1.65, 0, TAU);
    ctx.stroke();
    ctx.restore();

    // Counter-rotating bright arcs.
    ctx.save();
    ctx.rotate(-time * 0.45);
    ctx.lineWidth = 3;
    ctx.lineCap = 'round';
    ctx.strokeStyle = 'rgba(255,180,120,0.5)';
    ctx.beginPath();
    ctx.arc(0, 0, r * 1.85, 0.2, 1.1);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(0, 0, r * 1.85, Math.PI + 0.2, Math.PI + 1.1);
    ctx.stroke();
    ctx.restore();

    const hexPath = (radius) => {
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const angle = (i * TAU) / 6;
        const px = Math.cos(angle) * radius;
        const py = Math.sin(angle) * radius;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
    };

    ctx.save();
    ctx.rotate(time * 0.15);
    ctx.lineJoin = 'round';

    hexPath(r);
    ctx.strokeStyle = 'rgba(255,79,120,0.2)';
    ctx.lineWidth = 10;
    ctx.stroke();

    hexPath(r);
    ctx.fillStyle = flash ? 'rgba(255,255,255,0.32)' : 'rgba(29,6,20,0.94)';
    ctx.fill();
    ctx.strokeStyle = flash ? '#ffffff' : '#ff5577';
    ctx.lineWidth = 2.6;
    ctx.stroke();

    hexPath(r * 0.58);
    ctx.strokeStyle = flash ? 'rgba(255,255,255,0.85)' : 'rgba(255,155,120,0.78)';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // Vertex nodes.
    if (!flash) {
      for (let i = 0; i < 6; i++) {
        const angle = (i * TAU) / 6;
        ctx.beginPath();
        ctx.arc(Math.cos(angle) * r * 0.86, Math.sin(angle) * r * 0.86, 2.4, 0, TAU);
        ctx.fillStyle = '#ffd0a8';
        ctx.fill();
      }
    }
    ctx.restore();

    // Core.
    const pulse = 1 + 0.06 * Math.sin(time * 5);
    const core = ctx.createRadialGradient(0, 0, 0, 0, 0, r * 0.55 * pulse);
    core.addColorStop(0, '#ffffff');
    core.addColorStop(0.28, '#ffd0b8');
    core.addColorStop(0.66, '#ff4268');
    core.addColorStop(1, 'rgba(255,30,80,0)');
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.55 * pulse, 0, TAU);
    ctx.fill();

    ctx.restore();
  }

  function drawPlayer() {
    const p = G.player;
    if (!p) return;

    const time = G.visual;
    ctx.save();
    ctx.translate(p.x, p.y);

    const blink = p.invuln > 0 && p.hp > 0 ? 0.72 + 0.28 * Math.sin(time * 38) : 1;

    const aura = ctx.createRadialGradient(0, 0, 4, 0, 0, 46);
    aura.addColorStop(0, 'rgba(94,242,255,0.22)');
    aura.addColorStop(0.55, 'rgba(94,242,255,0.07)');
    aura.addColorStop(1, 'rgba(94,242,255,0)');
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(0, 0, 46, 0, TAU);
    ctx.fill();

    ctx.globalAlpha = blink;

    // Orbiting rings.
    ctx.save();
    ctx.rotate(p.ringAngle);
    ctx.lineCap = 'round';
    ctx.lineWidth = 2;
    ctx.strokeStyle = 'rgba(94,242,255,0.52)';
    ctx.beginPath();
    ctx.arc(0, 0, 27, 0.12, 1.28);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(0, 0, 27, Math.PI + 0.12, Math.PI + 1.28);
    ctx.stroke();

    ctx.lineWidth = 1.5;
    ctx.strokeStyle = 'rgba(255,79,163,0.52)';
    ctx.beginPath();
    ctx.arc(0, 0, 32, 0.65, 1.35);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(0, 0, 32, Math.PI + 0.65, Math.PI + 1.35);
    ctx.stroke();
    ctx.restore();

    // Ship, facing current aim.
    ctx.save();
    ctx.rotate(p.aim);

    if (p.moving || p.dashTime > 0) {
      const flame = 8 + Math.sin(time * 30) * 2 + (p.dashTime > 0 ? 11 : 0);
      const flameGrad = ctx.createLinearGradient(-12, 0, -12 - flame, 0);
      flameGrad.addColorStop(0, 'rgba(120,244,255,0.9)');
      flameGrad.addColorStop(1, 'rgba(94,242,255,0)');
      ctx.fillStyle = flameGrad;
      ctx.beginPath();
      ctx.moveTo(-11, -5);
      ctx.lineTo(-11 - flame, 0);
      ctx.lineTo(-11, 5);
      ctx.closePath();
      ctx.fill();
    }

    const shipPath = () => {
      ctx.beginPath();
      ctx.moveTo(20, 0);
      ctx.lineTo(-11, -12);
      ctx.lineTo(-6, 0);
      ctx.lineTo(-11, 12);
      ctx.closePath();
    };

    ctx.lineJoin = 'round';
    shipPath();
    ctx.strokeStyle = 'rgba(94,242,255,0.22)';
    ctx.lineWidth = 7;
    ctx.stroke();

    const bodyGrad = ctx.createLinearGradient(-12, 0, 20, 0);
    bodyGrad.addColorStop(0, 'rgba(10,34,64,0.95)');
    bodyGrad.addColorStop(0.6, 'rgba(20,82,118,0.96)');
    bodyGrad.addColorStop(1, 'rgba(126,246,255,0.96)');
    shipPath();
    ctx.fillStyle = bodyGrad;
    ctx.fill();
    shipPath();
    ctx.strokeStyle = p.dashTime > 0 ? '#ffffff' : '#8df5ff';
    ctx.lineWidth = 2.2;
    ctx.stroke();

    ctx.strokeStyle = 'rgba(255,255,255,0.35)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(10, 0);
    ctx.lineTo(-5, 0);
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(-1, 0, 4.2, 0, TAU);
    ctx.fillStyle = '#eaffff';
    ctx.fill();
    ctx.beginPath();
    ctx.arc(-1, 0, 7.5, 0, TAU);
    ctx.strokeStyle = 'rgba(94,242,255,0.4)';
    ctx.lineWidth = 1.2;
    ctx.stroke();

    ctx.restore();
    ctx.restore();
  }

  function drawBullets() {
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.lineCap = 'round';

    for (const bullet of G.bullets) {
      if (bullet.dead) continue;
      const rgb = bullet.crit ? '255,226,120' : '110,244,255';
      const tailX = bullet.x - bullet.vx * 0.022;
      const tailY = bullet.y - bullet.vy * 0.022;

      ctx.strokeStyle = `rgba(${rgb},0.55)`;
      ctx.lineWidth = bullet.r * 1.5;
      ctx.beginPath();
      ctx.moveTo(tailX, tailY);
      ctx.lineTo(bullet.x, bullet.y);
      ctx.stroke();

      ctx.fillStyle = `rgba(${rgb},0.95)`;
      ctx.beginPath();
      ctx.arc(bullet.x, bullet.y, bullet.r, 0, TAU);
      ctx.fill();

      ctx.fillStyle = 'rgba(255,255,255,0.86)';
      ctx.beginPath();
      ctx.arc(bullet.x, bullet.y, bullet.r * 0.4, 0, TAU);
      ctx.fill();
    }

    ctx.restore();
  }

  function drawEnemyBullets() {
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.lineCap = 'round';

    for (const bullet of G.enemyBullets) {
      if (bullet.dead) continue;

      ctx.globalAlpha = 0.32;
      ctx.strokeStyle = bullet.color;
      ctx.lineWidth = bullet.r * 1.3;
      ctx.beginPath();
      ctx.moveTo(bullet.x - bullet.vx * 0.02, bullet.y - bullet.vy * 0.02);
      ctx.lineTo(bullet.x, bullet.y);
      ctx.stroke();

      ctx.globalAlpha = 0.2;
      ctx.fillStyle = bullet.color;
      ctx.beginPath();
      ctx.arc(bullet.x, bullet.y, bullet.r * 2.15, 0, TAU);
      ctx.fill();

      ctx.globalAlpha = 0.95;
      ctx.beginPath();
      ctx.arc(bullet.x, bullet.y, bullet.r, 0, TAU);
      ctx.fill();

      ctx.globalAlpha = 1;
      ctx.fillStyle = '#fff7f0';
      ctx.beginPath();
      ctx.arc(bullet.x, bullet.y, bullet.r * 0.38, 0, TAU);
      ctx.fill();
    }

    ctx.restore();
  }

  function drawRings() {
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';

    for (const ring of G.rings) {
      const k = clamp(ring.t / ring.life, 0, 1);
      const eased = 1 - Math.pow(1 - k, 3);
      const radius = lerp(ring.r0, ring.maxR, eased);
      ctx.globalAlpha = (1 - k) * 0.9;
      ctx.strokeStyle = ring.color;
      ctx.lineWidth = Math.max(0.6, ring.width * (1 - k * 0.45));
      ctx.beginPath();
      ctx.arc(ring.x, ring.y, radius, 0, TAU);
      ctx.stroke();
    }

    ctx.restore();
  }

  function drawParticles() {
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.lineCap = 'round';

    for (const particle of G.particles) {
      if (particle.dead) continue;
      const alpha = clamp(particle.life / particle.maxLife, 0, 1);
      ctx.globalAlpha = alpha;
      if (particle.kind === 'spark') {
        ctx.strokeStyle = particle.color;
        ctx.lineWidth = Math.max(0.7, particle.size * 0.7);
        ctx.beginPath();
        ctx.moveTo(particle.x, particle.y);
        ctx.lineTo(particle.x - particle.vx * 0.026, particle.y - particle.vy * 0.026);
        ctx.stroke();
      } else {
        ctx.fillStyle = particle.color;
        ctx.beginPath();
        ctx.arc(particle.x, particle.y, Math.max(0.4, particle.size * (0.5 + alpha * 0.5)), 0, TAU);
        ctx.fill();
      }
    }

    ctx.restore();
  }

  function drawTexts() {
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';

    for (const text of G.texts) {
      if (text.dead) continue;
      const alpha = clamp(text.life / text.maxLife, 0, 1);
      ctx.globalAlpha = Math.min(1, alpha * 1.4);
      ctx.font = `700 ${text.size}px "Bahnschrift", "Segoe UI", "Microsoft YaHei", sans-serif`;
      ctx.lineWidth = 3;
      ctx.strokeStyle = 'rgba(2,6,18,0.7)';
      ctx.strokeText(text.text, text.x, text.y);
      ctx.fillStyle = text.color;
      ctx.fillText(text.text, text.x, text.y);
    }

    ctx.restore();
  }

  function drawLowHpOverlay() {
    const p = G.player;
    if (!p || p.hp <= 0 || G.state !== 'playing') return;
    const ratio = p.hp / p.maxHp;
    if (ratio >= 0.32) return;

    const pulse = 0.5 + 0.5 * Math.sin(G.visual * 5.5);
    const alpha = ((0.32 - ratio) / 0.32) * (0.15 + 0.11 * pulse);
    const inner = Math.min(W, H) * 0.3;
    const outer = Math.max(W, H) * 0.74;
    const grad = ctx.createRadialGradient(W / 2, H / 2, inner, W / 2, H / 2, outer);
    grad.addColorStop(0, 'rgba(255,30,72,0)');
    grad.addColorStop(1, `rgba(255,30,72,${alpha.toFixed(3)})`);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);
  }

  function drawHurtOverlay() {
    if (G.hurtFlash <= 0.01) return;
    ctx.fillStyle = `rgba(255,36,82,${(G.hurtFlash * 0.24).toFixed(3)})`;
    ctx.fillRect(0, 0, W, H);

    const grad = ctx.createRadialGradient(
      W / 2, H / 2, Math.min(W, H) * 0.25,
      W / 2, H / 2, Math.max(W, H) * 0.74
    );
    grad.addColorStop(0, 'rgba(255,30,70,0)');
    grad.addColorStop(1, `rgba(255,30,70,${(G.hurtFlash * 0.34).toFixed(3)})`);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);
  }

  function drawTouchStick() {
    if (!stick.active || G.state !== 'playing') return;

    ctx.save();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = 'rgba(150,235,255,0.4)';
    ctx.fillStyle = 'rgba(8,22,48,0.28)';
    ctx.beginPath();
    ctx.arc(stick.ox, stick.oy, 54, 0, TAU);
    ctx.fill();
    ctx.stroke();

    const knobX = stick.ox + stick.x * 42;
    const knobY = stick.oy + stick.y * 42;
    ctx.fillStyle = 'rgba(94,242,255,0.26)';
    ctx.strokeStyle = 'rgba(182,248,255,0.78)';
    ctx.beginPath();
    ctx.arc(knobX, knobY, 22, 0, TAU);
    ctx.fill();
    ctx.stroke();

    ctx.restore();
  }

  function render() {
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    renderBackground();

    const shake = reducedMotion ? G.shake * 0.22 : G.shake;
    const shakeX = (Math.random() * 2 - 1) * shake;
    const shakeY = (Math.random() * 2 - 1) * shake;

    ctx.save();
    ctx.translate(shakeX, shakeY);

    drawOrbs();
    drawEnemies();
    drawPlayer();
    drawEnemyBullets();
    drawBullets();
    drawRings();
    drawParticles();
    drawTexts();

    ctx.restore();

    drawLowHpOverlay();
    drawHurtOverlay();
    drawTouchStick();
  }

  /* ==========================================================================
     HUD update
     ========================================================================== */

  function updateHud() {
    const p = G.player;
    if (!p) return;

    const time = Math.floor(G.time);
    const liveScore = G.killScore + (G.level - 1) * 100 + time * 5;

    setText(el.score, fmtScore(liveScore));
    setText(el.kills, String(G.kills));
    setText(el.time, fmtTime(time));
    setText(el.objective, G.bossSpawned ? '目标：击败终焉核心' : '目标：存活至 02:00');
    setText(el.level, String(G.level));

    setText(el.hpText, `${Math.max(0, Math.ceil(p.hp))} / ${Math.round(p.maxHp)}`);
    setWidth(el.hpFill, p.hp / p.maxHp);
    el.hpBar.classList.toggle('low', p.hp / p.maxHp < 0.3);
    setWidth(el.xpFill, G.xp / G.xpNext);

    if (G.boss && !G.boss.dead) {
      el.bossBar.classList.remove('hidden');
      setWidth(el.bossFill, G.boss.hp / G.boss.maxHp);
    } else {
      el.bossBar.classList.add('hidden');
    }

    const currentCooldown = BASE.dashCd * p.dashCdMult;
    const dashFraction = p.dashCdLeft <= 0
      ? 1
      : clamp(1 - p.dashCdLeft / currentCooldown, 0, 1);
    const degrees = Math.round(dashFraction * 360);
    if (el.dashRing._deg !== degrees) {
      el.dashRing._deg = degrees;
      el.dashRing.style.background = `conic-gradient(#5ef2ff ${degrees}deg, rgba(120,170,220,0.14) 0)`;
    }
    el.btnDash.classList.toggle('ready', dashFraction >= 1);
  }

  /* ==========================================================================
     Event wiring
     ========================================================================== */

  function setupPointerControls() {
    const maxDistance = 54;

    canvas.addEventListener('pointerdown', (event) => {
      if (event.pointerType === 'mouse' || G.state !== 'playing' || stick.active) return;
      stick.active = true;
      stick.id = event.pointerId;
      stick.ox = event.clientX;
      stick.oy = event.clientY;
      stick.x = 0;
      stick.y = 0;
      try {
        canvas.setPointerCapture(event.pointerId);
      } catch (error) {
        /* pointer capture can be unavailable on old engines */
      }
      event.preventDefault();
    });

    canvas.addEventListener('pointermove', (event) => {
      if (!stick.active || event.pointerId !== stick.id) return;
      const dx = event.clientX - stick.ox;
      const dy = event.clientY - stick.oy;
      const length = Math.hypot(dx, dy);
      if (length < 0.001) {
        stick.x = 0;
        stick.y = 0;
      } else {
        const magnitude = Math.min(1, length / maxDistance);
        stick.x = (dx / length) * magnitude;
        stick.y = (dy / length) * magnitude;
      }
      event.preventDefault();
    });

    const endPointer = (event) => {
      if (event.pointerId !== stick.id) return;
      resetStick();
    };
    canvas.addEventListener('pointerup', endPointer);
    canvas.addEventListener('pointercancel', endPointer);
    canvas.addEventListener('lostpointercapture', endPointer);
    canvas.addEventListener('contextmenu', (event) => event.preventDefault());
  }

  function setupKeyboard() {
    window.addEventListener('keydown', (event) => {
      const code = event.code;
      const target = event.target;
      const onButton = target instanceof Element && !!target.closest('button');
      const isActivation = code === 'Enter' || code === 'NumpadEnter' || code === 'Space';

      // Let focused buttons receive their native Enter/Space activation.
      if (onButton && isActivation) return;

      if (MOVE_CODES.has(code) || code === 'Space') event.preventDefault();
      if (event.repeat) return;

      keys.add(code);

      if (code === 'KeyM') {
        toggleSound();
        return;
      }

      if (G.state === 'menu') {
        if (code === 'Enter' || code === 'NumpadEnter') {
          event.preventDefault();
          startGame();
        }
        return;
      }

      if (G.state === 'levelup') {
        if (code === 'Digit1' || code === 'Numpad1') chooseUpgrade(0);
        else if (code === 'Digit2' || code === 'Numpad2') chooseUpgrade(1);
        else if (code === 'Digit3' || code === 'Numpad3') chooseUpgrade(2);
        return;
      }

      if (G.state === 'paused') {
        if (code === 'KeyP' || code === 'Escape' || code === 'Enter' || code === 'NumpadEnter') {
          event.preventDefault();
          resumeGame();
        }
        return;
      }

      if (G.state === 'over') {
        if (code === 'Enter' || code === 'NumpadEnter') {
          event.preventDefault();
          startGame();
        } else if (code === 'Escape') {
          event.preventDefault();
          showMenu();
        }
        return;
      }

      // Playing.
      if (code === 'Space' || code === 'ShiftLeft' || code === 'ShiftRight') {
        event.preventDefault();
        triggerDash();
      } else if (code === 'KeyP' || code === 'Escape') {
        event.preventDefault();
        pauseGame();
      }
    });

    window.addEventListener('keyup', (event) => {
      keys.delete(event.code);
    });

    window.addEventListener('blur', () => {
      keys.clear();
      resetStick();
      if (G.state === 'playing') pauseGame();
    });

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        keys.clear();
        resetStick();
        if (G.state === 'playing') pauseGame();
      }
    });
  }

  function setupButtons() {
    bindButton(el.btnStart, startGame, true);
    bindButton(el.btnAgain, startGame, true);
    bindButton(el.btnRestart, startGame, true);
    bindButton(el.btnResume, resumeGame);
    bindButton(el.btnPauseMenu, showMenu);
    bindButton(el.btnResultMenu, showMenu);
    bindButton(el.btnPause, pauseGame);
    bindButton(el.btnSound, toggleSound);
    bindButton(el.btnSoundMenu, toggleSound);
    bindButton(el.btnDash, triggerDash, true);

    el.cards.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-index]');
      if (!button) return;
      audio.unlock();
      chooseUpgrade(Number(button.dataset.index));
    });
  }

  /* ==========================================================================
     Debug helpers (only exposed when the page is opened with ?debug)
     ========================================================================== */

  function exposeDebug() {
    if (!new URLSearchParams(window.location.search).has('debug')) return;

    window.NeonCore = {
      getState() {
        const p = G.player;
        return {
          state: G.state,
          time: G.time,
          level: G.level,
          xp: G.xp,
          xpNext: G.xpNext,
          pendingLevels: G.pendingLevels,
          kills: G.kills,
          killScore: G.killScore,
          liveScore: G.killScore + (G.level - 1) * 100 + Math.floor(G.time) * 5,
          hp: p ? p.hp : null,
          maxHp: p ? p.maxHp : null,
          px: p ? p.x : null,
          py: p ? p.y : null,
          enemies: G.enemies.filter((e) => !e.dead).length,
          bullets: G.bullets.length,
          enemyBullets: G.enemyBullets.filter((b) => !b.dead).length,
          orbs: G.orbs.filter((o) => !o.dead).length,
          bossSpawned: G.bossSpawned,
          bossDefeated: G.bossDefeated,
          bossHp: G.boss ? G.boss.hp : null,
          bossMaxHp: G.boss ? G.boss.maxHp : null,
          bossPhase: G.boss ? G.boss.phase : null,
          finalScore: G.finalScore,
          resultWin: G.resultWin,
          upgradeLevels: { ...G.upgradeLevels },
          best: G.best,
          particles: G.particles.length,
          texts: G.texts.length,
        };
      },
      getEnemies() {
        return G.enemies
          .filter((e) => !e.dead)
          .map((e) => ({
            type: e.type,
            x: e.x,
            y: e.y,
            r: e.r,
            hp: e.hp,
            maxHp: e.maxHp,
            kx: e.kx,
            ky: e.ky,
            phase: e.phase || 0,
          }));
      },
      getEnemyBullets() {
        return G.enemyBullets
          .filter((b) => !b.dead)
          .map((b) => ({ x: b.x, y: b.y, vx: b.vx, vy: b.vy, r: b.r }));
      },
      getOrbs() {
        return G.orbs
          .filter((o) => !o.dead)
          .map((o) => ({ x: o.x, y: o.y, type: o.type, value: o.value }));
      },
      getOptions() {
        return G.currentOptions.map((u) => u.id);
      },
      addXp(amount) {
        if (G.state === 'playing') addXp(Number(amount) || 0);
      },
      setTime(seconds) {
        G.time = Math.max(0, Number(seconds) || 0);
      },
      spawnBoss() {
        if (G.state === 'playing' && !G.bossSpawned) {
          G.time = Math.max(G.time, BOSS_TIME);
          spawnBoss();
        }
      },
      setBossHp(value) {
        if (G.boss) G.boss.hp = clamp(Number(value) || 0, 1, G.boss.maxHp);
      },
      killBoss() {
        if (G.boss) damageEnemy(G.boss, 1e9, false, true);
      },
      hurt(amount) {
        if (G.player) {
          G.player.invuln = 0;
          hurtPlayer(Number(amount) || 0);
        }
      },
      killPlayer() {
        if (G.player) {
          G.player.invuln = 0;
          hurtPlayer(1e9);
        }
      },
      setGod(value) {
        G.godMode = !!value;
      },
      giveUpgrade(id) {
        const upgrade = UPGRADE_DEFS.find((u) => u.id === id);
        if (upgrade && G.player) {
          upgrade.apply(G.player);
          G.upgradeLevels[id] = (G.upgradeLevels[id] || 0) + 1;
          refreshChips();
          updateHud();
        }
      },
      finish(win) {
        finishGame(!!win);
      },
    };
  }

  /* ==========================================================================
     Main loop / boot
     ========================================================================== */

  function frame(now) {
    const elapsed = (now - lastFrame) / 1000;
    lastFrame = now;
    const dt = clamp(Number.isFinite(elapsed) ? elapsed : 0, 0, 0.05);

    if (G.state === 'playing') {
      G.visual += dt;
      update(dt);
    } else if (G.state === 'menu') {
      G.visual += dt;
    }

    render();
    updateHud();
    window.requestAnimationFrame(frame);
  }

  function boot() {
    window.addEventListener('resize', resize);
    window.addEventListener('orientationchange', resize);
    resize();
    setupPointerControls();
    setupKeyboard();
    setupButtons();
    updateSoundUI();
    exposeDebug();
    showMenu();
    window.requestAnimationFrame(frame);
  }

  boot();
})();
