/**
 * KawanFokus — Focus Timer (Pomodoro, Custom Timer, Stopwatch)
 */
(function () {
  const user = KFAuth.requireAuth();
  if (!user) return;

  const RING_CIRCUMFERENCE = 2 * Math.PI * 96; // r = 96 -> ~603.19

  const state = {
    mode: "pomodoro", // 'pomodoro' | 'custom' | 'stopwatch'
    pomoMinutes: 25,
    pomoLabel: "Pomodoro Session",
    customMinutes: 45,
    totalSeconds: 25 * 60,
    remainingSeconds: 25 * 60,
    elapsedSeconds: 0,
    isRunning: false,
    isPaused: false,
    intervalId: null,
    activeSessionId: null,
  };

  // DOM elements
  const modeTabs = document.querySelectorAll(".mode-tab");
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
  const customPresets = document.getElementById("custom-presets");
  const pomoChips = document.querySelectorAll(".pomo-chip");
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

  function formatMMSS(seconds) {
    const safe = Math.max(0, seconds);
    const mins = Math.floor(safe / 60);
    const secs = safe % 60;
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }

  function formatHHMMSS(seconds) {
    const safe = Math.max(0, seconds);
    const hrs = Math.floor(safe / 3600);
    const mins = Math.floor((safe % 3600) / 60);
    const secs = safe % 60;
    return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }

  function updateRing() {
    if (state.totalSeconds <= 0) {
      ringProgress.style.strokeDashoffset = "0";
      return;
    }
    const ratio = state.remainingSeconds / state.totalSeconds;
    const offset = RING_CIRCUMFERENCE * (1 - ratio);
    ringProgress.style.strokeDashoffset = String(offset);
  }

  function renderUI() {
    // Mode tabs
    modeTabs.forEach((tab) => {
      const isActive = tab.dataset.mode === state.mode;
      tab.setAttribute("aria-selected", String(isActive));
      tab.className = isActive
        ? "mode-tab rounded-full py-2 text-xs font-semibold transition-all bg-pinkring text-navy shadow-sm"
        : "mode-tab rounded-full py-2 text-xs font-medium transition-all text-slate-500 hover:text-navy";
    });

    const isStopwatch = state.mode === "stopwatch";
    ringSection.classList.toggle("hidden", isStopwatch);
    stopwatchSection.classList.toggle("hidden", !isStopwatch);
    stopwatchSection.classList.toggle("flex", isStopwatch);

    const isCustomIdle = state.mode === "custom" && !state.isRunning;
    const isPomoIdle = state.mode === "pomodoro" && !state.isRunning;

    btnMinus.classList.toggle("hidden", !isCustomIdle);
    btnPlus.classList.toggle("hidden", !isCustomIdle);
    pomoPresets.classList.toggle("hidden", !isPomoIdle);
    customPresets.classList.toggle("hidden", !isCustomIdle);

    // Disable goal selector while running
    goalSelect.disabled = state.isRunning;

    if (isStopwatch) {
      stopwatchTime.textContent = formatHHMMSS(state.elapsedSeconds);
      stopwatchTime.classList.toggle("text-coral", state.isRunning && !state.isPaused);
      stopwatchTime.classList.toggle("text-pinkring", !state.isRunning || state.isPaused);

      if (!state.isRunning) {
        stopwatchStatus.textContent = "Tekan Start untuk menghitung durasi belajar";
      } else if (state.isPaused) {
        stopwatchStatus.textContent = "Sesi dijeda";
      } else {
        stopwatchStatus.textContent = "Stopwatch sedang berjalan...";
      }
      stopLabel.textContent = state.elapsedSeconds >= 60 ? "Selesai" : "Stop";
    } else {
      dialLabel.textContent =
        state.mode === "pomodoro" ? state.pomoLabel : "Custom Session";
      dialTime.textContent = formatMMSS(state.remainingSeconds);
      updateRing();

      if (!state.isRunning) {
        dialStatus.textContent = "Siap dimulai";
      } else if (state.isPaused) {
        dialStatus.textContent = "Sesi dijeda";
      } else {
        dialStatus.textContent = "Tetap fokus!";
      }
      stopLabel.textContent = "Stop";
    }

    // Controls visibility
    btnStart.classList.toggle("hidden", state.isRunning);
    runningControls.classList.toggle("hidden", !state.isRunning);

    iconPause.classList.toggle("hidden", state.isPaused);
    iconPlay.classList.toggle("hidden", !state.isPaused);
    pauseLabel.textContent = state.isPaused ? "Lanjut" : "Pause";
  }

  function highlightPomoChip() {
    pomoChips.forEach((chip) => {
      const mins = Number(chip.dataset.pomoMinutes);
      const active = mins === state.pomoMinutes;
      chip.className = active
        ? "pomo-chip px-3.5 py-1.5 rounded-full text-[11px] font-semibold bg-navy text-white transition"
        : "pomo-chip px-3.5 py-1.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-500 hover:text-navy transition";
    });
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

    if (state.mode === "pomodoro") {
      state.totalSeconds = state.pomoMinutes * 60;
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
    const durationMinutes =
      state.mode === "pomodoro"
        ? state.pomoMinutes
        : state.mode === "custom"
        ? state.customMinutes
        : 0;

    const goalId = goalSelect.value ? Number(goalSelect.value) : null;

    btnStart.disabled = true;
    try {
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

      state.activeSessionId = data.id;
      state.isRunning = true;
      state.isPaused = false;

      if (state.mode === "stopwatch") {
        state.elapsedSeconds = 0;
      } else {
        state.totalSeconds = durationMinutes * 60;
        state.remainingSeconds = state.totalSeconds;
      }

      renderUI();
      startTicking();
      showToast("Sesi fokus dimulai. Semangat!", "success");
    } catch (_) {
      showToast("Tidak dapat terhubung ke server.", "error");
    } finally {
      btnStart.disabled = false;
    }
  }

  function startTicking() {
    clearInterval(state.intervalId);
    state.intervalId = setInterval(() => {
      if (state.isPaused) return;

      if (state.mode === "stopwatch") {
        state.elapsedSeconds += 1;
        renderUI();
      } else {
        state.remainingSeconds -= 1;
        renderUI();

        if (state.remainingSeconds <= 0) {
          completeSession();
        }
      }
    }, 1000);
  }

  async function finishSession(status, durationOverride = null) {
    const sessionId = state.activeSessionId;
    clearInterval(state.intervalId);
    state.intervalId = null;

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
  }

  async function completeSession() {
    await finishSession("completed");
    showToast("Sesi fokus selesai! Progres tercatat.", "success");
  }

  async function stopSession() {
    if (state.mode === "stopwatch" && state.elapsedSeconds >= 60) {
      const elapsedMins = Math.max(1, Math.round(state.elapsedSeconds / 60));
      await finishSession("completed", elapsedMins);
      showToast(`Sesi stopwatch ${elapsedMins} menit tersimpan!`, "success");
    } else {
      await finishSession("aborted");
      showToast("Sesi dihentikan.", "info");
    }
  }

  function togglePause() {
    if (!state.isRunning) return;
    state.isPaused = !state.isPaused;
    renderUI();
  }

  // Event Listeners
  modeTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const nextMode = tab.dataset.mode;
      if (nextMode === state.mode) return;
      if (state.isRunning) {
        showToast("Hentikan sesi yang sedang berjalan dulu.", "info");
        return;
      }
      state.mode = nextMode;
      resetClockToModeDefaults();
    });
  });

  pomoChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      if (state.isRunning) return;
      state.pomoMinutes = Number(chip.dataset.pomoMinutes);
      state.pomoLabel = chip.dataset.pomoLabel;
      highlightPomoChip();
      resetClockToModeDefaults();
    });
  });

  customChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      if (state.isRunning) return;
      state.customMinutes = Number(chip.dataset.customMinutes);
      highlightCustomChip();
      resetClockToModeDefaults();
    });
  });

  btnMinus.addEventListener("click", () => {
    if (state.isRunning) return;
    state.customMinutes = Math.max(5, state.customMinutes - 5);
    highlightCustomChip();
    resetClockToModeDefaults();
  });

  btnPlus.addEventListener("click", () => {
    if (state.isRunning) return;
    state.customMinutes = Math.min(180, state.customMinutes + 5);
    highlightCustomChip();
    resetClockToModeDefaults();
  });

  btnStart.addEventListener("click", startSession);
  btnStop.addEventListener("click", stopSession);
  btnPause.addEventListener("click", togglePause);

  // Init
  highlightPomoChip();
  highlightCustomChip();
  resetClockToModeDefaults();
  loadGoals();
  loadTodayStats();
})();
