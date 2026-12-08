/* Tez Slayd: authenticated Mini App profile and real order flow. */
(function () {
  "use strict";
  const tg = window.Telegram && window.Telegram.WebApp;
  const adminHeader = document.getElementById("adminHeaderBtn");
  const adminNav = document.getElementById("adminNavBtn");
  const generateButton = document.getElementById("startGenerateBtn");
  let initData = "";
  let pendingOrderRequest = null;

  function makeIdempotencyKey() {
    const bytes = new Uint8Array(16);
    if (window.crypto && typeof window.crypto.getRandomValues === "function") {
      window.crypto.getRandomValues(bytes);
      return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");
    }
    return "tez-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
  }

  function toast(message) {
    const container = document.getElementById("toastContainer");
    if (!container) { window.alert(message); return; }
    const normalizedMessage = String(message || "").trim();
    const visibleDuplicate = Array.from(container.querySelectorAll(".toast"))
      .some((item) => item.textContent.trim() === normalizedMessage);
    if (visibleDuplicate) return;
    const item = document.createElement("div");
    item.className = "toast";
    item.textContent = message;
    container.appendChild(item);
    window.setTimeout(() => item.remove(), 4000);
  }

  function setAdminVisible(visible) {
    [adminHeader, adminNav].forEach((el) => {
      if (!el) return;
      el.classList.toggle("hidden", !visible);
      el.style.display = visible ? "" : "none";
    });
  }

  function setBalance(amount) {
    const formatted = Number(amount || 0).toLocaleString("ru-RU") + " so‘m";
    ["headerBalanceAmount", "mainBalanceDisplay"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.textContent = formatted;
    });
  }

  async function api(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        "X-Telegram-Init-Data": initData,
        ...(options.headers || {})
      },
      credentials: "same-origin"
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.ok) {
      const error = new Error(data.error || "Server bilan bog‘lanishda xatolik.");
      error.status = response.status;
      error.data = data;
      throw error;
    }
    return data;
  }

  async function loadProfile() {
    if (!tg || !tg.initData) {
      setAdminVisible(false);
      if (generateButton) generateButton.disabled = true;
      toast("Mini App'ni @TezSlayd_roBot botining ichidan oching.");
      return;
    }
    initData = tg.initData;
    try {
      if (!window.__tezSlaydProfilePromise) {
        window.__tezSlaydProfilePromise = api("/api/miniapp/me");
      }
      const data = await window.__tezSlaydProfilePromise;
      setBalance(data.user.balance_uzs);
      setAdminVisible(Boolean(data.is_admin && data.admin_enabled));
      if (data.user.is_blocked && generateButton) generateButton.disabled = true;
    } catch (error) {
      setAdminVisible(false);
      if (generateButton) generateButton.disabled = true;
      toast(error.message || "Foydalanuvchi ma'lumotini yuklab bo'lmadi.");
    }
  }

  function showGenerationView() {
    document.querySelectorAll(".wizard-panel").forEach((panel) => panel.classList.remove("active"));
    const panel = document.getElementById("wizard-step-3");
    if (panel) panel.classList.add("active");
    document.querySelectorAll(".step-item").forEach((item) => {
      const step = Number(item.dataset.step);
      item.classList.toggle("active", step === 3);
      item.classList.toggle("done", step < 3);
    });
    const ring = document.getElementById("progressRingCircle");
    if (ring) ring.style.strokeDashoffset = String(389.56 - 389.56 * 0.18);
    const percent = document.getElementById("genPercentValue");
    if (percent) percent.textContent = "18%";
    const title = document.getElementById("genStatusTitle");
    const sub = document.getElementById("genStatusSub");
    if (title) title.textContent = "Buyurtma qabul qilindi";
    if (sub) sub.textContent = "Taqdimot tayyorlanmoqda. Tayyor PPTX Telegram chatga yuboriladi.";
    const newButton = document.getElementById("newPresentationBtn");
    if (newButton) newButton.classList.add("hidden");
  }

  function updateProgress(status) {
    const ring = document.getElementById("progressRingCircle");
    const percent = document.getElementById("genPercentValue");
    const title = document.getElementById("genStatusTitle");
    const sub = document.getElementById("genStatusSub");
    if (status === "queued") {
      if (ring) ring.style.strokeDashoffset = String(389.56 - 389.56 * 0.28);
      if (percent) percent.textContent = "28%";
      if (title) title.textContent = "Buyurtma navbatda";
      if (sub) sub.textContent = "Server navbatida. Ish boshlanishi bilan jarayon yangilanadi.";
    } else if (status === "processing") {
      if (ring) ring.style.strokeDashoffset = String(389.56 - 389.56 * 0.62);
      if (percent) percent.textContent = "62%";
      if (title) title.textContent = "Slaydlar yaratilmoqda...";
      if (sub) sub.textContent = "AI taqdimot mazmunini tayyorlamoqda. Iltimos, kuting.";
    } else if (status === "sent") {
      if (ring) ring.style.strokeDashoffset = "0";
      if (percent) percent.textContent = "100%";
      if (title) title.textContent = "Taqdimot tayyor!";
      if (sub) sub.textContent = "PPTX fayli Telegram chatga yuborildi. Chatdan yuklab olishingiz mumkin.";
      const newButton = document.getElementById("newPresentationBtn");
      if (newButton) newButton.classList.remove("hidden");
    } else if (status === "failed") {
      if (ring) ring.style.strokeDashoffset = "389.56";
      if (percent) percent.textContent = "!";
      if (title) title.textContent = "Taqdimot yaratilmadi";
      if (sub) sub.textContent = "Xatolik sababli yechilgan mablag‘ balansingizga qaytarildi. " +
        "Mavzuni o‘zgartirib, keyinroq qayta urinib ko‘ring.";
      const newButton = document.getElementById("newPresentationBtn");
      if (newButton) newButton.classList.remove("hidden");
    }
  }

  async function pollOrder(orderId) {
    for (let attempt = 0; attempt < 180; attempt += 1) {
      await new Promise((resolve) => window.setTimeout(resolve, 2500));
      try {
        const data = await api("/api/presentation/status/" + encodeURIComponent(orderId));
        setBalance(data.balance_uzs);
        const status = data.order.status;
        updateProgress(status);
        if (status === "sent") {
          toast("Taqdimot tayyor va Telegram chatga yuborildi!");
          return;
        }
        if (status === "failed") {
          toast(data.order.error_message || "Taqdimot yaratilmadi. Mablag‘ qaytarildi.");
          return;
        }
      } catch (error) {
        if (attempt === 179) toast(error.message);
      }
    }
    const sub = document.getElementById("genStatusSub");
    if (sub) sub.textContent = "Jarayon serverda davom etmoqda. Tayyor PPTX fayli Telegram chatga yuboriladi.";
    if (generateButton) generateButton.disabled = false;
  }

  async function createPresentation() {
    if (!initData) {
      toast("Mini App'ni Telegram bot ichidan oching.");
      return;
    }
    const topicInput = document.getElementById("topicInput");
    const topic = topicInput ? topicInput.value.trim() : "";
    const slider = document.getElementById("slideCountSlider");
    const count = slider ? Number(slider.value) : 10;
    const selected = document.querySelector("#wizardTemplateGrid .tpl-card.selected, #catalogGrid .tpl-card.selected");
    const selectedCard = selected || document.querySelector("#wizardTemplateGrid [data-selected='true']");
    const templateId = selectedCard?.dataset.id || "academic-blue";
    if (topic.length < 3) {
      toast("Taqdimot mavzusini kiriting.");
      return;
    }
    if (generateButton) generateButton.disabled = true;
    const requestFingerprint = JSON.stringify({ topic, slide_count: count, template_id: templateId });
    if (!pendingOrderRequest || pendingOrderRequest.fingerprint !== requestFingerprint) {
      pendingOrderRequest = {
        fingerprint: requestFingerprint,
        key: makeIdempotencyKey()
      };
    }
    try {
      const data = await api("/api/presentation/create", {
        method: "POST",
        body: JSON.stringify({
          topic,
          slide_count: count,
          template_id: templateId,
          idempotency_key: pendingOrderRequest.key
        })
      });
      pendingOrderRequest = null;
      setBalance(data.balance_uzs);
      showGenerationView();
      toast("Buyurtma #" + data.order_id + " qabul qilindi.");
      pollOrder(data.order_id);
    } catch (error) {
      // Keep the same key after network/5xx failures: the server may already
      // have committed the order even if the response did not reach this client.
      // A definite client error is safe to retry with a fresh key.
      if (error.status && error.status >= 400 && error.status < 500) {
        pendingOrderRequest = null;
      }
      if (error.data && Number.isFinite(Number(error.data.balance_uzs))) {
        setBalance(error.data.balance_uzs);
      }
      if (error.status === 402) {
        toast("Balans yetarli emas. Avval balansni to‘ldiring.");
        const balanceButton = document.querySelector('[data-nav="balance"]');
        if (balanceButton) balanceButton.click();
      } else {
        toast(error.message);
      }
      if (generateButton) generateButton.disabled = false;
    }
  }

  // Intercept the old demo handler. No local balance deduction or fake success.
  document.addEventListener("click", function (event) {
    const button = event.target.closest("#startGenerateBtn");
    if (!button) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    createPresentation();
  }, true);

  document.addEventListener("DOMContentLoaded", loadProfile);
  const resetButton = document.getElementById("newPresentationBtn");
  if (resetButton) resetButton.addEventListener("click", () => { if (generateButton) generateButton.disabled = false; });
})();
