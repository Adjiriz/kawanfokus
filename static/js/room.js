/**
 * KawanFokus — Virtual Study Room Logic
 */
(function () {
  const user = KFAuth.requireAuth();
  if (!user) return;

  const CARD_THEMES = [
    "bg-skyring/65 border-skyring/80",
    "bg-pinkring/65 border-pinkring/80",
    "bg-cream border-cream",
  ];

  const searchInput = document.getElementById("room-search");
  const roomsContainer = document.getElementById("rooms-container");

  // Modal
  const roomModal = document.getElementById("room-modal");
  const btnOpenModal = document.getElementById("btn-open-room-modal");
  const btnCloseModal = document.getElementById("btn-close-room-modal");
  const tabCreate = document.getElementById("modal-tab-create");
  const tabCode = document.getElementById("modal-tab-code");
  const formCreate = document.getElementById("form-create-room");
  const formJoinCode = document.getElementById("form-join-code");

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text ?? "";
    return div.innerHTML;
  }

  function renderRooms(rooms) {
    if (!rooms || rooms.length === 0) {
      roomsContainer.innerHTML = `
        <div class="rounded-3xl border border-dashed border-slate-200 p-8 text-center">
          <p class="text-xs font-medium text-slate-400">Tidak ada study room yang cocok.</p>
        </div>
      `;
      return;
    }

    roomsContainer.innerHTML = rooms
      .map((room, idx) => {
        const theme = CARD_THEMES[idx % CARD_THEMES.length];
        const isFull = room.member_count >= room.max_members && !room.is_member;
        const memberBadges = (room.members || [])
          .slice(0, 4)
          .map(
            (m) => `
            <span
              class="inline-flex items-center gap-1 rounded-full bg-white/80 px-2.5 py-0.5 text-[10px] font-medium text-navy"
              title="${escapeHtml(m.current_activity)}"
            >
              <span class="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
              ${escapeHtml(m.username)}
            </span>
          `
          )
          .join("");

        return `
          <article class="rounded-3xl border p-4 shadow-sm ${theme} transition">
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="flex items-center gap-2 flex-wrap">
                  <h2 class="text-base font-bold text-navy truncate">${escapeHtml(room.name)}</h2>
                  <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-white/75 text-navy uppercase">
                    ${room.room_type === "private" ? "Private" : "Public"}
                  </span>
                </div>
                <p class="text-xs text-navy/80 mt-1">${escapeHtml(room.topic)}</p>
              </div>

              <div class="flex flex-col items-end gap-1.5 shrink-0">
                <span class="text-[11px] font-bold text-navy bg-white/70 px-2.5 py-0.5 rounded-full">
                  ${room.member_count}/${room.max_members}
                </span>
                ${
                  room.is_member
                    ? `<button type="button" data-leave-room="${room.id}" class="rounded-full bg-white text-coral hover:bg-red-50 text-[11px] font-semibold px-3 py-1 transition">Keluar</button>`
                    : `<button type="button" data-join-room="${room.id}" ${isFull ? "disabled" : ""} class="rounded-full bg-navy hover:bg-navy-dark disabled:opacity-40 text-white text-[11px] font-semibold px-3.5 py-1 transition">${isFull ? "Penuh" : "Join"}</button>`
                }
              </div>
            </div>

            ${
              room.access_code && room.is_member
                ? `<p class="text-[11px] font-medium text-navy/80 mt-2.5">Kode Akses: <span class="font-bold tracking-widest bg-white/80 px-2 py-0.5 rounded-lg">${escapeHtml(room.access_code)}</span></p>`
                : ""
            }

            <div class="flex items-center flex-wrap gap-1.5 mt-3 pt-2.5 border-t border-navy/10">
              ${
                memberBadges ||
                '<span class="text-[11px] text-navy/60">Belum ada anggota aktif. Jadilah yang pertama!</span>'
              }
            </div>
          </article>
        `;
      })
      .join("");

    roomsContainer.querySelectorAll("[data-join-room]").forEach((btn) => {
      btn.addEventListener("click", () => joinRoom({ room_id: Number(btn.dataset.joinRoom) }));
    });

    roomsContainer.querySelectorAll("[data-leave-room]").forEach((btn) => {
      btn.addEventListener("click", () => leaveRoom(Number(btn.dataset.leaveRoom)));
    });
  }

  async function loadRooms(query = "") {
    try {
      const url = query ? `/api/rooms?q=${encodeURIComponent(query)}` : "/api/rooms";
      const res = await fetch(url, { headers: KFAuth.getHeaders() });
      if (!res.ok) return;
      const data = await res.json();
      renderRooms(data.rooms || []);
    } catch (_) {
      showToast("Gagal memuat daftar study room.", "error");
    }
  }

  async function joinRoom(payload) {
    try {
      const res = await fetch("/api/rooms/join", {
        method: "POST",
        headers: KFAuth.getHeaders(),
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Gagal bergabung ke room.", "error");
        return;
      }
      showToast(data.message || "Berhasil bergabung!", "success");
      closeModal();
      loadRooms(searchInput.value.trim());
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  }

  async function leaveRoom(roomId) {
    try {
      const res = await fetch(`/api/rooms/${roomId}/leave`, {
        method: "POST",
        headers: KFAuth.getHeaders(),
      });
      if (res.ok) {
        showToast("Keluar dari study room.", "info");
        loadRooms(searchInput.value.trim());
      }
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  }

  // Modal helpers
  function switchTab(mode) {
    const isCreate = mode === "create";
    formCreate.classList.toggle("hidden", !isCreate);
    formJoinCode.classList.toggle("hidden", isCreate);
    tabCreate.className = isCreate
      ? "rounded-full py-2 text-xs font-semibold bg-navy text-white transition"
      : "rounded-full py-2 text-xs font-medium text-slate-500 hover:text-navy transition";
    tabCode.className = !isCreate
      ? "rounded-full py-2 text-xs font-semibold bg-navy text-white transition"
      : "rounded-full py-2 text-xs font-medium text-slate-500 hover:text-navy transition";
  }

  function openModal() {
    roomModal.classList.remove("hidden");
    switchTab("create");
  }

  function closeModal() {
    roomModal.classList.add("hidden");
    formCreate.reset();
    formJoinCode.reset();
  }

  btnOpenModal.addEventListener("click", openModal);
  btnCloseModal.addEventListener("click", closeModal);
  roomModal.addEventListener("click", (e) => {
    if (e.target === roomModal) closeModal();
  });
  tabCreate.addEventListener("click", () => switchTab("create"));
  tabCode.addEventListener("click", () => switchTab("code"));

  formCreate.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = document.getElementById("room-name").value.trim();
    const topic = document.getElementById("room-topic").value.trim();
    const room_type = document.getElementById("room-type").value;
    const max_members = Number(document.getElementById("room-max").value) || 10;

    try {
      const res = await fetch("/api/rooms", {
        method: "POST",
        headers: KFAuth.getHeaders(),
        body: JSON.stringify({ name, topic, room_type, max_members }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Gagal membuat room.", "error");
        return;
      }
      const codeMsg = data.access_code ? ` (Kode: ${data.access_code})` : "";
      showToast(`Room "${data.name}" dibuat!${codeMsg}`, "success");
      closeModal();
      loadRooms(searchInput.value.trim());
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  });

  formJoinCode.addEventListener("submit", async (e) => {
    e.preventDefault();
    const access_code = document.getElementById("room-code-input").value.trim().toUpperCase();
    if (!access_code) return;
    await joinRoom({ access_code });
  });

  let searchTimer;
  searchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadRooms(searchInput.value.trim()), 200);
  });

  loadRooms();
})();
