/**
 * KawanFokus — Progress Page (Statistics & Achievement)
 */
(function () {
  const user = KFAuth.requireAuth();
  if (!user) return;

  const BAR_COLORS = ["bg-skyring", "bg-pinkring", "bg-coral"];

  const state = {
    activeTab: "statistics", // 'statistics' | 'achievement'
    range: "weekly", // 'weekly' | 'monthly'
    data: null,
  };

  // DOM
  const subtabStats = document.getElementById("subtab-statistics");
  const subtabAch = document.getElementById("subtab-achievement");
  const panelStats = document.getElementById("panel-statistics");
  const panelAch = document.getElementById("panel-achievement");

  const rangeWeekly = document.getElementById("range-weekly");
  const rangeMonthly = document.getElementById("range-monthly");

  const kpiTime = document.getElementById("kpi-time");
  const kpiSessions = document.getElementById("kpi-sessions");
  const kpiStreak = document.getElementById("kpi-streak");
  const chartTitle = document.getElementById("chart-title");
  const chartPeak = document.getElementById("chart-peak");
  const barChart = document.getElementById("bar-chart");
  const barLabels = document.getElementById("bar-labels");
  const goalsStatText = document.getElementById("goals-stat-text");

  const achStreakTitle = document.getElementById("ach-streak-title");
  const achConsistencyGrid = document.getElementById("ach-consistency-grid");
  const achUnlockedCount = document.getElementById("ach-unlocked-count");
  const achievementsList = document.getElementById("achievements-list");

  function formatDuration(minutes) {
    const m = Number(minutes) || 0;
    if (m < 60) return `${m}m`;
    const hrs = Math.floor(m / 60);
    const rem = m % 60;
    return rem > 0 ? `${hrs}h ${rem}m` : `${hrs}h`;
  }

  function renderTabs() {
    const isStats = state.activeTab === "statistics";
    panelStats.classList.toggle("hidden", !isStats);
    panelAch.classList.toggle("hidden", isStats);

    subtabStats.setAttribute("aria-selected", String(isStats));
    subtabAch.setAttribute("aria-selected", String(!isStats));

    subtabStats.className = isStats
      ? "rounded-full py-2 text-xs font-semibold bg-navy text-white shadow-sm transition-all"
      : "rounded-full py-2 text-xs font-medium text-slate-500 hover:text-navy transition-all";

    subtabAch.className = !isStats
      ? "rounded-full py-2 text-xs font-semibold bg-navy text-white shadow-sm transition-all"
      : "rounded-full py-2 text-xs font-medium text-slate-500 hover:text-navy transition-all";
  }

  function renderRangeToggle() {
    const isWeekly = state.range === "weekly";
    rangeWeekly.className = isWeekly
      ? "px-3 py-1 rounded-full text-[11px] font-semibold bg-navy text-white transition"
      : "px-3 py-1 rounded-full text-[11px] font-medium text-slate-500 hover:text-navy transition";

    rangeMonthly.className = !isWeekly
      ? "px-3 py-1 rounded-full text-[11px] font-semibold bg-navy text-white transition"
      : "px-3 py-1 rounded-full text-[11px] font-medium text-slate-500 hover:text-navy transition";

    chartTitle.textContent = isWeekly ? "Daily Focus (Minutes)" : "Weekly Focus (4 Weeks)";
  }

  function renderData() {
    if (!state.data) return;
    const { summary, chart, week_consistency, achievements } = state.data;

    // KPIs
    kpiTime.textContent = formatDuration(summary.total_minutes);
    kpiSessions.textContent = String(summary.total_sessions || 0);
    const streak = summary.current_streak || 0;
    kpiStreak.textContent = `${streak} ${streak === 1 ? "Day" : "Days"}`;
    goalsStatText.textContent = `${summary.done_goals} dari ${summary.total_goals} target selesai`;

    // Bar Chart
    const maxMins = Math.max(...chart.map((c) => c.minutes), 0);
    chartPeak.textContent = `Peak: ${formatDuration(maxMins)}`;

    barChart.innerHTML = chart
      .map((item, idx) => {
        const pct = maxMins > 0 ? Math.max(8, Math.round((item.minutes / maxMins) * 100)) : 6;
        const barColor =
          item.minutes > 0 ? BAR_COLORS[idx % BAR_COLORS.length] : "bg-slate-100";
        return `
          <div class="flex-1 h-full flex flex-col items-center justify-end group">
            <span class="text-[10px] font-semibold text-navy mb-1 opacity-80">
              ${item.minutes > 0 ? `${item.minutes}m` : ""}
            </span>
            <div
              class="w-full max-w-[30px] rounded-t-xl ${barColor} transition-all duration-300 group-hover:opacity-85"
              style="height: ${pct}%;"
              title="${item.label}: ${item.minutes} menit (${item.sessions} sesi)"
            ></div>
          </div>
        `;
      })
      .join("");

    barLabels.innerHTML = chart
      .map(
        (item) => `
          <span class="flex-1 text-center text-[11px] font-medium text-slate-400">
            ${item.label}
          </span>
        `
      )
      .join("");

    // Achievement Tab — Streak Strip
    achStreakTitle.textContent = `Streak: ${streak} ${streak === 1 ? "Day" : "Days"}`;
    achConsistencyGrid.innerHTML = (week_consistency || [])
      .map(
        (d) => `
          <div class="flex flex-col items-center">
            <div
              class="w-full aspect-square rounded-2xl transition-transform hover:scale-105 ${
                d.studied ? "bg-coral" : "bg-cream"
              }"
              title="${d.day} (${d.date}): ${d.minutes}m"
            ></div>
            <span class="text-[11px] text-slate-500 mt-1.5">${d.day}</span>
          </div>
        `
      )
      .join("");

    // Achievements List
    const unlockedCount = (achievements || []).filter((a) => a.unlocked).length;
    achUnlockedCount.textContent = `${unlockedCount}/${(achievements || []).length}`;

    achievementsList.innerHTML = (achievements || [])
      .map((ach, idx) => {
        const cardBg = ach.unlocked
          ? "bg-skyring/45 border-skyring/60"
          : idx % 2 === 0
          ? "bg-cream/65 border-cream"
          : "bg-slate-50 border-slate-100";
        const badgeBg = ach.unlocked ? "bg-navy text-white" : "bg-white text-slate-400";
        return `
          <article class="rounded-2xl border p-4 ${cardBg} transition">
            <div class="flex items-start justify-between gap-3">
              <div class="flex items-start gap-3 min-w-0">
                <div class="w-9 h-9 rounded-xl ${badgeBg} flex items-center justify-center shrink-0 shadow-sm">
                  ${
                    ach.unlocked
                      ? '<svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>'
                      : '<svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/></svg>'
                  }
                </div>
                <div class="min-w-0">
                  <h3 class="text-xs font-bold text-navy">${ach.title}</h3>
                  <p class="text-[11px] text-slate-500 mt-0.5">${ach.description}</p>
                </div>
              </div>
              <span class="shrink-0 text-[10px] font-bold px-2.5 py-1 rounded-full ${
                ach.unlocked ? "bg-navy text-white" : "bg-white/80 text-slate-500"
              }">
                ${ach.unlocked ? "Unlocked" : `${ach.current}/${ach.target}`}
              </span>
            </div>

            <div class="w-full h-1.5 rounded-full bg-white/80 overflow-hidden mt-3">
              <div
                class="h-full rounded-full ${ach.unlocked ? "bg-navy" : "bg-coral"} transition-all duration-300"
                style="width: ${ach.percent}%;"
              ></div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  async function fetchProgress() {
    try {
      const res = await fetch(`/api/progress?range=${state.range}`, {
        headers: KFAuth.getHeaders(),
      });
      if (!res.ok) {
        showToast("Gagal memuat data progres.", "error");
        return;
      }
      state.data = await res.json();
      renderData();
    } catch (_) {
      showToast("Tidak dapat terhubung ke server.", "error");
    }
  }

  // Listeners
  subtabStats.addEventListener("click", () => {
    state.activeTab = "statistics";
    renderTabs();
  });

  subtabAch.addEventListener("click", () => {
    state.activeTab = "achievement";
    renderTabs();
  });

  rangeWeekly.addEventListener("click", () => {
    if (state.range === "weekly") return;
    state.range = "weekly";
    renderRangeToggle();
    fetchProgress();
  });

  rangeMonthly.addEventListener("click", () => {
    if (state.range === "monthly") return;
    state.range = "monthly";
    renderRangeToggle();
    fetchProgress();
  });

  // Init
  renderTabs();
  renderRangeToggle();
  fetchProgress();
})();
