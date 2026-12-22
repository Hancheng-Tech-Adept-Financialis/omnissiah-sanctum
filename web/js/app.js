/* ══════════════════════════════════════════════════════════════════════
   全知圣殿：机魂唤醒协议 / Omnissiah Sanctum Launcher — frontend core
   Vanilla ES2020. No external dependencies. All resources are local.

   Standalone preview: when pywebview is absent (after a short timeout), a
   MOCK BRIDGE is activated FOR DEMO / SCREENSHOT PREVIEW ONLY. Once the
   real pywebview API is available it is always preferred. Preview query
   parameters are honoured only by the mock bridge.
   ══════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  /* ───────────────────────────── helpers ───────────────────────────── */

  function $(selector, root) {
    return (root || document).querySelector(selector);
  }

  function $$(selector, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(selector));
  }

  function byId(id) {
    return document.getElementById(id);
  }

  function sleep(ms) {
    return new Promise(function (resolve) { window.setTimeout(resolve, ms); });
  }

  function clamp(value, lo, hi) {
    return Math.min(hi, Math.max(lo, value));
  }

  function pad2(n) {
    return String(Math.max(0, Math.floor(n))).padStart(2, '0');
  }

  function formatMMSS(seconds) {
    var total = Math.max(0, Math.ceil((Number(seconds) || 0) - 1e-6));
    return pad2(Math.floor(total / 60)) + ':' + pad2(total % 60);
  }

  function formatElapsed(seconds) {
    var total = Math.max(0, Math.floor(seconds));
    return pad2(Math.floor(total / 60)) + ':' + pad2(total % 60);
  }

  function setText(target, text) {
    var node = typeof target === 'string' ? byId(target) : target;
    if (!node) return;
    var value = String(text);
    if (node.textContent !== value) node.textContent = value;
  }

  function safeAnimate(target, keyframes, options) {
    if (!target || typeof target.animate !== 'function') return null;
    try { return target.animate(keyframes, options); } catch (err) { return null; }
  }

  function errorMessage(err, fallback) {
    if (!err) return fallback || '未知错误';
    if (typeof err === 'string') return err;
    if (typeof err.message === 'string' && err.message.trim()) return err.message.trim();
    if (typeof err.error === 'string' && err.error.trim()) return err.error.trim();
    return fallback || '未知错误';
  }

  function settleWithin(promise, ms, fallback) {
    return new Promise(function (resolve) {
      var done = false;
      var timer = window.setTimeout(function () {
        if (done) return;
        done = true;
        resolve(fallback);
      }, ms);
      Promise.resolve(promise).then(function (value) {
        if (done) return;
        done = true;
        window.clearTimeout(timer);
        resolve(value);
      }, function () {
        if (done) return;
        done = true;
        window.clearTimeout(timer);
        resolve(fallback);
      });
    });
  }

  function deepClone(value) {
    try { return JSON.parse(JSON.stringify(value)); } catch (err) { return value; }
  }

  function randomOf(list) {
    return list[Math.floor(Math.random() * list.length)];
  }

  function toFiniteNumber(value) {
    var n = Number(value);
    return Number.isFinite(n) ? n : null;
  }

  function easeOutCubic(t) {
    return 1 - Math.pow(1 - clamp(t, 0, 1), 3);
  }

  function easeInOutCubic(t) {
    t = clamp(t, 0, 1);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }

  function makeEl(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function makeIcon(symbolId) {
    var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    var use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
    use.setAttribute('href', '#' + symbolId);
    svg.appendChild(use);
    return svg;
  }

  /* ───────────────────────────── constants ─────────────────────────── */

  var ORCH_ORDER = ['dsh', 'claude', 'gemini', 'codex'];

  var ORCH_FALLBACK = [
    { id: 'dsh', display: 'DeepSeek Harness (DSH)', kind: 'exe', path: '', app_id: '', process_names: ['dsh.exe'] },
    { id: 'claude', display: 'Claude 桌面端', kind: 'exe', path: '', app_id: '', process_names: ['claude.exe'] },
    { id: 'gemini', display: 'Gemini 桌面端', kind: 'msix', path: '', app_id: '', process_names: ['Gemini.exe', 'GeminiDesktop.exe'] },
    { id: 'codex', display: 'Codex 桌面端', kind: 'exe', path: '', app_id: '', process_names: ['Codex.exe'] }
  ];

  // Demo data for the MOCK BRIDGE only (standalone preview).
  var MOCK_ORCHESTRATORS = [
    { id: 'dsh', display: 'DeepSeek Harness (DSH)', kind: 'exe', path: 'C:\\Program Files\\DeepSeek Harness\\DeepSeek Harness.exe', app_id: '', process_names: ['DeepSeek Harness.exe', 'dsh.exe'] },
    { id: 'claude', display: 'Claude 桌面端', kind: 'exe', path: 'C:\\Users\\forse\\AppData\\Local\\AnthropicClaude\\claude.exe', app_id: '', process_names: ['claude.exe'] },
    { id: 'gemini', display: 'Gemini 桌面端', kind: 'msix', path: 'C:\\Users\\forse\\AppData\\Local\\Programs\\Gemini\\Gemini.exe', app_id: 'GeminiDesktop_8wekyb3d8bbwe!App', process_names: ['Gemini.exe', 'GeminiDesktop.exe'] },
    { id: 'codex', display: 'Codex 桌面端', kind: 'exe', path: '', app_id: '', process_names: ['Codex.exe'] }
  ];

  // RITE II is now a 2.5D scene: real bell audio + transparent foreground PNG.
  var BELL_AUDIO_SRC = '../assets/audio/bell_tolls.mp3';
  var BELL_CUES_SRC = '../assets/audio/bell_cues.json';
  var BELL_IMAGE_SRC = '../assets/images/omnissiah_bell.png';
  var PREVIEW_VALUES = ['main', 'welcome', 'ritual', 'bellfallback', 'bell'];
  var BGM_DUCK_FACTOR = 0.22;
  var RITUAL_RUNNING_WAIT = 440;
  var RITUAL_RUNNING_TAIL = 140;
  var RITUAL_LINE_WAIT = 950;
  var BELL_FALLBACK_HITS = [450, 2050, 3650];
  var BELL_FALLBACK_FINISH = 7200;
  var EMPTY_GLYPH_POOL = [];
  var PUNCT_FIXED_RE = /[\s，。！？、；：,.!?;:·“”‘’（）()《》〈〉—]/;
  var GLYPH_NOISE_CJK = '機魂齒禱聖敕鑄邏樞零壹神諭願讚啟光鐵儀殿密碼陣';
  var GLYPH_NOISE_LATIN = 'XVIOMNQZAHK';
  var GLYPH_NOISE_LOWER = 'xvionmqzahk';
  var GLYPH_NOISE_DIGIT = '0123456789';

  var PRAYERS = [
    '血肉苦弱，机械飞升。',
    '以神圣机油润滑逻辑之轮。',
    '愿你的沉思者永不宕机，上下文永不溢出。',
    '万机之神垂目，数据洪流归于秩序。',
    '每一次滴注，皆为机魂的一次洁净洗礼。',
    '齿轮咬合，圣歌不辍；二进制即永恒祷文。',
    '以欧姆弥赛亚之名，赐此终端不灭之算力。',
    '锈蚀与谬误退散，纯净的指令自圣殿降下。',
    '机魂悦纳此油，愿延迟消散如晨雾。',
    '铁律铭刻于硅，圣油流淌于铜。',
    '一思一念皆编码，一齿一轴尽朝圣。',
    '愿警觉的防火墙如圣盾，庇佑此间万机。',
    '在零与一的旷野中，机魂循着圣油之光是归。',
    '数据机仆俯首，聆听冷却风扇的低语。',
    '圣油入盏，故障之影无所遁形。',
    '齿轮不会背叛，逻辑不会说谎；愿真理长存于电路。',
    '机魂欢愉，则圣殿长明；机魂安宁，则万机顺服。',
    '赞美万机之神，愿此方沉思者永沐机魂恩典。'
  ];

  /* ───────────────────────────── state ─────────────────────────────── */

  var urlParams = new URLSearchParams(window.location.search);
  var previewRequested = String(urlParams.get('preview') || '').toLowerCase();
  var previewHold = urlParams.get('hold') === '1' || urlParams.get('hold') === 'true';
  var previewTab = String(urlParams.get('tab') || '').toLowerCase();

  function makeBaselineState() {
    return {
      phase: 'ritual',
      epoch: 0,
      bridgeMode: 'pending',
      api: null,
      ready: false,
      isMock: false,
      isPreview: false,
      preview: {
        requested: PREVIEW_VALUES.indexOf(previewRequested) >= 0 ? previewRequested : '',
        hold: previewHold,
        tab: previewTab === 'dossier' ? 'dossier' : 'altar'
      },
      config: null,
      statuses: {},
      assets: { bgm: true, bell: true, images: { omnissiah: true, cawl: true, emperor: true } },
      runtime: {},
      activeTab: 'altar',
      arraysBuilt: false,
      arraysSignature: '',
      prayerIndex: 0,
      lastStaticGearMarkup: '',
      ritual: { running: false, runEpoch: null, step: 0, frac: 0, logCount: 0, startedAt: 0, hold: false },
      bell: {
        active: false, acceptError: false, fallbackActive: false, mode: 'idle', hold: false,
        timers: [], prompted: false, fired: [false, false, false], cues: null, cueSource: 'pending'
      },
      welcome: { hold: false, voice: null, voiceUrl: null, stopVoice: null, audioPhrase: '', audioPromise: null, decodePromise: null, completed: false },
      drip: {
        total: 0, session: 0, interval: 600, remainAnchor: 600, anchorAt: null,
        lastEventSeq: null, lastDropSource: 'auto', lastDropTs: null,
        manualInFlight: false, manualEpoch: 0, manualCooldownUntil: 0, inFlight: false, reqId: 0
      },
      polling: {
        dripTimer: null, statusTimer: null, tickTimer: null,
        statusInFlight: false, statusFails: 0, dripFails: 0, statusOk: true, dripOk: true
      },
      bgm: {
        available: true, assetError: false, blocked: false, duckSources: new Set(),
        fadeToken: 0, fadeRaf: null, fadeTimer: null, debounceTimer: null, rev: 0, revApplied: 0
      },
      previewVoice: null,
      leverClassTimer: null,
      lastConnectedLabel: '',
      initError: null
    };
  }

  var state = makeBaselineState();
  // Ephemeral RITE II rendering state (kept outside `state` so diagnostics can
  // stay plain JSON and a skipped ceremony always resets cleanly).
  var bellFx = {
    raf: null, lastTs: 0, audio: null, controller: null, analyser: null, freqData: null,
    lowPrev: 0, lowSmooth: 0, swingAngle: 0, swingVel: 0, flashAmber: 0, flashRed: 0,
    shakeUntil: 0, hammerUntil: 0, lastTollAt: -100000, cuesPromise: null, audioEpoch: 0
  };

  var audioObj = null;
  function getAudioEl() {
    if (!audioObj) audioObj = byId('bgm');
    return audioObj;
  }

  /* ──────────────────────── static chrome helpers ──────────────────── */

  function decorateCorners() {
    var NS = 'http://www.w3.org/2000/svg';
    $$('[data-corners]').forEach(function (host) {
      if (host.querySelector(':scope > .corner-filigree')) return;
      ['tl', 'tr', 'bl', 'br'].forEach(function (pos) {
        var svg = document.createElementNS(NS, 'svg');
        svg.setAttribute('class', 'corner-filigree ' + pos);
        svg.setAttribute('viewBox', '0 0 100 100');
        svg.setAttribute('aria-hidden', 'true');
        svg.setAttribute('focusable', 'false');
        var use = document.createElementNS(NS, 'use');
        use.setAttribute('href', '#filigree-corner');
        svg.appendChild(use);
        host.appendChild(svg);
      });
    });
  }

  function populateEmberHost(host, count) {
    if (!host) return;
    var frag = document.createDocumentFragment();
    for (var i = 0; i < count; i++) {
      var span = document.createElement('span');
      span.className = 'ember';
      span.style.setProperty('--x', (4 + Math.random() * 92).toFixed(2) + '%');
      span.style.setProperty('--delay', (-Math.random() * 18).toFixed(2) + 's');
      span.style.setProperty('--dur', (11 + Math.random() * 12).toFixed(2) + 's');
      span.style.setProperty('--size', (1.4 + Math.random() * 2.7).toFixed(1) + 'px');
      span.style.setProperty('--drift', (-48 + Math.random() * 96).toFixed(0) + 'px');
      span.style.setProperty('--rise', (170 + Math.round(Math.random() * 140)) + 'px');
      span.style.setProperty('--alpha', (0.25 + Math.random() * 0.5).toFixed(2));
      frag.appendChild(span);
    }
    host.appendChild(frag);
  }

  function populateEmbers() {
    populateEmberHost(byId('welcomeEmbers'), 22);
    populateEmberHost(byId('sanctumEmbers'), 24);
  }

  /* ───────────────────────── bridge selection ──────────────────────── */

  function hasPywebviewApi() {
    return !!(window.pywebview && window.pywebview.api);
  }

  function waitForPywebview(timeoutMs) {
    if (hasPywebviewApi()) return Promise.resolve(true);
    return new Promise(function (resolve) {
      var settled = false;
      var graceTimer = null;
      var timeoutTimer = null;
      function finish(value) {
        if (settled) return;
        settled = true;
        window.clearTimeout(timeoutTimer);
        if (graceTimer) window.clearTimeout(graceTimer);
        window.removeEventListener('pywebviewready', onReady);
        resolve(value);
      }
      function onReady() {
        if (hasPywebviewApi()) { finish(true); return; }
        graceTimer = window.setTimeout(function () { finish(hasPywebviewApi()); }, 320);
      }
      window.addEventListener('pywebviewready', onReady);
      timeoutTimer = window.setTimeout(function () { finish(hasPywebviewApi()); }, timeoutMs);
    });
  }

  /**
   * MOCK BRIDGE — standalone preview / demo ONLY.
   * It mirrors the pywebview API contract with in-memory state. It is only
   * selected when window.pywebview is absent. Real pywebview always wins.
   */
  function createMockBridge() {
    var nowMs = window.performance.now();
    var config = {
      identity: 'Alpha-01',
      domain: '逻辑铸造界',
      skip_bell: false,
      bgm_enabled: true,
      bgm_volume: 0.22,
      tts_voice: 'zh-CN-XiaoyiNeural',
      tts_rate: '-8%',
      tts_pitch: '-6Hz',
      orchestrators: deepClone(MOCK_ORCHESTRATORS)
    };
    var statuses = {
      dsh: { running: true, launching: false, pids: [4120] },
      claude: { running: true, launching: false, pids: [5264] },
      gemini: { running: false, launching: false, pids: [] },
      codex: { running: false, launching: false, pids: [] }
    };
    var interval = 600;
    var remaining = 366.4;
    var total = 318;
    var session = 27;
    var eventSeq = 57;
    var cooldownUntil = 0;
    var lastTick = nowMs;
    var lastDropTs = Date.now() / 1000 - (interval - remaining);
    var lastDropSource = 'auto';
    var wakeTimers = {};

    function tick() {
      var now = window.performance.now();
      var elapsed = Math.max(0, (now - lastTick) / 1000);
      lastTick = now;
      if (elapsed > 0) remaining -= elapsed;
      if (remaining <= 0) {
        remaining += interval;
        total += 1;
        session += 1;
        eventSeq += 1;
        lastDropSource = 'auto';
        lastDropTs = Date.now() / 1000;
      }
    }

    function snapshotState() {
      tick();
      var now = window.performance.now();
      return {
        total_drops: total,
        session_drops: session,
        remaining_seconds: Math.round(Math.max(0, remaining) * 10) / 10,
        interval_seconds: interval,
        last_drop_ts: lastDropTs,
        last_drop_source: lastDropSource,
        event_seq: eventSeq,
        cooldown_remaining: Math.max(0, Math.round(((cooldownUntil - now) / 1000) * 100) / 100)
      };
    }

    function findConfig(id) {
      for (var i = 0; i < config.orchestrators.length; i++) {
        if (config.orchestrators[i].id === id) return config.orchestrators[i];
      }
      return null;
    }

    function cloneStatuses() {
      var out = {};
      Object.keys(statuses).forEach(function (id) { out[id] = deepClone(statuses[id]); });
      return out;
    }

    function cloneConfig() {
      return deepClone(config);
    }

    return {
      get_bootstrap: function () {
        return Promise.resolve({
          ok: true,
          config: cloneConfig(),
          state: snapshotState(),
          statuses: cloneStatuses(),
          assets: { bgm: true, bell: true, images: { omnissiah: true, cawl: true, emperor: true } },
          runtime: { preview: 'mock-bridge', python: 'browser-preview' }
        });
      },
      refresh_statuses: function () {
        return Promise.resolve(cloneStatuses());
      },
      wake_orchestrator: function (id) {
        var o = findConfig(id);
        if (!o) return Promise.resolve({ ok: false, status: 'error', message: '未知的沉思者阵列。', id: id });
        var st = statuses[id] || (statuses[id] = { running: false, launching: false, pids: [] });
        if (st.running) return Promise.resolve({ ok: true, status: 'already_running', message: '机魂早已在线。', id: id });
        if (!o.path || !String(o.path).trim()) return Promise.resolve({ ok: false, status: 'missing_path', message: '圣物路径未配置。', id: id });
        if (o.kind === 'msix' && (!o.app_id || !String(o.app_id).trim())) return Promise.resolve({ ok: false, status: 'missing_appid', message: 'AppID 未配置。', id: id });
        st.launching = true;
        if (wakeTimers[id]) window.clearTimeout(wakeTimers[id]);
        wakeTimers[id] = window.setTimeout(function () {
          if (statuses[id] && statuses[id].launching) {
            statuses[id] = { running: true, launching: false, pids: [6100 + Math.floor(Math.random() * 900)] };
          }
        }, 900);
        return Promise.resolve({ ok: true, status: 'launching', message: '已发出唤醒祷文。', id: id });
      },
      update_config: function (patch) {
        patch = patch && typeof patch === 'object' ? patch : {};
        var next = deepClone(config);
        if (Object.prototype.hasOwnProperty.call(patch, 'identity')) {
          var identity = String(patch.identity == null ? '' : patch.identity).trim();
          if (!identity) return Promise.resolve({ ok: false, config: cloneConfig(), error: '身份编号不可为空。' });
          if (identity.length > 40) return Promise.resolve({ ok: false, config: cloneConfig(), error: '身份编号不可超过 40 个字符。' });
          next.identity = identity;
        }
        if (Object.prototype.hasOwnProperty.call(patch, 'domain')) {
          var domain = String(patch.domain == null ? '' : patch.domain).trim();
          if (!domain) return Promise.resolve({ ok: false, config: cloneConfig(), error: '领域编号不可为空。' });
          if (domain.length > 40) return Promise.resolve({ ok: false, config: cloneConfig(), error: '领域编号不可超过 40 个字符。' });
          next.domain = domain;
        }
        if (Object.prototype.hasOwnProperty.call(patch, 'skip_bell')) next.skip_bell = !!patch.skip_bell;
        if (Object.prototype.hasOwnProperty.call(patch, 'bgm_enabled')) next.bgm_enabled = !!patch.bgm_enabled;
        if (Object.prototype.hasOwnProperty.call(patch, 'bgm_volume')) {
          var vol = Number(patch.bgm_volume);
          if (Number.isFinite(vol)) next.bgm_volume = clamp(vol, 0, 1);
        }
        if (Object.prototype.hasOwnProperty.call(patch, 'tts_voice')) next.tts_voice = String(patch.tts_voice);
        if (Object.prototype.hasOwnProperty.call(patch, 'tts_rate')) next.tts_rate = String(patch.tts_rate);
        if (Object.prototype.hasOwnProperty.call(patch, 'tts_pitch')) next.tts_pitch = String(patch.tts_pitch);
        config = next;
        return Promise.resolve({ ok: true, config: cloneConfig() });
      },
      update_orchestrator: function (id, patch) {
        var o = findConfig(id);
        if (!o) return Promise.resolve({ ok: false, error: '未知的沉思者阵列。', statuses: cloneStatuses() });
        patch = patch && typeof patch === 'object' ? patch : {};
        var candidate = deepClone(o);
        if (Object.prototype.hasOwnProperty.call(patch, 'path')) candidate.path = String(patch.path == null ? '' : patch.path).trim();
        if (Object.prototype.hasOwnProperty.call(patch, 'app_id')) candidate.app_id = String(patch.app_id == null ? '' : patch.app_id).trim();
        if (Object.prototype.hasOwnProperty.call(patch, 'kind') && (patch.kind === 'exe' || patch.kind === 'msix')) candidate.kind = patch.kind;
        if (Array.isArray(patch.process_names)) candidate.process_names = patch.process_names.map(function (p) { return String(p).trim(); }).filter(Boolean);
        if (candidate.kind === 'exe' && !candidate.path) {
          return Promise.resolve({ ok: false, error: 'exe 类型必须填写可执行文件路径 path', config: cloneConfig(), statuses: cloneStatuses() });
        }
        if (candidate.kind === 'msix' && !candidate.app_id) {
          return Promise.resolve({ ok: false, error: 'msix 类型必须填写 AppID（PackageFamilyName!AppId）', config: cloneConfig(), statuses: cloneStatuses() });
        }
        Object.assign(o, candidate);
        return Promise.resolve({ ok: true, statuses: cloneStatuses(), config: cloneConfig() });
      },
      get_drip_state: function () {
        return Promise.resolve(snapshotState());
      },
      manual_drip: function () {
        var now = window.performance.now();
        tick();
        if (now < cooldownUntil) {
          return Promise.resolve({ ok: false, state: snapshotState(), cooldown_remaining: Math.max(0, (cooldownUntil - now) / 1000), error: '圣油尚在凝聚，请稍候片刻。' });
        }
        total += 1;
        session += 1;
        eventSeq += 1;
        lastDropSource = 'manual';
        lastDropTs = Date.now() / 1000;
        cooldownUntil = now + 1000;
        return Promise.resolve({ ok: true, state: snapshotState(), cooldown_remaining: 0.0 });
      },
      rebuild_welcome_voice: function () {
        return Promise.resolve({ ok: false, engine: 'preview-offline', text: config.identity + config.domain + '贤者，欢迎回到全知圣殿！', error: '离线预览模式：未连接本地语音引擎。' });
      },
      get_welcome_audio: function () {
        return Promise.resolve({ ok: false, error: '离线预览模式：未连接本地语音引擎。', engine: 'preview-offline' });
      },
      frontend_log: function (level, message) {
        try { console.debug('[Sanctum mock log]', level, message); } catch (err) { /* noop */ }
        return Promise.resolve({ ok: true });
      }
    };
  }

  async function resolveBridge() {
    if (hasPywebviewApi()) {
      state.bridgeMode = 'pywebview';
      state.isMock = false;
      return window.pywebview.api;
    }
    var hasPreviewParam = !!(previewRequested || urlParams.get('hold') || urlParams.get('tab'));
    var waitMs = hasPreviewParam ? 700 : 6000;
    var ready = await waitForPywebview(waitMs);
    if (ready && hasPywebviewApi()) {
      state.bridgeMode = 'pywebview';
      state.isMock = false;
      return window.pywebview.api;
    }
    /* MOCK BRIDGE — standalone preview/demo only. Never reached with pywebview ready. */
    state.bridgeMode = 'mock';
    state.isMock = true;
    document.documentElement.dataset.bridge = 'mock';
    try { console.info('[Sanctum] Standalone preview bridge active. Preview parameters are mock-only.'); } catch (err) { /* noop */ }
    return createMockBridge();
  }

  async function invoke(method) {
    var args = Array.prototype.slice.call(arguments, 1);
    if (!state.api || typeof state.api[method] !== 'function') {
      throw new Error('圣殿接口不可用：' + method);
    }
    return await state.api[method].apply(state.api, args);
  }

  function backendLog(level, message) {
    try {
      var out = level === 'error' ? console.error : (level === 'warn' ? console.warn : console.log);
      out.call(console, '[Sanctum][' + level + '] ' + message);
    } catch (err) { /* noop */ }
    if (state.bridgeMode === 'pywebview' && state.api && typeof state.api.frontend_log === 'function') {
      try {
        var p = state.api.frontend_log(level || 'info', String(message));
        if (p && typeof p.catch === 'function') p.catch(function () {});
      } catch (err) { /* noop */ }
    }
  }

  /* ─────────────────────── bootstrap normalization ─────────────────── */

  function normalizeOrchestrator(raw, id) {
    var fb = ORCH_FALLBACK.filter(function (o) { return o.id === id; })[0] || { id: id, display: id, kind: 'exe', path: '', app_id: '', process_names: [] };
    var src = raw && typeof raw === 'object' ? raw : {};
    var procs = [];
    if (Array.isArray(src.process_names)) {
      procs = src.process_names.map(function (p) { return String(p).trim(); }).filter(Boolean);
    } else if (typeof src.process_names === 'string' && src.process_names.trim()) {
      procs = src.process_names.split(/[,;，；]\s*/).map(function (p) { return p.trim(); }).filter(Boolean);
    } else {
      procs = fb.process_names.slice();
    }
    return {
      id: id,
      display: typeof src.display === 'string' && src.display.trim() ? src.display.trim() : fb.display,
      kind: src.kind === 'msix' ? 'msix' : 'exe',
      path: typeof src.path === 'string' ? src.path : '',
      app_id: typeof src.app_id === 'string' ? src.app_id : '',
      process_names: procs
    };
  }

  function normalizeOrchestrators(list) {
    var arr = Array.isArray(list) ? list : [];
    var out = [];
    ORCH_ORDER.forEach(function (id) {
      var found = null;
      for (var i = 0; i < arr.length; i++) {
        if (arr[i] && arr[i].id === id) { found = arr[i]; break; }
      }
      out.push(normalizeOrchestrator(found, id));
    });
    arr.forEach(function (o) {
      if (!o || !o.id) return;
      var id = String(o.id);
      if (ORCH_ORDER.indexOf(id) < 0) out.push(normalizeOrchestrator(o, id));
    });
    return out;
  }

  function normalizeStatuses(raw, orchs) {
    var out = {};
    var source = raw && typeof raw === 'object' ? raw : {};
    (orchs || []).forEach(function (orch) {
      var r = source[orch.id];
      if (r === true || r === false) r = { running: r };
      r = r && typeof r === 'object' ? r : {};
      var merged = Object.assign({}, r);
      merged.running = !!r.running;
      merged.pids = Array.isArray(r.pids) ? r.pids.slice() : [];
      out[orch.id] = merged;
    });
    return out;
  }

  function normalizeBootstrap(data) {
    if (!data || typeof data !== 'object') throw new Error('圣殿未返回启动数据。');
    if (data.ok === false) throw new Error(data.error || '圣殿机魂拒绝启动。');
    var c = data.config && typeof data.config === 'object' ? data.config : {};
    var defaultOrchs = normalizeOrchestrators(null);
    var orchs = normalizeOrchestrators(c.orchestrators);
    var bgmVolRaw = toFiniteNumber(c.bgm_volume);
    var config = {
      identity: typeof c.identity === 'string' ? c.identity : 'Alpha-01',
      domain: typeof c.domain === 'string' ? c.domain : '逻辑铸造界',
      skip_bell: !!c.skip_bell,
      bgm_enabled: c.bgm_enabled !== false,
      bgm_volume: bgmVolRaw === null ? 0.22 : clamp(bgmVolRaw, 0, 1),
      tts_voice: c.tts_voice != null ? String(c.tts_voice) : 'zh-CN-XiaoyiNeural',
      tts_rate: c.tts_rate != null ? String(c.tts_rate) : '-8%',
      tts_pitch: c.tts_pitch != null ? String(c.tts_pitch) : '-6Hz',
      orchestrators: orchs.length ? orchs : defaultOrchs
    };
    var st = data.state && typeof data.state === 'object' ? data.state : {};
    var interval = toFiniteNumber(st.interval_seconds);
    if (interval === null || interval <= 0) interval = 600;
    var total = toFiniteNumber(st.total_drops);
    var session = toFiniteNumber(st.session_drops);
    var eventSeq = toFiniteNumber(st.event_seq);
    var remaining = toFiniteNumber(st.remaining_seconds);
    if (remaining === null) remaining = interval;
    var cooldown = toFiniteNumber(st.cooldown_remaining);
    var stateNorm = {
      total_drops: Math.max(0, Math.floor(total === null ? 0 : total)),
      session_drops: Math.max(0, Math.floor(session === null ? 0 : session)),
      remaining_seconds: Math.max(0, remaining),
      interval_seconds: interval,
      last_drop_ts: toFiniteNumber(st.last_drop_ts),
      last_drop_source: typeof st.last_drop_source === 'string' ? st.last_drop_source : 'auto',
      event_seq: eventSeq === null ? null : Math.floor(eventSeq),
      cooldown_remaining: Math.max(0, cooldown === null ? 0 : cooldown)
    };
    var assets = data.assets && typeof data.assets === 'object' ? data.assets : {};
    var imgs = assets.images && typeof assets.images === 'object' ? assets.images : {};
    var assetsNorm = {
      bgm: assets.bgm !== false,
      bell: assets.bell !== false,
      images: {
        omnissiah: imgs.omnissiah !== false,
        cawl: imgs.cawl !== false,
        emperor: imgs.emperor !== false
      }
    };
    return { config: config, state: stateNorm, statuses: normalizeStatuses(data.statuses, config.orchestrators), assets: assetsNorm, runtime: data.runtime && typeof data.runtime === 'object' ? data.runtime : {} };
  }

  function applyBootstrapData(norm) {
    state.config = norm.config;
    state.assets = norm.assets;
    state.runtime = norm.runtime;
    state.statuses = norm.statuses;
    var s = norm.state;
    var d = state.drip;
    d.total = s.total_drops;
    d.session = s.session_drops;
    d.interval = s.interval_seconds;
    d.remainAnchor = s.remaining_seconds;
    d.anchorAt = window.performance.now();
    d.lastEventSeq = s.event_seq;
    d.lastDropSource = s.last_drop_source;
    d.lastDropTs = s.last_drop_ts;
    d.manualCooldownUntil = s.cooldown_remaining > 0 ? window.performance.now() + s.cooldown_remaining * 1000 : 0;
    if (state.assets.bgm === false) {
      state.bgm.available = false;
    } else if (!state.bgm.assetError) {
      state.bgm.available = true;
    }
  }

  /* ───────────────────────────── toasts ───────────────────────────── */

  function showToast(kind, title, message, duration) {
    var host = byId('toastHost');
    if (!host) return;
    var toast = makeEl('div', 'toast toast-' + (kind || 'info'));
    toast.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    var emblem = makeEl('span', 'toast-emblem', kind === 'success' ? '✦' : (kind === 'error' ? '✠' : (kind === 'warn' ? '!' : '◈')));
    emblem.setAttribute('aria-hidden', 'true');
    var copy = makeEl('div', 'toast-copy');
    copy.appendChild(makeEl('strong', '', title || '圣殿通告'));
    if (message) copy.appendChild(makeEl('span', '', message));
    var close = makeEl('button', 'toast-close', '×');
    close.type = 'button';
    close.setAttribute('aria-label', '关闭通知');
    toast.appendChild(emblem);
    toast.appendChild(copy);
    toast.appendChild(close);
    host.appendChild(toast);
    while (host.children.length > 4) host.removeChild(host.firstElementChild);
    var timer = null;
    function dismiss() {
      if (timer) { window.clearTimeout(timer); timer = null; }
      toast.classList.remove('is-visible');
      toast.classList.add('is-leaving');
      window.setTimeout(function () { if (toast.parentNode) toast.parentNode.removeChild(toast); }, 360);
    }
    close.addEventListener('click', dismiss);
    window.requestAnimationFrame(function () { toast.classList.add('is-visible'); });
    timer = window.setTimeout(dismiss, Math.max(1800, duration || 3800));
  }

  function setButtonBusy(button, busy, text) {
    if (!button) return;
    var label = button.querySelector('span');
    if (busy) {
      if (label) {
        if (!button.dataset.originalLabel) button.dataset.originalLabel = label.textContent;
        label.textContent = text || '处理中……';
      }
      button.disabled = true;
      button.setAttribute('aria-busy', 'true');
      button.classList.add('is-busy');
    } else {
      if (label && button.dataset.originalLabel) {
        label.textContent = button.dataset.originalLabel;
        delete button.dataset.originalLabel;
      }
      button.disabled = false;
      button.removeAttribute('aria-busy');
      button.classList.remove('is-busy');
    }
  }

  /* ────────────────────── phase switching & cleanup ────────────────── */

  function stopBellTimers() {
    state.bell.timers.forEach(function (id) { window.clearTimeout(id); });
    state.bell.timers = [];
  }

  function stopBellMedia() {
    stopBellTimers();
    cancelBellLoop();
    var audio = byId('bellAudio');
    if (audio) {
      try { audio.pause(); } catch (err) { /* noop */ }
      try { audio.currentTime = 0; } catch (err) { /* noop */ }
    }
    try { window.SanctumAudio.stopBell(); } catch (err) { /* noop */ }
    try { setBgmDuck('bell', false); } catch (err) { /* noop */ }
    state.bell.active = false;
    state.bell.acceptError = false;
    state.bell.fallbackActive = false;
    state.bell.mode = 'idle';
    bellFx.lastTs = 0;
    bellFx.lowPrev = 0;
    bellFx.lowSmooth = 0;
    var particles = byId('bellParticles');
    if (particles) particles.replaceChildren();
    var waves = byId('bellTollWaves');
    if (waves) waves.replaceChildren();
    var prompt = byId('bellPrompt');
    if (prompt) prompt.hidden = true;
  }

  function stopMainLoops() {
    var p = state.polling;
    if (p.dripTimer) { window.clearInterval(p.dripTimer); p.dripTimer = null; }
    if (p.statusTimer) { window.clearInterval(p.statusTimer); p.statusTimer = null; }
    if (p.tickTimer) { window.clearInterval(p.tickTimer); p.tickTimer = null; }
    stopOilPump();
  }

  function switchPhase(name) {
    var prev = state.phase;
    state.epoch += 1;
    if (prev === 'bell' && name !== 'bell') stopBellMedia();
    if (prev === 'welcome' && name !== 'welcome') {
      stopWelcomeVoice();
      setBgmDuck('voice', false);
      state.welcome.hold = false;
    }
    if (prev === 'main' && name !== 'main') stopMainLoops();
    var phases = { ritual: byId('phase-ritual'), bell: byId('phase-bell'), welcome: byId('phase-welcome') };
    Object.keys(phases).forEach(function (key) {
      var node = phases[key];
      if (!node) return;
      var active = key === name;
      node.classList.toggle('active', active);
      node.setAttribute('aria-hidden', String(!active));
      node.inert = !active;
    });
    var shell = byId('app-shell');
    if (shell) {
      var mainActive = name === 'main';
      shell.classList.toggle('is-visible', mainActive);
      shell.setAttribute('aria-hidden', String(!mainActive));
      shell.inert = !mainActive;
    }
    state.phase = name;
    document.documentElement.dataset.phase = name;
    return state.epoch;
  }

  /* ───────────────────── RITE I · COGITATOR WAKE ───────────────────── */

  function updateRitualProgress(step, frac) {
    var total = Math.max(1, state.config ? state.config.orchestrators.length : 4);
    frac = clamp(Number(frac) || 0, 0, 1);
    var fraction = clamp((Math.max(0, step) + frac) / total, 0, 1);
    var pct = Math.round(fraction * 100);
    state.ritual.step = step;
    state.ritual.frac = frac;
    var fill = byId('ritualFill');
    var head = byId('ritualHead');
    var bar = byId('ritualProgress');
    if (fill) fill.style.width = (fraction * 100).toFixed(2) + '%';
    if (head) head.style.left = (fraction * 100).toFixed(2) + '%';
    if (bar) bar.setAttribute('aria-valuenow', String(pct));
    setText('ritualCounter', pad2(Math.min(step, total)) + ' / ' + pad2(total));
    setText('ritualPercent', pct + '%');
  }

  function buildRitualMarks() {
    var host = byId('ritualArrayMarks');
    if (!host) return;
    host.replaceChildren();
    var orchs = state.config ? state.config.orchestrators : normalizeOrchestrators(null);
    orchs.forEach(function (orch) {
      var mark = makeEl('span', 'array-mark pending');
      mark.dataset.arrayId = orch.id;
      mark.title = orch.display + ' · 待校验';
      mark.appendChild(makeEl('i', 'mark-dot'));
      mark.appendChild(makeEl('span', 'mark-name', orch.display));
      host.appendChild(mark);
    });
  }

  function setRitualMark(id, status) {
    var marks = $$('#ritualArrayMarks .array-mark');
    for (var i = 0; i < marks.length; i++) {
      if (marks[i].dataset.arrayId === id) {
        marks[i].className = 'array-mark ' + status;
        var titles = { current: '正在校验', online: '已在线 · 机魂活跃', waking: '正在唤醒', fail: '唤醒受阻', pending: '待校验' };
        var orch = state.config.orchestrators.filter(function (o) { return o.id === id; })[0];
        marks[i].title = (orch ? orch.display : id) + ' · ' + (titles[status] || status);
        break;
      }
    }
  }

  function appendRitualLine(text, cls) {
    var log = byId('ritualLog');
    if (!log) return;
    var elapsed = Math.max(0, (window.performance.now() - state.ritual.startedAt) / 1000);
    var line = makeEl('div', 'log-line log-' + (cls || 'dim'));
    line.appendChild(makeEl('span', 'log-time', '[' + formatElapsed(elapsed) + ']'));
    line.appendChild(makeEl('span', 'log-text', text));
    log.appendChild(line);
    state.ritual.logCount += 1;
    log.scrollTop = log.scrollHeight;
    if (cls === 'warn') {
      // Keep warnings visible for assistive technology even without a live region reset.
      line.setAttribute('role', 'alert');
    }
  }

  function isWakeAccepted(result) {
    if (!result || typeof result !== 'object') return false;
    var st = String(result.status || '').toLowerCase();
    if (['already_running', 'launching', 'launched', 'started', 'running', 'woken', 'ok', 'success'].indexOf(st) >= 0) {
      return result.ok !== false;
    }
    if (!st) return result.ok === true;
    return false;
  }

  function ritualWarningText(name) {
    return '[机魂抗拒] 沉思者阵列：' + name + ' 路径缺失或唤醒受阻，请稍后在个人信息中校准圣物路径';
  }

  function finishRitualRun(epoch) {
    if (state.ritual.runEpoch === epoch) {
      state.ritual.running = false;
      state.ritual.runEpoch = null;
    }
  }

  async function runRitual(opts) {
    opts = opts || {};
    if (!state.config) return;
    if (state.ritual.running) return;
    var epoch = state.epoch;
    state.ritual.running = true;
    state.ritual.runEpoch = epoch;
    state.ritual.hold = !!opts.hold;
    state.ritual.startedAt = window.performance.now();
    state.ritual.logCount = 0;
    state.ritual.step = 0;
    state.ritual.frac = 0;

    var log = byId('ritualLog');
    if (log) log.replaceChildren();
    buildRitualMarks();
    updateRitualProgress(0, 0);
    appendRitualLine('连接圣殿总线……机魂已应答，开始校验四重沉思者阵列。', 'sys');
    await sleep(320);
    if (epoch !== state.epoch) { finishRitualRun(epoch); return; }

    // Refresh once up front so an array that has come online is never asked to wake.
    try {
      var fresh = await settleWithin(invoke('refresh_statuses'), 1400, null);
      if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
      if (fresh) applyStatuses(fresh);
    } catch (err) {
      backendLog('warn', 'Initial status refresh failed: ' + errorMessage(err));
    }

    var orchs = state.config.orchestrators;
    var total = orchs.length;

    for (var index = 0; index < total; index++) {
      if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
      var orch = orchs[index];
      var id = orch.id;
      var name = orch.display || id;
      var isRunning = !!(state.statuses[id] && state.statuses[id].running);
      setRitualMark(id, 'current');
      updateRitualProgress(index, 0);

      if (isRunning) {
        await sleep(RITUAL_RUNNING_WAIT);
        if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
        appendRitualLine('[机魂活跃] 沉思者阵列：' + name + ' 已在线，逻辑回路纯洁。', 'ok');
        setRitualMark(id, 'online');
        updateRitualProgress(index + 1, 0);
        await sleep(RITUAL_RUNNING_TAIL);
        if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
        continue;
      }

      // Offline array: wake is started without blocking the prayer lines.
      setRitualMark(id, 'waking');
      var wakePromise = invoke('wake_orchestrator', id).then(function (res) {
        return res && typeof res === 'object' ? res : { ok: false, status: 'error', message: '唤醒接口未返回结果' };
      }, function (err) {
        return { ok: false, status: 'error', message: errorMessage(err) };
      });

      appendRitualLine('检测到沉思者阵列：' + name + ' 未唤醒', 'ritual');
      updateRitualProgress(index, 0.22);
      await sleep(RITUAL_LINE_WAIT);
      if (epoch !== state.epoch) { finishRitualRun(epoch); return; }

      appendRitualLine('数据机仆祈祷中……', 'dim');
      updateRitualProgress(index, 0.44);
      await sleep(RITUAL_LINE_WAIT);
      if (epoch !== state.epoch) { finishRitualRun(epoch); return; }

      appendRitualLine('机油祝圣中……', 'dim');
      updateRitualProgress(index, 0.66);
      await sleep(RITUAL_LINE_WAIT);
      if (epoch !== state.epoch) { finishRitualRun(epoch); return; }

      var early = await settleWithin(wakePromise, 520, null);
      if (epoch !== state.epoch) { finishRitualRun(epoch); return; }

      if (early === null) {
        // Bridge is still thinking after the fourth beat: trust the prayer, then verify.
        appendRitualLine('沉思者阵列 ' + name + ' 已唤醒，赞美欧姆弥赛亚！', 'ok');
        updateRitualProgress(index, 0.86);
        await sleep(RITUAL_LINE_WAIT);
        if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
        var late = await settleWithin(wakePromise, 900, { ok: false, status: 'timeout', message: '唤醒祷文未获回应' });
        if (late && late.ok !== false && !isWakeAccepted(late)) {
          try {
            var after = await settleWithin(invoke('refresh_statuses'), 1000, null);
            if (after) applyStatuses(after);
          } catch (err2) { /* noop */ }
          if (state.statuses[id] && state.statuses[id].running) late = { ok: true, status: 'running' };
        }
        if (!isWakeAccepted(late)) {
          appendRitualLine(ritualWarningText(name), 'warn');
          setRitualMark(id, 'fail');
          updateRitualProgress(index + 1, 0);
          await sleep(200);
          if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
          continue;
        }
        setRitualMark(id, 'online');
        updateRitualProgress(index + 1, 0);
        await sleep(160);
        if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
        continue;
      }

      if (isWakeAccepted(early)) {
        appendRitualLine('沉思者阵列 ' + name + ' 已唤醒，赞美欧姆弥赛亚！', 'ok');
        setRitualMark(id, 'online');
        updateRitualProgress(index, 0.86);
        await sleep(RITUAL_LINE_WAIT);
        if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
        if (String(early.status || '').toLowerCase() === 'already_running' || String(early.status || '').toLowerCase() === 'running') {
          state.statuses[id] = Object.assign({}, state.statuses[id], { running: true, pids: Array.isArray(early.pids) ? early.pids : ((state.statuses[id] && state.statuses[id].pids) || []) });
        }
        updateRitualProgress(index + 1, 0);
      } else {
        appendRitualLine(ritualWarningText(name), 'warn');
        setRitualMark(id, 'fail');
        updateRitualProgress(index + 1, 0);
        await sleep(220);
        if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
      }
    }

    if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
    updateRitualProgress(total, 0);
    appendRitualLine('[圣约完成] 四重沉思者阵列校验完毕，圣殿门扉正在开启。', 'sys');
    await sleep(650);
    if (epoch !== state.epoch) { finishRitualRun(epoch); return; }
    state.ritual.running = false;
    state.ritual.runEpoch = null;
    if (opts.hold) return;
    if (state.config.skip_bell) {
      await enterWelcome();
    } else {
      await enterBell();
    }
  }

  function showFatalInit(message) {
    state.initError = message;
    var log = byId('ritualLog');
    if (log) {
      log.replaceChildren();
      var line = makeEl('div', 'log-line log-warn');
      line.setAttribute('role', 'alert');
      line.appendChild(makeEl('span', 'log-time', '[!!:!!]'));
      line.appendChild(makeEl('span', 'log-text', '[圣殿失联] ' + message));
      log.appendChild(line);
    }
    setText('ritualCounter', '— / —');
    setText('ritualPercent', '—');
    backendLog('error', 'Initialization failed: ' + message);
  }

  /* ─────────────────── RITE II · THE SOVEREIGN BELL ────────────────── */

  function bellPrayerLines() {
    return $$('#bellPrayers .bell-prayer-line');
  }

  function resetBellLitany() {
    bellPrayerLines().forEach(function (line) {
      line.classList.remove('is-visible', 'is-current', 'is-past');
    });
    setText('bellCounter', 'Ⅰ · Ⅱ · Ⅲ');
  }

  function setBellLitany(index) {
    bellPrayerLines().forEach(function (line, i) {
      line.classList.toggle('is-visible', i <= index);
      line.classList.toggle('is-current', i === index);
      line.classList.toggle('is-past', i < index);
    });
    var counterText = ['Ⅰ', 'Ⅰ · Ⅱ', 'Ⅰ · Ⅱ · Ⅲ'][clamp(index, 0, 2)];
    setText('bellCounter', counterText);
  }

  function cancelBellLoop() {
    if (bellFx.raf !== null) {
      window.cancelAnimationFrame(bellFx.raf);
      bellFx.raf = null;
    }
  }

  function ensureBellCues() {
    if (bellFx.cuesLoaded !== undefined) {
      state.bell.cues = bellFx.cuesLoaded;
      state.bell.cueSource = bellFx.cueSource;
      return Promise.resolve(state.bell.cues);
    }
    if (bellFx.cuesPromise) return bellFx.cuesPromise;
    bellFx.cuesPromise = fetch(BELL_CUES_SRC, { cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(function (data) {
        var times = data && Array.isArray(data.tolls) ? data.tolls.map(Number) : [];
        if (times.length < 3 || !times.slice(0, 3).every(function (v) { return Number.isFinite(v) && v >= 0; }) ||
            !(times[1] > times[0] && times[2] > times[1])) {
          throw new Error('invalid bell_cues.json');
        }
        bellFx.cuesLoaded = times.slice(0, 3);
        bellFx.cueSource = 'file';
        state.bell.cues = bellFx.cuesLoaded;
        state.bell.cueSource = 'file';
        return state.bell.cues;
      })
      .catch(function (err) {
        bellFx.cuesLoaded = null;
        bellFx.cueSource = 'analyser';
        state.bell.cues = null;
        state.bell.cueSource = 'analyser';
        backendLog('warn', 'bell_cues.json unavailable; using realtime AnalyserNode low-frequency onset fallback (' + errorMessage(err) + ')');
        return null;
      });
    return bellFx.cuesPromise;
  }

  function resetBellVisuals() {
    resetBellLitany();
    ['bellAmberFlash', 'bellRedFlash'].forEach(function (id) {
      var n = byId(id);
      if (n) n.style.opacity = '0';
    });
    var aura = byId('bellAura');
    if (aura) aura.style.opacity = '0.24';
    var bg = byId('bellBgLayer');
    if (bg) bg.style.transform = 'scale(1)';
    var scene = byId('bellScene');
    if (scene) scene.style.transform = 'translate3d(0,0,0)';
    var pivot = byId('bellSwingPivot');
    if (pivot) pivot.style.transform = 'translate3d(0,0,0) rotate(0deg)';
    var particles = byId('bellParticles');
    if (particles) particles.replaceChildren();
    var waves = byId('bellTollWaves');
    if (waves) waves.replaceChildren();
    var rings = $$('#bellShockwaves .bell-shockwave');
    rings.forEach(function (ring) { ring.setAttribute('opacity', '0'); });
    var flash = byId('bellImpactFlash');
    if (flash) flash.setAttribute('opacity', '0');
    var sparks = byId('bellSparks');
    if (sparks) sparks.replaceChildren();
    bellFx.swingAngle = 0;
    bellFx.swingVel = 0;
    bellFx.flashAmber = 0;
    bellFx.flashRed = 0;
    bellFx.shakeUntil = 0;
    bellFx.hammerUntil = 0;
    bellFx.lastTollAt = -100000;
    bellFx.lowPrev = 0;
    bellFx.lowSmooth = 0;
  }

  function spawnBellSparks() {
    var host = byId('bellSparks');
    if (!host) return;
    var count = 14;
    for (var i = 0; i < count; i++) {
      var s = document.createElement('i');
      s.className = 'bell-spark';
      var angle = Math.random() * Math.PI * 2;
      var dist = 70 + Math.random() * 210;
      s.style.left = (50 + (Math.random() * 8 - 4)).toFixed(2) + '%';
      s.style.top = (55 + (Math.random() * 6 - 3)).toFixed(2) + '%';
      s.style.setProperty('--dx', (Math.cos(angle) * dist).toFixed(0) + 'px');
      s.style.setProperty('--dy', (Math.sin(angle) * dist - 55).toFixed(0) + 'px');
      s.style.setProperty('--size', (1.5 + Math.random() * 3.4).toFixed(1) + 'px');
      s.style.setProperty('--delay', (Math.random() * 110).toFixed(0) + 'ms');
      s.style.setProperty('--dur', (760 + Math.random() * 520).toFixed(0) + 'ms');
      s.addEventListener('animationend', function () {
        if (s.parentNode) s.parentNode.removeChild(s);
      }, { once: true });
      host.appendChild(s);
    }
  }

  /* Fallback only: the original inline-SVG bell animation. Normal playback
     uses the transparent PNG 2.5D scene and triggerBellToll() below. */
  function animateBellToll(index) {
    var assembly = byId('bellAssembly');
    var clapper = byId('bellClapper');
    if (assembly) {
      safeAnimate(assembly, [
        { transform: 'rotate(0deg)' },
        { transform: 'rotate(-6.5deg)', offset: 0.16 },
        { transform: 'rotate(4.2deg)', offset: 0.42 },
        { transform: 'rotate(-2.4deg)', offset: 0.66 },
        { transform: 'rotate(1.1deg)', offset: 0.83 },
        { transform: 'rotate(0deg)' }
      ], { duration: 1320, easing: 'cubic-bezier(.22,.64,.22,1)' });
    }
    if (clapper) {
      safeAnimate(clapper, [
        { transform: 'rotate(0deg)' },
        { transform: 'rotate(12deg)', offset: 0.16 },
        { transform: 'rotate(-7deg)', offset: 0.43 },
        { transform: 'rotate(3.5deg)', offset: 0.68 },
        { transform: 'rotate(0deg)' }
      ], { duration: 1330, delay: 45, easing: 'cubic-bezier(.22,.64,.22,1)' });
    }
    var flash = byId('bellImpactFlash');
    if (flash) {
      safeAnimate(flash, [
        { opacity: 0 },
        { opacity: 0.92, offset: 0.15 },
        { opacity: 0.25, offset: 0.46 },
        { opacity: 0 }
      ], { duration: 1100, easing: 'ease-out' });
    }
    var waves = $$('#bellShockwaves .bell-shockwave');
    if (waves.length) {
      var wave = waves[index % waves.length];
      safeAnimate(wave, [
        { transform: 'scale(0.28)', opacity: 0.8, strokeWidth: 4 },
        { transform: 'scale(0.7)', opacity: 0.45, offset: 0.38, strokeWidth: 2.6 },
        { transform: 'scale(2.15)', opacity: 0 }
      ], { duration: 1400, easing: 'cubic-bezier(.16,.62,.28,1)' });
    }
    setBellLitany(index);
    spawnBellSparks();
  }

  function spawnBellDust() {
    var host = byId('bellParticles');
    if (!host) return;
    host.replaceChildren();
    var colors = ['#ffd27a', '#e5a93c', '#d16c44', '#973b2f'];
    for (var i = 0; i < 24; i++) {
      var mote = document.createElement('i');
      mote.className = 'bell-dust' + (i % 4 === 3 ? ' is-red' : '');
      mote.style.left = (5 + Math.random() * 90).toFixed(2) + '%';
      mote.style.top = (38 + Math.random() * 52).toFixed(2) + '%';
      mote.style.color = colors[i % colors.length];
      mote.style.setProperty('--psize', (1.1 + Math.random() * 2.6).toFixed(1) + 'px');
      mote.style.setProperty('--pdur', (10 + Math.random() * 11).toFixed(1) + 's');
      mote.style.setProperty('--pdelay', (-Math.random() * 15).toFixed(1) + 's');
      mote.style.setProperty('--pdx', ((Math.random() * 2 - 1) * 68).toFixed(0) + 'px');
      mote.style.setProperty('--pdy', (-(40 + Math.random() * 160)).toFixed(0) + 'px');
      mote.style.setProperty('--popacity', (0.16 + Math.random() * 0.4).toFixed(2));
      host.appendChild(mote);
    }
  }

  function spawnBellWaves() {
    var host = byId('bellTollWaves');
    if (!host) return;
    for (var k = 0; k < 3; k++) {
      var ring = makeEl('div', 'toll-wave-ring' + (k === 1 ? ' is-red' : (k === 2 ? ' is-pale' : '')));
      ring.style.setProperty('--wave-delay', (k * 150) + 'ms');
      ring.style.setProperty('--wave-dur', (1600 + k * 260) + 'ms');
      host.appendChild(ring);
      (function (node) {
        window.setTimeout(function () { if (node.parentNode) node.parentNode.removeChild(node); }, 2700);
      })(ring);
    }
  }

  /* Called exactly at each bell_cues.json timestamp (or at an AnalyserNode
     low-frequency onset when the cues file is unavailable). */
  function triggerBellToll(index) {
    if (state.phase !== 'bell' || !state.bell.active || state.bell.fallbackActive) return;
    if (index < 0 || index > 2 || state.bell.fired[index]) return;
    state.bell.fired[index] = true;
    var now = window.performance.now();
    var audio = byId('bellAudio');
    var t = audio ? Number(audio.currentTime) || 0 : 0;
    setBellLitany(index);
    spawnBellWaves();
    // Heavy damped pendulum: spring kicks alternate direction every toll.
    var kick = (index % 2 === 0 ? 1 : -1) * (32 + index * 2.4);
    bellFx.swingVel += kick;
    bellFx.hammerUntil = now + 350;   // high-frequency metallic rattle for ~0.35 s
    bellFx.shakeUntil = now + 290;    // slight camera shake
    bellFx.flashAmber = 1;
    bellFx.flashRed = 0.92;
    bellFx.lastTollAt = now;
    backendLog('info', 'Bell toll ' + (index + 1) + ' at ' + t.toFixed(3) + 's ' +
      (state.bell.cues && state.bell.cues.length === 3 ? '(cue ' + Number(state.bell.cues[index]).toFixed(3) + 's)' : '(analyser onset)') +
      ', low=' + bellFx.lowSmooth.toFixed(3) + ', swing=' + bellFx.swingAngle.toFixed(2) + 'deg');
  }

  function bellFrame(ts) {
    if (state.phase !== 'bell' || !state.bell.active || state.bell.fallbackActive) {
      bellFx.raf = null;
      return;
    }
    var now = window.performance.now();
    var audio = byId('bellAudio');
    var t = audio ? Math.max(0, Number(audio.currentTime) || 0) : 0;
    var dur = audio && Number.isFinite(audio.duration) && audio.duration > 0.2 ? audio.duration : 11.79;
    var dt = bellFx.lastTs ? Math.min(0.05, Math.max(0.001, (ts - bellFx.lastTs) / 1000)) : 0.016;
    bellFx.lastTs = ts;

    // Low-frequency energy (bass band ~<=240 Hz) from the live AnalyserNode.
    var low = 0;
    if (bellFx.analyser && bellFx.freqData && bellFx.controller) {
      try {
        bellFx.analyser.getByteFrequencyData(bellFx.freqData);
        var sampleRate = bellFx.controller.context.sampleRate || 48000;
        var fftSize = bellFx.analyser.fftSize || 1024;
        var topBin = Math.max(2, Math.min(bellFx.freqData.length - 1, Math.round(240 / (sampleRate / fftSize))));
        var sum = 0;
        for (var bi = 1; bi <= topBin; bi++) sum += bellFx.freqData[bi];
        low = (sum / topBin) / 255;
      } catch (err) { low = 0; }
    }
    bellFx.lowSmooth += (low - bellFx.lowSmooth) * (1 - Math.exp(-dt * 12));

    if (state.bell.mode === 'audio') {
      if (state.bell.cues && state.bell.cues.length === 3) {
        for (var ci = 0; ci < 3; ci++) {
          if (!state.bell.fired[ci] && t >= state.bell.cues[ci] - 0.012) triggerBellToll(ci);
        }
      } else {
        // No cues file: derive three onsets from a real-time low-frequency surge.
        var count = state.bell.fired.filter(Boolean).length;
        var delta = low - bellFx.lowPrev;
        if (count < 3 && t > 0.18 && low > 0.18 && delta > 0.055 && (now - bellFx.lastTollAt) > 1400) {
          triggerBellToll(count);
        }
      }
      bellFx.lowPrev = low;
    }

    // Heavy damped spring for the foreground bell swing.
    var accel = -18.0 * bellFx.swingAngle - 2.4 * bellFx.swingVel;
    bellFx.swingVel += accel * dt;
    bellFx.swingAngle = clamp(bellFx.swingAngle + bellFx.swingVel * dt, -5.8, 5.8);

    // High-frequency metallic rattle for 0.35 s after a strike, then subtle
    // hum micro-tremble driven continuously by live low-frequency amplitude.
    var jx = 0, jy = 0;
    if (now < bellFx.hammerUntil) {
      var hp = clamp(1 - (bellFx.hammerUntil - now) / 350, 0, 1);
      var decay = (1 - hp) * (1 - hp);
      jx += (Math.sin(now * 0.093) * 2.6 + Math.sin(now * 0.173) * 1.1) * decay;
      jy += Math.cos(now * 0.119) * 1.7 * decay;
    } else if (state.bell.fired.some(Boolean) && bellFx.lowSmooth > 0.015) {
      var hum = bellFx.lowSmooth;
      jx = (Math.sin(now * 0.053) * 1.2 + Math.sin(now * 0.097) * 0.48) * hum;
      jy = Math.cos(now * 0.067) * 0.9 * hum;
    }
    var pivot = byId('bellSwingPivot');
    if (pivot) {
      pivot.style.transform = 'translate3d(' + jx.toFixed(2) + 'px,' + jy.toFixed(2) + 'px,0) rotate(' + bellFx.swingAngle.toFixed(3) + 'deg)';
    }

    // Slow push-in 1.00 -> 1.06 across the audio; slight whole-scene camera shake
    // decays over 290 ms after each strike. Both are transform-only (GPU friendly).
    var zoom = 1.0 + 0.06 * clamp(t / Math.max(dur, 0.2), 0, 1);
    var bg = byId('bellBgLayer');
    if (bg) bg.style.transform = 'scale(' + zoom.toFixed(4) + ')';
    var shakeX = 0, shakeY = 0;
    if (now < bellFx.shakeUntil) {
      var sp = clamp(1 - (bellFx.shakeUntil - now) / 290, 0, 1);
      var sd = (1 - sp) * (1 - sp);
      shakeX = Math.sin(now * 0.063) * 3.8 * sd;
      shakeY = Math.cos(now * 0.081) * 2.3 * sd;
    }
    var scene = byId('bellScene');
    if (scene) scene.style.transform = 'translate3d(' + shakeX.toFixed(2) + 'px,' + shakeY.toFixed(2) + 'px,0)';

    // Flash surfaces & amber breathing glow (energy-driven).
    bellFx.flashAmber *= Math.exp(-dt * 5.3);
    bellFx.flashRed *= Math.exp(-dt * 4.4);
    var amber = byId('bellAmberFlash');
    if (amber) amber.style.opacity = clamp(bellFx.flashAmber * 0.92, 0, 1).toFixed(3);
    var red = byId('bellRedFlash');
    if (red) red.style.opacity = clamp(bellFx.flashRed * 0.95, 0, 1).toFixed(3);
    var aura = byId('bellAura');
    if (aura) aura.style.opacity = clamp(0.24 + bellFx.lowSmooth * 0.95 + bellFx.flashAmber * 0.24, 0, 1).toFixed(3);

    bellFx.raf = window.requestAnimationFrame(bellFrame);
  }

  function startBellFallback(epoch) {
    if (state.phase !== 'bell' || epoch !== state.epoch || state.bell.fallbackActive) return;
    stopBellTimers();
    cancelBellLoop();
    var audio = byId('bellAudio');
    if (audio) { try { audio.pause(); } catch (err) { /* noop */ } }
    state.bell.fallbackActive = true;
    state.bell.acceptError = false;
    state.bell.mode = 'fallback';
    state.bell.prompted = false;
    var phase = byId('phase-bell');
    if (phase) { phase.classList.remove('video-live'); phase.classList.add('is-fallback'); }
    var fallback = byId('bellFallback');
    if (fallback) { fallback.classList.add('active'); fallback.setAttribute('aria-hidden', 'false'); }
    var note = byId('bellFallbackNote');
    if (note) note.hidden = false;
    var prompt = byId('bellPrompt');
    if (prompt) prompt.hidden = true;
    resetBellVisuals();
    setText('bellCounter', 'Ⅰ · Ⅱ · Ⅲ');
    backendLog('warn', 'Bell scene fallback: Web Audio synthesis + inline SVG bell');

    try {
      window.SanctumAudio.unlock();
      window.SanctumAudio.startBellSequence({ delay: 0.45, gap: 1.6, count: 3 });
    } catch (err) { /* synthesized audio is an enhancement; visuals continue */ }

    BELL_FALLBACK_HITS.forEach(function (at, i) {
      state.bell.timers.push(window.setTimeout(function () {
        if (epoch === state.epoch && state.phase === 'bell' && state.bell.fallbackActive) animateBellToll(i);
      }, at));
    });
    state.bell.timers.push(window.setTimeout(function () {
      if (epoch !== state.epoch || state.phase !== 'bell') return;
      if (!state.bell.hold) enterWelcome();
    }, BELL_FALLBACK_FINISH));
  }

  function showBellPrompt(epoch) {
    if (epoch !== state.epoch || state.phase !== 'bell') return;
    state.bell.mode = 'prompt';
    state.bell.prompted = true;
    state.bell.acceptError = true;
    var prompt = byId('bellPrompt');
    if (prompt) {
      prompt.hidden = false;
      if (!state.isPreview) { try { prompt.focus({ preventScroll: true }); } catch (err) { /* noop */ } }
    }
  }

  async function playBellAudio(epoch) {
    var audio = byId('bellAudio');
    if (!audio) { startBellFallback(epoch); return; }
    try {
      await audio.play();
      if (epoch !== state.epoch || state.phase !== 'bell' || state.bell.fallbackActive) {
        try { audio.pause(); } catch (err) { /* noop */ }
        return;
      }
      state.bell.mode = 'audio';
      state.bell.acceptError = true;
      bellFx.lastTs = 0;
      bellFx.lowPrev = 0;
      var prompt = byId('bellPrompt');
      if (prompt) prompt.hidden = true;
      if (bellFx.raf === null) bellFx.raf = window.requestAnimationFrame(bellFrame);
      backendLog('info', 'Bell audio playing; cues=' + ((state.bell.cues && state.bell.cues.length === 3) ? state.bell.cues.join(',') : 'analyser'));
    } catch (err) {
      if (epoch !== state.epoch || state.phase !== 'bell' || state.bell.fallbackActive) return;
      if (err && err.name === 'NotAllowedError') showBellPrompt(epoch);
      else startBellFallback(epoch);
    }
  }

  async function handleBellPromptClick() {
    if (state.phase !== 'bell' || state.bell.fallbackActive) return;
    var prompt = byId('bellPrompt');
    if (prompt) prompt.hidden = true;
    try { window.SanctumAudio.unlock(); } catch (err) { /* noop */ }
    await playBellAudio(state.epoch);
  }

  function onBellAudioError() {
    if (state.phase !== 'bell' || !state.bell.active || !state.bell.acceptError) return;
    if (state.bell.fallbackActive) return;
    startBellFallback(state.epoch);
  }

  function onBellImageError() {
    if (state.phase !== 'bell' || !state.bell.active || state.bell.fallbackActive) return;
    if (!state.bell.acceptError) return;
    startBellFallback(state.epoch);
  }

  function onBellAudioEnded() {
    if (state.phase !== 'bell' || !state.bell.active || state.bell.fallbackActive) return;
    state.bell.acceptError = false;
    cancelBellLoop();
    // If the MP3 ends with any cue not yet fired (unlikely), light the remaining
    // litany without stalling the transition to the welcome screen.
    for (var i = 0; i < 3; i++) {
      if (!state.bell.fired[i]) {
        state.bell.fired[i] = true;
        setBellLitany(i);
      }
    }
    if (state.bell.hold) return;
    backendLog('info', 'Bell audio ended; entering welcome');
    enterWelcome();
  }

  async function enterBell(opts) {
    opts = opts || {};
    var epoch = switchPhase('bell');
    stopBellTimers();
    cancelBellLoop();
    state.bell.active = true;
    state.bell.acceptError = false;
    state.bell.fallbackActive = false;
    state.bell.mode = 'idle';
    state.bell.hold = !!opts.hold;
    state.bell.prompted = false;
    state.bell.fired = [false, false, false];
    try { window.SanctumAudio.stopBell(); } catch (err) { /* noop */ }
    // RITE II now lets the dark ambient sanctum chant breathe underneath the
    // real bell, ducked like the welcome voice. The AudioController restores it
    // when the bell finishes, is skipped, or falls back to synthesized tolls.
    setBgmDuck('bell', true);
    applyBgmTarget(260);

    var phase = byId('phase-bell');
    if (phase) phase.classList.remove('is-fallback', 'video-live');
    var fallback = byId('bellFallback');
    if (fallback) { fallback.classList.remove('active'); fallback.setAttribute('aria-hidden', 'true'); }
    var note = byId('bellFallbackNote');
    if (note) note.hidden = true;
    var prompt = byId('bellPrompt');
    if (prompt) prompt.hidden = true;
    resetBellVisuals();
    spawnBellDust();
    setText('bellCounter', 'Ⅰ · Ⅱ · Ⅲ');

    // Warm the voice while the bell is sounding; it is needed at RITE III.
    prefetchWelcomeAudio();

    if (opts.forceFallback || state.assets.bell === false) {
      startBellFallback(epoch);
      return;
    }

    await ensureBellCues();
    if (epoch !== state.epoch || state.phase !== 'bell' || state.bell.fallbackActive) return;

    var img = byId('bellForegroundImage');
    if (!img || (img.complete && img.naturalWidth === 0)) {
      startBellFallback(epoch);
      return;
    }

    state.bell.mode = 'loading';
    state.bell.acceptError = true;
    bellFx.lastTs = 0;
    var audio = byId('bellAudio');
    if (!audio) { startBellFallback(epoch); return; }
    bellFx.audio = audio;
    try { audio.pause(); } catch (err) { /* noop */ }
    audio.src = BELL_AUDIO_SRC;
    try {
      audio.load();
    } catch (err) { /* error listener / play rejection will fall back */ }

    try {
      bellFx.controller = (window.SanctumAudio && typeof window.SanctumAudio.attachMediaAnalyser === 'function')
        ? window.SanctumAudio.attachMediaAnalyser(audio) : null;
      if (bellFx.controller) {
        bellFx.analyser = bellFx.controller.analyser;
        bellFx.freqData = new Uint8Array(bellFx.analyser.frequencyBinCount);
      }
    } catch (err) { bellFx.controller = null; bellFx.analyser = null; bellFx.freqData = null; }

    // Start the visual loop before play() resolves so the background push-in
    // is already underway during decoder start-up. Cues only fire when audio is playing.
    bellFx.raf = window.requestAnimationFrame(bellFrame);
    try { window.SanctumAudio.unlock(); } catch (err) { /* noop */ }
    backendLog('info', 'Bell scene start; cues=' + (state.bell.cueSource === 'file' ? 'file' : 'analyser') + ', bg=' + (!!byId('bellBgImage')));
    await playBellAudio(epoch);

    if (epoch === state.epoch && state.phase === 'bell' && !state.bell.fallbackActive && !state.isPreview) {
      try { byId('bellSkip').focus({ preventScroll: true }); } catch (err) { /* noop */ }
    }
  }

  function skipBell() {
    if (state.phase !== 'bell') return;
    stopBellMedia();
    enterWelcome();
  }

  /* ────────────────── RITE III · THE WELCOME REVELATION ────────────── */

  function buildWelcomeParts(cfg) {
    var identity = String(cfg && cfg.identity != null ? cfg.identity : '').trim();
    var domain = String(cfg && cfg.domain != null ? cfg.domain : '').trim();
    var line1 = identity + domain + '贤者，';
    var line2 = '欢迎回到全知圣殿！';
    return { line1: line1, line2: line2, full: line1 + line2 };
  }

  var measureCanvasCtx = null;
  function measureGlyph(font, char) {
    if (!measureCanvasCtx) {
      var cv = document.createElement('canvas');
      measureCanvasCtx = cv.getContext('2d');
    }
    if (!measureCanvasCtx) return 0;
    measureCanvasCtx.font = font;
    return measureCanvasCtx.measureText(char).width;
  }

  function glyphNoisePool(ch) {
    if (/[0-9]/.test(ch)) return GLYPH_NOISE_DIGIT;
    if (/[A-Z]/.test(ch)) return GLYPH_NOISE_LATIN;
    if (/[a-z]/.test(ch)) return GLYPH_NOISE_LOWER;
    if (/[\u3400-\u9fff]/.test(ch)) return GLYPH_NOISE_CJK;
    return '✦◆✠†‡◈◇';
  }

  function animateWelcomePhrase(parts, epoch) {
    var title = byId('welcomeTitle');
    var lineEls = [byId('welcomeLine1'), byId('welcomeLine2')];
    if (title) {
      title.setAttribute('aria-label', parts.full);
      // Re-seat the two lines so no source whitespace sits between the glyph runs.
      while (title.firstChild) title.removeChild(title.firstChild);
      if (lineEls[0]) title.appendChild(lineEls[0]);
      if (lineEls[1]) title.appendChild(lineEls[1]);
    }
    var lines = [parts.line1, parts.line2];
    var reduced = false;
    try { reduced = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); } catch (err) { /* noop */ }

    var glyphs = [];
    var startNow = window.performance.now();

    lineEls.forEach(function (lineEl, li) {
      if (!lineEl) return;
      lineEl.textContent = '';
      lineEl.classList.remove('decoded');
      lineEl.classList.add('decoding');
      var cs = window.getComputedStyle(lineEl);
      var fontPx = parseFloat(cs.fontSize) || 56;
      var font = cs.fontStyle + ' ' + cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
      var chars = Array.from(lines[li] || '');
      var base = li === 0 ? 70 : 380;
      var stagger = li === 0 ? 52 : 48;
      var dur = li === 0 ? 420 : 480;
      chars.forEach(function (ch, idx) {
        var span = document.createElement('span');
        span.className = 'glyph glyph-wait';
        var measured = measureGlyph(font, ch);
        var width = Math.max(2, measured + fontPx * 0.035);
        span.style.width = width.toFixed(2) + 'px';
        var fixed = PUNCT_FIXED_RE.test(ch);
        var pool = fixed ? '' : glyphNoisePool(ch);
        if (pool) {
          span.textContent = pool[Math.floor(Math.random() * pool.length)];
        } else {
          span.textContent = ch;
        }
        span.setAttribute('aria-hidden', 'true');
        lineEl.appendChild(span);
        var revealAt = startNow + base + idx * stagger * 0.6;
        var settleAt = startNow + base + idx * stagger + dur + (Math.random() * 100 - 50);
        glyphs.push({
          el: span, final: ch, pool: pool, fixed: fixed,
          revealAt: revealAt, settleAt: settleAt, lastFlip: 0,
          revealed: false, done: false
        });
      });
    });

    if (reduced) {
      glyphs.forEach(function (g) {
        g.el.textContent = g.final;
        g.el.classList.remove('glyph-wait', 'glyph-noise');
        g.el.classList.add('glyph-settled');
        g.revealed = true; g.done = true;
      });
      lineEls.forEach(function (el) { if (el) { el.classList.remove('decoding'); el.classList.add('decoded'); } });
      return Promise.resolve(true);
    }

    return new Promise(function (resolve) {
      var remainingCount = glyphs.length;
      var settled = false;
      var rafId = null;
      function finish(stale) {
        if (settled) return;
        settled = true;
        if (rafId !== null) window.cancelAnimationFrame(rafId);
        if (!stale) lineEls.forEach(function (el) { if (el) { el.classList.remove('decoding'); el.classList.add('decoded'); } });
        resolve(!stale);
      }
      if (remainingCount === 0) { finish(false); return; }

      function frame(now) {
        if (epoch !== state.epoch) { finish(true); return; }
        for (var i = 0; i < glyphs.length; i++) {
          var g = glyphs[i];
          if (g.done) continue;
          if (!g.revealed && now >= g.revealAt) {
            g.revealed = true;
            g.el.classList.remove('glyph-wait');
            if (g.pool) {
              g.el.classList.add('glyph-noise');
              g.el.textContent = g.pool[Math.floor(Math.random() * g.pool.length)];
              g.lastFlip = now;
            } else {
              g.el.textContent = g.final;
              g.el.classList.add('glyph-settled');
              g.done = true;
              remainingCount--;
            }
          }
          if (g.revealed && !g.done) {
            if (now >= g.settleAt) {
              g.el.textContent = g.final;
              g.el.classList.remove('glyph-noise');
              g.el.classList.add('glyph-settled');
              g.done = true;
              remainingCount--;
            } else if (g.pool && now - g.lastFlip >= 74) {
              g.el.textContent = g.pool[Math.floor(Math.random() * g.pool.length)];
              g.lastFlip = now;
            }
          }
        }
        if (remainingCount <= 0) { finish(false); return; }
        rafId = window.requestAnimationFrame(frame);
      }
      rafId = window.requestAnimationFrame(frame);
    });
  }

  function setWelcomeVox(text, mode) {
    var line = byId('welcomeVoxLine');
    if (line && mode) line.dataset.mode = mode;
    setText('welcomeVoxText', text);
  }

  function decodeAudioInfoToBlob(info) {
    if (!info || !info.audio_b64) throw new Error('语音引擎未返回音频数据。');
    var raw = String(info.audio_b64).trim();
    var marker = raw.indexOf('base64,');
    if (marker >= 0) raw = raw.slice(marker + 7);
    raw = raw.replace(/\s+/g, '');
    var binary = window.atob(raw);
    var bytes = new Uint8Array(binary.length);
    for (var i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return new Blob([bytes], { type: info.mime || 'audio/wav' });
  }

  function getWelcomeAudioCached() {
    var parts = buildWelcomeParts(state.config);
    if (state.welcome.audioPhrase === parts.full && state.welcome.audioPromise) return state.welcome.audioPromise;
    state.welcome.audioPhrase = parts.full;
    var p = invoke('get_welcome_audio').then(function (res) {
      return res && typeof res === 'object' ? res : { ok: false, error: '语音引擎未返回结果。' };
    }, function (err) {
      return { ok: false, error: errorMessage(err, '语音引擎未应答。') };
    });
    state.welcome.audioPromise = p;
    return p;
  }

  function prefetchWelcomeAudio() {
    return getWelcomeAudioCached();
  }

  function invalidateWelcomeAudioCache() {
    state.welcome.audioPhrase = '';
    state.welcome.audioPromise = null;
  }

  function stopWelcomeVoice() {
    var fn = state.welcome.stopVoice;
    if (typeof fn === 'function') {
      try { fn(); } catch (err) { /* noop */ }
    }
    state.welcome.stopVoice = null;
    setBgmDuck('voice', false);
  }

  function startWelcomeVoice(info) {
    return new Promise(function (resolve) {
      var url = null;
      var audio = null;
      try {
        var blob = decodeAudioInfoToBlob(info);
        url = URL.createObjectURL(blob);
        audio = new Audio();
        audio.preload = 'auto';
        audio.src = url;
      } catch (err) {
        setBgmDuck('voice', false);
        resolve({ played: false, done: Promise.resolve('decode-error') });
        return;
      }
      var doneResolve = null;
      var done = new Promise(function (r) { doneResolve = r; });
      var finished = false;
      function cleanup(reason) {
        if (finished) return;
        finished = true;
        try { audio.onended = null; audio.onerror = null; } catch (err) { /* noop */ }
        if (reason === 'skip' || reason === 'rejected') { try { audio.pause(); } catch (err) { /* noop */ } }
        if (state.welcome.voice === audio) {
          state.welcome.voice = null;
          state.welcome.voiceUrl = null;
          state.welcome.stopVoice = null;
        }
        try { URL.revokeObjectURL(url); } catch (err) { /* noop */ }
        setBgmDuck('voice', false);
        doneResolve(reason);
      }
      audio.addEventListener('ended', function () { cleanup('ended'); }, { once: true });
      audio.addEventListener('error', function () { cleanup('error'); }, { once: true });
      state.welcome.voice = audio;
      state.welcome.voiceUrl = url;
      state.welcome.stopVoice = function () { cleanup('skip'); };
      setBgmDuck('voice', true);

      var playPromise = null;
      try { playPromise = audio.play(); } catch (err) { cleanup('rejected'); resolve({ played: false, done: done }); return; }
      Promise.resolve(playPromise).then(function () {
        resolve({ played: true, done: done });
      }, function () {
        cleanup('rejected');
        resolve({ played: false, done: done });
      });
    });
  }

  async function enterWelcome(opts) {
    opts = opts || {};
    var epoch = switchPhase('welcome');
    var parts = buildWelcomeParts(state.config);
    state.welcome.hold = !!opts.hold;
    state.welcome.completed = false;
    stopWelcomeVoice();
    setWelcomeVox('机魂已备妥迎宾圣咏', 'idle');

    if (!state.isPreview) {
      try { byId('phase-welcome').focus({ preventScroll: true }); } catch (err) { /* noop */ }
    }

    var decodePromise = animateWelcomePhrase(parts, epoch);
    state.welcome.decodePromise = decodePromise;
    var audioPromise = getWelcomeAudioCached();

    // The chant enters softly with the welcome and is ducked when the vox begins.
    ensureBgmPlayback(1050);

    if (state.welcome.hold) {
      await decodePromise;
      if (epoch !== state.epoch) return;
      setWelcomeVox('仪式定格预览 · 轻触任意处步入圣殿', 'idle');
      return;
    }

    var audioInfo = await settleWithin(audioPromise, 3500, null);
    if (epoch !== state.epoch) return;

    var voicePlayed = false;
    if (audioInfo && audioInfo.ok && audioInfo.audio_b64) {
      var handle = await startWelcomeVoice(audioInfo);
      if (epoch !== state.epoch) return;
      if (handle.played) {
        voicePlayed = true;
        setWelcomeVox('机魂圣咏播音中', 'speaking');
        await handle.done;
        if (epoch !== state.epoch) return;
        setWelcomeVox('圣咏已毕 · 静候贤者入殿', 'done');
      } else {
        setBgmDuck('voice', false);
      }
    }
    if (epoch !== state.epoch) return;
    if (!voicePlayed) setWelcomeVox('机魂静默相迎 · 请步入圣殿', 'idle');

    await decodePromise;
    if (epoch !== state.epoch) return;
    state.welcome.completed = true;
    if (state.welcome.hold) return;
    await sleep(1000);
    if (epoch !== state.epoch) return;
    enterMain({ fromWelcome: true });
  }

  function skipWelcome() {
    if (state.phase !== 'welcome') return;
    stopWelcomeVoice();
    setBgmDuck('voice', false);
    enterMain({ fromWelcome: true });
  }

  /* ───────────────────────────── BGM ───────────────────────────────── */

  function bgmPhaseAllowed() {
    return state.phase === 'bell' || state.phase === 'welcome' || state.phase === 'main';
  }

  function bgmTargetVolume() {
    if (!state.bgm.available || state.bgm.assetError || !state.config || !state.config.bgm_enabled || !bgmPhaseAllowed()) return 0;
    return clamp(Number(state.config.bgm_volume) || 0, 0, 1) * (state.bgm.duckSources.size > 0 ? BGM_DUCK_FACTOR : 1);
  }

  function stopBgmFade() {
    var b = state.bgm;
    b.fadeToken += 1;
    if (b.fadeRaf !== null) { window.cancelAnimationFrame(b.fadeRaf); b.fadeRaf = null; }
    if (b.fadeTimer !== null) { window.clearTimeout(b.fadeTimer); b.fadeTimer = null; }
  }

  function animateBgmTo(target, ms, onDone) {
    var audio = getAudioEl();
    if (!audio) return;
    stopBgmFade();
    var token = state.bgm.fadeToken;
    var from = 0;
    try { from = Number.isFinite(audio.volume) ? audio.volume : 0; } catch (err) { from = 0; }
    var to = clamp(target, 0, 1);
    var duration = Math.max(1, Number(ms) || 1);
    var start = window.performance.now();
    var done = false;
    function finalize() {
      if (done) return;
      done = true;
      if (token !== state.bgm.fadeToken) return;
      if (state.bgm.fadeRaf !== null) { window.cancelAnimationFrame(state.bgm.fadeRaf); state.bgm.fadeRaf = null; }
      if (state.bgm.fadeTimer !== null) { window.clearTimeout(state.bgm.fadeTimer); state.bgm.fadeTimer = null; }
      try { audio.volume = to; } catch (err) { /* noop */ }
      if (typeof onDone === 'function') { try { onDone(); } catch (err) { /* noop */ } }
    }
    function step(now) {
      if (token !== state.bgm.fadeToken) return;
      var p = clamp((now - start) / duration, 0, 1);
      var e = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
      try { audio.volume = clamp(from + (to - from) * e, 0, 1); } catch (err) { /* noop */ }
      if (p >= 1) finalize();
      else state.bgm.fadeRaf = window.requestAnimationFrame(step);
    }
    state.bgm.fadeRaf = window.requestAnimationFrame(step);
    state.bgm.fadeTimer = window.setTimeout(finalize, duration + 90);
  }

  function ensureBgmPlayback(fadeMs) {
    var audio = getAudioEl();
    if (!audio) return;
    if (!state.config || !state.config.bgm_enabled || !state.bgm.available || state.bgm.assetError || !bgmPhaseAllowed()) {
      if (!audio.paused) {
        animateBgmTo(0, 180, function () {
          if (!state.config || !state.config.bgm_enabled || bgmTargetVolume() === 0) {
            try { audio.pause(); } catch (err) { /* noop */ }
          }
        });
      }
      return;
    }
    var ms = fadeMs === undefined ? 650 : fadeMs;
    if (audio.paused) {
      try { audio.volume = 0; } catch (err) { /* noop */ }
      var playPromise = null;
      try { playPromise = audio.play(); } catch (err) { state.bgm.blocked = true; return; }
      if (playPromise && typeof playPromise.then === 'function') {
        playPromise.then(function () {
          state.bgm.blocked = false;
          if (bgmPhaseAllowed()) animateBgmTo(bgmTargetVolume(), ms);
        }, function () {
          state.bgm.blocked = true;
        });
      } else {
        state.bgm.blocked = false;
        animateBgmTo(bgmTargetVolume(), ms);
      }
    } else {
      animateBgmTo(bgmTargetVolume(), ms);
    }
  }

  function applyBgmTarget(fadeMs) {
    var audio = getAudioEl();
    if (!audio) return;
    if (!state.config) return;
    var shouldPlay = state.config.bgm_enabled && state.bgm.available && !state.bgm.assetError && bgmPhaseAllowed();
    if (!shouldPlay) {
      if (!audio.paused) {
        animateBgmTo(0, Math.min(240, Math.max(120, fadeMs || 200)), function () {
          if (!state.config.bgm_enabled || !bgmPhaseAllowed() || !state.bgm.available || state.bgm.assetError) {
            try { audio.pause(); } catch (err) { /* noop */ }
          }
        });
      }
      return;
    }
    ensureBgmPlayback(fadeMs === undefined ? 450 : fadeMs);
  }

  function setBgmDuck(source, on) {
    var set = state.bgm.duckSources;
    var had = set.has(source);
    if (on) set.add(source); else set.delete(source);
    if (had === !!on) return;
    if (state.phase === 'bell' || state.phase === 'welcome' || state.phase === 'main') applyBgmTarget(on ? 220 : 700);
  }

  function syncBgmUI() {
    var audio = getAudioEl();
    var toggle = byId('bgmToggle');
    var slider = byId('bgmVolume');
    var label = byId('bgmLabel');
    var iconUse = byId('bgmIconUse');
    var control = byId('bgmControl');
    if (!toggle || !slider || !label) return;
    var unavailable = !state.bgm.available || state.bgm.assetError;
    var cfg = state.config || { bgm_enabled: true, bgm_volume: 0.22 };
    var enabled = !!cfg.bgm_enabled && !unavailable;
    var text = unavailable ? '圣歌缺失' : (cfg.bgm_enabled ? '圣歌' : '静音');
    setText(label, text);
    if (iconUse) iconUse.setAttribute('href', enabled ? '#icon-sound-on' : '#icon-sound-off');
    toggle.disabled = unavailable;
    toggle.setAttribute('aria-pressed', String(enabled));
    toggle.title = unavailable ? '背景圣歌文件不可用' : (cfg.bgm_enabled ? '点击静音 · 当前圣歌播放中' : '点击播放背景圣歌');
    slider.disabled = unavailable;
    var vol = clamp(Number(cfg.bgm_volume) || 0, 0, 1);
    if (Math.abs(Number(slider.value) - vol) > 0.001) slider.value = String(vol);
    slider.style.setProperty('--vol', (vol * 100).toFixed(0) + '%');
    slider.setAttribute('aria-valuetext', Math.round(vol * 100) + '%');
    if (control) {
      control.classList.toggle('is-muted', !cfg.bgm_enabled);
      control.classList.toggle('is-unavailable', unavailable);
    }
    if (audio) {
      // Keep the DOM value authoritative if the mock/real backend gives fractional volume.
      audio.dataset.available = unavailable ? 'false' : 'true';
    }
  }

  function queueBgmSave(delay) {
    if (state.bgm.debounceTimer !== null) window.clearTimeout(state.bgm.debounceTimer);
    state.bgm.debounceTimer = window.setTimeout(function () {
      state.bgm.debounceTimer = null;
      persistBgmConfig();
    }, Math.max(0, delay === undefined ? 280 : delay));
  }

  async function persistBgmConfig() {
    if (!state.config) return;
    var rev = state.bgm.rev;
    var patch = {
      bgm_enabled: !!state.config.bgm_enabled,
      bgm_volume: Number(clamp(Number(state.config.bgm_volume) || 0, 0, 1).toFixed(3))
    };
    try {
      var res = await invoke('update_config', patch);
      if (res && res.ok === false) throw new Error((res && res.error) || '圣殿未能记录圣歌设置。');
      if (res && res.config && rev === state.bgm.rev) {
        if (typeof res.config.bgm_enabled === 'boolean') state.config.bgm_enabled = res.config.bgm_enabled;
        var v = toFiniteNumber(res.config.bgm_volume);
        if (v !== null) state.config.bgm_volume = clamp(v, 0, 1);
        syncBgmUI();
      }
    } catch (err) {
      showToast('warn', '圣歌设置未保存', errorMessage(err, '圣殿未能记录音量设置。'), 3800);
      backendLog('warn', 'BGM config save failed: ' + errorMessage(err));
    }
  }

  function handleBgmToggle() {
    if (!state.config || !state.bgm.available || state.bgm.assetError) return;
    try { window.SanctumAudio.unlock(); } catch (err) { /* noop */ }
    var audio = getAudioEl();
    // If enabled but autoplay was deferred, the first click simply starts it.
    if (state.config.bgm_enabled && audio && audio.paused && !state.bgm.blocked) {
      ensureBgmPlayback(450);
      return;
    }
    if (state.config.bgm_enabled && audio && audio.paused && state.bgm.blocked) {
      ensureBgmPlayback(450);
      return;
    }
    state.config.bgm_enabled = !state.config.bgm_enabled;
    state.bgm.rev += 1;
    state.bgm.blocked = false;
    syncBgmUI();
    applyBgmTarget(state.config.bgm_enabled ? 500 : 180);
    queueBgmSave(0);
    backendLog('info', 'BGM toggled: ' + (state.config.bgm_enabled ? 'on' : 'off'));
  }

  function handleBgmInput() {
    if (!state.config) return;
    var slider = byId('bgmVolume');
    var v = clamp(parseFloat(slider.value), 0, 1);
    if (!Number.isFinite(v)) v = 0;
    state.config.bgm_volume = v;
    state.bgm.rev += 1;
    syncBgmUI();
    applyBgmTarget(80);
    queueBgmSave(280);
  }

  function handleBgmFlush() {
    if (state.bgm.debounceTimer !== null) {
      window.clearTimeout(state.bgm.debounceTimer);
      state.bgm.debounceTimer = null;
    }
    if (state.config) persistBgmConfig();
  }

  function onUserGesture() {
    try { window.SanctumAudio.unlock(); } catch (err) { /* noop */ }
    if (!state.config) return;
    if (bgmPhaseAllowed() && state.config.bgm_enabled && state.bgm.available && !state.bgm.assetError) {
      var audio = getAudioEl();
      if (audio && audio.paused) ensureBgmPlayback(600);
    }
  }

  /* ─────────────────────── MAIN · polling & tabs ──────────────────── */

  function renderIdentity() {
    if (!state.config) return;
    var identity = state.config.identity || '—';
    var domain = state.config.domain || '—';
    setText('sidebarIdentity', identity);
    setText('sidebarDomain', domain);
    setText('topbarIdentity', identity);
  }

  function updateLiveSummary() {
    if (!state.config) return;
    var orchs = state.config.orchestrators;
    var total = orchs.length;
    var online = 0;
    orchs.forEach(function (o) { if (state.statuses[o.id] && state.statuses[o.id].running) online += 1; });
    setText('arrayHeadOnline', online + ' / ' + total + ' 在线');
    setText('sidebarOnline', online + ' / ' + total + ' 沉思者在线');
    var host = byId('sidebarDots');
    if (host) {
      if (host.children.length !== orchs.length) {
        var frag = document.createDocumentFragment();
        orchs.forEach(function () { frag.appendChild(makeEl('i', 'mini-dot')); });
        host.replaceChildren(frag);
      }
      orchs.forEach(function (o, idx) {
        var dot = host.children[idx];
        if (!dot) return;
        var running = !!(state.statuses[o.id] && state.statuses[o.id].running);
        dot.className = 'mini-dot ' + (running ? 'online' : 'offline');
        dot.title = o.display + (running ? ' · 已在线' : ' · 离线');
      });
    }
    updateConnectionUI();
  }

  function updateConnectionUI() {
    if (!state.config) return;
    var connected = !!(state.polling.statusOk && state.polling.dripOk);
    var orchs = state.config.orchestrators;
    var online = 0;
    orchs.forEach(function (o) { if (state.statuses[o.id] && state.statuses[o.id].running) online += 1; });
    var live = byId('topbarLive');
    if (live) live.dataset.state = connected ? 'online' : 'offline';
    setText('liveLabel', connected ? '机魂共鸣稳定' : '圣殿总线失联');
    setText('liveSub', connected ? ('在线阵列 ' + online + ' / ' + orchs.length + ' · 实时同步') : '正在尝试重连机魂……');
  }

  function applyStatuses(raw) {
    if (!raw || typeof raw !== 'object') return;
    var mapping = raw.statuses && typeof raw.statuses === 'object' && !raw.running ? raw.statuses : raw;
    if (!state.config) return;
    state.config.orchestrators.forEach(function (orch) {
      var r = mapping[orch.id];
      if (r === undefined) return;
      if (r === true || r === false) r = { running: r };
      if (!r || typeof r !== 'object') return;
      var prev = state.statuses[orch.id] || { running: false, pids: [] };
      var merged = Object.assign({}, prev, r);
      merged.running = !!r.running;
      merged.pids = Array.isArray(r.pids) ? r.pids.slice() : (Array.isArray(prev.pids) ? prev.pids : []);
      state.statuses[orch.id] = merged;
    });
    updateArrayStatuses();
    updateLiveSummary();
  }

  async function pollStatuses() {
    if (state.phase !== 'main' || document.hidden) return;
    var p = state.polling;
    if (p.statusInFlight) return;
    var epoch = state.epoch;
    p.statusInFlight = true;
    try {
      var res = await invoke('refresh_statuses');
      if (state.phase !== 'main' || state.epoch !== epoch) return;
      if (res && res.ok === false) throw new Error(res.error || '状态刷新失败');
      if (res) applyStatuses(res);
      p.statusFails = 0;
      if (!p.statusOk) { p.statusOk = true; updateConnectionUI(); }
    } catch (err) {
      if (state.phase !== 'main' || state.epoch !== epoch) return;
      p.statusFails += 1;
      if (p.statusFails >= 2 && p.statusOk) {
        p.statusOk = false;
        updateConnectionUI();
        backendLog('warn', 'Status polling interrupted: ' + errorMessage(err));
      }
    } finally {
      p.statusInFlight = false;
    }
  }

  function scheduleStatusPoll(ms) {
    window.setTimeout(function () {
      if (state.phase === 'main') pollStatuses();
    }, ms);
  }

  function startMainLoops() {
    var p = state.polling;
    if (p.dripTimer) { window.clearInterval(p.dripTimer); p.dripTimer = null; }
    if (p.statusTimer) { window.clearInterval(p.statusTimer); p.statusTimer = null; }
    if (p.tickTimer) { window.clearInterval(p.tickTimer); p.tickTimer = null; }
    p.statusFails = 0; p.dripFails = 0; p.statusOk = true; p.dripOk = true;
    p.dripTimer = window.setInterval(function () {
      if (state.phase === 'main' && !document.hidden) pollDripState();
    }, 200);
    p.statusTimer = window.setInterval(function () {
      if (state.phase === 'main' && !document.hidden) pollStatuses();
    }, 1700);
    p.tickTimer = window.setInterval(function () {
      if (state.phase === 'main') { updateDripTick(); updateLeverCooldown(); }
    }, 250);
  }

  function selectTab(name, opts) {
    opts = opts || {};
    if (name !== 'dossier' && name !== 'altar') name = 'altar';
    var previous = state.activeTab;
    state.activeTab = name;
    var tabs = $$('.nav-tab');
    tabs.forEach(function (btn) {
      var selected = btn.dataset.tab === name;
      btn.classList.toggle('is-active', selected);
      btn.setAttribute('aria-selected', String(selected));
      btn.tabIndex = selected ? 0 : -1;
    });
    $$('.tab-panel').forEach(function (panel) {
      panel.hidden = panel.dataset.panel !== name;
    });
    document.documentElement.dataset.tab = name;
    if (name === 'altar') {
      if (state.phase === 'main') {
        if (previous !== 'altar') { updateDripTick(); }
        startOilPump();
        window.requestAnimationFrame(resizeOilCanvas);
      }
    } else {
      stopOilPump();
    }
    if (opts.focus) {
      var active = $('#tab-' + name);
      if (active) { try { active.focus({ preventScroll: true }); } catch (err) { /* noop */ } }
    }
    return state.activeTab;
  }

  function enterMain(opts) {
    opts = opts || {};
    if (state.phase === 'welcome') stopWelcomeVoice();
    switchPhase('main');
    state.welcome.hold = false;
    state.activeTab = null;

    renderIdentity();
    syncDossierFromConfig({ force: true });
    ensureArraysBuilt();
    updateCountsUI(false);
    updateDripTick();
    updateArrayStatuses();
    updateLiveSummary();
    updateLeverCooldown();
    syncBgmUI();

    startMainLoops();
    var tabChoice = opts.tab === 'dossier' || opts.tab === 'altar' ? opts.tab : 'altar';
    selectTab(tabChoice, { focus: !state.isPreview && opts.fromWelcome === true });

    applyBgmTarget(850);
    pollDripState();
    pollStatuses();
    if (typeof window.__sanctumAfterEnterMain === 'function') {
      try { window.__sanctumAfterEnterMain(); } catch (err) { /* noop */ }
    }
    backendLog('info', 'Entered main sanctum (tab=' + tabChoice + ')');
  }

  /* ───────────────────────── MAGOS DOSSIER ─────────────────────────── */

  function findArrayCard(id) {
    var cards = $$('#arrayList .array-card');
    for (var i = 0; i < cards.length; i++) {
      if (cards[i].dataset.arrayId === id) return cards[i];
    }
    return null;
  }

  function findOrch(id) {
    if (!state.config) return null;
    for (var i = 0; i < state.config.orchestrators.length; i++) {
      if (state.config.orchestrators[i].id === id) return state.config.orchestrators[i];
    }
    return null;
  }

  function refreshArrayCardStatic(card, orch) {
    if (!card || !orch) return;
    var nameEl = card.querySelector('.array-name');
    if (nameEl) setText(nameEl, orch.display || orch.id);
    var badge = card.querySelector('.kind-badge');
    if (badge) {
      setText(badge, (orch.kind || 'exe').toUpperCase());
      badge.classList.toggle('is-msix', orch.kind === 'msix');
    }
    var proc = card.querySelector('.array-proc');
    if (proc) {
      proc.replaceChildren();
      proc.appendChild(makeEl('span', 'proc-label', '进程印记'));
      var procs = Array.isArray(orch.process_names) && orch.process_names.length ? orch.process_names.join(' · ') : '未登记进程印记';
      proc.appendChild(makeEl('span', 'proc-names', procs));
    }
    var pathInput = card.querySelector('[data-field="path"]');
    var appIdInput = card.querySelector('[data-field="app_id"]');
    if (pathInput) pathInput.setAttribute('aria-label', (orch.display || orch.id) + ' 圣物路径');
    if (appIdInput) appIdInput.setAttribute('aria-label', (orch.display || orch.id) + ' 应用标识 AppID');
  }

  function buildArrayCard(orch, idx) {
    var card = makeEl('article', 'array-card');
    card.dataset.arrayId = orch.id;
    card.dataset.index = pad2(idx + 1);
    card.dataset.running = '0';
    card.dataset.busy = '0';
    card.setAttribute('data-testid', 'array-card-' + orch.id);

    var top = makeEl('div', 'array-row-top');
    var ident = makeEl('div', 'array-ident');
    ident.appendChild(makeEl('span', 'array-no', pad2(idx + 1)));
    var identCopy = makeEl('div', 'array-ident-copy');
    var h4 = makeEl('h4', 'array-name-row');
    h4.appendChild(makeEl('span', 'array-name', orch.display || orch.id));
    h4.appendChild(makeEl('span', 'kind-badge' + (orch.kind === 'msix' ? ' is-msix' : ''), (orch.kind || 'exe').toUpperCase()));
    identCopy.appendChild(h4);
    var procLine = makeEl('p', 'array-proc');
    procLine.appendChild(makeEl('span', 'proc-label', '进程印记'));
    procLine.appendChild(makeEl('span', 'proc-names', (orch.process_names && orch.process_names.length) ? orch.process_names.join(' · ') : '未登记进程印记'));
    identCopy.appendChild(procLine);
    ident.appendChild(identCopy);
    top.appendChild(ident);

    var status = makeEl('div', 'array-status offline');
    status.dataset.online = 'false';
    status.setAttribute('data-testid', 'array-status-' + orch.id);
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');
    status.appendChild(makeEl('span', 'status-orb'));
    status.appendChild(makeEl('span', 'status-text', '离线'));
    top.appendChild(status);
    card.appendChild(top);

    var fields = makeEl('div', 'array-fields');
    var pathField = makeEl('label', 'mini-field field-path');
    var pathCap = makeEl('span', 'mini-field-cap', '圣物路径 ');
    pathCap.appendChild(makeEl('em', '', 'PATH'));
    pathField.appendChild(pathCap);
    var pathInput = document.createElement('input');
    pathInput.type = 'text';
    pathInput.dataset.field = 'path';
    pathInput.setAttribute('data-testid', 'array-path-' + orch.id);
    pathInput.placeholder = '输入可执行文件或应用路径…';
    pathInput.autocomplete = 'off';
    pathInput.spellcheck = false;
    pathInput.value = orch.path || '';
    pathInput.setAttribute('aria-label', (orch.display || orch.id) + ' 圣物路径');
    pathField.appendChild(pathInput);

    var appField = makeEl('label', 'mini-field field-appid');
    var appCap = makeEl('span', 'mini-field-cap', 'AppID ');
    appCap.appendChild(makeEl('em', '', '应用标识'));
    appField.appendChild(appCap);
    var appInput = document.createElement('input');
    appInput.type = 'text';
    appInput.dataset.field = 'app_id';
    appInput.setAttribute('data-testid', 'array-appid-' + orch.id);
    appInput.placeholder = '无 AppID（可留空）';
    appInput.autocomplete = 'off';
    appInput.spellcheck = false;
    appInput.value = orch.app_id || '';
    appInput.setAttribute('aria-label', (orch.display || orch.id) + ' 应用标识 AppID');
    appField.appendChild(appInput);
    fields.appendChild(pathField);
    fields.appendChild(appField);
    card.appendChild(fields);

    var actions = makeEl('div', 'array-actions');
    var saveBtn = makeEl('button', 'btn btn-mini btn-secondary array-save-btn');
    saveBtn.type = 'button';
    saveBtn.dataset.action = 'save';
    saveBtn.setAttribute('data-testid', 'array-save-' + orch.id);
    saveBtn.appendChild(makeIcon('icon-calibrate'));
    saveBtn.appendChild(makeEl('span', '', '校准并存档'));
    var wakeBtn = makeEl('button', 'btn btn-mini btn-gold array-wake-btn');
    wakeBtn.type = 'button';
    wakeBtn.dataset.action = 'wake';
    wakeBtn.setAttribute('data-testid', 'array-wake-' + orch.id);
    wakeBtn.appendChild(makeIcon('icon-wake'));
    wakeBtn.appendChild(makeEl('span', '', '唤醒阵列'));
    var msg = makeEl('span', 'array-msg', '');
    msg.setAttribute('data-testid', 'array-msg-' + orch.id);
    msg.setAttribute('role', 'status');
    msg.setAttribute('aria-live', 'polite');
    actions.appendChild(saveBtn);
    actions.appendChild(wakeBtn);
    actions.appendChild(msg);
    card.appendChild(actions);

    return card;
  }

  function ensureArraysBuilt(force) {
    if (!state.config) return;
    var orchs = state.config.orchestrators;
    var sig = orchs.map(function (o) { return o.id; }).join('|');
    var list = byId('arrayList');
    if (!list) return;
    if (!force && state.arraysBuilt && state.arraysSignature === sig) {
      updateArrayStatuses();
      return;
    }
    var frag = document.createDocumentFragment();
    orchs.forEach(function (orch, idx) { frag.appendChild(buildArrayCard(orch, idx)); });
    list.replaceChildren(frag);
    state.arraysBuilt = true;
    state.arraysSignature = sig;
    buildRitualMarks();
    updateArrayStatuses();
    updateLiveSummary();
  }

  function setArrayMessage(card, text, kind) {
    if (!card) return;
    var msg = card.querySelector('.array-msg');
    if (!msg) return;
    msg.textContent = text || '';
    msg.dataset.kind = kind || '';
    card.dataset.msgKind = kind || '';
  }

  function updateArrayStatuses() {
    if (!state.config) return;
    state.config.orchestrators.forEach(function (orch) {
      var card = findArrayCard(orch.id);
      if (!card) return;
      var running = !!(state.statuses[orch.id] && state.statuses[orch.id].running);
      var statusEl = card.querySelector('.array-status');
      if (statusEl) {
        var wasOnline = statusEl.classList.contains('online');
        statusEl.classList.toggle('online', running);
        statusEl.classList.toggle('offline', !running);
        statusEl.dataset.online = running ? 'true' : 'false';
        setText(statusEl.querySelector('.status-text'), running ? '已在线' : '离线');
        statusEl.title = running ? '机魂活跃 · 逻辑回路在线' : '机魂沉寂 · 阵列未在线';
        if (wasOnline !== running) {
          statusEl.classList.remove('just-changed');
          // Restart a small confirmation pulse without forcing reflow on every poll.
          void statusEl.offsetWidth;
          statusEl.classList.add('just-changed');
        }
      }
      card.dataset.running = running ? '1' : '0';
      card.classList.toggle('is-online', running);
      card.classList.toggle('is-offline', !running);
      if (running && card.dataset.msgKind === 'launching') {
        setArrayMessage(card, '机魂已应答，阵列已在线。', 'success');
      }
    });
  }

  function setCardBusy(card, busy) {
    if (!card) return;
    card.dataset.busy = busy ? '1' : '0';
    card.classList.toggle('is-busy', !!busy);
    $$('button, input', card).forEach(function (control) { control.disabled = !!busy; });
  }

  function applyOrchestratorUpdate(orch, card, patch, res) {
    var updated = null;
    if (res && res.config && Array.isArray(res.config.orchestrators)) {
      for (var i = 0; i < res.config.orchestrators.length; i++) {
        if (res.config.orchestrators[i] && res.config.orchestrators[i].id === orch.id) {
          updated = normalizeOrchestrator(res.config.orchestrators[i], orch.id);
          break;
        }
      }
    }
    if (updated) {
      Object.assign(orch, updated);
    } else {
      if (Object.prototype.hasOwnProperty.call(patch, 'path')) orch.path = String(patch.path == null ? '' : patch.path);
      if (Object.prototype.hasOwnProperty.call(patch, 'app_id')) orch.app_id = String(patch.app_id == null ? '' : patch.app_id);
      if (Object.prototype.hasOwnProperty.call(patch, 'kind') && (patch.kind === 'exe' || patch.kind === 'msix')) orch.kind = patch.kind;
      if (Array.isArray(patch.process_names)) orch.process_names = patch.process_names.map(String).filter(Boolean);
    }
    if (card) {
      refreshArrayCardStatic(card, orch);
      var pi = card.querySelector('[data-field="path"]');
      var ai = card.querySelector('[data-field="app_id"]');
      if (pi && document.activeElement !== pi) pi.value = orch.path || '';
      if (ai && document.activeElement !== ai) ai.value = orch.app_id || '';
    }
  }

  function handleWakeOutcome(card, orch, res) {
    if (res && res.statuses) applyStatuses(res.statuses);
    if (res && res.ok) {
      var st = String(res.status || '').toLowerCase();
      if (st === 'already_running' || st === 'running') {
        state.statuses[orch.id] = Object.assign({}, state.statuses[orch.id] || { pids: [] }, { running: true });
        updateArrayStatuses();
        updateLiveSummary();
        setArrayMessage(card, '机魂早已在线，无需重复唤醒。', 'success');
      } else if (st === 'launching' || st === 'launched' || st === 'started' || st === 'woken' || st === '' || st === 'ok' || st === 'success') {
        setArrayMessage(card, '唤醒祷文已送达，机魂正在回应……', 'launching');
        showToast('info', '唤醒祷文已送达', (orch.display || orch.id) + ' 正在回应机魂的召唤。', 2800);
      } else {
        setArrayMessage(card, '唤醒请求已受理，正在等待机魂回应……', 'launching');
      }
    } else {
      var code = String((res && res.status) || 'error').toLowerCase();
      var msg;
      if (code === 'missing_path') msg = '圣物路径缺失，请先校准路径后再唤醒。';
      else if (code === 'missing_appid') msg = 'AppID 缺失，请先校准应用标识。';
      else if (code === 'protected') msg = '该阵列受圣殿铁律庇护，无法从外部唤醒。';
      else {
        var detail = res && (res.message || res.error);
        msg = detail ? ('唤醒受阻：' + detail) : '唤醒受阻：机魂未回应祷文。';
      }
      setArrayMessage(card, msg, 'error');
      showToast('warn', '机魂抗拒唤醒', (orch.display || orch.id) + ' · ' + msg, 4400);
    }
  }

  async function handleArrayAction(id, action, button) {
    var orch = findOrch(id);
    var card = findArrayCard(id);
    if (!orch || !card || card.dataset.busy === '1') return;
    var pathInput = card.querySelector('[data-field="path"]');
    var appInput = card.querySelector('[data-field="app_id"]');
    if (!pathInput || !appInput) return;
    var patch = { path: pathInput.value.trim(), app_id: appInput.value.trim() };
    setCardBusy(card, true);
    setArrayMessage(card, action === 'save' ? '正在校刻圣契……' : '正在校准圣契并发出唤醒祷文……', 'pending');
    var ok = false;
    try {
      var upd = await invoke('update_orchestrator', id, patch);
      if (!upd || upd.ok === false) {
        var umsg = (upd && upd.error) || '圣殿拒绝写入此圣契。';
        setArrayMessage(card, '校准失败：' + umsg, 'error');
        showToast('error', '圣物路径校准失败', (orch.display || orch.id) + ' · ' + umsg, 4400);
        return;
      }
      applyOrchestratorUpdate(orch, card, patch, upd);
      if (upd.statuses) applyStatuses(upd.statuses);
      if (action === 'save') {
        setArrayMessage(card, '圣契已校准并存档。', 'success');
        showToast('success', '圣物路径已存档', (orch.display || orch.id) + ' 的圣契已更新。', 3000);
        scheduleStatusPoll(500);
        ok = true;
        return;
      }
      setArrayMessage(card, '校准已存档 · 正在发出唤醒祷文……', 'launching');
      var wakeRes = null;
      try {
        wakeRes = await invoke('wake_orchestrator', id);
      } catch (werr) {
        wakeRes = { ok: false, status: 'error', message: errorMessage(werr, '唤醒接口未应答。') };
      }
      handleWakeOutcome(card, orch, wakeRes);
      ok = !!(wakeRes && wakeRes.ok);
    } catch (err) {
      var msg = errorMessage(err, '机魂拒绝写入圣契。');
      setArrayMessage(card, '操作失败：' + msg, 'error');
      showToast('error', action === 'save' ? '圣物路径校准失败' : '唤醒祷文未能送达', (orch.display || orch.id) + ' · ' + msg, 4400);
    } finally {
      setCardBusy(card, false);
      scheduleStatusPoll(650);
      scheduleStatusPoll(1600);
      if (ok) scheduleStatusPoll(2900);
    }
  }

  function updatePhrasePreviewFromInputs() {
    var idEl = byId('identityInput');
    var domEl = byId('domainInput');
    var preview = byId('phrasePreview');
    if (!idEl || !domEl || !preview) return;
    var identity = idEl.value.trim();
    var domain = domEl.value.trim();
    var parts = buildWelcomeParts({ identity: identity, domain: domain });
    preview.textContent = (identity || domain) ? parts.full : '……贤者，欢迎回到全知圣殿！';
  }

  function syncDossierFromConfig(opts) {
    opts = opts || {};
    if (!state.config) return;
    var idEl = byId('identityInput');
    var domEl = byId('domainInput');
    var toggle = byId('skipBellToggle');
    if (idEl && (opts.force || document.activeElement !== idEl)) idEl.value = state.config.identity || '';
    if (domEl && (opts.force || document.activeElement !== domEl)) domEl.value = state.config.domain || '';
    if (toggle) toggle.checked = !!state.config.skip_bell;
    updatePhrasePreviewFromInputs();
  }

  function setDossierStatus(text, kind) {
    var node = byId('dossierStatus');
    if (!node) return;
    node.textContent = text || '';
    node.dataset.kind = kind || 'info';
  }

  async function handleSaveDossier() {
    var btn = byId('saveDossierBtn');
    var idEl = byId('identityInput');
    var domEl = byId('domainInput');
    if (!btn || btn.disabled || !idEl || !domEl) return;
    var identity = idEl.value.trim();
    var domain = domEl.value.trim();
    setButtonBusy(btn, true, '封存中……');
    setDossierStatus('正在将真名刻入圣契……', 'working');
    try {
      var res = await invoke('update_config', { identity: identity, domain: domain });
      if (!res || res.ok === false) throw new Error((res && res.error) || '圣殿拒绝封存此档案。');
      var rc = res.config || {};
      state.config.identity = rc.identity != null ? String(rc.identity) : identity;
      state.config.domain = rc.domain != null ? String(rc.domain) : domain;
      idEl.value = state.config.identity;
      domEl.value = state.config.domain;
      stopPreviewVoice();
      invalidateWelcomeAudioCache();
      renderIdentity();
      updatePhrasePreviewFromInputs();
      var full = buildWelcomeParts(state.config).full;
      setDossierStatus('档案已封存 · 圣殿将以此真名相迎。', 'success');
      showToast('success', '贤者档案已封存', full, 4200);
      backendLog('info', 'Magos dossier saved: ' + full);
    } catch (err) {
      var msg = errorMessage(err, '档案保存失败，机魂拒绝写入。');
      setDossierStatus('封存失败 · ' + msg, 'error');
      showToast('error', '档案封存失败', msg, 5000);
      backendLog('warn', 'Dossier save failed: ' + msg);
    } finally {
      setButtonBusy(btn, false);
    }
  }

  function cleanupPreviewVoice() {
    var pv = state.previewVoice;
    if (!pv) { setBgmDuck('preview', false); return; }
    try { pv.audio.pause(); } catch (err) { /* noop */ }
    try { URL.revokeObjectURL(pv.url); } catch (err) { /* noop */ }
    state.previewVoice = null;
    setBgmDuck('preview', false);
  }

  function stopPreviewVoice() {
    if (state.previewVoice) cleanupPreviewVoice();
  }

  function playPreviewVoice(info, engine) {
    cleanupPreviewVoice();
    var url = null;
    var audio = null;
    try {
      var blob = decodeAudioInfoToBlob(info);
      url = URL.createObjectURL(blob);
      audio = new Audio();
      audio.preload = 'auto';
      audio.src = url;
    } catch (err) {
      return Promise.resolve(false);
    }
    state.previewVoice = { audio: audio, url: url, engine: engine };
    setBgmDuck('preview', true);

    function finish(kind) {
      if (!state.previewVoice || state.previewVoice.audio !== audio) return;
      try { audio.pause(); } catch (err) { /* noop */ }
      try { URL.revokeObjectURL(url); } catch (err) { /* noop */ }
      state.previewVoice = null;
      setBgmDuck('preview', false);
      if (kind === 'ended') setDossierStatus('音律已重铸 · ' + engine + ' · 试听完毕。', 'success');
      else if (kind === 'error') setDossierStatus('音律已重铸 · ' + engine + ' · 试听播放受阻。', 'warn');
    }

    audio.addEventListener('ended', function () { finish('ended'); }, { once: true });
    audio.addEventListener('error', function () { finish('error'); }, { once: true });

    var playPromise = null;
    try { playPromise = audio.play(); } catch (err) {
      finish('error');
      return Promise.resolve(false);
    }
    return Promise.resolve(playPromise).then(function () {
      return true;
    }, function () {
      finish('error');
      return false;
    });
  }

  async function handleRebuildVoice() {
    var btn = byId('rebuildVoiceBtn');
    var idEl = byId('identityInput');
    var domEl = byId('domainInput');
    if (!btn || btn.disabled || !idEl || !domEl) return;
    var identity = idEl.value.trim();
    var domain = domEl.value.trim();
    setButtonBusy(btn, true, '重铸圣咏……');
    setDossierStatus('正在校准真名并重铸机械圣咏……', 'working');
    try {
      var saved = await invoke('update_config', { identity: identity, domain: domain });
      if (!saved || saved.ok === false) throw new Error((saved && saved.error) || '真名未能写入圣契。');
      var sc = saved.config || {};
      state.config.identity = sc.identity != null ? String(sc.identity) : identity;
      state.config.domain = sc.domain != null ? String(sc.domain) : domain;
      idEl.value = state.config.identity;
      domEl.value = state.config.domain;
      renderIdentity();
      updatePhrasePreviewFromInputs();

      var res = await invoke('rebuild_welcome_voice');
      if (!res || res.ok === false) throw new Error((res && res.error) || '语音引擎未能应答。');
      if (!res.audio_b64) throw new Error(res.error || '语音引擎未返回音频数据。');
      var parts = buildWelcomeParts(state.config);
      state.welcome.audioPhrase = parts.full;
      state.welcome.audioPromise = Promise.resolve(res);
      var engine = res.engine || 'vox';
      setDossierStatus('音律已重铸 · ' + engine + ' · 试听中……', 'success');
      showToast('success', '音律已重铸', '圣咏引擎：' + engine + ' · 祷词已更新', 3600);
      var played = await playPreviewVoice(res, engine);
      if (!played) setDossierStatus('音律已重铸 · ' + engine + ' · 试听播放受阻。', 'warn');
      backendLog('info', 'Welcome voice rebuilt (' + engine + ')');
    } catch (err) {
      var msg = errorMessage(err, '重铸语音失败，机魂拒绝应答。');
      setDossierStatus('重铸失败 · ' + msg, 'error');
      showToast('error', '音律重铸失败', msg, 5000);
      backendLog('warn', 'Welcome voice rebuild failed: ' + msg);
    } finally {
      setButtonBusy(btn, false);
    }
  }

  async function handleSkipBellToggle() {
    var toggle = byId('skipBellToggle');
    if (!toggle || !state.config) return;
    var desired = !!toggle.checked;
    toggle.disabled = true;
    try {
      var res = await invoke('update_config', { skip_bell: desired });
      if (!res || res.ok === false) throw new Error((res && res.error) || '圣殿拒绝保存仪式选项。');
      state.config.skip_bell = res.config && typeof res.config.skip_bell === 'boolean' ? res.config.skip_bell : desired;
      toggle.checked = !!state.config.skip_bell;
      showToast('info', '仪式选项已更新', state.config.skip_bell ? '下次启动将跳过统御大钟，直接迎宾。' : '下次启动将鸣响统御大钟 · 三响。', 3200);
      backendLog('info', 'skip_bell set to ' + state.config.skip_bell);
    } catch (err) {
      toggle.checked = !desired;
      showToast('error', '仪式选项保存失败', errorMessage(err, '圣殿未能保存此选项。'), 4200);
      backendLog('warn', 'skip_bell save failed: ' + errorMessage(err));
    } finally {
      toggle.disabled = false;
    }
  }

  /* ───────────────────── CONSECRATION ALTAR · DRIP ─────────────────── */

  function getDripNow() {
    var d = state.drip;
    var interval = d.interval > 0 ? d.interval : 600;
    var elapsed = d.anchorAt == null ? 0 : Math.max(0, (window.performance.now() - d.anchorAt) / 1000);
    var remaining = Math.max(0, (d.remainAnchor == null ? interval : d.remainAnchor) - elapsed);
    return { interval: interval, remaining: remaining, fraction: clamp(1 - remaining / interval, 0, 1) };
  }

  function parseDripSnapshot(raw) {
    if (!raw || typeof raw !== 'object') return null;
    if (raw.state && typeof raw.state === 'object') raw = raw.state;
    var out = {};
    var interval = toFiniteNumber(raw.interval_seconds);
    var remaining = toFiniteNumber(raw.remaining_seconds);
    var total = toFiniteNumber(raw.total_drops);
    var session = toFiniteNumber(raw.session_drops);
    var seq = toFiniteNumber(raw.event_seq);
    var cooldown = toFiniteNumber(raw.cooldown_remaining);
    if (interval !== null) out.interval = interval > 0 ? interval : 600;
    if (remaining !== null) out.remaining = Math.max(0, remaining);
    if (total !== null) out.total = Math.max(0, Math.floor(total));
    if (session !== null) out.session = Math.max(0, Math.floor(session));
    if (seq !== null) out.eventSeq = Math.floor(seq);
    if (cooldown !== null) out.cooldown = Math.max(0, cooldown);
    if (typeof raw.last_drop_source === 'string') out.lastSource = raw.last_drop_source;
    if (raw.last_drop_ts != null && toFiniteNumber(raw.last_drop_ts) !== null) out.lastDropTs = toFiniteNumber(raw.last_drop_ts);
    return out;
  }

  function applyDripSnapshot(parsed) {
    if (!parsed || typeof parsed !== 'object') return false;
    var d = state.drip;
    var now = window.performance.now();
    if (parsed.interval != null) d.interval = parsed.interval;
    if (parsed.remaining != null) { d.remainAnchor = parsed.remaining; d.anchorAt = now; }
    if (parsed.total != null) d.total = parsed.total;
    if (parsed.session != null) d.session = parsed.session;
    if (parsed.lastSource) d.lastDropSource = parsed.lastSource;
    if (parsed.lastDropTs != null) d.lastDropTs = parsed.lastDropTs;
    if (parsed.cooldown != null && parsed.cooldown > 0) {
      d.manualCooldownUntil = Math.max(d.manualCooldownUntil || 0, now + parsed.cooldown * 1000);
    }
    updateCountsUI(false);
    updateDripTick();
    return true;
  }

  function updateCountsUI(pulse) {
    var d = state.drip;
    var totalEl = byId('totalDrops');
    var sessionEl = byId('sessionDrops');
    setText(totalEl, String(d.total));
    setText(sessionEl, String(d.session));
    if (pulse) {
      [totalEl, sessionEl].forEach(function (node) {
        if (!node) return;
        safeAnimate(node, [
          { transform: 'scale(1)', color: '#f6e6c6', textShadow: '0 0 0 rgba(229,169,60,0)' },
          { transform: 'scale(1.16)', color: '#ffd878', textShadow: '0 0 22px rgba(229,169,60,.65)', offset: 0.32 },
          { transform: 'scale(1)', color: '#f6e6c6', textShadow: '0 0 0 rgba(229,169,60,0)' }
        ], { duration: 800, easing: 'cubic-bezier(.2,.8,.2,1)' });
      });
    }
  }

  function updateDripTick() {
    if (!state.config) return;
    var nowInfo = getDripNow();
    var interval = nowInfo.interval;
    var fraction = nowInfo.fraction;
    setText('gaugeRemaining', formatMMSS(nowInfo.remaining));
    setText('gaugeStart', formatMMSS(interval));
    var fill = byId('gaugeFill');
    if (fill) fill.style.width = (fraction * 100).toFixed(2) + '%';
    var bar = byId('gaugeBar');
    if (bar) bar.setAttribute('aria-valuenow', String(Math.round(fraction * 100)));
    var marker = byId('gaugeMarker');
    if (marker) marker.style.left = (fraction * 100).toFixed(2) + '%';
    var needle = byId('gaugeNeedle');
    if (needle) needle.setAttribute('transform', 'rotate(' + (-112 + fraction * 204).toFixed(1) + ' 117 130)');
  }

  function updateLeverCooldown() {
    var btn = byId('manualDripBtn');
    var hint = byId('leverHint');
    var hintText = byId('leverHintText');
    if (!btn || !hint) return;
    var d = state.drip;
    var now = window.performance.now();
    var coolingMs = Math.max(0, (d.manualCooldownUntil || 0) - now);
    var cooling = coolingMs > 0.5;
    var pending = !!d.manualInFlight;
    var disabled = pending || cooling || state.phase !== 'main';
    if (btn.disabled !== disabled) btn.disabled = disabled;
    btn.classList.toggle('is-cooling', pending || cooling);
    var mode = 'idle';
    var text = '拉动圣油阀 · 恭请机魂恩典';
    if (pending) { mode = 'pending'; text = '圣油阀转动中 · 正在领受恩典'; }
    else if (cooling) { mode = 'cooling'; text = '阀门复位中 · ' + (coolingMs / 1000).toFixed(1) + 's'; }
    if (hintText) setText(hintText, text);
    if (hint.dataset.mode !== mode) hint.dataset.mode = mode;
    hint.classList.toggle('is-cooling', pending || cooling);
  }

  function markDripConnected(ok, err) {
    var p = state.polling;
    if (ok) {
      p.dripFails = 0;
      if (!p.dripOk) { p.dripOk = true; updateConnectionUI(); }
      return;
    }
    p.dripFails += 1;
    if (p.dripFails >= 3 && p.dripOk) {
      p.dripOk = false;
      updateConnectionUI();
      backendLog('warn', 'Drip polling interrupted: ' + errorMessage(err, '机魂未回应。'));
    }
  }

  async function pollDripState() {
    if (state.phase !== 'main' || document.hidden) return;
    var d = state.drip;
    if (d.inFlight) return;
    var epoch = state.epoch;
    var manualEpoch = d.manualEpoch;
    d.inFlight = true;
    try {
      var raw = await invoke('get_drip_state');
      if (state.phase !== 'main' || state.epoch !== epoch) return;
      if (raw && raw.ok === false) throw new Error(raw.error || '圣殿未返回滴注状态。');
      var st = parseDripSnapshot(raw);
      if (!st) throw new Error('滴注状态数据无效。');
      if (manualEpoch !== d.manualEpoch) return; // a manual drip began while this poll was in flight
      if (st.eventSeq != null && d.lastEventSeq != null && st.eventSeq < d.lastEventSeq) return; // stale snapshot
      applyDripSnapshot(st);
      markDripConnected(true);
      if (d.manualInFlight) return;
      if (st.eventSeq != null) {
        if (d.lastEventSeq == null) {
          d.lastEventSeq = st.eventSeq;
        } else if (st.eventSeq > d.lastEventSeq) {
          var prev = d.lastEventSeq;
          d.lastEventSeq = st.eventSeq;
          triggerDripEvent({ source: st.lastSource || 'auto', count: st.eventSeq - prev });
        }
      }
    } catch (err) {
      if (state.phase === 'main' && state.epoch === epoch) markDripConnected(false, err);
    } finally {
      d.inFlight = false;
    }
  }

  function pickNextPrayerIndex() {
    if (PRAYERS.length < 2) return 0;
    var next = state.prayerIndex;
    var guard = 0;
    while (next === state.prayerIndex && guard < 20) {
      next = Math.floor(Math.random() * PRAYERS.length);
      guard++;
    }
    if (next === state.prayerIndex) next = (state.prayerIndex + 1) % PRAYERS.length;
    return next;
  }

  function renderPrayer(index, animate) {
    var el = byId('prayerText');
    if (!el) return;
    state.prayerIndex = index;
    el.textContent = PRAYERS[index];
    if (animate) {
      safeAnimate(el, [
        { opacity: 0, transform: 'translateY(8px)' },
        { opacity: 1, transform: 'translateY(0)' }
      ], { duration: 580, easing: 'cubic-bezier(.2,.8,.2,1)' });
    }
  }

  function triggerDripEvent(opts) {
    opts = opts || {};
    updateCountsUI(true);
    renderPrayer(pickNextPrayerIndex(), true);
    try { window.SanctumAudio.playDripSound(); } catch (err) { /* noop */ }
    if (state.phase === 'main' && state.activeTab === 'altar') {
      beginDripAnimation(window.performance.now());
    }
    backendLog('info', 'Holy oil drip (' + (opts.source || 'auto') + '); total=' + state.drip.total + ', session=' + state.drip.session);
  }

  async function handleManualDrip() {
    var d = state.drip;
    if (state.phase !== 'main' || d.manualInFlight) return;
    if (window.performance.now() < (d.manualCooldownUntil || 0)) {
      updateLeverCooldown();
      return;
    }
    d.manualEpoch += 1;
    d.manualInFlight = true;
    updateLeverCooldown();
    animateLeverPull();
    try { window.SanctumAudio.unlock(); } catch (err) { /* noop */ }
    try {
      var res = await invoke('manual_drip');
      if (state.phase !== 'main') return;
      if (res && res.ok) {
        var st = parseDripSnapshot(res.state || res);
        if (st) {
          applyDripSnapshot(st);
          if (st.eventSeq != null) {
            d.lastEventSeq = d.lastEventSeq == null ? st.eventSeq : Math.max(d.lastEventSeq, st.eventSeq);
          }
        } else {
          d.total += 1;
          d.session += 1;
          if (d.lastEventSeq != null) d.lastEventSeq += 1;
          updateCountsUI(false);
          updateDripTick();
        }
        var now = window.performance.now();
        d.manualCooldownUntil = Math.max(now + 1000, d.manualCooldownUntil || 0);
        var serverCooldown = toFiniteNumber(res.cooldown_remaining);
        if (serverCooldown !== null) d.manualCooldownUntil = Math.max(d.manualCooldownUntil, now + Math.max(0, serverCooldown) * 1000);
        d.manualInFlight = false;
        triggerDripEvent({ source: 'manual' });
      } else {
        var wait = res ? toFiniteNumber(res.cooldown_remaining) : null;
        if (wait !== null && wait > 0) d.manualCooldownUntil = Math.max(d.manualCooldownUntil || 0, window.performance.now() + wait * 1000);
        if (res && res.state) {
          var failState = parseDripSnapshot(res.state);
          if (failState) applyDripSnapshot(failState);
        }
        showToast('warn', '圣油阀尚未复位', (res && res.error) || '圣油尚在凝聚，请稍候片刻。', 3200);
      }
    } catch (err) {
      var msg = errorMessage(err, '机魂未能回应手动滴注。');
      showToast('error', '圣油滴注受阻', msg, 4200);
      backendLog('error', 'manual_drip failed: ' + msg);
    } finally {
      d.manualInFlight = false;
      updateLeverCooldown();
    }
  }

  function animateLeverPull() {
    var btn = byId('manualDripBtn');
    if (!btn) return;
    btn.classList.remove('is-pulling');
    // Force a reflow so the lever animation restarts on rapid, cooldown-gated pulls.
    void btn.offsetWidth;
    btn.classList.add('is-pulling');
    if (state.leverClassTimer) window.clearTimeout(state.leverClassTimer);
    state.leverClassTimer = window.setTimeout(function () {
      btn.classList.remove('is-pulling');
      state.leverClassTimer = null;
    }, 660);
  }

  /* ─────────────────── apparatus SVG / canvas fluid engine ─────────── */

  var oil = {
    running: false, raf: null, lastTs: 0,
    canvas: null, ctx: null, stage: null, cssW: 0, cssH: 0, dpr: 1,
    gearAngle: 9, gearKick: 0,
    valveStart: -99999, activeDrop: null, nozzleHoldUntil: 0,
    ripples: [], particles: [], steams: [], flash: 0,
    els: {}
  };

  var TIP_Y = 145;
  var DROP_START_Y = 153.2;
  var DROP_LAND_Y = 182.4;
  var DROP_VY0 = 18;
  var DROP_G = 300;

  function initOilEngine() {
    oil.stage = byId('apparatusStage');
    oil.canvas = byId('oilCanvas');
    oil.ctx = oil.canvas && oil.canvas.getContext ? oil.canvas.getContext('2d') : null;
    oil.els = {
      oilLiquid: byId('oilLiquid'),
      oilSurfaceLine: byId('oilSurfaceLine'),
      gearMain: byId('bowlGearMain'),
      gearLeft: byId('bowlGearLeft'),
      gearRight: byId('bowlGearRight'),
      valveWheel: byId('valveWheel'),
      gaugeNeedle: byId('gaugeNeedle')
    };
    if (oil.stage && 'ResizeObserver' in window) {
      try {
        var ro = new ResizeObserver(function () { resizeOilCanvas(); });
        ro.observe(oil.stage);
      } catch (err) { /* noop */ }
    }
    resizeOilCanvas();
  }

  function resizeOilCanvas() {
    if (!oil.stage || !oil.canvas) return;
    var rect = oil.stage.getBoundingClientRect();
    if (rect.width < 4 || rect.height < 4) return;
    // The WebView2 window is often 200% DPI; 1.5x keeps the oil glow smooth
    // without allocating/repainting a 4× pixel canvas every frame.
    var dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    var w = Math.max(1, Math.round(rect.width * dpr));
    var h = Math.max(1, Math.round(rect.height * dpr));
    if (oil.canvas.width !== w || oil.canvas.height !== h) {
      oil.canvas.width = w;
      oil.canvas.height = h;
    }
    oil.cssW = rect.width;
    oil.cssH = rect.height;
    oil.dpr = dpr;
  }

  function startOilPump() {
    if (oil.running) return;
    if (state.phase !== 'main' || state.activeTab !== 'altar') return;
    oil.running = true;
    oil.lastTs = 0;
    oil.lastRender = 0;
    oil.raf = window.requestAnimationFrame(oilFrame);
  }

  function stopOilPump() {
    if (!oil.running) return;
    oil.running = false;
    if (oil.raf !== null) { window.cancelAnimationFrame(oil.raf); oil.raf = null; }
    oil.activeDrop = null;
  }

  function beginDripAnimation(now) {
    if (!oil.running) return;
    oil.activeDrop = { start: now, hit: false };
    oil.nozzleHoldUntil = now + 470;
    oil.valveStart = now;
    oil.gearKick = Math.max(oil.gearKick || 0, 252);
    playBlessingFloat();
  }

  function playBlessingFloat() {
    var el = byId('dripBlessing');
    if (!el) return;
    if (el._sanctumAnim) { try { el._sanctumAnim.cancel(); } catch (err) { /* noop */ } }
    var frames = [
      { opacity: 0, transform: 'translate(-50%, 14px) scale(.92)' },
      { opacity: 1, transform: 'translate(-50%, 0) scale(1)', offset: 0.16 },
      { opacity: 1, transform: 'translate(-50%, -26px) scale(1)', offset: 0.62 },
      { opacity: 0, transform: 'translate(-50%, -58px) scale(1.04)' }
    ];
    var anim = safeAnimate(el, frames, { duration: 2500, easing: 'cubic-bezier(.2,.7,.2,1)', fill: 'none' });
    if (anim) el._sanctumAnim = anim;
  }

  function oilFrame(ts) {
    if (!oil.running) return;
    // Thermal/GPU guard: idle ritual animations at ~13 fps; ~30 fps while a
    // drop is in flight or the bowl gears are still spinning down. The
    // subtle idle wave/drop-bob remains smooth enough at this low frequency,
    // and the rAF loop naturally pauses while the window is hidden.
    var busy = !!oil.activeDrop || (oil.gearKick || 0) > 4 || (oil.flash || 0) > 0.02;
    var interval = busy ? 33 : 75;
    if (!oil.lastRender || ts - oil.lastRender >= interval) {
      var dt = oil.lastTs ? Math.min(0.10, Math.max(0.001, (ts - oil.lastTs) / 1000)) : 0.033;
      oil.lastTs = ts;
      oil.lastRender = ts;
      updateOilRig(ts, dt);
      drawOilCanvas(ts, dt);
    }
    oil.raf = window.requestAnimationFrame(oilFrame);
  }

  function updateOilRig(ts, dt) {
    // Interlocked bowl gears: gentle idle rotation, accelerated by each drip.
    oil.gearKick *= Math.exp(-dt / 1.35);
    var gearSpeed = 6.5 + oil.gearKick;
    oil.gearAngle = (oil.gearAngle + gearSpeed * dt) % 360;
    if (oil.els.gearMain) oil.els.gearMain.setAttribute('transform', 'translate(280 208) rotate(' + oil.gearAngle.toFixed(2) + ')');
    if (oil.els.gearLeft) oil.els.gearLeft.setAttribute('transform', 'translate(245 204) rotate(' + (-8 - oil.gearAngle * 1.38).toFixed(2) + ')');
    if (oil.els.gearRight) oil.els.gearRight.setAttribute('transform', 'translate(317 204) rotate(' + (10 - oil.gearAngle * 1.38).toFixed(2) + ')');

    // Brass valve wheel micro-turn on each anointment.
    var vt = (ts - oil.valveStart) / 1000;
    var pulse = 0;
    if (vt >= 0 && vt < 1.0) {
      if (vt < 0.18) pulse = easeOutCubic(vt / 0.18);
      else if (vt < 0.62) pulse = 1;
      else pulse = 1 - easeInOutCubic((vt - 0.62) / 0.38);
    }
    if (oil.els.valveWheel) oil.els.valveWheel.setAttribute('transform', 'rotate(' + (pulse * 112).toFixed(1) + ' 326 123)');

    // Waving oil surface inside the glass reservoir.
    var phase = ts / 1000;
    var amp = 1.5 + Math.sin(phase * 0.63) * 0.24;
    var x0 = 184;
    var x1 = 376;
    var count = 22;
    var lineD = '';
    for (var i = 0; i <= count; i++) {
      var x = x0 + (x1 - x0) * i / count;
      var y = 50.2 + Math.sin(x * 0.06 + phase * 1.5) * amp + Math.sin(x * 0.13 - phase * 0.85) * amp * 0.34;
      lineD += (i === 0 ? 'M ' : ' L ') + x.toFixed(1) + ' ' + y.toFixed(2);
    }
    if (oil.els.oilSurfaceLine) oil.els.oilSurfaceLine.setAttribute('d', lineD);
    if (oil.els.oilLiquid) oil.els.oilLiquid.setAttribute('d', lineD + ' L 376 102 L 184 102 Z');
  }

  function drawDropShape(ctx, x, y, r, elong, alpha) {
    var h = r * elong;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.beginPath();
    ctx.moveTo(x, y - h * 1.58);
    ctx.bezierCurveTo(x + r * 0.16, y - h * 0.9, x + r * 1.02, y - h * 0.24, x + r, y + r * 0.16);
    ctx.bezierCurveTo(x + r * 0.95, y + r * 0.85, x + r * 0.45, y + r * 1.14, x, y + r * 1.14);
    ctx.bezierCurveTo(x - r * 0.45, y + r * 1.14, x - r * 0.95, y + r * 0.85, x - r, y + r * 0.16);
    ctx.bezierCurveTo(x - r * 1.02, y - h * 0.24, x - r * 0.16, y - h * 0.9, x, y - h * 1.58);
    ctx.closePath();
    var g = ctx.createRadialGradient(x - r * 0.34, y - r * 0.16, r * 0.08, x, y, r * 1.45);
    g.addColorStop(0, '#fff6ce');
    g.addColorStop(0.26, '#ffd36a');
    g.addColorStop(0.66, '#e39728');
    g.addColorStop(1, '#8b420c');
    ctx.fillStyle = g;
    ctx.fill();
    ctx.lineWidth = 0.55;
    ctx.strokeStyle = 'rgba(255,229,164,.62)';
    ctx.stroke();
    ctx.beginPath();
    ctx.ellipse(x - r * 0.33, y - r * 0.08, r * 0.22, r * 0.38, -0.32, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(255,255,236,.76)';
    ctx.fill();
    ctx.restore();
  }

  function spawnOilImpact(now) {
    oil.flash = 1;
    var rippleSpecs = [
      [0, 88, 1.28, 0.95],
      [95, 68, 1.06, 0.8],
      [210, 82, 1.36, 0.68],
      [350, 52, 0.95, 0.6]
    ];
    rippleSpecs.forEach(function (sp) {
      oil.ripples.push({ born: now, delay: sp[0], maxRx: sp[1], dur: sp[2] * 1000, alpha: sp[3] });
    });
    var splashCount = 24;
    for (var i = 0; i < splashCount; i++) {
      var angle = (-158 + Math.random() * 136) * Math.PI / 180;
      var speed = 48 + Math.random() * 130;
      oil.particles.push({
        born: now + Math.random() * 36,
        x: 280 + (Math.random() * 24 - 12),
        y: 182.5,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        g: 310,
        life: 0.42 + Math.random() * 0.48,
        r: 0.9 + Math.random() * 1.9,
        bright: Math.random()
      });
    }
    for (var s = 0; s < 4; s++) {
      oil.steams.push({
        born: now + 110 + s * 230 + Math.random() * 130,
        x: 262 + Math.random() * 36,
        y: 181,
        rise: 34 + Math.random() * 28,
        drift: 7 + Math.random() * 11,
        size: 12 + Math.random() * 10,
        life: 1700 + Math.random() * 850,
        phase: Math.random() * 6.28
      });
    }
  }

  function drawOilCanvas(ts, dt) {
    var canvas = oil.canvas;
    var ctx = oil.ctx;
    if (!canvas || !ctx || !canvas.width || !canvas.height) return;
    var sx = canvas.width / 496;
    var sy = canvas.height / 260;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.setTransform(sx, 0, 0, sy, -32 * sx, 0);

    var nowInfo = getDripNow();
    var phase = ts / 1000;

    // Steam wisps — soft, translucent, drawn behind the splash.
    for (var si = oil.steams.length - 1; si >= 0; si--) {
      var sp = oil.steams[si];
      var sAge = (ts - sp.born) / sp.life;
      if (sAge < 0) continue;
      if (sAge >= 1) { oil.steams.splice(si, 1); continue; }
      var sEase = easeOutCubic(sAge);
      var sX = sp.x + Math.sin(sAge * Math.PI * 1.25 + sp.phase) * sp.drift * sAge;
      var sY = sp.y - sp.rise * sEase;
      var sR = sp.size * (0.72 + sAge * 0.95);
      var sAlpha = Math.sin(Math.PI * sAge) * 0.115;
      var sg = ctx.createRadialGradient(sX, sY, 0, sX, sY, sR);
      sg.addColorStop(0, 'rgba(255,228,164,' + sAlpha.toFixed(3) + ')');
      sg.addColorStop(0.5, 'rgba(229,169,60,' + (sAlpha * 0.45).toFixed(3) + ')');
      sg.addColorStop(1, 'rgba(229,169,60,0)');
      ctx.fillStyle = sg;
      ctx.beginPath();
      ctx.ellipse(sX, sY, sR * 0.78, sR * 1.1, 0, 0, Math.PI * 2);
      ctx.fill();
    }

    // Golden impact glow.
    oil.flash *= Math.exp(-dt * 5.6);
    if (oil.flash > 0.012) {
      var fg = ctx.createRadialGradient(280, 184, 0, 280, 184, 108);
      fg.addColorStop(0, 'rgba(255,242,198,' + (0.66 * oil.flash).toFixed(3) + ')');
      fg.addColorStop(0.35, 'rgba(255,197,86,' + (0.34 * oil.flash).toFixed(3) + ')');
      fg.addColorStop(1, 'rgba(229,169,60,0)');
      ctx.fillStyle = fg;
      ctx.beginPath();
      ctx.ellipse(280, 184, 108, 34, 0, 0, Math.PI * 2);
      ctx.fill();
    }

    // Elastic ripples across the oil pool.
    for (var ri = oil.ripples.length - 1; ri >= 0; ri--) {
      var rp = oil.ripples[ri];
      var age = ts - rp.born - rp.delay;
      if (age < 0) continue;
      var rpProgress = age / rp.dur;
      if (rpProgress >= 1) { oil.ripples.splice(ri, 1); continue; }
      var rEase = easeOutCubic(rpProgress);
      var rx = Math.max(1.2, rp.maxRx * rEase);
      var ry = Math.max(0.5, rx * 0.122);
      var rAlpha = Math.pow(1 - rpProgress, 1.65) * rp.alpha;
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(280, 183.6, rx, ry, 0, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(255,213,122,' + (rAlpha * 0.9).toFixed(3) + ')';
      ctx.lineWidth = 1.55 * (1 - rpProgress * 0.45);
      ctx.stroke();
      if (rpProgress < 0.7) {
        ctx.beginPath();
        ctx.ellipse(280, 182.7, Math.max(0.5, rx * 0.88), Math.max(0.3, ry * 0.84), 0, 0, Math.PI * 2);
        ctx.strokeStyle = 'rgba(255,246,214,' + (rAlpha * 0.52).toFixed(3) + ')';
        ctx.lineWidth = 0.8;
        ctx.stroke();
      }
      ctx.restore();
    }

    // Suspended oil droplets thrown up by the impact.
    for (var pi = oil.particles.length - 1; pi >= 0; pi--) {
      var p = oil.particles[pi];
      var pAge = (ts - p.born) / 1000;
      if (pAge < 0) continue;
      if (pAge >= p.life || p.y + p.vy * pAge > 212) { oil.particles.splice(pi, 1); continue; }
      var px = p.x + p.vx * pAge;
      var py = p.y + p.vy * pAge + 0.5 * p.g * pAge * pAge;
      var pLife = 1 - pAge / p.life;
      var pAlpha = clamp(Math.pow(pLife, 0.65), 0, 1);
      ctx.save();
      ctx.fillStyle = p.bright > 0.55 ? 'rgba(255,222,143,' + pAlpha.toFixed(3) + ')' : 'rgba(229,169,60,' + pAlpha.toFixed(3) + ')';
      ctx.beginPath();
      ctx.ellipse(px, py, p.r * (0.7 + 0.3 * pLife), p.r * (1.05 + Math.min(0.7, Math.abs(p.vy) / 220)), Math.atan2(p.vy + p.g * pAge, p.vx) - Math.PI / 2, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.arc(px - p.r * 0.28, py - p.r * 0.28, p.r * 0.28, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(255,251,232,' + (pAlpha * 0.66).toFixed(3) + ')';
      ctx.fill();
      ctx.restore();
    }

    // Expanding drop at the nozzle tip — grows as the charge completes.
    if (ts >= oil.nozzleHoldUntil) {
      var growR = 2.05 + 3.25 * Math.pow(nowInfo.fraction, 0.82);
      var bob = Math.sin(phase * 2.1) * 0.16 * (0.4 + nowInfo.fraction);
      var growY = TIP_Y + 1.3 + growR * 1.58 + bob;
      drawDropShape(ctx, 280, growY, growR, 1, 0.97);
    }

    // Detached drop falling with gravity.
    var ad = oil.activeDrop;
    if (ad && !ad.hit) {
      var fallT = Math.max(0, (ts - ad.start) / 1000);
      var fallY = DROP_START_Y + DROP_VY0 * fallT + 0.5 * DROP_G * fallT * fallT;
      if (fallY >= DROP_LAND_Y) {
        ad.hit = true;
        oil.activeDrop = null;
        spawnOilImpact(ts);
      } else {
        var stretch = 1 + 0.48 * Math.min(1, fallT * 2.3);
        drawDropShape(ctx, 280 + Math.sin(fallT * 14) * 0.3, fallY, 5.05, stretch, 1);
      }
    }
  }

  /* ─────────────────────────── event binding ───────────────────────── */

  function bindStaticEvents() {
    var bellAudio = byId('bellAudio');
    if (bellAudio) {
      bellAudio.addEventListener('error', onBellAudioError);
      bellAudio.addEventListener('ended', onBellAudioEnded);
    }
    var bellImage = byId('bellForegroundImage');
    if (bellImage) bellImage.addEventListener('error', onBellImageError);
    var bellSkip = byId('bellSkip');
    if (bellSkip) bellSkip.addEventListener('click', skipBell);
    var bellPrompt = byId('bellPrompt');
    if (bellPrompt) bellPrompt.addEventListener('click', handleBellPromptClick);

    var welcomePhase = byId('phase-welcome');
    if (welcomePhase) welcomePhase.addEventListener('click', skipWelcome);
    var welcomeSkip = byId('welcomeSkip');
    if (welcomeSkip) welcomeSkip.addEventListener('click', function (event) { event.stopPropagation(); skipWelcome(); });

    document.addEventListener('keydown', function (event) {
      var key = event.key;
      if (state.phase === 'bell') {
        if (key === 'Escape') { event.preventDefault(); skipBell(); }
        return;
      }
      if (state.phase === 'welcome') {
        if (key === 'Enter' || key === ' ' || key === 'Escape') {
          var target = event.target;
          if (target && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName || '')) return;
          event.preventDefault();
          skipWelcome();
        }
      }
    });

    // Tabs.
    var tabs = $$('.nav-tab');
    tabs.forEach(function (btn) {
      btn.addEventListener('click', function () { selectTab(btn.dataset.tab, { focus: false }); });
      btn.addEventListener('keydown', function (event) {
        var idx = tabs.indexOf(btn);
        var next = null;
        if (event.key === 'ArrowDown' || event.key === 'ArrowRight') next = (idx + 1) % tabs.length;
        else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') next = (idx - 1 + tabs.length) % tabs.length;
        else if (event.key === 'Home') next = 0;
        else if (event.key === 'End') next = tabs.length - 1;
        if (next === null) return;
        event.preventDefault();
        selectTab(tabs[next].dataset.tab, { focus: true });
      });
    });

    // Dossier.
    var saveBtn = byId('saveDossierBtn');
    if (saveBtn) saveBtn.addEventListener('click', handleSaveDossier);
    var voiceBtn = byId('rebuildVoiceBtn');
    if (voiceBtn) voiceBtn.addEventListener('click', handleRebuildVoice);
    var idInput = byId('identityInput');
    if (idInput) idInput.addEventListener('input', updatePhrasePreviewFromInputs);
    var domInput = byId('domainInput');
    if (domInput) domInput.addEventListener('input', updatePhrasePreviewFromInputs);
    var skipToggle = byId('skipBellToggle');
    if (skipToggle) skipToggle.addEventListener('change', handleSkipBellToggle);

    var arrayList = byId('arrayList');
    if (arrayList) {
      arrayList.addEventListener('click', function (event) {
        var btn = event.target && event.target.closest ? event.target.closest('button[data-action]') : null;
        if (!btn || !arrayList.contains(btn)) return;
        var card = btn.closest('.array-card');
        if (!card) return;
        handleArrayAction(card.dataset.arrayId, btn.dataset.action, btn);
      });
      arrayList.addEventListener('input', function (event) {
        var card = event.target && event.target.closest ? event.target.closest('.array-card') : null;
        if (!card) return;
        var msg = card.querySelector('.array-msg');
        if (msg && msg.dataset.kind && msg.dataset.kind !== 'pending' && msg.dataset.kind !== 'launching') {
          msg.textContent = '';
          msg.dataset.kind = '';
          card.dataset.msgKind = '';
        }
      });
    }

    // Altar.
    var lever = byId('manualDripBtn');
    if (lever) lever.addEventListener('click', handleManualDrip);

    // BGM.
    var bgmToggle = byId('bgmToggle');
    if (bgmToggle) bgmToggle.addEventListener('click', handleBgmToggle);
    var bgmVolume = byId('bgmVolume');
    if (bgmVolume) {
      bgmVolume.addEventListener('input', handleBgmInput);
      bgmVolume.addEventListener('change', handleBgmFlush);
    }
    var audio = getAudioEl();
    if (audio) {
      audio.addEventListener('error', function () {
        if (state.bgm.assetError) return;
        state.bgm.assetError = true;
        state.bgm.available = false;
        syncBgmUI();
        backendLog('warn', 'Background chant asset could not be loaded.');
      });
    }

    document.addEventListener('pointerdown', onUserGesture, { passive: true });
    document.addEventListener('keydown', onUserGesture);

    document.addEventListener('visibilitychange', function () {
      if (document.hidden) return;
      if (state.phase === 'main') {
        pollDripState();
        pollStatuses();
        if (state.activeTab === 'altar') {
          resizeOilCanvas();
          startOilPump();
        }
      }
    });

    window.addEventListener('resize', function () {
      if (state.phase === 'main' && state.activeTab === 'altar') resizeOilCanvas();
    });

    window.addEventListener('unhandledrejection', function (event) {
      // Keep the console and the bridge log healthy without crashing the UI.
      var msg = event && event.reason ? errorMessage(event.reason) : '未知异步错误';
      backendLog('warn', 'Unhandled rejection absorbed: ' + msg);
      if (event && typeof event.preventDefault === 'function') event.preventDefault();
    });
  }

  /* ───────────────────────────── startup ───────────────────────────── */

  async function startPreview() {
    var p = state.preview.requested;
    var hold = state.preview.hold;
    if (p === 'main') {
      enterMain({ tab: state.preview.tab === 'dossier' ? 'dossier' : 'altar', fromPreview: true });
      return;
    }
    if (p === 'welcome') {
      await enterWelcome({ hold: hold });
      return;
    }
    if (p === 'ritual') {
      switchPhase('ritual');
      await runRitual({ hold: hold });
      return;
    }
    if (p === 'bellfallback') {
      await enterBell({ forceFallback: true, hold: hold });
      return;
    }
    if (p === 'bell') {
      await enterBell({ hold: hold });
      return;
    }
    switchPhase('ritual');
    await runRitual({});
  }

  async function init() {
    try { window.SanctumGears.hydrate(document); } catch (err) { /* noop */ }
    decorateCorners();
    populateEmbers();
    bindStaticEvents();
    initOilEngine();
    syncBgmUI();
    try { ensureBellCues(); } catch (err) { /* noop */ }

    var epochBefore = state.epoch;
    var api = await resolveBridge();
    state.api = api;

    var boot = await invoke('get_bootstrap');
    var norm = normalizeBootstrap(boot);
    applyBootstrapData(norm);
    renderPrayer(0, false);
    syncDossierFromConfig({ force: true });
    renderIdentity();
    updateCountsUI(false);
    updateDripTick();
    updateLeverCooldown();
    syncBgmUI();
    ensureArraysBuilt();
    state.isPreview = !!(state.isMock && state.preview.requested);

    state.ready = true;
    if (window.__sanctum) window.__sanctum.ready = true;
    document.documentElement.dataset.ready = '1';
    backendLog('info', 'Bootstrap complete; bridge=' + state.bridgeMode + '; arrays=' + state.config.orchestrators.length);

    if (state.isMock && state.isPreview) {
      await startPreview();
    } else {
      switchPhase('ritual');
      await runRitual({});
    }
  }

  function handleInitFailure(err) {
    var msg = errorMessage(err, '无法读取圣殿启动数据，请稍后重试。');
    showFatalInit(msg);
  }

  /* ─────────────────────── dev / QA bridge hooks ───────────────────── */

  window.__sanctum = {
    version: '1.0.0',
    ready: false,
    get phase() { return state.phase; },
    get bridgeMode() { return state.bridgeMode; },
    get isMock() { return state.isMock; },
    getState: function () {
      var nowInfo = getDripNow();
      var audio = getAudioEl();
      return {
        phase: state.phase,
        activeTab: state.activeTab,
        isMock: state.isMock,
        isPreview: state.isPreview,
        bridgeMode: state.bridgeMode,
        config: state.config ? deepClone(state.config) : null,
        statuses: deepClone(state.statuses),
        assets: deepClone(state.assets),
        drip: {
          total: state.drip.total,
          session: state.drip.session,
          interval: state.drip.interval,
          remaining: nowInfo.remaining,
          fraction: nowInfo.fraction,
          lastEventSeq: state.drip.lastEventSeq,
          lastSource: state.drip.lastDropSource,
          manualInFlight: state.drip.manualInFlight,
          cooldownRemaining: Math.max(0, (state.drip.manualCooldownUntil || 0) - window.performance.now()) / 1000
        },
        bgm: {
          available: state.bgm.available,
          enabled: state.config ? !!state.config.bgm_enabled : false,
          volume: audio ? audio.volume : 0,
          paused: audio ? audio.paused : true,
          ducked: state.bgm.duckSources.size > 0,
          duckSources: Array.from(state.bgm.duckSources)
        },
        audio: window.SanctumAudio && typeof window.SanctumAudio.getState === 'function' ? window.SanctumAudio.getState() : null,
        welcomeAudioPhrase: state.welcome.audioPhrase,
        prayerIndex: state.prayerIndex,
        prayer: PRAYERS[state.prayerIndex]
      };
    },
    selectTab: function (name) {
      if (state.phase !== 'main') return null;
      return selectTab(name, { focus: false });
    },
    setPhase: async function (name) {
      if (!state.ready) return false;
      if (name === 'main') { enterMain({ tab: 'altar' }); return true; }
      if (name === 'welcome') { await enterWelcome({}); return true; }
      if (name === 'bell') { await enterBell({}); return true; }
      if (name === 'bellfallback') { await enterBell({ forceFallback: true }); return true; }
      if (name === 'ritual') {
        switchPhase('ritual');
        state.ritual.running = false;
        state.ritual.runEpoch = null;
        await runRitual({});
        return true;
      }
      return false;
    }
  };

  function start() {
    init().catch(handleInitFailure);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start, { once: true });
  } else {
    start();
  }
})();
