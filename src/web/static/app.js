/* CiteTrace — ChatGPT-style interactive frontend (zero external dependencies) */

const PHASE_STEPS = [
  { id: "RESOLVING_SCHOLAR", label: "身份消歧" },
  { id: "SELECTING_WORKS", label: "筛选代表作" },
  { id: "COLLECTING_CITATIONS", label: "检索被引" },
  { id: "ENRICHING_IMPACT", label: "富集指标" },
  { id: "TRIAGING_CITATIONS", label: "候选打分" },
  { id: "FETCHING_FULLTEXT", label: "获取全文" },
  { id: "RECORDING_EVIDENCE", label: "核查语境" },
  { id: "WRITING_REPORT", label: "撰写报告" },
  { id: "FINALIZING", label: "导出校验" },
];

const PHASE_ORDER = PHASE_STEPS.map((s) => s.id);
const TERMINAL_PHASES = new Set(["COMPLETED", "FAILED", "CANCELLED", "BUDGET_EXHAUSTED"]);

const REL_META = {
  positive_evaluation: { label: "正面评价", color: "#10a37f" },
  extension: { label: "方法扩展", color: "#2563eb" },
  method_use: { label: "方法采用", color: "#0891b2" },
  data_reuse: { label: "仅数据复用", color: "#7c3aed" },
  limitation: { label: "局限讨论", color: "#dc2626" },
  background: { label: "背景/基线", color: "#9ca3af" },
  unknown: { label: "未知/待核", color: "#9ca3af" },
};

const DECISION_BADGE = {
  prestige_verification: { text: "头衔核验", cls: "prestige" },
  ecosystem_analysis: { text: "开源生态", cls: "eco" },
  context_expansion: { text: "扩展语境", cls: "" },
  disambiguation: { text: "身份消歧", cls: "prestige" },
  early_stop: { text: "及时止损", cls: "stop" },
  fulltext_fallback: { text: "全文降级", cls: "stop" },
  matrix_self_check: { text: "矩阵自修", cls: "prestige" },
  role_filter: { text: "角色过滤", cls: "stop" },
};

const EFFORT_STOPS = [
  { value: "", label: "默认" },
  { value: "low", label: "低" },
  { value: "medium", label: "中" },
  { value: "high", label: "高" },
  { value: "xhigh", label: "极高" },
];

const EFFORT_LABELS = Object.fromEntries(EFFORT_STOPS.map((s) => [s.value, s.label]));

const MODEL_PRESETS = {
  deepseek: {
    name: "DeepSeek Reasoner",
    base_url: "https://api.deepseek.com",
    model: "deepseek-reasoner",
    api_key_env: "DEEPSEEK_API_KEY",
    temperature: 0.2,
    reasoning_effort: "high",
  },
  gemini: {
    name: "Gemini 4 Neon",
    base_url: "https://generativelanguage.googleapis.com/v1beta/openai/",
    model: "gemini-4-neon",
    api_key_env: "GEMINI_API_KEY",
    temperature: 0.3,
    reasoning_effort: "medium",
  },
  openai: {
    name: "OpenAI o3-mini / GPT-4o",
    base_url: "https://api.openai.com/v1",
    model: "gpt-4o",
    api_key_env: "OPENAI_API_KEY",
    temperature: 0.2,
    reasoning_effort: "",
  },
  qwen: {
    name: "通义千问 Qwen",
    base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    model: "qwen-max",
    api_key_env: "DASHSCOPE_API_KEY",
    temperature: 0.2,
    reasoning_effort: "",
  },
  openrouter: {
    name: "OpenRouter",
    base_url: "https://openrouter.ai/api/v1",
    model: "anthropic/claude-3.7-sonnet",
    api_key_env: "OPENROUTER_API_KEY",
    temperature: 0.2,
    reasoning_effort: "medium",
  },
  custom: {
    name: "自定义模型",
    base_url: "",
    model: "",
    api_key_env: "CUSTOM_LLM_API_KEY",
    temperature: 0.2,
    reasoning_effort: "",
  },
};

const state = {
  sessions: [],
  projects: [],
  collapsedProjects: new Set(),
  activeSessionId: null,
  sessionData: null,
  liveUsage: null,
  evidenceMap: new Map(),
  settings: null,
  models: { active_id: "default", profiles: [] },
  selectedModelId: "default",
  selectedEffort: "",
  editingProfiles: [],
  editingActiveId: "default",
  editingSelectedId: "default",
  editingTaskModels: { research: "", report: "", parser: "" },
  eventSource: null,
  ecoActive: true,
  toastTimer: null,
  quickEcoMode: false,
  quickEcoItems: [],
};

const $ = (id) => document.getElementById(id);

function escapeHtml(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function truncate(str, maxLen = 48) {
  const s = String(str ?? "").trim();
  if (s.length <= maxLen) return s;
  return s.slice(0, Math.max(1, maxLen - 1)) + "…";
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => el.classList.add("hidden"), 2800);
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = { ok: false, error: `HTTP ${res.status}` };
  }
  if (!res.ok || (data && data.ok === false)) {
    throw new Error((data && data.error) || `请求失败 (${res.status})`);
  }
  return data;
}

/* ==================== Theme & Sidebar ==================== */

function applyTheme(theme) {
  const t = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem("citetrace_theme", t);
  $("themeIconSun").classList.toggle("hidden", t === "dark");
  $("themeIconMoon").classList.toggle("hidden", t !== "dark");
  document.querySelectorAll(".theme-choice").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.setTheme === t);
  });
}

function setSidebarCollapsed(collapsed) {
  $("appShell").classList.toggle("sidebar-collapsed", collapsed);
  $("btnShowSidebar").classList.toggle("hidden", !collapsed);
  localStorage.setItem("citetrace_sidebar_collapsed", collapsed ? "1" : "0");
}

/* ==================== Health & Settings ==================== */

function formatHost(urlStr) {
  try {
    return new URL(urlStr).host;
  } catch {
    return urlStr || "未填 Base URL";
  }
}

function getActiveModelProfile() {
  const list = (state.models && state.models.profiles) || [];
  return (
    list.find((p) => p.id === state.selectedModelId) ||
    list.find((p) => p.id === state.models.active_id) ||
    list[0] ||
    null
  );
}

function effortToStopIndex(effort) {
  const idx = EFFORT_STOPS.findIndex((s) => s.value === (effort || ""));
  return idx >= 0 ? idx : 0;
}

function updateCodexSliderVisual(stopIdx) {
  const clamped = Math.max(0, Math.min(EFFORT_STOPS.length - 1, stopIdx));
  const stop = EFFORT_STOPS[clamped];
  const track = $("codexSliderTrack");
  const fill = $("codexSliderFill");
  const thumb = $("codexSliderThumb");
  if (!track || !fill || !thumb) return;

  const trackW = track.clientWidth || 254;
  const thumbSize = 30;
  const maxTravel = Math.max(0, trackW - thumbSize - 2);
  const ratio = clamped / (EFFORT_STOPS.length - 1);
  const leftPx = Math.round(1 + ratio * maxTravel);
  const fillW = Math.round(leftPx + thumbSize + 1);

  thumb.style.left = `${leftPx}px`;
  fill.style.width = `${fillW}px`;
  track.setAttribute("aria-valuenow", String(clamped));
  $("codexEffortTitle").textContent = stop.label;
  $("codexPillEffort").textContent = stop.label;

  track.querySelectorAll(".codex-stop").forEach((dot) => {
    const idx = parseInt(dot.dataset.stop || "0", 10);
    dot.classList.toggle("filled", idx < clamped);
  });
}

function renderModelSelectors() {
  const profiles = (state.models && state.models.profiles) || [];
  const active = getActiveModelProfile();
  const effort = state.selectedEffort || "";
  const effortName = EFFORT_LABELS[effort] || "默认";
  const modelDisplay = (active && (active.name || active.model)) || "未配置模型";

  // 1. Topbar active model status pill
  const topName = $("topbarModelName");
  const topDot = $("topbarModelDot");
  const taskModels = (state.models && state.models.task_models) || {};
  const reportProf = taskModels.report
    ? profiles.find((p) => p.id === taskModels.report)
    : null;
  if (active && (active.model || active.name)) {
    let label = effort ? `${modelDisplay} · ${effortName}` : modelDisplay;
    if (reportProf && reportProf.id !== active.id) {
      label += ` | 报告:${truncate(reportProf.name || reportProf.model, 14)}`;
    }
    topName.textContent = label;
    topDot.className = `model-status-dot ${active.ready ? "ready" : "warn"}`;
  } else {
    topName.textContent = "未配置模型";
    topDot.className = "model-status-dot warn";
  }

  // 2. Unified Codex Pill & Popover labels
  $("codexPillModel").textContent = truncate(modelDisplay, 20);
  $("codexPillEffort").textContent = effortName;
  $("codexModelSubLabel").textContent = truncate(modelDisplay, 22);
  updateCodexSliderVisual(effortToStopIndex(effort));

  // 3. Codex Model Switcher Sub-view list
  const listEl = $("codexModelList");
  const itemsHtml = profiles
    .map((p) => {
      const isCur = active && p.id === active.id;
      const sub = `${p.model || "未设 Model"} · ${formatHost(p.base_url)}${p.ready ? "" : " · 需填 Key"}`;
      return `
        <button type="button" class="popover-item ${isCur ? "active" : ""}" data-select-model="${escapeHtml(p.id)}">
          <span class="popover-item-row">
            <span class="pill-dot ${p.ready ? "ready" : "warn"}"></span>
            <span>${escapeHtml(p.name || p.model || p.id)}</span>
          </span>
          <span class="popover-item-sub">${escapeHtml(sub)}</span>
        </button>`;
    })
    .join("");
  listEl.innerHTML =
    itemsHtml || `<div class="popover-item-sub" style="padding:8px">尚未配置模型</div>`;
}

function showCodexSubView(view) {
  $("codexViewEffort").classList.toggle("hidden", view !== "effort");
  $("codexViewModels").classList.toggle("hidden", view !== "models");
  if (view === "effort") {
    requestAnimationFrame(() =>
      updateCodexSliderVisual(effortToStopIndex(state.selectedEffort))
    );
  }
}

async function selectActiveModel(profileId) {
  try {
    const res = await apiFetch("/api/models/active", {
      method: "POST",
      body: JSON.stringify({ profile_id: profileId }),
    });
    applySettingsSnapshot(res.settings);
    await loadHealth();
    showCodexSubView("effort");
    const active = getActiveModelProfile();
    showToast(`已切换模型：${(active && (active.name || active.model)) || profileId}`);
  } catch (err) {
    showToast(err.message);
  }
}

async function selectReasoningEffort(effort, { silent = false } = {}) {
  state.selectedEffort = effort || "";
  renderModelSelectors();
  try {
    const res = await apiFetch("/api/models/active", {
      method: "POST",
      body: JSON.stringify({
        profile_id: state.selectedModelId,
        reasoning_effort: effort || null,
      }),
    });
    applySettingsSnapshot(res.settings);
    if (!silent) {
      showToast(`推理强度：${EFFORT_LABELS[state.selectedEffort] || "默认"}`);
    }
  } catch (err) {
    showToast(err.message);
  }
}

function applySettingsSnapshot(s) {
  state.settings = s;
  const models = s.models || { active_id: "default", profiles: [] };
  state.models = models;
  state.selectedModelId = models.active_id || (models.profiles[0] && models.profiles[0].id) || "default";
  const active = getActiveModelProfile();
  state.selectedEffort = (active && active.reasoning_effort) || "";
  renderModelSelectors();
  syncWelcomeDefaults(s.defaults || {});
}

async function loadHealth() {
  try {
    const h = await apiFetch("/api/health");
    const badge = $("llmReadyBadge");
    if (h.llm_ready) {
      badge.textContent = "已就绪";
      badge.className = "status-pill ready";
    } else {
      badge.textContent = "需配置 LLM";
      badge.className = "status-pill warn";
    }
    if (h.active_model && h.active_model.model && !$("topbarModelName").textContent) {
      $("topbarModelName").textContent = h.active_model.name || h.active_model.model;
    }
  } catch {
    $("llmReadyBadge").textContent = "离线";
    $("llmReadyBadge").className = "status-pill warn";
  }
}

async function loadSettings() {
  try {
    const res = await apiFetch("/api/settings");
    applySettingsSnapshot(res.settings);
    populateSettingsForm(res.settings);
  } catch (err) {
    console.warn("Failed to load settings:", err);
  }
}

function syncWelcomeDefaults(defs) {
  if (defs.year_from != null) $("optYearFrom").value = defs.year_from;
  if (defs.year_to != null) $("optYearTo").value = defs.year_to;
  if (defs.max_works != null) $("optMaxWorks").value = defs.max_works;
  if (defs.max_fulltexts != null) $("optMaxFulltexts").value = defs.max_fulltexts;
  if (defs.work_author_role_policy) $("optRolePolicy").value = defs.work_author_role_policy;
  if (typeof defs.include_ecosystem === "boolean") {
    state.ecoActive = defs.include_ecosystem;
    updateEcoToggleBtn();
  }
}

function updateEcoToggleBtn() {
  const btn = $("btnToggleEco");
  btn.dataset.active = String(state.ecoActive);
  btn.classList.toggle("active", state.ecoActive);
  const label = $("ecoToggleText");
  if (label) {
    label.textContent = state.ecoActive ? "开源生态" : "开源生态 · 关";
  }
}

function commitEditorToDraft() {
  const prof = state.editingProfiles.find((p) => p.id === state.editingSelectedId);
  if (!prof) return;
  prof.name = $("setLlmName").value.trim() || $("setLlmModel").value.trim() || prof.id;
  prof.base_url = $("setLlmBaseUrl").value.trim();
  prof.model = $("setLlmModel").value.trim();
  prof.api_key_env = $("setLlmKeyEnv").value.trim() || "OPENAI_API_KEY";
  prof.temperature = parseFloat($("setLlmTemp").value || "0.2");
  prof.reasoning_effort = $("setLlmEffort").value || null;
  const typedKey = $("setLlmKeyVal").value.trim();
  if (typedKey) {
    prof.api_key_value = typedKey;
    prof.api_key_configured = true;
    prof.api_key_masked = "待保存新密钥";
  }
}

function renderProfileChips() {
  const wrap = $("modelProfileList");
  wrap.innerHTML = state.editingProfiles
    .map((p) => {
      const selected = p.id === state.editingSelectedId;
      const isActive = p.id === state.editingActiveId;
      const ready = Boolean(p.base_url && p.model && (p.api_key_configured || p.api_key_value));
      return `
        <button type="button" class="profile-chip ${selected ? "selected" : ""}" data-edit-profile="${escapeHtml(p.id)}">
          <span class="pill-dot ${ready ? "ready" : "warn"}"></span>
          <span>${escapeHtml(p.name || p.model || p.id)}</span>
          ${isActive ? `<span class="profile-active-tag">默认</span>` : ""}
        </button>`;
    })
    .join("");
}

function loadProfileIntoEditor(profileId) {
  const prof = state.editingProfiles.find((p) => p.id === profileId) || state.editingProfiles[0];
  if (!prof) return;
  state.editingSelectedId = prof.id;
  $("setLlmName").value = prof.name || "";
  $("setLlmBaseUrl").value = prof.base_url || "";
  $("setLlmModel").value = prof.model || "";
  $("setLlmKeyEnv").value = prof.api_key_env || "OPENAI_API_KEY";
  $("setLlmKeyVal").value = prof.api_key_value || "";
  const sec = (state.settings && state.settings.secrets) || {};
  const envInfo = sec[prof.api_key_env] || {};
  const isConfigured = Boolean(prof.api_key_value || prof.api_key_configured || envInfo.configured);
  const masked = prof.api_key_value
    ? "待保存新密钥"
    : prof.api_key_masked || envInfo.masked || "";
  $("hintLlmKey").textContent = isConfigured ? `已配置 (${masked || "***"})` : "未配置";
  $("setLlmTemp").value = prof.temperature ?? 0.2;
  $("setLlmEffort").value = prof.reasoning_effort || "";
  $("btnDeleteProfile").disabled = state.editingProfiles.length <= 1;
  $("btnSetProfileActive").textContent =
    prof.id === state.editingActiveId ? "✓ 当前默认模型" : "设为默认模型";
  renderProfileChips();
  renderTaskRoutingSelects();
}

function renderTaskRoutingSelects() {
  const specs = [
    { el: $("setTaskResearch"), key: "research", emptyLabel: "跟随当前选中模型" },
    { el: $("setTaskReport"), key: "report", emptyLabel: "跟随调研主模型" },
    { el: $("setTaskParser"), key: "parser", emptyLabel: "跟随调研主模型" },
  ];
  const validIds = new Set(state.editingProfiles.map((p) => p.id));
  for (const { el, key, emptyLabel } of specs) {
    if (!el) continue;
    let curVal = state.editingTaskModels[key] || "";
    if (curVal && !validIds.has(curVal)) {
      curVal = "";
      state.editingTaskModels[key] = "";
    }
    const opts = [
      `<option value="">${escapeHtml(emptyLabel)}</option>`,
      ...state.editingProfiles.map((p) => {
        const label = p.name && p.model && p.name !== p.model ? `${p.name} (${p.model})` : p.name || p.model || p.id;
        return `<option value="${escapeHtml(p.id)}">${escapeHtml(label)}</option>`;
      }),
    ];
    el.innerHTML = opts.join("");
    el.value = curVal;
  }
}

function addPresetProfile(presetKey) {
  commitEditorToDraft();
  const tpl = MODEL_PRESETS[presetKey] || MODEL_PRESETS.custom;
  let seq = state.editingProfiles.length + 1;
  let newId = `${presetKey}_${seq}`;
  while (state.editingProfiles.some((p) => p.id === newId)) {
    seq += 1;
    newId = `${presetKey}_${seq}`;
  }
  const sec = (state.settings && state.settings.secrets) || {};
  const envInfo = sec[tpl.api_key_env] || {};
  const created = {
    id: newId,
    name: tpl.name,
    base_url: tpl.base_url,
    model: tpl.model,
    api_key_env: tpl.api_key_env,
    temperature: tpl.temperature,
    reasoning_effort: tpl.reasoning_effort || null,
    api_key_configured: Boolean(envInfo.configured),
    api_key_masked: envInfo.masked || "",
    api_key_value: "",
  };
  state.editingProfiles.push(created);
  loadProfileIntoEditor(created.id);
}

function populateSettingsForm(s) {
  const models = s.models || { active_id: "default", profiles: [] };
  const prov = s.providers || {};
  const imp = s.impact || {};
  const rt = s.runtime || {};
  const sec = s.secrets || {};
  const defs = s.defaults || {};

  state.editingProfiles = (models.profiles || []).map((p) => ({
    ...p,
    api_key_value: "",
  }));
  if (!state.editingProfiles.length) {
    const llm = s.llm || {};
    state.editingProfiles = [
      {
        id: "default",
        name: llm.model || "默认模型",
        base_url: llm.base_url || "",
        model: llm.model || "",
        api_key_env: llm.api_key_env || "OPENAI_API_KEY",
        temperature: llm.temperature ?? 0.2,
        reasoning_effort: llm.reasoning_effort || null,
        api_key_configured: Boolean(llm.api_key_configured),
        api_key_masked: llm.api_key_masked || "",
        api_key_value: "",
      },
    ];
  }
  state.editingActiveId = models.active_id || state.editingProfiles[0].id;
  const tm = models.task_models || {};
  state.editingTaskModels = {
    research: tm.research || "",
    report: tm.report || "",
    parser: tm.parser || "",
  };
  loadProfileIntoEditor(state.editingActiveId);
  $("setMaxSteps").value = rt.max_agent_steps ?? 20;

  const oaKeyEnv = (prov.openalex && prov.openalex.api_key_env) || "OPENALEX_API_KEY";
  const oaSec = sec[oaKeyEnv] || {};
  $("setOaKey").value = "";
  $("hintOaKey").textContent = oaSec.configured ? `已配置 (${oaSec.masked})` : "未配置";
  $("setOaMailto").value =
    (prov.openalex && prov.openalex.mailto) ||
    (prov.unpaywall && prov.unpaywall.email) ||
    (sec.OPENALEX_MAILTO && sec.OPENALEX_MAILTO.value) ||
    "";

  const ghSec = sec.GITHUB_TOKEN || {};
  $("setGhToken").value = "";
  $("hintGhToken").textContent = ghSec.configured ? `已配置 (${ghSec.masked})` : "未配置";

  const hfSec = sec.HF_TOKEN || {};
  $("setHfToken").value = "";
  $("hintHfToken").textContent = hfSec.configured ? `已配置 (${hfSec.masked})` : "未配置";
  $("setHfEndpoint").value = (sec.HF_ENDPOINT && sec.HF_ENDPOINT.value) || "";

  $("setGrobidUrl").value =
    (prov.grobid && prov.grobid.url) || (sec.GROBID_URL && sec.GROBID_URL.value) || "";

  const s2Sec = sec.S2_API_KEY || {};
  if ($("setS2Key")) $("setS2Key").value = "";
  if ($("hintS2Key")) $("hintS2Key").textContent = s2Sec.configured ? `已配置 (${s2Sec.masked})` : "未配置";
  if ($("setS2Enabled")) $("setS2Enabled").checked = prov.s2 ? Boolean(prov.s2.enabled) : true;

  const coreSec = sec.CORE_API_KEY || {};
  $("setCoreKey").value = "";
  $("hintCoreKey").textContent = coreSec.configured ? `已配置 (${coreSec.masked})` : "未配置";
  $("setCoreEnabled").checked = Boolean(prov.core && prov.core.enabled);
  $("setPrestigeEnabled").checked = prov.prestige ? Boolean(prov.prestige.enabled) : true;
  $("setEcoEnabled").checked = prov.ecosystem ? Boolean(prov.ecosystem.enabled) : true;

  $("setDefYearFrom").value = defs.year_from ?? 2015;
  $("setDefYearTo").value = defs.year_to ?? 2026;
  $("setDefMaxWorks").value = defs.max_works ?? 2;
  $("setDefMaxCit").value = defs.max_citations_per_work ?? 20;
  $("setDefMaxFt").value = defs.max_fulltexts ?? 8;
  $("setDefRolePolicy").value = defs.work_author_role_policy || "plan_c";
  $("setDefIncludeEco").checked = defs.include_ecosystem !== false;
  $("setDefMaxTokensW").value = Math.round((defs.max_llm_tokens ?? 100_000_000) / 10000);
  $("setDefMaxLlm").value = defs.max_llm_calls ?? 1000;
  $("setDefMaxWall").value = defs.max_wall_minutes ?? 360;

  $("setImpH").value = imp.author_h_index ?? "";
  $("setImpCited").value = imp.author_cited_by_count ?? "";
  $("setImpPaper").value = imp.paper_cited_by_count ?? "";

  $("setLocalPdfDir").value = rt.local_pdf_dir || "";
  $("sysInfoBox").innerHTML = [
    `<div><strong>当前检索模式：</strong>${escapeHtml(rt.provider_mode || "openalex_only")}</div>`,
    `<div><strong>会话存储目录：</strong><code>${escapeHtml(rt.runs_dir || "runs")}</code></div>`,
    `<div><strong>本地缓存目录：</strong><code>${escapeHtml(rt.cache_dir || ".cache")}</code></div>`,
    `<div><strong>密钥安全策略：</strong>敏感密钥仅保存至本机忽略文件 <code>.citeagent.secrets.json</code>，前端仅展示脱敏预览。</div>`,
  ].join("");
}

function openSettingsModal(sectionId = null) {
  $("settingsSaveMsg").textContent = "";
  if (state.settings) populateSettingsForm(state.settings);
  if (sectionId) {
    document.querySelectorAll(".modal-nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.section === sectionId);
    });
    document.querySelectorAll(".settings-section").forEach((s) => {
      s.classList.toggle("active", s.id === sectionId);
    });
  }
  $("settingsBackdrop").classList.remove("hidden");
  $("settingsModal").classList.remove("hidden");
}

function closeSettingsModal() {
  $("settingsBackdrop").classList.add("hidden");
  $("settingsModal").classList.add("hidden");
}

async function handleSaveSettings(evt) {
  evt.preventDefault();
  commitEditorToDraft();
  const mailto = $("setOaMailto").value.trim();

  const secrets = {};
  if ($("setS2Key") && $("setS2Key").value.trim()) secrets.S2_API_KEY = $("setS2Key").value.trim();
  if ($("setOaKey").value.trim()) secrets.OPENALEX_API_KEY = $("setOaKey").value.trim();
  if ($("setGhToken").value.trim()) secrets.GITHUB_TOKEN = $("setGhToken").value.trim();
  if ($("setHfToken").value.trim()) secrets.HF_TOKEN = $("setHfToken").value.trim();
  if ($("setCoreKey").value.trim()) secrets.CORE_API_KEY = $("setCoreKey").value.trim();
  if (mailto) {
    secrets.OPENALEX_MAILTO = mailto;
    secrets.UNPAYWALL_EMAIL = mailto;
  }
  const hfEndpoint = $("setHfEndpoint").value.trim();
  secrets.HF_ENDPOINT = hfEndpoint || "__CLEAR__";
  const grobidUrl = $("setGrobidUrl").value.trim();
  secrets.GROBID_URL = grobidUrl || "__CLEAR__";

  const cleanProfiles = state.editingProfiles.map((p) => {
    const out = {
      id: p.id,
      name: p.name || p.model || p.id,
      base_url: p.base_url || "",
      model: p.model || "",
      api_key_env: p.api_key_env || "OPENAI_API_KEY",
      temperature: Number.isFinite(p.temperature) ? p.temperature : 0.2,
      reasoning_effort: p.reasoning_effort || null,
    };
    if (p.api_key_value && p.api_key_value.trim()) {
      out.api_key_value = p.api_key_value.trim();
    }
    return out;
  });

  const payload = {
    models: {
      active_id: state.editingActiveId,
      profiles: cleanProfiles,
      task_models: {
        research: ($("setTaskResearch") && $("setTaskResearch").value) || null,
        report: ($("setTaskReport") && $("setTaskReport").value) || null,
        parser: ($("setTaskParser") && $("setTaskParser").value) || null,
      },
    },
    providers: {
      s2: { enabled: $("setS2Enabled") ? $("setS2Enabled").checked : true },
      openalex: { mailto },
      unpaywall: { enabled: Boolean(mailto), email: mailto },
      prestige: { enabled: $("setPrestigeEnabled").checked },
      core: { enabled: $("setCoreEnabled").checked },
      ecosystem: { enabled: $("setEcoEnabled").checked },
      grobid: { url: grobidUrl },
    },
    impact: {
      author_h_index: $("setImpH").value === "" ? null : parseInt($("setImpH").value, 10),
      author_cited_by_count:
        $("setImpCited").value === "" ? null : parseInt($("setImpCited").value, 10),
      paper_cited_by_count:
        $("setImpPaper").value === "" ? null : parseInt($("setImpPaper").value, 10),
    },
    runtime: {
      local_pdf_dir: $("setLocalPdfDir").value.trim(),
      max_agent_steps: parseInt($("setMaxSteps").value || "20", 10),
    },
    defaults: {
      year_from: parseInt($("setDefYearFrom").value || "2015", 10),
      year_to: parseInt($("setDefYearTo").value || "2026", 10),
      max_works: parseInt($("setDefMaxWorks").value || "2", 10),
      max_citations_per_work: parseInt($("setDefMaxCit").value || "20", 10),
      max_fulltexts: parseInt($("setDefMaxFt").value || "8", 10),
      work_author_role_policy: $("setDefRolePolicy").value,
      include_ecosystem: $("setDefIncludeEco").checked,
      max_llm_tokens: Math.max(500_000, parseInt($("setDefMaxTokensW").value || "10000", 10) * 10000),
      max_llm_calls: parseInt($("setDefMaxLlm").value || "1000", 10),
      max_wall_minutes: parseInt($("setDefMaxWall").value || "360", 10),
    },
    secrets,
  };

  try {
    $("settingsSaveMsg").textContent = "保存中...";
    const res = await apiFetch("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    applySettingsSnapshot(res.settings);
    populateSettingsForm(res.settings);
    await loadHealth();
    $("settingsSaveMsg").textContent = "已保存并即时生效";
    setTimeout(closeSettingsModal, 420);
  } catch (err) {
    $("settingsSaveMsg").textContent = err.message;
  }
}

/* ==================== History Sidebar ==================== */

function dotClassForSession(s) {
  if (s.running) return "running";
  const phase = String(s.phase || "");
  if (phase === "COMPLETED") return "completed";
  if (phase === "NEEDS_DISAMBIGUATION") return "paused";
  if (phase === "FAILED" || phase === "CANCELLED") return "failed";
  return "";
}

function dateBucket(isoStr) {
  if (!isoStr) return "更早";
  const dt = new Date(isoStr);
  if (Number.isNaN(dt.getTime())) return "更早";
  const now = new Date();
  const diffDays = Math.floor((now - dt) / 86400000);
  if (dt.toDateString() === now.toDateString()) return "今天";
  if (diffDays <= 7) return "近 7 天";
  return "更早";
}

function renderHistoryRow(s, isArchived) {
  const active = s.session_id === state.activeSessionId && !state.quickEcoMode;
  const sub = s.running
    ? "运行中"
    : s.evidence_count
    ? `${s.evidence_count}条`
    : s.phase_label || "";
  const folderSvg = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>`;
  const trashSvg = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/></svg>`;
  const unarchiveSvg = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>`;
  return `
    <div class="history-row ${active ? "active" : ""}">
      <button type="button" class="history-item" data-sid="${escapeHtml(s.session_id)}" title="${escapeHtml(s.prompt || s.title)}">
        <span class="history-dot ${dotClassForSession(s)}"></span>
        <span class="history-text">${escapeHtml(s.title || s.scholar_name || s.session_id)}</span>
        <span class="history-sub">${escapeHtml(sub)}</span>
      </button>
      <div class="history-row-actions">
        ${
          isArchived
            ? `<button type="button" class="history-icon-btn" data-archive-sid="${escapeHtml(s.session_id)}" data-archive-next="false" title="恢复会话">${unarchiveSvg}</button>`
            : `<button type="button" class="history-icon-btn" data-move-sid="${escapeHtml(s.session_id)}" title="归类到项目文件夹">${folderSvg}</button>`
        }
        <button type="button" class="history-icon-btn danger" data-delete-sid="${escapeHtml(s.session_id)}" title="删除会话">${trashSvg}</button>
      </div>
    </div>`;
}

function renderHistoryList() {
  const container = $("historyList");
  const archivedDrawer = $("archivedDrawer");
  const archivedList = $("archivedList");
  const archivedCount = $("archivedCount");
  const q = $("historySearch").value.trim().toLowerCase();

  const matches = state.sessions.filter((s) => {
    if (!q) return true;
    const hay = `${s.title} ${s.scholar_name} ${s.prompt} ${s.session_id}`.toLowerCase();
    return hay.includes(q);
  });

  const archivedItems = matches.filter((s) => Boolean(s.archived));
  const nonArchived = matches.filter((s) => !s.archived);
  const validProjectIds = new Set(state.projects.map((p) => p.id));

  let html = "";

  // 1. User-created Codex-style Project Folders
  const folderSvg = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>`;
  const editSvg = `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>`;
  const trashSvg = `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg>`;

  for (const proj of state.projects) {
    const children = nonArchived.filter((s) => s.project_id === proj.id);
    if (q && !children.length && !proj.name.toLowerCase().includes(q)) continue;
    const isCollapsed = state.collapsedProjects.has(proj.id);
    html += `
      <div class="project-folder">
        <div class="project-folder-head">
          <button type="button" class="project-folder-toggle" data-toggle-project="${escapeHtml(proj.id)}">
            ${folderSvg}
            <span class="project-folder-name">${escapeHtml(proj.name)}</span>
            <span class="archived-count">${children.length}</span>
          </button>
          <div class="project-folder-actions">
            <button type="button" class="history-icon-btn" data-rename-project="${escapeHtml(proj.id)}" title="重命名项目">${editSvg}</button>
            <button type="button" class="history-icon-btn danger" data-delete-project="${escapeHtml(proj.id)}" title="删除项目">${trashSvg}</button>
          </div>
        </div>
        ${
          isCollapsed
            ? ""
            : `<div class="project-folder-children">${
                children.length
                  ? children.map((s) => renderHistoryRow(s, false)).join("")
                  : `<div class="history-empty" style="padding:8px 6px;text-align:left;font-size:11.5px;">空文件夹 · 悬停会话点 📁 可移入</div>`
              }</div>`
        }
      </div>`;
  }

  // 2. Uncategorized sessions grouped by date
  const ungrouped = nonArchived.filter((s) => !s.project_id || !validProjectIds.has(s.project_id));
  if (ungrouped.length) {
    const groups = { 今天: [], "近 7 天": [], 更早: [] };
    for (const item of ungrouped) {
      groups[dateBucket(item.updated_at || item.received_at)].push(item);
    }
    for (const label of ["今天", "近 7 天", "更早"]) {
      const items = groups[label];
      if (!items.length) continue;
      html += `<div class="history-group-label">${label}</div>`;
      for (const s of items) {
        html += renderHistoryRow(s, false);
      }
    }
  } else if (!state.projects.length) {
    html = `<div class="history-empty">${q ? "未找到匹配的调研记录" : "暂无历史调研记录"}</div>`;
  }

  container.innerHTML = html;

  // 3. Optional Archived drawer (backward-compatible)
  if (archivedDrawer && archivedList && archivedCount) {
    archivedCount.textContent = String(archivedItems.length);
    archivedDrawer.classList.toggle("hidden", archivedItems.length === 0);
    archivedList.innerHTML = archivedItems.map((s) => renderHistoryRow(s, true)).join("");
  }
}

async function loadProjects() {
  try {
    const res = await apiFetch("/api/projects");
    state.projects = res.projects || [];
    renderHistoryList();
  } catch (err) {
    console.warn("Failed to load projects:", err);
  }
}

let _dialogResolver = null;

function closeDialogModal(result = null) {
  $("dialogBackdrop").classList.add("hidden");
  $("dialogModal").classList.add("hidden");
  if (_dialogResolver) {
    const fn = _dialogResolver;
    _dialogResolver = null;
    fn(result);
  }
}

function openDialogModal({
  title,
  desc = "",
  input = false,
  inputValue = "",
  placeholder = "",
  showQuickTags = false,
  checkLabel = "",
  confirmText = "确定",
  danger = false,
}) {
  return new Promise((resolve) => {
    _dialogResolver = resolve;
    $("dialogTitle").textContent = title;

    const descEl = $("dialogDesc");
    if (desc) {
      descEl.textContent = desc;
      descEl.classList.remove("hidden");
    } else {
      descEl.classList.add("hidden");
    }

    const inputWrap = $("dialogInputWrap");
    const inputEl = $("dialogInput");
    if (input) {
      inputWrap.classList.remove("hidden");
      inputEl.value = inputValue || "";
      inputEl.placeholder = placeholder || "";
      $("dialogQuickTags").classList.toggle("hidden", !showQuickTags);
    } else {
      inputWrap.classList.add("hidden");
    }

    const chkWrap = $("dialogCheckWrap");
    const chk = $("dialogCheck");
    if (checkLabel) {
      chkWrap.classList.remove("hidden");
      chk.checked = false;
      $("dialogCheckLabel").textContent = checkLabel;
    } else {
      chkWrap.classList.add("hidden");
    }

    const confirmBtn = $("btnConfirmDialog");
    confirmBtn.textContent = confirmText;
    confirmBtn.classList.toggle("danger", Boolean(danger));

    $("dialogBackdrop").classList.remove("hidden");
    $("dialogModal").classList.remove("hidden");
    if (input) {
      requestAnimationFrame(() => {
        inputEl.focus();
        inputEl.select();
      });
    } else {
      requestAnimationFrame(() => confirmBtn.focus());
    }
  });
}

async function createProjectFlow(autoAssignSid = null) {
  const resDlg = await openDialogModal({
    title: "新建项目",
    desc: "创建一个项目文件夹，把同一学者或同一研究方向的调研集中整理在一起。",
    input: true,
    placeholder: "输入项目名称，如：陈谐老师、语音合成专题…",
    showQuickTags: true,
    confirmText: autoAssignSid ? "创建并移入" : "创建项目",
  });
  if (!resDlg || !resDlg.value || !resDlg.value.trim()) return null;
  const name = resDlg.value.trim();
  try {
    const res = await apiFetch("/api/projects", {
      method: "POST",
      body: JSON.stringify({ name }),
    });
    state.projects = res.projects || [];
    if (autoAssignSid && res.project && res.project.id) {
      await assignSessionProject(autoAssignSid, res.project.id);
    } else {
      renderHistoryList();
      showToast(`已创建项目「${res.project.name}」`);
    }
    return res.project;
  } catch (err) {
    showToast(err.message);
    return null;
  }
}

async function renameProjectFlow(pid) {
  const cur = state.projects.find((p) => p.id === pid);
  const resDlg = await openDialogModal({
    title: "重命名项目",
    input: true,
    inputValue: cur ? cur.name : "",
    placeholder: "输入新的项目名称…",
    confirmText: "保存名称",
  });
  if (!resDlg || !resDlg.value || !resDlg.value.trim()) return;
  try {
    const res = await apiFetch(`/api/projects/${encodeURIComponent(pid)}`, {
      method: "PATCH",
      body: JSON.stringify({ name: resDlg.value.trim() }),
    });
    state.projects = res.projects || [];
    renderHistoryList();
    showToast("项目名称已更新");
  } catch (err) {
    showToast(err.message);
  }
}

async function deleteProjectFlow(pid) {
  const cur = state.projects.find((p) => p.id === pid);
  const count = state.sessions.filter((s) => s.project_id === pid).length;
  const resDlg = await openDialogModal({
    title: `删除项目「${cur ? cur.name : pid}」`,
    desc:
      count > 0
        ? `该项目下目前有 ${count} 条调研记录。默认仅删除文件夹，内部会话会安全保留并移回主列表。`
        : "确定删除这个空项目文件夹吗？",
    checkLabel: count > 0 ? `同时永久删除项目内的 ${count} 条历史调研记录` : "",
    confirmText: "删除项目",
    danger: true,
  });
  if (!resDlg) return;
  const deleteSessions = Boolean(resDlg.checked);
  try {
    const res = await apiFetch(
      `/api/projects/${encodeURIComponent(pid)}?delete_sessions=${deleteSessions ? "true" : "false"}`,
      { method: "DELETE" }
    );
    state.projects = res.projects || [];
    await loadSessions();
    if (deleteSessions && state.activeSessionId && !state.sessions.some((s) => s.session_id === state.activeSessionId)) {
      showWelcome();
    }
    showToast(deleteSessions ? "项目及内部会话已删除" : "项目文件夹已删除，会话已移回主列表");
  } catch (err) {
    showToast(err.message);
  }
}

async function assignSessionProject(sid, projectId) {
  $("projectAssignMenu").classList.add("hidden");
  try {
    await apiFetch(`/api/sessions/${encodeURIComponent(sid)}/project`, {
      method: "POST",
      body: JSON.stringify({ project_id: projectId || null }),
    });
    const target = state.sessions.find((s) => s.session_id === sid);
    if (target) {
      target.project_id = projectId || null;
      if (projectId) target.archived = false;
    }
    renderHistoryList();
    const proj = state.projects.find((p) => p.id === projectId);
    showToast(proj ? `已移入项目「${proj.name}」` : "已移出项目文件夹");
  } catch (err) {
    showToast(err.message);
  }
}

async function deleteSessionFlow(sid) {
  const s = state.sessions.find((x) => x.session_id === sid);
  const label = (s && (s.title || s.scholar_name)) || sid;
  const resDlg = await openDialogModal({
    title: "删除调研记录",
    desc: `确定永久删除「${label}」及其所有报告、证据与本地产物吗？此操作无法撤销。`,
    confirmText: "永久删除",
    danger: true,
  });
  if (!resDlg) return;
  try {
    await apiFetch(`/api/sessions/${encodeURIComponent(sid)}`, { method: "DELETE" });
    state.sessions = state.sessions.filter((x) => x.session_id !== sid);
    if (state.activeSessionId === sid) {
      showWelcome();
    }
    renderHistoryList();
    showToast("调研记录已删除");
  } catch (err) {
    showToast(err.message);
  }
}

function openProjectAssignMenu(sid, anchorBtn) {
  const menu = $("projectAssignMenu");
  const session = state.sessions.find((s) => s.session_id === sid);
  const curPid = (session && session.project_id) || null;
  const rows = state.projects.map(
    (p) =>
      `<button type="button" data-assign-sid="${escapeHtml(sid)}" data-assign-pid="${escapeHtml(p.id)}"><span>${p.id === curPid ? "✓" : "📁"}</span><span>${escapeHtml(truncate(p.name, 16))}</span></button>`
  );
  if (curPid) {
    rows.push(`<button type="button" data-assign-sid="${escapeHtml(sid)}" data-assign-pid=""><span>↩</span><span>移出当前项目</span></button>`);
  }
  if (rows.length) rows.push(`<div class="assign-sep"></div>`);
  rows.push(`<button type="button" data-assign-new="${escapeHtml(sid)}" style="color:var(--accent-ink);font-weight:600"><span>＋</span><span>新建项目并移入…</span></button>`);
  rows.push(`<button type="button" data-archive-sid="${escapeHtml(sid)}" data-archive-next="true" style="color:var(--muted)"><span>📦</span><span>折叠到已归档</span></button>`);
  menu.innerHTML = rows.join("");
  const rect = anchorBtn.getBoundingClientRect();
  const menuW = 212;
  menu.style.right = "auto";
  menu.style.left = `${Math.min(window.innerWidth - menuW - 12, Math.max(12, rect.right + 8))}px`;
  menu.style.top = `${Math.min(window.innerHeight - 210, Math.max(12, rect.top - 4))}px`;
  menu.classList.remove("hidden");
}

async function toggleArchiveSession(sid, archived) {
  $("projectAssignMenu").classList.add("hidden");
  try {
    await apiFetch(`/api/sessions/${encodeURIComponent(sid)}/archive`, {
      method: "POST",
      body: JSON.stringify({ archived }),
    });
    const target = state.sessions.find((s) => s.session_id === sid);
    if (target) target.archived = archived;
    renderHistoryList();
    showToast(archived ? "已折叠到侧栏底部「已归档」" : "已从归档中恢复");
  } catch (err) {
    showToast(err.message);
  }
}

async function loadSessions() {
  try {
    const res = await apiFetch("/api/sessions");
    state.sessions = res.sessions || [];
    renderHistoryList();
  } catch (err) {
    console.warn("Failed to load sessions:", err);
  }
}

/* ==================== Navigation & Composer ==================== */

function closeSSE() {
  if (state.eventSource) {
    state.eventSource.close();
    state.eventSource = null;
  }
}

function showWelcome() {
  closeSSE();
  closeEvidenceDrawer();
  state.activeSessionId = null;
  state.sessionData = null;
  state.liveUsage = null;
  state.quickEcoMode = false;
  $("welcomeView").classList.remove("hidden");
  $("sessionView").classList.add("hidden");
  $("usageCostBar").classList.add("hidden");
  $("topbarTitleGroup").classList.add("hidden");
  $("topbarSep").classList.add("hidden");
  $("topbarSessionTitle").textContent = "";
  $("btnStopRun").classList.add("hidden");
  $("exportWrap").classList.add("hidden");
  $("topbar").classList.remove("bordered");
  renderHistoryList();
  $("welcomeInput").focus();
}

function buildWelcomeOverrides() {
  const overrides = {
    scholar: {},
    scope: {
      include_ecosystem: state.ecoActive,
    },
    budget: {},
  };
  const orcid = $("optOrcid").value.trim();
  const aff = $("optAffiliation").value.trim();
  const yFrom = $("optYearFrom").value.trim();
  const yTo = $("optYearTo").value.trim();
  const maxW = $("optMaxWorks").value.trim();
  const maxFt = $("optMaxFulltexts").value.trim();
  const rolePolicy = $("optRolePolicy").value;
  const focus = $("optFocus").value.trim();
  const watch = $("optWatchlist").value.trim();

  if (orcid) overrides.scholar.orcid = orcid;
  if (aff) overrides.scholar.affiliation = aff;
  if (yFrom) overrides.scope.year_from = parseInt(yFrom, 10);
  if (yTo) overrides.scope.year_to = parseInt(yTo, 10);
  if (maxW) overrides.scope.max_works = parseInt(maxW, 10);
  if (rolePolicy) overrides.scope.work_author_role_policy = rolePolicy;
  if (focus) {
    overrides.focus = focus
      .split(/[,，、;；]/)
      .map((s) => s.trim())
      .filter(Boolean);
  }
  if (watch) {
    overrides.watchlist = watch
      .split(/[,，、;；]/)
      .map((s) => s.trim())
      .filter(Boolean);
  }
  if (maxFt !== "") overrides.scope.max_fulltexts = parseInt(maxFt, 10);
  return overrides;
}

async function startNewSurvey(promptText, useAdvanced = true) {
  const prompt = String(promptText || "").trim();
  const overrides = useAdvanced
    ? buildWelcomeOverrides()
    : { scope: { include_ecosystem: state.ecoActive } };

  if (!prompt && !(overrides.scholar && overrides.scholar.orcid)) {
    showToast("请输入目标学者姓名、ORCID 或调研需求");
    return;
  }

  $("btnWelcomeSend").disabled = true;
  try {
    const data = await apiFetch("/api/sessions", {
      method: "POST",
      body: JSON.stringify({
        prompt,
        overrides,
        use_llm_parser: true,
        model_id: state.selectedModelId,
        reasoning_effort: state.selectedEffort || null,
      }),
    });
    $("welcomeInput").value = "";
    state.quickEcoMode = false;
    state.activeSessionId = data.session_id;
    renderSessionView(data);
    await loadSessions();
    connectSSE(data.session_id);
  } catch (err) {
    showToast(err.message);
  } finally {
    $("btnWelcomeSend").disabled = false;
  }
}

async function runQuickEcosystemDemo(paperTitle = "F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching") {
  closeSSE();
  state.quickEcoMode = true;
  state.activeSessionId = null;
  state.sessionData = null;

  $("welcomeView").classList.add("hidden");
  $("sessionView").classList.remove("hidden");
  $("topbar").classList.add("bordered");
  $("topbarTitleGroup").classList.remove("hidden");
  $("topbarSep").classList.remove("hidden");
  $("topbarSessionTitle").textContent = "快速开源生态分析";
  $("btnStopRun").classList.add("hidden");
  $("exportWrap").classList.add("hidden");

  $("sessionPromptText").textContent = `快速查询论文开源生态影响力：${paperTitle}`;
  $("sessionParsedTags").innerHTML = `<span class="mini-tag">直连 GitHub / HuggingFace / Hacker News</span>`;
  $("sessionErrorBanner").classList.add("hidden");
  $("disambigCard").classList.add("hidden");
  $("thinkingBox").classList.remove("collapsed");
  $("thinkingIndicator").className = "thinking-indicator running";
  $("thinkingLabel").textContent = "正在检索 GitHub、HuggingFace 与 Hacker News 开源生态...";
  $("thinkingMeta").textContent = "免 LLM 直查";
  $("phaseStepper").innerHTML = `<span class="step-chip current">🌐 开源生态检索</span>`;
  $("decisionsBlock").innerHTML = "";
  $("traceLog").innerHTML = "";
  $("resultWorkspace").classList.remove("hidden");
  switchTab("ecosystem");
  $("ecosystemContent").innerHTML = `<div class="eco-card">正在实时查询 GitHub / HuggingFace / Hacker News，请稍候...</div>`;

  try {
    const res = await apiFetch("/api/ecosystem", {
      method: "POST",
      body: JSON.stringify({ paper_title: paperTitle, max_results: 5 }),
    });
    $("thinkingIndicator").className = "thinking-indicator";
    $("thinkingLabel").textContent = "开源生态检索完成";
    $("phaseStepper").innerHTML = `<span class="step-chip done">🌐 开源生态检索完成</span>`;
    $("thinkingBox").classList.add("collapsed");
    state.quickEcoItems = [res.data];
    renderEcosystemTab(state.quickEcoItems);
  } catch (err) {
    $("thinkingIndicator").className = "thinking-indicator failed";
    $("thinkingLabel").textContent = "开源生态检索失败";
    $("sessionErrorBanner").textContent = err.message;
    $("sessionErrorBanner").classList.remove("hidden");
  }
}

/* ==================== Session View & SSE ==================== */

async function openSession(sid) {
  closeSSE();
  closeEvidenceDrawer();
  state.quickEcoMode = false;
  state.activeSessionId = sid;
  renderHistoryList();
  try {
    const data = await apiFetch(`/api/sessions/${encodeURIComponent(sid)}`);
    renderSessionView(data);
    const phase = (data.status && data.status.phase) || "CREATED";
    if (data.running || (!TERMINAL_PHASES.has(phase) && phase !== "NEEDS_DISAMBIGUATION")) {
      connectSSE(sid);
    }
  } catch (err) {
    showToast(err.message);
  }
}

function connectSSE(sid) {
  closeSSE();
  const es = new EventSource(`/api/sessions/${encodeURIComponent(sid)}/events`);
  state.eventSource = es;

  es.addEventListener("trace", (evt) => {
    try {
      const ev = JSON.parse(evt.data);
      appendTraceLine(ev);
    } catch {
      // ignore malformed event
    }
  });

  es.addEventListener("status", (evt) => {
    try {
      const payload = JSON.parse(evt.data);
      updateLiveStatus(
        payload.status || {},
        payload.phase_label,
        payload.running,
        payload.decisions || [],
        payload.usage_summary || null
      );
    } catch {
      // ignore
    }
  });

  es.addEventListener("done", async () => {
    closeSSE();
    if (state.activeSessionId === sid) {
      try {
        const fresh = await apiFetch(`/api/sessions/${encodeURIComponent(sid)}`);
        renderSessionView(fresh);
      } catch {
        // ignore
      }
    }
    loadSessions();
  });

  es.onerror = () => {
    // Allow browser to retry unless already closed; if session ended, refresh
    if (es.readyState === EventSource.CLOSED && state.activeSessionId === sid) {
      loadSessions();
    }
  };
}

function renderSessionView(data) {
  state.sessionData = data;
  state.evidenceMap = new Map();
  for (const ev of data.evidence || []) {
    if (ev && ev.evidence_id) {
      state.evidenceMap.set(ev.evidence_id, ev);
    }
  }

  $("welcomeView").classList.add("hidden");
  $("sessionView").classList.remove("hidden");
  $("topbar").classList.add("bordered");
  $("topbarTitleGroup").classList.remove("hidden");
  $("topbarSep").classList.remove("hidden");

  const summary = data.summary || {};
  const req = data.request || {};
  const status = data.status || {};
  const phase = status.phase || "CREATED";

  $("topbarSessionTitle").textContent = summary.title || summary.scholar_name || data.session_id;
  $("sessionPromptText").textContent =
    data.prompt || `调研学者 ${summary.scholar_name || data.session_id} 的代表作与引用影响力`;

  // Parsed structured tags under user prompt
  const scholar = req.scholar || {};
  const scope = req.scope || {};
  const budget = req.budget || {};
  const tags = [];
  if (scholar.name) tags.push(`学者: ${scholar.name}`);
  if (scholar.orcid) tags.push(`ORCID: ${scholar.orcid}`);
  if (scholar.affiliation) tags.push(`机构: ${scholar.affiliation}`);
  if (scope.year_from || scope.year_to)
    tags.push(`年份: ${scope.year_from || "?"}–${scope.year_to || "?"}`);
  if (scope.max_works) tags.push(`代表作: ${scope.max_works}篇`);
  if (scope.work_author_role_policy) tags.push(`角色策略: ${scope.work_author_role_policy}`);
  if (scope.max_fulltexts != null) tags.push(`全文额度: ${scope.max_fulltexts}`);
  if (scope.include_ecosystem) tags.push("开源生态: 开");
  const uiMeta = data.ui_meta || {};
  if (uiMeta.model) {
    const eff = uiMeta.reasoning_effort ? ` (${EFFORT_LABELS[uiMeta.reasoning_effort] || uiMeta.reasoning_effort}推理)` : "";
    tags.push(`模型: ${uiMeta.model}${eff}`);
  }
  if (uiMeta.report_model && uiMeta.model && uiMeta.report_model !== uiMeta.model) {
    tags.push(`报告模型: ${uiMeta.report_model}`);
  }
  const focusList = Array.isArray(req.focus) ? req.focus : scope.focus;
  if (Array.isArray(focusList) && focusList.length)
    tags.push(`关注: ${focusList.join(" / ")}`);
  $("sessionParsedTags").innerHTML = tags
    .map((t) => `<span class="mini-tag">${escapeHtml(t)}</span>`)
    .join("");

  // Trace log
  const traceEl = $("traceLog");
  traceEl.innerHTML = "";
  for (const ev of data.events || []) {
    appendTraceLine(ev, false);
  }

  updateLiveStatus(
    status,
    data.phase_label,
    data.running,
    data.decisions || [],
    data.usage_summary || null
  );

  // Show export menu if any artifacts exist
  const hasArtifacts = Boolean(data.report_md || (data.evidence && data.evidence.length));
  $("exportWrap").classList.toggle("hidden", !hasArtifacts);

  // Result workspace
  const showResults = Boolean(
    data.report_md ||
      (data.evidence && data.evidence.length) ||
      (data.ecosystem && data.ecosystem.length) ||
      phase === "COMPLETED"
  );
  $("resultWorkspace").classList.toggle("hidden", !showResults);

  // Auto-collapse thinking process once results appear or session reaches any terminal phase
  const shouldCollapseThinking =
    !data.running && (showResults || TERMINAL_PHASES.has(phase));
  $("thinkingBox").classList.toggle("collapsed", shouldCollapseThinking);

  if (showResults) {
    renderReportTab(data);
    renderGraphTab(data);
    renderEcosystemTab(data.ecosystem || [], data);
    renderEvidenceTab(data);
  }
}

function formatTokenCount(n) {
  const num = Number(n || 0);
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(2)}M`;
  if (num >= 10_000) return `${(num / 10_000).toFixed(1)}万`;
  if (num >= 1000) return `${(num / 1000).toFixed(1)}k`;
  return String(num);
}

function renderUsageCostBar(usage) {
  const bar = $("usageCostBar");
  if (!bar) return;
  state.liveUsage = usage || null;
  if (!usage || !usage.total_tokens) {
    bar.classList.add("hidden");
    return;
  }
  bar.classList.remove("hidden");
  const hitPct =
    usage.prompt_tokens > 0 ? `${(Number(usage.cache_hit_rate || 0) * 100).toFixed(0)}%` : "0%";
  const leftParts = [
    usage.model ? `<span class="usage-pill">${escapeHtml(usage.model)}</span>` : "",
    `<span>总 Token <strong>${formatTokenCount(usage.total_tokens)}</strong></span>`,
    usage.prompt_tokens
      ? `<span style="color:var(--muted)">输入 ${formatTokenCount(usage.prompt_tokens)}（缓存命中 ${hitPct}）· 输出 ${formatTokenCount(usage.completion_tokens)}</span>`
      : "",
  ].filter(Boolean);
  $("usageCostTokens").innerHTML = leftParts.join(" ");
  const cny = Number(usage.cost_cny || 0).toFixed(2);
  const usd = Number(usage.cost_usd || 0).toFixed(4);
  $("usageCostMoney").textContent = `预估花费 ¥${cny} ($${usd})`;
}

function updateLiveStatus(status, phaseLabel, running, decisions, usageSummary = null) {
  const phase = status.phase || "CREATED";
  const isTerminal = TERMINAL_PHASES.has(phase);
  const isActiveRun = Boolean(running && !isTerminal);
  const indicator = $("thinkingIndicator");
  indicator.className = "thinking-indicator";
  if (isActiveRun) indicator.classList.add("running");
  else if (phase === "NEEDS_DISAMBIGUATION") indicator.classList.add("paused");
  else if (phase === "FAILED" || phase === "CANCELLED" || phase === "BUDGET_EXHAUSTED")
    indicator.classList.add("failed");

  const labelPrefix = isActiveRun
    ? `正在执行 · ${phaseLabel || phase}`
    : phase === "COMPLETED"
    ? `已完成自主调研与核验（${(decisions || []).length} 项关键决策）`
    : phaseLabel || phase;
  $("thinkingLabel").textContent = labelPrefix;

  const prog = status.progress || {};
  const bdg = status.budget || {};
  const metaParts = [];
  if (prog.works_selected || prog.works_total)
    metaParts.push(`代表作 ${prog.works_selected || prog.works_total}`);
  if (prog.fulltext_checked || prog.fulltexts_done)
    metaParts.push(`全文 ${prog.fulltext_checked || prog.fulltexts_done}`);
  if (prog.evidence_count) metaParts.push(`证据 ${prog.evidence_count}`);
  const toolCalls = bdg.tool_calls ?? bdg.tool_calls_used;
  const llmCalls = bdg.llm_calls ?? bdg.llm_calls_used;
  if (toolCalls) metaParts.push(`工具 ${toolCalls}`);
  if (llmCalls) metaParts.push(`LLM ${llmCalls}`);
  $("thinkingMeta").textContent = metaParts.join(" · ");

  $("btnStopRun").classList.toggle("hidden", !isActiveRun);
  if (usageSummary) {
    renderUsageCostBar(usageSummary);
  } else if (bdg.llm_tokens) {
    renderUsageCostBar({
      model: (state.sessionData && state.sessionData.ui_meta && state.sessionData.ui_meta.model) || "",
      total_tokens: bdg.llm_tokens,
      prompt_tokens: 0,
      completion_tokens: 0,
      cache_hit_rate: 0,
      cost_usd: 0,
      cost_cny: 0,
    });
  } else {
    renderUsageCostBar(null);
  }

  // Error banner (supports status.last_error.message and status.error)
  const errEl = $("sessionErrorBanner");
  const errMsg =
    (status.last_error && status.last_error.message) || status.error || "";
  if (errMsg && (phase === "FAILED" || phase === "BUDGET_EXHAUSTED")) {
    const hint =
      phase === "BUDGET_EXHAUSTED"
        ? "（可在左下角「设置 → 默认范围与规则」调大 Token 预算上限后重新发起）"
        : "";
    errEl.textContent = `执行提示 (${phase})：${errMsg}${hint}`;
    errEl.classList.remove("hidden");
  } else {
    errEl.classList.add("hidden");
  }

  if (isTerminal) {
    $("thinkingBox").classList.add("collapsed");
  }

  renderPhaseStepper(phase);
  renderDecisions(decisions || []);
  renderDisambigCard(status);

  // Sync cute owl pet mood with live survey status
  if (isActiveRun) {
    setPetMood("thinking");
  } else if (phase === "NEEDS_DISAMBIGUATION") {
    setPetMood("idle");
    petSay("发现同名学者啦，快帮我选一下目标学者吧~", 4200);
  } else if (phase === "COMPLETED") {
    if (state.activeSessionId && petState.lastCelebratedSid !== state.activeSessionId) {
      petState.lastCelebratedSid = state.activeSessionId;
      petCelebrate("调研完成啦！所有证据与报告都核查完毕 🎓");
    } else {
      setPetMood("happy", 1600);
    }
  } else {
    setPetMood("idle");
  }
}

function renderPhaseStepper(currentPhase) {
  const idx = PHASE_ORDER.indexOf(currentPhase);
  const completedAll = currentPhase === "COMPLETED";
  $("phaseStepper").innerHTML = PHASE_STEPS.map((step, i) => {
    let cls = "step-chip";
    if (completedAll || (idx >= 0 && i < idx)) cls += " done";
    else if (step.id === currentPhase) cls += " current";
    return `<span class="${cls}">${completedAll || (idx >= 0 && i < idx) ? "✓ " : ""}${step.label}</span>`;
  }).join("");
}

function renderDecisions(decisions) {
  const el = $("decisionsBlock");
  if (!decisions.length) {
    el.innerHTML = `<div class="history-empty" style="padding:8px 0;text-align:left;">暂无特别自主决策事件记录。</div>`;
    return;
  }
  el.innerHTML = decisions
    .slice(-14)
    .map((d) => {
      const badge = DECISION_BADGE[d.kind] || { text: "自主决策", cls: "" };
      return `
        <div class="decision-item">
          <span class="decision-badge ${badge.cls}">${escapeHtml(badge.text)}</span>
          <div><strong>${escapeHtml(d.title)}</strong>${d.detail ? ` — <span style="color:var(--muted)">${escapeHtml(d.detail)}</span>` : ""}</div>
        </div>`;
    })
    .join("");
}

function appendTraceLine(ev, autoScroll = true) {
  const log = $("traceLog");
  const type = ev.type || "event";
  let text = "";
  if (type === "state") {
    text = `[状态] ${ev.phase || ""} ${ev.message || ""}`;
  } else if (type === "tool_call") {
    text = `[工具] ${ev.tool || ""} (${ev.ok ? "ok" : "err"}, ${ev.duration_ms || 0}ms)`;
  } else if (type === "warning") {
    text = `[提示] ${ev.code || ""}: ${ev.message || ""}`;
  } else {
    text = `[${type}] ${ev.message || ev.phase || ""}`;
  }
  const div = document.createElement("div");
  div.className = "trace-line";
  div.textContent = `#${ev.seq || "-"} ${text}`;
  log.appendChild(div);
  if (autoScroll) log.scrollTop = log.scrollHeight;
}

function renderDisambigCard(status) {
  const card = $("disambigCard");
  const list = $("disambigList");
  const candidates = Array.isArray(status.candidates) ? status.candidates : [];
  if (status.phase !== "NEEDS_DISAMBIGUATION" || !candidates.length) {
    card.classList.add("hidden");
    return;
  }
  card.classList.remove("hidden");
  list.innerHTML = candidates
    .map((c) => {
      const aff = (c.affiliations || []).slice(0, 2).join(" / ") || "机构未知";
      const stats = [
        c.orcid ? `ORCID: ${c.orcid}` : null,
        c.works_count != null ? `论文 ${c.works_count}` : null,
        c.cited_by_count != null ? `总引 ${c.cited_by_count}` : null,
        c.h_index != null ? `h=${c.h_index}` : null,
      ]
        .filter(Boolean)
        .join(" · ");
      return `
        <div class="disambig-item">
          <div>
            <strong>${escapeHtml(c.name || c.author_id)}</strong>
            <div class="disambig-meta">${escapeHtml(aff)}</div>
            <div class="disambig-meta">${escapeHtml(stats || c.author_id)}</div>
          </div>
          <button type="button" class="primary-btn" data-pick-author="${escapeHtml(c.author_id)}">选择并继续</button>
        </div>`;
    })
    .join("");
}

async function handleDisambiguatePick(authorId) {
  if (!state.activeSessionId) return;
  try {
    showToast("已确认学者身份，正在恢复调研...");
    const res = await apiFetch(
      `/api/sessions/${encodeURIComponent(state.activeSessionId)}/disambiguate`,
      {
        method: "POST",
        body: JSON.stringify({ author_id: authorId }),
      }
    );
    if (res.session) renderSessionView(res.session);
    connectSSE(state.activeSessionId);
    loadSessions();
  } catch (err) {
    showToast(err.message);
  }
}

/* ==================== Tab 1: Report & Safe Markdown ==================== */

function renderInlineMd(raw) {
  let s = escapeHtml(raw);
  // Inline code
  s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
  // Links [text](url)
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  // Bold & italic
  s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  // Clickable evidence citations [E0001], [E0001, E0002], or [E0001、E0002]
  s = s.replace(/\[(E\d{4,}(?:\s*[,，、]\s*E\d{4,})*)\]/g, (_m, inner) => {
    return inner
      .split(/\s*[,，、]\s*/)
      .map((eid) => `<button type="button" class="ev-chip" data-eid="${eid}">${eid}</button>`)
      .join(" ");
  });
  return s;
}

function renderMarkdown(md) {
  if (!md || !md.trim()) {
    return `<p style="color:var(--muted)">报告尚未生成，调研完成后将自动在此展示。</p>`;
  }
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Fenced code block
    if (/^```/.test(line.trim())) {
      const buf = [];
      i += 1;
      while (i < lines.length && !/^```/.test(lines[i].trim())) {
        buf.push(escapeHtml(lines[i]));
        i += 1;
      }
      i += 1;
      out.push(`<pre><code>${buf.join("\n")}</code></pre>`);
      continue;
    }

    // Blank line
    if (!line.trim()) {
      i += 1;
      continue;
    }

    // Horizontal rule
    if (/^---+$/.test(line.trim())) {
      out.push("<hr />");
      i += 1;
      continue;
    }

    // Heading
    const hm = line.match(/^(#{1,4})\s+(.+)$/);
    if (hm) {
      const level = hm[1].length;
      out.push(`<h${level}>${renderInlineMd(hm[2].trim())}</h${level}>`);
      i += 1;
      continue;
    }

    // Blockquote
    if (/^>\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) {
        buf.push(renderInlineMd(lines[i].replace(/^>\s?/, "")));
        i += 1;
      }
      out.push(`<blockquote>${buf.join("<br />")}</blockquote>`);
      continue;
    }

    // Markdown Table
    if (
      line.includes("|") &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])
    ) {
      const parseRow = (r) =>
        r
          .trim()
          .replace(/^\|/, "")
          .replace(/\|$/, "")
          .split("|")
          .map((c) => c.trim());
      const headers = parseRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
        rows.push(parseRow(lines[i]));
        i += 1;
      }
      const thead = `<thead><tr>${headers.map((h) => `<th>${renderInlineMd(h)}</th>`).join("")}</tr></thead>`;
      const tbody = `<tbody>${rows
        .map((r) => `<tr>${r.map((c) => `<td>${renderInlineMd(c)}</td>`).join("")}</tr>`)
        .join("")}</tbody>`;
      out.push(`<div class="table-scroll"><table>${thead}${tbody}</table></div>`);
      continue;
    }

    // Unordered list
    if (/^\s*[-*+]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(`<li>${renderInlineMd(lines[i].replace(/^\s*[-*+]\s+/, ""))}</li>`);
        i += 1;
      }
      out.push(`<ul>${items.join("")}</ul>`);
      continue;
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(`<li>${renderInlineMd(lines[i].replace(/^\s*\d+\.\s+/, ""))}</li>`);
        i += 1;
      }
      out.push(`<ol>${items.join("")}</ol>`);
      continue;
    }

    // Paragraph
    const pBuf = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,4}\s+|>\s?|```|---+$|\s*[-*+]\s+|\s*\d+\.\s+)/.test(lines[i])
    ) {
      pBuf.push(renderInlineMd(lines[i]));
      i += 1;
    }
    out.push(`<p>${pBuf.join("<br />")}</p>`);
  }

  return out.join("\n");
}

function renderReportTab(data) {
  const cov = (data.manifest && data.manifest.coverage) || {};
  const graphStats = (data.graph && data.graph.stats) || {};
  const evList = data.evidence || [];
  const fulltextCnt = evList.filter((e) => e.verification === "fulltext").length;
  const kpis = [
    { num: graphStats.works ?? (data.citations && data.citations.works ? data.citations.works.length : 0), lbl: "代表作篇数" },
    { num: evList.length, lbl: "归档证据条数" },
    { num: cov.unique_citing_papers_positive ?? graphStats.positive_nodes ?? 0, lbl: "实质性正向论文" },
    { num: fulltextCnt, lbl: "正文全文核查" },
    { num: graphStats.high_impact_nodes ?? 0, lbl: "高影响/头衔引用" },
    { num: (data.ecosystem || []).length, lbl: "开源生态覆盖" },
  ];
  $("reportKpiStrip").innerHTML = kpis
    .map(
      (k) => `<div class="kpi-tile"><div class="kpi-num">${escapeHtml(k.num)}</div><div class="kpi-lbl">${escapeHtml(k.lbl)}</div></div>`
    )
    .join("");
  $("reportArticle").innerHTML = renderMarkdown(data.report_md || "");
}

/* ==================== Tab 2: Flagship Citation Relationship Graph ==================== */

const graphState = {
  layout: "flow",
  zoom: 1,
  panX: 0,
  panY: 0,
  vbW: 940,
  vbH: 520,
  nodeIndex: new Map(),
  edges: [],
  parentByCiting: new Map(),
  childrenByWork: new Map(),
};

function computeWorkRelationCounts(evidenceList) {
  const byWork = new Map();
  for (const ev of evidenceList || []) {
    const target = ev.target || {};
    const tid = String(ev.target_paper_id || target.paper_id || "");
    if (!tid) continue;
    if (!byWork.has(tid)) byWork.set(tid, {});
    const counts = byWork.get(tid);
    const rels = Array.isArray(ev.relations) && ev.relations.length ? ev.relations : ["unknown"];
    const prio = [
      "positive_evaluation",
      "extension",
      "method_use",
      "data_reuse",
      "limitation",
      "background",
      "unknown",
    ];
    const primary = prio.find((r) => rels.includes(r)) || rels[0];
    counts[primary] = (counts[primary] || 0) + 1;
  }
  return byWork;
}

function renderGraphTab(data) {
  graphState.zoom = 1;
  graphState.panX = 0;
  graphState.panY = 0;
  updateGraphZoomLabel();
  renderCitationGraph(data.graph || { nodes: [], edges: [] }, $("graphFilter").value);

  const works = (data.citations && data.citations.works) || [];
  const grid = $("worksOverviewGrid");
  if (!works.length) {
    grid.innerHTML = "";
    return;
  }
  const relByWork = computeWorkRelationCounts(data.evidence || []);
  const relOrder = [
    "positive_evaluation",
    "extension",
    "method_use",
    "data_reuse",
    "background",
    "limitation",
    "unknown",
  ];

  grid.innerHTML = works
    .map((w) => {
      const pid = String(w.target_paper_id || "");
      const meta = [
        w.year ? `${w.year}` : null,
        w.venue ? truncate(w.venue, 28) : null,
        w.citation_count != null ? `被引 ${w.citation_count}` : null,
        w.returned != null ? `已抽样 ${w.returned}` : null,
        w.fulltext_checked != null ? `全文核查 ${w.fulltext_checked}` : null,
      ]
        .filter(Boolean)
        .map((x) => `<span>${escapeHtml(x)}</span>`)
        .join("");

      const counts = relByWork.get(pid) || {};
      const total = Object.values(counts).reduce((a, b) => a + b, 0);
      let distHtml = "";
      if (total > 0) {
        const segs = relOrder
          .filter((r) => counts[r] > 0)
          .map((r) => {
            const pct = ((counts[r] / total) * 100).toFixed(1);
            const info = REL_META[r] || REL_META.unknown;
            return `<span class="work-dist-seg" style="width:${pct}%;background:${info.color}" title="${info.label}: ${counts[r]} (${pct}%)"></span>`;
          })
          .join("");
        const legend = relOrder
          .filter((r) => counts[r] > 0)
          .map((r) => {
            const info = REL_META[r] || REL_META.unknown;
            return `<span class="legend-item"><i class="dot" style="background:${info.color}"></i>${info.label} ${counts[r]}</span>`;
          })
          .join("");
        distHtml = `<div class="work-dist-bar">${segs}</div><div class="work-dist-legend">${legend}</div>`;
      }

      return `
        <div class="work-card">
          <div class="work-card-title">${escapeHtml(w.target_title || pid)}</div>
          <div class="work-card-meta">${meta}</div>
          ${distHtml}
        </div>`;
    })
    .join("");
}

function updateGraphZoomLabel() {
  const lbl = $("graphZoomLabel");
  if (lbl) lbl.textContent = `${Math.round(graphState.zoom * 100)}%`;
}

function applyGraphTransform() {
  const vp = document.getElementById("graphViewport");
  if (!vp) return;
  const cx = (graphState.vbW || 960) / 2;
  const cy = (graphState.vbH || 600) / 2;
  const z = graphState.zoom;
  const tx = graphState.panX + cx * (1 - z);
  const ty = graphState.panY + cy * (1 - z);
  vp.setAttribute(
    "transform",
    `translate(${tx.toFixed(1)} ${ty.toFixed(1)}) scale(${z.toFixed(3)})`
  );
  updateGraphZoomLabel();
}

function buildWorkMiniBarSvg(paperId, x, y, w, h, relByWork) {
  const counts = relByWork.get(String(paperId || "")) || {};
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  if (!total) return "";
  const order = [
    "positive_evaluation",
    "extension",
    "method_use",
    "data_reuse",
    "background",
    "limitation",
    "unknown",
  ];
  let curX = x;
  const rects = [];
  for (const r of order) {
    if (!counts[r]) continue;
    const segW = (counts[r] / total) * w;
    const color = (REL_META[r] && REL_META[r].color) || "#9ca3af";
    rects.push(`<rect x="${curX.toFixed(1)}" y="${y}" width="${Math.max(2, segW).toFixed(1)}" height="${h}" rx="2" fill="${color}" />`);
    curX += segW;
  }
  return rects.join("");
}

function renderCitationGraph(graph, filter = "all") {
  const stage = $("graphStage");
  const allNodes = graph.nodes || [];
  const allEdges = graph.edges || [];
  const scholar = allNodes.find((n) => n.type === "scholar");
  const works = allNodes.filter((n) => n.type === "work");
  let citings = allNodes.filter((n) => n.type === "citing");

  if (filter === "positive") {
    citings = citings.filter((c) => c.is_positive);
  } else if (filter === "high_impact") {
    citings = citings.filter((c) => c.is_high_impact || (c.verified_honors && c.verified_honors.length));
  }

  if (!scholar && !works.length && !citings.length) {
    stage.innerHTML = `<div class="history-empty" style="padding:48px">暂无引用关系图谱数据</div>`;
    return;
  }

  // Index topology for hover spotlighting & tooltips
  graphState.nodeIndex = new Map();
  for (const n of [scholar, ...works, ...citings].filter(Boolean)) {
    graphState.nodeIndex.set(n.id, n);
  }
  graphState.edges = allEdges;
  graphState.parentByCiting = new Map();
  graphState.childrenByWork = new Map();
  for (const e of allEdges) {
    if (e.relation !== "representative_work") {
      graphState.parentByCiting.set(e.target, e.source);
      if (!graphState.childrenByWork.has(e.source)) graphState.childrenByWork.set(e.source, []);
      graphState.childrenByWork.get(e.source).push(e.target);
    }
  }

  const relByWork = computeWorkRelationCounts((state.sessionData && state.sessionData.evidence) || []);

  if (graphState.layout === "radial") {
    renderRadialGraphSvg(stage, scholar, works, citings, allEdges, relByWork);
  } else {
    renderFlowGraphSvg(stage, scholar, works, citings, allEdges, relByWork);
  }
  applyGraphTransform();
}

function renderFlowGraphSvg(stage, scholar, works, citings, allEdges, relByWork) {
  const colX = { scholar: 28, work: 282, citing: 584 };
  const cardW = { scholar: 198, work: 236, citing: 326 };
  const cardH = { scholar: 86, work: 74, citing: 58 };
  const gapY = 14;
  const padY = 30;

  const citingCount = Math.max(citings.length, 1);
  const workCount = Math.max(works.length, 1);
  const contentH = Math.max(
    460,
    citingCount * (cardH.citing + gapY) + padY * 2,
    workCount * (cardH.work + 34) + padY * 2
  );
  const svgW = 940;

  const pos = new Map();
  if (scholar) {
    pos.set(scholar.id, {
      x: colX.scholar,
      y: Math.round(contentH / 2 - cardH.scholar / 2),
      w: cardW.scholar,
      h: cardH.scholar,
    });
  }

  const workSpan = works.length ? (contentH - padY * 2) / works.length : 0;
  works.forEach((w, idx) => {
    const cy = padY + workSpan * (idx + 0.5) - cardH.work / 2;
    pos.set(w.id, { x: colX.work, y: Math.round(cy), w: cardW.work, h: cardH.work });
  });

  const workIdxMap = new Map(works.map((w, i) => [w.id, i]));
  citings.sort((a, b) => {
    const wa = workIdxMap.get(graphState.parentByCiting.get(a.id)) ?? 99;
    const wb = workIdxMap.get(graphState.parentByCiting.get(b.id)) ?? 99;
    if (wa !== wb) return wa - wb;
    return Number(Boolean(b.is_high_impact)) - Number(Boolean(a.is_high_impact));
  });

  const citingTotalH = citings.length * cardH.citing + Math.max(0, citings.length - 1) * gapY;
  const citingStartY = Math.max(padY, Math.round((contentH - citingTotalH) / 2));
  citings.forEach((c, idx) => {
    pos.set(c.id, {
      x: colX.citing,
      y: citingStartY + idx * (cardH.citing + gapY),
      w: cardW.citing,
      h: cardH.citing,
    });
  });

  const visibleIds = new Set(pos.keys());
  const edgesSvg = [];
  const nodesSvg = [];

  for (const e of allEdges) {
    if (!visibleIds.has(e.source) || !visibleIds.has(e.target)) continue;
    const s = pos.get(e.source);
    const t = pos.get(e.target);
    const x1 = s.x + s.w;
    const y1 = s.y + s.h / 2;
    const x2 = t.x;
    const y2 = t.y + t.h / 2;
    const dx = Math.max(40, (x2 - x1) * 0.48);
    const targetNode = graphState.nodeIndex.get(e.target);
    const isFulltext = targetNode && targetNode.verification === "fulltext";
    const color =
      e.relation === "representative_work"
        ? "var(--border-strong)"
        : (REL_META[e.relation] && REL_META[e.relation].color) || "#9ca3af";
    const strokeW = e.relation === "representative_work" ? 2 : e.is_positive ? 2.4 : 1.4;
    const dash = e.relation !== "representative_work" && !isFulltext ? 'stroke-dasharray="5 4"' : "";
    const opacity = e.relation === "representative_work" ? 0.8 : e.is_positive ? 0.85 : 0.48;
    edgesSvg.push(
      `<path class="graph-edge" data-source="${escapeHtml(e.source)}" data-target="${escapeHtml(e.target)}" d="M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}" fill="none" stroke="${color}" stroke-width="${strokeW}" stroke-opacity="${opacity}" ${dash} />`
    );
  }

  // Scholar Root Node
  if (scholar) {
    const p = pos.get(scholar.id);
    const sub = [
      scholar.subtitle ? truncate(scholar.subtitle, 22) : null,
      scholar.h_index != null ? `h=${scholar.h_index}` : null,
      scholar.cited_by_count != null ? `总引 ${scholar.cited_by_count}` : null,
    ]
      .filter(Boolean)
      .join(" · ");
    nodesSvg.push(`
      <g class="graph-node" data-node-id="${escapeHtml(scholar.id)}">
        <rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" rx="15" fill="var(--accent)" />
        <rect x="${p.x + 1}" y="${p.y + 1}" width="${p.w - 2}" height="${p.h - 2}" rx="14" fill="none" stroke="rgba(255,255,255,0.2)" />
        <text x="${p.x + 15}" y="${p.y + 24}" fill="rgba(255,255,255,0.78)" font-size="10" font-weight="600" letter-spacing="0.6">TARGET SCHOLAR</text>
        <text x="${p.x + 15}" y="${p.y + 47}" fill="#ffffff" font-size="15.5" font-weight="700">${escapeHtml(truncate(scholar.label, 18))}</text>
        <text x="${p.x + 15}" y="${p.y + 68}" fill="rgba(255,255,255,0.88)" font-size="10.8">${escapeHtml(truncate(sub || "目标学者", 28))}</text>
      </g>`);
  }

  // Representative Work Nodes (with embedded 7-class mini distribution bar!)
  for (const w of works) {
    const p = pos.get(w.id);
    const meta = [w.year, w.citation_count != null ? `被引 ${w.citation_count}` : null]
      .filter(Boolean)
      .join(" · ");
    const miniBar = buildWorkMiniBarSvg(w.paper_id, p.x + 12, p.y + p.h - 11, p.w - 24, 4.5, relByWork);
    nodesSvg.push(`
      <g class="graph-node" data-node-id="${escapeHtml(w.id)}" style="cursor:pointer">
        <rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" rx="13" fill="var(--surface)" stroke="var(--border-strong)" stroke-width="1.4" />
        <text x="${p.x + 13}" y="${p.y + 24}" fill="var(--text)" font-size="12.5" font-weight="600">${escapeHtml(truncate(w.label, 27))}</text>
        <text x="${p.x + 13}" y="${p.y + 44}" fill="var(--muted)" font-size="11">${escapeHtml(meta || "代表作")}</text>
        ${miniBar}
      </g>`);
  }

  // Citing Papers / Notable Scholars
  for (const c of citings) {
    const p = pos.get(c.id);
    const relInfo = REL_META[c.primary_relation] || REL_META.unknown;
    const isStar = Boolean(c.is_high_impact || (c.verified_honors && c.verified_honors.length));
    const borderCol = isStar ? "#f59e0b" : relInfo.color;
    const firstEid = (c.evidence_ids && c.evidence_ids[0]) || "";
    const honorTxt =
      c.verified_honors && c.verified_honors.length ? `★ ${c.verified_honors[0]}` : "";
    const authorTxt = [
      c.notable_author ? truncate(c.notable_author, 18) : null,
      honorTxt || (c.notable_h_index != null ? `h=${c.notable_h_index}` : null),
      relInfo.label,
    ]
      .filter(Boolean)
      .join(" · ");
    nodesSvg.push(`
      <g class="graph-node graph-citing-node" data-node-id="${escapeHtml(c.id)}" data-eid="${escapeHtml(firstEid)}" style="cursor:${firstEid ? "pointer" : "default"}">
        <rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" rx="12" fill="var(--surface)" stroke="${borderCol}" stroke-width="${isStar ? 2.1 : 1.35}" />
        <rect x="${p.x}" y="${p.y + 8}" width="4" height="${p.h - 16}" rx="2" fill="${relInfo.color}" />
        <text x="${p.x + 14}" y="${p.y + 23}" fill="var(--text)" font-size="12" font-weight="600">${escapeHtml(truncate(c.label, 34))}</text>
        <text x="${p.x + 14}" y="${p.y + 42}" fill="${isStar ? "var(--amber)" : "var(--muted)"}" font-size="10.8">${escapeHtml(truncate(authorTxt, 42))}</text>
        ${firstEid ? `<text x="${p.x + p.w - 10}" y="${p.y + 19}" text-anchor="end" fill="var(--blue)" font-size="10" font-family="monospace" font-weight="600">${escapeHtml(firstEid)}</text>` : ""}
      </g>`);
  }

  if (!citings.length) {
    nodesSvg.push(
      `<text x="${colX.citing + 20}" y="${Math.round(contentH / 2)}" fill="var(--muted)" font-size="13">当前筛选条件下暂无引用节点</text>`
    );
  }

  graphState.vbW = svgW;
  graphState.vbH = contentH;
  stage.innerHTML = `<svg id="citationGraphSvg" viewBox="0 0 ${svgW} ${contentH}" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg"><g id="graphViewport">${edgesSvg.join("")}${nodesSvg.join("")}</g></svg>`;
}

function renderRadialGraphSvg(stage, scholar, works, citings, allEdges, relByWork) {
  const denseExtra = Math.max(0, citings.length - 12) * 14;
  const svgW = 1180 + denseExtra * 2;
  const svgH = 790 + denseExtra * 2;
  const cx = svgW / 2;
  const cy = svgH / 2;
  const rWork = (works.length <= 2 ? 196 : 212) + Math.min(48, denseExtra * 0.35);
  const rCitingBase = 324 + Math.min(120, denseExtra * 0.75);
  const rCitingOuter = rCitingBase + 34;

  const pos = new Map();
  if (scholar) pos.set(scholar.id, { x: cx, y: cy });

  const workAngles = new Map();
  const workCount = Math.max(works.length, 1);
  // Orient 2 works horizontally (left/right) for grand symmetric breadth; >=3 works evenly around circle
  const startOffset = workCount === 2 ? Math.PI : -Math.PI / 2;
  works.forEach((w, idx) => {
    const ang = startOffset + (idx / workCount) * Math.PI * 2;
    workAngles.set(w.id, ang);
    pos.set(w.id, {
      x: cx + rWork * Math.cos(ang),
      y: cy + rWork * Math.sin(ang),
      ang,
    });
  });

  // Group citings by work so each work's citings fan out gracefully across its angular sector
  const citingsByWork = new Map();
  for (const w of works) citingsByWork.set(w.id, []);
  for (const c of citings) {
    const wid = graphState.parentByCiting.get(c.id) || (works[0] && works[0].id);
    if (wid) {
      if (!citingsByWork.has(wid)) citingsByWork.set(wid, []);
      citingsByWork.get(wid).push(c);
    }
  }

  const sectorSpan = (Math.PI * 2) / workCount;
  for (const [wid, list] of citingsByWork.entries()) {
    list.sort((a, b) => Number(Boolean(b.is_high_impact)) - Number(Boolean(a.is_high_impact)));
    const baseAng = workAngles.get(wid) ?? 0;
    const maxSpread = workCount === 1 ? Math.PI * 1.72 : Math.min(sectorSpan * 0.86, Math.PI * 0.92);
    const spread = Math.min(maxSpread, Math.max(0.58, list.length * 0.24));
    list.forEach((c, idx) => {
      const frac = list.length === 1 ? 0 : idx / (list.length - 1) - 0.5;
      const ang = baseAng + frac * spread;
      const rNode = list.length >= 7 && idx % 2 === 1 ? rCitingOuter : rCitingBase;
      pos.set(c.id, {
        x: cx + rNode * Math.cos(ang),
        y: cy + rNode * Math.sin(ang),
        ang,
        rNode,
      });
    });
  }

  const visibleIds = new Set(pos.keys());
  const defsSvg = `
    <defs>
      <radialGradient id="scholarNebula" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="var(--accent)" stop-opacity="0.14" />
        <stop offset="55%" stop-color="var(--accent)" stop-opacity="0.04" />
        <stop offset="100%" stop-color="var(--accent)" stop-opacity="0" />
      </radialGradient>
      <filter id="cardDrop" x="-15%" y="-15%" width="130%" height="140%">
        <feDropShadow dx="0" dy="4" stdDeviation="6" flood-color="#0d1321" flood-opacity="0.10" />
      </filter>
      <filter id="hubGlow" x="-30%" y="-30%" width="160%" height="160%">
        <feDropShadow dx="0" dy="6" stdDeviation="12" flood-color="#b5192c" flood-opacity="0.28" />
      </filter>
    </defs>`;

  const bgParts = [
    `<circle cx="${cx}" cy="${cy}" r="395" fill="url(#scholarNebula)" />`,
    `<circle cx="${cx}" cy="${cy}" r="${rWork}" fill="none" stroke="var(--border-strong)" stroke-width="1" stroke-dasharray="3 6" opacity="0.55" />`,
    `<circle cx="${cx}" cy="${cy}" r="${rCitingBase}" fill="none" stroke="var(--border)" stroke-width="1.1" stroke-dasharray="4 7" opacity="0.65" />`,
    `<circle cx="${cx}" cy="${cy}" r="${rCitingOuter + 14}" fill="none" stroke="var(--border)" stroke-width="0.8" opacity="0.35" />`,
    `<text x="${cx}" y="${cy - rWork - 8}" text-anchor="middle" fill="var(--muted)" font-size="9.5" letter-spacing="2.2" opacity="0.65">REPRESENTATIVE WORKS</text>`,
    `<text x="${cx}" y="${cy - rCitingBase - 10}" text-anchor="middle" fill="var(--muted)" font-size="9.5" letter-spacing="2.4" opacity="0.6">CITING IMPACT CONSTELLATION</text>`,
  ];
  // Delicate compass tick marks along outer orbit
  for (let deg = 0; deg < 360; deg += 15) {
    const rad = (deg * Math.PI) / 180;
    const major = deg % 45 === 0;
    const r1 = rCitingOuter + 14;
    const r2 = r1 + (major ? 7 : 3.5);
    bgParts.push(
      `<line x1="${(cx + r1 * Math.cos(rad)).toFixed(1)}" y1="${(cy + r1 * Math.sin(rad)).toFixed(1)}" x2="${(cx + r2 * Math.cos(rad)).toFixed(1)}" y2="${(cy + r2 * Math.sin(rad)).toFixed(1)}" stroke="var(--border-strong)" stroke-width="${major ? 1.2 : 0.7}" opacity="0.45" />`
    );
  }

  const edgesSvg = [];
  const nodesSvg = [];

  for (const e of allEdges) {
    if (!visibleIds.has(e.source) || !visibleIds.has(e.target)) continue;
    const s = pos.get(e.source);
    const t = pos.get(e.target);
    const targetNode = graphState.nodeIndex.get(e.target);
    const isFulltext = targetNode && targetNode.verification === "fulltext";
    const isRep = e.relation === "representative_work";
    const color = isRep
      ? "var(--accent)"
      : (REL_META[e.relation] && REL_META[e.relation].color) || "#9ca3af";
    const strokeW = isRep ? 2.4 : e.is_positive ? 2.6 : 1.45;
    const dash = !isRep && !isFulltext ? 'stroke-dasharray="5 4"' : "";
    const opacity = isRep ? 0.42 : e.is_positive ? 0.85 : 0.46;
    // Smooth organic sweeping cubic Bezier curve
    const mx = (s.x + t.x) / 2;
    const my = (s.y + t.y) / 2;
    const vx = t.x - s.x;
    const vy = t.y - s.y;
    const bend = isRep ? 0.0 : 0.14;
    const c1x = mx - vy * bend;
    const c1y = my + vx * bend;
    edgesSvg.push(
      `<path class="graph-edge" data-source="${escapeHtml(e.source)}" data-target="${escapeHtml(e.target)}" d="M ${s.x.toFixed(1)} ${s.y.toFixed(1)} Q ${c1x.toFixed(1)} ${c1y.toFixed(1)} ${t.x.toFixed(1)} ${t.y.toFixed(1)}" fill="none" stroke="${color}" stroke-width="${strokeW}" stroke-opacity="${opacity}" stroke-linecap="round" ${dash} />`
    );
  }

  // Commanding Central Scholar Medallion
  if (scholar) {
    const statLine = [
      scholar.h_index != null ? `h=${scholar.h_index}` : null,
      scholar.cited_by_count != null ? `被引 ${scholar.cited_by_count}` : null,
    ]
      .filter(Boolean)
      .join(" · ");
    nodesSvg.push(`
      <g class="graph-node" data-node-id="${escapeHtml(scholar.id)}" filter="url(#hubGlow)">
        <circle cx="${cx}" cy="${cy}" r="74" fill="none" stroke="var(--accent)" stroke-opacity="0.18" stroke-width="1.5" stroke-dasharray="4 4" />
        <circle cx="${cx}" cy="${cy}" r="64" fill="var(--accent)" />
        <circle cx="${cx}" cy="${cy}" r="58" fill="none" stroke="rgba(255,255,255,0.22)" stroke-width="1.2" />
        <text x="${cx}" y="${cy - 20}" text-anchor="middle" fill="rgba(255,255,255,0.75)" font-size="8.8" font-weight="600" letter-spacing="1.2">SCHOLAR</text>
        <text x="${cx}" y="${cy + 3}" text-anchor="middle" fill="#ffffff" font-size="17" font-weight="700">${escapeHtml(truncate(scholar.label, 12))}</text>
        <text x="${cx}" y="${cy + 23}" text-anchor="middle" fill="rgba(255,255,255,0.9)" font-size="10.8">${escapeHtml(statLine || truncate(scholar.subtitle || "目标学者", 14))}</text>
      </g>`);
  }

  // Sculpted Inner Ring Work Cards
  for (const w of works) {
    const p = pos.get(w.id);
    const rw = 176;
    const rh = 60;
    const miniBar = buildWorkMiniBarSvg(w.paper_id, p.x - rw / 2 + 12, p.y + rh / 2 - 9, rw - 24, 4, relByWork);
    const meta = [w.year, w.citation_count != null ? `被引 ${w.citation_count}` : null]
      .filter(Boolean)
      .join(" · ");
    nodesSvg.push(`
      <g class="graph-node" data-node-id="${escapeHtml(w.id)}" filter="url(#cardDrop)" style="cursor:pointer">
        <rect x="${(p.x - rw / 2).toFixed(1)}" y="${(p.y - rh / 2).toFixed(1)}" width="${rw}" height="${rh}" rx="14" fill="var(--surface)" stroke="var(--border-strong)" stroke-width="1.4" />
        <text x="${p.x.toFixed(1)}" y="${(p.y - 6).toFixed(1)}" text-anchor="middle" fill="var(--text)" font-size="12.2" font-weight="700">${escapeHtml(truncate(w.label, 21))}</text>
        <text x="${p.x.toFixed(1)}" y="${(p.y + 12).toFixed(1)}" text-anchor="middle" fill="var(--muted)" font-size="10.5">${escapeHtml(meta || "代表作")}</text>
        ${miniBar}
      </g>`);
  }

  // Grand Outer Constellation Nodes with Crisp Pill Labels
  for (const c of citings) {
    const p = pos.get(c.id);
    const relInfo = REL_META[c.primary_relation] || REL_META.unknown;
    const isStar = Boolean(c.is_high_impact || (c.verified_honors && c.verified_honors.length));
    const firstEid = (c.evidence_ids && c.evidence_ids[0]) || "";
    const cosA = Math.cos(p.ang || 0);
    const onLeft = cosA < -0.08;
    const anchor = onLeft ? "end" : "start";
    const labelOffset = isStar ? 20 : 16;
    const labelX = p.x + (onLeft ? -labelOffset : labelOffset);
    const honorTag = c.verified_honors && c.verified_honors.length ? c.verified_honors[0] : "";
    const primaryLabel = c.notable_author
      ? `${isStar ? "★ " : ""}${truncate(c.notable_author, 18)}`
      : `${isStar ? "★ " : ""}${truncate(c.label, 22)}`;
    const subLabel = [
      honorTag ? truncate(honorTag, 16) : relInfo.label,
      firstEid || null,
    ]
      .filter(Boolean)
      .join(" · ");

    nodesSvg.push(`
      <g class="graph-node graph-citing-node" data-node-id="${escapeHtml(c.id)}" data-eid="${escapeHtml(firstEid)}" style="cursor:${firstEid ? "pointer" : "default"}">
        ${
          isStar
            ? `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="16" fill="rgba(245,158,11,0.16)" stroke="#f59e0b" stroke-width="1.8" />
               <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="11" fill="${relInfo.color}" stroke="#ffffff" stroke-width="2.2" />`
            : `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="9" fill="${relInfo.color}" stroke="var(--surface)" stroke-width="2.2" />`
        }
        <text x="${labelX.toFixed(1)}" y="${(p.y - 1).toFixed(1)}" text-anchor="${anchor}" fill="${isStar ? "var(--amber)" : "var(--text)"}" font-size="12" font-weight="${isStar ? "700" : "600"}">${escapeHtml(primaryLabel)}</text>
        <text x="${labelX.toFixed(1)}" y="${(p.y + 13).toFixed(1)}" text-anchor="${anchor}" fill="var(--muted)" font-size="10.2">${escapeHtml(subLabel)}</text>
      </g>`);
  }

  graphState.vbW = svgW;
  graphState.vbH = svgH;
  stage.innerHTML = `<svg id="citationGraphSvg" viewBox="0 0 ${svgW} ${svgH}" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg">${defsSvg}<g id="graphViewport">${bgParts.join("")}${edgesSvg.join("")}${nodesSvg.join("")}</g></svg>`;
}

function setGraphSpotlight(nodeId) {
  const stage = $("graphStage");
  if (!stage) return;
  if (!nodeId) {
    stage.classList.remove("spotlight");
    stage.querySelectorAll(".dimmed, .lit").forEach((el) => el.classList.remove("dimmed", "lit"));
    return;
  }
  const litNodes = new Set([nodeId]);
  const node = graphState.nodeIndex.get(nodeId);
  if (node && node.type === "scholar") {
    for (const id of graphState.nodeIndex.keys()) litNodes.add(id);
  } else if (node && node.type === "work") {
    litNodes.add("scholar_root");
    for (const cid of graphState.childrenByWork.get(nodeId) || []) litNodes.add(cid);
  } else if (node && node.type === "citing") {
    litNodes.add("scholar_root");
    const wid = graphState.parentByCiting.get(nodeId);
    if (wid) litNodes.add(wid);
  }

  stage.classList.add("spotlight");
  stage.querySelectorAll(".graph-node").forEach((el) => {
    const id = el.dataset.nodeId;
    el.classList.toggle("dimmed", !litNodes.has(id));
  });
  stage.querySelectorAll(".graph-edge").forEach((el) => {
    const ok = litNodes.has(el.dataset.source) && litNodes.has(el.dataset.target);
    el.classList.toggle("dimmed", !ok);
    el.classList.toggle("lit", ok);
  });
}

function showGraphTooltip(nodeId, clientX, clientY) {
  const tip = $("graphTooltip");
  const wrap = $("graphStageWrap");
  const node = graphState.nodeIndex.get(nodeId);
  if (!tip || !wrap || !node) return;

  if (node.type === "citing") {
    const relInfo = REL_META[node.primary_relation] || REL_META.unknown;
    const firstEid = (node.evidence_ids && node.evidence_ids[0]) || "";
    const ev = firstEid ? state.evidenceMap.get(firstEid) : null;
    const honors = (node.verified_honors || []).map((h) => `★ ${h}`).join(" / ");
    tip.innerHTML = `
      <div class="graph-tooltip-title">${escapeHtml(node.label)}</div>
      <div class="graph-tooltip-meta">${escapeHtml([node.year, relInfo.label, node.verification].filter(Boolean).join(" · "))}</div>
      ${node.notable_author || honors ? `<div style="color:${honors ? "var(--amber)" : "var(--text-secondary)"};font-size:11.5px">${escapeHtml([node.notable_author, honors || (node.notable_h_index != null ? `h=${node.notable_h_index}` : null)].filter(Boolean).join(" · "))}</div>` : ""}
      ${ev && ev.quote ? `<div class="graph-tooltip-quote">“${escapeHtml(truncate(ev.quote, 130))}”</div>` : ""}
      ${firstEid ? `<div style="margin-top:6px;font-size:11px;color:var(--blue)">点击打开 [${escapeHtml(firstEid)}] 原文证据抽屉 →</div>` : ""}`;
  } else if (node.type === "work") {
    const citCount = (graphState.childrenByWork.get(node.id) || []).length;
    tip.innerHTML = `
      <div class="graph-tooltip-title">${escapeHtml(node.label)}</div>
      <div class="graph-tooltip-meta">${escapeHtml([node.year, node.venue, node.citation_count != null ? `总被引 ${node.citation_count}` : null].filter(Boolean).join(" · "))}</div>
      <div style="font-size:11.5px;color:var(--text-secondary)">图中已归档引用节点：${citCount} 篇</div>`;
  } else {
    tip.innerHTML = `
      <div class="graph-tooltip-title">${escapeHtml(node.label)}</div>
      <div class="graph-tooltip-meta">${escapeHtml([node.subtitle, node.h_index != null ? `h=${node.h_index}` : null, node.cited_by_count != null ? `总引 ${node.cited_by_count}` : null].filter(Boolean).join(" · "))}</div>`;
  }

  tip.classList.remove("hidden");
  const rect = wrap.getBoundingClientRect();
  let left = clientX - rect.left + 14;
  let top = clientY - rect.top + 14;
  const tipW = tip.offsetWidth || 280;
  const tipH = tip.offsetHeight || 110;
  if (left + tipW > rect.width - 10) left = Math.max(10, clientX - rect.left - tipW - 14);
  if (top + tipH > rect.height - 34) top = Math.max(10, clientY - rect.top - tipH - 14);
  tip.style.left = `${Math.round(left)}px`;
  tip.style.top = `${Math.round(top)}px`;
}

function hideGraphTooltip() {
  const tip = $("graphTooltip");
  if (tip) tip.classList.add("hidden");
}

function exportGraphSvg() {
  const svgEl = document.getElementById("citationGraphSvg");
  if (!svgEl) {
    showToast("当前暂无可导出的图谱");
    return;
  }
  const styles = getComputedStyle(document.documentElement);
  const vars = [
    "--accent",
    "--surface",
    "--sidebar-bg",
    "--text",
    "--muted",
    "--border",
    "--border-strong",
    "--amber",
    "--blue",
  ];
  let xml = new XMLSerializer().serializeToString(svgEl);
  for (const v of vars) {
    const val = styles.getPropertyValue(v).trim() || "#666666";
    xml = xml.split(`var(${v})`).join(val);
  }
  const blob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${state.activeSessionId || "citetrace"}_citation_graph.svg`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showToast("已导出高清矢量图谱 (.svg)");
}

/* ==================== Tab 3: Open-Source Ecosystem ==================== */

const ECO_SIGNAL_META = {
  inference_runtime: { icon: "🚀", label: "推理加速与运行时部署" },
  deployment_packaging: { icon: "📦", label: "服务化与工程封装" },
  workflow_plugin: { icon: "🧩", label: "工作流与应用插件" },
  edge_or_realtime: { icon: "⚡", label: "端侧与实时流式应用" },
  fine_tune_or_derivative: { icon: "🔧", label: "微调与衍生模型生态" },
};

function shortRepoLabel(url) {
  try {
    const u = new URL(url);
    const parts = u.pathname.replace(/^\/+|\/+$/g, "").split("/");
    if (u.hostname.includes("github.com") && parts.length >= 2) {
      return `${parts[0]}/${parts[1]}`;
    }
    if (u.hostname.includes("huggingface.co") && parts.length >= 2) {
      return parts.slice(-2).join("/");
    }
    return u.hostname + (parts[0] ? `/${parts[0]}` : "");
  } catch {
    return truncate(url, 32);
  }
}

function renderIndustrialSignalsHtml(ind) {
  if (!Array.isArray(ind) || !ind.length) return "";
  const cards = ind
    .map((sig) => {
      if (typeof sig === "string") {
        return `<div class="eco-signal-card"><div class="eco-signal-head"><span>✦ ${escapeHtml(sig)}</span></div></div>`;
      }
      if (!sig || typeof sig !== "object") return "";
      const cat = String(sig.category || "other");
      const meta = ECO_SIGNAL_META[cat] || { icon: "✦", label: sig.label || sig.signal || cat };
      const cnt = sig.count != null ? `${sig.count} 项` : "";
      const urls = Array.isArray(sig.evidence_urls) ? sig.evidence_urls : [];
      const linksHtml = urls
        .slice(0, 4)
        .map(
          (u) =>
            `<a class="eco-signal-link" href="${escapeHtml(u)}" target="_blank" rel="noopener noreferrer">${escapeHtml(shortRepoLabel(u))} ↗</a>`
        )
        .join("");
      return `
        <div class="eco-signal-card">
          <div class="eco-signal-head">
            <span>${meta.icon} ${escapeHtml(meta.label)}</span>
            ${cnt ? `<span class="eco-signal-count">${escapeHtml(cnt)}</span>` : ""}
          </div>
          ${linksHtml ? `<div class="eco-signal-links">${linksHtml}</div>` : ""}
        </div>`;
    })
    .filter(Boolean)
    .join("");
  if (!cards) return "";
  return `<div style="margin-top:12px"><strong>工业界与生态采用信号</strong><div class="eco-signals-grid">${cards}</div></div>`;
}

function renderEcoCard(eco) {
  const gh = eco.github || {};
  const hf = eco.huggingface || {};
  const primary = gh.primary_repo || {};
  const downstream = gh.downstream_repos || [];
  const models = hf.models || [];
  const datasets = hf.datasets || [];
  const spaces = hf.spaces || [];
  const hnItems = eco.community_discussions || (eco.hacker_news && eco.hacker_news.discussions) || [];
  const ind = eco.industrial_adoption_signals || eco.industrial_signals || [];
  const summaryText = eco.summary_zh || eco.summary || "";
  const hfDownloads = hf.total_model_downloads ?? hf.total_downloads ?? 0;
  const hnPoints = hnItems.reduce((acc, item) => acc + Number(item.points || 0), 0);

  const fmtNum = (n) => {
    const v = Number(n || 0);
    return Number.isFinite(v) ? v.toLocaleString("en-US") : "0";
  };

  const repoEntries = [];
  if (primary && primary.full_name) {
    repoEntries.push({ ...primary, _isPrimary: true });
  }
  for (const r of downstream) {
    if (!r || !r.full_name) continue;
    if (primary && primary.full_name && r.full_name === primary.full_name) continue;
    repoEntries.push({ ...r, _isPrimary: false });
  }

  const repoCardsHtml = repoEntries
    .slice(0, 6)
    .map((r) => {
      const roleTag = r._isPrimary
        ? `<span class="eco-item-badge primary">主仓库</span>`
        : `<span class="eco-item-badge">下游实现</span>`;
      const lang = r.language ? `<span class="eco-item-meta-pill">${escapeHtml(r.language)}</span>` : "";
      const lic = r.license ? `<span class="eco-item-meta-pill">${escapeHtml(r.license)}</span>` : "";
      return `
        <a class="eco-item-card" href="${escapeHtml(r.html_url || "#")}" target="_blank" rel="noopener noreferrer">
          <div class="eco-item-head">
            <span class="eco-item-name">${escapeHtml(r.full_name)}</span>
            ${roleTag}
          </div>
          ${r.description ? `<div class="eco-item-desc">${escapeHtml(truncate(r.description, 118))}</div>` : ""}
          <div class="eco-item-foot">
            <span class="eco-item-stat">★ ${fmtNum(r.stars)}</span>
            <span class="eco-item-stat">⑂ ${fmtNum(r.forks)}</span>
            ${lang}${lic}
            <span class="eco-item-arrow">↗</span>
          </div>
        </a>`;
    })
    .join("");

  const hfCardsHtml = [...models.slice(0, 4), ...datasets.slice(0, 2), ...spaces.slice(0, 2)]
    .map((m) => {
      const kind = String(m.kind || "model").toLowerCase();
      const kindLabel = kind === "dataset" ? "Dataset" : kind === "space" ? "Space" : "Model";
      return `
        <a class="eco-item-card" href="${escapeHtml(m.url || "#")}" target="_blank" rel="noopener noreferrer">
          <div class="eco-item-head">
            <span class="eco-item-name">${escapeHtml(m.id)}</span>
            <span class="eco-item-badge hf">${escapeHtml(kindLabel)}</span>
          </div>
          <div class="eco-item-foot">
            <span class="eco-item-stat">↓ ${fmtNum(m.downloads)}</span>
            <span class="eco-item-stat">♥ ${fmtNum(m.likes)}</span>
            <span class="eco-item-arrow">↗</span>
          </div>
        </a>`;
    })
    .join("");

  const hnCardsHtml = hnItems
    .slice(0, 4)
    .map(
      (h) => `
        <a class="eco-item-card" href="${escapeHtml(h.hn_url || h.url || "#")}" target="_blank" rel="noopener noreferrer">
          <div class="eco-item-head">
            <span class="eco-item-name">${escapeHtml(truncate(h.title || "Hacker News 讨论", 88))}</span>
            <span class="eco-item-badge hn">HN</span>
          </div>
          <div class="eco-item-foot">
            <span class="eco-item-stat">▲ ${fmtNum(h.points)}</span>
            <span class="eco-item-stat">💬 ${fmtNum(h.num_comments)}</span>
            <span class="eco-item-arrow">↗</span>
          </div>
        </a>`
    )
    .join("");

  return `
    <div class="eco-card">
      <div class="eco-head">
        <div class="eco-title">${escapeHtml(eco.paper_title || eco.query || "开源生态分析")}</div>
        <span class="mini-tag">${escapeHtml(eco.method_name || (eco.verification_sources || []).join("+") || "ecosystem")}</span>
      </div>
      ${summaryText ? `<p style="font-size:13px;color:var(--text-secondary);margin:4px 0 10px">${escapeHtml(summaryText)}</p>` : ""}
      <div class="eco-grid">
        <div class="eco-stat"><div class="kpi-num">${fmtNum(gh.total_stars ?? primary.stars ?? 0)}</div><div class="kpi-lbl">GitHub Stars (${gh.repo_count ?? downstream.length + (primary.full_name ? 1 : 0)} 仓库)</div></div>
        <div class="eco-stat"><div class="kpi-num">${fmtNum(hfDownloads)}</div><div class="kpi-lbl">HuggingFace 下载量 (${models.length + datasets.length + spaces.length} 资产)</div></div>
        <div class="eco-stat"><div class="kpi-num">${fmtNum(hnPoints)}</div><div class="kpi-lbl">Hacker News 热度 (${hnItems.length} 讨论)</div></div>
        <div class="eco-stat"><div class="kpi-num">${ind.length}</div><div class="kpi-lbl">工业界/社区信号</div></div>
      </div>
      ${repoCardsHtml ? `<div class="eco-subsec"><strong>GitHub 代表仓库与下游实现</strong><div class="eco-items-grid">${repoCardsHtml}</div></div>` : ""}
      ${hfCardsHtml ? `<div class="eco-subsec"><strong>HuggingFace 模型 / 数据集 / Spaces</strong><div class="eco-items-grid">${hfCardsHtml}</div></div>` : ""}
      ${hnCardsHtml ? `<div class="eco-subsec"><strong>Hacker News 技术社区讨论</strong><div class="eco-items-grid">${hnCardsHtml}</div></div>` : ""}
      ${renderIndustrialSignalsHtml(ind)}
      ${eco.caveat ? `<div class="caveat-box">${escapeHtml(eco.caveat)}</div>` : ""}
    </div>`;
}

function renderEcosystemTab(ecoWorks) {
  const container = $("ecosystemContent");
  const quickBar = `
    <form class="ev-filter-bar" id="inlineEcoForm" style="margin-bottom:14px">
      <input type="text" id="inlineEcoInput" placeholder="输入任意论文标题，即时补充查询 GitHub / HuggingFace / Hacker News 开源生态..." />
      <button type="submit" class="primary-btn">查询生态</button>
    </form>`;

  if (!ecoWorks || !ecoWorks.length) {
    container.innerHTML =
      quickBar +
      `<div class="eco-card" style="color:var(--muted)">当前会话暂无开源生态记录。可在上方输入代表作标题实时查询，或在新建调研时保持“🌐 开源生态: 开”。</div>`;
  } else {
    container.innerHTML = quickBar + ecoWorks.map(renderEcoCard).join("");
  }

  const form = $("inlineEcoForm");
  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const title = $("inlineEcoInput").value.trim();
      if (!title) return;
      showToast("正在查询开源生态...");
      try {
        const res = await apiFetch("/api/ecosystem", {
          method: "POST",
          body: JSON.stringify({ paper_title: title, max_results: 5 }),
        });
        const nextList = [res.data, ...(ecoWorks || [])];
        if (state.sessionData) state.sessionData.ecosystem = nextList;
        renderEcosystemTab(nextList);
        showToast("开源生态查询完成");
      } catch (err) {
        showToast(err.message);
      }
    });
  }
}

/* ==================== Tab 4: Evidence Table & Offline Scorecard ==================== */

function renderScorecard(sc) {
  const panel = $("scorecardPanel");
  if (!sc) {
    panel.innerHTML = `<div style="font-size:12.5px;color:var(--muted)">调研完成后将自动运行离线 <code>verify_session</code> 与记分卡评测。</div>`;
    return;
  }
  const traj = sc.trajectory_audit || {};
  const rep = sc.report_audit || {};
  const gf = sc.grounding_faithfulness || {};
  const pr = sc.prestige_and_roles || {};
  const verifyOk = Boolean(traj.ok);
  const pct = (v) => (typeof v === "number" ? `${(v * 100).toFixed(1)}%` : "-");

  const tiles = [
    { num: verifyOk ? "PASS" : `ERR(${traj.error_count || 0})`, lbl: "轨迹审计 verify_session" },
    { num: rep.matrix_ok ? "PASS" : "CHECK", lbl: "报告矩阵校验" },
    { num: gf.total_evidence ?? 0, lbl: "归档证据总数" },
    { num: pct(gf.fulltext_rate), lbl: "全文核查占比" },
    { num: pct(gf.quote_present_rate), lbl: "原文短引覆盖率" },
    { num: pr.prestige_verified_count ?? 0, lbl: "头衔核验条目数" },
  ];
  panel.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
      <strong>离线质量与合规记分卡（evaluate_session_dir）</strong>
      <span class="mini-tag">${verifyOk && rep.matrix_ok ? "✓ 全部矩阵与引证规则通过" : "⚠ 存在核查提醒"}</span>
    </div>
    <div class="scorecard-grid">
      ${tiles
        .map(
          (t) =>
            `<div class="kpi-tile"><div class="kpi-num" style="font-size:16px">${escapeHtml(t.num)}</div><div class="kpi-lbl">${escapeHtml(t.lbl)}</div></div>`
        )
        .join("")}
    </div>`;
}

function renderEvidenceTable() {
  const data = state.sessionData;
  const tbody = $("evTableBody");
  if (!data || !Array.isArray(data.evidence) || !data.evidence.length) {
    tbody.innerHTML = `<tr><td colspan="6" style="color:var(--muted);text-align:center;padding:24px">暂无证据记录</td></tr>`;
    return;
  }

  const q = $("evSearch").value.trim().toLowerCase();
  const relF = $("evRelFilter").value;
  const verF = $("evVerFilter").value;

  const rows = data.evidence.filter((ev) => {
    const rels = ev.relations || [];
    if (relF !== "all" && !rels.includes(relF)) return false;
    if (verF !== "all" && ev.verification !== verF) return false;
    if (q) {
      const citing = ev.citing || {};
      const hay = `${ev.evidence_id} ${ev.citing_title || citing.title || ""} ${ev.claim || ""} ${ev.quote || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="6" style="color:var(--muted);text-align:center;padding:20px">没有匹配筛选条件的证据</td></tr>`;
    return;
  }

  tbody.innerHTML = rows
    .map((ev) => {
      const citing = ev.citing || {};
      const title = ev.citing_title || citing.title || ev.citing_paper_id || "";
      const rels = (ev.relations || [])
        .map((r) => `<span class="rel-pill">${escapeHtml(r)}</span>`)
        .join("");
      const assess = ev.author_assessment || {};
      const authors = Array.isArray(assess.authors) ? assess.authors : [];
      const topAuthor = authors[0] ? authors[0].name || "" : "";
      const honorList = [];
      for (const a of authors) {
        for (const h of a.verified_honors || []) {
          if (h && !honorList.includes(h)) honorList.push(h);
        }
      }
      const authorCell = [topAuthor, honorList[0] ? `★ ${honorList[0]}` : null]
        .filter(Boolean)
        .join(" · ");
      return `
        <tr data-eid="${escapeHtml(ev.evidence_id)}">
          <td><span class="ev-chip" data-eid="${escapeHtml(ev.evidence_id)}">${escapeHtml(ev.evidence_id)}</span></td>
          <td>${escapeHtml(truncate(title, 54))}${citing.year || ev.year ? ` (${escapeHtml(citing.year || ev.year)})` : ""}</td>
          <td>${rels}</td>
          <td><code>${escapeHtml(ev.verification || "")}</code></td>
          <td>${escapeHtml(truncate(authorCell || "-", 34))}</td>
          <td>${escapeHtml(truncate(ev.claim || "", 72))}</td>
        </tr>`;
    })
    .join("");
}

function renderEvidenceTab(data) {
  renderScorecard(data.scorecard);
  renderEvidenceTable();
}

/* ==================== Evidence Provenance Drawer ==================== */

function highlightQuoteContext(quote, targetTitle) {
  let html = escapeHtml(quote || "");
  if (!html) return "";
  const patterns = [
    /(\[\s*\d+(?:\s*[-–,]\s*\d+)*\s*\])/g,
    /(\([A-Z][A-Za-z-]+(?:\s+et\s+al\.?)?,?\s*(?:19|20)\d{2}[a-z]?\))/g,
    /\b(outperforms?|state-of-the-art|SOTA|superior|adopt(?:s|ed|ing)?|build(?:s|ing)?\s+upon|extend(?:s|ed|ing)?|inspired\s+by|following|promising|remarkable|impressive|effective|widely\s+used|strong\s+baseline|limitation(?:s)?|drawback(?:s)?)\b/gi,
  ];
  const titleStr = String(targetTitle || "");
  const shortMethod = titleStr.split(/[:：]/)[0].trim();
  if (shortMethod && shortMethod.length >= 3 && shortMethod.length <= 24) {
    const escaped = shortMethod.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    patterns.unshift(new RegExp(`(${escaped})`, "gi"));
  }
  for (const re of patterns) {
    html = html.replace(re, (m, _g, offset, full) => {
      const before = full.slice(Math.max(0, offset - 25), offset);
      if (before.includes("<mark") && !before.includes("</mark>")) return m;
      return `<mark class="quote-hl">${m}</mark>`;
    });
  }
  return html;
}

function resolvePaperLinks(ev) {
  const citing = ev.citing || {};
  const src = ev.source || {};
  const pid = String(ev.citing_paper_id || citing.paper_id || "").trim();
  let pageUrl = citing.url || src.url || "";
  let pdfUrl = citing.pdf_url || src.pdf_url || "";

  if (!pageUrl) {
    if (citing.doi) {
      pageUrl = `https://doi.org/${String(citing.doi).replace(/^https?:\/\/doi\.org\//i, "")}`;
    } else if (citing.arxiv_id) {
      pageUrl = `https://arxiv.org/abs/${citing.arxiv_id}`;
    } else if (/^doi:/i.test(pid)) {
      pageUrl = `https://doi.org/${pid.slice(4)}`;
    } else if (/^arxiv:/i.test(pid)) {
      pageUrl = `https://arxiv.org/abs/${pid.slice(6)}`;
    } else if (/^openalex:/i.test(pid)) {
      pageUrl = `https://openalex.org/${pid.slice(9)}`;
    } else if (/^https?:\/\//i.test(pid)) {
      pageUrl = pid;
    }
  }
  if (!pdfUrl && /^doi:10\.48550\/arxiv\./i.test(pid)) {
    pdfUrl = `https://arxiv.org/pdf/${pid.replace(/^doi:10\.48550\/arxiv\./i, "")}.pdf`;
  } else if (!pdfUrl && /^arxiv:/i.test(pid)) {
    pdfUrl = `https://arxiv.org/pdf/${pid.slice(6)}.pdf`;
  }
  if (pdfUrl && pdfUrl === pageUrl) pdfUrl = "";
  return { pageUrl, pdfUrl };
}

function openEvidenceDrawer(eid) {
  const ev = state.evidenceMap.get(eid);
  $("drawerTitle").textContent = eid;
  const body = $("drawerBody");

  if (!ev) {
    body.innerHTML = `<p style="color:var(--muted)">未在当前会话中找到编号为 ${escapeHtml(eid)} 的证据条目。</p>`;
  } else {
    const citing = ev.citing || {};
    const target = ev.target || {};
    const loc = ev.locator || {};
    const assess = ev.author_assessment || {};
    const authors = Array.isArray(assess.authors) ? assess.authors : [];

    const relHtml = (ev.relations || [])
      .map((r) => `<span class="rel-pill">${escapeHtml(r)}</span>`)
      .join("");
    const locParts = [
      loc.page != null ? `第 ${loc.page} 页` : null,
      loc.section ? `章节: ${loc.section}` : null,
      loc.paragraph_index != null ? `段落 #${loc.paragraph_index}` : null,
    ]
      .filter(Boolean)
      .join(" · ");

    const authorsHtml = authors
      .slice(0, 6)
      .map((a) => {
        const honors = (a.verified_honors || []).map((h) => `★ ${h}`).join(" / ");
        const meta = [
          a.role,
          a.h_index != null ? `h=${a.h_index}` : null,
          a.affiliations && a.affiliations[0] ? a.affiliations[0] : null,
          honors || null,
        ]
          .filter(Boolean)
          .join(" · ");
        return `<li><strong>${escapeHtml(a.name || "未知作者")}</strong>${meta ? ` <span style="color:var(--muted)">(${escapeHtml(meta)})</span>` : ""}</li>`;
      })
      .join("");

    const { pageUrl, pdfUrl } = resolvePaperLinks(ev);
    const linksHtml =
      pageUrl || pdfUrl
        ? `<div class="source-link-row">
            ${pageUrl ? `<a class="source-link-btn primary" href="${escapeHtml(pageUrl)}" target="_blank" rel="noopener noreferrer">🔗 打开论文原文 ↗</a>` : ""}
            ${pdfUrl ? `<a class="source-link-btn" href="${escapeHtml(pdfUrl)}" target="_blank" rel="noopener noreferrer">📄 直达 PDF 全文 ↗</a>` : ""}
          </div>`
        : "";

    body.innerHTML = `
      <div class="drawer-kv"><strong>关系分类</strong> ${relHtml || "-"}</div>
      <div class="drawer-kv"><strong>核查级别</strong> <code>${escapeHtml(ev.verification || "-")}</code> · 状态 <code>${escapeHtml(ev.status || "-")}</code></div>
      <div class="drawer-kv"><strong>引用论文</strong> ${escapeHtml(ev.citing_title || citing.title || ev.citing_paper_id || "-")}${citing.year || ev.year ? ` (${escapeHtml(citing.year || ev.year)})` : ""}</div>
      <div class="drawer-kv"><strong>被引用代表作</strong> ${escapeHtml(ev.target_title || target.title || ev.target_paper_id || "-")}</div>
      <div class="drawer-kv"><strong>核查主张</strong><div style="margin-top:4px">${escapeHtml(ev.claim || "-")}</div></div>
      ${ev.quote ? `<div class="drawer-kv"><strong>原文短引与语境高亮（Verbatim Quote）</strong><div class="ev-quote-box">“${highlightQuoteContext(ev.quote, ev.target_title || target.title)}”</div></div>` : ""}
      ${locParts ? `<div class="drawer-kv"><strong>定位锚点</strong> ${escapeHtml(locParts)}</div>` : ""}
      ${authorsHtml ? `<div class="drawer-kv"><strong>引用作者与头衔核验</strong><ul class="eco-list">${authorsHtml}</ul></div>` : ""}
      ${assess.coauthor_caveat ? `<div class="caveat-box">⚠ 注意：${escapeHtml(assess.coauthor_caveat)}</div>` : ""}
      ${linksHtml}
    `;
  }

  $("evidenceDrawer").classList.remove("hidden");
}

function closeEvidenceDrawer() {
  const pane = $("evidenceDrawer");
  if (pane) pane.classList.add("hidden");
}

/* ==================== Tabs & Actions ==================== */

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
}

async function handleCancelRun() {
  if (!state.activeSessionId) return;
  try {
    await apiFetch(`/api/sessions/${encodeURIComponent(state.activeSessionId)}/cancel`, {
      method: "POST",
    });
    closeSSE();
    showToast("已请求停止当前调研");
    openSession(state.activeSessionId);
    loadSessions();
  } catch (err) {
    showToast(err.message);
  }
}

function handleExport(kind) {
  $("exportMenu").classList.add("hidden");
  if (!state.activeSessionId) {
    if (kind === "print") window.print();
    return;
  }
  if (kind === "print") {
    const printUrl = `/api/sessions/${encodeURIComponent(state.activeSessionId)}/export/report.html?inline=1&print=1`;
    showToast("正在打开纯净版调研报告以打印 / 导出 PDF…");
    window.open(printUrl, "_blank");
    return;
  }
  const url = `/api/sessions/${encodeURIComponent(state.activeSessionId)}/export/${encodeURIComponent(kind)}`;
  window.open(url, "_blank");
}

/* ==================== Event Wiring & Init ==================== */

function bindEvents() {
  // Theme
  const initialTheme = document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(initialTheme);
  $("btnThemeToggle").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme");
    applyTheme(cur === "dark" ? "light" : "dark");
  });
  document.querySelectorAll(".theme-choice").forEach((btn) => {
    btn.addEventListener("click", () => applyTheme(btn.dataset.setTheme));
  });

  // Sidebar collapse & navigation
  if (localStorage.getItem("citetrace_sidebar_collapsed") === "1") {
    setSidebarCollapsed(true);
  }
  $("btnToggleSidebarInner").addEventListener("click", () => setSidebarCollapsed(true));
  $("btnShowSidebar").addEventListener("click", () => setSidebarCollapsed(false));
  $("btnNewChat").addEventListener("click", showWelcome);
  $("brandHomeBtn").addEventListener("click", showWelcome);
  $("historySearch").addEventListener("input", renderHistoryList);
  const handleHistoryClick = (e) => {
    const toggleProj = e.target.closest("[data-toggle-project]");
    if (toggleProj) {
      const pid = toggleProj.dataset.toggleProject;
      if (state.collapsedProjects.has(pid)) state.collapsedProjects.delete(pid);
      else state.collapsedProjects.add(pid);
      renderHistoryList();
      return;
    }
    const renProj = e.target.closest("[data-rename-project]");
    if (renProj) {
      e.stopPropagation();
      renameProjectFlow(renProj.dataset.renameProject);
      return;
    }
    const delProj = e.target.closest("[data-delete-project]");
    if (delProj) {
      e.stopPropagation();
      deleteProjectFlow(delProj.dataset.deleteProject);
      return;
    }
    const moveBtn = e.target.closest("[data-move-sid]");
    if (moveBtn) {
      e.stopPropagation();
      openProjectAssignMenu(moveBtn.dataset.moveSid, moveBtn);
      return;
    }
    const delSid = e.target.closest("[data-delete-sid]");
    if (delSid) {
      e.stopPropagation();
      deleteSessionFlow(delSid.dataset.deleteSid);
      return;
    }
    const archBtn = e.target.closest("[data-archive-sid]");
    if (archBtn) {
      e.stopPropagation();
      toggleArchiveSession(
        archBtn.dataset.archiveSid,
        archBtn.dataset.archiveNext === "true"
      );
      return;
    }
    const btn = e.target.closest(".history-item");
    if (btn && btn.dataset.sid) openSession(btn.dataset.sid);
  };
  $("historyList").addEventListener("click", handleHistoryClick);
  $("archivedList").addEventListener("click", handleHistoryClick);
  $("btnCreateProject").addEventListener("click", () => createProjectFlow());
  $("projectAssignMenu").addEventListener("click", (e) => {
    e.stopPropagation();
    const assignBtn = e.target.closest("[data-assign-sid]");
    if (assignBtn) {
      assignSessionProject(assignBtn.dataset.assignSid, assignBtn.dataset.assignPid || null);
      return;
    }
    const newBtn = e.target.closest("[data-assign-new]");
    if (newBtn) {
      $("projectAssignMenu").classList.add("hidden");
      createProjectFlow(newBtn.dataset.assignNew);
      return;
    }
    const archBtn = e.target.closest("[data-archive-sid]");
    if (archBtn) {
      toggleArchiveSession(archBtn.dataset.archiveSid, archBtn.dataset.archiveNext === "true");
    }
  });
  $("btnToggleArchived").addEventListener("click", () => {
    const drawer = $("archivedDrawer");
    const list = $("archivedList");
    const willOpen = list.classList.contains("hidden");
    list.classList.toggle("hidden", !willOpen);
    drawer.classList.toggle("open", willOpen);
  });

  // Topbar model pill -> jump to model settings
  $("topbarModelBtn").addEventListener("click", () => openSettingsModal("sec-llm"));

  // Unified Codex-style Model & Tactile Slider Popover
  $("btnCodexPicker").addEventListener("click", (e) => {
    e.stopPropagation();
    const pop = $("codexPopover");
    const willOpen = pop.classList.contains("hidden");
    pop.classList.toggle("hidden", !willOpen);
    if (willOpen) {
      showCodexSubView("effort");
    }
  });
  $("codexPopover").addEventListener("click", (e) => e.stopPropagation());
  $("btnCodexShowModels").addEventListener("click", () => showCodexSubView("models"));
  $("btnCodexBack").addEventListener("click", () => showCodexSubView("effort"));
  $("btnCodexFast").addEventListener("click", () => selectReasoningEffort("low"));
  $("btnCodexReset").addEventListener("click", () => selectReasoningEffort(""));
  $("btnCodexManageModels").addEventListener("click", () => {
    $("codexPopover").classList.add("hidden");
    openSettingsModal("sec-llm");
  });
  $("codexModelList").addEventListener("click", (e) => {
    const pick = e.target.closest("[data-select-model]");
    if (pick) selectActiveModel(pick.dataset.selectModel);
  });

  // Tactile slider drag & click mechanics (5 stops)
  const sliderTrack = $("codexSliderTrack");
  let sliderDragging = false;
  let lastDragIdx = -1;
  const stopFromClientX = (clientX) => {
    const rect = sliderTrack.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left - 15) / Math.max(1, rect.width - 30)));
    return Math.round(ratio * (EFFORT_STOPS.length - 1));
  };
  sliderTrack.addEventListener("pointerdown", (e) => {
    sliderDragging = true;
    sliderTrack.classList.add("dragging");
    sliderTrack.setPointerCapture(e.pointerId);
    lastDragIdx = stopFromClientX(e.clientX);
    updateCodexSliderVisual(lastDragIdx);
  });
  sliderTrack.addEventListener("pointermove", (e) => {
    if (!sliderDragging) return;
    const idx = stopFromClientX(e.clientX);
    if (idx !== lastDragIdx) {
      lastDragIdx = idx;
      updateCodexSliderVisual(idx);
    }
  });
  const finishDrag = (e) => {
    if (!sliderDragging) return;
    sliderDragging = false;
    sliderTrack.classList.remove("dragging");
    const idx = stopFromClientX(e.clientX);
    updateCodexSliderVisual(idx);
    const chosen = EFFORT_STOPS[idx] ? EFFORT_STOPS[idx].value : "";
    selectReasoningEffort(chosen, { silent: true });
  };
  sliderTrack.addEventListener("pointerup", finishDrag);
  sliderTrack.addEventListener("pointercancel", finishDrag);
  sliderTrack.addEventListener("keydown", (e) => {
    const cur = effortToStopIndex(state.selectedEffort);
    if (e.key === "ArrowRight" || e.key === "ArrowUp") {
      e.preventDefault();
      const next = Math.min(EFFORT_STOPS.length - 1, cur + 1);
      selectReasoningEffort(EFFORT_STOPS[next].value, { silent: true });
    } else if (e.key === "ArrowLeft" || e.key === "ArrowDown") {
      e.preventDefault();
      const prev = Math.max(0, cur - 1);
      selectReasoningEffort(EFFORT_STOPS[prev].value, { silent: true });
    }
  });

  // Multi-model manager inside Settings Modal
  $("modelProfileList").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-edit-profile]");
    if (!chip) return;
    commitEditorToDraft();
    loadProfileIntoEditor(chip.dataset.editProfile);
  });
  document.querySelectorAll("[data-add-preset]").forEach((btn) => {
    btn.addEventListener("click", () => addPresetProfile(btn.dataset.addPreset));
  });
  $("btnSetProfileActive").addEventListener("click", () => {
    commitEditorToDraft();
    state.editingActiveId = state.editingSelectedId;
    loadProfileIntoEditor(state.editingSelectedId);
  });
  $("btnTestProfile").addEventListener("click", async () => {
    commitEditorToDraft();
    const prof = state.editingProfiles.find((p) => p.id === state.editingSelectedId);
    if (!prof) return;
    const btn = $("btnTestProfile");
    const oldText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "测试中…";
    $("settingsSaveMsg").textContent = `正在测试 ${prof.model || prof.name} 连通性…`;
    try {
      const res = await apiFetch("/api/models/test", {
        method: "POST",
        body: JSON.stringify({
          profile_id: prof.id,
          base_url: prof.base_url,
          model: prof.model,
          api_key_env: prof.api_key_env,
          api_key_value: prof.api_key_value || "",
          reasoning_effort: prof.reasoning_effort || null,
        }),
      });
      const eff = res.reasoning_effort ? ` · 推理:${res.reasoning_effort}` : "";
      $("settingsSaveMsg").textContent = `✓ ${res.model} 连通成功 (${res.duration_ms}ms${eff})`;
    } catch (err) {
      $("settingsSaveMsg").textContent = `✕ 测试失败: ${err.message}`;
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  });
  $("btnDeleteProfile").addEventListener("click", () => {
    if (state.editingProfiles.length <= 1) return;
    state.editingProfiles = state.editingProfiles.filter(
      (p) => p.id !== state.editingSelectedId
    );
    if (state.editingActiveId === state.editingSelectedId) {
      state.editingActiveId = state.editingProfiles[0].id;
    }
    loadProfileIntoEditor(state.editingProfiles[0].id);
  });
  $("setLlmName").addEventListener("input", () => {
    const prof = state.editingProfiles.find((p) => p.id === state.editingSelectedId);
    if (prof) {
      prof.name = $("setLlmName").value.trim() || prof.model || prof.id;
      renderProfileChips();
      renderTaskRoutingSelects();
    }
  });
  for (const [id, key] of [
    ["setTaskResearch", "research"],
    ["setTaskReport", "report"],
    ["setTaskParser", "parser"],
  ]) {
    const sel = $(id);
    if (sel) {
      sel.addEventListener("change", () => {
        state.editingTaskModels[key] = sel.value || "";
      });
    }
  }

  // Welcome composer
  $("btnToggleAdvanced").addEventListener("click", () => {
    const adv = $("composerAdvanced");
    adv.classList.toggle("hidden");
    $("btnToggleAdvanced").classList.toggle("active", !adv.classList.contains("hidden"));
  });
  $("btnToggleEco").addEventListener("click", () => {
    state.ecoActive = !state.ecoActive;
    updateEcoToggleBtn();
  });
  $("welcomeInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("welcomeForm").requestSubmit();
    }
  });
  $("welcomeForm").addEventListener("submit", (e) => {
    e.preventDefault();
    startNewSurvey($("welcomeInput").value, true);
  });

  // Starter chips
  document.querySelectorAll(".starter-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      if (chip.dataset.action === "quick-eco") {
        runQuickEcosystemDemo();
      } else if (chip.dataset.prompt) {
        $("welcomeInput").value = chip.dataset.prompt;
        startNewSurvey(chip.dataset.prompt, false);
      }
    });
  });

  // Thinking box collapse
  $("thinkingToggle").addEventListener("click", () => {
    $("thinkingBox").classList.toggle("collapsed");
  });

  // Disambiguation pick
  $("disambigList").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-pick-author]");
    if (btn) handleDisambiguatePick(btn.dataset.pickAuthor);
  });

  // Workspace tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // Flagship Graph controls: layout toggle, filter, zoom/pan, hover spotlight, tooltip & SVG export
  document.querySelectorAll("[data-graph-layout]").forEach((btn) => {
    btn.addEventListener("click", () => {
      graphState.layout = btn.dataset.graphLayout || "flow";
      document.querySelectorAll("[data-graph-layout]").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      graphState.zoom = 1;
      graphState.panX = 0;
      graphState.panY = 0;
      if (state.sessionData) {
        renderCitationGraph(
          state.sessionData.graph || { nodes: [], edges: [] },
          $("graphFilter").value
        );
      }
    });
  });
  $("graphFilter").addEventListener("change", () => {
    if (state.sessionData) {
      renderCitationGraph(state.sessionData.graph || { nodes: [], edges: [] }, $("graphFilter").value);
    }
  });
  $("btnGraphZoomIn").addEventListener("click", () => {
    graphState.zoom = Math.min(3.5, Number((graphState.zoom + 0.25).toFixed(2)));
    applyGraphTransform();
  });
  $("btnGraphZoomOut").addEventListener("click", () => {
    graphState.zoom = Math.max(0.5, Number((graphState.zoom - 0.25).toFixed(2)));
    applyGraphTransform();
  });
  $("btnGraphReset").addEventListener("click", () => {
    graphState.zoom = 1;
    graphState.panX = 0;
    graphState.panY = 0;
    applyGraphTransform();
  });
  $("btnExportGraphSvg").addEventListener("click", exportGraphSvg);

  const gStage = $("graphStage");
  let gPanning = false;
  let gMoved = false;
  let gStartX = 0;
  let gStartY = 0;
  let gOrigPanX = 0;
  let gOrigPanY = 0;

  gStage.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    gPanning = true;
    gMoved = false;
    gStartX = e.clientX;
    gStartY = e.clientY;
    gOrigPanX = graphState.panX;
    gOrigPanY = graphState.panY;
  });
  window.addEventListener("pointermove", (e) => {
    if (!gPanning) return;
    const dx = e.clientX - gStartX;
    const dy = e.clientY - gStartY;
    if (!gMoved && Math.hypot(dx, dy) > 5) gMoved = true;
    if (gMoved) {
      graphState.panX = gOrigPanX + dx;
      graphState.panY = gOrigPanY + dy;
      applyGraphTransform();
    }
  });
  window.addEventListener("pointerup", () => {
    gPanning = false;
  });

  gStage.addEventListener(
    "wheel",
    (e) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const delta = e.deltaY < 0 ? 0.15 : -0.15;
      graphState.zoom = Math.max(0.5, Math.min(3.5, Number((graphState.zoom + delta).toFixed(2))));
      applyGraphTransform();
    },
    { passive: false }
  );

  gStage.addEventListener("mousemove", (e) => {
    if (gPanning && gMoved) {
      hideGraphTooltip();
      return;
    }
    const nodeEl = e.target.closest(".graph-node");
    if (nodeEl && nodeEl.dataset.nodeId) {
      setGraphSpotlight(nodeEl.dataset.nodeId);
      showGraphTooltip(nodeEl.dataset.nodeId, e.clientX, e.clientY);
    } else {
      setGraphSpotlight(null);
      hideGraphTooltip();
    }
  });
  gStage.addEventListener("mouseleave", () => {
    setGraphSpotlight(null);
    hideGraphTooltip();
  });
  gStage.addEventListener("click", (e) => {
    if (gMoved) return;
    const node = e.target.closest(".graph-citing-node");
    if (node && node.dataset.eid) openEvidenceDrawer(node.dataset.eid);
  });

  // Report evidence chip clicks
  $("reportArticle").addEventListener("click", (e) => {
    const chip = e.target.closest(".ev-chip");
    if (chip && chip.dataset.eid) openEvidenceDrawer(chip.dataset.eid);
  });

  // Evidence table filters & row clicks
  $("evSearch").addEventListener("input", renderEvidenceTable);
  $("evRelFilter").addEventListener("change", renderEvidenceTable);
  $("evVerFilter").addEventListener("change", renderEvidenceTable);
  $("evTableBody").addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-eid]");
    if (row && row.dataset.eid) openEvidenceDrawer(row.dataset.eid);
  });

  // Evidence Side-Pane close
  $("btnCloseDrawer").addEventListener("click", closeEvidenceDrawer);

  // Stop & Export menu
  $("btnStopRun").addEventListener("click", handleCancelRun);
  $("btnExportToggle").addEventListener("click", (e) => {
    e.stopPropagation();
    $("exportMenu").classList.toggle("hidden");
  });
  $("exportMenu").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-export]");
    if (btn) handleExport(btn.dataset.export);
  });
  document.addEventListener("click", () => {
    $("exportMenu").classList.add("hidden");
    $("codexPopover").classList.add("hidden");
    $("projectAssignMenu").classList.add("hidden");
    const pm = $("petMenu");
    if (pm) pm.classList.add("hidden");
  });

  // Settings modal
  $("btnOpenSettings").addEventListener("click", () => openSettingsModal());
  $("btnCloseSettings").addEventListener("click", closeSettingsModal);
  $("btnCancelSettings").addEventListener("click", closeSettingsModal);
  $("settingsBackdrop").addEventListener("click", closeSettingsModal);
  $("settingsForm").addEventListener("submit", handleSaveSettings);

  // Clean Centered Action Dialog (New/Rename Project & Delete Confirm)
  $("btnCloseDialog").addEventListener("click", () => closeDialogModal(null));
  $("btnCancelDialog").addEventListener("click", () => closeDialogModal(null));
  $("dialogBackdrop").addEventListener("click", () => closeDialogModal(null));
  $("dialogQuickTags").addEventListener("click", (e) => {
    const tagBtn = e.target.closest("[data-fill-tag]");
    if (!tagBtn) return;
    $("dialogInput").value = tagBtn.dataset.fillTag;
    $("dialogInput").focus();
  });
  $("dialogForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const isInputVisible = !$("dialogInputWrap").classList.contains("hidden");
    const val = $("dialogInput").value.trim();
    if (isInputVisible && !val) {
      $("dialogInput").focus();
      return;
    }
    closeDialogModal({
      value: val,
      checked: $("dialogCheck").checked,
    });
  });
  document.querySelectorAll(".modal-nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".modal-nav-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".settings-section").forEach((s) => s.classList.remove("active"));
      btn.classList.add("active");
      $(btn.dataset.section).classList.add("active");
    });
  });

  // Escape closes modals/drawers
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeDialogModal(null);
      closeEvidenceDrawer();
      closeSettingsModal();
      $("exportMenu").classList.add("hidden");
      $("codexPopover").classList.add("hidden");
      $("projectAssignMenu").classList.add("hidden");
    }
  });
}

/* ==================== Cute Hideable Scholar Owl Pet ==================== */

const PET_LINES = [
  "咕咕~ 今天想追踪哪位学者的影响力呀？",
  "每条引用我都会翻原文核对，绝不瞎编哦！",
  "文献我来翻，你喝口水歇会儿~",
  "右键我可以解锁抛帽、翻跟头和飞行巡逻哦！",
  "双击我抛博士帽庆祝，三连击看我空中翻跟头 ✨",
  "熬夜写报告辛苦啦，引宝陪着你 ✨",
];

const PET_FORTUNES = [
  "🔮 今日学术签：审稿人全员 Strong Accept，零 Major Revision！",
  "🔮 饮水思源签：每条引文皆有出处，h-index 稳步节节高 ✨",
  "🔮 科研灵感签：读完这篇 Related Work，下一个 SOTA 就在眼前！",
  "🔮 摸鱼护肝签：跑实验的时候记得喝口水，起身伸个懒腰~",
  "🔮 玄学加持签：今天不仅不 429，全文 PDF 还全都能直达！",
  "🔮 论文运势签：你的方法即将被顶会论文当作强基线并大夸简洁高效 🎓",
];

const PET_THINKING_LINES = [
  "正在拿着放大镜逐字核查引文语境…",
  "咕咕~ 正在翻查后续引用论文和作者头衔~",
  "别急哦，我正在帮你核对每一条 [E####] 证据~",
];

const petState = {
  visible: true,
  lineIdx: 0,
  fortuneIdx: 0,
  thinkLineIdx: 0,
  bubbleTimer: null,
  moodTimer: null,
  blinkTimer: null,
  wanderTimer: null,
  wanderRaf: 0,
  dragging: false,
  lastUserActivity: Date.now(),
  lastCelebratedSid: null,
  tapCount: 0,
  tapResetTimer: null,
  patScore: 0,
  lastPatX: null,
  lastPatAt: 0,
};

function spawnPetParticles(symbols = ["✨", "🎓", "💡", "★", "♥"]) {
  const host = $("petParticles");
  if (!host || !petState.visible) return;
  for (let i = 0; i < symbols.length; i += 1) {
    const node = document.createElement("span");
    node.className = "pet-particle";
    node.textContent = symbols[i];
    const angle = (-Math.PI * 0.85) + (i / Math.max(1, symbols.length - 1)) * (Math.PI * 0.7) + (Math.random() - 0.5) * 0.28;
    const dist = 36 + Math.random() * 34;
    node.style.setProperty("--px", `${Math.round(Math.cos(angle) * dist)}px`);
    node.style.setProperty("--py", `${Math.round(Math.sin(angle) * dist - 14)}px`);
    node.style.setProperty("--pr", `${Math.round((Math.random() - 0.5) * 70)}deg`);
    host.appendChild(node);
    setTimeout(() => node.remove(), 980);
  }
}

function petCelebrate(customLine = null) {
  const root = $("citePet");
  if (!root || !petState.visible) return;
  stopPetWanderAnim();
  root.dataset.mood = "idle";
  root.dataset.action = "celebrating";
  spawnPetParticles(["🎓", "✨", "★", "💡", "♥", "✨", "📄"]);
  petSay(customLine || "耶！抛起小博士帽庆祝一下 🎓✨", 3200);
  setTimeout(() => {
    if (root.dataset.action === "celebrating") root.dataset.action = "rest";
  }, 980);
}

function petBackflip() {
  const root = $("citePet");
  if (!root || !petState.visible) return;
  stopPetWanderAnim();
  root.dataset.mood = "idle";
  root.dataset.action = "backflip";
  spawnPetParticles(["✨", "⚡", "★", "✨"]);
  petSay("咕咕！空中 360° 后空翻——完美落地 10.0 分！", 3000);
  setTimeout(() => {
    if (root.dataset.action === "backflip") root.dataset.action = "rest";
  }, 900);
}

function petFlyAround() {
  const root = $("citePet");
  if (!root || !petState.visible || petState.dragging) return;
  stopPetWanderAnim();
  root.dataset.mood = "idle";
  const rect = root.getBoundingClientRect();
  const startLeft = rect.left;
  const startTop = rect.top;
  const { minX, maxX } = getSafePetXRange();
  const targetLeft =
    startLeft > (minX + maxX) / 2
      ? minX + Math.random() * Math.max(40, (maxX - minX) * 0.35)
      : maxX - Math.random() * Math.max(40, (maxX - minX) * 0.35);
  const targetTop = Math.max(76, Math.min(window.innerHeight - 108, startTop));

  root.style.right = "auto";
  root.style.bottom = "auto";
  root.style.left = `${Math.round(startLeft)}px`;
  root.style.top = `${Math.round(startTop)}px`;
  root.dataset.facing = targetLeft > startLeft ? "right" : "left";
  root.dataset.action = "flying";
  petSay("起飞巡逻去咯~ 🕊️", 2200);

  const durationMs = 1550;
  const startTime = performance.now();
  const arcHeight = Math.min(130, Math.max(60, startTop - 80));
  const step = (now) => {
    if (petState.dragging || !petState.visible) {
      stopPetWanderAnim();
      return;
    }
    const t = Math.min(1, (now - startTime) / durationMs);
    const eased = -(Math.cos(Math.PI * t) - 1) / 2;
    const x = startLeft + (targetLeft - startLeft) * eased;
    const y = startTop + (targetTop - startTop) * eased - Math.sin(Math.PI * t) * arcHeight;
    root.style.left = `${x.toFixed(1)}px`;
    root.style.top = `${Math.max(58, y).toFixed(1)}px`;
    if (t < 1) {
      petState.wanderRaf = requestAnimationFrame(step);
    } else {
      petState.wanderRaf = 0;
      root.dataset.action = "rest";
      spawnPetParticles(["✨", "★"]);
    }
  };
  petState.wanderRaf = requestAnimationFrame(step);
}

function petReportUsage() {
  const u = state.liveUsage;
  if (u && u.total_tokens > 0) {
    const hitPct =
      u.prompt_tokens > 0 ? `（缓存命中 ${(Number(u.cache_hit_rate || 0) * 100).toFixed(0)}%）` : "";
    const modelLbl = u.pricing_label || u.model || "当前模型";
    setPetMood("happy", 1000);
    petSay(
      `本轮已消耗 ${formatTokenCount(u.total_tokens)} tokens${hitPct}，按 ${modelLbl} 估算约 ¥${Number(u.cost_cny || 0).toFixed(2)} ($${Number(u.cost_usd || 0).toFixed(3)})~`,
      4800
    );
  } else {
    setPetMood("happy", 900);
    petSay("当前还没有消耗 Token，发起一次调研我就会帮你实时记账哦~", 3400);
  }
}

function petDrawFortune() {
  setPetMood("happy", 1100);
  spawnPetParticles(["🔮", "✨", "★"]);
  petSay(PET_FORTUNES[petState.fortuneIdx % PET_FORTUNES.length], 4200);
  petState.fortuneIdx += 1;
}

function setPetVisible(visible, { announce = false } = {}) {
  petState.visible = Boolean(visible);
  localStorage.setItem("citetrace_pet_visible", petState.visible ? "1" : "0");
  const root = $("citePet");
  if (root) root.classList.toggle("pet-hidden", !petState.visible);
  const sideBtn = $("btnPetToggle");
  if (sideBtn) sideBtn.classList.toggle("pet-on", petState.visible);
  const chk = $("setPetVisible");
  if (chk) chk.checked = petState.visible;
  const menu = $("petMenu");
  if (menu) menu.classList.add("hidden");
  if (!petState.visible) {
    stopPetWanderAnim();
  } else {
    schedulePetAction();
  }
  if (announce && petState.visible) {
    setPetMood("happy", 1100);
    spawnPetParticles(["✨", "♥"]);
    petSay("咕咕~ 引宝闪亮登场啦！", 2600);
  }
}

function setPetMood(mood, revertAfterMs = 0) {
  const root = $("citePet");
  if (!root) return;
  clearTimeout(petState.moodTimer);
  const prev = root.dataset.mood;
  root.dataset.mood = mood || "idle";
  if (mood === "thinking" && prev !== "thinking") {
    schedulePetAction(1400);
  }
  if (revertAfterMs > 0) {
    petState.moodTimer = setTimeout(() => {
      if (root.dataset.mood === mood) root.dataset.mood = "idle";
    }, revertAfterMs);
  }
}

function petSay(text, durationMs = 3400) {
  const bubble = $("petBubble");
  if (!bubble || !petState.visible) return;
  bubble.textContent = text;
  bubble.classList.remove("hidden");
  clearTimeout(petState.bubbleTimer);
  petState.bubbleTimer = setTimeout(() => bubble.classList.add("hidden"), durationMs);
}

function stopPetWanderAnim() {
  if (petState.wanderRaf) {
    cancelAnimationFrame(petState.wanderRaf);
    petState.wanderRaf = 0;
  }
  const root = $("citePet");
  if (root && (root.dataset.action === "wandering" || root.dataset.action === "flying")) {
    root.dataset.action = "rest";
  }
}

function wanderPetTo(targetLeft, durationMs) {
  const root = $("citePet");
  if (!root || !petState.visible || petState.dragging) return;
  stopPetWanderAnim();

  const rect = root.getBoundingClientRect();
  const startLeft = rect.left;
  const dist = targetLeft - startLeft;
  if (Math.abs(dist) < 24) return;

  // Convert from right/bottom anchor to explicit left/top once wandering starts
  root.style.right = "auto";
  root.style.bottom = "auto";
  root.style.left = `${Math.round(startLeft)}px`;
  root.style.top = `${Math.round(rect.top)}px`;

  root.dataset.facing = dist > 0 ? "right" : "left";
  root.dataset.action = "wandering";

  const startTime = performance.now();
  const step = (now) => {
    if (petState.dragging || !petState.visible || root.dataset.mood === "sleep") {
      stopPetWanderAnim();
      return;
    }
    const t = Math.min(1, (now - startTime) / durationMs);
    // Smooth easeInOutSine for gentle waddling
    const eased = -(Math.cos(Math.PI * t) - 1) / 2;
    const curLeft = startLeft + dist * eased;
    root.style.left = `${curLeft.toFixed(1)}px`;
    if (t < 1) {
      petState.wanderRaf = requestAnimationFrame(step);
    } else {
      petState.wanderRaf = 0;
      root.dataset.action = "rest";
    }
  };
  petState.wanderRaf = requestAnimationFrame(step);
}

function getSafePetXRange() {
  const shell = $("appShell");
  const sidebarW = shell && shell.classList.contains("sidebar-collapsed") ? 18 : 284;
  const minX = Math.min(window.innerWidth - 116, sidebarW);
  const maxX = Math.max(minX, window.innerWidth - 110);
  return { minX, maxX };
}

function performAutonomousPetAction() {
  const root = $("citePet");
  if (!root || !petState.visible || petState.dragging) {
    schedulePetAction();
    return;
  }
  const mood = root.dataset.mood || "idle";

  if (mood === "sleep") {
    schedulePetAction(8000);
    return;
  }

  // Thinking patrol: actively wander gently with magnifying glass & floating paper
  if (mood === "thinking") {
    const { minX, maxX } = getSafePetXRange();
    const rect = root.getBoundingClientRect();
    const span = Math.max(80, Math.min(240, (maxX - minX) * 0.45));
    const goLeft = rect.left > (minX + maxX) / 2;
    const rawTarget = goLeft
      ? rect.left - (70 + Math.random() * span)
      : rect.left + (70 + Math.random() * span);
    const targetX = Math.max(minX, Math.min(maxX, rawTarget));
    wanderPetTo(targetX, 2400 + Math.random() * 1400);
    if (Math.random() < 0.35) {
      petSay(PET_THINKING_LINES[petState.thinkLineIdx % PET_THINKING_LINES.length], 3200);
      petState.thinkLineIdx += 1;
    }
    schedulePetAction(4200 + Math.random() * 2400);
    return;
  }

  // Auto-doze after 90s of complete idle
  if (mood === "idle" && Date.now() - petState.lastUserActivity > 90000) {
    setPetMood("sleep");
    schedulePetAction(10000);
    return;
  }

  // Idle lively behaviors: 55% wander along bottom edge, 25% curious head-tilt, 20% wing stretch
  if (mood === "idle") {
    const roll = Math.random();
    if (roll < 0.55) {
      const { minX, maxX } = getSafePetXRange();
      const rect = root.getBoundingClientRect();
      const delta = (Math.random() < 0.5 ? -1 : 1) * (90 + Math.random() * 180);
      let targetX = rect.left + delta;
      if (targetX < minX || targetX > maxX) {
        targetX = rect.left - delta;
      }
      targetX = Math.max(minX, Math.min(maxX, targetX));
      wanderPetTo(targetX, 2200 + Math.random() * 1500);
    } else if (roll < 0.8) {
      root.dataset.action = "tilting";
      setTimeout(() => {
        if (root.dataset.action === "tilting") root.dataset.action = "rest";
      }, 1650);
    } else {
      root.dataset.action = "stretching";
      setTimeout(() => {
        if (root.dataset.action === "stretching") root.dataset.action = "rest";
      }, 1250);
    }
  }
  schedulePetAction(5500 + Math.random() * 4200);
}

function schedulePetAction(customDelayMs = null) {
  clearTimeout(petState.wanderTimer);
  const delay = customDelayMs ?? 5200 + Math.random() * 4000;
  petState.wanderTimer = setTimeout(performAutonomousPetAction, delay);
}

function schedulePetBlink() {
  clearTimeout(petState.blinkTimer);
  const delay = 3200 + Math.random() * 4200;
  petState.blinkTimer = setTimeout(() => {
    const root = $("citePet");
    if (root && petState.visible && root.dataset.mood === "idle") {
      root.classList.add("blinking");
      setTimeout(() => root.classList.remove("blinking"), 140);
    }
    schedulePetBlink();
  }, delay);
}

function initPet() {
  const saved = localStorage.getItem("citetrace_pet_visible");
  setPetVisible(saved !== "0");
  schedulePetBlink();
  schedulePetAction(4200);

  const root = $("citePet");
  const stage = $("petStage");
  if (!root || !stage) return;

  // Toggle buttons ONLY in bottom-left sidebar footer & Settings checkbox (no X on owl)
  $("btnPetToggle").addEventListener("click", () => {
    setPetVisible(!petState.visible, { announce: true });
  });
  $("setPetVisible").addEventListener("change", (e) => {
    setPetVisible(e.target.checked);
  });

  // Track user activity & wake owl gently if typing
  const markActive = () => {
    petState.lastUserActivity = Date.now();
    if (root.dataset.mood === "sleep") {
      setPetMood("idle");
    }
  };
  document.addEventListener("keydown", markActive, { passive: true });
  document.addEventListener("pointerdown", () => {
    petState.lastUserActivity = Date.now();
  }, { passive: true });

  // Keep owl within viewport on window resize
  window.addEventListener("resize", () => {
    if (root.style.left) {
      const { minX, maxX } = getSafePetXRange();
      const cur = parseFloat(root.style.left) || maxX;
      root.style.left = `${Math.max(minX, Math.min(maxX, cur))}px`;
      const curTop = parseFloat(root.style.top) || window.innerHeight - 110;
      root.style.top = `${Math.max(56, Math.min(window.innerHeight - 96, curTop))}px`;
    }
  });

  // Gentle mouse eye tracking (accounts for horizontal flip when facing right)
  let eyeRaf = 0;
  document.addEventListener("pointermove", (e) => {
    if (!petState.visible || root.dataset.mood === "sleep" || eyeRaf) return;
    eyeRaf = requestAnimationFrame(() => {
      eyeRaf = 0;
      const rect = stage.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height * 0.42;
      const dx = e.clientX - cx;
      const dy = e.clientY - cy;
      const dist = Math.hypot(dx, dy) || 1;
      const maxShift = 2.3;
      const flip = root.dataset.facing === "right" ? -1 : 1;
      const tx = ((dx / dist) * Math.min(dist / 70, 1) * maxShift * flip).toFixed(2);
      const ty = ((dy / dist) * Math.min(dist / 70, 1) * maxShift).toFixed(2);
      const pL = $("petPupilL");
      const pR = $("petPupilR");
      if (pL) pL.setAttribute("transform", `translate(${tx}, ${ty})`);
      if (pR) pR.setAttribute("transform", `translate(${tx}, ${ty})`);
    });
  });

  // Drag to reposition OR tap for happy bounce & speech bubble
  let moved = false;
  let startX = 0;
  let startY = 0;
  let origLeft = 0;
  let origTop = 0;

  stage.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    stopPetWanderAnim();
    petState.dragging = true;
    moved = false;
    startX = e.clientX;
    startY = e.clientY;
    const rect = root.getBoundingClientRect();
    origLeft = rect.left;
    origTop = rect.top;
    stage.setPointerCapture(e.pointerId);
  });

  stage.addEventListener("pointermove", (e) => {
    if (!petState.dragging) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    if (!moved && Math.hypot(dx, dy) > 6) {
      moved = true;
      root.style.right = "auto";
      root.style.bottom = "auto";
    }
    if (moved) {
      const nextLeft = Math.max(8, Math.min(window.innerWidth - 96, origLeft + dx));
      const nextTop = Math.max(56, Math.min(window.innerHeight - 96, origTop + dy));
      root.style.left = `${nextLeft}px`;
      root.style.top = `${nextTop}px`;
    }
  });

  const endDrag = () => {
    if (!petState.dragging) return;
    petState.dragging = false;
    petState.lastUserActivity = Date.now();
    if (!moved) {
      petState.tapCount += 1;
      clearTimeout(petState.tapResetTimer);
      petState.tapResetTimer = setTimeout(() => {
        petState.tapCount = 0;
      }, 650);

      if (petState.tapCount >= 3) {
        petState.tapCount = 0;
        petBackflip();
      } else if (root.dataset.mood === "sleep") {
        setPetMood("happy", 1000);
        petSay("唔~ 睡醒啦！继续干活！", 2600);
      } else {
        setPetMood("happy", 1000);
        const u = state.liveUsage;
        if (u && u.total_tokens > 0 && petState.lineIdx % 2 === 0) {
          petReportUsage();
        } else {
          petSay(PET_LINES[petState.lineIdx % PET_LINES.length]);
        }
        petState.lineIdx += 1;
      }
    } else {
      spawnPetParticles(["✨"]);
    }
    schedulePetAction(5500);
  };
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);

  // Double-click -> joyful mortarboard hat toss celebration!
  stage.addEventListener("dblclick", () => {
    petCelebrate();
  });

  // Gentle head-pat interaction (rub mouse side-to-side over owl's head -> hearts!)
  stage.addEventListener("pointermove", (e) => {
    if (petState.dragging || root.dataset.mood === "sleep") return;
    const rect = stage.getBoundingClientRect();
    const inHeadZone = e.clientY - rect.top < rect.height * 0.45;
    if (!inHeadZone) return;
    const now = Date.now();
    if (petState.lastPatX != null && Math.abs(e.clientX - petState.lastPatX) > 10) {
      petState.patScore += 1;
      petState.lastPatX = e.clientX;
      if (petState.patScore >= 5 && now - petState.lastPatAt > 3500) {
        petState.patScore = 0;
        petState.lastPatAt = now;
        root.dataset.action = "patting";
        spawnPetParticles(["♥", "✨", "♥"]);
        petSay("咕噜噜~ 摸头最舒服啦 ♥", 2400);
        setTimeout(() => {
          if (root.dataset.action === "patting") root.dataset.action = "rest";
        }, 760);
      }
    } else if (petState.lastPatX == null) {
      petState.lastPatX = e.clientX;
    }
  });
  stage.addEventListener("pointerleave", () => {
    petState.patScore = 0;
    petState.lastPatX = null;
  });

  // In-page right-click trick menu (replaces browser context menu cleanly)
  const petMenu = $("petMenu");
  if (petMenu) {
    stage.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const sleepBtn = $("petMenuSleepBtn");
      if (sleepBtn) {
        sleepBtn.textContent =
          root.dataset.mood === "sleep" ? "☀ 叫醒引宝" : "💤 打个小盹儿";
      }
      petMenu.classList.toggle("hidden");
    });
    petMenu.addEventListener("click", (e) => {
      e.stopPropagation();
      const btn = e.target.closest("[data-pet-cmd]");
      if (!btn) return;
      const cmd = btn.dataset.petCmd;
      petMenu.classList.add("hidden");
      if (cmd === "usage") petReportUsage();
      else if (cmd === "celebrate") petCelebrate();
      else if (cmd === "backflip") petBackflip();
      else if (cmd === "fly") petFlyAround();
      else if (cmd === "fortune") petDrawFortune();
      else if (cmd === "sleep") {
        stopPetWanderAnim();
        if (root.dataset.mood === "sleep") {
          setPetMood("idle");
          petSay("伸个懒腰，精神满满~", 2400);
          schedulePetAction(4000);
        } else {
          setPetMood("sleep");
          petSay("晚安，小睡一会儿 zZz…", 2200);
        }
      } else if (cmd === "hide") {
        setPetVisible(false, { announce: false });
      }
    });
  }
}

async function init() {
  bindEvents();
  initPet();
  await Promise.all([loadHealth(), loadSettings(), loadProjects(), loadSessions()]);
}

init();
