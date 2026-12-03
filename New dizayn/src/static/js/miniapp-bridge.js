/* Tez Slayd: real session/profile bridge; prevents demo-only success claims. */
(function () {
  "use strict";
  const tg = window.Telegram && window.Telegram.WebApp;
  const adminHeader = document.getElementById("adminHeaderBtn");
  const adminNav = document.getElementById("adminNavBtn");
  const generateButton = document.getElementById("startGenerateBtn");

  function toast(message) {
    const container = document.getElementById("toastContainer");
    if (!container) { window.alert(message); return; }
    const item = document.createElement("div");
    item.className = "toast";
    item.textContent = message;
    container.appendChild(item);
    window.setTimeout(() => item.remove(), 4000);
  }

  function setAdminVisible(visible) {
    [adminHeader, adminNav].forEach((el) => {
      if (el) {
        el.classList.toggle("hidden", !visible);
        el.style.display = visible ? "" : "none";
      }
    });
  }

  async function loadProfile() {
    if (!tg || !tg.initData) {
      setAdminVisible(false);
      if (generateButton) generateButton.disabled = true;
      toast("Mini App'ni @TezSlayd_roBot botining ichidan oching.");
      return;
    }
    try {
      const response = await fetch("/api/miniapp/me", {
        headers: { "X-Telegram-Init-Data": tg.initData },
        credentials: "same-origin"
      });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "Sessiya tekshirilmadi");
      const amount = Number(data.user.balance_uzs || 0).toLocaleString("ru-RU") + " so‘m";
      ["headerBalanceAmount", "mainBalanceDisplay"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.textContent = amount;
      });
      setAdminVisible(Boolean(data.is_admin && data.admin_enabled));
      if (data.user.is_blocked && generateButton) generateButton.disabled = true;
    } catch (error) {
      setAdminVisible(false);
      if (generateButton) generateButton.disabled = true;
      toast(error.message || "Foydalanuvchi ma'lumotini yuklab bo'lmadi.");
    }
  }

  // Capture phase stops the old local simulation from claiming that a PPTX
  // was generated or sent when no server order was actually created.
  document.addEventListener("click", function (event) {
    const button = event.target.closest("#startGenerateBtn");
    if (!button) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (!tg || !tg.initData) {
      toast("Mini App'ni Telegram bot ichidan oching.");
      return;
    }
    toast("Hozircha Mini App orqali buyurtma yaratish ulanmagan. Haqiqiy PPTX yaratish uchun bot chatida /create buyrug'idan foydalaning.");
    if (typeof tg.openTelegramLink === "function") {
      tg.openTelegramLink("https://t.me/TezSlayd_roBot");
    }
  }, true);

  document.addEventListener("DOMContentLoaded", loadProfile);
})();
