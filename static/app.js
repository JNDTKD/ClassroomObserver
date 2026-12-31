/* 课堂观察助手 Web 0.1.5 Alpha.1a — 教师后台 UI（手机竖屏适配；无外部依赖）。 */
const $ = (id) => document.getElementById(id);

const SAMPLE_SEATS = [
  { id: 'R1S1', label: '1排1座', row: 1, col: 1, x1: 0.10, y1: 0.48, x2: 0.27, y2: 0.87 },
  { id: 'R1S2', label: '1排2座', row: 1, col: 2, x1: 0.585, y1: 0.48, x2: 0.75, y2: 0.87 },
  { id: 'R2S1', label: '2排1座', row: 2, col: 1, x1: 0.22, y1: 0.39, x2: 0.39, y2: 0.73 },
  { id: 'R2S2', label: '2排2座', row: 2, col: 2, x1: 0.42, y1: 0.39, x2: 0.58, y2: 0.74 },
];

// Two people talking, with faces visible. Not a classroom; used only to test the
// "疑似交头接耳" alert/review/evidence flow in ~10 seconds.
const TALK_DEMO_SEATS = [
  { id: 'L', label: '1排1座', row: 1, col: 1, x1: 0.27, y1: 0.10, x2: 0.47, y2: 0.86 },
  { id: 'R', label: '1排2座', row: 1, col: 2, x1: 0.54, y1: 0.10, x2: 0.78, y2: 0.84 },
];

const state = {
  data: null,
  filter: 'pending',
  pollBusy: false,
  starting: false,
  stopping: false,
  previewBusy: false,
  eventSig: '',
  autoPreviewTried: false,
  liveSession: null,
  remote: false,
  canManage: true,
  role: 'admin',
  noticeShown: false,
  invites: [],
  pairing: null,
  cal: {
    img: null, imgW: 0, imgH: 0, seats: [], selection: null, generated: false,
    rows: 4, cols: 6, row1: 'bottom', dragging: false, dragStart: null,
  },
  modals: {},
};

function esc(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

async function api(path, options = {}) {
  const opts = { method: options.method || 'GET', headers: { ...(options.headers || {}) } };
  if (options.body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(options.body);
  }
  let resp;
  try {
    resp = await fetch(path, opts);
  } catch (err) {
    throw new Error('无法连接本地服务，请确认程序仍在运行');
  }
  let data = null;
  try { data = await resp.json(); } catch (err) { data = null; }
  if (!resp.ok || (data && data.ok === false)) {
    const err = new Error((data && data.error) || `请求失败（${resp.status}）`);
    err.status = resp.status;
    throw err;
  }
  return data || {};
}

function toast(message, kind = '') {
  const wrap = $('toastWrap');
  const el = document.createElement('div');
  el.className = 'toast ' + (kind || '');
  el.textContent = message;
  wrap.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity .25s ease';
    setTimeout(() => el.remove(), 280);
  }, 3200);
}

function fmtDuration(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
}

function sessionDuration(session) {
  if (!session) return 0;
  if (session.running) return Number(session.elapsed_seconds) || 0;
  if (session.started_at && session.ended_at) {
    const ms = Date.parse(session.ended_at) - Date.parse(session.started_at);
    return ms > 0 ? ms / 1000 : 0;
  }
  return Number(session.elapsed_seconds) || 0;
}

function confidenceText(value) {
  const n = Number(value) || 0;
  return Math.round(n * 100) + '%';
}

function formatHotkey(value) {
  return String(value || 'Ctrl+Alt+Shift+O').split('+').map((x) => x.trim()).filter(Boolean).join(' + ');
}

function setChip(id, text, cls) {
  const el = $(id);
  if (!el) return;
  el.className = 'chip ' + (cls || '');
  el.querySelector('span').textContent = text;
}

function showVideoLoading(text) {
  $('videoLoadingText').textContent = text || '正在连接视频源…';
  $('videoLoading').hidden = false;
}
function hideVideoLoading() { $('videoLoading').hidden = true; }

function setPreviewImage() {
  const data = state.data;
  if (!data || data.running) return;
  if (data.preview_available) {
    const ts = String(data.preview_ts || '');
    if ($('previewImg').dataset.ts !== ts || $('previewImg').hidden) {
      $('previewImg').src = '/api/preview.jpg?ts=' + encodeURIComponent(ts || Date.now());
      $('previewImg').dataset.ts = ts;
    }
    $('previewImg').hidden = false;
    $('videoEmpty').hidden = true;
  } else {
    $('previewImg').hidden = true;
    $('previewImg').removeAttribute('src');
    $('videoEmpty').hidden = false;
  }
}

function ensureLiveStream() {
  const data = state.data;
  if (!data || !data.running) return;
  const sid = data.session && data.session.id;
  if (state.liveSession !== sid) {
    state.liveSession = sid;
    $('liveImg').src = '/stream.mjpg?ts=' + Date.now();
    $('liveImg').hidden = false;
    $('previewImg').hidden = true;
    $('videoEmpty').hidden = true;
  }
}

async function copyText(text) {
  if (!text) return false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (err) { /* fall through to legacy method for LAN http */ }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return !!ok;
  } catch (err) {
    return false;
  }
}

function renderLan(data) {
  const net = data.network || {};
  const remote = !!state.remote;
  const card = $('lanCard');
  card.classList.toggle('remote', remote);
  if (!state.canManage) { card.hidden = true; return; }
  card.hidden = false;
  const badge = $('lanBadge');
  const maybeIp = net.lan_ips || [];
  const enabled = !!net.lan_enabled && !!net.lan_url;
  $('lanIp').textContent = net.lan_ip || '—';
  $('lanPort').textContent = net.port ? String(net.port) : '—';
  $('lanUrl').textContent = enabled ? net.lan_url : '—';
  $('copyLan').hidden = !enabled;
  const fw = $('btnFirewall');
  if (!enabled) {
    badge.textContent = '仅本机';
    badge.className = 'lan-badge off';
    fw.hidden = true;
    let note = '当前只监听本机。请用默认的局域网模式启动（不加 --host 127.0.0.1）；本机 IP 与真实端口会自动显示在这里。';
    if (net.port) note = `当前只监听本机（端口 ${net.port}）。请用默认的局域网模式启动；本机 IP 与真实端口会自动显示在这里。`;
    $('lanNote').textContent = note;
    return;
  }
  const allowed = net.firewall === 'allowed';
  const other = maybeIp.filter((ip) => ip && ip !== net.lan_ip);
  if (remote) {
    badge.textContent = '远程管理';
    badge.className = 'lan-badge warn';
    fw.hidden = true;
    const parts = ['你正在通过局域网以管理员身份访问；自动登录只对当前 IP 有效。'];
    parts.push('其他老师可在主机上生成邀请码后，打开此链接选择“邀请码登录”。');
    if (other.length) parts.push('ipconfig 其他 IP：' + other.join('、'));
    $('lanNote').textContent = parts.join(' ');
    return;
  }
  badge.textContent = '已开启';
  badge.className = 'lan-badge';
  fw.hidden = allowed;
  const parts = [];
  if (allowed) {
    parts.push('防火墙规则已放行。');
  } else {
    parts.push('如其他设备打不开：点“放行端口（管理员）”，在 UAC 弹窗中允许；校园网若开启 AP 隔离，需要网管放行。');
  }
  parts.push('本机 IP 与端口自动获取（ipconfig / 实际监听端口），直接打开此链接即可进入教师后台登录页。');
  parts.push('首次访问需设置管理员名称+密码；其他老师用邀请码登录；勾选自动登录后同一 IP 2 周内免登录。');
  if (other.length) parts.push('ipconfig 其他 IP：' + other.join('、'));
  $('lanNote').textContent = parts.join(' ');
}

function renderChips(data) {
  const session = data.session || {};
  if (data.running) setChip('chipRun', '观察中', 'ok');
  else if (data.ended_reason) setChip('chipRun', '已结束', 'info');
  else setChip('chipRun', '未开始', '');
  const src = data.source || {};
  if (src.error) setChip('chipSource', src.error.slice(0, 20), 'bad');
  else if (data.config && data.config.source && data.config.source.type === 'sample') setChip('chipSource', '示例视频', 'warn');
  else setChip('chipSource', (src.label || '未配置').replace('视频文件：', '视频：').slice(0, 22), 'info');
  const audio = data.audio || {};
  if (audio.mode === 'audio') setChip('chipAudio', audio.speech ? '语音活动' : '语音检测', 'ok');
  else if (audio.mode === 'visual') setChip('chipAudio', '仅视觉（无音频）', 'warn');
  else if (audio.mode === 'unknown') setChip('chipAudio', '音频检测中', 'info');
  else setChip('chipAudio', '音频待检测', '');
  setChip('chipSeewo', data.seewo_running ? '希沃运行中' : '希沃未运行', data.seewo_running ? 'ok' : '');
  if (session.running) setChip('chipRun', '观察中', 'ok');
}

function renderVideo(data) {
  const running = !!data.running;
  const src = data.source || {};
  const audio = data.audio || {};
  if (running) {
    hideVideoLoading();
    $('videoEmpty').hidden = true;
    $('previewImg').hidden = true;
    $('liveImg').hidden = false;
    ensureLiveStream();
    $('liveBadge').textContent = '观察中';
    $('liveBadge').className = 'pill running';
    $('videoSub').textContent = (src.label || '视频源') + ' · 观察中 · 已运行 ' + fmtDuration(sessionDuration(data.session));
  } else {
    state.liveSession = null;
    $('liveImg').hidden = true;
    $('liveImg').removeAttribute('src');
    $('liveBadge').textContent = data.ended_reason ? '已结束' : '未开始';
    $('liveBadge').className = 'pill ' + (data.ended_reason ? 'ended' : '');
    $('videoSub').textContent = (src.label || '未配置视频源') + ' · ' +
      (data.ended_reason ? ('已结束（' + data.ended_reason + '）') : '尚未开始观察');
    setPreviewImage();
  }
  $('sourceBadge').textContent = data.config && data.config.source && data.config.source.type === 'sample'
    ? '示例视频（演示）' : (src.label || '未配置视频源');
  if (audio.mode === 'audio') {
    $('audioBadge').textContent = audio.speech ? '● 语音活动' : '○ 环境声';
  } else if (audio.mode === 'visual') {
    $('audioBadge').textContent = '仅视觉（无音频）';
  } else {
    $('audioBadge').textContent = '音频待检测';
  }
  $('audioBadge').style.color = audio.mode === 'visual' ? '#fdba74' : '#dbeafe';

  $('btnStart').hidden = running;
  // 停止观察始终可见：未开始时置灰，观察中可点击，避免和“暂停提醒”混淆。
  $('btnStop').hidden = false;
  $('btnStop').disabled = !running || state.stopping;
  $('btnSnapshot').hidden = running || !state.canManage;
  $('btnCalibrate').hidden = !state.canManage;
  $('btnCalibrate').disabled = running || !state.canManage;
  $('btnOpenCal').disabled = running || !state.canManage;
  $('btnStart').disabled = state.starting;
  $('btnSnapshot').disabled = running || state.previewBusy;

  const paused = data.alerts_enabled === false;
  $('btnPause').textContent = paused ? '恢复提醒' : '暂停提醒';
  $('btnPause').classList.toggle('danger', paused);
  $('alertPaused').hidden = !paused;

  const err = data.vision_error || data.last_error || '';
  if (err) {
    $('errorBox').textContent = err;
    $('errorBox').hidden = false;
  } else if (src.error && !running) {
    $('errorBox').textContent = src.error;
    $('errorBox').hidden = false;
  } else {
    $('errorBox').hidden = true;
  }

  if (running) {
    const parts = [];
    parts.push('音频：' + (audio.mode === 'audio' ? (audio.speech ? '有人说话' : '环境声') : audio.mode === 'visual' ? '仅视觉' : '检测中'));
    if (src.width && src.height) parts.push('画面 ' + src.width + '×' + src.height);
    if (data.loop_ms) parts.push('循环 ' + Math.round(data.loop_ms) + ' ms');
    if (data.config && data.config.analysis) parts.push('灵敏度 ' + ({ low: '低', medium: '中', high: '高' }[data.config.analysis.sensitivity] || '中'));
    $('runInfo').innerHTML = '<b>观察中</b> · ' + esc(parts.join(' · '));
  } else if (data.ended_reason) {
    $('runInfo').innerHTML = '<b>本场已结束：</b>' + esc(data.ended_reason) + '。仍可确认提醒或导出 CSV。';
  } else if (err) {
    $('runInfo').textContent = '请先解决上面的错误，再开始观察。';
  } else if (data.preview_error) {
    $('runInfo').textContent = '抓拍提示：' + data.preview_error;
  } else {
    $('runInfo').textContent = '尚未开始。示例视频已就绪，也可以接入教室 RTSP 摄像头；建议先标定座位。';
  }

  if (!running && !data.preview_available) {
    $('emptyTitle').textContent = '还没有抓拍画面';
    $('emptyText').innerHTML = '点击“抓拍当前画面”获取一帧；RTSP 摄像头首次连接可能需要几秒。<br>也可以先点“设置”选择示例视频。';
    $('btnEmptyAction').textContent = '抓拍当前画面';
  } else if (!running && data.preview_available) {
    $('emptyTitle').textContent = '准备开始课堂观察';
    $('emptyText').innerHTML = '画面已就绪。标定座位后点击“开始观察”。';
    $('btnEmptyAction').textContent = '标定座位';
  }
}

function renderCalSummary(data) {
  const seats = (data.config && data.config.seats) || [];
  $('seatSummaryText').textContent = seats.length ? `已标定 ${seats.length} 个座位` : '还没有标定座位';
  const chips = [];
  if (!seats.length) {
    chips.push('<span class="seat-chip empty">尚未标定 · 请点击“开始标定”</span>');
  } else {
    for (const s of seats) chips.push(`<span class="seat-chip">${esc(s.label || s.id)}</span>`);
  }
  $('seatChips').innerHTML = chips.join('');
  $('btnRecal').textContent = seats.length ? '重新标定' : '开始标定';
  $('calHint').textContent = seats.length
    ? '座位框用于判断“哪一排哪一座”在说话；系统不识别身份、不保存人脸库。'
    : '还没有座位，开始观察前请先标定；也可以先抓拍一帧再标定。';
}

function eventCardHTML(ev) {
  const status = ev.status || 'pending';
  const reasons = ev.reasons || [];
  const visualOnly = reasons.some((r) => r.includes('仅视觉'));
  const seatHtml = (ev.seat_labels || []).map((s) => `<span class="seat-tag">${esc(s)}</span>`).join('');
  const reasonsHtml = reasons.map((r) => `<span class="reason ${r.includes('仅视觉') || r.includes('可靠度') ? 'beta' : ''}">${esc(r)}</span>`).join('');
  let actions = '';
  if (status === 'pending') {
    actions = `<div class="event-actions">
      <button class="btn confirm" data-review="confirm" data-id="${esc(ev.id)}">✓ 确认关注</button>
      <button class="btn false" data-review="false_positive" data-id="${esc(ev.id)}">误报</button>
      <button class="btn ghost small" data-review="ignore" data-id="${esc(ev.id)}">忽略</button>
    </div>`;
  } else {
    const label = ev.status_label || status;
    actions = `<div class="event-reviewed">${status === 'confirmed' ? '✓' : '·'} ${esc(label)}${ev.reviewed_at ? ' · ' + esc(String(ev.reviewed_at).replace('T', ' ').slice(5, 16)) : ''}</div>`;
  }
  const evidence = ev.snapshot_url
    ? `<div class="event-evidence">
         <img src="${esc(ev.snapshot_url)}?ts=${Date.now()}" alt="打码事件快照" onclick="window.open('${esc(ev.snapshot_url)}','_blank')" onerror="this.parentElement.style.display='none'">
         <span class="evidence-note">确认后保存的短快照<br>已自动人脸打码 · 本地保存</span>
       </div>`
    : '';
  return `<article class="event-card ${esc(status)}">
    <div class="event-top">
      <div class="event-title"><span class="warn-dot"></span>${esc(ev.title || '疑似交谈')}</div>
      <div class="event-time"><b>${esc(ev.start_clock || '')}</b>${ev.duration ? Number(ev.duration).toFixed(1) + ' 秒' : ''}</div>
    </div>
    <div class="event-meta">${seatHtml}<span class="conf-tag">线索可信度 <b>${confidenceText(ev.confidence)}</b></span>${visualOnly ? '<span class="reason beta">仅视觉</span>' : ''}</div>
    <div class="event-reasons">${reasonsHtml}</div>
    ${evidence}
    ${ev.note ? `<div class="event-note">备注：${esc(ev.note)}</div>` : ''}
    ${actions}
  </article>`;
}

function renderEvents(data) {
  const events = data.events || [];
  const stats = data.stats || { pending: 0, confirmed: 0, false_positive: 0, ignored: 0, total: 0 };
  const pending = events.filter((e) => e.status === 'pending');
  const reviewed = events.filter((e) => e.status !== 'pending');
  const filter = state.filter;
  const filtered = filter === 'pending' ? pending : filter === 'reviewed' ? reviewed : [...pending, ...reviewed];
  const sorted = filter === 'all' ? [...pending, ...reviewed].sort((a, b) => {
    if ((a.status === 'pending') !== (b.status === 'pending')) return a.status === 'pending' ? -1 : 1;
    return (b.start_ts || 0) - (a.start_ts || 0);
  }) : filtered;

  $('pendingBadge').textContent = String(data.pending_count || 0);
  $('pendingBadge').classList.toggle('zero', !data.pending_count);
  $('tabPending').textContent = String(stats.pending || 0);
  $('tabReviewed').textContent = String((stats.confirmed || 0) + (stats.false_positive || 0) + (stats.ignored || 0));
  $('tabAll').textContent = String(stats.total || 0);
  document.querySelectorAll('#eventTabs .tab').forEach((tab) => tab.classList.toggle('active', tab.dataset.filter === filter));

  $('statDuration').textContent = fmtDuration(sessionDuration(data.session));
  $('statPending').textContent = String(stats.pending || 0);
  $('statConfirmed').textContent = String(stats.confirmed || 0);
  $('statFalse').textContent = String(stats.false_positive || 0);

  if (data.running) {
    $('alertSub').textContent = '观察中 · 疑似提醒会实时出现在这里，由老师确认或标记误报';
  } else if (data.ended_reason) {
    $('alertSub').textContent = '本场已结束 · 可继续确认提醒或导出记录';
  } else if (data.session && data.session.id) {
    $('alertSub').textContent = '本场尚未结束 · 待确认提醒可继续处理';
  } else {
    $('alertSub').textContent = '尚未开始观察 · 开始后提醒会出现在这里';
  }

  const sig = JSON.stringify([filter, sorted.map((e) => [e.id, e.status, e.snapshot_url, e.duration, e.confidence]), stats]);
  if (sig === state.eventSig) return;
  state.eventSig = sig;

  if (!sorted.length) {
    let title = '还没有待确认提醒';
    let text = '观察开始后，如果相邻两座持续转头相对并出现嘴部运动/语音，系统会在这里给出候选。';
    if (!data.session || !data.session.id) {
      title = '尚未开始观察';
      text = '先设置视频源、标定座位并开始观察。';
    } else if (filter === 'reviewed') {
      title = '还没有已处理记录';
      text = '确认或标记误报后，记录会出现在这里。';
    } else if (filter === 'all') {
      title = '本场还没有提醒';
      text = '提醒是“值得看一眼”的线索，不是自动认定。';
    } else if (stats.total > 0) {
      title = '待确认已清空';
      text = '可以切换到“已处理”或“全部”查看历史记录。';
    }
    $('eventList').innerHTML = `<div class="empty-events"><b>${title}</b>${text}</div>`;
    return;
  }
  $('eventList').innerHTML = sorted.map(eventCardHTML).join('');
}

function renderSeewo(data) {
  $('seewoStatusText').textContent = data.seewo_running
    ? '已检测到希沃白板运行中 · 独立悬浮窗可配合使用'
    : '未检测到希沃白板（悬浮窗仍可独立使用）';
  $('hotkeyText').textContent = formatHotkey(data.config && data.config.seewo && data.config.seewo.hotkey);
}

function render(data) {
  state.data = data;
  const auth = data.auth || {};
  state.role = auth.role || 'admin';
  state.canManage = data.can_manage === true || (data.can_manage === undefined && state.role === 'admin');
  state.remote = data.remote === true;
  const canManage = state.canManage;
  $('btnOpenSettings').hidden = !canManage;
  $('btnOpenPairing').hidden = !canManage;
  $('btnOpenCal').hidden = !canManage;
  $('btnRecal').hidden = !canManage;
  $('btnAutoCal').hidden = !canManage;
  $('btnAutoCal').disabled = !!data.running || !canManage;
  $('btnSeatRecognize').hidden = !canManage;
  $('btnSeatRecognize').disabled = !!data.running || !canManage;
  $('btnCalibrate').hidden = !canManage;
  $('btnEmptyAction').hidden = !canManage;
  const calSummary = document.querySelector('.cal-summary');
  if (calSummary) calSummary.hidden = !canManage;
  let userText = auth.name || '';
  if (userText) userText += ' · ' + (state.role === 'admin' ? '管理员' : '受邀教师');
  $('userChip').textContent = userText || '已登录';
  $('userChip').title = auth.name ? ('当前登录：' + userText) : '';
  if (canManage) $('adminName').textContent = auth.name || '—';
  $('versionTag').textContent = data.web_version || 'Web 0.1.5 Alpha.1a';
  if ($('footVersion')) $('footVersion').textContent = data.web_version || 'Web 0.1.5 Alpha.1a';
  $('dataDir').textContent = data.data_dir || 'data/';
  renderChips(data);
  renderLan(data);
  renderVideo(data);
  renderCalSummary(data);
  renderEvents(data);
  renderSeewo(data);
  // Fill the static retention label when config becomes available.
  if (data.config && data.config.privacy) $('retentionText').textContent = String(data.config.privacy.retention_days || 7);
  // One-time first-login security reminder (acknowledged server-side).
  if (data.first_login_notice && !state.noticeShown) {
    state.noticeShown = true;
    $('firstLoginModal').hidden = false;
  }
}

async function refreshState() {
  if (state.pollBusy) return;
  state.pollBusy = true;
  try {
    const data = await api('/api/state');
    render(data);
    if (!state.autoPreviewTried && !data.running && !data.preview_available &&
        data.config && ['sample', 'file'].includes(data.config.source.type)) {
      state.autoPreviewTried = true;
      refreshPreview({ silent: true });
    }
  } catch (err) {
    if (err && err.status === 401) {
      // Session expired / logged out / IP changed → back to the login page.
      location.href = '/';
      return;
    }
    // Keep the last good UI; show a discreet failure in the run info.
    const info = $('runInfo');
    if (info) info.textContent = '与本地服务的连接中断，正在重试…';
  } finally {
    state.pollBusy = false;
  }
}

function setButtonsBusy(which, busy) {
  const btn = $(which);
  if (!btn) return;
  btn.disabled = busy;
  btn.dataset.busy = busy ? '1' : '';
}

async function startSession() {
  if (state.starting) return;
  const data = state.data;
  if (!data) return;
  if (!data.config || !data.config.seats || !data.config.seats.length) {
    toast('还没有标定座位，请先标定座位', 'error');
    openCalibration();
    return;
  }
  state.starting = true;
  $('btnStart').disabled = true;
  $('errorBox').hidden = true;
  showVideoLoading('正在连接视频源并加载模型，首次启动约需几秒…');
  try {
    await api('/api/session/start', { method: 'POST' });
    toast('已开始观察', 'success');
    await refreshState();
  } catch (err) {
    hideVideoLoading();
    $('errorBox').textContent = err.message;
    $('errorBox').hidden = false;
    toast(err.message, 'error');
  } finally {
    state.starting = false;
    $('btnStart').disabled = false;
    if (state.data) render(state.data);
  }
}

async function stopSession() {
  if (state.stopping) return;
  state.stopping = true;
  $('btnStop').disabled = true;
  try {
    await api('/api/session/stop', { method: 'POST' });
    toast('观察已停止');
    await refreshState();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    state.stopping = false;
    $('btnStop').disabled = false;
    if (state.data) render(state.data);
  }
}

async function refreshPreview(options = {}) {
  if (state.previewBusy) return false;
  state.previewBusy = true;
  const silent = !!options.silent;
  if (!silent) {
    $('btnSnapshot').disabled = true;
    $('calStatus').textContent = '正在抓拍当前画面…';
    showVideoLoading('正在抓拍当前画面…');
  }
  try {
    await api('/api/preview/refresh', { method: 'POST' });
    await refreshState();
    state.autoPreviewTried = true;
    if (!silent) toast('已抓拍当前画面', 'success');
    if (options.openCalibration) openCalibration(true);
    return true;
  } catch (err) {
    if (!silent) {
      toast('抓拍失败：' + err.message, 'error');
      $('calStatus').textContent = '抓拍失败：' + err.message;
    }
    if (options.openCalibration) openCalibration(true);
    return false;
  } finally {
    state.previewBusy = false;
    $('btnSnapshot').disabled = !!(state.data && state.data.running);
    hideVideoLoading();
    if (!options.openCalibration && state.modals.calModal) {
      loadCalImage();
    }
  }
}

/* --------------------------------------------------------------- modals */
function openModal(id) {
  $(id).hidden = false;
  state.modals[id] = true;
  document.body.classList.add('modal-open');
}
function closeModal(id) {
  $(id).hidden = true;
  state.modals[id] = false;
  if (!document.querySelector('.modal-backdrop:not([hidden])')) {
    document.body.classList.remove('modal-open');
  }
}

function openSettings() {
  if (!state.canManage) {
    toast('当前是受邀教师登录；设置/标定/邀请码需要管理员权限', 'error');
    return;
  }
  if (state.data && state.data.running) {
    toast('请先停止观察再修改设置；暂停提醒可用主界面按钮', 'error');
    return;
  }
  populateSettings();
  const auth = (state.data && state.data.auth) || {};
  $('adminName').textContent = auth.name || '—';
  loadInvites();
  openModal('settingsModal');
}

function openPairing() {
  if (!state.canManage) {
    toast('当前是受邀教师登录；手机配对需要管理员权限', 'error');
    return;
  }
  resetPairingUi();
  openModal('pairingModal');
}

function populateSettings() {
  const cfg = state.data && state.data.config;
  if (!cfg) return;
  const a = cfg.analysis || {};
  const p = cfg.privacy || {};
  const s = cfg.seewo || {};
  $('setSensitivity').value = a.sensitivity || 'medium';
  $('setAudio').checked = a.audio_enabled !== false;
  $('setSaveSnapshot').checked = p.save_snapshot_on_confirm !== false;
  $('setOnlySeewo').checked = !!s.only_when_seewo;
  $('setSound').checked = !!s.sound_on_alert;
  $('retentionText').textContent = String(p.retention_days || 7);
  $('rtspUrl').value = (cfg.source && cfg.source.rtsp_url) || '';
  $('webcamIndex').value = (cfg.source && cfg.source.webcam_index) || 0;
  const type = cfg.source && cfg.source.type;
  const isTalkDemo = type === 'file' && String((cfg.source && cfg.source.path) || '').includes('talking_pair_demo');
  document.querySelectorAll('.source-card').forEach((card) => {
    const ds = card.dataset.source;
    card.classList.toggle('current', ds === type || (ds === 'demo' && isTalkDemo));
  });
  $('settingsStatus').textContent = '当前视频源：' + ((state.data.source && state.data.source.label) || '未配置');
}

async function saveSettings() {
  const btn = $('saveSettings');
  btn.disabled = true;
  $('settingsStatus').textContent = '正在保存…';
  try {
    await api('/api/config', {
      method: 'POST',
      body: {
        analysis: { sensitivity: $('setSensitivity').value, audio_enabled: $('setAudio').checked },
        privacy: { save_snapshot_on_confirm: $('setSaveSnapshot').checked },
        seewo: { only_when_seewo: $('setOnlySeewo').checked, sound_on_alert: $('setSound').checked },
      },
    });
    closeModal('settingsModal');
    toast('设置已保存', 'success');
    await refreshState();
  } catch (err) {
    $('settingsStatus').textContent = '保存失败：' + err.message;
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function useSample() {
  const btn = $('useSample');
  btn.disabled = true;
  try {
    await api('/api/config', { method: 'POST', body: { source: { type: 'sample', loop: false, speed: 1.0 } } });
    closeModal('settingsModal');
    toast('已切换到示例视频', 'success');
    await refreshState();
    await refreshPreview({ silent: true });
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function useRealSample() {
  const btn = $('useRealSample');
  btn.disabled = true;
  try {
    await api('/api/config', {
      method: 'POST',
      body: { source: { type: 'sample_real', loop: true, speed: 1.0 }, seats: [] },
    });
    closeModal('settingsModal');
    toast('已载入真实教室示例（低清晰度，11 秒循环）。请用“座位识别（含空座）”生成候选座位并保存。', 'success');
    await refreshState();
    await refreshPreview({ openCalibration: true });
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function useTalkDemo() {
  const btn = $('useTalkDemo');
  btn.disabled = true;
  try {
    await api('/api/config', {
      method: 'POST',
      body: {
        source: { type: 'file', path: 'assets/samples/talking_pair_demo.mp4', loop: false, speed: 1.0 },
        seats: TALK_DEMO_SEATS,
        analysis: { audio_enabled: true },
      },
    });
    closeModal('settingsModal');
    toast('已载入双人对话模拟（非课堂）。点击“开始观察”，约 10 秒后会出现一次提醒。', 'success');
    await refreshState();
    await refreshPreview({ silent: true });
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function useRtsp() {
  const url = $('rtspUrl').value.trim();
  if (!/^rtsps?:\/\//i.test(url)) {
    toast('请填写 rtsp:// 或 rtsps:// 开头的地址', 'error');
    return;
  }
  const btn = $('useRtsp');
  btn.disabled = true;
  $('settingsStatus').textContent = '正在保存 RTSP 地址并抓拍，首次连接可能需要几秒…';
  try {
    await api('/api/config', { method: 'POST', body: { source: { type: 'rtsp', rtsp_url: url } } });
    closeModal('settingsModal');
    await refreshState();
    await refreshPreview({ openCalibration: true });
  } catch (err) {
    $('settingsStatus').textContent = err.message;
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function useWebcam() {
  const idx = Number($('webcamIndex').value || 0);
  const btn = $('useWebcam');
  btn.disabled = true;
  try {
    await api('/api/config', { method: 'POST', body: { source: { type: 'webcam', webcam_index: idx } } });
    closeModal('settingsModal');
    await refreshState();
    await refreshPreview({ openCalibration: true });
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function uploadVideo() {
  const file = $('videoFile').files && $('videoFile').files[0];
  if (!file) { toast('请先选择一个视频文件', 'error'); return; }
  if (file.size > 600 * 1024 * 1024) { toast('视频超过 600MB，请截短后再上传', 'error'); return; }
  const btn = $('uploadVideo');
  btn.disabled = true;
  const oldText = btn.textContent;
  btn.textContent = '上传中…';
  $('settingsStatus').textContent = '正在上传视频，请勿关闭页面…';
  try {
    const resp = await fetch('/api/source/upload?name=' + encodeURIComponent(file.name), {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: file,
    });
    let data = null;
    try { data = await resp.json(); } catch (err) { data = null; }
    if (!resp.ok || !data || data.ok === false) throw new Error((data && data.error) || '上传失败');
    closeModal('settingsModal');
    toast('视频已上传，正在抓拍首帧', 'success');
    await refreshState();
    await refreshPreview({ openCalibration: true });
  } catch (err) {
    $('settingsStatus').textContent = '上传失败：' + err.message;
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = oldText;
  }
}

async function clearData() {
  if (!window.confirm('确定清除本机所有事件、确认快照和观察会话记录吗？此操作不可恢复（不会删除已上传的视频和配置）。')) return;
  const btn = $('btnClearData');
  btn.disabled = true;
  try {
    await api('/api/data/clear', { method: 'POST' });
    state.filter = 'pending';
    state.eventSig = '';
    toast('已清除本机事件与快照', 'success');
    await refreshState();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

/* ---------------------------------------------------------- calibration */
function defaultSelection() { return { x1: 0.06, y1: 0.32, x2: 0.94, y2: 0.96 }; }

function openCalibration(skipLoad) {
  if (!state.canManage) {
    toast('当前是受邀教师登录；标定座位需要管理员权限', 'error');
    return;
  }
  if (state.data && state.data.running) {
    toast('请先停止观察再标定座位', 'error');
    return;
  }
  const cfg = (state.data && state.data.config) || {};
  const seats = (cfg.seats || []).map((s) => ({ ...s }));
  state.cal.seats = seats;
  state.cal.selection = null;
  state.cal.generated = false;
  state.cal.dragging = false;
  state.cal.img = null;
  state.cal.imgW = 0;
  state.cal.imgH = 0;
  const rows = seats.length ? Math.max(...seats.map((s) => Number(s.row) || 1)) : 4;
  const cols = seats.length ? Math.max(...seats.map((s) => Number(s.col) || 1)) : 6;
  $('calRows').value = Math.max(1, Math.min(12, rows || 4));
  $('calCols').value = Math.max(1, Math.min(12, cols || 6));
  $('calRow1').value = 'bottom';
  $('calUseSample').hidden = !(cfg.source && cfg.source.type === 'sample');
  $('calCanvasEmpty').hidden = true;
  $('calCanvas').style.display = 'block';
  $('calStatus').textContent = '';
  if (!seats.length) {
    state.cal.selection = defaultSelection();
    state.cal.generated = true;
    state.cal.seats = generateSeats(state.cal.selection, Number($('calRows').value), Number($('calCols').value), $('calRow1').value);
  }
  openModal('calModal');
  if (!skipLoad) loadCalImage();
  else {
    // The caller may have refreshed the preview; try loading it now.
    loadCalImage();
  }
}

async function autoCalibrate(mode = 'faces') {
  if (!state.canManage) {
    toast('当前是受邀教师登录；自动标定需要管理员权限', 'error');
    return;
  }
  if (state.data && state.data.running) {
    toast('请先停止观察再标定座位', 'error');
    return;
  }
  const recognize = mode === 'recognize';
  const btn = $(recognize ? 'calSeatRecognize' : 'calAuto');
  const oldText = btn ? btn.textContent : '';
  if (btn) { btn.disabled = true; btn.textContent = recognize ? '正在识别座位…' : '正在识别人脸…'; }
  $('calStatus').textContent = recognize ? '正在识别人脸、人物和椅子…' : '正在检测当前画面中的人脸…';
  try {
    const body = { save: false };
    if (recognize) body.mode = 'recognize';
    const res = await api('/api/calibration/auto', { method: 'POST', body });
    state.cal.seats = (res.seats || []).map((s) => ({ ...s }));
    state.cal.selection = null;
    state.cal.generated = true;
    if (res.rows) $('calRows').value = Math.max(1, Math.min(12, Number(res.rows) || 1));
    if (res.cols) $('calCols').value = Math.max(1, Math.min(12, Number(res.cols) || 1));
    if (state.data) {
      if (res.preview_ts) state.data.preview_ts = res.preview_ts;
      if (state.cal.seats.length) state.data.preview_available = true;
    }
    if (!state.cal.img) loadCalImage();
    drawCal();
    if (recognize) {
      const extra = res.seat_model === false
        ? '（当前未安装媒体包：仅人脸，无人物/椅子模型）'
        : `（脸 ${res.face_count || 0} / 人 ${res.person_count || 0} / 椅子 ${res.chair_count || 0} / 疑似空座 ${res.empty_count || 0}）`;
      $('calStatus').textContent = `座位识别到 ${res.seats_count} 个候选座位 ${extra}；请检查后点“保存座位”`;
      toast(`${res.seats_count} 个候选座位，请检查后保存`, 'success');
    } else {
      $('calStatus').textContent = `自动识别到 ${res.face_count || 0} 张脸 → ${res.seats_count} 个候选座位；请检查后点“保存座位”`;
      toast(`自动识别到 ${res.face_count || 0} 张脸 / ${res.seats_count} 个座位，请检查后保存`, 'success');
    }
  } catch (err) {
    $('calStatus').textContent = err.message;
    toast(err.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = oldText; }
  }
}

function loadCalImage() {
  const data = state.data;
  if (!data || !data.preview_available) {
    state.cal.img = null;
    $('calCanvas').style.display = 'none';
    $('calCanvasEmpty').hidden = false;
    $('calStatus').textContent = data && data.preview_error ? data.preview_error : '还没有抓拍画面';
    drawCal();
    return;
  }
  const img = new Image();
  img.onload = () => {
    state.cal.img = img;
    state.cal.imgW = img.naturalWidth || 1600;
    state.cal.imgH = img.naturalHeight || 900;
    $('calCanvasEmpty').hidden = true;
    $('calCanvas').style.display = 'block';
    drawCal();
  };
  img.onerror = () => {
    state.cal.img = null;
    $('calCanvas').style.display = 'none';
    $('calCanvasEmpty').hidden = false;
    $('calStatus').textContent = '画面加载失败，请重新抓拍';
    drawCal();
  };
  img.src = '/api/preview.jpg?ts=' + encodeURIComponent((data && data.preview_ts) || Date.now());
}

function calCanvasSize() {
  const wrap = $('calCanvasWrap');
  const availW = Math.max(280, Math.min(1080, wrap.clientWidth || 900));
  const ratio = (state.cal.imgH || 9) / (state.cal.imgW || 16);
  return { w: Math.round(availW), h: Math.round(Math.max(210, availW * ratio)) };
}

function drawCal() {
  const canvas = $('calCanvas');
  if (!state.cal.img || !state.cal.imgW) {
    canvas.width = 800; canvas.height = 450;
    return;
  }
  const { w, h } = calCanvasSize();
  canvas.width = w; canvas.height = h;
  canvas.style.width = '100%'; canvas.style.height = 'auto';
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, w, h);
  ctx.drawImage(state.cal.img, 0, 0, w, h);
  // Dim outside selection while dragging / after a selection.
  if (state.cal.selection) {
    const s = state.cal.selection;
    ctx.strokeStyle = '#facc15';
    ctx.lineWidth = 2;
    ctx.setLineDash([8, 5]);
    ctx.strokeRect(s.x1 * w, s.y1 * h, (s.x2 - s.x1) * w, (s.y2 - s.y1) * h);
    ctx.setLineDash([]);
  }
  for (const seat of state.cal.seats) {
    const x = seat.x1 * w, y = seat.y1 * h, sw = (seat.x2 - seat.x1) * w, sh = (seat.y2 - seat.y1) * h;
    ctx.fillStyle = 'rgba(37, 99, 235, 0.15)';
    ctx.strokeStyle = '#60a5fa';
    ctx.lineWidth = 2;
    ctx.fillRect(x, y, sw, sh);
    ctx.strokeRect(x, y, sw, sh);
    const text = seat.label || seat.id;
    ctx.font = '600 12px "Microsoft YaHei", "Segoe UI", sans-serif';
    const tw = Math.min(sw - 4, ctx.measureText(text).width + 8);
    const ty = Math.max(0, y - 20);
    ctx.fillStyle = 'rgba(8, 15, 28, 0.82)';
    ctx.fillRect(x + 1, ty, tw, 19);
    ctx.fillStyle = '#e8f1ff';
    ctx.fillText(text, x + 5, ty + 14);
  }
  $('calFootStatus').textContent = state.cal.seats.length
    ? `将保存 ${state.cal.seats.length} 个座位` : '还没有座位';
  const s = state.cal.selection;
  $('calAreaText').value = s
    ? `${s.x1.toFixed(2)}, ${s.y1.toFixed(2)} → ${s.x2.toFixed(2)}, ${s.y2.toFixed(2)}` : '尚未框选';
  if (state.cal.seats.length) {
    $('calStatus').textContent = `已就绪 · ${state.cal.seats.length} 个座位${state.cal.generated ? '（预览，尚未保存）' : ''}`;
  } else if (s) {
    $('calStatus').textContent = '已框选区域，点击“生成网格”';
  } else {
    $('calStatus').textContent = '在画面上拖拽框选学生区域';
  }
}

function generateSeats(area, rows, cols, row1) {
  rows = Math.max(1, Math.min(12, Number(rows) || 4));
  cols = Math.max(1, Math.min(12, Number(cols) || 6));
  const pad = 0.004;
  const W = area.x2 - area.x1;
  const H = area.y2 - area.y1;
  const out = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const row = row1 === 'top' ? (r + 1) : (rows - r);
      const col = c + 1;
      out.push({
        id: `R${row}S${col}`, label: `${row}排${col}座`, row, col,
        x1: +(area.x1 + (c / cols) * W + pad).toFixed(4),
        y1: +(area.y1 + (r / rows) * H + pad).toFixed(4),
        x2: +(area.x1 + ((c + 1) / cols) * W - pad).toFixed(4),
        y2: +(area.y1 + ((r + 1) / rows) * H - pad).toFixed(4),
      });
    }
  }
  return out;
}

function regenerateFromUI() {
  const rows = Number($('calRows').value || 4);
  const cols = Number($('calCols').value || 6);
  const row1 = $('calRow1').value;
  if (!state.cal.selection) state.cal.selection = defaultSelection();
  state.cal.seats = generateSeats(state.cal.selection, rows, cols, row1);
  state.cal.generated = true;
  drawCal();
}

function canvasNorm(ev) {
  const canvas = $('calCanvas');
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return null;
  return {
    x: Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width)),
    y: Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height)),
  };
}

function bindCalibration() {
  const canvas = $('calCanvas');
  canvas.addEventListener('mousedown', (ev) => {
    if (!state.cal.img || ev.button !== 0) return;
    const p = canvasNorm(ev);
    if (!p) return;
    state.cal.dragging = true;
    state.cal.dragStart = p;
    state.cal.selection = { x1: p.x, y1: p.y, x2: p.x, y2: p.y };
    drawCal();
  });
  canvas.addEventListener('contextmenu', (ev) => {
    // Right-click a seat box to remove a false auto-detected seat.
    const p = canvasNorm(ev);
    if (!p) return;
    let removed = null;
    for (let i = state.cal.seats.length - 1; i >= 0; i--) {
      const s = state.cal.seats[i];
      if (p.x >= s.x1 && p.x <= s.x2 && p.y >= s.y1 && p.y <= s.y2) {
        removed = state.cal.seats.splice(i, 1)[0];
        break;
      }
    }
    if (removed) {
      state.cal.generated = true;
      drawCal();
      toast(`已移除 ${removed.label || removed.id}；可重新自动标定或手动生成`, 'success');
      ev.preventDefault();
    }
  });
  window.addEventListener('mousemove', (ev) => {
    if (!state.cal.dragging || !state.modals.calModal) return;
    const p = canvasNorm(ev);
    if (!p || !state.cal.dragStart) return;
    const a = state.cal.dragStart;
    state.cal.selection = {
      x1: Math.min(a.x, p.x), y1: Math.min(a.y, p.y),
      x2: Math.max(a.x, p.x), y2: Math.max(a.y, p.y),
    };
    drawCal();
  });
  window.addEventListener('mouseup', () => {
    if (!state.cal.dragging) return;
    state.cal.dragging = false;
    const s = state.cal.selection;
    if (s && (s.x2 - s.x1) > 0.035 && (s.y2 - s.y1) > 0.06) {
      state.cal.seats = generateSeats(s, Number($('calRows').value || 4), Number($('calCols').value || 6), $('calRow1').value);
      state.cal.generated = true;
    } else {
      state.cal.selection = null;
    }
    drawCal();
  });
  $('calRows').addEventListener('change', () => { if (state.cal.selection) regenerateFromUI(); });
  $('calCols').addEventListener('change', () => { if (state.cal.selection) regenerateFromUI(); });
  $('calRow1').addEventListener('change', () => { if (state.cal.selection) regenerateFromUI(); });
  $('calGenerate').addEventListener('click', regenerateFromUI);
  $('calClear').addEventListener('click', () => {
    state.cal.seats = [];
    state.cal.selection = null;
    state.cal.generated = true;
    drawCal();
  });
  $('calUseSample').addEventListener('click', () => {
    const cfg = (state.data && state.data.config) || {};
    if (!cfg.source || cfg.source.type !== 'sample') {
      toast('示例座位只适用于示例视频；请先切换到示例视频', 'error');
      return;
    }
    state.cal.seats = SAMPLE_SEATS.map((s) => ({ ...s }));
    state.cal.selection = null;
    state.cal.generated = false;
    $('calRows').value = 2;
    $('calCols').value = 2;
    $('calRow1').value = 'bottom';
    drawCal();
  });
  $('calAuto').addEventListener('click', () => autoCalibrate('recognize'));
  $('calSeatRecognize').addEventListener('click', () => autoCalibrate('recognize'));
  $('calRefresh').addEventListener('click', async () => {
    $('calRefresh').disabled = true;
    $('calStatus').textContent = '正在抓拍当前画面…';
    try {
      await api('/api/preview/refresh', { method: 'POST' });
      await refreshState();
      loadCalImage();
      toast('已抓拍当前画面', 'success');
    } catch (err) {
      $('calStatus').textContent = '抓拍失败：' + err.message;
      toast('抓拍失败：' + err.message, 'error');
    } finally {
      $('calRefresh').disabled = false;
    }
  });
  $('calSave').addEventListener('click', async () => {
    if (!state.cal.seats.length) {
      toast('请先生成或保留至少一个座位', 'error');
      return;
    }
    const btn = $('calSave');
    btn.disabled = true;
    try {
      await api('/api/seats', { method: 'POST', body: { seats: state.cal.seats } });
      closeModal('calModal');
      toast(`已保存 ${state.cal.seats.length} 个座位`, 'success');
      await refreshState();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      btn.disabled = false;
    }
  });
}

/* ---------------------------------------------------------------- events */
async function reviewEvent(id, action) {
  const buttons = document.querySelectorAll(`[data-id="${CSS.escape(id)}"]`);
  buttons.forEach((b) => { b.disabled = true; });
  try {
    await api('/api/events/' + encodeURIComponent(id) + '/review', { method: 'POST', body: { action } });
    const texts = { confirm: '已确认关注，打码快照已保存在本机', false_positive: '已标记为误报', ignore: '已忽略' };
    toast(texts[action] || '已处理', 'success');
    state.eventSig = '';
    await refreshState();
  } catch (err) {
    toast(err.message, 'error');
    buttons.forEach((b) => { b.disabled = false; });
  }
}

async function toggleAlerts() {
  const currentlyEnabled = state.data ? state.data.alerts_enabled !== false : true;
  const enabled = !currentlyEnabled;
  try {
    await api('/api/alerts', { method: 'POST', body: { enabled } });
    toast(enabled ? '已恢复提醒' : '已暂停提醒：观察/视频/事件采集继续；要结束请点“停止观察”', enabled ? 'success' : '');
    await refreshState();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function allowFirewall() {
  const btn = $('btnFirewall');
  btn.disabled = true;
  try {
    const res = await api('/api/network/allow-firewall', { method: 'POST', body: {} });
    toast(res.message || '已请求管理员权限，请在 UAC 弹窗中允许', 'success');
    setTimeout(refreshState, 1800);
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function quitApp() {
  if (!window.confirm('确定退出课堂观察助手吗？本机服务与希沃悬浮窗会停止，局域网访问也会中断。')) return;
  try {
    await api('/api/app/quit', { method: 'POST', body: {} });
    toast('已退出课堂观察助手；可关闭此页面', 'success');
  } catch (err) {
    toast(err.message, 'error');
  }
}

function exportCsv() {
  const sid = state.data && state.data.session && state.data.session.id;
  const url = '/api/events.csv' + (sid ? '?session_id=' + encodeURIComponent(sid) : '');
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/* ------------------------------------------------------------------ init */
function bindModals() {
  document.querySelectorAll('[data-close]').forEach((btn) => {
    btn.addEventListener('click', () => closeModal(btn.dataset.close));
  });
  document.querySelectorAll('.modal-backdrop').forEach((backdrop) => {
    backdrop.addEventListener('mousedown', (ev) => {
      if (ev.target === backdrop) closeModal(backdrop.id);
    });
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      document.querySelectorAll('.modal-backdrop:not([hidden])').forEach((m) => closeModal(m.id));
    }
  });
}

const versionClickState = { count: 0, last: 0 };

function registerTripleClick(el, callback) {
  if (!el) return;
  el.addEventListener('click', () => {
    const now = Date.now();
    if (now - versionClickState.last > 1500) versionClickState.count = 0;
    versionClickState.count += 1;
    versionClickState.last = now;
    if (versionClickState.count >= 3) {
      versionClickState.count = 0;
      callback();
    }
  });
}

function revealEggVersion(show) {
  const row = $('aboutEggRow');
  if (!row) return false;
  const wasHidden = row.hidden;
  row.hidden = !show;
  return !!show && wasHidden;
}

const EASTER_PAGES = {
  neon: { src: '/static/games/neon-core/index.html', title: '星核幸存者 · NEON CORE', festival: false },
  thaw: { src: '/static/games/festival-pages/andy-lau-thaw.html', title: '节日彩蛋 · 刘德华解冻进度', festival: true },
  tree: { src: '/static/games/festival-pages/christmas-tree.html', title: '节日彩蛋 · 互动圣诞树', festival: true },
};
let festivalEggAvailability = null; // null = checking, false = not installed, true = available

function updateFestivalEggAvailability() {
  const available = festivalEggAvailability === true;
  for (const id of ['btnPlayThaw', 'btnPlayTree']) {
    const btn = $(id);
    if (btn) btn.disabled = !available;
  }
  const note = $('festivalEggsNote');
  if (note) {
    note.textContent = festivalAvailabilityNote(available);
    note.style.color = available ? '#166534' : '#b45309';
  }
}

function festivalAvailabilityNote(available) {
  return available
    ? '新彩蛋已就绪：来自《节日小站》，三个主题均在独立 iframe 中加载。'
    : '当前安装未包含新彩蛋（双文件版需安装媒体包；单文件完整版已内置）。';
}

async function checkFestivalEggs() {
  // If available, remember it; if missing, re-check on the next prompt so a
  // newly installed Media-Pack can be picked up after the app restarts.
  if (festivalEggAvailability === true) {
    updateFestivalEggAvailability();
    return true;
  }
  try {
    const res = await fetch('/static/games/festival-pages/index.html', { cache: 'no-store' });
    festivalEggAvailability = !!res.ok;
  } catch (err) {
    festivalEggAvailability = false;
  }
  updateFestivalEggAvailability();
  return festivalEggAvailability;
}

function showEasterPrompt() {
  openModal('easterPromptModal');
  checkFestivalEggs();
}

function openEasterFrame(kind) {
  const target = EASTER_PAGES[kind];
  if (!target) return;
  if (target.festival && festivalEggAvailability !== true) return;
  const frame = $('neonGameFrame');
  const modal = $('neonGameModal');
  if (!frame || !modal) return;
  closeModal('easterPromptModal');
  // Every easter page is a self-contained document loaded in its own iframe.
  // neon-core is bundled in the core installer; the two festival pages are
  // shipped by the Media-Pack in the two-file edition (or inside the
  // single-file full installer). No page receives classroom DOM/state.
  const title = $('easterGameTitle');
  if (title) title.textContent = target.title;
  frame.title = target.title;
  frame.src = target.src;
  modal.hidden = false;
  document.body.classList.add('modal-open');
  setTimeout(() => { try { frame.focus(); } catch (err) { /* ignore */ } }, 300);
}

function openEasterGame() {
  openEasterFrame('neon');
}

function openEasterThaw() {
  openEasterFrame('thaw');
}

function openEasterTree() {
  openEasterFrame('tree');
}

function closeEasterGame() {
  const frame = $('neonGameFrame');
  const modal = $('neonGameModal');
  if (frame) frame.src = 'about:blank';
  if (modal) modal.hidden = true;
  if (!document.querySelector('.modal-backdrop:not([hidden])')) {
    document.body.classList.remove('modal-open');
  }
}

function openAbout(showEgg) {
  const d = state.data || {};
  $('aboutWebVersion').textContent = d.web_version || 'Web 0.1.5 Alpha.1a';
  $('aboutEggVersion').textContent = d.easter_egg_version || '0.14 Alpha.1a-Beta6-rc1-25th Dec 2026';
  $('aboutAppVersion').textContent = d.version || '0.1.9-rc1';
  // The easter-egg version is hidden by default; it is revealed only by
  // clicking the version number three times (or opening About via a
  // triple-click on the topbar Web version). When it appears, offer the
  // optional neon-core mini-game and the two festival pages shipped with
  // the Media-Pack.
  revealEggVersion(false);
  openModal('aboutModal');
  if (showEgg === true && revealEggVersion(true)) {
    setTimeout(showEasterPrompt, 320);
  }
}

async function logoutApp() {
  try { await api('/api/auth/logout', { method: 'POST', body: {} }); } catch (err) { /* ignore */ }
  location.href = '/';
}

async function ackFirstLogin() {
  try {
    await api('/api/auth/ack-notice', { method: 'POST', body: {} });
    state.noticeShown = true;
    $('firstLoginModal').hidden = true;
    toast('已确认首次登录提醒', 'success');
  } catch (err) {
    toast(err.message, 'error');
  }
}

function fmtInviteTime(ts) {
  if (!ts) return '—';
  try {
    return new Date(ts * 1000).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
  } catch (err) { return '—'; }
}

function renderInvites() {
  const list = state.invites || [];
  const box = $('inviteList');
  if (!list.length) {
    box.innerHTML = '<div class="invite-empty">还没有邀请码。填写备注（可选）和有效天数后点“生成邀请码”。</div>';
    return;
  }
  box.innerHTML = list.map((it) => {
    const status = it.revoked ? 'revoked' : (it.expired ? 'expired' : '');
    const statusText = it.revoked ? ' · 已撤销' : (it.expired ? ' · 已过期' : '');
    return `<div class="invite-row ${status}">
      <span class="invite-code">${esc(it.code)}</span>
      <div class="invite-meta"><b>${esc(it.label || '未备注')}</b> · 有效至 ${esc(fmtInviteTime(it.expires_at))} · 已使用 ${Number(it.used_count || 0)} 次${statusText}</div>
      <button class="btn small" data-copy-invite="${esc(it.code)}" type="button">复制</button>
      <button class="btn small danger-outline" data-revoke-invite="${Number(it.id)}" type="button" ${(it.revoked || it.expired) ? 'disabled' : ''}>撤销</button>
    </div>`;
  }).join('');
}

async function loadInvites() {
  if (!state.canManage) return;
  try {
    const res = await api('/api/invites');
    state.invites = res.invites || [];
    if (res.admin_name) $('adminName').textContent = res.admin_name;
    renderInvites();
  } catch (err) {
    $('inviteList').innerHTML = '<div class="invite-empty">' + esc(err.message) + '</div>';
  }
}

function resetPairingUi() {
  state.pairing = null;
  if ($('pairingBox')) $('pairingBox').hidden = true;
  if ($('pairingQr')) $('pairingQr').innerHTML = '';
  if ($('pairingCode')) $('pairingCode').textContent = '—';
  if ($('pairingExpiry')) $('pairingExpiry').textContent = '—';
  if ($('pairingHint')) $('pairingHint').textContent = '尚未生成配对码。扫码配对成功后可查看画面、确认事件、启停观察；不能修改宿主机设置。';
}

async function createPairing() {
  const btn = $('btnCreatePairing');
  btn.disabled = true;
  $('pairingHint').textContent = '正在生成一次性配对二维码…';
  try {
    const res = await api('/api/pairing', { method: 'POST', body: { ttl_seconds: 300 } });
    const p = res.pairing || {};
    state.pairing = p;
    $('pairingQr').innerHTML = p.qr_svg || '';
    $('pairingCode').textContent = p.code || '—';
    $('pairingHost').textContent = p.host || '—';
    $('pairingPort').textContent = String(p.port || '—');
    $('pairingExpiry').textContent = fmtInviteTime(p.expires_at);
    $('pairingBox').hidden = false;
    $('pairingHint').textContent = '二维码已生成；手机与电脑需在同一局域网。配对码只能使用一次，过期或使用后请在电脑上重新生成。';
  } catch (err) {
    $('pairingHint').textContent = '生成失败：' + err.message;
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function createInvite() {
  const label = $('inviteLabel').value.trim();
  let days = parseInt($('inviteDays').value, 10);
  if (!Number.isFinite(days)) days = 7;
  days = Math.max(1, Math.min(30, days));
  const btn = $('btnCreateInvite');
  btn.disabled = true;
  try {
    const res = await api('/api/invites', { method: 'POST', body: { label, days } });
    const code = res.invite ? res.invite.code : '';
    $('inviteLabel').value = '';
    await loadInvites();
    if (code) {
      const ok = await copyText(code);
      toast(ok ? ('已生成邀请码 ' + code + '（已复制）') : ('已生成邀请码 ' + code), 'success');
    }
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function revokeInvite(id) {
  if (!window.confirm('确定撤销这个邀请码吗？撤销后不能再用于登录。')) return;
  try {
    await api('/api/invites/' + encodeURIComponent(id) + '/revoke', { method: 'POST', body: {} });
    toast('邀请码已撤销', 'success');
    loadInvites();
  } catch (err) {
    toast(err.message, 'error');
  }
}

function init() {
  bindModals();
  bindCalibration();

  $('btnStart').addEventListener('click', startSession);
  $('btnStop').addEventListener('click', stopSession);
  $('btnSnapshot').addEventListener('click', () => refreshPreview());
  $('btnCalibrate').addEventListener('click', () => openCalibration());
  $('btnOpenCal').addEventListener('click', () => openCalibration());
  $('btnRecal').addEventListener('click', () => openCalibration());
  $('btnAutoCal').addEventListener('click', () => {
    openCalibration();
    setTimeout(() => autoCalibrate('recognize'), 260);
  });
  $('btnSeatRecognize').addEventListener('click', () => {
    openCalibration();
    setTimeout(() => autoCalibrate('recognize'), 260);
  });
  $('btnPause').addEventListener('click', toggleAlerts);
  $('copyLan').addEventListener('click', async () => {
    const url = $('lanUrl').textContent;
    if (!url || url === '—') { toast('当前没有可复制的教师后台链接', 'error'); return; }
    const ok = await copyText(url);
    toast(ok ? '已复制教师后台链接（直接打开即到登录页）' : '复制失败，请手动选中链接复制', ok ? 'success' : 'error');
  });
  $('btnFirewall').addEventListener('click', allowFirewall);
  $('btnQuitApp').addEventListener('click', quitApp);
  $('btnLogout').addEventListener('click', logoutApp);
  $('btnAckNotice').addEventListener('click', ackFirstLogin);
  $('btnCreateInvite').addEventListener('click', createInvite);
  $('btnCreatePairing').addEventListener('click', createPairing);
  $('inviteList').addEventListener('click', async (ev) => {
    const copyBtn = ev.target.closest('[data-copy-invite]');
    if (copyBtn) {
      const ok = await copyText(copyBtn.dataset.copyInvite);
      toast(ok ? '邀请码已复制' : '复制失败，请手动复制', ok ? 'success' : 'error');
      return;
    }
    const revokeBtn = ev.target.closest('[data-revoke-invite]');
    if (revokeBtn && !revokeBtn.disabled) revokeInvite(revokeBtn.dataset.revokeInvite);
  });
  $('btnExport').addEventListener('click', exportCsv);
  $('btnOpenSettings').addEventListener('click', openSettings);
  $('btnOpenPairing').addEventListener('click', openPairing);
  $('btnOpenHelp').addEventListener('click', () => openModal('helpModal'));
  $('btnOpenHelp2').addEventListener('click', () => openModal('helpModal'));
  $('btnAbout').addEventListener('click', () => openAbout(false));
  registerTripleClick($('versionTag'), () => openAbout(true));
  registerTripleClick($('aboutWebVersion'), () => {
    if (revealEggVersion(true)) showEasterPrompt();
  });
  $('btnPlayEaster').addEventListener('click', openEasterGame);
  $('btnPlayThaw').addEventListener('click', openEasterThaw);
  $('btnPlayTree').addEventListener('click', openEasterTree);
  $('btnCloseGame').addEventListener('click', closeEasterGame);
  $('btnEmptyAction').addEventListener('click', () => {
    if (state.data && state.data.preview_available) openCalibration();
    else refreshPreview();
  });
  $('saveSettings').addEventListener('click', saveSettings);
  $('useSample').addEventListener('click', useSample);
  $('useRealSample').addEventListener('click', useRealSample);
  $('useTalkDemo').addEventListener('click', useTalkDemo);
  $('useRtsp').addEventListener('click', useRtsp);
  $('useWebcam').addEventListener('click', useWebcam);
  $('uploadVideo').addEventListener('click', uploadVideo);
  $('btnClearData').addEventListener('click', clearData);

  $('eventTabs').addEventListener('click', (ev) => {
    const tab = ev.target.closest('.tab');
    if (!tab) return;
    state.filter = tab.dataset.filter;
    state.eventSig = '';
    if (state.data) renderEvents(state.data);
  });
  $('eventList').addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-review]');
    if (!btn) return;
    reviewEvent(btn.dataset.id, btn.dataset.review);
  });
  $('liveImg').addEventListener('error', () => {
    if (state.data && state.data.running) {
      setTimeout(() => {
        if (state.data && state.data.running) {
          state.liveSession = null;
          ensureLiveStream();
        }
      }, 1200);
    }
  });
  $('previewImg').addEventListener('error', () => {
    $('previewImg').hidden = true;
    $('videoEmpty').hidden = false;
  });

  window.addEventListener('resize', () => {
    if (state.modals.calModal && state.cal.img) drawCal();
  });
  const observer = new MutationObserver(() => {
    document.querySelectorAll('.modal-backdrop').forEach((m) => { state.modals[m.id] = !m.hidden; });
  });
  document.querySelectorAll('.modal-backdrop').forEach((m) => {
    observer.observe(m, { attributes: true, attributeFilter: ['hidden'] });
    state.modals[m.id] = !m.hidden;
  });
  setInterval(refreshState, 1200);
  refreshState();
}

document.addEventListener('DOMContentLoaded', init);
