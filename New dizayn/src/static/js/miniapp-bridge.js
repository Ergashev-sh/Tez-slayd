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
          activeOrderId = Number(orderId);
          const editorButton = editorNode("openDeckEditorBtn");
          if (editorButton && data.preview_available) editorButton.classList.remove("hidden");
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

  let activeOrderId = null;
  let editorState = null;
  let editorPreviewTimer = null;
  const EDITOR_LAYOUTS = [
    ["single_focus", "Bir markazli"], ["two_column", "Ikki ustun"],
    ["comparison", "Taqqoslash"], ["process", "Jarayon"],
    ["timeline", "Vaqt jadvali"], ["data_table", "Jadval"],
    ["chart", "Diagramma"], ["visual_story", "Vizual sxema"], ["quote", "Iqtibos"]
  ];
  const EDITOR_THEMES = [
    ["academic-blue", "Akademik ko‘k"], ["business-pro", "Business Pro"],
    ["minimalist-light", "Minimalist"], ["tech-cyan", "Tech Cyan"],
    ["emerald-edu", "Emerald"], ["royal-indigo", "Royal Indigo"]
  ];

  function editorNode(id) { return document.getElementById(id); }

  function editorLayoutOptions(slide) {
    const options = [["single_focus", "Bir markazli"]];
    if (Array.isArray(slide.comparison_sides) && slide.comparison_sides.length === 2) {
      options.push(["two_column", "Ikki ustun"], ["comparison", "Taqqoslash"]);
    }
    if ((Array.isArray(slide.steps) && slide.steps.length) || (Array.isArray(slide.events) && slide.events.length)) {
      options.push(["process", "Jarayon"], ["timeline", "Vaqt jadvali"]);
    }
    if (Array.isArray(slide.rows) && slide.rows.length) options.push(["data_table", "Jadval"]);
    if (Array.isArray(slide.values) && slide.values.length >= 2) options.push(["chart", "Diagramma"]);
    options.push(["visual_story", "Vizual sxema"]);
    if (slide.quote) options.push(["quote", "Iqtibos"]);
    return options;
  }

  function editorFillControls() {
    if (!editorState) return;
    const slideSelect = editorNode("editorSlideSelect");
    const themeSelect = editorNode("editorThemeSelect");
    const currentIndex = Math.max(0, Math.min(editorState.slides.length - 1, Number(slideSelect.value) || 0));
    const slide = editorState.slides[currentIndex];
    themeSelect.value = editorState.theme_id;
    editorNode("editorTitleInput").value = slide.title || "";
    editorNode("editorBodyInput").value = slide.body || "";
    const layoutSelect = editorNode("editorLayoutSelect");
    layoutSelect.replaceChildren();
    editorLayoutOptions(slide).forEach(([value, label]) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      layoutSelect.appendChild(option);
    });
    layoutSelect.value = slide.selected_archetype;
    layoutSelect.disabled = ["title", "agenda", "introduction", "conclusion", "references", "thanks"].includes(slide.role);
    editorNode("editorRevisionLabel").textContent = "Revision " + editorState.revision;
  }

  async function renderEditorPreview() {
    if (!editorState || !activeOrderId) return;
    const revision = editorState.revision;
    try {
      const data = await api("/api/presentation/preview/" + encodeURIComponent(activeOrderId), {
        method: "POST", body: JSON.stringify(editorState)
      });
      if (!editorState || revision !== editorState.revision || data.revision !== revision) return;
      editorNode("deckEditorFrame").srcdoc = data.html;
      editorNode("editorRevisionLabel").textContent = "Revision " + revision + " • Preview yangilandi";
    } catch (error) {
      toast(error.message || "Preview yangilanmadi.");
    }
  }

  function scheduleEditorPreview() {
    if (!editorState) return;
    editorState.revision += 1;
    if (window.TezSlaydDeckState) editorState = window.TezSlaydDeckState.set(editorState);
    editorNode("editorRevisionLabel").textContent = "Revision " + editorState.revision + " • Yangilanmoqda…";
    if (editorPreviewTimer) window.clearTimeout(editorPreviewTimer);
    editorPreviewTimer = window.setTimeout(renderEditorPreview, 180);
  }

  async function openDeckEditor(orderId) {
    activeOrderId = Number(orderId);
    try {
      const data = await api("/api/presentation/preview/" + encodeURIComponent(activeOrderId));
      editorState = window.TezSlaydDeckState ? window.TezSlaydDeckState.set(data.state) : data.state;
      if (!editorState) throw new Error("Server normalized deck state noto'g'ri.");
      const themeSelect = editorNode("editorThemeSelect");
      themeSelect.replaceChildren();
      EDITOR_THEMES.forEach(([value, label]) => {
        const option = document.createElement("option");
        option.value = value; option.textContent = label; themeSelect.appendChild(option);
      });
      const slideSelect = editorNode("editorSlideSelect");
      slideSelect.replaceChildren();
      editorState.slides.forEach((slide, index) => {
        const option = document.createElement("option");
        option.value = String(index); option.textContent = "Slayd " + (index + 1);
        slideSelect.appendChild(option);
      });
      editorFillControls();
      editorNode("deckEditorModal").classList.remove("hidden");
      await renderEditorPreview();
    } catch (error) {
      toast(error.message || "Preview sessiyasi mavjud emas. Sahifani qayta ochib ko‘ring.");
    }
  }

  async function exportEditedDeck() {
    if (!editorState || !activeOrderId) return;
    const button = editorNode("exportEditedDeckBtn");
    button.disabled = true;
    try {
      const response = await fetch("/api/presentation/export/" + encodeURIComponent(activeOrderId), {
        method: "POST", credentials: "same-origin",
        headers: {"Content-Type": "application/json", "X-Telegram-Init-Data": initData},
        body: JSON.stringify(editorState)
      });
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.error || "PPTX eksport bajarilmadi.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "Tez-Slayd-tahrirlangan.pptx";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast("Aynan revision " + editorState.revision + " PPTX fayli tayyor.");
    } catch (error) {
      toast(error.message || "PPTX eksportida xatolik.");
    } finally {
      button.disabled = false;
    }
  }

  function bindDeckEditor() {
    const open = editorNode("openDeckEditorBtn");
    if (open) open.addEventListener("click", () => openDeckEditor(activeOrderId));
    const close = editorNode("closeDeckEditorBtn");
    if (close) close.addEventListener("click", () => editorNode("deckEditorModal").classList.add("hidden"));
    const slideSelect = editorNode("editorSlideSelect");
    slideSelect.addEventListener("change", editorFillControls);
    editorNode("editorThemeSelect").addEventListener("change", (event) => {
      if (!editorState) return;
      editorState.theme_id = event.target.value;
      editorState.slides.forEach((slide) => { slide.layout_id = editorState.theme_id + ":" + slide.selected_archetype + ":v1"; });
      scheduleEditorPreview();
    });
    editorNode("editorLayoutSelect").addEventListener("change", (event) => {
      if (!editorState) return;
      const slide = editorState.slides[Number(slideSelect.value)];
      slide.selected_archetype = event.target.value;
      slide.layout_id = editorState.theme_id + ":" + event.target.value + ":v1";
      scheduleEditorPreview();
    });
    editorNode("editorTitleInput").addEventListener("input", (event) => {
      if (!editorState) return;
      editorState.slides[Number(slideSelect.value)].title = event.target.value;
      scheduleEditorPreview();
    });
    editorNode("editorBodyInput").addEventListener("input", (event) => {
      if (!editorState) return;
      editorState.slides[Number(slideSelect.value)].body = event.target.value;
      scheduleEditorPreview();
    });
    editorNode("exportEditedDeckBtn").addEventListener("click", exportEditedDeck);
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

  document.addEventListener("DOMContentLoaded", () => { loadProfile(); bindDeckEditor(); });
  const resetButton = document.getElementById("newPresentationBtn");
  if (resetButton) resetButton.addEventListener("click", () => { if (generateButton) generateButton.disabled = false; });
})();
