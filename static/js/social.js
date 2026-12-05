/**
 * KawanFokus — Social & Friends Page Logic
 */
(function () {
  const user = KFAuth.requireAuth();
  if (!user) return;

  const RING_COLORS = ["border-skyring", "border-pinkring", "border-coral"];

  const searchInput = document.getElementById("social-search");
  const myFriendCodeEl = document.getElementById("my-friend-code");
  const mySocialUsernameEl = document.getElementById("my-social-username");
  const btnCopyCode = document.getElementById("btn-copy-code");
  const focusingCount = document.getElementById("focusing-count");
  const focusingList = document.getElementById("focusing-list");
  const requestsSection = document.getElementById("requests-section");
  const requestsCount = document.getElementById("requests-count");
  const requestsList = document.getElementById("requests-list");
  const otherFriendsList = document.getElementById("other-friends-list");
  const discoverSection = document.getElementById("discover-section");
  const discoverList = document.getElementById("discover-list");
  let currentMyCode = user.friend_code || "";

  function formatMinutesShort(mins) {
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

  function avatarInitial(name) {
    return (name || "U").trim().charAt(0).toUpperCase();
  }

  function renderAvatarInner(person) {
    if (person && person.avatar_url) {
      return `<img src="${escapeHtml(person.avatar_url)}" alt="${escapeHtml(person.username)}" class="w-full h-full rounded-full object-cover" />`;
    }
    return `<div class="w-full h-full rounded-full bg-cream flex items-center justify-center text-xs font-bold text-navy">${avatarInitial(person && person.username)}</div>`;
  }

  function renderCodeBadge(code) {
    if (!code) return "";
    return `<span class="ml-1.5 inline-block px-1.5 py-0.5 rounded-md bg-slate-100 text-[10px] font-bold tracking-wider text-slate-500">#${escapeHtml(code)}</span>`;
  }

  function renderSocial(data) {
    if (data.my_profile) {
      currentMyCode = data.my_profile.friend_code || "";
      myFriendCodeEl.textContent = currentMyCode ? `#${currentMyCode}` : "#----";
      mySocialUsernameEl.textContent = `@${data.my_profile.username}`;
      KFAuth.setUser({
        ...user,
        username: data.my_profile.username,
        avatar_url: data.my_profile.avatar_url,
        friend_code: currentMyCode,
      });
    }

    const focusing = data.focusing_friends || [];
    const requests = data.incoming_requests || [];
    const others = data.other_friends || [];
    const discover = data.discover || [];

    // Sedang Fokus (ala YPT)
    focusingCount.textContent = `${focusing.length} fokus`;
    focusingList.innerHTML =
      focusing.length === 0
        ? `<p class="text-xs text-slate-400 py-1">Belum ada teman yang sedang fokus saat ini.</p>`
        : focusing
            .map(
              (f, idx) => `
              <div class="flex items-center justify-between gap-3 rounded-2xl border border-coral/35 bg-coral/5 p-3 shadow-sm">
                <div class="flex items-center gap-3 min-w-0">
                  <div class="relative shrink-0">
                    <div class="w-11 h-11 rounded-full border-2 border-coral p-0.5 overflow-hidden">
                      ${renderAvatarInner(f)}
                    </div>
                    <span class="w-3 h-3 rounded-full bg-coral animate-pulse border-2 border-white absolute -bottom-0.5 -right-0.5"></span>
                  </div>
                  <div class="min-w-0">
                    <p class="text-xs font-bold text-navy truncate">${escapeHtml(f.username)}${renderCodeBadge(f.friend_code)}</p>
                    <p class="text-[11px] text-coral font-semibold truncate">Sedang fokus</p>
                  </div>
                </div>
                <span class="shrink-0 rounded-full bg-white border border-coral/25 text-navy text-[11px] font-bold px-3 py-1 tabular-nums">
                  ${formatMinutesShort(f.today_minutes)}
                </span>
              </div>
            `
            )
            .join("");

    // Friend Requests
    requestsCount.textContent = String(requests.length);
    requestsSection.classList.toggle("hidden", requests.length === 0);
    requestsList.innerHTML = requests
      .map(
        (req) => `
        <div class="flex items-center justify-between gap-3 rounded-2xl border border-cream bg-cream/55 p-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="w-10 h-10 rounded-full border-2 border-coral p-0.5 shrink-0 overflow-hidden">
              ${renderAvatarInner(req)}
            </div>
            <div class="min-w-0">
              <p class="text-xs font-bold text-navy truncate">${escapeHtml(req.username)}${renderCodeBadge(req.friend_code)}</p>
              <p class="text-[11px] text-slate-500">Ingin berteman denganmu</p>
            </div>
          </div>
          <div class="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              data-respond-id="${req.friendship_id}"
              data-respond-action="accept"
              class="rounded-full bg-navy hover:bg-navy-dark text-white text-[11px] font-semibold px-3 py-1.5 transition"
            >
              Accept
            </button>
            <button
              type="button"
              data-respond-id="${req.friendship_id}"
              data-respond-action="reject"
              class="rounded-full bg-white hover:bg-slate-100 text-slate-500 text-[11px] font-medium px-2.5 py-1.5 transition"
            >
              Reject
            </button>
          </div>
        </div>
      `
      )
      .join("");

    // Teman Lainnya (tidak sedang fokus)
    otherFriendsList.innerHTML =
      others.length === 0
        ? `<p class="text-xs text-slate-400 py-1">Belum ada teman lainnya.</p>`
        : others
            .map(
              (f, idx) => `
              <div class="flex items-center justify-between gap-3 rounded-2xl border border-slate-100 bg-slate-50/70 p-3">
                <div class="flex items-center gap-3 min-w-0">
                  <div class="w-10 h-10 rounded-full border-2 ${RING_COLORS[idx % RING_COLORS.length]} p-0.5 shrink-0 opacity-85 overflow-hidden">
                    ${renderAvatarInner(f)}
                  </div>
                  <div class="min-w-0">
                    <p class="text-xs font-semibold text-navy truncate">${escapeHtml(f.username)}${renderCodeBadge(f.friend_code)}</p>
                    <p class="text-[11px] text-slate-400">${escapeHtml(f.status_text)}</p>
                  </div>
                </div>
                <span class="shrink-0 rounded-full bg-white border border-slate-200 px-2.5 py-0.5 text-[11px] font-semibold text-slate-500 tabular-nums">
                  ${formatMinutesShort(f.today_minutes)}
                </span>
              </div>
            `
            )
            .join("");

    // Discover
    discoverSection.classList.toggle("hidden", discover.length === 0);
    discoverList.innerHTML = discover
      .map(
        (u) => `
        <div class="flex items-center justify-between gap-3 rounded-2xl border border-slate-100 bg-white p-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="w-10 h-10 rounded-full border-2 border-skyring/60 p-0.5 shrink-0 overflow-hidden">
              ${renderAvatarInner(u)}
            </div>
            <div class="min-w-0">
              <p class="text-xs font-semibold text-navy truncate">${escapeHtml(u.username)}${renderCodeBadge(u.friend_code)}</p>
              <p class="text-[11px] text-slate-400">Streak ${u.current_streak || 0} hari</p>
            </div>
          </div>
          <button
            type="button"
            data-add-friend="${u.id}"
            class="shrink-0 rounded-full bg-navy hover:bg-navy-dark text-white text-[11px] font-semibold px-3.5 py-1.5 transition"
          >
            + Add
          </button>
        </div>
      `
      )
      .join("");

    // Bind actions
    requestsList.querySelectorAll("[data-respond-id]").forEach((btn) => {
      btn.addEventListener("click", () =>
        respondRequest(Number(btn.dataset.respondId), btn.dataset.respondAction)
      );
    });

    discoverList.querySelectorAll("[data-add-friend]").forEach((btn) => {
      btn.addEventListener("click", () => sendFriendRequest(Number(btn.dataset.addFriend)));
    });
  }

  async function loadSocial(query = "") {
    try {
      const url = query ? `/api/social?q=${encodeURIComponent(query)}` : "/api/social";
      const res = await fetch(url, { headers: KFAuth.getHeaders() });
      if (!res.ok) return;
      const data = await res.json();
      renderSocial(data);
    } catch (_) {
      showToast("Gagal memuat halaman Social.", "error");
    }
  }

  async function respondRequest(friendshipId, action) {
    try {
      const res = await fetch(`/api/friends/${friendshipId}`, {
        method: "PATCH",
        headers: KFAuth.getHeaders(),
        body: JSON.stringify({ action }),
      });
      if (res.ok) {
        showToast(
          action === "accept" ? "Permintaan pertemanan diterima!" : "Permintaan ditolak.",
          action === "accept" ? "success" : "info"
        );
        loadSocial(searchInput.value.trim());
      }
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  }

  async function sendFriendRequest(targetUserId) {
    try {
      const res = await fetch("/api/friends/request", {
        method: "POST",
        headers: KFAuth.getHeaders(),
        body: JSON.stringify({ target_user_id: targetUserId }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Gagal mengirim permintaan.", "error");
        return;
      }
      showToast(data.message || "Permintaan dikirim!", "success");
      loadSocial(searchInput.value.trim());
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  }

  btnCopyCode.addEventListener("click", async () => {
    if (!currentMyCode) return;
    try {
      await navigator.clipboard.writeText(currentMyCode);
      showToast(`Kode unik ${currentMyCode} disalin!`, "success");
    } catch (_) {
      showToast(`Kode unik kamu: ${currentMyCode}`, "info");
    }
  });

  let searchTimer;
  searchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadSocial(searchInput.value.trim()), 200);
  });

  loadSocial();
})();
