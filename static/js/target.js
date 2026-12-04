/**
 * KawanFokus — Your Target Page Logic
 */
(function () {
  const user = KFAuth.requireAuth();
  if (!user) return;

  const COURSE_ACCENTS = [
    { dot: "bg-skyring", bar: "bg-skyring", soft: "bg-skyring/20 text-navy" },
    { dot: "bg-pinkring", bar: "bg-pinkring", soft: "bg-pinkring/25 text-navy" },
    { dot: "bg-coral", bar: "bg-coral", soft: "bg-coral/15 text-coral" },
    { dot: "bg-navy", bar: "bg-navy", soft: "bg-navy/10 text-navy" },
  ];

  const STATUS_META = {
    todo: { label: "To Do", badge: "bg-slate-100 text-slate-600", next: "in_progress" },
    in_progress: { label: "In Progress", badge: "bg-skyring/35 text-navy", next: "done" },
    done: { label: "Done", badge: "bg-coral/15 text-coral", next: "todo" },
  };

  const state = {
    courses: [],
    goals: [],
    summary: { total: 0, completed: 0, progress_percent: 0 },
    statusFilter: "all",
    courseFilter: "all",
  };

  // DOM
  const summarySubtitle = document.getElementById("target-summary-subtitle");
  const overallPercent = document.getElementById("overall-percent");
  const overallBar = document.getElementById("overall-bar");
  const statusTabs = document.querySelectorAll(".status-tab");
  const courseChipsEl = document.getElementById("course-chips");
  const targetsContainer = document.getElementById("targets-container");

  // Modal DOM
  const newModal = document.getElementById("new-modal");
  const btnOpenNew = document.getElementById("btn-open-new");
  const btnCloseModal = document.getElementById("btn-close-modal");
  const modalTabGoal = document.getElementById("modal-tab-goal");
  const modalTabCourse = document.getElementById("modal-tab-course");
  const formAddGoal = document.getElementById("form-add-goal");
  const formAddCourse = document.getElementById("form-add-course");
  const goalCourseSelect = document.getElementById("goal-course-select");
  const noCourseHint = document.getElementById("no-course-hint");
  const goalTitleInput = document.getElementById("goal-title-input");
  const courseNameInput = document.getElementById("course-name-input");

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function renderSummary() {
    const { total, completed, progress_percent } = state.summary;
    summarySubtitle.textContent = `${completed} dari ${total} target selesai`;
    overallPercent.textContent = `${progress_percent}%`;
    overallBar.style.width = `${progress_percent}%`;
  }

  function renderStatusTabs() {
    statusTabs.forEach((tab) => {
      const active = tab.dataset.statusFilter === state.statusFilter;
      tab.className = active
        ? "status-tab text-xs font-semibold text-navy border-b-2 border-coral pb-1.5 -mb-[11px] whitespace-nowrap transition"
        : "status-tab text-xs font-medium text-slate-400 hover:text-navy pb-1.5 -mb-[11px] whitespace-nowrap transition";
    });
  }

  function renderCourseChips() {
    const chips = [
      `<button type="button" data-course-filter="all" class="course-chip shrink-0 px-3 py-1.5 rounded-full text-[11px] transition ${
        state.courseFilter === "all"
          ? "bg-navy text-white font-semibold"
          : "bg-slate-100 text-slate-500 hover:text-navy font-medium"
      }">Semua Matkul</button>`,
    ];

    state.courses.forEach((course) => {
      const active = String(state.courseFilter) === String(course.id);
      chips.push(
        `<button type="button" data-course-filter="${course.id}" class="course-chip shrink-0 px-3 py-1.5 rounded-full text-[11px] transition ${
          active
            ? "bg-navy text-white font-semibold"
            : "bg-slate-100 text-slate-500 hover:text-navy font-medium"
        }">${escapeHtml(course.name)}</button>`
      );
    });

    courseChipsEl.innerHTML = chips.join("");

    courseChipsEl.querySelectorAll(".course-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.courseFilter = btn.dataset.courseFilter;
        renderCourseChips();
        renderTargets();
      });
    });
  }

  function populateCourseSelect() {
    goalCourseSelect.innerHTML = '<option value="">Pilih mata kuliah...</option>';
    state.courses.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = String(c.id);
      opt.textContent = c.name;
      goalCourseSelect.appendChild(opt);
    });
    noCourseHint.classList.toggle("hidden", state.courses.length > 0);
  }

  function renderTargets() {
    if (state.courses.length === 0) {
      targetsContainer.innerHTML = `
        <div class="rounded-3xl border border-dashed border-slate-200 p-8 text-center">
          <p class="text-sm font-semibold text-navy">Belum ada mata kuliah</p>
          <p class="text-xs text-slate-400 mt-1">Tekan tombol <strong>+ New</strong> di kanan atas untuk menambah mata kuliah & target belajar pertamamu.</p>
        </div>
      `;
      return;
    }

    const filteredCourses =
      state.courseFilter === "all"
        ? state.courses
        : state.courses.filter((c) => String(c.id) === String(state.courseFilter));

    const cardsHtml = [];

    filteredCourses.forEach((course, idx) => {
      const accent = COURSE_ACCENTS[idx % COURSE_ACCENTS.length];
      const allCourseGoals = state.goals.filter((g) => g.course_id === course.id);
      const doneCount = allCourseGoals.filter((g) => g.status === "done").length;
      const pct = allCourseGoals.length
        ? Math.round((doneCount / allCourseGoals.length) * 100)
        : 0;

      const visibleGoals =
        state.statusFilter === "all"
          ? allCourseGoals
          : allCourseGoals.filter((g) => g.status === state.statusFilter);

      if (state.statusFilter !== "all" && visibleGoals.length === 0) {
        return;
      }

      const goalsListHtml =
        visibleGoals.length === 0
          ? `<p class="text-[11px] text-slate-400 py-1">Belum ada target untuk mata kuliah ini.</p>`
          : visibleGoals
              .map((g) => {
                const meta = STATUS_META[g.status] || STATUS_META.todo;
                const isDone = g.status === "done";
                return `
                  <div class="flex items-center justify-between gap-2.5 py-2 border-t border-slate-100 first:border-t-0">
                    <button
                      type="button"
                      data-toggle-goal="${g.id}"
                      data-next-status="${meta.next}"
                      class="flex items-center gap-2.5 min-w-0 flex-1 text-left group"
                      title="Klik untuk ubah status"
                    >
                      <span class="w-4 h-4 rounded-full border-2 shrink-0 flex items-center justify-center transition ${
                        isDone
                          ? "bg-coral border-coral text-white"
                          : g.status === "in_progress"
                          ? "border-skyring bg-skyring/30"
                          : "border-slate-300 group-hover:border-navy"
                      }">
                        ${
                          isDone
                            ? '<svg class="w-2.5 h-2.5" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>'
                            : ""
                        }
                      </span>
                      <span class="text-xs font-medium truncate ${
                        isDone ? "line-through text-slate-400" : "text-navy"
                      }">${escapeHtml(g.title)}</span>
                    </button>

                    <div class="flex items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        data-toggle-goal="${g.id}"
                        data-next-status="${meta.next}"
                        class="px-2 py-0.5 rounded-full text-[10px] font-semibold ${meta.badge} transition hover:opacity-80"
                      >
                        ${meta.label}
                      </button>
                      <button
                        type="button"
                        data-delete-goal="${g.id}"
                        aria-label="Hapus target"
                        class="p-1 rounded-lg text-slate-300 hover:text-coral hover:bg-red-50 transition"
                      >
                        <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" d="M6 7h12M9 7V5a1 1 0 011-1h4a1 1 0 011 1v2m-7 0v12a1 1 0 001 1h6a1 1 0 001-1V7" />
                        </svg>
                      </button>
                    </div>
                  </div>
                `;
              })
              .join("");

      cardsHtml.push(`
        <article class="rounded-2xl border border-slate-100 bg-white p-4 shadow-sm">
          <div class="flex items-center justify-between gap-2 mb-2.5">
            <div class="flex items-center gap-2 min-w-0">
              <span class="w-2.5 h-2.5 rounded-full shrink-0 ${accent.dot}"></span>
              <h2 class="text-sm font-bold text-navy truncate">${escapeHtml(course.name)}</h2>
            </div>
            <div class="flex items-center gap-2 shrink-0">
              <span class="text-[11px] font-semibold text-slate-500">${doneCount}/${allCourseGoals.length} (${pct}%)</span>
              <button
                type="button"
                data-delete-course="${course.id}"
                aria-label="Hapus mata kuliah"
                class="p-1 rounded-lg text-slate-300 hover:text-coral hover:bg-red-50 transition"
                title="Hapus mata kuliah"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M6 7h12M9 7V5a1 1 0 011-1h4a1 1 0 011 1v2m-7 0v12a1 1 0 001 1h6a1 1 0 001-1V7" />
                </svg>
              </button>
            </div>
          </div>

          <!-- Progress Bar -->
          <div class="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden mb-3">
            <div class="h-full rounded-full ${accent.bar} transition-all duration-300" style="width: ${pct}%;"></div>
          </div>

          <!-- Goals -->
          <div>${goalsListHtml}</div>
        </article>
      `);
    });

    if (cardsHtml.length === 0) {
      targetsContainer.innerHTML = `
        <div class="rounded-3xl border border-dashed border-slate-200 p-8 text-center">
          <p class="text-xs font-medium text-slate-400">Tidak ada target dengan filter ini.</p>
        </div>
      `;
      return;
    }

    targetsContainer.innerHTML = cardsHtml.join("");

    // Attach goal toggle listeners
    targetsContainer.querySelectorAll("[data-toggle-goal]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const goalId = btn.dataset.toggleGoal;
        const nextStatus = btn.dataset.nextStatus;
        await updateGoalStatus(goalId, nextStatus);
      });
    });

    // Attach goal delete listeners
    targetsContainer.querySelectorAll("[data-delete-goal]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const goalId = btn.dataset.deleteGoal;
        await deleteGoal(goalId);
      });
    });

    // Attach course delete listeners
    targetsContainer.querySelectorAll("[data-delete-course]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const courseId = btn.dataset.deleteCourse;
        if (!confirm("Hapus mata kuliah ini beserta semua target di dalamnya?")) return;
        await deleteCourse(courseId);
      });
    });
  }

  async function fetchAllData() {
    try {
      const [coursesRes, goalsRes] = await Promise.all([
        fetch("/api/courses", { headers: KFAuth.getHeaders() }),
        fetch("/api/goals", { headers: KFAuth.getHeaders() }),
      ]);
      if (coursesRes.ok) {
        state.courses = await coursesRes.json();
      }
      if (goalsRes.ok) {
        const goalsData = await goalsRes.json();
        state.goals = goalsData.goals || [];
        state.summary = goalsData.summary || { total: 0, completed: 0, progress_percent: 0 };
      }
      renderSummary();
      renderCourseChips();
      populateCourseSelect();
      renderTargets();
    } catch (_) {
      showToast("Gagal memuat data target.", "error");
    }
  }

  async function updateGoalStatus(goalId, status) {
    try {
      const res = await fetch(`/api/goals/${goalId}`, {
        method: "PATCH",
        headers: KFAuth.getHeaders(),
        body: JSON.stringify({ status }),
      });
      if (!res.ok) {
        showToast("Gagal memperbarui status target.", "error");
        return;
      }
      await fetchAllData();
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  }

  async function deleteGoal(goalId) {
    try {
      const res = await fetch(`/api/goals/${goalId}`, {
        method: "DELETE",
        headers: KFAuth.getHeaders(),
      });
      if (!res.ok) {
        showToast("Gagal menghapus target.", "error");
        return;
      }
      showToast("Target dihapus.", "info");
      await fetchAllData();
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  }

  async function deleteCourse(courseId) {
    try {
      const res = await fetch(`/api/courses/${courseId}`, {
        method: "DELETE",
        headers: KFAuth.getHeaders(),
      });
      if (!res.ok) {
        showToast("Gagal menghapus mata kuliah.", "error");
        return;
      }
      if (String(state.courseFilter) === String(courseId)) {
        state.courseFilter = "all";
      }
      showToast("Mata kuliah dihapus.", "info");
      await fetchAllData();
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  }

  // Modal Controls
  function switchModalTab(tab) {
    const isGoal = tab === "goal";
    formAddGoal.classList.toggle("hidden", !isGoal);
    formAddCourse.classList.toggle("hidden", isGoal);
    modalTabGoal.className = isGoal
      ? "rounded-full py-2 text-xs font-semibold bg-navy text-white transition"
      : "rounded-full py-2 text-xs font-medium text-slate-500 hover:text-navy transition";
    modalTabCourse.className = !isGoal
      ? "rounded-full py-2 text-xs font-semibold bg-navy text-white transition"
      : "rounded-full py-2 text-xs font-medium text-slate-500 hover:text-navy transition";
  }

  function openModal() {
    newModal.classList.remove("hidden");
    switchModalTab(state.courses.length > 0 ? "goal" : "course");
  }

  function closeModal() {
    newModal.classList.add("hidden");
    formAddGoal.reset();
    formAddCourse.reset();
  }

  btnOpenNew.addEventListener("click", openModal);
  btnCloseModal.addEventListener("click", closeModal);
  newModal.addEventListener("click", (e) => {
    if (e.target === newModal) closeModal();
  });
  modalTabGoal.addEventListener("click", () => switchModalTab("goal"));
  modalTabCourse.addEventListener("click", () => switchModalTab("course"));

  statusTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      state.statusFilter = tab.dataset.statusFilter;
      renderStatusTabs();
      renderTargets();
    });
  });

  formAddGoal.addEventListener("submit", async (e) => {
    e.preventDefault();
    const course_id = Number(goalCourseSelect.value);
    const title = goalTitleInput.value.trim();
    if (!course_id || !title) {
      showToast("Pilih mata kuliah dan isi judul target.", "error");
      return;
    }

    try {
      const res = await fetch("/api/goals", {
        method: "POST",
        headers: KFAuth.getHeaders(),
        body: JSON.stringify({ course_id, title }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Gagal menambah target.", "error");
        return;
      }
      showToast("Target belajar ditambahkan!", "success");
      closeModal();
      await fetchAllData();
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  });

  formAddCourse.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = courseNameInput.value.trim();
    if (!name) {
      showToast("Nama mata kuliah tidak boleh kosong.", "error");
      return;
    }

    try {
      const res = await fetch("/api/courses", {
        method: "POST",
        headers: KFAuth.getHeaders(),
        body: JSON.stringify({ name }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Gagal menambah mata kuliah.", "error");
        return;
      }
      showToast("Mata kuliah ditambahkan!", "success");
      await fetchAllData();
      // Langsung arahkan ke tab Target agar mudah menambahkan target pertamanya
      goalCourseSelect.value = String(data.id);
      courseNameInput.value = "";
      switchModalTab("goal");
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  });

  // Init
  renderStatusTabs();
  fetchAllData();
})();
