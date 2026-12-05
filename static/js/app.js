/**
 * KawanFokus Shared Frontend Utilities
 */
const KFAuth = {
  getUser() {
    const userId = localStorage.getItem("user_id");
    const username = localStorage.getItem("username");
    const email = localStorage.getItem("email");
    const avatar_url = localStorage.getItem("avatar_url") || "";
    const friend_code = localStorage.getItem("friend_code") || "";
    if (!userId) return null;
    return {
      user_id: Number(userId),
      username: username || "User",
      email: email || "",
      avatar_url,
      friend_code,
    };
  },

  setUser({ user_id, username, email, avatar_url, friend_code }) {
    localStorage.setItem("user_id", String(user_id));
    localStorage.setItem("username", username || "User");
    if (email !== undefined) localStorage.setItem("email", email || "");
    if (avatar_url !== undefined) localStorage.setItem("avatar_url", avatar_url || "");
    if (friend_code !== undefined) localStorage.setItem("friend_code", friend_code || "");
  },

  clearUser() {
    localStorage.removeItem("user_id");
    localStorage.removeItem("username");
    localStorage.removeItem("email");
    localStorage.removeItem("avatar_url");
    localStorage.removeItem("friend_code");
    localStorage.removeItem("kf_active_timer");
    if (window.KFCache) window.KFCache.clearAll();
    try {
      window.__kfOrigFetch
        ? window.__kfOrigFetch("/api/logout", { method: "POST", credentials: "same-origin" })
        : fetch("/api/logout", { method: "POST", credentials: "same-origin" });
    } catch (_) {}
  },

  requireAuth() {
    const user = this.getUser();
    if (!user) {
      window.location.href = "/login";
      return null;
    }
    return user;
  },

  getHeaders(extra = {}) {
    const user = this.getUser();
    const headers = {
      "Content-Type": "application/json",
      ...extra,
    };
    if (user && user.user_id) {
      headers["X-User-Id"] = String(user.user_id);
    }
    return headers;
  },
};

/**
 * Persistent Focus Timer Store (berbasis timestamp agar tetap akurat saat pindah tab/halaman)
 */
const KFTimerStore = {
  KEY: "kf_active_timer",

  get() {
    const user = KFAuth.getUser();
    if (!user) return null;
    try {
      const raw = localStorage.getItem(this.KEY);
      if (!raw) return null;
      const data = JSON.parse(raw);
      if (!data || Number(data.userId) !== Number(user.user_id)) return null;
      return data;
    } catch (_) {
      return null;
    }
  },

  save(data) {
    localStorage.setItem(this.KEY, JSON.stringify(data));
  },

  clear() {
    localStorage.removeItem(this.KEY);
  },

  getRemainingSeconds(data) {
    if (!data) return 0;
    if (data.isPaused) {
      return Math.max(0, Math.ceil((data.pausedRemainingMs || 0) / 1000));
    }
    return Math.max(0, Math.ceil((data.targetEndMs - Date.now()) / 1000));
  },

  getElapsedSeconds(data) {
    if (!data) return 0;
    const baseMs = data.elapsedBeforePauseMs || 0;
    if (data.isPaused) {
      return Math.max(0, Math.floor(baseMs / 1000));
    }
    return Math.max(0, Math.floor((baseMs + (Date.now() - data.startedAtMs)) / 1000));
  },

  formatMMSS(seconds) {
    const safe = Math.max(0, seconds);
    const mins = Math.floor(safe / 60);
    const secs = safe % 60;
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  },

  formatHHMMSS(seconds) {
    const safe = Math.max(0, seconds);
    const hrs = Math.floor(safe / 3600);
    const mins = Math.floor((safe % 3600) / 60);
    const secs = safe % 60;
    return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  },

  async completeInBackground(data) {
    if (!data || !data.sessionId) {
      this.clear();
      return;
    }
    this.clear();
    try {
      await fetch(`/api/sessions/${data.sessionId}`, {
        method: "PATCH",
        headers: KFAuth.getHeaders(),
        body: JSON.stringify({ status: "completed" }),
      });
    } catch (_) {
      // Abaikan jika gagal sinkron sementara
    }
    showToast("Sesi fokus selesai! Progres tercatat.", "success");
  },
};

function getTimeGreeting() {
  const hour = new Date().getHours();
  if (hour < 12) return "Good Morning";
  if (hour < 17) return "Good Afternoon";
  return "Good Evening";
}

function getFormattedToday() {
  return new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

/**
 * Validasi ukuran maks 5 MB lalu auto-crop persegi & kompres ke 256x256 JPEG (~20-40 KB)
 */
function compressAvatarFile(file, maxSize = 256, quality = 0.82) {
  return new Promise((resolve, reject) => {
    if (!file || !file.type.startsWith("image/")) {
      reject(new Error("Pilih file gambar (JPG, PNG, atau WebP)."));
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      reject(new Error("Ukuran file maksimal 5 MB."));
      return;
    }

    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Gagal membaca file gambar."));
    reader.onload = (ev) => {
      const img = new Image();
      img.onerror = () => reject(new Error("File gambar tidak valid."));
      img.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = maxSize;
        canvas.height = maxSize;
        const ctx = canvas.getContext("2d");

        // Center crop ke rasio 1:1
        const side = Math.min(img.width, img.height);
        const sx = (img.width - side) / 2;
        const sy = (img.height - side) / 2;
        ctx.drawImage(img, sx, sy, side, side, 0, 0, maxSize, maxSize);

        const compressedDataUrl = canvas.toDataURL("image/jpeg", quality);
        resolve(compressedDataUrl);
      };
      img.src = ev.target.result;
    };
    reader.readAsDataURL(file);
  });
}

function showToast(message, type = "info") {
  let toast = document.getElementById("kf-toast");
  if (!toast) {
    toast = document.createElement("div");
    toast.id = "kf-toast";
    toast.className =
      "fixed top-5 left-1/2 -translate-x-1/2 z-50 max-w-xs w-[90%] px-4 py-3 rounded-2xl text-xs font-medium shadow-lg transition-all duration-300 opacity-0 pointer-events-none text-center";
    document.body.appendChild(toast);
  }

  const styles = {
    success: "bg-[#1F3859] text-white",
    error: "bg-[#E85063] text-white",
    info: "bg-slate-800 text-white",
  };

  toast.className = `fixed top-5 left-1/2 -translate-x-1/2 z-50 max-w-xs w-[90%] px-4 py-3 rounded-2xl text-xs font-medium shadow-lg transition-all duration-300 text-center ${
    styles[type] || styles.info
  }`;
  toast.textContent = message;
  toast.style.opacity = "1";

  clearTimeout(window.__kfToastTimer);
  window.__kfToastTimer = setTimeout(() => {
    toast.style.opacity = "0";
  }, 2800);
}

/**
 * Floating Mini Timer Pill di halaman selain /timer
 * agar pengguna tahu Pomodoro tetap berjalan saat pindah menu.
 */
(function initGlobalTimerWatcher() {
  if (window.location.pathname === "/timer") return;

  let completing = false;
  let pillEl = null;

  function ensurePill() {
    if (pillEl) return pillEl;
    pillEl = document.createElement("a");
    pillEl.id = "kf-floating-timer";
    pillEl.href = "/timer";
    pillEl.className =
      "fixed bottom-20 left-1/2 -translate-x-1/2 z-40 inline-flex items-center gap-2 rounded-full bg-navy text-white px-4 py-2 text-xs font-semibold shadow-lg hover:bg-navy-dark transition-all";
    document.body.appendChild(pillEl);
    return pillEl;
  }

  function removePill() {
    if (pillEl) {
      pillEl.remove();
      pillEl = null;
    }
  }

  async function syncWatcher() {
    const active = KFTimerStore.get();
    if (!active) {
      removePill();
      return;
    }

    let timeText = "";
    if (active.mode === "stopwatch") {
      const elapsed = KFTimerStore.getElapsedSeconds(active);
      timeText = KFTimerStore.formatHHMMSS(elapsed);
    } else {
      const rem = KFTimerStore.getRemainingSeconds(active);
      if (rem <= 0 && !active.isPaused && !completing) {
        completing = true;
        removePill();
        await KFTimerStore.completeInBackground(active);
        completing = false;
        return;
      }
      timeText = KFTimerStore.formatMMSS(rem);
    }

    const dotClass = active.isPaused ? "bg-skyring" : "bg-coral animate-pulse";
    const stateLabel = active.isPaused ? "Dijeda" : active.label || "Fokus";

    const pill = ensurePill();
    pill.innerHTML = `
      <span class="w-2 h-2 rounded-full ${dotClass}"></span>
      <span class="tabular-nums">${timeText}</span>
      <span class="text-white/75 font-normal">&middot; ${stateLabel}</span>
    `;

    // Sinkronkan kartu Status Sesi Aktif di Home jika ada
    const homeStatus = document.getElementById("active-session-text");
    if (homeStatus) {
      homeStatus.textContent = `${stateLabel} berjalan · ${timeText}`;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    syncWatcher();
    setInterval(syncWatcher, 1000);
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) syncWatcher();
  });
})();

/**
 * Client-Side API Cache (sessionStorage TTL 45 detik) & Global Session Guard
 * Mengurangi beban server secara drastis saat pengguna berpindah-pindah tab.
 */
const KFCache = {
  PREFIX: "kf_api_cache:",
  DEFAULT_TTL_MS: 45_000,

  _key(url) {
    const uid = localStorage.getItem("user_id") || "anon";
    return `${this.PREFIX}${uid}:${url}`;
  },

  get(url) {
    try {
      const raw = sessionStorage.getItem(this._key(url));
      if (!raw) return null;
      const entry = JSON.parse(raw);
      if (!entry || Date.now() > entry.expiresAt) {
        sessionStorage.removeItem(this._key(url));
        return null;
      }
      return entry.data;
    } catch (_) {
      return null;
    }
  },

  set(url, data, ttlMs = this.DEFAULT_TTL_MS) {
    try {
      sessionStorage.setItem(
        this._key(url),
        JSON.stringify({ data, expiresAt: Date.now() + ttlMs })
      );
    } catch (_) {
      // Abaikan jika kuota sessionStorage penuh
    }
  },

  clearAll() {
    try {
      const toRemove = [];
      for (let i = 0; i < sessionStorage.length; i++) {
        const k = sessionStorage.key(i);
        if (k && k.startsWith(this.PREFIX)) toRemove.push(k);
      }
      toRemove.forEach((k) => sessionStorage.removeItem(k));
    } catch (_) {}
  },
};
window.KFCache = KFCache;

(function installApiFetchInterceptor() {
  if (window.__kfFetchInstalled || typeof window.fetch !== "function") return;
  window.__kfFetchInstalled = true;
  const origFetch = window.fetch.bind(window);
  window.__kfOrigFetch = origFetch;

  const CACHEABLE_PREFIXES = [
    "/api/home-bundle",
    "/api/profile",
    "/api/courses",
    "/api/goals",
    "/api/progress",
    "/api/challenges",
    "/api/timer/settings",
    "/api/ai-summary",
  ];

  function isCacheableGet(url, method) {
    if (method !== "GET") return false;
    if (url.includes("?q=")) return false;
    return CACHEABLE_PREFIXES.some((p) => url === p || url.startsWith(p + "?"));
  }

  window.fetch = async function (input, init = {}) {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    if (!url.startsWith("/api/")) {
      return origFetch(input, init);
    }

    const method = ((init && init.method) || "GET").toUpperCase();
    const opts = { credentials: "same-origin", ...init };

    if (isCacheableGet(url, method)) {
      const cached = KFCache.get(url);
      if (cached !== null) {
        return new Response(JSON.stringify(cached), {
          status: 200,
          headers: { "Content-Type": "application/json", "X-KF-Cache": "HIT" },
        });
      }
    }

    const res = await origFetch(input, opts);

    // Jika sesi cookie berakhir / belum ada, arahkan ulang ke halaman login
    if (res.status === 401 && url !== "/api/login" && window.location.pathname !== "/login") {
      localStorage.removeItem("user_id");
      KFCache.clearAll();
      window.location.href = "/login";
      return res;
    }

    if (method !== "GET" && res.ok) {
      KFCache.clearAll();
    } else if (isCacheableGet(url, method) && res.ok) {
      try {
        const cloned = res.clone();
        const jsonData = await cloned.json();
        KFCache.set(url, jsonData);
      } catch (_) {}
    }

    return res;
  };
})();
