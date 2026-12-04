/**
 * KawanFokus Shared Frontend Utilities
 */
const KFAuth = {
  getUser() {
    const userId = localStorage.getItem("user_id");
    const username = localStorage.getItem("username");
    const email = localStorage.getItem("email");
    if (!userId) return null;
    return {
      user_id: Number(userId),
      username: username || "User",
      email: email || "",
    };
  },

  setUser({ user_id, username, email }) {
    localStorage.setItem("user_id", String(user_id));
    localStorage.setItem("username", username || "User");
    if (email) localStorage.setItem("email", email);
  },

  clearUser() {
    localStorage.removeItem("user_id");
    localStorage.removeItem("username");
    localStorage.removeItem("email");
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
