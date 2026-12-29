/* HanYuDict Frontend SPA v2 (Guided Learning, Pinyin Search, Security Sanitizer, Quick Quiz) */

const STROKE_MAP = {
  "1": "一",
  "2": "丨",
  "3": "丿",
  "4": "丶",
  "5": "乙",
};

const FONT_MODES = [
  { label: "A", size: "16px", title: "标准字号" },
  { label: "A+", size: "18px", title: "舒适阅读字号" },
  { label: "A++", size: "20px", title: "大字护眼字号" },
];

const SAFE_DICT_TAGS = new Set(["P", "BR", "I", "B", "A", "DIV", "SPAN", "STRONG", "EM"]);

const state = {
  activeView: "dict",
  searchMode: "dict",
  category: "",
  lastSearchData: null,
  activeDictTab: 0,
  strokeSeq: "",
  cardsSubTab: "review",
  cards: [],
  dueCount: 0,
  masteredCount: 0,
  totalCount: 0,
  allTags: [],
  reviewTag: "",
  reviewIndex: 0,
  bulkMode: false,
  selectedIds: new Set(),
  batchParsed: [],
  authRequired: false,
  authenticated: true,
  currentAudio: null,
  suggestIndex: -1,
  suggestReqId: 0,
  searchReqId: 0,
  cancelSuggest: null,
  activeLevel: "lv2",
  guidedData: null,
  guidedPackIdx: 0,
  fontModeIdx: 0,
  quizState: null,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function sanitizeDictHtml(rawHtml) {
  const doc = new DOMParser().parseFromString(`<div>${rawHtml || ""}</div>`, "text/html");
  const root = doc.body.firstElementChild;
  if (!root) return "";

  const walk = (node) => {
    for (const child of Array.from(node.childNodes)) {
      if (child.nodeType === Node.TEXT_NODE) continue;
      if (child.nodeType !== Node.ELEMENT_NODE) {
        child.remove();
        continue;
      }
      const tag = child.tagName.toUpperCase();
      if (!SAFE_DICT_TAGS.has(tag)) {
        const span = doc.createElement("span");
        span.textContent = child.textContent || "";
        child.replaceWith(span);
        continue;
      }
      for (const attr of Array.from(child.attributes)) {
        const name = attr.name.toLowerCase();
        if (name === "class" && /^[a-z0-9 _-]+$/i.test(attr.value)) continue;
        child.removeAttribute(attr.name);
      }
      walk(child);
    }
  };
  walk(root);
  return root.innerHTML;
}

function debounce(fn, ms) {
  let timer = null;
  const wrapped = (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
  wrapped.cancel = () => {
    clearTimeout(timer);
    timer = null;
  };
  return wrapped;
}

let toastTimer = null;
function showToast(msg, duration = 2600) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), duration);
}

let pendingSlowCalls = 0;
async function apiFetch(url, options = {}) {
  const opts = {
    credentials: "same-origin",
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    },
    ...options,
  };
  let slowTimer = null;
  let showedWake = false;
  slowTimer = setTimeout(() => {
    showedWake = true;
    pendingSlowCalls++;
    $("wakeBanner").classList.remove("hidden");
  }, 1400);

  try {
    const res = await fetch(url, opts);
    if (res.status === 401) {
      state.authRequired = true;
      state.authenticated = false;
      showAuthOverlay();
      throw new Error("需要访问密码解锁");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `请求失败 (${res.status})`);
    }
    return data;
  } finally {
    clearTimeout(slowTimer);
    if (showedWake) {
      pendingSlowCalls = Math.max(0, pendingSlowCalls - 1);
      if (pendingSlowCalls === 0) {
        $("wakeBanner").classList.add("hidden");
      }
    }
  }
}

/* ==================== Theme, Font Size, Onboarding & History ==================== */

function initThemeAndPrefs() {
  const savedTheme = localStorage.getItem("hanyudict_theme");
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  const theme = savedTheme || (prefersDark ? "dark" : "light");
  document.documentElement.setAttribute("data-theme", theme);
  $("themeToggleBtn").textContent = theme === "dark" ? "☀" : "◐";

  const savedFontIdx = Number(localStorage.getItem("hanyudict_font_idx") || "0");
  applyFontMode(Number.isFinite(savedFontIdx) ? savedFontIdx : 0);

  const savedLevel = localStorage.getItem("hanyudict_level") || "lv2";
  if (["lv1", "lv2", "lv3", "lv4"].includes(savedLevel)) {
    state.activeLevel = savedLevel;
  }

  if (localStorage.getItem("hanyudict_onboarding_seen") !== "1") {
    $("onboardingStrip").classList.remove("hidden");
  }
  renderRecentHistory();
}

function toggleTheme() {
  const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  const next = cur === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("hanyudict_theme", next);
  $("themeToggleBtn").textContent = next === "dark" ? "☀" : "◐";
}

function applyFontMode(idx) {
  const safeIdx = ((idx % FONT_MODES.length) + FONT_MODES.length) % FONT_MODES.length;
  state.fontModeIdx = safeIdx;
  const mode = FONT_MODES[safeIdx];
  document.documentElement.style.setProperty("--dict-font-size", mode.size);
  $("fontSizeBtn").textContent = mode.label;
  $("fontSizeBtn").title = `${mode.title}（点击切换）`;
  localStorage.setItem("hanyudict_font_idx", String(safeIdx));
}

function getRecentHistory() {
  try {
    const arr = JSON.parse(localStorage.getItem("hanyudict_recent") || "[]");
    return Array.isArray(arr) ? arr.slice(0, 8) : [];
  } catch {
    return [];
  }
}

function pushRecentHistory(term) {
  const clean = String(term || "").trim();
  if (!clean || clean.length > 20) return;
  const list = getRecentHistory().filter((x) => x !== clean);
  list.unshift(clean);
  localStorage.setItem("hanyudict_recent", JSON.stringify(list.slice(0, 8)));
  renderRecentHistory();
}

function renderRecentHistory() {
  const list = getRecentHistory();
  const wrap = $("recentHistoryWrap");
  const chips = $("recentHistoryChips");
  if (!list.length) {
    wrap.classList.add("hidden");
    chips.innerHTML = "";
    return;
  }
  wrap.classList.remove("hidden");
  chips.innerHTML = list
    .map((w) => `<button type="button" class="chip" data-q="${escapeHtml(w)}">${escapeHtml(w)}</button>`)
    .join("");
}

/* ==================== Auth ==================== */

function showAuthOverlay(errorMsg = "") {
  $("authOverlay").classList.remove("hidden");
  const errEl = $("authErrorMsg");
  if (errorMsg) {
    errEl.textContent = errorMsg;
    errEl.classList.remove("hidden");
  } else {
    errEl.classList.add("hidden");
  }
  setTimeout(() => $("authPasswordInput").focus(), 40);
}

function hideAuthOverlay() {
  $("authOverlay").classList.add("hidden");
  $("authPasswordInput").value = "";
  $("authErrorMsg").classList.add("hidden");
}

async function checkAuthOnBoot() {
  try {
    const res = await fetch("/api/auth", { credentials: "same-origin" });
    const data = await res.json();
    state.authRequired = Boolean(data.authRequired);
    state.authenticated = Boolean(data.authenticated);
    if (state.authRequired) {
      $("authSettingsSection").classList.remove("hidden");
    }
    if (state.authRequired && !state.authenticated) {
      showAuthOverlay();
      return false;
    }
    return true;
  } catch {
    return true;
  }
}

/* ==================== Audio / TTS ==================== */

function speakWithWebSpeech(text) {
  if (!("speechSynthesis" in window)) {
    showToast("当前浏览器不支持离线语音合成");
    return;
  }
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = "zh-CN";
  utter.rate = state.guidedData?.current?.speechRate || 0.92;
  const voices = window.speechSynthesis.getVoices();
  const zhVoice = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("zh"));
  if (zhVoice) utter.voice = zhVoice;
  window.speechSynthesis.speak(utter);
}

function playPronunciation(text, voice = "female") {
  const clean = String(text || "").trim();
  if (!clean) return;
  if (state.currentAudio) {
    state.currentAudio.pause();
    state.currentAudio = null;
  }
  const url = `/api/tts?text=${encodeURIComponent(clean)}&voice=${encodeURIComponent(voice)}`;
  const audio = new Audio(url);
  state.currentAudio = audio;
  let fallbackTriggered = false;
  const triggerFallback = () => {
    if (fallbackTriggered) return;
    fallbackTriggered = true;
    speakWithWebSpeech(clean);
  };
  audio.addEventListener("error", triggerFallback, { once: true });
  audio.play().catch(triggerFallback);
}

/* ==================== Guided Learning Levels ==================== */

async function loadGuidedLevel(levelId = state.activeLevel) {
  state.activeLevel = levelId;
  localStorage.setItem("hanyudict_level", levelId);
  document.querySelectorAll("#guidedLevelBar .cat-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.level === levelId);
  });
  try {
    const data = await apiFetch(`/api/zh/guided?level=${encodeURIComponent(levelId)}`);
    state.guidedData = data;
    state.guidedPackIdx = 0;
    renderGuidedHomeCard();
    if (state.lastSearchData && !$("dictResultArea").classList.contains("hidden")) {
      sortGroupsByActiveLevel(state.lastSearchData);
      state.activeDictTab = 0;
      renderSearchResult(state.lastSearchData);
    }
  } catch (err) {
    $("guidedLevelDesc").textContent = `引导路线加载提示：${err.message}`;
  }
}

function sortGroupsByActiveLevel(data) {
  const priority = state.guidedData?.current?.priorityDicts || [];
  if (!priority.length || !Array.isArray(data?.groups)) return;
  const prioMap = new Map(priority.map((name, idx) => [name, idx]));
  data.groups.sort((a, b) => {
    const pa = prioMap.has(a.dict_source) ? prioMap.get(a.dict_source) : 999;
    const pb = prioMap.has(b.dict_source) ? prioMap.get(b.dict_source) : 999;
    if (pa !== pb) return pa - pb;
    return 0;
  });
}

function renderGuidedHomeCard() {
  const cur = state.guidedData?.current;
  if (!cur) return;
  $("guidedLevelDesc").textContent = `${cur.audience}｜${cur.summary}`;
  const packs = cur.dailyPacks || [];
  if (!packs.length) return;
  const pack = packs[state.guidedPackIdx % packs.length];
  $("guidedPackTitle").textContent = pack.title;
  $("guidedPackGoal").textContent = pack.goal;
  $("guidedSwitchPackBtn").classList.toggle("hidden", packs.length <= 1);
  $("guidedBatchSaveBtn").textContent = `+ 整组收进研习卡 (${pack.items.length} 张)`;

  $("guidedPackGrid").innerHTML = pack.items
    .map(
      (it) => `
      <button type="button" class="guided-item" data-jump-guided="${escapeHtml(it.term)}">
        <div class="guided-item-top">
          <strong>${escapeHtml(it.term)}</strong>
          <span class="ipa">${escapeHtml(it.reading)}</span>
        </div>
        <div class="guided-item-bridge">${escapeHtml(it.origin_meaning)} → <b>${escapeHtml(it.modern_meaning)}</b></div>
        ${it.tip ? `<div class="guided-item-tip">💡 ${escapeHtml(it.tip)}</div>` : ""}
      </button>`
    )
    .join("");
}

async function saveActiveGuidedPack() {
  const cur = state.guidedData?.current;
  const packs = cur?.dailyPacks || [];
  if (!packs.length) return;
  const pack = packs[state.guidedPackIdx % packs.length];
  try {
    const res = await apiFetch("/api/cards/batch", {
      method: "POST",
      body: JSON.stringify({ cards: pack.items, duplicateMode: "skip" }),
    });
    showToast(`已将「${pack.title}」导入：新增 ${res.inserted} 张（已有跳过 ${res.skipped} 张）`);
    await refreshCards();
  } catch (err) {
    showToast(`导入引导卡包失败：${err.message}`);
  }
}

/* ==================== View Navigation ==================== */

function switchView(view) {
  state.activeView = view;
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  ["dict", "stroke", "topics", "cards"].forEach((v) => {
    $(`view-${v}`).classList.toggle("hidden", v !== view);
  });
  if (view === "cards") {
    refreshCards();
  }
}

function goHomeReset() {
  switchView("dict");
  $("dictSearchInput").value = "";
  $("dictClearBtn").classList.add("hidden");
  $("dictSuggestList").classList.add("hidden");
  $("dictSuggestList").innerHTML = "";
  $("dictResultArea").classList.add("hidden");
  $("dictResultArea").innerHTML = "";
  $("dictEmptyState").classList.remove("hidden");
  state.lastSearchData = null;
  renderRecentHistory();
}

/* ==================== Dictionary Lookup ==================== */

function setCategory(cat, trigger = true) {
  state.category = cat || "";
  document.querySelectorAll("#catFilterBar .cat-pill").forEach((btn) => {
    btn.classList.toggle("active", (btn.dataset.cat || "") === state.category);
  });
  if (!trigger) return;
  const q = $("dictSearchInput").value.trim();
  if (q && !$("dictResultArea").classList.contains("hidden")) {
    performSearch(q);
  }
}

function setSearchMode(mode, trigger = true) {
  state.searchMode = mode === "fulltext" ? "fulltext" : "dict";
  $("modeDictBtn").classList.toggle("active", state.searchMode === "dict");
  $("modeFulltextBtn").classList.toggle("active", state.searchMode === "fulltext");
  if (!trigger) return;
  const q = $("dictSearchInput").value.trim();
  if (q && !$("dictResultArea").classList.contains("hidden")) {
    performSearch(q);
  }
}

async function fetchSuggestions(query) {
  const q = query.trim();
  const listEl = $("dictSuggestList");
  if (!q || state.searchMode === "fulltext") {
    listEl.classList.add("hidden");
    listEl.innerHTML = "";
    return;
  }
  const reqId = ++state.suggestReqId;
  try {
    const data = await apiFetch(`/api/zh/suggest?q=${encodeURIComponent(q)}&limit=10`);
    const items = data.suggestions || [];
    if (reqId !== state.suggestReqId || !items.length || $("dictSearchInput").value.trim() !== q) {
      if (reqId === state.suggestReqId) {
        listEl.classList.add("hidden");
        listEl.innerHTML = "";
      }
      return;
    }
    state.suggestIndex = -1;
    listEl.innerHTML = items
      .map(
        (it, idx) => `
        <button type="button" class="suggest-item" role="option" data-word="${escapeHtml(it.word)}" data-idx="${idx}">
          <span><strong>${escapeHtml(it.word)}</strong>${it.word_simp && it.word_simp !== it.word ? ` <small class="muted">(${escapeHtml(it.word_simp)})</small>` : ""}</span>
          <span class="muted">${escapeHtml(it.pinyin || "")}</span>
        </button>`
      )
      .join("");
    listEl.classList.remove("hidden");
  } catch {
    listEl.classList.add("hidden");
  }
}

async function performSearch(rawQuery) {
  const q = String(rawQuery || "").trim();
  state.suggestReqId += 1;
  const reqId = ++state.searchReqId;
  if (state.cancelSuggest) state.cancelSuggest();
  if (!q) {
    goHomeReset();
    return;
  }
  $("dictSearchInput").value = q;
  $("dictClearBtn").classList.remove("hidden");
  $("dictSuggestList").classList.add("hidden");
  $("dictSuggestList").innerHTML = "";
  $("dictEmptyState").classList.add("hidden");

  const area = $("dictResultArea");
  area.classList.remove("hidden");
  area.innerHTML = `<div class="dict-panel muted">正在检索 28 部汉语辞书「${escapeHtml(q)}」...</div>`;

  try {
    const url = `/api/zh/search?q=${encodeURIComponent(q)}&category=${encodeURIComponent(state.category)}&mode=${encodeURIComponent(state.searchMode)}&limit=36`;
    const data = await apiFetch(url);
    if (reqId !== state.searchReqId) return;
    sortGroupsByActiveLevel(data);
    state.lastSearchData = data;
    state.activeDictTab = 0;
    if (data.query && data.groups?.length) {
      pushRecentHistory(data.query);
    }
    renderSearchResult(data);
  } catch (err) {
    if (reqId !== state.searchReqId) return;
    area.innerHTML = `<div class="notice-banner">检索失败：${escapeHtml(err.message)}</div>`;
  }
}

function getBestReading(data) {
  if (data.charMeta && data.charMeta.pinyin) return data.charMeta.pinyin;
  for (const g of data.groups || []) {
    for (const e of g.entries || []) {
      if (e.pinyin) return e.pinyin;
    }
  }
  return "";
}

function renderCharMetaHtml(m) {
  if (!m) return "";
  const cells = [
    m.pinyin ? ["汉语拼音", m.pinyin] : null,
    m.zhuyin ? ["注音符号", m.zhuyin] : null,
    m.radical ? ["部首", m.radical] : null,
    m.strokes ? ["总笔画", `${m.strokes} 画`] : null,
    m.stroke_seq ? ["笔顺编号", `${m.stroke_seq} (${Array.from(m.stroke_seq).map((d) => STROKE_MAP[d] || d).join("")})`] : null,
    m.unicode_hex ? ["Unicode", `U+${m.unicode_hex.toUpperCase()}`] : null,
    m.gbk_hex ? ["GBK", m.gbk_hex.toUpperCase()] : null,
    m.zhengma ? ["郑码", m.zhengma] : null,
  ].filter(Boolean);
  if (!cells.length) return "";
  return `<div class="char-meta-card">${cells
    .map(([k, v]) => `<div class="meta-item"><small>${escapeHtml(k)}</small><strong>${escapeHtml(v)}</strong></div>`)
    .join("")}</div>`;
}

function renderWordFamilyHtml(family, curChar) {
  if (!family || !family.members?.length) return "";
  return `
    <div class="family-card">
      <div class="family-head">
        <div>
          <span class="topic-tag">同声旁字族串学 · 「${escapeHtml(family.root)}」(${escapeHtml(family.root_pinyin)})</span>
          <span class="muted" style="margin-left:8px;">${escapeHtml(family.core_sense)}</span>
        </div>
        <button type="button" class="tiny-btn" id="batchSaveFamilyBtn">+ 整族批量制卡 (${family.members.length}字)</button>
      </div>
      <div class="family-grid">
        ${family.members
          .map(
            (m) => `
          <button type="button" class="family-cell ${m.char === curChar ? "current" : ""}" data-jump-word="${escapeHtml(m.char)}">
            <strong>${escapeHtml(m.char)}</strong> <span class="muted">${escapeHtml(m.pinyin)}</span>
            <small>${escapeHtml(m.note)}</small>
          </button>`
          )
          .join("")}
      </div>
    </div>`;
}

function renderSearchResult(data) {
  const area = $("dictResultArea");
  if (!data.ready) {
    area.innerHTML = `<div class="notice-banner">辞书索引尚未就绪，请检查系统状态。</div>`;
    return;
  }

  const q = data.query;
  const reading = getBestReading(data);
  const existing = data.existingCard;
  const simpNote =
    data.querySimp && data.querySimp !== q
      ? `<span class="ipa">简体互搜：${escapeHtml(data.querySimp)}</span>`
      : "";

  const pinyinBanner =
    data.pinyinMatches?.length > 1
      ? `<div class="pinyin-banner">
          <span class="muted">拼音「${escapeHtml(data.rawQuery || q)}」匹配到：</span>
          ${data.pinyinMatches
            .slice(0, 10)
            .map(
              (pm) => `<button type="button" class="chip" data-jump-word="${escapeHtml(pm.word)}">${escapeHtml(pm.word)} <small class="muted">${escapeHtml(pm.pinyin || "")}</small></button>`
            )
            .join("")}
        </div>`
      : "";

  const bannerHtml = `
    <div class="word-banner">
      <div>
        <h1 class="word-heading">${escapeHtml(q)}</h1>
        <div class="phonetic-row">
          ${reading ? `<span class="ipa">${escapeHtml(reading)}</span>` : ""}
          ${simpNote}
          <button type="button" class="audio-btn" data-speak="${escapeHtml(q)}" data-voice="female">🔊 女声朗读</button>
          <button type="button" class="audio-btn" data-speak="${escapeHtml(q)}" data-voice="male">🔊 男声朗读</button>
        </div>
      </div>
      <button type="button" id="bannerMakeCardBtn" class="make-card-btn ${existing ? "saved" : ""}">
        ${existing ? "✓ 已制卡 · 查看/编辑" : "+ 制作为研习卡"}
      </button>
    </div>
  `;

  const metaHtml = renderCharMetaHtml(data.charMeta);
  const familyHtml = renderWordFamilyHtml(data.wordFamily, q);

  if (state.searchMode === "fulltext") {
    const ft = data.fulltextMatches || [];
    if (!ft.length) {
      area.innerHTML = `${bannerHtml}${metaHtml}<div class="dict-panel muted">全文检索未找到包含「${escapeHtml(q)}」的出处或释义条目（提示：全文检索需至少 1 个汉字，3 字以上走三元组精确匹配）。</div>`;
      return;
    }
    const itemsHtml = ft
      .map(
        (e) => `
        <article class="dict-panel" style="margin-bottom:10px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
            <div>
              <button type="button" class="chip" data-jump-word="${escapeHtml(e.word)}" style="font-weight:700;font-size:15px;">${escapeHtml(e.word)}</button>
              ${e.pinyin ? `<span class="ipa" style="margin-left:6px;">${escapeHtml(e.pinyin)}</span>` : ""}
            </div>
            <span class="tag-pill">${escapeHtml(e.dict_source)}</span>
          </div>
          <div class="dict-html">${sanitizeDictHtml(e.definition)}</div>
        </article>`
      )
      .join("");
    area.innerHTML = `${bannerHtml}${metaHtml}<p class="muted" style="margin:0 0 10px;">共匹配 ${ft.length} 条相关典故 / 全文出处（点击词头跳转完整词条）：</p>${itemsHtml}`;
    return;
  }

  const groups = data.groups || [];
  let dictBodyHtml = "";
  if (groups.length) {
    if (state.activeDictTab >= groups.length) state.activeDictTab = 0;
    const tabsHtml = `<div class="dict-tabs" id="dictSourceTabs">${groups
      .map(
        (g, i) => `
        <button type="button" class="dict-tab ${i === state.activeDictTab ? "active" : ""}" data-tab-idx="${i}">
          ${escapeHtml(g.dict_source)} (${g.entries.length})
        </button>`
      )
      .join("")}</div>`;
    dictBodyHtml = `${tabsHtml}<div id="dictActivePanel" class="dict-panel">${renderGroupEntries(groups[state.activeDictTab])}</div>`;
  } else {
    dictBodyHtml = `<div class="notice-banner">未精确收录「${escapeHtml(q)}」${state.category ? "（当前分类筛选下）" : ""}。可查看下方关联词条或切换「全文出处检索」。</div>`;
  }

  const relatedHtml = [
    renderRelatedSection("同词头拓展词条", data.prefixMatches || []),
    renderRelatedSection("包含该字词的相关词条 / 成语", data.containsMatches || []),
  ].join("");

  area.innerHTML = `${pinyinBanner}${bannerHtml}${metaHtml}${familyHtml}${dictBodyHtml}${relatedHtml}`;
}

function renderGroupEntries(group) {
  if (!group || !group.entries.length) return "";
  return group.entries
    .map((e, idx) => {
      const header =
        group.entries.length > 1 || e.word !== state.lastSearchData?.query
          ? `<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
              <strong style="font-size:18px;font-family:'Songti SC',serif;">${escapeHtml(e.word)}</strong>
              ${e.pinyin ? `<span class="ipa">${escapeHtml(e.pinyin)}</span>` : ""}
            </div>`
          : "";
      const sep = idx > 0 ? `<hr style="border:0;border-top:1px dashed var(--border);margin:14px 0;">` : "";
      return `${sep}${header}<div class="dict-html">${sanitizeDictHtml(e.definition)}</div>`;
    })
    .join("");
}

function renderRelatedSection(title, items) {
  if (!items || !items.length) return "";
  return `
    <div class="related-box">
      <h3>${escapeHtml(title)} (${items.length})</h3>
      <div class="related-list">
        ${items
          .map(
            (it) => `
          <button type="button" class="related-item" data-jump-word="${escapeHtml(it.word)}">
            <strong>${escapeHtml(it.word)}</strong>
            <span>${escapeHtml(it.pinyin || "点击查词")}</span>
          </button>`
          )
          .join("")}
      </div>
    </div>`;
}

/* ==================== 5-Stroke Picker ==================== */

function renderStrokeDisplay() {
  const seq = state.strokeSeq;
  if (!seq) {
    $("strokeSeqVisual").textContent = "请点击下方笔画";
    $("strokeSeqDigits").textContent = "";
    $("strokeResultArea").innerHTML = `<div class="dict-panel muted">点击上面任意笔画（如 撇 3 → 横 1 → 折 5），立即联想匹配汉字。</div>`;
    return;
  }
  $("strokeSeqVisual").textContent = Array.from(seq).map((d) => STROKE_MAP[d] || d).join("");
  $("strokeSeqDigits").textContent = `编码：${seq}（已输入 ${seq.length} 笔）`;
  fetchStrokeMatches(seq);
}

async function fetchStrokeMatches(seq) {
  const area = $("strokeResultArea");
  area.innerHTML = `<div class="dict-panel muted">正在检索五笔画编码 ${escapeHtml(seq)} ...</div>`;
  try {
    const data = await apiFetch(`/api/zh/stroke?seq=${encodeURIComponent(seq)}&limit=48`);
    const exact = data.exact || [];
    const prefix = data.prefix || [];
    if (!exact.length && !prefix.length) {
      area.innerHTML = `<div class="notice-banner">未找到笔顺以「${escapeHtml(seq)}」开头的汉字，可点击「退一笔」调整。</div>`;
      return;
    }
    const renderGrid = (list) =>
      `<div class="char-grid">${list
        .map(
          (c) => `
          <button type="button" class="char-cell" data-stroke-char="${escapeHtml(c.char)}">
            <span class="hanzi">${escapeHtml(c.char)}</span>
            <span class="meta">${escapeHtml(c.pinyin || "")} ${c.stroke_count}画${c.radical ? ` · ${escapeHtml(c.radical)}` : ""}</span>
          </button>`
        )
        .join("")}</div>`;

    let html = "";
    if (exact.length) {
      html += `<div class="dict-panel" style="margin-bottom:12px;"><h3 style="margin:0 0 10px;font-size:14px;">笔顺完全匹配 (${exact.length})</h3>${renderGrid(exact)}</div>`;
    }
    if (prefix.length) {
      html += `<div class="dict-panel"><h3 style="margin:0 0 10px;font-size:14px;">同笔顺拓展汉字 (${prefix.length})</h3>${renderGrid(prefix)}</div>`;
    }
    area.innerHTML = html;
  } catch (err) {
    area.innerHTML = `<div class="notice-banner">检字失败：${escapeHtml(err.message)}</div>`;
  }
}

/* ==================== HanCards Review, Quick Quiz & Library ==================== */

async function refreshCards() {
  try {
    const data = await apiFetch("/api/cards");
    state.cards = data.cards || [];
    state.dueCount = data.dueCount ?? 0;
    state.masteredCount = data.masteredCount ?? 0;
    state.totalCount = data.totalCount ?? state.cards.length;
    state.allTags = data.tags || [];
    updateDueBadges();
    renderTagSelectors();
    renderReviewStage();
    renderCardsLibrary();
    if (state.cardsSubTab === "quiz") {
      renderQuizStage();
    }
  } catch (err) {
    showToast(`加载研习卡片失败：${err.message}`);
  }
}

function updateDueBadges() {
  const badge = $("dueBadge");
  if (state.dueCount > 0) {
    badge.textContent = String(state.dueCount);
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }
  $("subDueCount").textContent = state.dueCount > 0 ? `(${state.dueCount})` : "";
  $("cardsSummaryStats").innerHTML = `共 <strong>${state.totalCount}</strong> 张 · 今日待复习 <strong>${state.dueCount}</strong> 张 · 已掌握 <strong>${state.masteredCount}</strong> 张`;
}

function parseTagsList(raw) {
  return String(raw || "")
    .split(/[,，]/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function renderTagSelectors() {
  const nowSec = Math.floor(Date.now() / 1000);
  const dueCards = state.cards.filter((c) => Number(c.next_review_at) <= nowSec);
  const counts = {};
  for (const c of dueCards) {
    for (const t of parseTagsList(c.tags)) {
      counts[t] = (counts[t] || 0) + 1;
    }
  }

  const bar = $("reviewTagBar");
  const tagsHtml = state.allTags
    .map((t) => {
      const n = counts[t] || 0;
      return `<button type="button" class="cat-pill ${state.reviewTag === t ? "active" : ""}" data-rtag="${escapeHtml(t)}">${escapeHtml(t)}${n ? ` (${n})` : ""}</button>`;
    })
    .join("");
  bar.innerHTML = `<button type="button" class="cat-pill ${!state.reviewTag ? "active" : ""}" data-rtag="">全部待复习 (${dueCards.length})</button>${tagsHtml}`;

  const sel = $("cardTagSelect");
  const curVal = sel.value;
  sel.innerHTML = `<option value="">全部标签</option>${state.allTags
    .map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`)
    .join("")}`;
  if (state.allTags.includes(curVal)) sel.value = curVal;
}

function getDueQueue() {
  const nowSec = Math.floor(Date.now() / 1000);
  return state.cards.filter((c) => {
    if (Number(c.next_review_at) > nowSec) return false;
    if (state.reviewTag) {
      return parseTagsList(c.tags).includes(state.reviewTag);
    }
    return true;
  });
}

function renderReviewStage() {
  const stage = $("reviewStage");
  const queue = getDueQueue();
  if (!queue.length) {
    stage.innerHTML = `
      <div class="dict-panel" style="text-align:center;padding:34px 20px;">
        <p style="font-size:20px;font-weight:700;margin:0 0 8px;">今日待复习已清空</p>
        <p class="muted" style="margin-bottom:16px;">去「字词研读」选择适合程度的每日引导卡片，或切换到「趣味小测」检验近期掌握。</p>
        <div style="display:flex;justify-content:center;gap:10px;flex-wrap:wrap;">
          <button type="button" class="primary-btn" id="emptyGoDictBtn">去选词研读</button>
          <button type="button" class="ghost-btn" id="emptyNewCardBtn">+ 新建卡片</button>
        </div>
      </div>`;
    return;
  }

  if (state.reviewIndex >= queue.length) state.reviewIndex = 0;
  const card = queue[state.reviewIndex];
  const tags = parseTagsList(card.tags);
  const nextDaysGood = Math.max(1, Number(card.interval_days || 0) === 0 ? 1 : Number(card.interval_days) === 1 ? 6 : Math.round(Number(card.interval_days) * Number(card.ease_factor || 2.5)));

  stage.innerHTML = `
    <div class="review-progress">当前队列第 ${state.reviewIndex + 1} / ${queue.length} 张 · 已复习 ${card.review_count || 0} 次 · 当前间隔 ${card.interval_days || 0} 天</div>
    <div class="flip-scene">
      <div class="flip-card" id="activeFlipCard" tabindex="0" role="button" aria-label="点击翻转卡片">
        <div class="card-face card-front">
          <h2 class="card-word-xl">${escapeHtml(card.term)}</h2>
          ${card.reading ? `<span class="ipa">${escapeHtml(card.reading)}</span>` : ""}
          <div style="display:flex;gap:8px;justify-content:center;">
            <button type="button" class="audio-btn" data-speak="${escapeHtml(card.term)}" data-voice="female">🔊 女声</button>
            <button type="button" class="audio-btn" data-speak="${escapeHtml(card.term)}" data-voice="male">🔊 男声</button>
          </div>
          ${tags.length ? `<div class="card-tags">${tags.map((t) => `<span class="tag-pill">${escapeHtml(t)}</span>`).join("")}</div>` : ""}
          <div class="flip-hint">点击卡片任意空白处（或按空格）翻转查看「造字本义 → 现代义」</div>
        </div>
        <div class="card-face card-back">
          <div class="back-header">
            <div>
              <strong style="font-size:20px;font-family:'Songti SC',serif;">${escapeHtml(card.term)}</strong>
              ${card.reading ? `<span class="ipa" style="margin-left:6px;">${escapeHtml(card.reading)}</span>` : ""}
            </div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="tiny-btn" data-speak="${escapeHtml(card.term)}" data-voice="female">🔊</button>
              <button type="button" class="tiny-btn" id="reviewEditCardBtn">✏ 编辑</button>
            </div>
          </div>
          <div class="bridge-box">
            <div class="bridge-col">
              <small>造字本义 / 出处</small>
              <p>${escapeHtml(card.origin_meaning || "—")}</p>
            </div>
            <div class="bridge-arrow">→</div>
            <div class="bridge-col new">
              <small>现代义 / 辨析</small>
              <p>${escapeHtml(card.modern_meaning || "—")}</p>
            </div>
          </div>
          ${card.mnemonic ? `<div class="mnemonic-box"><strong>记忆提示 / 联想</strong>${escapeHtml(card.mnemonic)}</div>` : ""}
          ${card.example ? `<div class="example-box">例：${escapeHtml(card.example)}</div>` : ""}
        </div>
      </div>
    </div>
    <div class="review-actions" data-card-id="${card.id}">
      <button type="button" class="rate-btn again" data-rate="again">
        忘了（重来）<small>1 分钟后重现</small>
      </button>
      <button type="button" class="rate-btn hard" data-rate="hard">
        模糊（加固）<small>约 ${Math.max(1, Math.round(Number(card.interval_days || 1) * 1.2))} 天后</small>
      </button>
      <button type="button" class="rate-btn good" data-rate="good">
        记住了<small>${nextDaysGood} 天后复习</small>
      </button>
    </div>
  `;
}

async function submitReview(cardId, rating, silent = false) {
  try {
    await apiFetch(`/api/cards/${cardId}/review`, {
      method: "POST",
      body: JSON.stringify({ rating }),
    });
    if (!silent) {
      const hints = { again: "已安排 1 分钟后再巩固", hard: "已缩短复习间隔", good: "掌握加深，已推迟下次复习" };
      showToast(hints[rating] || "已记录复习进度");
    }
    await refreshCards();
  } catch (err) {
    showToast(`提交失败：${err.message}`);
  }
}

/* ==================== 3-Choice Quick Quiz ==================== */

function buildNextQuizQuestion(excludeId = null) {
  const pool = state.cards.filter((c) => c.origin_meaning && c.modern_meaning);
  if (pool.length < 3) return null;
  const due = pool.filter((c) => Number(c.next_review_at) <= Math.floor(Date.now() / 1000) && c.id !== excludeId);
  const candidates = due.length ? due : pool.filter((c) => c.id !== excludeId);
  const target = candidates[Math.floor(Math.random() * candidates.length)] || pool[0];
  const distractors = pool
    .filter((c) => c.id !== target.id)
    .sort(() => Math.random() - 0.5)
    .slice(0, 2);

  const askModern = Math.random() < 0.5;
  const options = [target, ...distractors]
    .sort(() => Math.random() - 0.5)
    .map((c) => ({
      id: c.id,
      label: askModern ? c.modern_meaning : `${c.term}${c.reading ? ` (${c.reading})` : ""}`,
      isTarget: c.id === target.id,
    }));

  return {
    card: target,
    askModern,
    prompt: askModern
      ? `「${target.term}」（本义：${target.origin_meaning}）在现代最贴切的含义是？`
      : `本义 / 出处为「${target.origin_meaning}」，现代指「${target.modern_meaning}」的是哪一个词？`,
    options,
    answeredId: null,
  };
}

function renderQuizStage() {
  const stage = $("quizStage");
  if (state.cards.length < 3) {
    stage.innerHTML = `<div class="dict-panel muted" style="text-align:center;">研习卡满 3 张即可开启随堂 3 选 1 小测！</div>`;
    return;
  }
  if (!state.quizState) {
    state.quizState = buildNextQuizQuestion();
  }
  const q = state.quizState;
  if (!q) {
    stage.innerHTML = `<div class="dict-panel muted">暂无可测验卡片。</div>`;
    return;
  }

  const answered = q.answeredId !== null;
  const card = q.card;
  stage.innerHTML = `
    <div class="quiz-stage">
      <div class="quiz-card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span class="topic-tag">趣味随堂 3 选 1</span>
          ${q.askModern ? `<button type="button" class="tiny-btn" data-speak="${escapeHtml(card.term)}" data-voice="female">🔊 听发音</button>` : ""}
        </div>
        <div class="quiz-prompt">${escapeHtml(q.prompt)}</div>
        <div class="quiz-options">
          ${q.options
            .map((opt, idx) => {
              let cls = "";
              if (answered) {
                if (opt.isTarget) cls = "correct";
                else if (opt.id === q.answeredId) cls = "wrong";
              }
              return `
                <button type="button" class="quiz-opt ${cls}" data-quiz-opt="${opt.id}" ${answered ? "disabled" : ""}>
                  <span>${idx + 1}. ${escapeHtml(opt.label)}</span>
                  ${answered && opt.isTarget ? "<span>✓ 正确答案</span>" : ""}
                </button>`;
            })
            .join("")}
        </div>
        ${
          answered
            ? `<div class="quiz-feedback">
                <div class="tile-bridge" style="margin-bottom:8px;"><strong>${escapeHtml(card.term)}</strong>（${escapeHtml(card.reading || "—")}）：${escapeHtml(card.origin_meaning)} → <b>${escapeHtml(card.modern_meaning)}</b></div>
                ${card.mnemonic ? `<div class="mnemonic-box" style="margin-bottom:8px;"><strong>记忆提示</strong>${escapeHtml(card.mnemonic)}</div>` : ""}
                <div style="display:flex;justify-content:flex-end;gap:8px;">
                  <button type="button" class="ghost-btn" id="quizLookupBtn">查完整辞书</button>
                  <button type="button" class="primary-btn" id="quizNextBtn">下一题 →</button>
                </div>
              </div>`
            : `<div style="margin-top:12px;text-align:right;"><button type="button" class="tiny-btn" id="quizNextBtn">跳过换一题</button></div>`
        }
      </div>
    </div>`;
}

function getFilteredLibraryCards() {
  const nowSec = Math.floor(Date.now() / 1000);
  const q = $("cardSearchInput").value.trim().toLowerCase();
  const status = $("cardStatusSelect").value;
  const tag = $("cardTagSelect").value.trim().toLowerCase();

  return state.cards.filter((c) => {
    const isDue = Number(c.next_review_at) <= nowSec;
    if (status === "due" && !isDue) return false;
    if (status === "mastered" && !(Number(c.interval_days) >= 6 && !isDue)) return false;
    if (tag && !parseTagsList(c.tags).map((x) => x.toLowerCase()).includes(tag)) return false;
    if (q) {
      const hay = `${c.term} ${c.reading} ${c.origin_meaning} ${c.modern_meaning} ${c.mnemonic} ${c.tags}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderCardsLibrary() {
  const list = getFilteredLibraryCards();
  const grid = $("cardsGrid");
  const nowSec = Math.floor(Date.now() / 1000);

  if (!list.length) {
    grid.innerHTML = `<div class="dict-panel muted" style="grid-column:1/-1;text-align:center;">没有匹配的研习卡片，请调整筛选条件或新建卡片。</div>`;
    updateBulkCounter();
    return;
  }

  grid.innerHTML = list
    .map((c) => {
      const selected = state.selectedIds.has(c.id);
      const isDue = Number(c.next_review_at) <= nowSec;
      const dueLabel = isDue ? "今日待复习" : `${c.interval_days}天后`;
      const tags = parseTagsList(c.tags);
      return `
        <article class="card-tile ${selected ? "selected" : ""}" data-id="${c.id}">
          <div class="tile-top">
            <div class="tile-title-row">
              ${state.bulkMode ? `<input type="checkbox" class="tile-check" data-check-id="${c.id}" ${selected ? "checked" : ""}>` : ""}
              <h3 class="tile-word">${escapeHtml(c.term)}</h3>
              ${c.reading ? `<span class="ipa">${escapeHtml(c.reading)}</span>` : ""}
            </div>
            <button type="button" class="tiny-btn" data-speak="${escapeHtml(c.term)}" data-voice="female">🔊</button>
          </div>
          <div class="tile-bridge">${escapeHtml(c.origin_meaning)} → <b>${escapeHtml(c.modern_meaning)}</b></div>
          ${c.mnemonic ? `<div class="tile-mnemonic">💡 ${escapeHtml(c.mnemonic)}</div>` : ""}
          ${tags.length ? `<div class="card-tags" style="justify-content:flex-start;">${tags.map((t) => `<span class="tag-pill">${escapeHtml(t)}</span>`).join("")}</div>` : ""}
          <div class="tile-foot">
            <span>${dueLabel} · 复习 ${c.review_count || 0} 次</span>
            <div class="tile-btns">
              <button type="button" class="tiny-btn" data-lookup-term="${escapeHtml(c.term)}">查词</button>
              <button type="button" class="tiny-btn" data-edit-id="${c.id}">编辑</button>
              <button type="button" class="tiny-btn del" data-del-id="${c.id}">删除</button>
            </div>
          </div>
        </article>`;
    })
    .join("");
  updateBulkCounter();
}

function updateBulkCounter() {
  $("bulkActionBar").classList.toggle("hidden", !state.bulkMode);
  $("toggleBulkModeBtn").textContent = state.bulkMode ? "✕ 退出批量整理" : "☑ 批量整理";
  $("bulkSelectedCount").textContent = `已选 ${state.selectedIds.size} 张`;
}

async function runBulkAction(action, tag = "") {
  const ids = Array.from(state.selectedIds);
  if (!ids.length) {
    showToast("请先勾选至少一张卡片");
    return;
  }
  try {
    const res = await apiFetch("/api/cards/bulk", {
      method: "POST",
      body: JSON.stringify({ ids, action, tag }),
    });
    showToast(`批量操作完成：影响 ${res.affected} 张卡片`);
    state.selectedIds.clear();
    await refreshCards();
  } catch (err) {
    showToast(`批量操作失败：${err.message}`);
  }
}

/* ==================== Smart Card Modal & 3-Field Auto-Parse ==================== */

function stripHtmlForRef(htmlStr) {
  const tmp = document.createElement("div");
  tmp.innerHTML = htmlStr || "";
  return (tmp.textContent || "").replace(/\s+/g, " ").trim();
}

function extractExampleCandidate(plainText) {
  const m = plainText.match(/(?:《[^》]{1,20}》[^。；！]{2,40}[。；]|(?:如|例|示例)[：:]\s*[^。；\n]{4,50}[。；]?)/);
  return m ? m[0].trim() : "";
}

function extractSmartCardDraft(data) {
  const groups = data.groups || [];
  const activeGroup = groups[state.activeDictTab] || groups[0];
  const refText = activeGroup?.entries?.[0] ? stripHtmlForRef(activeGroup.entries[0].definition).slice(0, 420) : "";

  let origin = "";
  let modern = "";
  let example = "";

  // Prefer etymology/classical dicts for origin_meaning
  const originGroup = groups.find((g) => ["说文解字", "汉字基因字典", "古汉语常用字字典", "康熙字典", "中国诗词典故词典"].includes(g.dict_source)) || activeGroup;
  if (originGroup?.entries?.[0]) {
    const txt = stripHtmlForRef(originGroup.entries[0].definition);
    const taggedOrigin = txt.match(/(?:【(?:本义|出处|字源|字解)】|本义[：:])\s*([^。；\n]{3,90})/);
    origin = (taggedOrigin ? taggedOrigin[1] : txt.split(/[。；\n]/)[0]).slice(0, 110).trim();
  }

  // Prefer modern/idiom dicts for modern_meaning
  const modernGroup = groups.find((g) => ["现代汉语词典V3", "现代汉语词典", "高级汉语成语词典", "中华成语词典", "超级新华字典"].includes(g.dict_source)) || activeGroup;
  if (modernGroup?.entries?.[0]) {
    const txt = stripHtmlForRef(modernGroup.entries[0].definition);
    const taggedMod = txt.match(/(?:【释义】|引申[为指]?[：:]?|[①1][\s.、]*)\s*([^。；\n]{3,90})/);
    const cand = (taggedMod ? taggedMod[1] : txt.split(/[。；\n]/).slice(originGroup === modernGroup ? 1 : 0, 2).join("；")).slice(0, 110).trim();
    if (cand && cand !== origin) {
      modern = cand;
    }
  }

  for (const g of groups) {
    if (!g.entries?.[0]) continue;
    const ex = extractExampleCandidate(stripHtmlForRef(g.entries[0].definition));
    if (ex) {
      example = ex;
      break;
    }
  }

  const catTagMap = { etymology: "字源", idiom: "成语", history: "文史", base: "" };
  const defaultTags = activeGroup ? catTagMap[activeGroup.category] || "" : "";

  return {
    term: data.query,
    reading: getBestReading(data),
    refText,
    origin,
    modern,
    example,
    defaultTags,
  };
}

function openCardModal(card = null, dictSeed = null) {
  $("cardEditId").value = card ? String(card.id) : "";
  $("cardModalTitle").textContent = card ? `编辑研习卡 · ${card.term}` : "制作为汉语研习卡 · 本义 → 今义";
  $("cardTermInput").value = card ? card.term : dictSeed?.term || "";
  $("cardReadingInput").value = card ? card.reading || "" : dictSeed?.reading || "";
  $("cardOriginInput").value = card ? card.origin_meaning || "" : dictSeed?.origin || "";
  $("cardModernInput").value = card ? card.modern_meaning || "" : dictSeed?.modern || "";
  $("cardMnemonicInput").value = card ? card.mnemonic || "" : "";
  $("cardExampleInput").value = card ? card.example || "" : dictSeed?.example || "";
  $("cardTagsInput").value = card ? card.tags || "" : dictSeed?.defaultTags || "";

  const refBox = $("cardDictRefBox");
  const refPlain = dictSeed?.refText || "";
  if (refPlain) {
    $("cardDictRefText").textContent = refPlain;
    const ex = dictSeed?.example || extractExampleCandidate(refPlain);
    $("fillExFromRefBtn").classList.toggle("hidden", !ex);
    $("fillExFromRefBtn").dataset.ex = ex;
    $("cardAutoFillNote").classList.toggle("hidden", !(!card && (dictSeed?.origin || dictSeed?.modern)));
    refBox.classList.remove("hidden");
  } else {
    refBox.classList.add("hidden");
    $("cardAutoFillNote").classList.add("hidden");
    $("cardDictRefText").textContent = "";
  }

  $("cardModal").classList.remove("hidden");
  setTimeout(() => ($("cardOriginInput").value ? $("cardMnemonicInput") : $("cardOriginInput")).focus(), 40);
}

function closeCardModal() {
  $("cardModal").classList.add("hidden");
}

function openMakeCardFromCurrentLookup() {
  const data = state.lastSearchData;
  if (!data || !data.query) return;
  if (data.existingCard) {
    openCardModal(data.existingCard);
    return;
  }
  openCardModal(null, extractSmartCardDraft(data));
}

/* ==================== Smart Batch Paste Parser ==================== */

function looksLikePinyin(str) {
  return /^[a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜüńňǹê̄ếê̌ề\s·\-0-9]+$/.test(str.trim());
}

function parseBatchText(raw, defaultTagsRaw) {
  const lines = String(raw || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  const parsed = [];

  for (const line of lines) {
    if (/^\|?[\s:-]+\|/.test(line) && !/[\u4e00-\u9fffA-Za-z0-9]/.test(line)) continue;
    if (/^\|?\s*字词/.test(line) && line.includes("本义")) continue;

    let item = null;
    if (line.includes("|")) {
      let cells = line.split("|").map((c) => c.trim());
      if (line.startsWith("|") && cells[0] === "") cells.shift();
      if (line.endsWith("|") && cells[cells.length - 1] === "") cells.pop();
      if (cells.length >= 3 && cells[0]) {
        if (cells.length >= 6 && looksLikePinyin(cells[1])) {
          item = {
            term: cells[0],
            reading: cells[1],
            origin_meaning: cells[2],
            modern_meaning: cells[3],
            mnemonic: cells[4] || "",
            example: cells[6] || "",
            tags: cells[5] || "",
          };
        } else if (cells.length >= 6) {
          item = {
            term: cells[0],
            reading: "",
            origin_meaning: cells[1],
            modern_meaning: cells[2],
            mnemonic: cells[3] || "",
            example: cells[4] || "",
            tags: cells[5] || "",
          };
        } else if (cells.length === 5) {
          item = {
            term: cells[0],
            reading: "",
            origin_meaning: cells[1],
            modern_meaning: cells[2],
            mnemonic: cells[3] || "",
            example: "",
            tags: cells[4] || "",
          };
        } else if (cells.length === 4) {
          item = {
            term: cells[0],
            reading: "",
            origin_meaning: cells[1],
            modern_meaning: cells[2],
            mnemonic: cells[3] || "",
            example: "",
            tags: "",
          };
        } else {
          item = {
            term: cells[0],
            reading: "",
            origin_meaning: cells[1],
            modern_meaning: cells[2],
            mnemonic: "",
            example: "",
            tags: "",
          };
        }
      }
    } else if (line.includes("→") || line.includes("->")) {
      const [mainPart, mnemonicPart = ""] = line.split(/[|｜]/, 2);
      const slashIdx = mainPart.indexOf("/");
      if (slashIdx > 0) {
        const term = mainPart.slice(0, slashIdx).trim();
        const rest = mainPart.slice(slashIdx + 1).trim();
        const arrowParts = rest.split(/→|->/);
        if (term && arrowParts.length >= 2) {
          const origin = arrowParts[0].replace(/^(?:造字)?本义[：:]\s*/, "").trim();
          const modern = arrowParts.slice(1).join("→").replace(/^(?:今义|现代义)[：:]\s*/, "").trim();
          item = {
            term,
            reading: "",
            origin_meaning: origin,
            modern_meaning: modern,
            mnemonic: mnemonicPart.trim(),
            example: "",
            tags: "",
          };
        }
      }
    } else if (line.includes("\t")) {
      const cols = line.split("\t").map((c) => c.trim());
      if (cols.length >= 3 && cols[0]) {
        item = {
          term: cols[0],
          reading: "",
          origin_meaning: cols[1],
          modern_meaning: cols[2],
          mnemonic: cols[3] || "",
          example: "",
          tags: cols[4] || "",
        };
      }
    }

    if (item && item.term && (item.origin_meaning || item.modern_meaning)) {
      const extraTags = parseTagsList(defaultTagsRaw);
      const ownTags = parseTagsList(item.tags);
      item.tags = Array.from(new Set([...ownTags, ...extraTags])).join(", ");
      parsed.push(item);
    }
  }
  return parsed;
}

function updateBatchPreview() {
  const raw = $("batchPasteInput").value;
  const defTags = $("batchDefaultTagsInput").value;
  const parsed = parseBatchText(raw, defTags);
  state.batchParsed = parsed;

  const wrap = $("batchPreviewWrap");
  const btn = $("submitBatchBtn");
  btn.disabled = parsed.length === 0;
  btn.textContent = `导入 ${parsed.length} 张研习卡`;

  if (!parsed.length) {
    wrap.classList.add("hidden");
    $("batchPreviewList").innerHTML = "";
    return;
  }

  wrap.classList.remove("hidden");
  $("batchPreviewCount").textContent = `已解析 ${parsed.length} 张研习卡预览（保存时自动从辞书补全拼音）`;
  $("batchPreviewList").innerHTML = parsed
    .slice(0, 20)
    .map(
      (c) => `
      <div class="batch-preview-item">
        <strong>${escapeHtml(c.term)}</strong>：${escapeHtml(c.origin_meaning)} → ${escapeHtml(c.modern_meaning)}
        ${c.tags ? ` <span class="tag-pill">${escapeHtml(c.tags)}</span>` : ""}
      </div>`
    )
    .join("");
}

/* ==================== Settings & Export / Import ==================== */

async function openSettingsModal() {
  $("settingsModal").classList.remove("hidden");
  const box = $("systemStatusBox");
  box.textContent = "正在检测辞书与数据库状态...";
  try {
    const h = await apiFetch("/api/health");
    const errWarn = h.cardsInitError ? `<p class="error-text" style="margin-top:6px;">卡片库提示：${escapeHtml(h.cardsInitError)}</p>` : "";
    box.innerHTML = `
      <div><strong>辞书引擎：</strong>${escapeHtml(h.dictEngine)}（${h.ready ? "已就绪" : "未编译"} · 共 ${Number(h.entryCount || 0).toLocaleString()} 条目 · ${Number(h.charMetaCount || 0).toLocaleString()} 汉字字元 · 库体积 ${h.dbSizeMB ?? 0} MB）</div>
      <div style="margin-top:4px;"><strong>微卡片存储：</strong>${escapeHtml(h.cardsBackend)} · 语音：${escapeHtml(h.ttsEngine)} · 访问锁：${h.authRequired ? "已开启" : "免密"}</div>
      ${errWarn}
    `;
  } catch (err) {
    box.textContent = `状态获取失败：${err.message}`;
  }
}

/* ==================== Wire Events ==================== */

function bindEvents() {
  $("brandHomeBtn").addEventListener("click", goHomeReset);
  $("brandHomeBtn").addEventListener("keydown", (e) => {
    if (e.key === "Enter") goHomeReset();
  });

  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  $("fontSizeBtn").addEventListener("click", () => {
    applyFontMode(state.fontModeIdx + 1);
    showToast(`已切换为：${FONT_MODES[state.fontModeIdx].title}`);
  });
  $("themeToggleBtn").addEventListener("click", toggleTheme);
  $("settingsBtn").addEventListener("click", openSettingsModal);
  $("closeSettingsBtn").addEventListener("click", () => $("settingsModal").classList.add("hidden"));

  $("dismissOnboardingBtn").addEventListener("click", () => {
    $("onboardingStrip").classList.add("hidden");
    localStorage.setItem("hanyudict_onboarding_seen", "1");
  });

  $("guidedLevelBar").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-level]");
    if (btn) loadGuidedLevel(btn.dataset.level);
  });
  $("guidedSwitchPackBtn").addEventListener("click", () => {
    state.guidedPackIdx += 1;
    renderGuidedHomeCard();
  });
  $("guidedBatchSaveBtn").addEventListener("click", saveActiveGuidedPack);
  $("guidedPackGrid").addEventListener("click", (e) => {
    const item = e.target.closest("[data-jump-guided]");
    if (item) {
      setCategory("", false);
      setSearchMode("dict", false);
      performSearch(item.dataset.jumpGuided);
    }
  });

  // Auth form
  $("authForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const pwd = $("authPasswordInput").value;
    try {
      const res = await fetch("/api/auth", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: pwd }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAuthOverlay(data.error || "密码错误");
        return;
      }
      state.authenticated = true;
      hideAuthOverlay();
      loadGuidedLevel(state.activeLevel);
      refreshCards();
      showToast("解锁成功");
    } catch (err) {
      showAuthOverlay(err.message);
    }
  });

  $("logoutBtn").addEventListener("click", async () => {
    await fetch("/api/auth", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "logout" }),
    });
    $("settingsModal").classList.add("hidden");
    showAuthOverlay();
  });

  // Search box & suggest
  const input = $("dictSearchInput");
  const debouncedSuggest = debounce((val) => fetchSuggestions(val), 180);
  state.cancelSuggest = debouncedSuggest.cancel;
  input.addEventListener("input", () => {
    const val = input.value;
    $("dictClearBtn").classList.toggle("hidden", !val.trim());
    debouncedSuggest(val);
  });
  input.addEventListener("keydown", (e) => {
    const items = Array.from(document.querySelectorAll("#dictSuggestList .suggest-item"));
    if (!items.length || $("dictSuggestList").classList.contains("hidden")) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      state.suggestIndex = (state.suggestIndex + 1) % items.length;
      items.forEach((el, i) => el.classList.toggle("active", i === state.suggestIndex));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      state.suggestIndex = (state.suggestIndex - 1 + items.length) % items.length;
      items.forEach((el, i) => el.classList.toggle("active", i === state.suggestIndex));
    } else if (e.key === "Enter" && state.suggestIndex >= 0) {
      e.preventDefault();
      const targetWord = items[state.suggestIndex]?.dataset.word;
      if (targetWord) performSearch(targetWord);
    }
  });
  $("dictClearBtn").addEventListener("click", goHomeReset);
  $("dictSearchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    performSearch(input.value);
  });
  $("dictSuggestList").addEventListener("click", (e) => {
    const btn = e.target.closest(".suggest-item");
    if (btn?.dataset.word) performSearch(btn.dataset.word);
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".search-card")) {
      $("dictSuggestList").classList.add("hidden");
    }
  });

  $("catFilterBar").addEventListener("click", (e) => {
    const btn = e.target.closest(".cat-pill");
    if (btn) setCategory(btn.dataset.cat || "");
  });
  $("modeDictBtn").addEventListener("click", () => setSearchMode("dict"));
  $("modeFulltextBtn").addEventListener("click", () => setSearchMode("fulltext"));

  $("dictSampleChips").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-q]");
    if (chip) performSearch(chip.dataset.q);
  });
  $("recentHistoryChips").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-q]");
    if (chip) performSearch(chip.dataset.q);
  });

  // Delegated interactions in search result area
  $("dictResultArea").addEventListener("click", async (e) => {
    const audioBtn = e.target.closest("[data-speak]");
    if (audioBtn) {
      playPronunciation(audioBtn.dataset.speak, audioBtn.dataset.voice || "female");
      return;
    }
    if (e.target.closest("#bannerMakeCardBtn")) {
      openMakeCardFromCurrentLookup();
      return;
    }
    if (e.target.closest("#batchSaveFamilyBtn") && state.lastSearchData?.wordFamily) {
      const fam = state.lastSearchData.wordFamily;
      const cardsPayload = fam.members.map((m) => ({
        term: m.char,
        reading: m.pinyin,
        origin_meaning: `${fam.root}字族：${fam.core_sense}`,
        modern_meaning: m.note,
        mnemonic: `同声旁「${fam.root}」同源串联记忆`,
        tags: `字源, 字族, ${fam.root}字族`,
      }));
      try {
        const res = await apiFetch("/api/cards/batch", {
          method: "POST",
          body: JSON.stringify({ cards: cardsPayload, duplicateMode: "skip" }),
        });
        showToast(`「${fam.root}」字族已收录：新增 ${res.inserted} 张（跳过 ${res.skipped} 张）`);
        await refreshCards();
      } catch (err) {
        showToast(`字族制卡失败：${err.message}`);
      }
      return;
    }
    const tabBtn = e.target.closest(".dict-tab");
    if (tabBtn && state.lastSearchData?.groups) {
      state.activeDictTab = Number(tabBtn.dataset.tabIdx) || 0;
      document.querySelectorAll("#dictSourceTabs .dict-tab").forEach((b, idx) => {
        b.classList.toggle("active", idx === state.activeDictTab);
      });
      const panel = $("dictActivePanel");
      if (panel) panel.innerHTML = renderGroupEntries(state.lastSearchData.groups[state.activeDictTab]);
      return;
    }
    const jumpBtn = e.target.closest("[data-jump-word]");
    if (jumpBtn) {
      setSearchMode("dict", false);
      performSearch(jumpBtn.dataset.jumpWord);
      return;
    }
    const dictLink = e.target.closest(".dict-html a");
    if (dictLink) {
      e.preventDefault();
      const target = dictLink.textContent.replace(/[「」『』《》〈〉()（）]/g, "").trim();
      if (target) {
        setSearchMode("dict", false);
        performSearch(target);
      }
    }
  });

  // 5-Stroke picker events
  document.querySelectorAll(".stroke-key").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (state.strokeSeq.length >= 25) return;
      state.strokeSeq += btn.dataset.stroke;
      renderStrokeDisplay();
    });
  });
  $("strokeBackBtn").addEventListener("click", () => {
    state.strokeSeq = state.strokeSeq.slice(0, -1);
    renderStrokeDisplay();
  });
  $("strokeClearBtn").addEventListener("click", () => {
    state.strokeSeq = "";
    renderStrokeDisplay();
  });
  $("strokeDemoBtn").addEventListener("click", () => {
    state.strokeSeq = "31511234";
    renderStrokeDisplay();
  });
  $("strokeResultArea").addEventListener("click", (e) => {
    const cell = e.target.closest("[data-stroke-char]");
    if (cell) {
      switchView("dict");
      setCategory("", false);
      setSearchMode("dict", false);
      performSearch(cell.dataset.strokeChar);
    }
  });

  // Topics quick jumps
  $("view-topics").addEventListener("click", (e) => {
    const dBtn = e.target.closest("[data-jump-dict]");
    if (dBtn) {
      switchView("dict");
      setCategory(dBtn.dataset.cat || "", false);
      setSearchMode("dict", false);
      performSearch(dBtn.dataset.jumpDict);
      return;
    }
    const fBtn = e.target.closest("[data-jump-ft]");
    if (fBtn) {
      switchView("dict");
      setCategory("", false);
      setSearchMode("fulltext", false);
      performSearch(fBtn.dataset.jumpFt);
    }
  });

  // Cards sub-tabs & controls
  const setCardsSubTab = (sub) => {
    state.cardsSubTab = sub;
    $("subReviewBtn").classList.toggle("active", sub === "review");
    $("subQuizBtn").classList.toggle("active", sub === "quiz");
    $("subListBtn").classList.toggle("active", sub === "list");
    $("cardsReviewPane").classList.toggle("hidden", sub !== "review");
    $("cardsQuizPane").classList.toggle("hidden", sub !== "quiz");
    $("cardsListPane").classList.toggle("hidden", sub !== "list");
    if (sub === "quiz") {
      state.quizState = buildNextQuizQuestion();
      renderQuizStage();
    } else if (sub === "list") {
      renderCardsLibrary();
    }
  };
  $("subReviewBtn").addEventListener("click", () => setCardsSubTab("review"));
  $("subQuizBtn").addEventListener("click", () => setCardsSubTab("quiz"));
  $("subListBtn").addEventListener("click", () => setCardsSubTab("list"));

  $("reviewTagBar").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-rtag]");
    if (!btn) return;
    state.reviewTag = btn.dataset.rtag || "";
    state.reviewIndex = 0;
    renderTagSelectors();
    renderReviewStage();
  });

  $("reviewStage").addEventListener("click", (e) => {
    if (e.target.closest("#emptyGoDictBtn")) {
      switchView("dict");
      return;
    }
    if (e.target.closest("#emptyNewCardBtn")) {
      openCardModal(null);
      return;
    }
    const audioBtn = e.target.closest("[data-speak]");
    if (audioBtn) {
      e.stopPropagation();
      playPronunciation(audioBtn.dataset.speak, audioBtn.dataset.voice || "female");
      return;
    }
    if (e.target.closest("#reviewEditCardBtn")) {
      e.stopPropagation();
      const q = getDueQueue();
      const card = q[state.reviewIndex];
      if (card) openCardModal(card);
      return;
    }
    const rateBtn = e.target.closest("[data-rate]");
    if (rateBtn) {
      const wrap = rateBtn.closest("[data-card-id]");
      if (wrap) submitReview(Number(wrap.dataset.cardId), rateBtn.dataset.rate);
      return;
    }
    const flipCard = e.target.closest("#activeFlipCard");
    if (flipCard) {
      flipCard.classList.toggle("flipped");
    }
  });

  // Quick Quiz interactions
  $("quizStage").addEventListener("click", (e) => {
    const audioBtn = e.target.closest("[data-speak]");
    if (audioBtn) {
      playPronunciation(audioBtn.dataset.speak, audioBtn.dataset.voice || "female");
      return;
    }
    const optBtn = e.target.closest("[data-quiz-opt]");
    if (optBtn && state.quizState && state.quizState.answeredId === null) {
      const pickedId = Number(optBtn.dataset.quizOpt);
      state.quizState.answeredId = pickedId;
      const isRight = pickedId === state.quizState.card.id;
      renderQuizStage();
      submitReview(state.quizState.card.id, isRight ? "good" : "hard", true);
      return;
    }
    if (e.target.closest("#quizLookupBtn") && state.quizState) {
      switchView("dict");
      setCategory("", false);
      setSearchMode("dict", false);
      performSearch(state.quizState.card.term);
      return;
    }
    if (e.target.closest("#quizNextBtn")) {
      const prevId = state.quizState?.card?.id || null;
      state.quizState = buildNextQuizQuestion(prevId);
      renderQuizStage();
    }
  });

  // Keyboard shortcuts during review
  document.addEventListener("keydown", (e) => {
    if (state.activeView !== "cards" || state.cardsSubTab !== "review") return;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    if (!$("cardModal").classList.contains("hidden") || !$("batchModal").classList.contains("hidden") || !$("settingsModal").classList.contains("hidden")) return;
    const cardEl = $("activeFlipCard");
    if (!cardEl) return;
    if (e.code === "Space") {
      e.preventDefault();
      cardEl.classList.toggle("flipped");
    } else if (["1", "2", "3"].includes(e.key)) {
      const map = { "1": "again", "2": "hard", "3": "good" };
      const wrap = $("reviewStage").querySelector("[data-card-id]");
      if (wrap) submitReview(Number(wrap.dataset.cardId), map[e.key]);
    }
  });

  // Cards Library filters & bulk mode
  $("toggleBulkModeBtn").addEventListener("click", () => {
    state.bulkMode = !state.bulkMode;
    if (!state.bulkMode) state.selectedIds.clear();
    renderCardsLibrary();
  });
  $("bulkSelectAllBtn").addEventListener("click", () => {
    const visible = getFilteredLibraryCards();
    const allSelected = visible.length > 0 && visible.every((c) => state.selectedIds.has(c.id));
    if (allSelected) {
      visible.forEach((c) => state.selectedIds.delete(c.id));
    } else {
      visible.forEach((c) => state.selectedIds.add(c.id));
    }
    renderCardsLibrary();
  });
  $("bulkTagBtn").addEventListener("click", () => {
    const tag = window.prompt("请输入要批量追加的标签（例如：古汉语 或 阅读摘录）：");
    if (tag && tag.trim()) runBulkAction("add_tag", tag.trim());
  });
  $("bulkResetDueBtn").addEventListener("click", () => runBulkAction("reset_due"));
  $("bulkDeleteBtn").addEventListener("click", () => {
    if (!state.selectedIds.size) {
      showToast("请先勾选需要删除的卡片");
      return;
    }
    if (window.confirm(`确定删除已选的 ${state.selectedIds.size} 张研习卡片？此操作不可撤销。`)) {
      runBulkAction("delete");
    }
  });

  $("cardSearchInput").addEventListener("input", debounce(renderCardsLibrary, 150));
  $("cardStatusSelect").addEventListener("change", renderCardsLibrary);
  $("cardTagSelect").addEventListener("change", renderCardsLibrary);

  $("cardsGrid").addEventListener("click", async (e) => {
    const chk = e.target.closest("[data-check-id]");
    if (chk) {
      const id = Number(chk.dataset.checkId);
      if (chk.checked) state.selectedIds.add(id);
      else state.selectedIds.delete(id);
      chk.closest(".card-tile")?.classList.toggle("selected", chk.checked);
      updateBulkCounter();
      return;
    }
    const audioBtn = e.target.closest("[data-speak]");
    if (audioBtn) {
      playPronunciation(audioBtn.dataset.speak, audioBtn.dataset.voice || "female");
      return;
    }
    const lookupBtn = e.target.closest("[data-lookup-term]");
    if (lookupBtn) {
      switchView("dict");
      setCategory("", false);
      setSearchMode("dict", false);
      performSearch(lookupBtn.dataset.lookupTerm);
      return;
    }
    const editBtn = e.target.closest("[data-edit-id]");
    if (editBtn) {
      const card = state.cards.find((c) => c.id === Number(editBtn.dataset.editId));
      if (card) openCardModal(card);
      return;
    }
    const delBtn = e.target.closest("[data-del-id]");
    if (delBtn) {
      const id = Number(delBtn.dataset.delId);
      const card = state.cards.find((c) => c.id === id);
      if (!window.confirm(`确定删除研习卡片「${card?.term || id}」？`)) return;
      try {
        await apiFetch(`/api/cards/${id}`, { method: "DELETE" });
        state.selectedIds.delete(id);
        showToast("已删除研习卡");
        await refreshCards();
      } catch (err) {
        showToast(`删除失败：${err.message}`);
      }
    }
  });

  // Single Card Modal
  $("newCardBtn").addEventListener("click", () => openCardModal(null));
  $("closeCardModalBtn").addEventListener("click", closeCardModal);
  $("cancelCardBtn").addEventListener("click", closeCardModal);
  $("fillOriginFromRefBtn").addEventListener("click", () => {
    const raw = $("cardDictRefText").textContent.trim();
    if (!raw) return;
    const snippet = raw.split(/[。；\n]/)[0].slice(0, 120).trim();
    if (snippet) $("cardOriginInput").value = snippet;
  });
  $("fillExFromRefBtn").addEventListener("click", () => {
    const ex = $("fillExFromRefBtn").dataset.ex || "";
    if (ex) $("cardExampleInput").value = ex;
  });
  $("quickTagsWrap").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tag]");
    if (!btn) return;
    const t = btn.dataset.tag;
    const cur = parseTagsList($("cardTagsInput").value);
    if (!cur.includes(t)) cur.push(t);
    $("cardTagsInput").value = cur.join(", ");
  });
  $("cardForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const editId = $("cardEditId").value;
    const payload = {
      term: $("cardTermInput").value.trim(),
      reading: $("cardReadingInput").value.trim(),
      origin_meaning: $("cardOriginInput").value.trim(),
      modern_meaning: $("cardModernInput").value.trim(),
      mnemonic: $("cardMnemonicInput").value.trim(),
      example: $("cardExampleInput").value.trim(),
      tags: $("cardTagsInput").value.trim(),
    };
    try {
      if (editId) {
        await apiFetch(`/api/cards/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("已更新研习卡片");
      } else {
        await apiFetch("/api/cards", { method: "POST", body: JSON.stringify(payload) });
        showToast("已保存至研习卡片库");
      }
      closeCardModal();
      await refreshCards();
      if (state.lastSearchData?.query === payload.term) {
        performSearch(payload.term);
      }
    } catch (err) {
      showToast(`保存失败：${err.message}`);
    }
  });

  // Batch Modal
  $("batchImportBtn").addEventListener("click", () => {
    $("batchModal").classList.remove("hidden");
    updateBatchPreview();
    setTimeout(() => $("batchPasteInput").focus(), 40);
  });
  $("closeBatchModalBtn").addEventListener("click", () => $("batchModal").classList.add("hidden"));
  $("cancelBatchBtn").addEventListener("click", () => $("batchModal").classList.add("hidden"));
  $("batchPasteInput").addEventListener("input", updateBatchPreview);
  $("batchDefaultTagsInput").addEventListener("input", updateBatchPreview);
  $("submitBatchBtn").addEventListener("click", async () => {
    if (!state.batchParsed.length) return;
    const dupMode = $("batchDuplicateSelect").value;
    try {
      const res = await apiFetch("/api/cards/batch", {
        method: "POST",
        body: JSON.stringify({ cards: state.batchParsed, duplicateMode: dupMode }),
      });
      showToast(`批量完成：新增 ${res.inserted} 张 · 更新 ${res.updated} 张 · 跳过 ${res.skipped} 张`);
      $("batchPasteInput").value = "";
      updateBatchPreview();
      $("batchModal").classList.add("hidden");
      await refreshCards();
    } catch (err) {
      showToast(`批量导入失败：${err.message}`);
    }
  });

  // Backup Export & Import
  $("exportJsonBtn").addEventListener("click", () => {
    window.location.href = "/api/export?format=json";
  });
  $("exportMdBtn").addEventListener("click", () => {
    window.location.href = "/api/export?format=md";
  });
  $("importJsonInput").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      const text = await file.text();
      const json = JSON.parse(text);
      const cards = Array.isArray(json) ? json : json.cards;
      if (!Array.isArray(cards)) throw new Error("JSON 缺少 cards 数组");
      const mode = $("importReplaceCheck").checked ? "replace" : "merge";
      const res = await apiFetch("/api/import", {
        method: "POST",
        body: JSON.stringify({ cards, mode }),
      });
      const count = res.imported ?? res.total ?? 0;
      showToast(`恢复完成：共导入 ${count} 张卡片`);
      await refreshCards();
    } catch (err) {
      showToast(`导入失败：${err.message}`);
    }
  });

  // Close backdrops on outside click / Escape
  ["cardModal", "batchModal", "settingsModal"].forEach((id) => {
    $(id).addEventListener("click", (e) => {
      if (e.target === $(id)) $(id).classList.add("hidden");
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      $("cardModal").classList.add("hidden");
      $("batchModal").classList.add("hidden");
      $("settingsModal").classList.add("hidden");
      $("dictSuggestList").classList.add("hidden");
    }
  });
}

async function boot() {
  initThemeAndPrefs();
  bindEvents();
  const ok = await checkAuthOnBoot();
  if (ok) {
    loadGuidedLevel(state.activeLevel);
    refreshCards();
  }
}

boot();
