/**
 * KawanFokus — Weekly Challenges Logic
 */
(function () {
  const user = KFAuth.requireAuth();
  if (!user) return;

  const container = document.getElementById("challenges-container");

  function renderChallenges(challenges) {
    if (!challenges || challenges.length === 0) {
      container.innerHTML = `
        <div class="rounded-3xl border border-dashed border-slate-200 p-8 text-center">
          <p class="text-xs text-slate-400">Belum ada challenge minggu ini.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = challenges
      .map((ch, idx) => {
        const barFill = idx % 2 === 0 ? "bg-pinkring" : "bg-skyring";
        const accentChip = idx % 2 === 0 ? "bg-coral/15 text-coral" : "bg-skyring/45 text-navy";
        const unit =
          ch.metric === "minutes" ? "menit" : ch.metric === "sessions" ? "sesi" : "target";

        let actionHtml;
        if (ch.completed) {
          actionHtml = `<span class="px-3 py-1 rounded-full text-[11px] font-semibold bg-navy text-white">Selesai!</span>`;
        } else if (ch.joined) {
          actionHtml = `<span class="px-3 py-1 rounded-full text-[11px] font-semibold bg-white text-navy border border-navy/15">Sedang Diikuti</span>`;
        } else {
          actionHtml = `<button type="button" data-join-challenge="${ch.id}" class="rounded-full bg-navy hover:bg-navy-dark text-white text-[11px] font-semibold px-3.5 py-1.5 transition">Ikuti</button>`;
        }

        return `
          <article class="rounded-3xl bg-cream/75 border border-cream p-4 shadow-sm">
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <span class="inline-block px-2.5 py-0.5 rounded-full text-[10px] font-bold ${accentChip} mb-1.5">
                  ${ch.reward_label}
                </span>
                <h3 class="text-sm font-bold text-navy">${ch.title}</h3>
                <p class="text-xs text-slate-500 mt-0.5">${ch.description}</p>
              </div>
              <div class="shrink-0">${actionHtml}</div>
            </div>

            <div class="mt-3.5">
              <div class="flex items-center justify-between text-[11px] font-semibold text-navy mb-1.5">
                <span>${ch.current}/${ch.target_value} ${unit}</span>
                <span>${ch.percent}%</span>
              </div>
              <div class="w-full h-2.5 rounded-full bg-white overflow-hidden">
                <div
                  class="h-full rounded-full ${barFill} transition-all duration-300"
                  style="width: ${ch.percent}%;"
                ></div>
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    container.querySelectorAll("[data-join-challenge]").forEach((btn) => {
      btn.addEventListener("click", () => joinChallenge(Number(btn.dataset.joinChallenge)));
    });
  }

  async function loadChallenges() {
    try {
      const res = await fetch("/api/challenges", { headers: KFAuth.getHeaders() });
      if (!res.ok) return;
      const data = await res.json();
      renderChallenges(data.challenges || []);
    } catch (_) {
      showToast("Gagal memuat weekly challenges.", "error");
    }
  }

  async function joinChallenge(challengeId) {
    try {
      const res = await fetch(`/api/challenges/${challengeId}/join`, {
        method: "POST",
        headers: KFAuth.getHeaders(),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Gagal mengikuti challenge.", "error");
        return;
      }
      showToast(data.message || "Challenge diikuti!", "success");
      loadChallenges();
    } catch (_) {
      showToast("Koneksi bermasalah.", "error");
    }
  }

  loadChallenges();
})();
