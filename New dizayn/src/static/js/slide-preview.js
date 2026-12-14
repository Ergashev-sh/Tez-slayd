(function () {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  if (tg) {
    tg.ready();
    tg.expand();
  }

  // Shared normalized deck state used by the live preview/editor and the order bridge.
  window.TezSlaydDeckState = {
    value: null,
    set(deck) {
      if (!deck || typeof deck !== "object" || !Array.isArray(deck.slides) ||
          deck.slides.length < 10 || deck.slides.length > 25 ||
          typeof deck.theme_id !== "string") return null;
      this.value = JSON.parse(JSON.stringify(deck));
      return this.value;
    },
    get() { return this.value; },
    clear() { this.value = null; }
  };

  let adminOrdersPollingTimer = null;
  let adminOrdersLoading = false;

  const state = {
    balance: 0,
    isAdmin: false,
    userBlocked: false,
    topic: "",
    designType: "html",
    selectedDesignId: null,
    slideCount: 10,
    pricing: {
      baseSlides: 10,
      basePrice: 0,
      increment: 0,
      maxSlides: 25,
      configured: false
    },
    subscription: {
      monthlyPrice: 35000,
      monthlyLimit: 100
    },
    subscriptionPlans: [
      { id: "standard", name: "Standart", presentations: 10, maxSlides: 25, price: 4000, discount: 10 },
      { id: "pro", name: "Pro", presentations: 15, maxSlides: 25, price: 6500, discount: 20 },
      { id: "max", name: "Maksimal", presentations: 25, maxSlides: 25, price: 11500, discount: 30 }
    ],
    templates: [],
    catalogFilter: "all",
    modalDesign: null,
    modalSlideIndex: 0,
    modalPreviewFrame: null,
    modalPreviewSlideCount: 0,
    modalPreviewUrl: null,
    selectedUserId: null,
    selectedPlanId: null,
    adminStats: {
      todaySlides: 0,
      todayRevenue: 0,
      monthlyUsers: 0,
      activeSubs: 0
    },
    users: []
  };

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function formatSom(amount) {
    return Number(amount || 0).toLocaleString("ru-RU") + " so‘m";
  }

  function getSubscriptionStatus(user) {
    if (!user.subscription) return { active: false, reason: "Obunasiz" };
    const subscription = user.subscription;
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const expires = new Date(`${subscription.expiresAt}T00:00:00`);
    if (expires < today) {
      return { active: false, reason: "30 kunlik muddat tugagan" };
    }
    const remainingDays = Math.ceil((expires - today) / 86400000);
    if (subscription.used >= subscription.limit) {
      return {
        active: true,
        discounted: true,
        reason: `Limit tugagan • ${remainingDays} kun qoldi`,
        remainingDays
      };
    }
    return { active: true, reason: `${remainingDays} kun qoldi`, remainingDays };
  }

  function reconcileSubscriptions() {
    state.users.forEach((user) => {
      const status = getSubscriptionStatus(user);
      if (!status.active && user.subscription) {
        if (status.reason === "30 kunlik muddat tugagan") {
          showToast(`${user.name}: 30 kunlik obuna muddati tugadi.`);
        }
        user.subscription = null;
      }
    });
  }

  function showToast(message) {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 2800);
  }

  function updateBalanceUI() {
    const formatted = formatSom(state.balance);
    const headerEl = document.getElementById("headerBalanceAmount");
    const mainEl = document.getElementById("mainBalanceDisplay");
    if (headerEl) headerEl.textContent = formatted;
    if (mainEl) mainEl.textContent = formatted;
  }

  function switchPage(pageName) {
    document.querySelectorAll(".page").forEach((page) => {
      page.classList.toggle("active", page.id === `page-${pageName}`);
    });
    document.querySelectorAll(".nav-item").forEach((item) => {
      item.classList.toggle("active", item.dataset.nav === pageName);
    });
  }

  function switchAdminPage(pageName) {
    document.querySelectorAll(".admin-subpage").forEach((view) => {
      view.classList.remove("active");
    });
    const view = document.getElementById(`admin-view-${pageName}`);
    if (view) view.classList.add("active");
    if (pageName === "orders") loadAdminOrders();
    document.querySelectorAll(".admin-section-tab").forEach((tab) => {
      tab.classList.toggle("active", tab.dataset.adminPage === pageName);
    });
  }

  function setWizardStep(step) {
    [1, 2, 3].forEach((num) => {
      const panel = document.getElementById(`wizard-step-${num}`);
      if (panel) panel.classList.toggle("active", num === step);

      const stepItem = document.querySelector(`.step-item[data-step="${num}"]`);
      if (stepItem) {
        stepItem.classList.remove("active", "done");
        if (num === step) stepItem.classList.add("active");
        if (num < step) stepItem.classList.add("done");
      }
    });
  }

  function getSelectedTemplate() {
    return state.templates.find((t) => t.id === state.selectedDesignId) || null;
  }

  function getSlidePrice(slideCount) {
    const { baseSlides, basePrice, increment } = state.pricing;
    return basePrice + Math.max(0, slideCount - baseSlides) * increment;
  }

  function renderSlideCountOptions() {
    const slider = document.getElementById("slideCountSlider");
    if (!slider) return;
    slider.min = String(state.pricing.baseSlides);
    slider.max = String(state.pricing.maxSlides);
    slider.value = String(state.slideCount);
  }

  function updateOrderSummary() {
    const tpl = getSelectedTemplate();
    const price = getSlidePrice(state.slideCount);

    const designNameEl = document.getElementById("summaryDesignName");
    const slideCountEl = document.getElementById("summarySlideCount");
    const totalPriceEl = document.getElementById("summaryTotalPrice");
    const genBtnLabel = document.getElementById("generateBtnLabel");

    if (designNameEl) designNameEl.textContent = tpl ? tpl.name : "Dizayn mavjud emas";
    if (slideCountEl) slideCountEl.textContent = `${state.slideCount} ta slayd`;
    const priceText = state.pricing.basePrice > 0 ? formatSom(price) : "Narx sozlanmagan";
    if (totalPriceEl) totalPriceEl.textContent = priceText;
    if (genBtnLabel) genBtnLabel.textContent = !tpl
      ? "Faol dizayn mavjud emas"
      : state.pricing.basePrice > 0
        ? `Taqdimot yaratish (${formatSom(price)})`
        : "Narxlar sozlanmagan";
    const generateButton = document.getElementById("startGenerateBtn");
    if (generateButton && !tpl) generateButton.disabled = true;

    const slider = document.getElementById("slideCountSlider");
    const rangeValue = document.getElementById("slideRangeValue");
    const rangePrice = document.getElementById("slideRangePrice");
    if (slider) {
      slider.value = String(state.slideCount);
      const progress =
        ((state.slideCount - state.pricing.baseSlides) /
          (state.pricing.maxSlides - state.pricing.baseSlides)) *
        100;
      slider.style.setProperty("--range-progress", `${progress}%`);
    }
    if (rangeValue) rangeValue.textContent = `${state.slideCount} ta slayd`;
    if (rangePrice) rangePrice.textContent = priceText;
  }

  function renderTemplateCard(tpl) {
    const isSelected = tpl.id === state.selectedDesignId;
    return `
      <div class="tpl-card ${isSelected ? "selected" : ""}" data-id="${escapeHtml(tpl.id)}">
        <div class="tpl-thumb ${escapeHtml(tpl.themeClass)} ${tpl.thumbnail_url ? "presenton-thumb" : ""}" data-action="preview" data-id="${escapeHtml(tpl.id)}">
          ${tpl.thumbnail_url ? `<img class="tpl-thumbnail" src="${escapeHtml(tpl.thumbnail_url)}" alt="${escapeHtml(tpl.name)} preview" loading="lazy">` : ""}
          ${isSelected ? '<span class="tpl-check" aria-label="Tanlangan">✓</span>' : ""}
        </div>
        <div class="tpl-body">
          <div class="tpl-name">${escapeHtml(tpl.name)}</div>
          <div class="tpl-desc">${escapeHtml(tpl.description)}</div>
          <div class="tpl-actions">
            <button type="button" class="tpl-btn" data-action="preview" data-id="${escapeHtml(tpl.id)}">Ko‘rish</button>
            <button type="button" class="tpl-btn primary" data-action="select" data-id="${escapeHtml(tpl.id)}">
              ${isSelected ? "Tanlangan" : "Tanlash"}
            </button>
          </div>
        </div>
      </div>
    `;
  }

  function renderWizardTemplates() {
    const grid = document.getElementById("wizardTemplateGrid");
    if (!grid) return;
    const list = state.templates.filter((t) => t.type === state.designType);
    grid.innerHTML = list.length
      ? list.map(renderTemplateCard).join("")
      : '<p class="empty-state">Hozircha faol dizayn mavjud emas.</p>';
  }

  function renderCatalogTemplates() {
    const grid = document.getElementById("catalogGrid");
    if (!grid) return;
    const list =
      state.catalogFilter === "all"
        ? state.templates
        : state.templates.filter((t) => t.category === state.catalogFilter);
    grid.innerHTML = list.length
      ? list.map(renderTemplateCard).join("")
      : '<p class="empty-state">Hozircha faol dizayn mavjud emas.</p>';
  }

  function openPreviewModal(designId) {
    const tpl = state.templates.find((t) => t.id === designId);
    if (!tpl) return;
    state.modalDesign = tpl;
    state.modalSlideIndex = 0;
    state.modalPreviewFrame = null;
    state.modalPreviewSlideCount = 0;
    state.modalPreviewUrl = null;

    document.getElementById("modalDesignTitle").textContent = tpl.name;
    document.getElementById("modalDesignDesc").textContent = tpl.description || "Tanlangan dizaynning ranglari va uslubi bilan tanishing.";
    document.getElementById("previewModal").classList.remove("hidden");
    renderModalSlide();
  }

  function closePreviewModal() {
    document.getElementById("previewModal").classList.add("hidden");
    state.modalDesign = null;
    state.modalPreviewFrame = null;
    state.modalPreviewSlideCount = 0;
    state.modalPreviewUrl = null;
  }

  function fitPreviewText(canvas) {
    const title = canvas.querySelector(".preview-slide-title");
    const body = canvas.querySelector(".preview-slide-body");
    if (!title || !body) return;
    let titleSize = 18;
    let bodySize = 12.5;
    const textLength = (body.textContent || "").length;
    if (textLength > 650) bodySize = 10.5;
    else if (textLength > 420) bodySize = 11;
    else if (textLength > 260) bodySize = 11.5;
    if ((title.textContent || "").length > 70) titleSize = 15.5;
    title.style.fontSize = `${titleSize}px`;
    body.style.fontSize = `${bodySize}px`;
    body.style.lineHeight = bodySize < 11 ? "1.35" : "1.42";
    body.style.overflow = "visible";
    body.style.maxHeight = "none";
  }

  function previewCssColor(value, fallback) {
    const color = String(value || "").trim();
    return /^#(?:[0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$/i.test(color)
      ? color
      : fallback;
  }

  function applyPreviewPalette(doc, slide, tpl) {
    const palette = tpl && tpl.colors && typeof tpl.colors === "object" ? tpl.colors : {};
    const background = previewCssColor(palette.background, "#FFFFFF");
    const card = previewCssColor(palette.card, "#F1F5F9");
    const primary = previewCssColor(palette.primary, "#2563EB");
    const primaryText = previewCssColor(palette.primary_text, "#FFFFFF");
    const backgroundText = previewCssColor(palette.background_text, "#172033");
    const stroke = previewCssColor(palette.stroke, "#CBD5E1");
    slide.style.setProperty("--bg-canvas", background);
    slide.style.setProperty("--bg-card", card);
    slide.style.setProperty("--bg-card-alt", card);
    slide.style.setProperty("--accent", primary);
    slide.style.setProperty("--primary", primary);
    slide.style.setProperty("--primary-text", primaryText);
    slide.style.setProperty("--text-primary", backgroundText);
    slide.style.setProperty("--text-muted", backgroundText);
    slide.style.setProperty("--background-text", backgroundText);
    slide.style.setProperty("--border", stroke);
    slide.style.setProperty("--slide-card-bg", card);
    slide.style.setProperty("--slide-primary", primary);
    slide.style.setProperty("--slide-stroke", stroke);
    slide.style.setProperty("--slide-text", backgroundText);
    slide.style.backgroundColor = background;
    slide.style.color = backgroundText;

    const fontFamily = String(tpl.font_family || "").replace(/[^a-z0-9 ,_-]/gi, "").trim();
    if (fontFamily) slide.style.fontFamily = '"' + fontFamily + '", Inter, Arial, sans-serif';

    let polish = doc.getElementById("tez-template-preview-polish");
    if (!polish) {
      polish = doc.createElement("style");
      polish.id = "tez-template-preview-polish";
      (doc.head || doc.documentElement).appendChild(polish);
    }
    polish.textContent = [
      ".slide[class*='theme-']{background:var(--bg-canvas)!important;color:var(--text-primary)!important;font-family:var(--font-family,Inter,Arial,sans-serif)}",
      ".slide[class*='theme-'] .comparison-side,.slide[class*='theme-'] .table-wrap,.slide[class*='theme-'] .slide-quote{background:var(--bg-card);border-color:var(--border)}",
      ".slide .comparison-side,.slide .sequence-list li{background:var(--slide-card-bg)!important;border-color:var(--slide-stroke)!important;color:var(--slide-text)!important}",
      ".slide .comparison-side h2,.slide .comparison-side p{color:var(--slide-text)!important}",
      ".slide .sequence-list li{border-left-color:var(--slide-primary)!important}",
      ".slide .sequence-list li::before{color:var(--slide-primary)!important}",
      ".slide[class*='theme-'] .chart-bar{background:var(--primary)}",
      ".slide .slide-top{display:none!important}",
      ".slide .slide-main{box-sizing:border-box;min-height:0;padding-bottom:56px!important}",
      ".slide .slide-footer{position:absolute;right:58px;bottom:30px;left:auto;display:flex;justify-content:flex-end;gap:0;padding:0;border:0;color:var(--slide-text);font-size:16px;letter-spacing:0;opacity:.8}",
      ".slide .slide-footer span:first-child{display:none!important}",
      ".slide .slide-footer span:last-child{display:block!important}",
      ".slide h1{font-size:clamp(20px,5vw,48px)!important;line-height:1.08}",
      ".slide .slide-subtitle{font-size:clamp(15px,2.7vw,28px)!important;line-height:1.3}",
      ".slide .slide-body,.slide ul,.slide ol,.slide li{font-size:clamp(14px,2.5vw,24px)!important;line-height:1.38}",
      ".slide.role-references ul{font-size:clamp(13px,2.2vw,20px)!important}",
      ".slide .slide-main{min-height:0;padding:clamp(8px,2vw,24px) 0}"
    ].join("\n");
  }

  function updateIframePreviewSlide() {
    const frame = state.modalPreviewFrame;
    if (!frame || !frame.contentDocument) return;
    const doc = frame.contentDocument;
    const canvas = document.getElementById("modalSlideCanvas");
    const slides = Array.from(doc.querySelectorAll("main.deck > article.slide, article.slide"));
    state.modalPreviewSlideCount = slides.length || 1;
    const maxIndex = Math.max(0, state.modalPreviewSlideCount - 1);
    state.modalSlideIndex = Math.max(0, Math.min(state.modalSlideIndex, maxIndex));

    const baseWidth = 1280;
    const baseHeight = 720;
    const availableWidth = canvas ? canvas.clientWidth : frame.clientWidth;
    const scale = Math.max(0.05, Math.min(1, (availableWidth || baseWidth) / baseWidth));

    doc.documentElement.style.cssText =
      "width:1280px;height:720px;min-height:720px;margin:0;padding:0;overflow:hidden";
    doc.body.style.cssText =
      "width:1280px;height:720px;min-height:720px;margin:0;padding:0;overflow:hidden;background:transparent";
    const deck = doc.querySelector("main.deck");
    if (deck) {
      deck.style.cssText =
        "display:block;position:relative;width:1280px;height:720px;max-width:none;margin:0;padding:0;overflow:hidden";
    }

    slides.forEach((slide, index) => {
      const active = index === state.modalSlideIndex;
      slide.style.display = active ? "flex" : "none";
      slide.style.position = "absolute";
      slide.style.left = "0";
      slide.style.top = "0";
      slide.style.width = baseWidth + "px";
      slide.style.maxWidth = "none";
      slide.style.height = baseHeight + "px";
      slide.style.minHeight = baseHeight + "px";
      slide.style.aspectRatio = "auto";
      slide.style.margin = "0";
      slide.style.transform = "scale(" + scale + ")";
      slide.style.transformOrigin = "top left";
      slide.style.overflow = "hidden";
      if (active) applyPreviewPalette(doc, slide, state.modalDesign);
    });

    const counter = document.getElementById("slideCounterLabel");
    const previous = document.getElementById("prevSlideBtn");
    const next = document.getElementById("nextSlideBtn");
    if (counter) counter.textContent =
      (state.modalSlideIndex + 1) + " / " + state.modalPreviewSlideCount;
    if (previous) previous.disabled = state.modalSlideIndex === 0;
    if (next) next.disabled = state.modalSlideIndex >= state.modalPreviewSlideCount - 1;
  }

  if (!window.__tezPreviewScaleResizeBound) {
    window.__tezPreviewScaleResizeBound = true;
    window.addEventListener("resize", () => {
      if (state.modalPreviewFrame) updateIframePreviewSlide();
    });
  }

  function renderModalSlide() {
    const tpl = state.modalDesign;
    if (!tpl) return;
    const canvas = document.getElementById("modalSlideCanvas");
    const previousButton = document.getElementById("prevSlideBtn");
    const nextButton = document.getElementById("nextSlideBtn");
    if (tpl.preview_url && (!Array.isArray(tpl.slides) || tpl.slides.length === 0)) {
      canvas.className = "slide-preview-frame live-render-preview template-preview-canvas";
      canvas.style.aspectRatio = "16 / 9";
      canvas.style.height = "auto";
      canvas.style.minHeight = "0";
      canvas.style.padding = "0";
      canvas.style.display = "block";
      canvas.style.overflow = "hidden";
      previousButton.hidden = false;
      nextButton.hidden = false;
      if (state.modalPreviewFrame && state.modalPreviewUrl === tpl.preview_url) {
        updateIframePreviewSlide();
        return;
      }
      canvas.replaceChildren();
      const frame = document.createElement("iframe");
      frame.title = `${tpl.name} — haqiqiy shablon slaydlari`;
      frame.setAttribute("sandbox", "allow-same-origin");
      frame.style.cssText = "display:block;width:100%;height:100%;min-height:0;border:0;background:#fff";
      frame.onload = () => {
        state.modalPreviewFrame = frame;
        state.modalPreviewUrl = tpl.preview_url;
        updateIframePreviewSlide();
      };
      state.modalPreviewFrame = frame;
      state.modalPreviewUrl = tpl.preview_url;
      state.modalPreviewSlideCount = 0;
      document.getElementById("slideCounterLabel").textContent = "Yuklanmoqda…";
      previousButton.disabled = true;
      nextButton.disabled = true;
      frame.src = tpl.preview_url;
      canvas.appendChild(frame);
      return;
    }
    previousButton.hidden = false;
    nextButton.hidden = false;
    const slides = Array.isArray(tpl.slides) ? tpl.slides : [];
    const current = slides[state.modalSlideIndex] || { title: tpl.name, body: tpl.description };
    canvas.className = `slide-preview-frame template-preview-canvas ${tpl.themeClass || ""}`;
    canvas.innerHTML = `
      <div class="preview-slide-kicker">${escapeHtml(tpl.name)} • Slayd ${state.modalSlideIndex + 1}</div>
      <div class="preview-slide-title">${escapeHtml(current.title)}</div>
      <div class="preview-slide-body">${escapeHtml(current.body)}</div>
    `;
    fitPreviewText(canvas);
    document.getElementById("slideCounterLabel").textContent = `${state.modalSlideIndex + 1} / ${Math.max(1, slides.length)}`;
    document.getElementById("prevSlideBtn").disabled = state.modalSlideIndex === 0 || slides.length <= 1;
    document.getElementById("nextSlideBtn").disabled = state.modalSlideIndex >= slides.length - 1 || slides.length <= 1;
  }

  function selectDesign(designId, switchToWizardStep2 = false) {
    const tpl = state.templates.find((t) => t.id === designId);
    if (!tpl) return;
    state.selectedDesignId = tpl.id;
    state.designType = "html";

    renderWizardTemplates();
    renderCatalogTemplates();
    updateOrderSummary();

    if (switchToWizardStep2) {
      switchPage("home");
      if (state.topic.trim().length >= 3) {
        document.getElementById("summaryTopicPreview").textContent = state.topic.trim();
        setWizardStep(2);
      } else {
        setWizardStep(1);
        showToast("Shablon tanlandi! Endi taqdimot mavzusini kiriting.");
      }
    }
  }

  function renderAdminDashboard() {
    document.getElementById("adminTodaySlides").textContent = String(state.adminStats.todaySlides);
    document.getElementById("adminTodayRevenue").textContent = formatSom(state.adminStats.todayRevenue);
    document.getElementById("adminMonthlyUsers").textContent = state.adminStats.monthlyUsers.toLocaleString("ru-RU");
    const activeSubscriptions = state.users.filter((user) => getSubscriptionStatus(user).active).length;
    document.getElementById("adminActiveSubs").textContent = String(activeSubscriptions);

    document.getElementById("priceBaseInput").value = state.pricing.basePrice;
    document.getElementById("priceIncrementInput").value = state.pricing.increment;

    const standard = state.subscriptionPlans.find((plan) => plan.id === "standard");
    const pro = state.subscriptionPlans.find((plan) => plan.id === "pro");
    const max = state.subscriptionPlans.find((plan) => plan.id === "max");
    if (standard) {
      document.getElementById("planStandardSlides").value = standard.presentations;
      document.getElementById("planStandardPrice").value = standard.price;
      document.getElementById("planStandardMaxSlides").value = standard.maxSlides;
      document.getElementById("planStandardDiscount").value = standard.discount;
    }
    if (pro) {
      document.getElementById("planProSlides").value = pro.presentations;
      document.getElementById("planProPrice").value = pro.price;
      document.getElementById("planProMaxSlides").value = pro.maxSlides;
      document.getElementById("planProDiscount").value = pro.discount;
    }
    if (max) {
      document.getElementById("planMaxSlides").value = max.presentations;
      document.getElementById("planMaxPrice").value = max.price;
      document.getElementById("planMaxMaxSlides").value = max.maxSlides;
      document.getElementById("planMaxDiscount").value = max.discount;
    }

    updateTariffPlans();

    renderAdminUsers();
  }

  function updateTariffPlans() {
    const planValues = {
      standard: ["tariffStandardMeta", "tariffStandardPrice", "Tezkor generatsiya"],
      pro: ["tariffProMeta", "tariffProPrice", "Barcha shablonlar"],
      max: ["tariffMaxMeta", "tariffMaxPrice", "Kengaytirilgan tuzilma"]
    };

    state.subscriptionPlans.forEach((plan) => {
      const values = planValues[plan.id];
      if (!values) return;
      const metaEl = document.getElementById(values[0]);
      const priceEl = document.getElementById(values[1]);
      if (metaEl) metaEl.textContent = `${plan.presentations} ta taqdimot • 30 kun`;
      if (priceEl) priceEl.textContent = formatSom(plan.price);
    });
  }

  function openPlanDetails(planId) {
    const plan = state.subscriptionPlans.find((item) => item.id === planId);
    if (!plan) return;
    state.selectedPlanId = plan.id;
    document.getElementById("planDetailsTitle").textContent = plan.name;
    document.getElementById("planDetailsSubtitle").textContent = "30 kunlik oylik obuna tarifi";
    document.getElementById("planDetailsContent").innerHTML = `
      <div class="plan-detail-grid">
        <div><span>Obuna narxi</span><strong>${formatSom(plan.price)}</strong></div>
        <div><span>Amal qilish muddati</span><strong>30 kun</strong></div>
        <div><span>Taqdimotlar limiti</span><strong>${plan.presentations} ta</strong></div>
        <div><span>Har taqdimotdagi slaydlar</span><strong>${plan.maxSlides} tagacha</strong></div>
        <div><span>Limit tugagach chegirma</span><strong>${plan.discount}%</strong></div>
      </div>
      <p class="plan-detail-note">Limit tugaganda obuna bekor qilinmaydi. Qolgan 30 kun davomida har bir qo‘shimcha taqdimot chegirmali narxda yaratiladi.</p>
      <p class="plan-detail-note">Obuna olish tugmasi Telegram bot chatini ochadi. Karta raqami botda ko‘rsatiladi, chek yuborilgach obuna tasdiqlanadi.</p>
    `;
    document.getElementById("planDetailsModal").classList.remove("hidden");
  }

  function closePlanDetails() {
    document.getElementById("planDetailsModal").classList.add("hidden");
    state.selectedPlanId = null;
  }

  function renderAdminUsers(filterQuery = "") {
    const listEl = document.getElementById("adminUsersList");
    const countEl = document.getElementById("adminUsersCount");
    const q = filterQuery.trim().toLowerCase();
    const filtered = state.users.filter(
      (u) =>
        !q ||
        u.name.toLowerCase().includes(q) ||
        String(u.id).includes(q) ||
        String(u.telegramId || "").includes(q)
    );

    countEl.textContent = `${filtered.length} ta`;
    listEl.innerHTML = filtered
      .map(
        (u) => `
        <div class="user-row">
          <div class="user-meta">
            <div class="user-name">
              <span>${escapeHtml(u.name)}</span>
              ${u.subscription && getSubscriptionStatus(u).active ? '<span class="subscription-icon" title="Faol obuna">◆</span>' : ""}
              ${u.blocked ? '<span class="badge-muted" style="color:var(--error)">Bloklangan</span>' : ""}
            </div>
            <div class="user-balance">Oddiy ID: ${u.id} • Telegram ID: ${escapeHtml(u.telegramId)} • Balans: ${formatSom(u.balance)}</div>
            <div class="user-details">
              <span>${escapeHtml(u.username || "-")}</span>
              <span>${escapeHtml(u.phone || "-")}</span>
              <span>Ro‘yxatdan: ${escapeHtml(u.joined || "-")}</span>
            </div>
          </div>
          <div class="user-actions">
            <button type="button" class="btn-xs btn-details-user" data-details-user-id="${u.id}">
              Ma’lumot
            </button>
            <button type="button" class="btn-xs ${u.blocked ? "btn-unblock-user" : "btn-block-user"}" data-user-id="${u.id}">
              ${u.blocked ? "Blokdan ochish" : "Bloklash"}
            </button>
          </div>
        </div>
      `
      )
      .join("");
  }

  function openUserDetails(userId) {
    const user = state.users.find((item) => item.id === userId);
    if (!user) return;
    state.selectedUserId = user.id;
    document.getElementById("userDetailsName").textContent = user.name;
    document.getElementById("userDetailsMeta").textContent = `Oddiy ID: ${user.id} • Telegram ID: ${user.telegramId} • ${user.blocked ? "Bloklangan" : "Faol"}`;
    const subscriptionStatus = getSubscriptionStatus(user);
    const planId = user.subscription?.planId || "";
    const planSelect = document.getElementById("userSubscriptionPlan");
    if (planSelect) planSelect.value = planId;
    const statusEl = document.getElementById("userSubscriptionStatus");
    if (statusEl) {
      statusEl.className = `subscription-status ${subscriptionStatus.active ? "active" : "inactive"}`;
      const plan = state.subscriptionPlans.find((item) => item.id === user.subscription?.planId);
      statusEl.textContent = user.subscription
        ? `${subscriptionStatus.reason} • ${user.subscription.used}/${user.subscription.limit} taqdimot ishlatilgan${subscriptionStatus.discounted ? ` • Chegirma: ${plan?.discount || 0}%` : ""}`
        : "Obuna yo‘q";
    }
    document.getElementById("userDetailsContent").innerHTML = `
      <div class="user-detail-grid">
        <div><span>Oddiy ID</span><strong>${user.id}</strong></div>
        <div><span>Telegram ID</span><strong>${escapeHtml(user.telegramId)}</strong></div>
        <div><span>Username</span><strong>${escapeHtml(user.username || "-")}</strong></div>
        <div><span>Telefon</span><strong>${escapeHtml(user.phone || "-")}</strong></div>
        <div><span>Ro‘yxatdan o‘tgan</span><strong>${escapeHtml(user.joined || "-")}</strong></div>
        <div><span>Joriy balans</span><strong id="userDetailsBalance">${formatSom(user.balance)}</strong></div>
      </div>
    `;
    document.getElementById("userBalanceAmount").value = "500";
    document.getElementById("userDetailsModal").classList.remove("hidden");
  }

  function closeUserDetails() {
    document.getElementById("userDetailsModal").classList.add("hidden");
    state.selectedUserId = null;
  }


  function apiHeaders() {
    return {
      "Content-Type": "application/json",
      "X-Telegram-Init-Data": tg && tg.initData ? tg.initData : ""
    };
  }

  async function loadMiniAppProfile() {
    if (!tg || !tg.initData) return;
    try {
      if (!window.__tezSlaydProfilePromise) {
        window.__tezSlaydProfilePromise = fetch("/api/miniapp/me", { headers: apiHeaders(), credentials: "same-origin" })
          .then(async (response) => {
            const data = await response.json();
            if (!response.ok || !data.ok) throw new Error(data.error || "Profil yuklanmadi");
            return data;
          });
      }
      const data = await window.__tezSlaydProfilePromise;
      state.balance = Number(data.user.balance_uzs || 0);
      state.userBlocked = Boolean(data.user.is_blocked);
      updateBalanceUI();
      const generateButton = document.getElementById("startGenerateBtn");
      if (generateButton && state.userBlocked) generateButton.disabled = true;
    } catch (error) {
      showToast(error.message || "Balansni yuklashda xatolik.");
    }
  }

  async function loadMiniAppConfig() {
    try {
      const response = await fetch("/api/miniapp/config");
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "Sozlamalar yuklanmadi.");
      state.pricing.basePrice = Number(data.pricing.base_price_uzs);
      state.pricing.increment = Number(data.pricing.extra_slide_uzs);
      state.pricing.baseSlides = Number(data.pricing.min_slides);
      state.pricing.maxSlides = Number(data.pricing.max_slides);
      state.pricing.configured = Boolean(data.pricing.configured);
      const generateButton = document.getElementById("startGenerateBtn");
      if (generateButton) generateButton.disabled = !tg || !tg.initData || !data.pricing.configured || state.userBlocked || !state.templates.length;
      renderSlideCountOptions();
      updateOrderSummary();
    } catch (error) {
      showToast(error.message || "Narxlarni yuklashda xatolik.");
    }
  }

  async function loadAdminDashboard() {
    if (!state.isAdmin || !tg || !tg.initData) return;
    try {
      const response = await fetch("/api/admin/dashboard", { headers: apiHeaders() });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "Statistika yuklanmadi.");
      state.adminStats.todaySlides = data.stats.today_slides;
      state.adminStats.todayRevenue = data.stats.today_revenue;
      state.adminStats.monthlyUsers = data.stats.monthly_users;
      state.adminStats.activeSubs = data.stats.pending_payments;
      renderAdminDashboard();
      document.getElementById("adminActiveSubs").textContent = String(data.stats.pending_payments);
    } catch (error) {
      showToast(error.message || "Admin statistikasi yuklanmadi.");
    }
  }

  async function loadAdminUsers(query = "") {
    if (!state.isAdmin || !tg || !tg.initData) return;
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    try {
      const response = await fetch("/api/admin/users" + (params.size ? "?" + params.toString() : ""), {
        headers: apiHeaders()
      });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "Foydalanuvchilar yuklanmadi.");
      state.users = data.users;
      renderAdminUsers(query);
    } catch (error) {
      showToast(error.message || "Foydalanuvchilar ro‘yxatini yuklashda xatolik.");
    }
  }

  async function createTopupRequest() {
    const input = document.getElementById("topupAmountInput");
    const result = document.getElementById("topupResult");
    const button = document.getElementById("createTopupBtn");
    const amount = Number(input.value);
    if (!Number.isSafeInteger(amount) || amount < 5000) {
      showToast("Eng kam to‘ldirish summasi 5 000 so‘m.");
      return;
    }
    if (!tg || !tg.initData) {
      showToast("Mini App’ni Telegram bot ichidan oching.");
      return;
    }
    button.disabled = true;
    button.textContent = "So‘rov yaratilmoqda...";
    try {
      const response = await fetch("/api/wallet/topups", {
        method: "POST",
        headers: apiHeaders(),
        body: JSON.stringify({ amount_uzs: amount })
      });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "To‘lov so‘rovi yaratilmadi.");
      const payment = data.payment;
      const card = String(data.card_number || "").replace(/\D/g, "");
      const formattedCard = card.replace(/(.{4})/g, "$1 ").trim();
      result.innerHTML = `
        <div class="topup-instructions">
          <strong>To‘lov so‘rovi yaratildi</strong>
          <p>To‘lov ID: <code>${escapeHtml(payment.payment_id)}</code></p>
          <p>Summa: <strong>${formatSom(payment.amount_uzs)}</strong></p>
          <p>Karta: <strong>${escapeHtml(formattedCard)}</strong></p>
          <p>Karta egasi: <strong>${escapeHtml(data.card_holder || "")}</strong></p>
          <button type="button" id="sendTopupReceiptBtn" class="btn btn-primary btn-block">Chekni Telegram chatga yuborish</button>
        </div>`;
      result.classList.remove("hidden");
      document.getElementById("sendTopupReceiptBtn").addEventListener("click", () => {
        if (tg && typeof tg.openTelegramLink === "function") tg.openTelegramLink(data.receipt_url);
        else window.open(data.receipt_url, "_blank", "noopener");
      });
      showToast("To‘lov so‘rovi yaratildi. Chekni bot chatiga yuboring.");
    } catch (error) {
      showToast(error.message || "To‘lov so‘rovida xatolik.");
    } finally {
      button.disabled = false;
      button.textContent = "To‘lov so‘rovini yaratish";
    }
  }

  async function loadAdminOrders({ silent = false } = {}) {
    const container = document.getElementById("adminOrdersList");
    if (!container || !state.isAdmin || !tg || !tg.initData || adminOrdersLoading) return;
    adminOrdersLoading = true;
    if (!container.dataset.retryHandlerBound) {
      container.dataset.retryHandlerBound = "1";
      container.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-admin-order-retry]");
        if (!button) return;
        const orderId = Number(button.dataset.adminOrderRetry);
        if (!Number.isInteger(orderId) || orderId <= 0) return;
        button.disabled = true;
        button.textContent = "Navbatga qo‘yilmoqda…";
        try {
          const response = await fetch("/api/admin/orders/" + orderId + "/retry", {
            method: "POST",
            headers: apiHeaders(),
          });
          const data = await response.json().catch(() => ({}));
          const retryMessages = {
            generation_job_not_retryable: "Buyurtma allaqachon navbatda yoki qayta ishlanmoqda",
            generation_job_already_running: "Buyurtma allaqachon navbatda yoki qayta ishlanmoqda"
          };
          if (!response.ok || !data.ok) {
            throw new Error(data.message || retryMessages[data.error] || data.error || "Buyurtmani qayta boshlash imkoni bo‘lmadi.");
          }
          showToast("Buyurtma qayta navbatga qo‘yildi.");
          await loadAdminOrders();
        } catch (error) {
          showToast(error.message || "Qayta ishga tushirishda xatolik.");
          button.disabled = false;
          button.textContent = "Qayta ishga tushirish";
        }
      });
    }
    const filter = document.getElementById("adminOrderStatusFilter")?.value || "";
    if (!silent) container.innerHTML = '<p class="empty-state">Buyurtmalar yuklanmoqda...</p>';
    try {
      const query = filter ? "?status=" + encodeURIComponent(filter) : "";
      const response = await fetch("/api/admin/orders" + query, { headers: apiHeaders() });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "Buyurtmalar yuklanmadi.");
      if (!data.orders.length) {
        container.innerHTML = '<p class="empty-state">Buyurtmalar topilmadi.</p>';
        if (adminOrdersPollingTimer) clearInterval(adminOrdersPollingTimer);
        adminOrdersPollingTimer = null;
        return;
      }
      const labels = { queued: "Navbatda", processing: "Jarayonda", sent: "Yuborilgan", failed: "Xatolik" };
      container.innerHTML = data.orders.map((order) => `
        <article class="admin-payment-card">
          <div class="admin-payment-meta">
            <strong>Buyurtma #${Number(order.id)}</strong>
            <span>${escapeHtml(labels[order.status] || order.status)}</span>
          </div>
          <p><strong>Mavzu:</strong> ${escapeHtml(order.topic)}</p>
          <p>Telegram ID: <code>${escapeHtml(order.telegram_id)}</code></p>
          <p>${Number(order.slide_count)} ta slayd • ${escapeHtml(order.template_name || "—")}</p>
          ${(["queued", "processing"].includes(order.status) || ["queued", "processing"].includes(order.job_status)) ? (() => {
            const percent = Math.max(0, Math.min(100, Number(order.progress) || 0));
            return '<div class="admin-order-progress" aria-label="Bajarilish ' + percent + ' foiz">' +
              '<div class="admin-order-progress-heading"><span>' + escapeHtml(order.progress_stage || (order.status === "queued" ? "Navbatga olindi" : "Jarayonda")) + '</span><strong>' + percent + '%</strong></div>' +
              '<div class="admin-order-progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + percent + '"><span style="width:' + percent + '%"></span></div></div>';
          })() : ""}
          <p><strong>${formatSom(order.amount_uzs)}</strong> • ${escapeHtml(order.created_at || "")}</p>
          ${order.file_name ? `<p>Fayl: ${escapeHtml(order.file_name)}</p>` : ""}
          ${(order.last_error || order.error_message) ? `<p class="order-error"><strong>Xatolik:</strong> ${escapeHtml(order.last_error || order.error_message)}</p>` : ""}
          ${(order.status === "failed" || order.job_status === "failed" || (order.job_status === "processing" && (!Number(order.job_locked_at) || Number(order.job_locked_at) < Date.now() / 1000 - 180)) || Boolean(order.last_error || order.error_message)) ? `<button type="button" class="btn btn-primary btn-sm" data-admin-order-retry="${Number(order.id)}">Qayta ishga tushirish</button>` : ""}
        </article>`).join("");
      const hasActiveOrders = data.orders.some((order) =>
        ["queued", "processing"].includes(order.status) || ["queued", "processing"].includes(order.job_status)
      );
      if (hasActiveOrders && !adminOrdersPollingTimer) {
        adminOrdersPollingTimer = setInterval(() => loadAdminOrders({ silent: true }), 3000);
      } else if (!hasActiveOrders && adminOrdersPollingTimer) {
        clearInterval(adminOrdersPollingTimer);
        adminOrdersPollingTimer = null;
      }
    } catch (error) {
      container.innerHTML = `<p class="empty-state">${escapeHtml(error.message || "Xatolik")}</p>`;
    } finally {
      adminOrdersLoading = false;
    }
  }

  async function loadAdminPayments() {
    const container = document.getElementById("adminPaymentsList");
    if (!container || !state.isAdmin || !tg || !tg.initData) return;
    container.innerHTML = '<p class="empty-state">To‘lovlar yuklanmoqda...</p>';
    try {
      const response = await fetch("/api/admin/payments", { headers: apiHeaders() });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || "To‘lovlar yuklanmadi.");
      if (!data.payments.length) {
        container.innerHTML = '<p class="empty-state">Hozircha to‘lov so‘rovlari yo‘q.</p>';
        return;
      }
      container.innerHTML = data.payments.map((payment) => {
        const pending = payment.status === "pending_review";
        const status = {
          awaiting_receipt: "Chek kutilmoqda",
          pending_review: "Tekshiruvda",
          approved: "Tasdiqlangan",
          rejected: "Rad etilgan",
          expired: "Muddati tugagan"
        }[payment.status] || payment.status;
        return `
          <article class="admin-payment-card" data-payment-id="${escapeHtml(payment.payment_id)}">
            <div class="admin-payment-meta">
              <strong>${formatSom(payment.amount_uzs)}</strong>
              <span>${escapeHtml(status)}</span>
            </div>
            <p>To‘lov ID: <code>${escapeHtml(payment.payment_id)}</code></p>
            <p>Telegram ID: <code>${escapeHtml(payment.telegram_id)}</code></p>
            <p>Yaratilgan: ${escapeHtml(payment.created_at)}</p>
            ${pending ? `
              <img class="admin-payment-receipt" alt="To‘lov cheki" data-receipt-id="${escapeHtml(payment.payment_id)}" />
              <label class="input-group"><span>Rad etish sababi</span><input class="form-input" data-reject-reason placeholder="Sababni kiriting" /></label>
              <div class="balance-control-actions">
                <button type="button" class="btn btn-primary btn-sm" data-review-action="approve">Tasdiqlash</button>
                <button type="button" class="btn btn-secondary btn-sm" data-review-action="reject">Rad etish</button>
              </div>` : ""}
            ${payment.rejection_reason ? `<p>Sabab: ${escapeHtml(payment.rejection_reason)}</p>` : ""}
          </article>`;
      }).join("");
      container.querySelectorAll("[data-receipt-id]").forEach(async (img) => {
        try {
          const response = await fetch(`/api/admin/payments/${encodeURIComponent(img.dataset.receiptId)}/receipt`, {
            headers: { "X-Telegram-Init-Data": tg.initData }
          });
          if (!response.ok) throw new Error("Chekni ochib bo‘lmadi");
          const blob = await response.blob();
          img.src = URL.createObjectURL(blob);
        } catch (_) {
          img.alt = "Chekni yuklab bo‘lmadi";
        }
      });
      container.querySelectorAll("[data-review-action]").forEach((button) => {
        button.addEventListener("click", async () => {
          const card = button.closest("[data-payment-id]");
          const paymentId = card.dataset.paymentId;
          const action = button.dataset.reviewAction;
          const reason = card.querySelector("[data-reject-reason]")?.value.trim() || "";
          if (action === "reject" && !reason) {
            showToast("Rad etish sababini kiriting.");
            return;
          }
          button.disabled = true;
          try {
            const response = await fetch(`/api/admin/payments/${encodeURIComponent(paymentId)}/review`, {
              method: "POST",
              headers: apiHeaders(),
              body: JSON.stringify({ action, reason })
            });
            const result = await response.json();
            if (!response.ok || !result.ok) throw new Error(result.error || "Amal bajarilmadi.");
            showToast(action === "approve" ? "To‘lov tasdiqlandi." : "To‘lov rad etildi.");
            await loadAdminPayments();
          } catch (error) {
            showToast(error.message || "To‘lovni ko‘rib chiqishda xatolik.");
            button.disabled = false;
          }
        });
      });
    } catch (error) {
      container.innerHTML = `<p class="empty-state">${escapeHtml(error.message || "Xatolik")}</p>`;
    }
  }

  async function checkAdminAccess() {
    const adminHeaderBtn = document.getElementById("adminHeaderBtn");
    const adminNavBtn = document.getElementById("adminNavBtn");
    adminHeaderBtn.classList.add("hidden");
    adminNavBtn.classList.add("hidden");
    if (!tg || !tg.initData) return;
    try {
      const res = await fetch("/api/admin/me", {
        headers: { "X-Telegram-Init-Data": tg.initData }
      });
      if (!res.ok) return;
      const data = await res.json();
      state.isAdmin = Boolean(data.is_admin && data.admin_enabled);
      adminHeaderBtn.classList.toggle("hidden", !state.isAdmin);
      adminNavBtn.classList.toggle("hidden", !state.isAdmin);
      if (state.isAdmin) {
        loadAdminPayments();
        loadAdminDashboard();
        loadAdminUsers();
        fetch("/api/admin/pricing", { headers: apiHeaders() })
          .then((response) => response.json())
          .then((data) => {
            if (data.ok) {
              state.pricing.basePrice = data.pricing.base_price_uzs;
              state.pricing.increment = data.pricing.extra_slide_uzs;
              document.getElementById("priceBaseInput").value = state.pricing.basePrice;
              document.getElementById("priceIncrementInput").value = state.pricing.increment;
              updateOrderSummary();
            }
          }).catch(() => {});
      }
    } catch (_) {
      state.isAdmin = false;
    }
  }

  async function fetchDesignCatalog() {
    const generateButton = document.getElementById("startGenerateBtn");
    try {
      const res = await fetch("/api/design-catalog", { cache: "no-store" });
      const data = await res.json();
      if (!res.ok || !data.ok || !Array.isArray(data.templates)) {
        throw new Error(data.error || "Dizaynlar ro‘yxatini yuklab bo‘lmadi.");
      }
      state.templates = data.templates
        .map((tpl) => ({
          ...tpl,
          type: "html",
          themeClass: `theme-${tpl.id}`
        }))
        // Show the 16 fully illustrated Presenton designs before legacy text-only cards.
        .sort((a, b) => Number(Boolean(b.thumbnail_url)) - Number(Boolean(a.thumbnail_url)));
      if (!state.templates.some((tpl) => tpl.id === state.selectedDesignId)) {
        state.selectedDesignId = state.templates[0]?.id || null;
      }
      renderWizardTemplates();
      renderCatalogTemplates();
      updateOrderSummary();
      if (generateButton) {
        generateButton.disabled = !tg || !tg.initData || !state.pricing.configured ||
          state.userBlocked || state.templates.length === 0;
      }
    } catch (error) {
      // Fail closed: never show local/demo templates when the server catalog is unavailable.
      state.templates = [];
      state.selectedDesignId = null;
      renderWizardTemplates();
      renderCatalogTemplates();
      updateOrderSummary();
      if (generateButton) generateButton.disabled = true;
      showToast(error.message || "Faol dizaynlar yuklanmadi. Keyinroq qayta urinib ko‘ring.");
    }
  }

  function bindEvents() {
    // Theme toggle
    document.getElementById("themeToggleBtn").addEventListener("click", () => {
      const root = document.documentElement;
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
    });

    // Navigation buttons
    document.querySelectorAll("[data-nav]").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchPage(btn.dataset.nav);
        if (btn.dataset.nav === "admin") switchAdminPage("stats");
      });
    });

    document.querySelectorAll("[data-admin-page]").forEach((btn) => {
      btn.addEventListener("click", () => switchAdminPage(btn.dataset.adminPage));
    });

    document.getElementById("tariffPlansList").addEventListener("click", (e) => {
      const card = e.target.closest("[data-plan-id]");
      if (card) openPlanDetails(card.dataset.planId);
    });
    document.getElementById("tariffPlansList").addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && e.target.matches("[data-plan-id]")) {
        e.preventDefault();
        openPlanDetails(e.target.dataset.planId);
      }
    });

    document.getElementById("closePlanDetailsBtn").addEventListener("click", closePlanDetails);
    document.getElementById("planDetailsModal").addEventListener("click", (e) => {
      if (e.target.id === "planDetailsModal") closePlanDetails();
    });
    document.getElementById("buySubscriptionBtn").addEventListener("click", () => {
      const plan = state.subscriptionPlans.find((item) => item.id === state.selectedPlanId);
      if (!plan) return;
      closePlanDetails();
      if (tg && typeof tg.openTelegramLink === "function") {
        tg.openTelegramLink(`https://t.me/TezSlayd_roBot?start=buy_subscription_${plan.id}`);
      } else {
        showToast(`${plan.name} uchun @TezSlayd_roBot chatini oching. Karta raqami va chek yuborish talab qilinadi.`);
      }
    });

    // Topic input & counter
    const topicInput = document.getElementById("topicInput");
    const charCounter = document.getElementById("charCounter");
    const topicError = document.getElementById("topicError");

    topicInput.addEventListener("input", () => {
      state.topic = topicInput.value;
      charCounter.textContent = `${state.topic.length} / 900`;
      if (state.topic.trim().length >= 3) {
        topicError.classList.add("hidden");
      }
    });

    // Sample topic chips
    document.getElementById("sampleChips").addEventListener("click", (e) => {
      const chip = e.target.closest(".chip-btn");
      if (!chip) return;
      topicInput.value = chip.dataset.topic || "";
      topicInput.dispatchEvent(new Event("input"));
    });

    // Step 1 -> Step 2
    document.getElementById("toStep2Btn").addEventListener("click", () => {
      const trimmed = topicInput.value.trim();
      if (trimmed.length < 3) {
        topicError.classList.remove("hidden");
        topicInput.focus();
        return;
      }
      state.topic = trimmed;
      document.getElementById("summaryTopicPreview").textContent = trimmed;
      setWizardStep(2);
    });

    // Step 2 -> Step 1
    document.getElementById("backToStep1Btn").addEventListener("click", () => setWizardStep(1));
    document.getElementById("editTopicBtn").addEventListener("click", () => setWizardStep(1));

    // Wizard template grid actions
    document.getElementById("wizardTemplateGrid").addEventListener("click", (e) => {
      const target = e.target.closest("[data-action]");
      if (!target) return;
      const id = target.dataset.id;
      if (target.dataset.action === "preview") openPreviewModal(id);
      if (target.dataset.action === "select") selectDesign(id, false);
    });

    // Catalog filter & actions
    document.getElementById("catalogFilterPills").addEventListener("click", (e) => {
      const pill = e.target.closest(".filter-pill");
      if (!pill) return;
      state.catalogFilter = pill.dataset.cat;
      document.querySelectorAll("#catalogFilterPills .filter-pill").forEach((p) => {
        p.classList.toggle("active", p === pill);
      });
      renderCatalogTemplates();
    });

    document.getElementById("catalogGrid").addEventListener("click", (e) => {
      const target = e.target.closest("[data-action]");
      if (!target) return;
      const id = target.dataset.id;
      if (target.dataset.action === "preview") openPreviewModal(id);
      if (target.dataset.action === "select") selectDesign(id, true);
    });

    // Slide count slider
    document.getElementById("slideCountSlider").addEventListener("input", (e) => {
      state.slideCount = Number(e.target.value);
      updateOrderSummary();
    });

    // Reset after generation
    document.getElementById("newPresentationBtn").addEventListener("click", () => {
      topicInput.value = "";
      state.topic = "";
      charCounter.textContent = "0 / 900";
      setWizardStep(1);
    });

    // Modal controls
    document.getElementById("closeModalBtn").addEventListener("click", closePreviewModal);
    document.getElementById("previewModal").addEventListener("click", (e) => {
      if (e.target.id === "previewModal") closePreviewModal();
    });

    document.getElementById("prevSlideBtn").addEventListener("click", () => {
      if (state.modalSlideIndex <= 0) return;
      state.modalSlideIndex -= 1;
      renderModalSlide();
    });

    document.getElementById("nextSlideBtn").addEventListener("click", () => {
      if (!state.modalDesign) return;
      const slideCount = state.modalDesign.preview_url && state.modalPreviewSlideCount
        ? state.modalPreviewSlideCount
        : (Array.isArray(state.modalDesign.slides) ? state.modalDesign.slides.length : 0);
      if (state.modalSlideIndex < slideCount - 1) {
        state.modalSlideIndex += 1;
        renderModalSlide();
      }
    });

    document.getElementById("confirmModalDesignBtn").addEventListener("click", () => {
      if (!state.modalDesign) return;
      const id = state.modalDesign.id;
      closePreviewModal();
      selectDesign(id, true);
    });

    // Balance top-up is created inside the Mini App; only the receipt is sent in chat.
    document.getElementById("createTopupBtn").addEventListener("click", createTopupRequest);
    document.getElementById("refreshAdminPaymentsBtn").addEventListener("click", loadAdminPayments);
    document.getElementById("refreshAdminOrdersBtn").addEventListener("click", loadAdminOrders);
    document.getElementById("adminOrderStatusFilter").addEventListener("change", loadAdminOrders);

    // Admin actions
    document.getElementById("savePricesBtn").addEventListener("click", async () => {
      const base = Number(document.getElementById("priceBaseInput").value);
      const extra = Number(document.getElementById("priceIncrementInput").value);
      try {
        const response = await fetch("/api/admin/pricing", {
          method: "PUT", headers: apiHeaders(),
          body: JSON.stringify({ base_price_uzs: base, extra_slide_uzs: extra })
        });
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.error || "Narxlarni saqlab bo‘lmadi.");
        state.pricing.basePrice = data.pricing.base_price_uzs;
        state.pricing.increment = data.pricing.extra_slide_uzs;
        state.pricing.configured = Boolean(data.pricing.configured);
        renderSlideCountOptions();
        updateOrderSummary();
        const generateButton = document.getElementById("startGenerateBtn");
        if (generateButton) generateButton.disabled = !tg || !tg.initData || !data.pricing.configured || state.userBlocked;
        showToast("Narxlar serverda saqlandi.");
      } catch (error) {
        showToast(error.message || "Narxlarni saqlashda xatolik.");
      }
    });

    document.getElementById("saveSubsBtn").addEventListener("click", () => {
      const plans = [
        ["standard", "planStandardSlides", "planStandardPrice", "planStandardMaxSlides", "planStandardDiscount"],
        ["pro", "planProSlides", "planProPrice", "planProMaxSlides", "planProDiscount"],
        ["max", "planMaxSlides", "planMaxPrice", "planMaxMaxSlides", "planMaxDiscount"]
      ];
      plans.forEach(([id, presentationsId, priceId, maxSlidesId, discountId]) => {
        const plan = state.subscriptionPlans.find((item) => item.id === id);
        if (!plan) return;
        plan.presentations = Math.max(1, Number(document.getElementById(presentationsId).value) || 1);
        plan.price = Math.max(0, Number(document.getElementById(priceId).value) || 0);
        plan.maxSlides = Math.max(1, Number(document.getElementById(maxSlidesId).value) || 1);
        plan.discount = Math.min(100, Math.max(0, Number(document.getElementById(discountId).value) || 0));
      });
      updateTariffPlans();
      showToast("Obuna tariflari saqlandi!");
    });

    document.getElementById("adminUserSearch").addEventListener("input", (e) => {
      loadAdminUsers(e.target.value);
    });

    document.getElementById("adminUsersList").addEventListener("click", (e) => {
      const detailsBtn = e.target.closest("[data-details-user-id]");
      if (detailsBtn) {
        openUserDetails(Number(detailsBtn.dataset.detailsUserId));
        return;
      }

      const btn = e.target.closest("[data-user-id]");
      if (!btn) return;
      const userId = Number(btn.dataset.userId);
      const user = state.users.find((u) => u.id === userId);
      if (!user) return;
      const nextBlocked = !user.blocked;
      fetch(`/api/admin/users/${userId}/block`, {
        method: "POST", headers: apiHeaders(),
        body: JSON.stringify({ blocked: nextBlocked })
      }).then(async (response) => {
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.error || "Foydalanuvchini yangilab bo‘lmadi.");
        showToast(`${user.name} ${nextBlocked ? "bloklandi" : "blokdan chiqarildi"}.`);
        loadAdminUsers(document.getElementById("adminUserSearch").value);
      }).catch((error) => showToast(error.message));
    });

    document.getElementById("closeUserDetailsBtn").addEventListener("click", closeUserDetails);
    document.getElementById("userDetailsModal").addEventListener("click", (e) => {
      if (e.target.id === "userDetailsModal") closeUserDetails();
    });

    async function changeSelectedUserBalance(direction) {
      const user = state.users.find((item) => item.id === state.selectedUserId);
      if (!user) return;
      const amount = Number(document.getElementById("userBalanceAmount").value);
      const reason = document.getElementById("userBalanceReason").value.trim();
      if (!Number.isSafeInteger(amount) || amount <= 0 || !reason) {
        showToast("To‘g‘ri summa va amal sababini kiriting.");
        return;
      }
      try {
        const response = await fetch(`/api/admin/users/${user.id}/balance`, {
          method: "POST", headers: apiHeaders(),
          body: JSON.stringify({ amount_uzs: amount, direction: direction === "add" ? "credit" : "debit", reason })
        });
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.error || "Balansni o‘zgartirib bo‘lmadi.");
        user.balance = data.balance_uzs;
        document.getElementById("userDetailsBalance").textContent = formatSom(user.balance);
        document.getElementById("userBalanceReason").value = "";
        await loadAdminUsers(document.getElementById("adminUserSearch").value);
        showToast(`Balans yangilandi: ${formatSom(user.balance)}`);
      } catch (error) {
        showToast(error.message || "Balansni o‘zgartirishda xatolik.");
      }
    }

    document.getElementById("addUserBalanceBtn").addEventListener("click", () => changeSelectedUserBalance("add"));
    document.getElementById("subtractUserBalanceBtn").addEventListener("click", () => changeSelectedUserBalance("subtract"));

    document.getElementById("saveUserSubscriptionBtn").addEventListener("click", () => {
      const user = state.users.find((item) => item.id === state.selectedUserId);
      const planId = document.getElementById("userSubscriptionPlan").value;
      if (!user) return;
      if (!planId) {
        user.subscription = null;
        showToast(`${user.name} obunasi bekor qilindi.`);
      } else {
        const plan = state.subscriptionPlans.find((item) => item.id === planId);
        if (!plan) return;
        const started = new Date();
        const expires = new Date(started);
        expires.setDate(expires.getDate() + 30);
        const dateOnly = (date) => date.toISOString().slice(0, 10);
        user.subscription = {
          planId,
          startedAt: dateOnly(started),
          expiresAt: dateOnly(expires),
          limit: plan.presentations,
          used: 0
        };
        showToast(`${user.name}ga ${plan.name} obunasi berildi.`);
      }
      openUserDetails(user.id);
      renderAdminUsers(document.getElementById("adminUserSearch").value);
    });
  }

  function init() {
    updateBalanceUI();
    reconcileSubscriptions();
    switchAdminPage("stats");
    renderSlideCountOptions();
    renderWizardTemplates();
    renderCatalogTemplates();
    updateOrderSummary();
    renderAdminDashboard();
    bindEvents();
    checkAdminAccess();
    loadMiniAppProfile();
    loadMiniAppConfig();
    fetchDesignCatalog();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
