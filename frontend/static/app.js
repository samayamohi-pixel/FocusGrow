// ══════════════════════════ STARS ══════════════════════════
const canvas = document.getElementById('star-canvas');
const ctx = canvas.getContext('2d');
let stars = [];
function resizeCanvas() { canvas.width = window.innerWidth; canvas.height = window.innerHeight; }
function createStars() {
  stars = [];
  const count = Math.floor((canvas.width * canvas.height) / 3000);
  for (let i = 0; i < count; i++) {
    stars.push({ x: Math.random()*canvas.width, y: Math.random()*canvas.height, r: Math.random()*1.5+0.3, alpha: Math.random(), speed: Math.random()*0.005+0.002, phase: Math.random()*Math.PI*2 });
  }
}
let shooters = [];
function createShooter() { shooters.push({ x: Math.random()*canvas.width, y: Math.random()*canvas.height*0.5, len: Math.random()*80+40, speed: Math.random()*6+4, alpha: 1, angle: Math.PI/4+(Math.random()-0.5)*0.3 }); }
let t = 0;
function animateStars() {
  t += 0.01;
  ctx.clearRect(0,0,canvas.width,canvas.height);
  const grad = ctx.createRadialGradient(canvas.width/2,0,0,canvas.width/2,canvas.height,canvas.height);
  grad.addColorStop(0,'rgba(10,15,30,0.8)'); grad.addColorStop(1,'rgba(4,6,12,0.95)');
  ctx.fillStyle = grad; ctx.fillRect(0,0,canvas.width,canvas.height);
  stars.forEach(s => {
    s.alpha = 0.4+0.6*Math.abs(Math.sin(t*s.speed+s.phase));
    ctx.beginPath(); ctx.arc(s.x,s.y,s.r,0,Math.PI*2);
    ctx.fillStyle = `rgba(255,255,255,${s.alpha})`; ctx.fill();
  });
  shooters = shooters.filter(sh => sh.alpha > 0.01);
  shooters.forEach(sh => {
    ctx.save(); ctx.translate(sh.x,sh.y); ctx.rotate(sh.angle);
    const g = ctx.createLinearGradient(0,0,sh.len,0);
    g.addColorStop(0,`rgba(255,255,255,${sh.alpha})`); g.addColorStop(1,'transparent');
    ctx.strokeStyle = g; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(sh.len,0); ctx.stroke(); ctx.restore();
    sh.x += Math.cos(sh.angle)*sh.speed; sh.y += Math.sin(sh.angle)*sh.speed; sh.alpha -= 0.015;
  });
  requestAnimationFrame(animateStars);
}
setInterval(() => { if (Math.random() < 0.4) createShooter(); }, 3000);
resizeCanvas(); createStars(); animateStars();
window.addEventListener('resize', () => { resizeCanvas(); createStars(); });

// ══════════════════════════ STATE ══════════════════════════
function _generateSessionId() {
  if (window.crypto && typeof window.crypto.randomUUID === 'function') {
    return 'session_' + window.crypto.randomUUID();
  }
  const bytes = new Uint8Array(12);
  if (window.crypto && typeof window.crypto.getRandomValues === 'function') {
    window.crypto.getRandomValues(bytes);
    return 'session_' + Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
  }
  return 'session_' + Date.now() + '_' + Math.random().toString(36).slice(2, 10);
}

let userData = { userId: null, name: '', age: 0, hp: 100, xp: 0 };
let currentStep = 1;
let taskTab = 'static';
let currentPenaltyTask = null;  // add this line
let timerInterval = null;
let timerSeconds = 25 * 60;
let timerRunning = false;
let timerDuration = 25 * 60;
let currentTaskName = '';
let chatSessionId = _generateSessionId(); // cryptographically random per page load
let timerStartedAt = null; // track when timer started for distraction detection
let challengeDay = 5;
let challengeHabit = 'Read 20 pages';
let tasksDone = 0;

// Distraction tracking state
let focusModeActive = false;
let distractionCount = 0;
let distractionLog = [];
let tabSwitchTime = null;
let currentBreakTask = null;
let breakTaskTimerInterval = null;
let learnings = [
  { text: 'Learned about neural networks and backpropagation', cat: 'Mental', color: '#6366f1', nudge: 'Keep feeding that curious mind!' },
  { text: 'Had a great study session with friends', cat: 'Social', color: '#3b82f6', nudge: 'Connection fuels growth.' },
  { text: 'Completed 45 min workout, felt energized', cat: 'Physical', color: '#22c55e', nudge: 'Your body thanks you.' },
];

// ══════════════════════════ NAVIGATION ══════════════════════════
function showPage(pageId, btn) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(b => b.classList.remove('active'));
  document.getElementById('page-' + pageId).classList.add('active');
  if (btn) btn.classList.add('active');
}

// ══════════════════════════ ONBOARDING ══════════════════════════
function nextStep(step) {
  if (step === 1) {
    const name = document.getElementById('ob-name').value.trim();
    const age = document.getElementById('ob-age').value;
    if (!name || !age) { showToast('Please fill in your name and age ✨'); return; }
    userData.name = name; userData.age = age;
  }
  if (step === 2) {
    if (!document.getElementById('ob-profession').value || !document.getElementById('ob-interest').value) {
      showToast('Please select your profession and interest 🎯'); return;
    }
  }
  document.getElementById('step-' + step).classList.remove('active');
  document.getElementById('dot-' + step).classList.remove('active');
  document.getElementById('dot-' + step).classList.add('done');
  currentStep = step + 1;
  document.getElementById('step-' + currentStep).classList.add('active');
  document.getElementById('dot-' + currentStep).classList.add('active');
}

function toggleChip(el) { el.classList.toggle('selected'); }

/*function completeOnboarding() {
  document.getElementById('user-name-display').textContent = userData.name;
  document.getElementById('page-onboarding').classList.remove('active');
  document.getElementById('page-home').classList.add('active');
  document.querySelector('nav').style.display = 'flex';
  showToast('Welcome, ' + userData.name + '! 🌱 Let\'s grow!', 'green');
  updateGreeting();
}*/
function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function getAuthToken() {
  try { return localStorage.getItem('focusgrow_token') || ''; } catch { return ''; }
}

function setAuthToken(token) {
  try {
    if (token) localStorage.setItem('focusgrow_token', token);
    else localStorage.removeItem('focusgrow_token');
  } catch {}
}

async function apiFetch(url, options = {}) {
  const token = getAuthToken();
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const response = await fetch(url, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) setAuthToken('');
    throw new Error(data.error || `Request failed (${response.status})`);
  }
  return data;
}

async function completeOnboarding() {
  const name = document.getElementById('ob-name').value.trim();
  const age = document.getElementById('ob-age').value;
  const profession = document.getElementById('ob-profession').value;
  const interest = document.getElementById('ob-interest').value;

  if (!name || !age || !profession || !interest) {
    showToast('Please fill all fields first! ✨');
    return;
  }

  try {
    const data = await apiFetch('/api/tasks/create-user', {
      method: 'POST',
      body: JSON.stringify({
        name: name,
        age: parseInt(age, 10),
        goals: interest
      })
    });
    if (data.token) setAuthToken(data.token);
    userData.userId = data.user_id;
    userData.name = name;
    userData.age = age;
  } catch (e) {
    userData.name = name;
    userData.age = age;
    showToast('Started in offline mode — data will not sync until reconnected.', 'orange');
  }

  // Proceed to home
  document.getElementById('user-name-display').textContent = userData.name;
  document.getElementById('page-onboarding').classList.remove('active');
  document.getElementById('page-home').classList.add('active');
  document.querySelector('nav').style.display = 'flex';
  showToast('Welcome, ' + userData.name + '! 🌱 Let\'s grow!', 'green');
  updateGreeting();
}
document.querySelector('nav').style.display = 'none';

function updateGreeting() {
  const h = new Date().getHours();
  const greeting = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  const greetingEl = document.querySelector('#page-home .greeting');
  greetingEl.textContent = '';
  greetingEl.appendChild(document.createTextNode(`${greeting}, `));
  const span = document.createElement('span');
  span.textContent = userData.name;
  greetingEl.appendChild(span);
  greetingEl.appendChild(document.createTextNode('! 🌿'));
}

// ══════════════════════════ SAMPLE TASK SEPARATION ══════════════════════════
function removeSampleCards() {
  document.querySelectorAll('.task-card[data-sample="true"]').forEach(el => el.remove());
}

function updateTasksDoneUI() {
  const el = document.getElementById('home-tasks-done');
  if (el) el.textContent = String(tasksDone);
}

// ══════════════════════════ TASK CHECK ══════════════════════════
async function toggleCheck(el) {
  const card = el.closest('.task-card');
  if (card && card.getAttribute('data-sample') === 'true') {
    showToast('Example task — add your own task below to track XP & progress.', 'orange');
    return;
  }
  const taskId = card ? card.getAttribute('data-task-id') : null;
  const isChecking = !el.classList.contains('checked');
  if (card && card.classList.contains('skipped')) {
    showToast('Skipped tasks cannot be completed.', 'orange');
    return;
  }

  if (taskId && getAuthToken()) {
    if (!isChecking) {
      showToast('Completed tasks cannot be unchecked to protect XP.', 'orange');
      return;
    }
    try {
      const res = await apiFetch(`/api/tasks/complete/${encodeURIComponent(taskId)}`, {
        method: 'POST',
        body: JSON.stringify({ actual_mins: parseInt(card.getAttribute('data-duration') || '0', 10) || 0 })
      });
      el.classList.add('checked');
      card.setAttribute('data-status', 'completed');
      const skipBtn = card.querySelector('.task-skip-btn');
      if (skipBtn) skipBtn.disabled = true;
      if (typeof res.xp === 'number') userData.xp = res.xp;
      else userData.xp += (res.xp_awarded || 50);
      tasksDone++;
      updateStats();
      updateTasksDoneUI();
      showToast(`+${res.xp_awarded || 50} XP earned! 🌟`, 'green');
    } catch (err) {
      showToast(err.message || 'Could not update task.', 'red');
    }
    return;
  }

  // Offline/unsaved user task (never sample cards)
  el.classList.toggle('checked');
  if (el.classList.contains('checked')) {
    userData.xp += 50; tasksDone++;
    updateStats();
    updateTasksDoneUI();
    showToast('+50 XP earned! 🌟', 'green');
  } else {
    userData.xp = Math.max(0, userData.xp - 50); tasksDone = Math.max(0, tasksDone - 1);
    updateStats();
    updateTasksDoneUI();
  }
}

function updateStats() {
  document.getElementById('home-hp').textContent = userData.hp;
  document.getElementById('home-xp').textContent = userData.xp;
  document.getElementById('c-hp').textContent = userData.hp;
  document.getElementById('c-xp').textContent = userData.xp;
  document.getElementById('hp-bar-fill').style.width = userData.hp + '%';
  document.getElementById('xp-bar-fill').style.width = Math.min((userData.xp % 500) / 5, 100) + '%';
  const level = Math.floor(userData.xp / 200) + 1;
  document.getElementById('level-badge').textContent = 'Lv ' + level;
}

// ══════════════════════════ TASK TABS ══════════════════════════
function switchTab(tab) {
  taskTab = tab;
  document.getElementById('static-tasks').style.display = tab === 'static' ? 'block' : 'none';
  document.getElementById('physical-tasks').style.display = tab === 'physical' ? 'block' : 'none';
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelector('.tab-btn.' + tab).classList.add('active');
}

// ══════════════════════════ TIMER ══════════════════════════
function openTimer(el) {
  const name = el.getAttribute('data-name') || 'Task';
  const mins = parseInt(el.getAttribute('data-duration')) || 25;
  currentTaskName = name;
  timerDuration = mins * 60;
  timerSeconds = timerDuration;
  timerRunning = false;
  timerStartedAt = null;
  document.getElementById('timer-task-name').textContent = name;
  document.getElementById('timer-start-btn').textContent = '▶ Start';
  document.getElementById('ai-penalty').classList.remove('show');
  updateTimerDisplay();
  document.getElementById('timer-overlay').classList.add('open');
}

function updateTimerDisplay() {
  const m = Math.floor(timerSeconds / 60);
  const s = timerSeconds % 60;
  document.getElementById('timer-display').textContent = String(m).padStart(2,'0') + ':' + String(s).padStart(2,'0');
  const pct = 1 - timerSeconds / timerDuration;
  const circumference = 2 * Math.PI * 106;
  document.getElementById('timer-progress').style.strokeDashoffset = circumference * (1 - pct);
}

function toggleTimer() {
  if (timerRunning) {
    clearInterval(timerInterval);
    timerRunning = false;
    document.getElementById('timer-start-btn').textContent = '▶ Resume';
    // Pause focus mode when timer paused
    setFocusMode(false);
  } else {
    timerRunning = true;
    if (!timerStartedAt) timerStartedAt = Date.now();
    document.getElementById('timer-start-btn').textContent = '⏸ Pause';
    // ACTIVATE FOCUS MODE when timer starts
    setFocusMode(true);
    timerInterval = setInterval(() => {
      if (timerSeconds > 0) {
        timerSeconds--;
        updateTimerDisplay();
      } else {
        clearInterval(timerInterval);
        timerRunning = false;
        setFocusMode(false);
        showToast('🎉 Pomodoro complete! +100 XP', 'green');
        userData.xp += 100;
        updateStats();
        document.getElementById('timer-overlay').classList.remove('open');
      }
    }, 1000);
  }
}

function resetTimer() {
  clearInterval(timerInterval);
  timerRunning = false;
  timerStartedAt = null;
  timerSeconds = timerDuration;
  document.getElementById('timer-start-btn').textContent = '▶ Start';
  setFocusMode(false);
  updateTimerDisplay();
}

/*function emergencyExit() {
  clearInterval(timerInterval);
  timerRunning = false;
  setFocusMode(false);
  const tasks = [
    'Write 5 things you are grateful for right now.',
    'Do 20 jumping jacks before continuing.',
    'Summarize what you studied in 3 sentences.',
    'Close all distracting tabs and take 5 deep breaths.',
    'Write down why this task matters to your goal.',
  ];
  document.getElementById('penalty-task-text').textContent = tasks[Math.floor(Math.random()*tasks.length)];
  document.getElementById('ai-penalty').classList.add('show');
  userData.hp = Math.max(0, userData.hp - 10);
  updateStats();
  showToast('-10 HP for emergency exit 💔', 'red');
}*/
async function emergencyExit() {
  clearInterval(timerInterval);
  timerRunning = false;
  setFocusMode(false);
  userData.hp = Math.max(0, userData.hp - 10);
  updateStats();
  showToast('-10 HP for emergency exit 💔', 'red');

  // Show overlay immediately with loading state
  document.getElementById('penalty-task-text').textContent = '⏳ AI is generating your penalty task...';
  document.getElementById('ai-penalty').classList.add('show');

  try {
    const data = await apiFetch('/api/distraction/break-task', {
      method: 'POST',
      body: JSON.stringify({
        minutes_elapsed: timerStartedAt ? Math.floor((Date.now() - timerStartedAt) / 60000) : 10,
        task_name: currentTaskName || 'your task'
      })
    });
    const bt = data.break_task || {};
    const taskText = (bt.title ? bt.title + ': ' : '') + (bt.instruction || 'Reflect on why you exited early.');
    document.getElementById('penalty-task-text').textContent = taskText;
    currentPenaltyTask = bt;

  } catch(e) {
    // Fallback if Groq API is down
    const fallbacks = [
      'Write 5 things you are grateful for right now.',
      'Do 20 jumping jacks before continuing.',
      'Summarize what you were working on in 3 sentences.',
      'Close all distracting tabs and take 5 deep breaths.',
    ];
    document.getElementById('penalty-task-text').textContent =
      fallbacks[Math.floor(Math.random() * fallbacks.length)];
  }
}
function submitPenaltyAnswer() {
  console.log('currentPenaltyTask:', currentPenaltyTask);
  console.log('user typed:', document.getElementById('penalty-answer-input').value.trim());
  const input = document.getElementById('penalty-answer-input');
  const resultEl = document.getElementById('penalty-result');
  const userAnswer = input.value.trim();

  if (!userAnswer) {
    showToast('Please type your answer first! ✏️');
    return;
  }

  if (!currentPenaltyTask) {
    // No AI task loaded yet (still loading) — just close
    closeTimer();
    showPage('tasks', document.querySelector('nav button:nth-child(2)'));
    return;
  }

  const task = currentPenaltyTask;
  let passed = false;

  if (task.verify_type === 'submitted') {
    passed = userAnswer.length >= 3;
  } else if (task.verify_type === 'exact_match') {
    passed = userAnswer.replace(/\s+/g, '').toLowerCase() === String(task.answer || '').replace(/\s+/g, '').toLowerCase();
  } else if (task.verify_type === 'contains') {
    passed = userAnswer.toLowerCase().includes(String(task.answer || '').toLowerCase());
  } else if (task.verify_type === 'numeric') {
    const numA = parseFloat(userAnswer);
    const numB = parseFloat(String(task.answer || ''));
    passed = Number.isFinite(numA) && Number.isFinite(numB) && Math.abs(numA - numB) < 0.01;
  } else {
    passed = false;
  }

  if (passed) {
    resultEl.textContent = '✅ Correct! Unlocking...';
    resultEl.style.color = 'var(--green)';
    userData.xp += 25;
    updateStats();
    setTimeout(() => {
      closeTimer();
      input.value = '';
      resultEl.textContent = '';
      currentPenaltyTask = null;
      showToast('Penalty cleared! +25 XP 🌱', 'green');
      // Navigate to tasks page
      showPage('tasks', document.querySelector('nav button:nth-child(2)'));
    }, 1200);
  } else {
    resultEl.textContent = '❌ Wrong answer. Try again!';
    resultEl.style.color = 'var(--red)';
    input.value = '';
    input.focus();
    showToast('Incorrect! You must answer correctly to unlock 🔒', 'red');
  }
}
function closeTimer() {
  clearInterval(timerInterval);
  setFocusMode(false);
  document.getElementById('timer-overlay').classList.remove('open');
  document.getElementById('ai-penalty').classList.remove('show');
}

// ══════════════════════════ FOCUS MODE & DISTRACTION DETECTION ══════════════════════════
function setFocusMode(active) {
  focusModeActive = active;
  const badge = document.getElementById('focus-badge');
  if (active) {
    badge.classList.add('active');
  } else {
    badge.classList.remove('active');
  }
}

// KEY: visibilitychange event fires when user switches tabs/apps
document.addEventListener('visibilitychange', () => {
  if (!focusModeActive) return; // only care during active focus sessions

  if (document.hidden) {
    // User left the tab
    tabSwitchTime = Date.now();
  } else {
    // User came back
    if (tabSwitchTime) {
      const awaySeconds = Math.round((Date.now() - tabSwitchTime) / 1000);
      tabSwitchTime = null;

      // Only trigger if away more than 3 seconds (ignore accidental switches)
      if (awaySeconds >= 3) {
        showDistractionOverlay(awaySeconds);
      }
    }
  }
});

// Also detect window blur/focus as backup (catches alt-tab on desktop)
window.addEventListener('blur', () => {
  if (!focusModeActive) return;
  if (!tabSwitchTime) tabSwitchTime = Date.now();
});

window.addEventListener('focus', () => {
  if (!focusModeActive) return;
  if (tabSwitchTime) {
    const awaySeconds = Math.round((Date.now() - tabSwitchTime) / 1000);
    tabSwitchTime = null;
    if (awaySeconds >= 3) showDistractionOverlay(awaySeconds);
  }
});

function showDistractionOverlay(awaySeconds) {
  const overlay = document.getElementById('distraction-overlay');
  const icons = ['😤','😬','🙈','👀','😅'];
  document.getElementById('distraction-icon').textContent = icons[Math.floor(Math.random()*icons.length)];

  const mins = Math.floor(awaySeconds / 60);
  const secs = awaySeconds % 60;
  const awayStr = mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;

  document.getElementById('distraction-title').textContent = 'You were gone for ' + awayStr;
  document.getElementById('distraction-sub').textContent =
    `You left "${currentTaskName}".\nWere you distracted or was it work-related?`;
  document.getElementById('distraction-count').textContent = distractionCount;

  // Reset break task card
  document.getElementById('break-task-card').classList.remove('show');
  document.getElementById('distraction-buttons').style.display = 'flex';
  document.getElementById('distraction-ai-loading').style.display = 'none';
  document.getElementById('break-result').textContent = '';
  document.getElementById('break-answer-input').value = '';

  overlay.classList.add('open');
  // Pause timer while overlay is showing
  if (timerRunning) {
    clearInterval(timerInterval);
    timerRunning = false;
    document.getElementById('timer-start-btn').textContent = '▶ Resume';
  }
}

function dismissDistraction() {
  // User says it was work-related — no penalty, just close
  document.getElementById('distraction-overlay').classList.remove('open');
  logDistraction(false);
  showToast('Good! Back to work 💪', 'green');
  // Resume timer
  toggleTimer();
}

async function admitDistraction() {
  // User admits distraction — generate break task
  distractionCount++;
  document.getElementById('distraction-count').textContent = distractionCount;
  document.getElementById('distraction-buttons').style.display = 'none';
  document.getElementById('distraction-ai-loading').style.display = 'flex';

  // Deduct HP based on how many times distracted
  const hpLoss = Math.min(5 * distractionCount, 15);
  userData.hp = Math.max(0, userData.hp - hpLoss);
  updateStats();

  // Calculate minutes elapsed in timer
  const minutesElapsed = timerStartedAt
    ? Math.floor((Date.now() - timerStartedAt) / 60000)
    : 10;

  // Generate AI break task
  try {
    const breakTask = await generateBreakTaskAI(minutesElapsed, currentTaskName);
    currentBreakTask = breakTask;
    document.getElementById('distraction-ai-loading').style.display = 'none';
    showBreakTask(breakTask, minutesElapsed);
  } catch (e) {
    // Fallback tasks if API fails
    const fallbacks = getFallbackBreakTask(minutesElapsed);
    currentBreakTask = fallbacks;
    document.getElementById('distraction-ai-loading').style.display = 'none';
    showBreakTask(fallbacks, minutesElapsed);
  }

  logDistraction(true);
}

async function generateBreakTaskAI(minutesElapsed, taskName) {
  const data = await apiFetch('/api/distraction/break-task', {
    method: 'POST',
    body: JSON.stringify({
      minutes_elapsed: minutesElapsed,
      task_name: taskName
    })
  });
  const bt = data.break_task || {};
  return {
    title: bt.title,
    instruction: bt.instruction,
    answer: bt.answer,
    verify_type: bt.verify_type,
    hint: bt.hint,
    tier: data.difficulty?.tier || 'medium'
  };
 }

  /*const data = await response.json();
  const raw = data.content?.map(c => c.text || '').join('') || '';
  const clean = raw.replace(/```json|```/g, '').trim();
  return JSON.parse(clean);*/


function getFallbackBreakTask(minutesElapsed) {
  const tasks = {
    hard: { title: 'Memory Recall', instruction: 'Memorize: 8, 3, 7, 1, 5. Now type them back in order.', answer: '83715', verify_type: 'exact_match', hint: 'Think in pairs: 83 | 71 | 5', tier: 'hard' },
    medium: { title: 'Unscramble Word', instruction: 'Unscramble: F O C S U E D', answer: 'FOCUSED', verify_type: 'exact_match', hint: "It's what you're trying to be.", tier: 'medium' },
    easy: { title: 'Re-entry Pledge', instruction: "Type this: 'I will finish my task without stopping.'", answer: null, verify_type: 'submitted', hint: null, tier: 'easy' }
  };
  return minutesElapsed <= 5 ? tasks.hard : minutesElapsed <= 15 ? tasks.medium : tasks.easy;
}

function showBreakTask(task, minutesElapsed) {
  const card = document.getElementById('break-task-card');
  document.getElementById('break-task-title').textContent = task.title || 'Re-entry Task';
  document.getElementById('break-task-instruction').textContent = task.instruction;
  document.getElementById('break-task-hint').textContent = task.hint ? '💡 Hint: ' + task.hint : '';

  // Tier badge
  const tierBadge = document.getElementById('break-task-tier-badge');
  const tier = task.tier || 'medium';
  tierBadge.textContent = tier.charAt(0).toUpperCase() + tier.slice(1);
  tierBadge.className = 'break-task-tier';
  tierBadge.classList.add(tier === 'hard' ? 'tier-hard' : tier === 'easy' ? 'tier-easy' : 'tier-medium');

  // Timer bar animation
  const timeLimits = { hard: 120, 'medium-hard': 90, medium: 60, easy: 30 };
  const timeLimit = timeLimits[tier] || 60;
  let timeLeft = timeLimit;
  const fill = document.getElementById('break-task-timer-fill');
  fill.style.width = '100%';
  clearInterval(breakTaskTimerInterval);
  breakTaskTimerInterval = setInterval(() => {
    timeLeft--;
    fill.style.width = (timeLeft / timeLimit * 100) + '%';
    if (timeLeft <= 0) {
      clearInterval(breakTaskTimerInterval);
      fill.style.width = '0%';
      if (!document.getElementById('break-result').textContent) {
        document.getElementById('break-result').textContent = "Time's up! HP -5";
        document.getElementById('break-result').className = 'break-result fail';
        userData.hp = Math.max(0, userData.hp - 5);
        updateStats();
      }
    }
  }, 1000);

  card.classList.add('show');
  document.getElementById('break-answer-input').placeholder =
    task.verify_type === 'submitted' ? 'Type it out to continue...' : 'Your answer...';
  document.getElementById('break-answer-input').focus();
}

function submitBreakAnswer() {
  if (!currentBreakTask) return;
  const userAnswer = document.getElementById('break-answer-input').value.trim();
  if (!userAnswer) return;

  clearInterval(breakTaskTimerInterval);
  document.getElementById('break-task-timer-fill').style.width = '0%';

  let passed = false;
  const task = currentBreakTask;

  if (task.verify_type === 'submitted') {
    passed = userAnswer.length > 0;
  } else if (task.verify_type === 'exact_match') {
    passed = userAnswer.toLowerCase() === String(task.answer || '').toLowerCase();
  } else if (task.verify_type === 'contains') {
    passed = userAnswer.toLowerCase().includes(String(task.answer || '').toLowerCase());
  }

  const resultEl = document.getElementById('break-result');
  if (passed) {
    resultEl.textContent = '✅ Correct! Focus mode re-engaged.';
    resultEl.className = 'break-result pass';
    userData.xp += 25;
    updateStats();
    setTimeout(() => {
      document.getElementById('distraction-overlay').classList.remove('open');
      currentBreakTask = null;
      showToast('Back in focus! +25 XP 🎯', 'green');
      // Resume timer
      if (document.getElementById('timer-overlay').classList.contains('open')) toggleTimer();
    }, 1500);
  } else {
    resultEl.textContent = '❌ Not quite. Answer: ' + (task.answer || '—');
    resultEl.className = 'break-result fail';
    userData.hp = Math.max(0, userData.hp - 3);
    updateStats();
    setTimeout(() => {
      // Close anyway after wrong answer — no infinite loops
      document.getElementById('distraction-overlay').classList.remove('open');
      currentBreakTask = null;
    }, 2000);
  }
}

function logDistraction(wasDistracted) {
  const now = new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
  distractionLog.push({ time: now, distracted: wasDistracted, task: currentTaskName });
  updateDistractionLog();

  // Update focus score
  const focusScore = Math.max(0, 100 - distractionCount * 12);
  document.getElementById('home-focus-score').textContent = focusScore;
  document.getElementById('home-distraction-count').textContent = distractionCount;
}

function updateDistractionLog() {
  const list = document.getElementById('distraction-log-list');
  list.textContent = '';
  if (distractionLog.length === 0) return;
  distractionLog.slice(-4).reverse().forEach(d => {
    const item = document.createElement('div');
    item.className = 'distraction-log-item';
    const dot = document.createElement('div');
    dot.className = 'd-log-dot ' + (d.distracted ? 'caught' : 'returned');
    const txt = document.createElement('div');
    txt.style.cssText = 'flex:1;font-size:0.78rem;';
    txt.textContent = `${d.distracted ? '😤 Distraction caught' : '✅ Work-related switch'} — ${d.task}`;
    const time = document.createElement('div');
    time.style.cssText = 'font-size:0.7rem;color:var(--muted);';
    time.textContent = d.time;
    item.append(dot, txt, time);
    list.appendChild(item);
  });
}

// ══════════════════════════ ADD TASK (AI-POWERED) ══════════════════════════
let voiceActive = false;
let activeRecognition = null;

function _voiceErrorMessage(errCode) {
  if (errCode === 'not-allowed' || errCode === 'service-not-allowed') {
    return 'Microphone permission denied. Please type your entry instead.';
  }
  if (errCode === 'no-speech') {
    return 'No speech detected. Try again or type your entry.';
  }
  return 'Could not access microphone — please type your entry.';
}

function toggleVoice() {
  const btn = document.getElementById('voice-btn');
  if (voiceActive) {
    voiceActive = false;
    btn.classList.remove('recording');
    if (activeRecognition) {
      try { activeRecognition.stop(); } catch {}
      activeRecognition = null;
    }
    return;
  }
  const Ctor = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Ctor) {
    showToast('Voice input is not supported in this browser. Type your task!');
    return;
  }
  try {
    const recog = new Ctor();
    activeRecognition = recog;
    voiceActive = true;
    btn.classList.add('recording');
    recog.onresult = e => {
      document.getElementById('new-task-input').value = e.results[0][0].transcript;
      btn.classList.remove('recording');
      voiceActive = false;
      activeRecognition = null;
    };
    recog.onerror = e => {
      btn.classList.remove('recording');
      voiceActive = false;
      activeRecognition = null;
      showToast(_voiceErrorMessage(e && e.error));
    };
    recog.onend = () => {
      btn.classList.remove('recording');
      voiceActive = false;
      activeRecognition = null;
    };
    recog.start();
  } catch {
    btn.classList.remove('recording');
    voiceActive = false;
    activeRecognition = null;
    showToast('Could not start voice input. Please type your task.');
  }
}

function _startSimpleVoice(inputId) {
  const Ctor = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Ctor) { showToast('Voice input is not supported in this browser. Please type instead.'); return; }
  try {
    const r = new Ctor();
    r.onresult = e => { document.getElementById(inputId).value = e.results[0][0].transcript; };
    r.onerror = e => { showToast(_voiceErrorMessage(e && e.error)); };
    r.start();
  } catch {
    showToast('Could not start voice input. Please type instead.');
  }
}
function toggleVoiceHabit() { _startSimpleVoice('habit-input'); }
function toggleVoiceLearning() { _startSimpleVoice('learning-input'); }

async function addTask() {
  const input = document.getElementById('new-task-input');
  const val = input.value.trim();
  if (!val) { showToast('Please enter a task first!'); return; }

  const btn = document.getElementById('add-task-btn');
  const loading = document.getElementById('task-ai-loading');
  btn.disabled = true;
  loading.style.display = 'flex';
  document.getElementById('ai-tasks-result').classList.remove('show');

  try {
    const data = await apiFetch('/api/tasks/generate', {
      method: 'POST',
      body: JSON.stringify({ text: val })
    });
    const tasks = data.tasks || [];

    input.value = '';

    if (tasks.length === 0) {
      loading.style.display = 'none';
      btn.disabled = false;
      showToast('Could not parse tasks. Try again.');
      return;
    }

    let savedIds = [];
    // Persist generated tasks to DB when authenticated before displaying final results
    if (getAuthToken()) {
      try {
        const saved = await apiFetch('/api/tasks/save', {
          method: 'POST',
          body: JSON.stringify({ tasks })
        });
        savedIds = Array.isArray(saved.task_ids) ? saved.task_ids : [];
      } catch {}
    }

    addTasksToMatrix(tasks);
    addTasksToList(tasks, savedIds);
    displayAITasks(tasks);
    loading.style.display = 'none';
    btn.disabled = false;
  } catch (e) {
    loading.style.display = 'none';
    btn.disabled = false;
    // Fallback: simple classification
    const physKeywords = ['walk','run','gym','workout','exercise','jog','yoga','swim','sport','clean','cook'];
    const isPhysical = physKeywords.some(kw => val.toLowerCase().includes(kw));
    addSimpleTask(val, isPhysical ? 'physical' : 'static');
    showToast('Added task (AI unavailable) 🎯');
  }
}

const quadrantColors = { 'Do First': '#4ade80', 'Schedule': '#60a5fa', 'Delegate': '#fbbf24', 'Eliminate': '#f87171' };
const quadrantEmoji = { 'Do First': '🔴', 'Schedule': '🔵', 'Delegate': '🟡', 'Eliminate': '⚪' };

function displayAITasks(tasks) {
  const container = document.getElementById('ai-tasks-result');
  container.textContent = '';
  const heading = document.createElement('div');
  heading.style.cssText = "font-family:'Syne',sans-serif;font-size:0.75rem;font-weight:700;color:var(--muted);letter-spacing:0.1em;text-transform:uppercase;margin-bottom:10px;";
  heading.textContent = 'AI Prioritized ✦';
  container.appendChild(heading);

  tasks.forEach(t => {
    const color = quadrantColors[t.quadrant] || '#94a3b8';
    const row = document.createElement('div');
    row.className = 'ai-task-item';
    const dot = document.createElement('div');
    dot.className = 'ai-task-quadrant-dot';
    dot.style.background = color;
    dot.style.boxShadow = `0 0 6px ${color}`;
    const body = document.createElement('div');
    body.className = 'ai-task-text';
    const nm = document.createElement('div');
    nm.className = 'ai-task-name';
    nm.textContent = t.task;
    const meta = document.createElement('div');
    meta.className = 'ai-task-meta';
    meta.textContent = `${quadrantEmoji[t.quadrant] || ''} ${t.quadrant} · ${t.time_est} · ${t.priority} priority · ${t.type}`;
    body.append(nm, meta);
    row.append(dot, body);
    container.appendChild(row);
  });
  container.classList.add('show');
}

function addTasksToMatrix(tasks) {
  const maps = { 'Do First': 'matrix-do-first', 'Schedule': 'matrix-schedule', 'Delegate': 'matrix-delegate', 'Eliminate': 'matrix-eliminate' };
  tasks.forEach(t => {
    const el = document.getElementById(maps[t.quadrant]);
    if (el) {
      const div = document.createElement('div');
      div.className = 'matrix-mini-task';
      const star = document.createElement('span');
      star.textContent = '✦ ';
      div.append(star, document.createTextNode(t.task));
      el.appendChild(div);
    }
  });
}

function addTasksToList(tasks, taskIds = []) {
  if (taskIds.length > 0) removeSampleCards();
  tasks.forEach((t, idx) => addSimpleTask(
    t.task || t.title,
    t.type === 'physical' ? 'physical' : 'static',
    taskIds[idx] || t.id || null,
    t.status || 'pending',
    t.estimated_mins || 25,
    false
  ));
}

function addSimpleTask(name, type, taskId = null, status = 'pending', durationMins = 25, autoSwitch = true) {
  const safeType = type === 'physical' ? 'physical' : 'static';
  const list = document.getElementById(safeType + '-tasks');
  if (taskId && list.querySelector(`.task-card[data-task-id="${taskId}"]`)) return;

  const card = document.createElement('div');
  card.className = 'task-card ' + (safeType === 'static' ? 'static-task' : 'physical-task');
  card.setAttribute('data-name', name);
  card.setAttribute('data-duration', String(durationMins || 25));
  card.setAttribute('data-status', status);
  if (taskId) card.setAttribute('data-task-id', String(taskId));

  const check = document.createElement('div');
  check.className = 'task-check' + (status === 'completed' ? ' checked' : '');
  check.setAttribute('role', 'button');
  check.setAttribute('tabindex', '0');
  check.setAttribute('aria-label', `Complete task: ${name}`);
  if (status === 'skipped') check.setAttribute('aria-disabled', 'true');
  check.addEventListener('click', (e) => { e.stopPropagation(); toggleCheck(check); });
  check.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); toggleCheck(check); }
  });

  const info = document.createElement('div');
  info.className = 'task-info';
  const nm = document.createElement('div');
  nm.className = 'task-name';
  nm.textContent = name;
  const meta = document.createElement('div');
  meta.className = 'task-meta';
  meta.textContent = `${status === 'completed' ? 'Completed' : status === 'skipped' ? 'Skipped' : 'Added'} · ${safeType} task`;
  info.append(nm, meta);

  const badge = document.createElement('span');
  badge.className = `task-badge badge-${safeType}`;
  badge.textContent = safeType === 'static' ? `${durationMins || 25} min` : 'Physical';

  card.append(check, info, badge);
  if (taskId) {
    const skipBtn = document.createElement('button');
    skipBtn.type = 'button';
    skipBtn.className = 'task-skip-btn';
    skipBtn.textContent = status === 'skipped' ? 'Skipped' : 'Skip';
    skipBtn.disabled = status !== 'pending';
    skipBtn.setAttribute('aria-label', `Skip task: ${name}`);
    skipBtn.addEventListener('click', (e) => { e.stopPropagation(); skipTaskCard(card, skipBtn, check); });
    card.appendChild(skipBtn);
  }
  if (status === 'skipped') card.classList.add('skipped');
  if (safeType === 'static') {
    card.addEventListener('click', function(e) {
      if (!e.target.classList.contains('task-check') && !e.target.classList.contains('task-skip-btn') && !card.classList.contains('skipped')) {
        openTimer(card);
      }
    });
  }
  list.appendChild(card);
  if (autoSwitch) switchTab(safeType);
}

async function skipTaskCard(card, skipBtn, checkEl) {
  const taskId = card.getAttribute('data-task-id');
  if (!taskId || !getAuthToken() || skipBtn.disabled) return;
  try {
    const res = await apiFetch(`/api/tasks/skip/${encodeURIComponent(taskId)}`, { method: 'POST', body: JSON.stringify({}) });
    if (typeof res.hp === 'number') userData.hp = res.hp;
    else userData.hp = Math.max(0, userData.hp - (res.hp_deducted || 10));
    card.classList.add('skipped');
    skipBtn.disabled = true;
    skipBtn.textContent = 'Skipped';
    checkEl.setAttribute('aria-disabled', 'true');
    updateStats();
    showToast(`-${res.hp_deducted || 10} HP · Task skipped.`, 'red');
  } catch (err) {
    showToast(err.message || 'Could not skip task.', 'red');
  }
}

// ══════════════════════════ CHALLENGE ══════════════════════════
function buildStreakGrid() {
  const grid = document.getElementById('streak-grid');
  grid.innerHTML = '';
  for (let i = 1; i <= 21; i++) {
    const d = document.createElement('div');
    d.className = 'streak-day' + (i < challengeDay ? ' done' : '') + (i === challengeDay ? ' today' : '');
    d.textContent = i;
    grid.appendChild(d);
  }
}

function getTreeEmoji(day) {
  if (day <= 3) return { emoji: '🌱', label: 'Seed Sprouting' };
  if (day <= 7) return { emoji: '🌿', label: 'Young Sapling' };
  if (day <= 12) return { emoji: '🌳', label: 'Growing Tree' };
  if (day <= 17) return { emoji: '🌲', label: 'Tall Tree' };
  return { emoji: '🌴', label: 'Fruiting Tree' };
}

function startChallenge() {
  const val = document.getElementById('habit-input').value.trim();
  if (!val) { showToast('Please enter your habit first! 🌱'); return; }
  challengeHabit = val; challengeDay = 1;
  updateChallengeUI();
  if (getAuthToken()) {
    apiFetch('/api/tasks/streak', {
      method: 'POST',
      body: JSON.stringify({ day: challengeDay, habit: challengeHabit })
    }).catch(() => {});
  }
  showToast('21-Day challenge started! 🌱 Day 1 begins now!', 'green');
}

function updateChallengeUI() {
  const tree = getTreeEmoji(challengeDay);
  document.getElementById('tree-emoji').textContent = tree.emoji;
  document.getElementById('tree-stage-label').textContent = tree.label;
  document.getElementById('tree-days-label').textContent = `Day ${challengeDay} of 21 · ${challengeHabit}`;
  document.getElementById('c-days').textContent = challengeDay;
  updateStats();
  buildStreakGrid();
  const homeTree = getTreeEmoji(challengeDay);
  document.getElementById('home-sapling').textContent = homeTree.emoji;
}

// ══════════════════════════ REFLECTIONS (AI-POWERED) ══════════════════════════
const catColors = { Mental: '#6366f1', Social: '#3b82f6', Physical: '#22c55e', Emotional: '#f472b6', Spiritual: '#a855f7' };

async function addLearning() {
  const input = document.getElementById('learning-input');
  const val = input.value.trim();
  if (!val) { showToast('Please enter a reflection first!'); return; }

  const btn = document.getElementById('learning-btn');
  const loading = document.getElementById('learning-ai-loading');
  btn.disabled = true;
  loading.style.display = 'flex';

  try {
    const data = await apiFetch('/api/reflection/submit', {
      method: 'POST',
      body: JSON.stringify({
        date: new Date().toISOString().split('T')[0],
        text: val
      })
    });
    const insights = data.insights || [];

    btn.disabled = false;
    loading.style.display = 'none';
    input.value = '';

    insights.forEach(ins => {
      learnings.push({ text: ins.insight, cat: ins.category, color: catColors[ins.category] || '#94a3b8', nudge: ins.nudge });
    });

    renderLearnings('all');
    showToast(`${insights.length} insight${insights.length > 1 ? 's' : ''} added! 💡`, 'green');

  } catch (e) {
    btn.disabled = false;
    loading.style.display = 'none';
    // Fallback categorization
    const cat = detectCategoryFallback(val);
    learnings.push({ text: val, cat, color: catColors[cat] || '#94a3b8', nudge: 'Keep growing!' });
    renderLearnings('all');
    showToast('Learning added (AI offline) 💡');
  }
}

function detectCategoryFallback(text) {
  const t = text.toLowerCase();
  if (/friend|talk|meet|social|family|connect|team/.test(t)) return 'Social';
  if (/workout|run|walk|gym|exercise|sleep|eat|body|health/.test(t)) return 'Physical';
  if (/feel|emotion|sad|happy|anxious|joy|love|fear|mood/.test(t)) return 'Emotional';
  if (/meditat|peace|soul|purpose|meaning|gratitude|mindful/.test(t)) return 'Spiritual';
  return 'Mental';
}

function renderLearnings(filter) {
  const container = document.getElementById('learning-results');
  container.textContent = '';
  const filtered = filter === 'all' ? learnings : learnings.filter(l => l.cat === filter);
  if (filtered.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'empty-state';
    empty.textContent = 'No learnings in this category yet';
    container.appendChild(empty);
    return;
  }
  filtered.forEach(l => {
    const item = document.createElement('div');
    item.className = 'learning-item';
    const dot = document.createElement('div');
    dot.className = 'learning-dot';
    dot.style.background = l.color;
    dot.style.boxShadow = `0 0 6px ${l.color}`;
    const body = document.createElement('div');
    body.style.flex = '1';
    body.textContent = l.text;
    if (l.nudge) {
      const nudge = document.createElement('div');
      nudge.style.cssText = 'font-size:0.72rem;color:var(--muted);margin-top:3px;font-style:italic;';
      nudge.textContent = l.nudge;
      body.appendChild(nudge);
    }
    const cat = document.createElement('span');
    cat.style.cssText = `font-size:0.65rem;color:${l.color};font-family:'Syne',sans-serif;font-weight:700;`;
    cat.textContent = l.cat;
    item.append(dot, body, cat);
    container.appendChild(item);
  });
}

function filterLearnings(cat, el) {
  document.querySelectorAll('.learning-tab').forEach(t => t.classList.remove('active'));
  el.classList.add('active');
  renderLearnings(cat);
}

// ══════════════════════════ CHATBOT (AI-POWERED) ══════════════════════════
async function sendChat() {
  const input = document.getElementById('chat-input');
  const msg = input.value.trim();
  if (!msg) return;
  input.value = '';

  appendMsg(msg, 'user');
  const typing = appendMsg('Thinking…', 'bot typing');

  try {
    const data = await apiFetch('/api/chatbot/', {
      method: 'POST',
      body: JSON.stringify({
        session_id: chatSessionId,
        message: msg
      })
    });
    const reply = data.bot_reply || 'Try again in a moment!';
    typing.remove();
    appendMsg(reply, 'bot');
  } catch (e) {
    typing.remove();
    appendMsg('Having trouble connecting. Keep focused — I\'ll be back! 🌱', 'bot');
  }
}

async function resetChat() {
  const oldSessionId = chatSessionId;
  try {
    await apiFetch('/api/chatbot/reset', {
      method: 'POST',
      body: JSON.stringify({ session_id: oldSessionId })
    });
  } catch {}
  chatSessionId = _generateSessionId();
  const container = document.getElementById('chat-messages');
  container.textContent = '';
  appendMsg("Chat reset. Hey! 👋 What's on your mind?", 'bot');
  showToast('Chat session cleared.', 'green');
}

function appendMsg(text, cls) {
  const container = document.getElementById('chat-messages');
  const el = document.createElement('div');
  el.className = 'msg ' + cls;
  el.textContent = text;
  container.appendChild(el);
  container.scrollTop = container.scrollHeight;
  return el;
}

// ══════════════════════════ TOAST ══════════════════════════
function showToast(msg, type) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast' + (type ? ' ' + type : '') + ' show';
  setTimeout(() => t.classList.remove('show'), 3000);
}

// ══════════════════════════ COACHING PREVIEWS ══════════════════════════
async function previewNotification() {
  const input = document.getElementById('notif-task-input');
  const taskName = (input.value || '').trim();
  const loading = document.getElementById('notif-preview-loading');
  const result = document.getElementById('notif-preview-result');
  const btn = document.getElementById('notif-preview-btn');
  if (!taskName) {
    result.textContent = 'Please enter a task name first.';
    result.className = 'preview-result show error';
    return;
  }
  btn.disabled = true;
  loading.style.display = 'flex';
  result.className = 'preview-result';
  result.textContent = '';
  try {
    const data = await apiFetch('/api/notifications/generate', {
      method: 'POST',
      body: JSON.stringify({ task_name: taskName })
    });
    const source = data.generation_source === 'ai' ? 'ai' : 'fallback';
    const badge = document.createElement('span');
    badge.className = 'preview-source' + (source === 'fallback' ? ' fallback' : '');
    badge.textContent = source === 'ai' ? 'AI generated' : 'Offline fallback';
    result.appendChild(badge);
    const notif = data.notification || {};
    [
      ['Halfway', notif.half_time],
      ['30 min', notif['30_min']],
      ['10 min', notif['10_min']],
    ].forEach(([label, msg]) => {
      if (!msg) return;
      const row = document.createElement('div');
      row.className = 'preview-item';
      const lbl = document.createElement('span');
      lbl.className = 'preview-label';
      lbl.textContent = label + ': ';
      row.append(lbl, document.createTextNode(msg));
      result.appendChild(row);
    });
    result.className = 'preview-result show';
  } catch (err) {
    result.textContent = err.message || 'Could not generate notification preview.';
    result.className = 'preview-result show error';
  } finally {
    loading.style.display = 'none';
    btn.disabled = false;
  }
}

async function previewPhysicalNudge() {
  const typeEl = document.getElementById('nudge-type-select');
  const progEl = document.getElementById('nudge-progress-input');
  const loading = document.getElementById('nudge-preview-loading');
  const result = document.getElementById('nudge-preview-result');
  const btn = document.getElementById('nudge-preview-btn');
  const progress = Math.max(0, Math.min(1, (parseInt(progEl.value, 10) || 0) / 100));
  btn.disabled = true;
  loading.style.display = 'flex';
  result.className = 'preview-result';
  result.textContent = '';
  try {
    const data = await apiFetch('/api/physical/nudge', {
      method: 'POST',
      body: JSON.stringify({ task_type: typeEl.value, progress })
    });
    const badge = document.createElement('span');
    badge.className = 'preview-source fallback';
    badge.textContent = `Stage: ${data.stage || 'start'} · ${Math.round((data.progress ?? progress) * 100)}%`;
    const msg = document.createElement('div');
    msg.className = 'preview-item';
    msg.textContent = data.nudge || 'Keep going!';
    result.append(badge, msg);
    result.className = 'preview-result show';
  } catch (err) {
    result.textContent = err.message || 'Could not fetch physical nudge.';
    result.className = 'preview-result show error';
  } finally {
    loading.style.display = 'none';
    btn.disabled = false;
  }
}

async function logoutUser() {
  try {
    await apiFetch('/api/tasks/logout', { method: 'POST', body: JSON.stringify({}) });
  } catch {}
  setAuthToken('');
  userData = { userId: null, name: '', age: 0, hp: 100, xp: 0 };
  tasksDone = 0;
  challengeDay = 5;
  challengeHabit = 'Read 20 pages';
  chatSessionId = _generateSessionId();
  document.getElementById('page-home').classList.remove('active');
  document.getElementById('page-tasks').classList.remove('active');
  document.getElementById('page-challenge').classList.remove('active');
  document.getElementById('page-reflection').classList.remove('active');
  document.getElementById('page-chat').classList.remove('active');
  document.querySelector('nav').style.display = 'none';
  document.querySelectorAll('.onboard-step').forEach(s => s.classList.remove('active'));
  document.getElementById('step-1').classList.add('active');
  document.getElementById('page-onboarding').classList.add('active');
  showToast('Logged out. Session token cleared.', 'green');
}

// ══════════════════════════ EVENT BINDING (NO INLINE ON*) ══════════════════════════
function bindEvents() {
  const on = (id, ev, fn) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener(ev, fn);
  };
  on('break-answer-input', 'keydown', e => { if (e.key === 'Enter') submitBreakAnswer(); });
  on('break-submit-btn', 'click', submitBreakAnswer);
  on('btn-distracted', 'click', admitDistraction);
  on('btn-back-focused', 'click', dismissDistraction);
  on('timer-start-btn', 'click', toggleTimer);
  on('timer-reset-btn', 'click', resetTimer);
  on('timer-emergency-btn', 'click', emergencyExit);
  on('timer-close-btn', 'click', closeTimer);
  on('penalty-submit-btn', 'click', submitPenaltyAnswer);
  on('complete-onboarding-btn', 'click', completeOnboarding);
  on('new-task-input', 'keydown', e => { if (e.key === 'Enter') addTask(); });
  on('voice-btn', 'click', toggleVoice);
  on('add-task-btn', 'click', addTask);
  on('voice-habit-btn', 'click', toggleVoiceHabit);
  on('start-challenge-btn', 'click', startChallenge);
  on('voice-learning-btn', 'click', toggleVoiceLearning);
  on('learning-btn', 'click', addLearning);
  on('chat-reset-btn', 'click', resetChat);
  on('logout-btn', 'click', logoutUser);
  on('chat-input', 'keydown', e => { if (e.key === 'Enter') sendChat(); });
  on('chat-send-btn', 'click', sendChat);
  on('notif-preview-btn', 'click', previewNotification);
  on('notif-task-input', 'keydown', e => { if (e.key === 'Enter') previewNotification(); });
  on('nudge-preview-btn', 'click', previewPhysicalNudge);
  on('nudge-progress-input', 'input', e => {
    const lbl = document.getElementById('nudge-progress-label');
    if (lbl) lbl.textContent = `${e.target.value}%`;
  });

  document.querySelectorAll('[data-next-step]').forEach(btn => {
    btn.addEventListener('click', () => nextStep(parseInt(btn.getAttribute('data-next-step'), 10)));
  });
  document.querySelectorAll('[data-toggle-chip]').forEach(chip => {
    chip.addEventListener('click', () => toggleChip(chip));
    chip.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleChip(chip); }
    });
  });
  document.querySelectorAll('[data-task-tab]').forEach(btn => {
    btn.addEventListener('click', () => switchTab(btn.getAttribute('data-task-tab')));
  });
  document.querySelectorAll('[data-learning-filter]').forEach(tab => {
    tab.addEventListener('click', () => filterLearnings(tab.getAttribute('data-learning-filter'), tab));
    tab.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); filterLearnings(tab.getAttribute('data-learning-filter'), tab); }
    });
  });
  document.querySelectorAll('[data-nav-page]').forEach(btn => {
    btn.addEventListener('click', () => showPage(btn.getAttribute('data-nav-page'), btn));
  });
  document.querySelectorAll('.task-card[data-sample="true"] .task-check').forEach(check => {
    check.addEventListener('click', e => { e.stopPropagation(); toggleCheck(check); });
    check.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); toggleCheck(check); }
    });
  });
  document.querySelectorAll('.static-task[data-sample="true"]').forEach(card => {
    card.addEventListener('click', e => {
      if (!e.target.classList.contains('task-check')) openTimer(card);
    });
  });
}

// ══════════════════════════ INIT ══════════════════════════
async function loadUserData() {
  bindEvents();
  if (getAuthToken()) {
    try {
      const data = await apiFetch('/api/tasks/get-user');
      if (data.user) {
        userData.userId = data.user.id;
        userData.name   = data.user.name;
        userData.age    = data.user.age;
        userData.hp     = data.user.hp ?? 100;
        userData.xp     = data.user.xp ?? 0;
      }
      if (Array.isArray(data.tasks) && data.tasks.length > 0) {
        removeSampleCards();
        data.tasks.forEach(t => {
          addSimpleTask(
            t.title,
            t.type === 'physical' ? 'physical' : 'static',
            t.id,
            t.status || 'pending',
            t.estimated_mins || 25,
            false
          );
        });
        tasksDone = typeof data.completed_tasks_count === 'number'
          ? data.completed_tasks_count
          : data.tasks.filter(t => t.status === 'completed').length;
      } else if (typeof data.completed_tasks_count === 'number') {
        tasksDone = data.completed_tasks_count;
      }
      if (data.challenge) {
        challengeDay   = data.challenge.day   ?? 1;
        challengeHabit = data.challenge.habit ?? '';
      }
      if (data.learnings) {
        learnings = data.learnings.map(l => ({
          text: l.text, cat: l.category,
          color: catColors[l.category] || '#94a3b8', nudge: l.nudge
        }));
      }
    } catch(e) {
      console.log('Session load skipped:', e);
    }
  }
  // Always run UI updates after load attempt
  updateStats();
  updateTasksDoneUI();
  updateChallengeUI();
  buildStreakGrid();
  renderLearnings('all');

  // If user already exists in DB, skip onboarding
  if (userData.name) {
    document.getElementById('user-name-display').textContent = userData.name;
    document.getElementById('page-onboarding').classList.remove('active');
    document.getElementById('page-home').classList.add('active');
    document.querySelector('nav').style.display = 'flex';
    updateGreeting();
  }
}

loadUserData();
