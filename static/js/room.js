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

  // Room Detail Modal
  const detailModal = document.getElementById("room-detail-modal");
  const btnCloseDetail = document.getElementById("btn-close-detail-modal");
  const detailRoomName = document.getElementById("detail-room-name");
  const detailRoomType = document.getElementById("detail-room-type");
  const detailRoomTopic = document.getElementById("detail-room-topic");
  const detailRoomTotal = document.getElementById("detail-room-total");
  const detailMembersCount = document.getElementById("detail-room-members-count");
  const detailCodeWrap = document.getElementById("detail-room-code-wrap");
  const detailCode = document.getElementById("detail-room-code");
  const detailMembersList = document.getElementById("detail-members-list");
  const detailActionBtn = document.getElementById("detail-action-btn");
  let currentDetailRoomId = null;

  function formatMinutes(mins) {
    const m = Number(mins) || 0;
    if (m < 60) return `${m}m`;
    const hrs = Math.floor(m / 60);
    const rem = m % 60;
    return rem > 0 ? `${hrs}j ${rem}m` : `${hrs}j`;
  }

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
        const memberBadges = room.is_member
          ? (room.members || [])
              .slice(0, 4)
              .map(
                (m) => `
                <span
                  class="inline-flex items-center gap-1 rounded-full bg-white/80 px-2.5 py-0.5 text-[10px] font-medium text-navy"
                  title="${escapeHtml(m.current_activity)}"
                >
                  <span class="w-1.5 h-1.5 rounded-full ${m.is_focusing_now ? "bg-coral animate-pulse" : "bg-slate-300"}"></span>
                  ${escapeHtml(m.username)}
                </span>
              `
              )
              .join("")
          : "";

        const focusingText =
          room.focusing_count > 0
            ? `<span class="inline-flex items-center gap-1 text-[10px] font-semibold text-coral bg-white/85 px-2 py-0.5 rounded-full"><span class="w-1.5 h-1.5 rounded-full bg-coral animate-pulse"></span>${room.focusing_count} sedang fokus</span>`
            : "";

        return `
          <article
            data-open-room="${room.id}"
            class="room-card cursor-pointer rounded-3xl border p-4 shadow-sm ${theme} transition hover:shadow-md active:scale-[0.99]"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="flex items-center gap-2 flex-wrap">
                  <h2 class="text-base font-bold text-navy truncate">${escapeHtml(room.name)}</h2>
                  <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-white/75 text-navy uppercase">
                    ${room.room_type === "private" ? "Private" : "Public"}
                  </span>
                  ${focusingText}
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

            <div class="flex items-center justify-between gap-2 mt-3 pt-2.5 border-t border-navy/10">
              <div class="flex items-center flex-wrap gap-1.5">
                ${
                  room.is_member
                    ? memberBadges || '<span class="text-[11px] text-navy/60">Belum ada anggota lain.</span>'
                    : '<span class="text-[11px] text-navy/70">Join untuk melihat siapa yang sedang belajar</span>'
                }
              </div>
              <span class="shrink-0 text-[10px] font-semibold text-navy/70">${room.is_member ? "Lihat fokus ›" : "Pratinjau ›"}</span>
            </div>
          </article>
        `;
      })
      .join("");

    roomsContainer.querySelectorAll("[data-open-room]").forEach((card) => {
      card.addEventListener("click", (e) => {
        if (e.target.closest("button")) return;
        openRoomDetail(Number(card.dataset.openRoom));
      });
    });

    roomsContainer.querySelectorAll("[data-join-room]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        joinRoom({ room_id: Number(btn.dataset.joinRoom) });
      });
    });

    roomsContainer.querySelectorAll("[data-leave-room]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        leaveRoom(Number(btn.dataset.leaveRoom));
      });
    });
  }

  async function openRoomDetail(roomId) {
    currentDetailRoomId = roomId;
    detailModal.classList.remove("hidden");
    detailMembersList.innerHTML =
      '<p class="text-xs text-slate-400 text-center py-4">Memuat data fokus anggota...</p>';

    try {
      const res = await fetch(`/api/rooms/${roomId}`, { headers: KFAuth.getHeaders() });
      const room = await res.json();
      if (!res.ok) {
        showToast(room.error || "Gagal memuat detail room.", "error");
        closeDetailModal();
        return;
      }

      detailRoomName.textContent = room.name;
      detailRoomType.textContent = room.room_type === "private" ? "Private" : "Public";
      detailRoomTopic.textContent = room.topic;
      detailRoomTotal.textContent = room.locked ? "—" : formatMinutes(room.total_room_minutes_today);
      detailMembersCount.textContent = `${room.member_count}/${room.max_members}`;

      if (room.access_code && room.is_member) {
        detailCodeWrap.classList.remove("hidden");
        detailCode.textContent = room.access_code;
      } else {
        detailCodeWrap.classList.add("hidden");
      }

      if (room.locked) {
        detailMembersList.innerHTML = `
          <div class="rounded-2xl border border-dashed border-slate-200 bg-slate-50/70 p-5 text-center space-y-1.5">
            <p class="text-xs font-bold text-navy">Daftar Belajar Anggota Terkunci</p>
            <p class="text-[11px] text-slate-500">
              Gabung ke room <strong>${escapeHtml(room.name)}</strong> dulu untuk melihat siapa yang sedang fokus dan total durasi belajar hari ini.
            </p>
            ${
              room.focusing_count > 0
                ? `<p class="text-[11px] font-semibold text-coral pt-1">${room.focusing_count} anggota sedang fokus sekarang</p>`
                : ""
            }
          </div>
        `;
      } else {
        const members = room.members || [];
        if (members.length === 0) {
          detailMembersList.innerHTML =
            '<p class="text-xs text-slate-400 text-center py-4">Belum ada anggota di room ini.</p>';
        } else {
          detailMembersList.innerHTML = members
            .map((m) => {
              const initial = (m.username || "U").charAt(0).toUpperCase();
              const isMe = Number(m.id) === Number(user.user_id);
              const avatarInner = m.avatar_url
                ? `<img src="${escapeHtml(m.avatar_url)}" alt="${escapeHtml(m.username)}" class="w-full h-full rounded-full object-cover" />`
                : `<span>${escapeHtml(initial)}</span>`;
              return `
                <div class="flex items-center justify-between gap-3 rounded-2xl border ${
                  m.is_focusing_now ? "border-coral/40 bg-coral/5" : "border-slate-100 bg-slate-50/70"
                } px-3.5 py-2.5">
                  <div class="flex items-center gap-2.5 min-w-0">
                    <div class="relative shrink-0 w-9 h-9 rounded-full bg-cream border-2 ${
                      m.is_focusing_now ? "border-coral" : "border-skyring"
                    } flex items-center justify-center text-xs font-bold text-navy overflow-hidden">
                      ${avatarInner}
                      ${
                        m.is_focusing_now
                          ? '<span class="w-2.5 h-2.5 rounded-full bg-coral animate-pulse border-2 border-white absolute -bottom-0.5 -right-0.5"></span>'
                          : ""
                      }
                    </div>
                    <div class="min-w-0">
                      <p class="text-xs font-bold text-navy truncate">
                        ${escapeHtml(m.username)}${isMe ? ' <span class="text-[10px] font-medium text-coral">(Kamu)</span>' : ""}
                      </p>
                      <p class="text-[11px] ${
                        m.is_focusing_now ? "text-coral font-semibold" : "text-slate-400"
                      } truncate">
                        ${m.is_focusing_now ? "Sedang fokus sekarang" : `${m.today_sessions} sesi hari ini`}
                      </p>
                    </div>
                  </div>
                  <span class="shrink-0 rounded-full bg-white border border-slate-200 px-2.5 py-1 text-xs font-bold text-navy tabular-nums">
                    ${formatMinutes(m.today_minutes)}
                  </span>
                </div>
              `;
            })
            .join("");
        }
      }

      if (room.is_member) {
        detailActionBtn.textContent = "Keluar Room";
        detailActionBtn.className =
          "flex-1 rounded-full bg-slate-100 hover:bg-red-50 text-coral text-xs font-semibold py-2.5 transition";
        detailActionBtn.onclick = async () => {
          await leaveRoom(room.id);
          openRoomDetail(room.id);
        };
      } else {
        const isFull = room.member_count >= room.max_members;
        detailActionBtn.textContent = isFull ? "Room Penuh" : "Join Room";
        detailActionBtn.disabled = isFull;
        detailActionBtn.className =
          "flex-1 rounded-full bg-navy hover:bg-navy-dark disabled:opacity-40 text-white text-xs font-semibold py-2.5 transition";
        detailActionBtn.onclick = async () => {
          await joinRoom({ room_id: room.id });
          openRoomDetail(room.id);
        };
      }
    } catch (_) {
      showToast("Gagal terhubung ke server.", "error");
      closeDetailModal();
    }
  }

  function closeDetailModal() {
    detailModal.classList.add("hidden");
    currentDetailRoomId = null;
  }

  btnCloseDetail.addEventListener("click", closeDetailModal);
  detailModal.addEventListener("click", (e) => {
    if (e.target === detailModal) closeDetailModal();
  });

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
