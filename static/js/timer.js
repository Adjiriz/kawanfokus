/**
 * KawanFokus — Focus Timer (Pomodoro dengan siklus kustom, Custom Timer, Stopwatch)
 * Menggunakan timestamp di localStorage (KFTimerStore) agar tetap berjalan
 * akurat saat pindah tab browser maupun berpindah halaman di dalam aplikasi.
 */
(function () {
  const user = KFAuth.requireAuth();
  if (!user) return;

  const RING_CIRCUMFERENCE = 2 * Math.PI * 96; // r = 96 -> ~603.19
  const DEFAULT_TITLE = document.title;
  const POMO_SETTINGS_KEY = `kf_pomo_settings_${user.user_id}`;

  const LIMITS = {
    focus: { min: 1, max: 120, fallback: 25 },
    short: { min: 1, max: 60, fallback: 5 },
    long: { min: 1, max: 60, fallback: 15 },
    cycles: { min: 2, max: 10, fallback: 4 },
  };

  function clampSetting(key, val) {
    const rule = LIMITS[key];
    const num = parseInt(val, 10);
    if (Number.isNaN(num)) return rule.fallback;
    return Math.max(rule.min, Math.min(rule.max, num));
  }

  function loadPomoSettings() {
    try {
      const raw = localStorage.getItem(POMO_SETTINGS_KEY);
      if (!raw) return { focus: 25, short: 5, long: 15, cycles: 4 };
      const parsed = JSON.parse(raw);
      return {
        focus: clampSetting("focus", parsed.focus),
        short: clampSetting("short", parsed.short),
        long: clampSetting("long", parsed.long),
        cycles: clampSetting("cycles", parsed.cycles),
      };
    } catch (_) {
      return { focus: 25, short: 5, long: 15, cycles: 4 };
    }
  }

  function savePomoSettings(settings) {
    localStorage.setItem(POMO_SETTINGS_KEY, JSON.stringify(settings));
  }

  const state = {
    mode: "pomodoro", // 'pomodoro' | 'custom' | 'stopwatch'
    pomoSettings: loadPomoSettings(),
    pomoPhase: "focus", // 'focus' | 'short_break' | 'long_break'
    pomoCompletedInCycle: 0, // 0 .. cycles - 1
    customMinutes: 45,
    totalSeconds: 25 * 60,
    remainingSeconds: 25 * 60,
    elapsedSeconds: 0,
    isRunning: false,
    isPaused: false,
    intervalId: null,
    activeSessionId: null,
    isCompleting: false,
  };

  // DOM elements
  const modeSelect = document.getElementById("mode-select");
  const goalSelect = document.getElementById("goal-select");
  const ringSection = document.getElementById("ring-section");
  const stopwatchSection = document.getElementById("stopwatch-section");
  const ringProgress = document.getElementById("timer-ring-progress");
  const dialLabel = document.getElementById("dial-label");
  const dialTime = document.getElementById("dial-time");
  const dialStatus = document.getElementById("dial-status");
  const stopwatchTime = document.getElementById("stopwatch-time");
  const stopwatchStatus = document.getElementById("stopwatch-status");

  const btnMinus = document.getElementById("btn-minus");
  const btnPlus = document.getElementById("btn-plus");
  const pomoPresets = document.getElementById("pomodoro-presets");
  const pomoSettingsGrid = document.getElementById("pomodoro-settings-grid");
  const pomoCycleDots = document.getElementById("pomo-cycle-dots");
  const pomoCycleText = document.getElementById("pomo-cycle-text");
  const btnPomoResetCycle = document.getElementById("btn-pomo-reset-cycle");
  const pomoInputs = {
    focus: document.getElementById("input-pomo-focus"),
    short: document.getElementById("input-pomo-short"),
    long: document.getElementById("input-pomo-long"),
    cycles: document.getElementById("input-pomo-cycles"),
  };
  const pomoStepButtons = document.querySelectorAll(".pomo-step-btn");

  const customPresets = document.getElementById("custom-presets");
  const customChips = document.querySelectorAll(".custom-chip");

  const btnStart = document.getElementById("btn-start");
  const runningControls = document.getElementById("running-controls");
  const btnStop = document.getElementById("btn-stop");
  const btnPause = document.getElementById("btn-pause");
  const iconPause = document.getElementById("icon-pause");
  const iconPlay = document.getElementById("icon-play");
  const pauseLabel = document.getElementById("pause-label");
  const stopLabel = document.getElementById("stop-label");

  const statSessions = document.getElementById("stat-sessions");
  const statMinutes = document.getElementById("stat-minutes");
  const statStreak = document.getElementById("stat-streak");

  // Collapsible Room Study Time Panel
  const btnToggleRoomPanel = document.getElementById("btn-toggle-room-panel");
  const roomPanelBody = document.getElementById("room-panel-body");
  const roomPanelChevron = document.getElementById("room-panel-chevron");
  const roomPanelBadge = document.getElementById("room-panel-badge");
  const timerRoomSelect = document.getElementById("timer-room-select");
  const timerRoomMembers = document.getElementById("timer-room-members");
  const SELECTED_ROOM_KEY = `kf_timer_room_${user.user_id}`;
  let isRoomPanelOpen = false;
  let roomRefreshTimer = null;

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text ?? "";
    return div.innerHTML;
  }

  function formatDurationShort(mins) {
    const m = Number(mins) || 0;
    if (m < 60) return `${m}m`;
    const hrs = Math.floor(m / 60);
    const rem = m % 60;
    return rem > 0 ? `${hrs}j ${rem}m` : `${hrs}j`;
  }

  function getCurrentPomoMinutes() {
    if (state.pomoPhase === "short_break") return state.pomoSettings.short;
    if (state.pomoPhase === "long_break") return state.pomoSettings.long;
    return state.pomoSettings.focus;
  }

  function getCurrentPomoLabel() {
    if (state.pomoPhase === "short_break") return "Istirahat";
    if (state.pomoPhase === "long_break") return "Istirahat Panjang";
    return "Pomodoro Fokus";
  }

  function syncPomoInputsUI() {
    pomoInputs.focus.value = String(state.pomoSettings.focus);
    pomoInputs.short.value = String(state.pomoSettings.short);
    pomoInputs.long.value = String(state.pomoSettings.long);
    pomoInputs.cycles.value = String(state.pomoSettings.cycles);
  }

  function renderCycleIndicator() {
    const total = state.pomoSettings.cycles;
    const completed = state.pomoCompletedInCycle;

    pomoCycleDots.innerHTML = Array.from({ length: total }, (_, idx) => {
      let cls = "bg-slate-200";
      if (idx < completed) {
        cls = "bg-coral";
      } else if (idx === completed && state.pomoPhase === "focus") {
        cls = "bg-navy";
      }
      return `<span class="w-2.5 h-2.5 rounded-full ${cls} transition-colors"></span>`;
    }).join("");

    if (state.pomoPhase === "short_break") {
      pomoCycleText.textContent = `Istirahat (${completed}/${total} fokus selesai)`;
    } else if (state.pomoPhase === "long_break") {
      pomoCycleText.textContent = `Istirahat Panjang (${total}/${total} fokus selesai)`;
    } else {
      const currentNum = Math.min(total, completed + 1);
      pomoCycleText.textContent = `Fokus ${currentNum}/${total}`;
    }
  }

  function updateRing() {
    if (state.totalSeconds <= 0) {
      ringProgress.style.strokeDashoffset = "0";
      return;
    }
    const ratio = state.remainingSeconds / state.totalSeconds;
    const offset = RING_CIRCUMFERENCE * (1 - ratio);
    ringProgress.style.strokeDashoffset = String(offset);

    // Ganti warna ring saat fase istirahat agar mudah dibedakan
    const isBreak = state.mode === "pomodoro" && state.pomoPhase !== "focus";
    ringProgress.setAttribute("stroke", isBreak ? "#A2D2E2" : "#E85063");
  }

  function renderUI() {
    modeSelect.value = state.mode;
    modeSelect.disabled = state.isRunning;

    const isStopwatch = state.mode === "stopwatch";
    ringSection.classList.toggle("hidden", isStopwatch);
    stopwatchSection.classList.toggle("hidden", !isStopwatch);
    stopwatchSection.classList.toggle("flex", isStopwatch);

    const isPomo = state.mode === "pomodoro";
    const isCustomIdle = state.mode === "custom" && !state.isRunning;

    btnMinus.classList.toggle("hidden", !isCustomIdle);
    btnPlus.classList.toggle("hidden", !isCustomIdle);
    pomoPresets.classList.toggle("hidden", !isPomo);
    pomoSettingsGrid.classList.toggle("hidden", !isPomo || state.isRunning);
    btnPomoResetCycle.classList.toggle("hidden", state.isRunning);
    customPresets.classList.toggle("hidden", !isCustomIdle);

    goalSelect.disabled = state.isRunning;

    if (isPomo) {
      renderCycleIndicator();
    }

    if (isStopwatch) {
      const formatted = KFTimerStore.formatHHMMSS(state.elapsedSeconds);
      stopwatchTime.textContent = formatted;
      stopwatchTime.classList.toggle("text-coral", state.isRunning && !state.isPaused);
      stopwatchTime.classList.toggle("text-pinkring", !state.isRunning || state.isPaused);

      if (!state.isRunning) {
        stopwatchStatus.textContent = "Tekan Start untuk menghitung durasi belajar";
        document.title = DEFAULT_TITLE;
      } else if (state.isPaused) {
        stopwatchStatus.textContent = "Sesi dijeda";
        document.title = `⏸ ${formatted} — KawanFokus`;
      } else {
        stopwatchStatus.textContent = "Stopwatch sedang berjalan...";
        document.title = `${formatted} — KawanFokus`;
      }
      btnStart.textContent = "Start Session";
      stopLabel.textContent = state.elapsedSeconds >= 60 ? "Selesai" : "Stop";
    } else {
      const formatted = KFTimerStore.formatMMSS(state.remainingSeconds);
      const isBreak = isPomo && state.pomoPhase !== "focus";
      dialLabel.textContent = isPomo ? getCurrentPomoLabel() : "Custom Session";
      dialLabel.className = isBreak
        ? "text-xs font-medium text-navy/70 mb-1"
        : "text-xs font-medium text-coral/80 mb-1";
      dialTime.textContent = formatted;
      dialTime.className = isBreak
        ? "text-[44px] leading-none font-bold text-navy tabular-nums tracking-tight"
        : "text-[44px] leading-none font-bold text-coral tabular-nums tracking-tight";
      updateRing();

      if (!state.isRunning) {
        dialStatus.textContent = isBreak ? "Waktunya istirahat sejenak" : "Siap dimulai";
        document.title = DEFAULT_TITLE;
      } else if (state.isPaused) {
        dialStatus.textContent = "Sesi dijeda";
        document.title = `⏸ ${formatted} — KawanFokus`;
      } else {
        dialStatus.textContent = isBreak ? "Nikmati istirahatmu" : "Tetap fokus!";
        document.title = `${formatted} — KawanFokus`;
      }
      btnStart.textContent = isBreak ? "Start Break" : "Start Session";
      const elapsedFocusSec = Math.max(0, state.totalSeconds - state.remainingSeconds);
      stopLabel.textContent = !isBreak && elapsedFocusSec >= 60 ? "Selesai" : "Stop";
    }

    btnStart.classList.toggle("hidden", state.isRunning);
    runningControls.classList.toggle("hidden", !state.isRunning);

    iconPause.classList.toggle("hidden", state.isPaused);
    iconPlay.classList.toggle("hidden", !state.isPaused);
    pauseLabel.textContent = state.isPaused ? "Lanjut" : "Pause";
  }

  function highlightCustomChip() {
    customChips.forEach((chip) => {
      const mins = Number(chip.dataset.customMinutes);
      const active = mins === state.customMinutes;
      chip.className = active
        ? "custom-chip px-3.5 py-1.5 rounded-full text-[11px] font-semibold bg-navy text-white transition"
        : "custom-chip px-3.5 py-1.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-500 hover:text-navy transition";
    });
  }

  function resetClockToModeDefaults() {
    clearInterval(state.intervalId);
    state.intervalId = null;
    state.isRunning = false;
    state.isPaused = false;
    state.activeSessionId = null;
    state.elapsedSeconds = 0;
    state.isCompleting = false;

    if (state.mode === "pomodoro") {
      state.totalSeconds = getCurrentPomoMinutes() * 60;
      state.remainingSeconds = state.totalSeconds;
    } else if (state.mode === "custom") {
      state.totalSeconds = state.customMinutes * 60;
      state.remainingSeconds = state.totalSeconds;
    } else {
      state.totalSeconds = 0;
      state.remainingSeconds = 0;
    }
    renderUI();
  }

  function syncFromStore() {
    const saved = KFTimerStore.get();
    if (!saved) return;

    if (saved.mode === "stopwatch") {
      state.elapsedSeconds = KFTimerStore.getElapsedSeconds(saved);
      renderUI();
    } else {
      state.remainingSeconds = KFTimerStore.getRemainingSeconds(saved);
      renderUI();
      if (state.remainingSeconds <= 0 && !saved.isPaused && !state.isCompleting) {
        completeSession();
      }
    }
  }

  function startTicking() {
    clearInterval(state.intervalId);
    state.intervalId = setInterval(syncFromStore, 500);
  }

  function restoreActiveTimerIfAny() {
    const saved = KFTimerStore.get();
    if (!saved) return false;

    state.mode = saved.mode || "pomodoro";
    state.activeSessionId = saved.sessionId || null;
    state.isRunning = true;
    state.isPaused = Boolean(saved.isPaused);
    state.totalSeconds = saved.totalSeconds || 0;

    if (state.mode === "pomodoro") {
      state.pomoPhase = saved.pomoPhase || "focus";
      state.pomoCompletedInCycle = saved.pomoCompletedInCycle || 0;
    } else if (state.mode === "custom") {
      state.customMinutes = saved.durationMinutes || 45;
      highlightCustomChip();
    }

    if (saved.goalId) {
      goalSelect.value = String(saved.goalId);
    }

    syncFromStore();
    if (state.isRunning) {
      startTicking();
    }
    return true;
  }

  async function loadGoals() {
    try {
      const res = await fetch("/api/goals", { headers: KFAuth.getHeaders() });
      if (!res.ok) return;
      const data = await res.json();
      const activeGoals = (data.goals || []).filter((g) => g.status !== "done");
      activeGoals.forEach((g) => {
        const opt = document.createElement("option");
        opt.value = String(g.id);
        opt.textContent = `${g.course_name} — ${g.title}`;
        goalSelect.appendChild(opt);
      });

      const saved = KFTimerStore.get();
      if (saved && saved.goalId) {
        goalSelect.value = String(saved.goalId);
      }
    } catch (_) {
      // Abaikan jika gagal memuat dropdown opsional
    }
  }

  async function loadTodayStats() {
    try {
      const res = await fetch("/api/sessions", { headers: KFAuth.getHeaders() });
      if (!res.ok) return;
      const data = await res.json();
      const today = data.today || {};
      statSessions.textContent = String(today.completed_sessions || 0);
      statMinutes.textContent = `${today.total_minutes || 0}m`;
      statStreak.textContent = `${today.current_streak || 0} hari`;
    } catch (_) {
      // Abaikan error jaringan sementara
    }
  }

  async function startSession() {
    const isBreak = state.mode === "pomodoro" && state.pomoPhase !== "focus";
    const durationMinutes =
      state.mode === "pomodoro"
        ? getCurrentPomoMinutes()
        : state.mode === "custom"
        ? state.customMinutes
        : 0;

    const label =
      state.mode === "pomodoro"
        ? getCurrentPomoLabel()
        : state.mode === "custom"
        ? "Custom Session"
        : "Stopwatch";

    const goalId = goalSelect.value ? Number(goalSelect.value) : null;

    btnStart.disabled = true;
    try {
      let sessionId = null;

      // Hanya fase fokus (bukan istirahat) yang dicatat ke tabel focus_sessions
      if (!isBreak) {
        const res = await fetch("/api/sessions", {
          method: "POST",
          headers: KFAuth.getHeaders(),
          body: JSON.stringify({
            duration_minutes: durationMinutes,
            goal_id: goalId,
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Gagal memulai sesi.", "error");
          return;
        }
        sessionId = data.id;
      }

      const nowMs = Date.now();
      const totalSeconds = durationMinutes * 60;

      state.activeSessionId = sessionId;
      state.isRunning = true;
      state.isPaused = false;
      state.totalSeconds = totalSeconds;
      state.remainingSeconds = totalSeconds;
      state.elapsedSeconds = 0;

      KFTimerStore.save({
        userId: user.user_id,
        sessionId,
        mode: state.mode,
        pomoPhase: state.pomoPhase,
        pomoCompletedInCycle: state.pomoCompletedInCycle,
        label,
        durationMinutes,
        totalSeconds,
        goalId,
        isPaused: false,
        targetEndMs: state.mode === "stopwatch" ? 0 : nowMs + totalSeconds * 1000,
        pausedRemainingMs: 0,
        startedAtMs: nowMs,
        elapsedBeforePauseMs: 0,
      });

      renderUI();
      startTicking();
      if (isRoomPanelOpen && timerRoomSelect.value) {
        loadSelectedRoomFocus(Number(timerRoomSelect.value));
      }
      showToast(
        isBreak ? `${label} dimulai!` : "Sesi fokus dimulai. Aman pindah tab!",
        "success"
      );
    } catch (_) {
      showToast("Tidak dapat terhubung ke server.", "error");
    } finally {
      btnStart.disabled = false;
    }
  }

  async function finishSession(status, durationOverride = null) {
    const sessionId = state.activeSessionId;
    clearInterval(state.intervalId);
    state.intervalId = null;
    KFTimerStore.clear();

    if (sessionId) {
      const payload = { status };
      if (durationOverride !== null) {
        payload.duration_minutes = durationOverride;
      }
      try {
        await fetch(`/api/sessions/${sessionId}`, {
          method: "PATCH",
          headers: KFAuth.getHeaders(),
          body: JSON.stringify(payload),
        });
      } catch (_) {
        // Tetap reset UI meski gagal sinkron
      }
    }

    resetClockToModeDefaults();
    loadTodayStats();
    if (isRoomPanelOpen && timerRoomSelect.value) {
      loadSelectedRoomFocus(Number(timerRoomSelect.value));
    }
  }

  async function completeSession() {
    if (state.isCompleting) return;
    state.isCompleting = true;

    const wasMode = state.mode;
    const wasPhase = state.pomoPhase;

    await finishSession("completed");

    if (wasMode === "pomodoro") {
      if (wasPhase === "focus") {
        state.pomoCompletedInCycle += 1;
        if (state.pomoCompletedInCycle >= state.pomoSettings.cycles) {
          state.pomoPhase = "long_break";
          showToast(
            `Fokus selesai! Waktunya Istirahat Panjang (${state.pomoSettings.long}m).`,
            "success"
          );
        } else {
          state.pomoPhase = "short_break";
          showToast(
            `Fokus selesai! Waktunya Istirahat (${state.pomoSettings.short}m).`,
            "success"
          );
        }
      } else {
        if (wasPhase === "long_break") {
          state.pomoCompletedInCycle = 0;
        }
        state.pomoPhase = "focus";
        showToast("Istirahat selesai! Siap lanjut fokus lagi.", "info");
      }
      resetClockToModeDefaults();
    } else {
      showToast("Sesi fokus selesai! Progres tercatat.", "success");
    }
  }

  async function stopSession() {
    const isBreak = state.mode === "pomodoro" && state.pomoPhase !== "focus";

    if (state.mode === "stopwatch") {
      if (state.elapsedSeconds >= 60) {
        const elapsedMins = Math.max(1, Math.round(state.elapsedSeconds / 60));
        await finishSession("completed", elapsedMins);
        showToast(`Sesi stopwatch ${elapsedMins} menit tersimpan!`, "success");
      } else {
        await finishSession("aborted");
        showToast("Sesi dihentikan (kurang dari 1 menit).", "info");
      }
      return;
    }

    if (isBreak) {
      await finishSession("aborted");
      showToast("Istirahat dihentikan.", "info");
      return;
    }

    const elapsedSeconds = Math.max(0, state.totalSeconds - state.remainingSeconds);
    if (elapsedSeconds >= 60) {
      const elapsedMins = Math.max(1, Math.round(elapsedSeconds / 60));
      await finishSession("completed", elapsedMins);
      showToast(`Sesi fokus ${elapsedMins} menit tetap tercatat!`, "success");
    } else {
      await finishSession("aborted");
      showToast("Sesi dihentikan (kurang dari 1 menit).", "info");
    }
  }

  function togglePause() {
    if (!state.isRunning) return;
    const saved = KFTimerStore.get();
    if (!saved) return;

    const nowMs = Date.now();
    if (!state.isPaused) {
      state.isPaused = true;
      saved.isPaused = true;
      if (state.mode === "stopwatch") {
        saved.elapsedBeforePauseMs =
          (saved.elapsedBeforePauseMs || 0) + (nowMs - saved.startedAtMs);
      } else {
        saved.pausedRemainingMs = Math.max(0, saved.targetEndMs - nowMs);
      }
    } else {
      state.isPaused = false;
      saved.isPaused = false;
      if (state.mode === "stopwatch") {
        saved.startedAtMs = nowMs;
      } else {
        saved.targetEndMs = nowMs + (saved.pausedRemainingMs || 0);
      }
    }

    KFTimerStore.save(saved);
    syncFromStore();
  }

  let saveSettingsTimer = null;

  function persistAccountSettings() {
    savePomoSettings(state.pomoSettings);
    clearTimeout(saveSettingsTimer);
    saveSettingsTimer = setTimeout(async () => {
      try {
        await fetch("/api/timer/settings", {
          method: "PUT",
          headers: KFAuth.getHeaders(),
          body: JSON.stringify({
            preferred_mode: state.mode,
            pomo_focus: state.pomoSettings.focus,
            pomo_short: state.pomoSettings.short,
            pomo_long: state.pomoSettings.long,
            pomo_cycles: state.pomoSettings.cycles,
            custom_minutes: state.customMinutes,
          }),
        });
      } catch (_) {
        // Tetap aman karena sudah tersimpan di cache lokal
      }
    }, 300);
  }

  async function loadAccountSettings() {
    try {
      const res = await fetch("/api/timer/settings", { headers: KFAuth.getHeaders() });
      if (!res.ok) return;
      const s = await res.json();
      state.pomoSettings = {
        focus: clampSetting("focus", s.pomo_focus),
        short: clampSetting("short", s.pomo_short),
        long: clampSetting("long", s.pomo_long),
        cycles: clampSetting("cycles", s.pomo_cycles),
      };
      state.customMinutes = Math.max(5, Math.min(180, parseInt(s.custom_minutes, 10) || 45));
      savePomoSettings(state.pomoSettings);
      syncPomoInputsUI();
      highlightCustomChip();

      if (!state.isRunning) {
        if (["pomodoro", "custom", "stopwatch"].includes(s.preferred_mode)) {
          state.mode = s.preferred_mode;
        }
        resetClockToModeDefaults();
      }
    } catch (_) {
      // Gunakan fallback localStorage jika offline
    }
  }

  function updatePomoSetting(key, newVal) {
    if (state.isRunning) return;
    state.pomoSettings[key] = clampSetting(key, newVal);
    if (state.pomoCompletedInCycle >= state.pomoSettings.cycles) {
      state.pomoCompletedInCycle = 0;
    }
    syncPomoInputsUI();
    resetClockToModeDefaults();
    persistAccountSettings();
  }

  // Event Listeners — Pomodoro Settings (+ / - dan input angka langsung)
  pomoStepButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.stepTarget;
      const delta = Number(btn.dataset.stepDelta);
      updatePomoSetting(key, state.pomoSettings[key] + delta);
    });
  });

  Object.entries(pomoInputs).forEach(([key, inputEl]) => {
    inputEl.addEventListener("change", () => {
      updatePomoSetting(key, inputEl.value);
    });
  });

  btnPomoResetCycle.addEventListener("click", () => {
    if (state.isRunning) return;
    state.pomoPhase = "focus";
    state.pomoCompletedInCycle = 0;
    resetClockToModeDefaults();
    showToast("Siklus Pomodoro direset ke Fokus 1.", "info");
  });

  // Event Listeners — Mode Dropdown & Custom Timer
  modeSelect.addEventListener("change", () => {
    if (state.isRunning) {
      modeSelect.value = state.mode;
      showToast("Hentikan sesi yang sedang berjalan dulu.", "info");
      return;
    }
    state.mode = modeSelect.value;
    resetClockToModeDefaults();
    persistAccountSettings();
  });

  customChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      if (state.isRunning) return;
      state.customMinutes = Number(chip.dataset.customMinutes);
      highlightCustomChip();
      resetClockToModeDefaults();
      persistAccountSettings();
    });
  });

  btnMinus.addEventListener("click", () => {
    if (state.isRunning) return;
    state.customMinutes = Math.max(5, state.customMinutes - 5);
    highlightCustomChip();
    resetClockToModeDefaults();
    persistAccountSettings();
  });

  btnPlus.addEventListener("click", () => {
    if (state.isRunning) return;
    state.customMinutes = Math.min(180, state.customMinutes + 5);
    highlightCustomChip();
    resetClockToModeDefaults();
    persistAccountSettings();
  });

  btnStart.addEventListener("click", startSession);
  btnStop.addEventListener("click", stopSession);
  btnPause.addEventListener("click", togglePause);

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && state.isRunning) {
      syncFromStore();
    }
  });

  async function loadRoomOptions() {
    try {
      const res = await fetch("/api/rooms", { headers: KFAuth.getHeaders() });
      if (!res.ok) return;
      const data = await res.json();
      const rooms = data.rooms || [];

      if (rooms.length === 0) {
        timerRoomSelect.innerHTML = '<option value="">Belum ada room</option>';
        timerRoomMembers.innerHTML =
          '<p class="text-[11px] text-slate-400 text-center py-3">Belum ada study room. <a href="/room" class="text-navy font-semibold underline">Buat atau gabung room</a>.</p>';
        return;
      }

      // Prioritaskan room yang sudah diikuti, lalu sisanya
      const savedId = localStorage.getItem(SELECTED_ROOM_KEY);
      timerRoomSelect.innerHTML = rooms
        .map(
          (r) =>
            `<option value="${r.id}">${escapeHtml(r.name)}${r.is_member ? " ★" : ""}</option>`
        )
        .join("");

      const hasSaved = savedId && rooms.some((r) => String(r.id) === String(savedId));
      const defaultRoom = hasSaved
        ? rooms.find((r) => String(r.id) === String(savedId))
        : rooms.find((r) => r.is_member) || rooms[0];

      if (defaultRoom) {
        timerRoomSelect.value = String(defaultRoom.id);
        roomPanelBadge.textContent = defaultRoom.name;
        roomPanelBadge.classList.remove("hidden");
        if (isRoomPanelOpen) {
          loadSelectedRoomFocus(defaultRoom.id);
        }
      }
    } catch (_) {
      timerRoomMembers.innerHTML =
        '<p class="text-[11px] text-coral text-center py-3">Gagal memuat daftar room.</p>';
    }
  }

  async function loadSelectedRoomFocus(roomId) {
    if (!roomId) return;
    try {
      const res = await fetch(`/api/rooms/${roomId}`, { headers: KFAuth.getHeaders() });
      if (!res.ok) return;
      const room = await res.json();

      roomPanelBadge.textContent = room.name;
      roomPanelBadge.classList.remove("hidden");

      const members = room.members || [];
      if (members.length === 0) {
        timerRoomMembers.innerHTML = `
          <div class="text-center py-3 space-y-1">
            <p class="text-[11px] text-slate-400">Belum ada anggota di room <strong>${escapeHtml(room.name)}</strong>.</p>
            <a href="/room" class="inline-block text-[11px] font-semibold text-navy underline">Gabung di halaman Room</a>
          </div>
        `;
        return;
      }

      timerRoomMembers.innerHTML = members
        .map((m) => {
          const initial = (m.username || "U").charAt(0).toUpperCase();
          const isMe = Number(m.id) === Number(user.user_id);
          return `
            <div class="flex items-center justify-between gap-2.5 rounded-xl bg-white border border-slate-100 px-3 py-2">
              <div class="flex items-center gap-2 min-w-0">
                <div class="relative shrink-0 w-7 h-7 rounded-full bg-cream border ${
                  m.is_focusing_now ? "border-coral" : "border-skyring"
                } flex items-center justify-center text-[10px] font-bold text-navy">
                  ${escapeHtml(initial)}
                  ${
                    m.is_focusing_now
                      ? '<span class="w-2 h-2 rounded-full bg-emerald-500 border border-white absolute -bottom-0.5 -right-0.5"></span>'
                      : ""
                  }
                </div>
                <div class="min-w-0">
                  <p class="text-[11px] font-bold text-navy truncate">
                    ${escapeHtml(m.username)}${isMe ? ' <span class="text-[10px] font-medium text-coral">(Kamu)</span>' : ""}
                  </p>
                  <p class="text-[10px] ${
                    m.is_focusing_now ? "text-emerald-600 font-medium" : "text-slate-400"
                  } truncate">
                    ${m.is_focusing_now ? "Sedang fokus" : `${m.today_sessions} sesi hari ini`}
                  </p>
                </div>
              </div>
              <span class="shrink-0 text-[11px] font-bold text-navy bg-cream/70 px-2.5 py-0.5 rounded-full tabular-nums">
                ${formatDurationShort(m.today_minutes)}
              </span>
            </div>
          `;
        })
        .join("");
    } catch (_) {
      timerRoomMembers.innerHTML =
        '<p class="text-[11px] text-coral text-center py-3">Gagal memuat study time room.</p>';
    }
  }

  btnToggleRoomPanel.addEventListener("click", () => {
    isRoomPanelOpen = !isRoomPanelOpen;
    btnToggleRoomPanel.setAttribute("aria-expanded", String(isRoomPanelOpen));
    roomPanelBody.classList.toggle("hidden", !isRoomPanelOpen);
    roomPanelChevron.classList.toggle("rotate-180", isRoomPanelOpen);

    clearInterval(roomRefreshTimer);
    if (isRoomPanelOpen) {
      const selectedId = Number(timerRoomSelect.value);
      if (selectedId) {
        loadSelectedRoomFocus(selectedId);
      } else {
        loadRoomOptions();
      }
      roomRefreshTimer = setInterval(() => {
        if (isRoomPanelOpen && timerRoomSelect.value) {
          loadSelectedRoomFocus(Number(timerRoomSelect.value));
        }
      }, 15000);
    }
  });

  timerRoomSelect.addEventListener("change", () => {
    const selectedId = Number(timerRoomSelect.value);
    if (!selectedId) return;
    localStorage.setItem(SELECTED_ROOM_KEY, String(selectedId));
    loadSelectedRoomFocus(selectedId);
  });

  // Init
  syncPomoInputsUI();
  highlightCustomChip();
  if (!restoreActiveTimerIfAny()) {
    resetClockToModeDefaults();
  }
  loadAccountSettings();
  loadGoals();
  loadTodayStats();
  loadRoomOptions();
})();
