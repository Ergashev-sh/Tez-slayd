(function () {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  if (tg) {
    tg.ready();
    tg.expand();
  }

  const DEFAULT_TEMPLATES = [
    {
      id: "academic-blue",
      name: "Akademik Ko‘k",
      category: "education",
      type: "html",
      themeClass: "theme-academic-blue",
      description: "Ilmiy ishlar, dars va ma’ruzalar uchun",
      slides: [
        { title: "Kirish va asosiy tushunchalar", body: "Mavzuning dolzarbligi, maqsadi va asosiy yo‘nalishlari tahlili." },
        { title: "Nazariy asoslar", body: "Asosiy qonuniyatlar, statistik ko‘rsatkichlar va ilmiy yondashuvlar." },
        { title: "Amaliy natijalar", body: "Tadqiqot davomida olingan asosiy xulosalar va taqqoslashlar." },
        { title: "Xulosa va tavsiyalar", body: "Kelgusidagi rivojlanish istiqbollari va amaliy takliflar." }
      ]
    },
    {
      id: "business-pro",
      name: "Biznes Pro",
      category: "business",
      type: "html",
      themeClass: "theme-business-pro",
      description: "Startap, hisobot va taqdimotlar uchun",
      slides: [
        { title: "Loyiha taqdimoti", body: "Muammo, yechim va bozor imkoniyatlarining qisqacha sharhi." },
        { title: "Biznes model", body: "Daromad manbalari, mijozlar segmenti va o‘sish strategiyasi." },
        { title: "Moliyaviy ko‘rsatkichlar", body: "Asosiy KPIlar va kutilayotgan iqtisodiy samaradorlik." },
        { title: "Yo‘l xaritasi", body: "Keyingi bosqichlar va jamoa oldidagi ustuvor vazifalar." }
      ]
    },
    {
      id: "minimalist-light",
      name: "Minimalist",
      category: "minimal",
      type: "html",
      themeClass: "theme-minimalist-light",
      description: "Toza, yorug‘ va tushunarli dizayn",
      slides: [
        { title: "Asosiy g‘oya", body: "Ortiqcha bezaklarsiz, faqat muhim faktlar va aniq tuzilma." },
        { title: "Asosiy bosqichlar", body: "Jarayonning ketma-ketligi va har bir bosqichning vazifasi." },
        { title: "Taqqoslama tahlil", body: "Samaradorlik mezonlari va ustunlik jihatlari." },
        { title: "Yakuniy xulosa", body: "Qisqa va lo‘nda asosiy fikrlar jamlanmasi." }
      ]
    },
    {
      id: "tech-cyan",
      name: "Texnologiya",
      category: "tech",
      type: "html",
      themeClass: "theme-tech-cyan",
      description: "IT, sun’iy intellekt va innovatsiyalar",
      slides: [
        { title: "Texnologik yechim", body: "Zamonaviy raqamli arxitektura va innovatsion yondashuv." },
        { title: "Ishlash mexanizmi", body: "Tizim komponentlari va ma’lumotlar almashinuvi jarayoni." },
        { title: "Afzalliklar va xavfsizlik", body: "Tezkorlik, ishonchlilik va miqyoslashuv imkoniyatlari." },
        { title: "Kelajak istiqbollari", body: "Yangi avlod texnologiyalarining amaliy tatbiqi." }
      ]
    },
    {
      id: "emerald-edu",
      name: "Ekologiya va Tabiat",
      category: "education",
      type: "html",
      themeClass: "theme-emerald-edu",
      description: "Tabiiy fanlar va ekologik loyihalar",
      slides: [
        { title: "Ekologik muvozanat", body: "Atrof-muhitni muhofaza qilish va barqaror rivojlanish." },
        { title: "Qayta tiklanuvchi manbalar", body: "Yashil energiya texnologiyalari va ularning samarasi." },
        { title: "Global va mahalliy tahlil", body: "Mintaqaviy ko‘rsatkichlar va ekologik tashabbuslar." },
        { title: "Barqaror kelajak", body: "Ekologik madaniyat va amaliy qadamlar." }
      ]
    },
    {
      id: "royal-indigo",
      name: "Strategiya Indigo",
      category: "business",
      type: "html",
      themeClass: "theme-royal-indigo",
      description: "Tahliliy hisobot va loyiha himoyasi",
      slides: [
        { title: "Strategik maqsad", body: "Uzoq muddatli rejalashtirish va asosiy yo‘nalishlar." },
        { title: "Tahlil va tadqiqot", body: "Bozor tendensiyalari va raqobat muhiti bahosi." },
        { title: "Amalga oshirish rejasi", body: "Resurslar taqsimoti va muddatlar nazorati." },
        { title: "Kutilayotgan natijalar", body: "Samaradorlik indikatorlari va yakuniy baho." }
      ]
    }
  ];

  const state = {
    balance: 25000,
    isAdmin: true,
    topic: "",
    designType: "html",
    selectedDesignId: "academic-blue",
    slideCount: 10,
    pricing: {
      baseSlides: 10,
      basePrice: 4000,
      increment: 500,
      maxSlides: 25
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
    templates: [...DEFAULT_TEMPLATES],
    catalogFilter: "all",
    modalDesign: null,
    modalSlideIndex: 0,
    selectedUserId: null,
    selectedPlanId: null,
    adminStats: {
      todaySlides: 342,
      todayRevenue: 1710000,
      monthlyUsers: 4820,
      activeSubs: 315
    },
    users: [
      { id: 1001, telegramId: "781234567", name: "Shoxrux Ergashev", username: "@shoxrux", phone: "+998 90 123 45 67", joined: "2026-09-12", balance: 45000, blocked: false, subscription: { planId: "pro", startedAt: "2026-11-20", expiresAt: "2026-12-20", limit: 15, used: 4 } },
      { id: 1002, telegramId: "782345678", name: "Dostonbek M.", username: "@dostonbek", phone: "+998 91 234 56 78", joined: "2026-10-03", balance: 12500, blocked: false, subscription: { planId: "standard", startedAt: "2026-11-10", expiresAt: "2026-12-10", limit: 10, used: 10 } },
      { id: 1003, telegramId: "783456789", name: "Madina Karimova", username: "@madina_k", phone: "+998 93 345 67 89", joined: "2026-10-18", balance: 30000, blocked: false, subscription: null },
      { id: 1004, telegramId: "784567890", name: "Azizbek T.", username: "@azizbek", phone: "+998 94 456 78 90", joined: "2026-11-05", balance: 5000, blocked: true, subscription: { planId: "max", startedAt: "2026-11-01", expiresAt: "2026-12-01", limit: 25, used: 8 } }
    ]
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
    return state.templates.find((t) => t.id === state.selectedDesignId) || state.templates[0];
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

    if (designNameEl && tpl) designNameEl.textContent = tpl.name;
    if (slideCountEl) slideCountEl.textContent = `${state.slideCount} ta slayd`;
    if (totalPriceEl) totalPriceEl.textContent = formatSom(price);
    if (genBtnLabel) genBtnLabel.textContent = `Taqdimot yaratish (${formatSom(price)})`;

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
    if (rangePrice) rangePrice.textContent = formatSom(price);
  }

  function renderTemplateCard(tpl) {
    const isSelected = tpl.id === state.selectedDesignId;
    return `
      <div class="tpl-card ${isSelected ? "selected" : ""}" data-id="${escapeHtml(tpl.id)}">
        <div class="tpl-thumb ${escapeHtml(tpl.themeClass)}" data-action="preview" data-id="${escapeHtml(tpl.id)}">
          <span class="mini-slide-badge">${tpl.type.toUpperCase()}</span>
          <div class="mini-slide-heading">${escapeHtml(tpl.name)}</div>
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
    grid.innerHTML = list.map(renderTemplateCard).join("");
  }

  function renderCatalogTemplates() {
    const grid = document.getElementById("catalogGrid");
    if (!grid) return;
    const list =
      state.catalogFilter === "all"
        ? state.templates
        : state.templates.filter((t) => t.category === state.catalogFilter);
    grid.innerHTML = list.map(renderTemplateCard).join("");
  }

  function openPreviewModal(designId) {
    const tpl = state.templates.find((t) => t.id === designId);
    if (!tpl) return;
    state.modalDesign = tpl;
    state.modalSlideIndex = 0;

    document.getElementById("modalDesignTitle").textContent = tpl.name;
    document.getElementById("modalDesignDesc").textContent = tpl.description;
    renderModalSlide();
    document.getElementById("previewModal").classList.remove("hidden");
  }

  function closePreviewModal() {
    document.getElementById("previewModal").classList.add("hidden");
    state.modalDesign = null;
  }

  function renderModalSlide() {
    const tpl = state.modalDesign;
    if (!tpl) return;
    const slides = tpl.slides || [];
    const current = slides[state.modalSlideIndex] || { title: tpl.name, body: tpl.description };
    const canvas = document.getElementById("modalSlideCanvas");
    canvas.className = `slide-preview-frame ${tpl.themeClass}`;
    canvas.innerHTML = `
      <div class="preview-slide-kicker">${escapeHtml(tpl.name)} • Slayd ${state.modalSlideIndex + 1}</div>
      <div class="preview-slide-title">${escapeHtml(current.title)}</div>
      <div class="preview-slide-body">${escapeHtml(current.body)}</div>
    `;
    document.getElementById("slideCounterLabel").textContent = `${state.modalSlideIndex + 1} / ${slides.length}`;
    document.getElementById("prevSlideBtn").disabled = state.modalSlideIndex === 0;
    document.getElementById("nextSlideBtn").disabled = state.modalSlideIndex >= slides.length - 1;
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

  function runGenerationSimulation(payload) {
    setWizardStep(3);
    const circle = document.getElementById("progressRingCircle");
    const percentText = document.getElementById("genPercentValue");
    const titleEl = document.getElementById("genStatusTitle");
    const subEl = document.getElementById("genStatusSub");
    const newBtn = document.getElementById("newPresentationBtn");
    const circumference = 2 * Math.PI * 62;

    newBtn.classList.add("hidden");
    titleEl.textContent = "Slaydlar generatsiya qilinmoqda...";
    subEl.textContent = "Iltimos, sahifani yopmang. Jarayon bir necha soniya davom etadi.";

    let percent = 0;
    const timer = setInterval(() => {
      percent += Math.floor(Math.random() * 14) + 9;
      if (percent >= 100) percent = 100;

      const offset = circumference - (percent / 100) * circumference;
      circle.style.strokeDashoffset = String(offset);
      percentText.textContent = `${percent}%`;

      document.querySelectorAll("#genStepsList .gen-step").forEach((stepEl) => {
        const threshold = Number(stepEl.dataset.threshold);
        stepEl.classList.remove("active", "done");
        if (percent >= threshold) {
          stepEl.classList.add("done");
        } else if (percent >= threshold - 30) {
          stepEl.classList.add("active");
        }
      });

      if (percent >= 100) {
        clearInterval(timer);
        titleEl.textContent = "Taqdimot tayyor!";
        subEl.textContent = "Fayl Telegram bot chatiga muvaffaqiyatli yuborildi.";
        newBtn.classList.remove("hidden");
        showToast("Taqdimot Telegram bot chatiga yuborildi!");

        if (tg && typeof tg.sendData === "function") {
          try {
            tg.sendData(JSON.stringify(payload));
          } catch (err) {
            console.warn("Telegram sendData:", err);
          }
        }
      }
    }, 450);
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

  async function checkAdminAccess() {
    const adminHeaderBtn = document.getElementById("adminHeaderBtn");
    const adminNavBtn = document.getElementById("adminNavBtn");

    if (state.isAdmin) {
      adminHeaderBtn.classList.remove("hidden");
      adminNavBtn.classList.remove("hidden");
    }

    if (tg && tg.initData) {
      try {
        const res = await fetch("/api/admin/me", {
          headers: { "X-Telegram-Init-Data": tg.initData }
        });
        if (res.ok) {
          const data = await res.json();
          state.isAdmin = Boolean(data.is_admin);
          adminHeaderBtn.classList.toggle("hidden", !state.isAdmin);
          adminNavBtn.classList.toggle("hidden", !state.isAdmin);
        }
      } catch (_) {
        // Offline / local preview fallback
      }
    }
  }

  async function fetchDesignCatalog() {
    try {
      const res = await fetch("/api/design-catalog");
      if (!res.ok) return;
      const data = await res.json();
      if (Array.isArray(data.templates) && data.templates.length > 0) {
        state.templates = data.templates.map((tpl) => ({ ...tpl, type: "html" }));
        renderWizardTemplates();
        renderCatalogTemplates();
        updateOrderSummary();
      }
    } catch (_) {
      // Fallback to built-in catalog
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

    // Start generation
    document.getElementById("startGenerateBtn").addEventListener("click", () => {
      const tpl = getSelectedTemplate();
      const price = getSlidePrice(state.slideCount);
      reconcileSubscriptions();
      const subscribedUser = state.users.find((user) => getSubscriptionStatus(user).active);
      const subscriptionStatus = subscribedUser ? getSubscriptionStatus(subscribedUser) : null;
      const subscribedPlan = subscribedUser?.subscription
        ? state.subscriptionPlans.find((plan) => plan.id === subscribedUser.subscription.planId)
        : null;
      const subscriptionDiscount = subscribedPlan?.discount || 0;
      const paymentPrice =
        subscriptionStatus?.discounted
          ? Math.round(price * (100 - subscriptionDiscount) / 100)
          : subscribedUser
            ? 0
            : price;

      if (state.balance < paymentPrice) {
        showToast("Balans yetarli emas! Iltimos, hisobingizni to‘ldiring.");
        switchPage("balance");
        return;
      }

      if (subscribedUser && !subscriptionStatus.discounted) {
        subscribedUser.subscription.used += 1;
        showToast(`${subscribedUser.subscription?.planId || "Obuna"} limiti hisobidan taqdimot yaratildi.`);
      } else if (subscribedUser?.subscription && subscriptionStatus.discounted) {
        state.balance -= paymentPrice;
        showToast(`Limit tugagan • ${subscriptionDiscount}% chegirma bilan ${formatSom(paymentPrice)} yechildi.`);
      } else {
        state.balance -= price;
      }
      state.adminStats.todaySlides += state.slideCount;
      state.adminStats.todayRevenue += paymentPrice;
      updateBalanceUI();
      renderAdminDashboard();

      const payload = {
        action: "create_presentation",
        topic: state.topic,
        design_type: tpl.type,
        design_id: tpl.id,
        design_name: tpl.name,
        slides_count: state.slideCount,
        price_uzs: paymentPrice
      };

      runGenerationSimulation(payload);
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
      if (state.modalSlideIndex > 0) {
        state.modalSlideIndex -= 1;
        renderModalSlide();
      }
    });

    document.getElementById("nextSlideBtn").addEventListener("click", () => {
      if (state.modalDesign && state.modalSlideIndex < state.modalDesign.slides.length - 1) {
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

    // Topup via Telegram
    document.getElementById("topupTelegramBtn").addEventListener("click", () => {
      if (tg && typeof tg.openTelegramLink === "function") {
        tg.openTelegramLink("https://t.me/TezSlayd_roBot?start=topup");
      } else {
        showToast("Balansni to‘ldirish uchun @TezSlayd_roBot chatiga o‘ting.");
      }
    });

    // Admin actions
    document.getElementById("savePricesBtn").addEventListener("click", () => {
      state.pricing.basePrice = Math.max(0, Number(document.getElementById("priceBaseInput").value) || 0);
      state.pricing.increment = Math.max(0, Number(document.getElementById("priceIncrementInput").value) || 0);
      renderSlideCountOptions();
      updateOrderSummary();
      showToast("Slayd narxlari yangilandi!");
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
      renderAdminUsers(e.target.value);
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
      user.blocked = !user.blocked;
      renderAdminUsers(document.getElementById("adminUserSearch").value);
      showToast(`${user.name} ${user.blocked ? "bloklandi" : "blokdan chiqarildi"}.`);
    });

    document.getElementById("closeUserDetailsBtn").addEventListener("click", closeUserDetails);
    document.getElementById("userDetailsModal").addEventListener("click", (e) => {
      if (e.target.id === "userDetailsModal") closeUserDetails();
    });

    function changeSelectedUserBalance(direction) {
      const user = state.users.find((item) => item.id === state.selectedUserId);
      if (!user) return;
      const amount = Math.max(0, Number(document.getElementById("userBalanceAmount").value) || 0);
      if (amount <= 0) {
        showToast("Balans miqdorini kiriting.");
        return;
      }
      if (direction === "subtract" && amount > user.balance) {
        showToast("Ayiriladigan summa balansdan katta.");
        return;
      }
      user.balance += direction === "add" ? amount : -amount;
      document.getElementById("userDetailsBalance").textContent = formatSom(user.balance);
      renderAdminUsers(document.getElementById("adminUserSearch").value);
      showToast(`Balans ${direction === "add" ? "to‘ldirildi" : "ayirildi"}: ${formatSom(amount)}`);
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
    fetchDesignCatalog();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
