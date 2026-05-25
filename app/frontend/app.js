/* ═══════════════════════════════════════
   Chatflow — App JS
   SPA navigation + API + Presets Loja de Roupa
   ═══════════════════════════════════════ */

// ── DOM refs ──
const $ = (id) => document.getElementById(id);
const toastContainer = $("toastContainer");
const landing = $("landing");
const loginPage = $("loginPage");
const dashboard = $("dashboard");
const sidebar = $("sidebar");
const sidebarOverlay = $("sidebarOverlay");

const loginEmail = $("loginEmail");
const loginPassword = $("loginPassword");
const loginError = $("loginError");

const signupPage = $("signupPage");
const signupName = $("signupName");
const signupEmail = $("signupEmail");
const signupPassword = $("signupPassword");
const signupPasswordConfirm = $("signupPasswordConfirm");
const signupPlan = $("signupPlan");
const signupError = $("signupError");

const statusLog = $("statusLog");
const webhookResult = $("webhookResult");
const webhookRequest = $("webhookRequest");

const drawer = $("conversationDrawer");
const drawerTitle = $("drawerTitle");
const drawerMeta = $("drawerMeta");
const drawerMessages = $("drawerMessages");
const manualMessage = $("manualMessage");

let activeConversationId = null;
let currentPage = "home";

const ADMIN_MODE_TOKEN_STORAGE_KEY = "chatflow_admin_mode_token";
const BASIC_PAGES = new Set([
  "home",
  "leads",
  "appointments",
  "coupons",
  "conversations",
  "settings",
  "chat-test",
]);
const ADVANCED_PAGES = new Set([
  "templates",
  "automations",
  "blueprints",
  "catalog",
  "webhooks",
]);
let adminModeConfigured = false;
let adminModeUnlocked = false;
let settingsSecretBuffer = "";
let settingsSecretTimer = null;

// ── Presets para Loja de Roupa ──
const clothingPresets = [
  {
    id: "tamanhos",
    icon: "📏",
    label: "Tamanhos",
    key: "faq_tamanho",
    name: "Tabela de Tamanhos",
    match_value: "tamanho",
    response_text:
      "Nossos tamanhos seguem a tabela:\n\n• P (36-38)\n• M (40-42)\n• G (44-46)\n• GG (48-50)\n\nSe precisar de ajuda para escolher, me envie suas medidas! 📏",
  },
  {
    id: "troca",
    icon: "🔄",
    label: "Trocas",
    key: "faq_troca",
    name: "Troca e Devolução",
    match_value: "troca",
    response_text:
      "Você pode trocar em até 30 dias após o recebimento. O produto precisa estar com etiqueta e sem uso.\n\nQuer iniciar uma troca? Me envie o número do pedido! 🔄",
  },
  {
    id: "entrega",
    icon: "🚚",
    label: "Entrega",
    key: "faq_entrega",
    name: "Prazo de Entrega",
    match_value: "entrega",
    response_text:
      "Enviamos para todo o Brasil! 🚚\n\n• Capitais: 3-7 dias úteis\n• Interior: 7-15 dias úteis\n• Frete grátis acima de R$199\n\nQuer calcular o frete? Me envie seu CEP!",
  },
  {
    id: "pagamento",
    icon: "💳",
    label: "Pagamento",
    key: "faq_pagamento",
    name: "Formas de Pagamento",
    match_value: "pagamento",
    response_text:
      "Aceitamos as seguintes formas de pagamento:\n\n• PIX (5% de desconto)\n• Cartão em até 10x sem juros\n• Boleto bancário\n\nQual você prefere? 💳",
  },
  {
    id: "promocao",
    icon: "🏷️",
    label: "Promoções",
    key: "faq_promocao",
    name: "Promoções e Cupons",
    match_value: "promoção",
    response_text:
      "Temos promoções toda semana! 🏷️\n\nSiga nosso Instagram para não perder nenhuma oferta.\n\nQuer que eu envie o cupom de desconto ativo?",
  },
  {
    id: "rastreio",
    icon: "📦",
    label: "Rastreio",
    key: "faq_rastreio",
    name: "Rastreio de Pedido",
    match_value: "rastreio",
    response_text:
      "Para rastrear seu pedido, me envie:\n\n• Número do pedido, ou\n• CPF cadastrado na compra\n\nAssim consigo verificar o status da entrega para você! 📦",
  },
  {
    id: "horario",
    icon: "🕐",
    label: "Horário",
    key: "faq_horario",
    name: "Horário de Funcionamento",
    match_value: "horario",
    response_text:
      "Nosso horário de atendimento é de segunda a sábado, das 9h às 18h.\n\nAos domingos e feriados estamos fechados, mas você pode deixar sua mensagem que respondemos no próximo dia útil! 🕐",
  },
  {
    id: "saudacao",
    icon: "👋",
    label: "Saudação",
    key: "faq_saudacao",
    name: "Saudação / Boas-vindas",
    match_value: "oi",
    response_text:
      "Olá! Bem-vindo(a) à nossa loja! Como posso te ajudar hoje?\n\nVocê pode perguntar sobre:\n• Produtos e tamanhos\n• Entregas e rastreio\n• Trocas e devoluções\n• Formas de pagamento\n\nEstou aqui para ajudar! 👋",
  },
];

// Presets for webhook testing
const webhookPresets = {
  tamanho: "Qual o tamanho que devo pedir?",
  troca: "Quero trocar um produto",
  entrega: "Qual o prazo de entrega?",
  pagamento: "Quais formas de pagamento?",
  humano: "Quero falar com um atendente",
};

// ── Utilities ──

function apiBase() {
  return "/api/v1";
}

function showToast(message, type = "info") {
  const icons = {
    success: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>',
    error: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>',
    warning: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
    info: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
  };
  const toastType = type === "error" ? "error" : type === "warning" ? "warning" : type === "success" ? "success" : "info";

  const el = document.createElement("div");
  el.className = `toast toast-${toastType}`;
  el.innerHTML = `
    <span class="toast-icon">${icons[toastType] || icons.info}</span>
    <span class="toast-text">${escapeHtml(message)}</span>
    <button class="toast-close" type="button">&times;</button>
    <span class="toast-progress"></span>
  `;
  el.querySelector(".toast-close").onclick = () => removeToast(el);

  // Limit to 3 toasts
  while (toastContainer.children.length >= 3) {
    toastContainer.removeChild(toastContainer.firstChild);
  }
  toastContainer.appendChild(el);

  const timer = setTimeout(() => removeToast(el), 3200);
  el._timer = timer;
}

function removeToast(el) {
  if (!el.parentNode) return;
  clearTimeout(el._timer);
  el.classList.add("toast-removing");
  setTimeout(() => el.remove(), 300);
}

function setLoading(button, isLoading, label) {
  if (!button) return;
  if (isLoading) {
    button.dataset.label = button.textContent;
    button.textContent = label || "Carregando...";
    button.disabled = true;
  } else {
    button.textContent = button.dataset.label || button.textContent;
    button.disabled = false;
  }
}

function logStatus(message, data) {
  const entry = data ? `${message}\n${JSON.stringify(data, null, 2)}` : message;
  statusLog.textContent = entry;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str || "";
  return div.innerHTML;
}

// ── Auth (JWT) ──

function authToken() {
  return localStorage.getItem("chatflow_token");
}

function adminModeToken() {
  return sessionStorage.getItem(ADMIN_MODE_TOKEN_STORAGE_KEY);
}

function setAdminModeToken(token) {
  if (token) {
    sessionStorage.setItem(ADMIN_MODE_TOKEN_STORAGE_KEY, token);
  } else {
    sessionStorage.removeItem(ADMIN_MODE_TOKEN_STORAGE_KEY);
  }
}

function decodeJwtPayload(token) {
  try {
    const parts = String(token || "").split(".");
    if (parts.length < 2) return null;
    const base64Url = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64Url + "=".repeat((4 - (base64Url.length % 4)) % 4);
    return JSON.parse(atob(padded));
  } catch {
    return null;
  }
}

function isLoggedIn() {
  const token = authToken();
  if (!token) return false;
  const payload = decodeJwtPayload(token);
  const exp = Number(payload?.exp || 0);
  if (exp > 0 && Date.now() / 1000 >= exp) {
    localStorage.removeItem("chatflow_token");
    localStorage.removeItem("chatflow_user");
    setAdminModeToken(null);
    return false;
  }
  return true;
}

function headers() {
  const base = { "Content-Type": "application/json" };
  const token = authToken();
  const adminToken = adminModeToken();
  if (token) base.Authorization = `Bearer ${token}`;
  if (adminToken) base["X-Admin-Mode-Token"] = adminToken;
  return base;
}

function getCurrentUser() {
  try {
    return JSON.parse(localStorage.getItem("chatflow_user") || "null");
  } catch { return null; }
}

async function handleResponse(response) {
  const text = await response.text();
  let payload = {};
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = { raw: text };
    }
  }
  if (!response.ok) {
    const error = new Error(payload?.error?.message || response.statusText || "Erro inesperado");
    error.status = response.status;
    error.payload = payload;
    throw error;
  }
  return payload;
}

let _connectionOk = true;

async function fetchJson(path, options = {}) {
  try {
    const response = await fetch(`${apiBase()}${path}`, options);
    const result = await handleResponse(response);
    // Only mark as connected AFTER successful response parsing
    if (_connectionOk === false) {
      _connectionOk = true;
      hideConnectionBanner();
    }
    return result;
  } catch (err) {
    if (err.status === 401) {
      const code = err.payload?.error?.code;
      const msg = String(err.message || "").toLowerCase();
      if (code === "invalid_auth" || msg.includes("invalid credentials")) {
        logout();
        showToast("Sessão expirada. Faça login novamente.", "warning");
        throw err;
      }
    }
    if (err.status === 403 && err.payload?.error?.code === "admin_mode_required") {
      setAdminModeToken(null);
      adminModeUnlocked = false;
      applySidebarVisibility();
      updateAdminModeStatusUi();
      if (currentPage !== "settings") {
        showToast("Modo Admin necessário. Desbloqueie em Configurações.", "warning");
        navigateTo("settings");
      }
    }
    if (err.status === 500 || err.message === "Failed to fetch" || err.name === "TypeError") {
      _connectionOk = false;
      showConnectionBanner();
    }
    throw err;
  }
}

async function login() {
  const email = loginEmail.value.trim();
  const password = loginPassword.value.trim();
  if (!email || !password) {
    loginError.textContent = "Informe email e senha";
    return;
  }
  loginError.textContent = "";
  const btn = $("btnLogin");
  setLoading(btn, true, "Entrando...");
  try {
    const data = await fetchJson("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    setAdminModeToken(null);
    localStorage.setItem("chatflow_token", data.token);
    localStorage.setItem("chatflow_user", JSON.stringify(data.user));
    showDashboard();
    bootstrap().catch(() => {});
  } catch (err) {
    if (err.status === 403) {
      loginError.textContent = "Email ou senha incorretos";
    } else {
      loginError.textContent = "Erro de conexão. Verifique se a API está online.";
    }
  } finally {
    setLoading(btn, false);
  }
}

async function signup() {
  const name = signupName.value.trim();
  const email = signupEmail.value.trim();
  const password = signupPassword.value;
  const confirmPw = signupPasswordConfirm.value;
  const plan = signupPlan.value || "starter";

  signupError.textContent = "";

  if (!name || !email || !password) {
    signupError.textContent = "Preencha todos os campos";
    return;
  }
  if (password.length < 8) {
    signupError.textContent = "A senha deve ter pelo menos 8 caracteres";
    return;
  }
  if (!/[a-zA-Z]/.test(password) || !/[0-9]/.test(password)) {
    signupError.textContent = "A senha deve conter pelo menos uma letra e um número";
    return;
  }
  if (password !== confirmPw) {
    signupError.textContent = "As senhas não coincidem";
    return;
  }

  const btn = $("btnSignup");
  setLoading(btn, true, "Criando conta...");
  try {
    const data = await fetchJson("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, password, plan }),
    });
    setAdminModeToken(null);
    localStorage.setItem("chatflow_token", data.token);
    localStorage.setItem("chatflow_user", JSON.stringify(data.user));
    showDashboard();
    bootstrap().catch(() => {});
    showToast("Conta criada com sucesso! Bem-vindo ao Chatflow.", "success");
  } catch (err) {
    if (err.payload?.error?.code === "email_exists") {
      signupError.textContent = "Este email já está cadastrado";
    } else {
      signupError.textContent = err.message || "Erro ao criar conta";
    }
  } finally {
    setLoading(btn, false);
  }
}

function logout() {
  localStorage.removeItem("chatflow_token");
  localStorage.removeItem("chatflow_user");
  setAdminModeToken(null);
  adminModeConfigured = false;
  adminModeUnlocked = false;
  showLandingPage();
}

// ── Page Navigation ──

function hideAllPages() {
  landing.hidden = true;
  loginPage.hidden = true;
  if (signupPage) signupPage.hidden = true;
  dashboard.hidden = true;
  const termsPage = $("termsPage");
  const privacyPage = $("privacyPage");
  if (termsPage) termsPage.hidden = true;
  if (privacyPage) privacyPage.hidden = true;
}

function showLandingPage() {
  hideAllPages();
  landing.hidden = false;
}

function showLoginPage() {
  hideAllPages();
  loginPage.hidden = false;
  loginEmail.focus();
}

function showSignupPage(plan) {
  hideAllPages();
  signupPage.hidden = false;
  if (plan && signupPlan) signupPlan.value = plan;
  signupName.focus();
}

function showDashboard() {
  hideAllPages();
  dashboard.hidden = false;
  applySidebarVisibility();
}

function showTermsPage() {
  hideAllPages();
  $("termsPage").hidden = false;
}

function showPrivacyPage() {
  hideAllPages();
  $("privacyPage").hidden = false;
}

function isAdvancedPage(page) {
  return ADVANCED_PAGES.has(page);
}

function canAccessPage(page) {
  if (isAdvancedPage(page)) return adminModeUnlocked;
  return BASIC_PAGES.has(page);
}

function applySidebarVisibility() {
  document.querySelectorAll(".nav-item[data-page]").forEach((item) => {
    const page = item.dataset.page;
    if (!page) return;
    const isAdminOnly = item.dataset.adminOnly === "true";
    const visible = isAdminOnly ? adminModeUnlocked : BASIC_PAGES.has(page);
    item.hidden = !visible;
  });
  applyAdminModuleVisibility();
}

function applyAdminModuleVisibility() {
  document.querySelectorAll('[data-admin-module="true"]').forEach((el) => {
    el.hidden = !adminModeUnlocked;
  });
}

function navigateTo(page) {
  if (!canAccessPage(page)) {
    showToast("Ative o Modo Admin nas Configurações para acessar esse módulo.", "warning");
    page = "settings";
  }
  currentPage = page;

  // Update active nav
  document.querySelectorAll(".nav-item[data-page]").forEach((item) => {
    item.classList.toggle("active", item.dataset.page === page);
  });

  // Show/hide pages with transition
  document.querySelectorAll(".page").forEach((el) => {
    if (el.id === `page-${page}`) {
      el.hidden = false;
      el.classList.remove("page-entering");
      void el.offsetWidth; // force reflow
      el.classList.add("page-entering");
    } else {
      el.hidden = true;
      el.classList.remove("page-entering");
    }
  });

  // Close mobile sidebar
  closeSidebar();

  // Load data for the page (with skeletons)
  const loaders = {
    home: loadHomeStats,
    templates: loadTemplates,
    conversations: loadConversations,
    settings: loadSettings,
    automations: loadAutomations,
    blueprints: loadBlueprints,
    catalog: loadCatalog,
    leads: loadLeads,
    appointments: loadAppointments,
    coupons: loadCoupons,
  };
  if (loaders[page]) {
    showPageSkeleton(page);
    loaders[page]().finally(() => hidePageSkeleton(page));
  }
}

function openSidebar() {
  sidebar.classList.add("open");
  sidebarOverlay.classList.add("visible");
}

function closeSidebar() {
  sidebar.classList.remove("open");
  sidebarOverlay.classList.remove("visible");
}

// ── Home Stats ──

async function loadHomeStats() {
  let conversations = [];
  try {
    const [convs, templates] = await Promise.all([
      fetchJson("/admin/conversations", { headers: headers() }),
      adminModeUnlocked ? fetchJson("/admin/templates", { headers: headers() }) : Promise.resolve([]),
    ]);
    conversations = convs;

    const total = conversations.length;
    const open = conversations.filter((c) => c.status === "open").length;
    const handoff = conversations.filter((c) => c.status === "handoff").length;
    const activeTemplates = templates.filter((t) => t.is_active).length;

    $("statTotal").textContent = total;
    $("statOpen").textContent = open;
    $("statHandoff").textContent = handoff;
    $("statTemplates").textContent = adminModeUnlocked ? activeTemplates : "—";

    logStatus("Sistema online", {
      conversas: total,
      ativas: open,
      handoff: handoff,
      templates: adminModeUnlocked ? activeTemplates : "bloqueado",
    });
  } catch (err) {
    logStatus("Erro ao carregar dados", { error: err.message });
  }

  // Render chart
  renderMiniChart(conversations.length > 0 ? conversations : null);

  // Also update onboarding and recent conversations
  updateOnboarding();
  loadRecentConversations();
}

// ── Health ──

async function checkHealth() {
  try {
    const response = await fetch("/health");
    const payload = await handleResponse(response);
    logStatus("API OK", payload);
    showToast("API online", "info");
  } catch (err) {
    logStatus("API com problema", { error: err.message });
    showToast("Erro ao verificar API", "error");
  }
}

// ── Templates ──
let selectedTemplateIds = new Set();
let loadedTemplatesCache = [];

function renderPresets() {
  const grid = $("presetsGrid");
  grid.innerHTML = clothingPresets
    .map(
      (p) =>
        `<button class="preset-btn" data-preset="${p.id}" type="button">
          <span class="preset-icon">${p.icon}</span>
          ${p.label}
        </button>`
    )
    .join("");

  grid.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const preset = clothingPresets.find((p) => p.id === btn.dataset.preset);
      if (!preset) return;
      setTemplateEditMode(false);
      $("tplKey").value = preset.key;
      $("tplName").value = preset.name;
      $("tplMatchValue").value = preset.match_value;
      $("tplResponse").value = preset.response_text;
      $("tplChannel").value = "";
      $("tplMatchMode").value = "contains";
      $("tplPriority").value = "100";
      $("tplActive").checked = true;
      showToast(`Modelo "${preset.label}" carregado`, "info");
      updateChatPreview();
    });
  });
}

function validateTemplateForm() {
  const key = $("tplKey").value.trim();
  const name = $("tplName").value.trim();
  const matchValue = $("tplMatchValue").value.trim();
  const responseText = $("tplResponse").value.trim();
  if (!key || !name || !matchValue || !responseText) {
    showToast("Preencha todos os campos obrigatórios", "error");
    return false;
  }
  return true;
}

async function createTemplate() {
  if (!validateTemplateForm()) return;
  const button = $("btnCreateTemplate");
  setLoading(button, true, "Salvando...");
  try {
    const editingId = ($("editingTemplateId")?.value || "").trim();
    const payload = {
      key: $("tplKey").value.trim(),
      name: $("tplName").value.trim(),
      channel: $("tplChannel").value || null,
      match_mode: $("tplMatchMode").value,
      match_value: $("tplMatchValue").value.trim(),
      response_text: $("tplResponse").value.trim(),
      priority: Number($("tplPriority").value || 100),
      is_active: $("tplActive").checked,
    };
    if (editingId) {
      await fetchJson(`/admin/templates/${editingId}`, {
        method: "PATCH",
        headers: headers(),
        body: JSON.stringify(payload),
      });
      showToast("Resposta automática atualizada", "success");
    } else {
      await fetchJson("/admin/templates", {
        method: "POST",
        headers: headers(),
        body: JSON.stringify(payload),
      });
      showToast("Resposta automática salva", "success");
    }
    clearTemplateForm();
    updateChatPreview();
    await loadTemplates();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

// ── Delete Template ──

async function deleteTemplate(templateId) {
  if (!confirm("Tem certeza que deseja excluir esta resposta automática?")) return;
  try {
    await fetchJson(`/admin/templates/${templateId}`, {
      method: "DELETE",
      headers: headers(),
    });
    showToast("Template excluído", "info");
    await loadTemplates();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ── Toggle Template Active/Inactive ──

async function toggleTemplate(templateId, currentActive) {
  try {
    await fetchJson(`/admin/templates/${templateId}`, {
      method: "PATCH",
      headers: headers(),
      body: JSON.stringify({ is_active: !currentActive }),
    });
    showToast(currentActive ? "Template desativado" : "Template ativado", "info");
    await loadTemplates();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function setTemplateEditMode(isEditing) {
  const formTitle = $("templateFormTitle");
  const submitBtn = $("btnCreateTemplate");
  const cancelBtn = $("btnCancelTemplateEdit");
  if (formTitle) formTitle.textContent = isEditing ? "Editar resposta" : "Criar nova resposta";
  if (submitBtn) submitBtn.textContent = isEditing ? "Atualizar resposta" : "Salvar resposta";
  if (cancelBtn) cancelBtn.hidden = !isEditing;
}

function clearTemplateForm() {
  $("tplKey").value = "";
  $("tplName").value = "";
  $("tplMatchValue").value = "";
  $("tplResponse").value = "";
  $("tplChannel").value = "";
  $("tplMatchMode").value = "contains";
  $("tplPriority").value = "100";
  $("tplActive").checked = true;
  if ($("editingTemplateId")) $("editingTemplateId").value = "";
  setTemplateEditMode(false);
}

function editTemplate(template) {
  if (!template) return;
  $("tplKey").value = template.key || "";
  $("tplName").value = template.name || "";
  $("tplChannel").value = template.channel || "";
  $("tplMatchMode").value = template.match_mode || "contains";
  $("tplMatchValue").value = template.match_value || "";
  $("tplResponse").value = template.response_text || "";
  $("tplPriority").value = String(template.priority ?? 100);
  $("tplActive").checked = !!template.is_active;
  if ($("editingTemplateId")) $("editingTemplateId").value = template.id || "";
  setTemplateEditMode(true);
  updateChatPreview();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function templateItem(template) {
  const channelBadge = template.channel
    ? `<span class="badge badge-blue">${template.channel}</span>`
    : `<span class="badge badge-default">todos</span>`;

  const statusBdg = template.is_active
    ? `<span class="badge badge-green">Ativo</span>`
    : `<span class="badge badge-default">Inativo</span>`;

  return `
    <div class="list-item" data-template-id="${template.id}">
      <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
        <div style="display:flex; align-items:center; gap:8px;">
          <input type="checkbox" class="tpl-select" data-id="${template.id}" ${selectedTemplateIds.has(template.id) ? "checked" : ""} />
          <strong>${escapeHtml(template.key)}</strong>
        </div>
        <div style="display:flex; gap:6px; align-items:center;">
          ${channelBadge} ${statusBdg}
          <label class="toggle-switch" title="${template.is_active ? 'Desativar' : 'Ativar'}" style="margin-left:4px;">
            <input type="checkbox" class="tpl-toggle" data-id="${template.id}" data-active="${template.is_active}" ${template.is_active ? "checked" : ""} />
            <span class="toggle-slider"></span>
          </label>
          <button class="btn btn-ghost btn-sm tpl-edit" data-id="${template.id}" type="button">Editar</button>
          <button class="btn btn-ghost btn-sm tpl-delete" data-id="${template.id}" type="button" title="Excluir" style="color:var(--red,#e53e3e); min-width:auto; padding:4px 8px; font-size:16px; line-height:1;">✕</button>
        </div>
      </div>
      <div style="font-weight:500;">${escapeHtml(template.name)}</div>
      <div class="item-meta">Quando contém: "${escapeHtml(template.match_value)}" → Responde automaticamente</div>
      <div class="item-meta" style="white-space:pre-wrap; background:#f8fafc; padding:8px 10px; border-radius:6px; margin-top:4px; font-size:13px;">${escapeHtml(template.response_text)}</div>
      <div class="item-meta">Prioridade: ${template.priority}</div>
    </div>
  `;
}

function updateTemplateSelectionUI() {
  const countEl = $("tplSelectedCount");
  if (countEl) countEl.textContent = `${selectedTemplateIds.size} selecionado(s)`;
  const selectAllEl = $("tplSelectAll");
  if (selectAllEl) {
    const allIds = loadedTemplatesCache.map((t) => t.id);
    selectAllEl.checked = allIds.length > 0 && allIds.every((id) => selectedTemplateIds.has(id));
  }
}

function syncTemplateSelectionAgainstLoaded() {
  const validIds = new Set(loadedTemplatesCache.map((t) => t.id));
  selectedTemplateIds.forEach((id) => {
    if (!validIds.has(id)) selectedTemplateIds.delete(id);
  });
}

async function deleteSelectedTemplates() {
  const ids = Array.from(selectedTemplateIds);
  if (ids.length === 0) {
    showToast("Selecione pelo menos um template", "warning");
    return;
  }
  if (!confirm(`Excluir ${ids.length} template(s) selecionado(s)?`)) return;
  const btn = $("btnDeleteSelectedTemplates");
  setLoading(btn, true, "Excluindo...");
  try {
    const result = await fetchJson("/admin/templates/bulk-delete", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ ids }),
    });
    showToast(`${result.deleted_count || 0} template(s) excluído(s)`, "success");
    selectedTemplateIds.clear();
    await loadTemplates();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function loadTemplates() {
  const button = $("btnLoadTemplates");
  if (button) setLoading(button, true, "Carregando...");
  try {
    const channel = $("tplChannel")?.value;
    const query = channel ? `?channel=${channel}` : "";
    const data = await fetchJson(`/admin/templates${query}`, { headers: headers() });
    loadedTemplatesCache = data || [];
    syncTemplateSelectionAgainstLoaded();
    const container = $("templatesList");
    if (data.length === 0) {
      container.innerHTML = renderEmptyState('templates');
      updateTemplateSelectionUI();
    } else {
      container.innerHTML = data.map(templateItem).join("");

      // Attach delete listeners
      container.querySelectorAll(".tpl-delete").forEach((btn) => {
        btn.addEventListener("click", () => deleteTemplate(btn.dataset.id));
      });

      // Attach toggle listeners
      container.querySelectorAll(".tpl-toggle").forEach((input) => {
        input.addEventListener("change", () => {
          const isActive = input.dataset.active === "true";
          toggleTemplate(input.dataset.id, isActive);
        });
      });

      // Attach edit listeners
      container.querySelectorAll(".tpl-edit").forEach((btn) => {
        btn.addEventListener("click", () => {
          const template = data.find((item) => item.id === btn.dataset.id);
          editTemplate(template);
        });
      });

      // Attach select listeners
      container.querySelectorAll(".tpl-select").forEach((input) => {
        input.addEventListener("change", () => {
          const id = input.dataset.id;
          if (input.checked) selectedTemplateIds.add(id);
          else selectedTemplateIds.delete(id);
          updateTemplateSelectionUI();
        });
      });

      updateTemplateSelectionUI();
    }
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    if (button) setLoading(button, false);
  }
}

// ── Chat Preview ──

function updateChatPreview() {
  const matchVal = $("tplMatchValue")?.value?.trim() || "";
  const responseVal = $("tplResponse")?.value?.trim() || "";
  const trigger = $("previewTrigger");
  const response = $("previewResponse");
  if (trigger) {
    trigger.innerHTML = matchVal
      ? escapeHtml(matchVal)
      : '<span class="preview-placeholder">Digite a palavra-chave acima...</span>';
  }
  if (response) {
    response.innerHTML = responseVal
      ? escapeHtml(responseVal).replace(/\n/g, "<br>")
      : '<span class="preview-placeholder">A resposta aparecerá aqui...</span>';
  }
}

// ── Webhooks ──

function buildWebhookPayload() {
  const channel = $("whChannel").value;
  const presetKey = $("whPreset").value;
  const presetText = webhookPresets[presetKey] || "";
  const text = $("whText").value.trim() || presetText || "Olá";

  return {
    channel,
    payload: {
      company_id: (getCurrentUser() || {}).company_id || "test-company",
      contact_id: $("whContact").value.trim() || "5511999999999",
      message_id: `mock.${Date.now()}`,
      text,
      thread_id: `thread-${Date.now()}`,
      metadata: { source: "frontend" },
    },
  };
}

async function sendWebhook() {
  const button = $("btnSendWebhook");
  setLoading(button, true, "Enviando...");
  try {
    const { channel, payload } = buildWebhookPayload();
    webhookRequest.textContent = JSON.stringify(payload, null, 2);
    const data = await fetchJson(`/webhooks/${channel}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    webhookResult.textContent = JSON.stringify(data, null, 2);
    showToast("Webhook enviado", "success");
  } catch (err) {
    showToast(err.message, "error");
    webhookResult.textContent = JSON.stringify({ error: err.message }, null, 2);
  } finally {
    setLoading(button, false);
  }
}

async function copyWebhookPayload() {
  const { payload } = buildWebhookPayload();
  await navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
  showToast("Payload copiado", "info");
}

// ── Conversations ──

function statusBadge(status) {
  const map = {
    open: ["Ativa", "badge-green"],
    handoff: ["Com atendente", "badge-yellow"],
    closed: ["Finalizada", "badge-default"],
  };
  const [label, cls] = map[status] || [status, "badge-default"];
  return `<span class="badge ${cls}">${label}</span>`;
}

function channelBadge(channel) {
  return `<span class="badge badge-blue">${channel || "—"}</span>`;
}

function conversationItem(conversation) {
  const activityAt = conversation.last_message_at || conversation.updated_at;
  const updated = activityAt
    ? new Date(activityAt).toLocaleString("pt-BR")
    : "—";
  return `
    <div class="list-item">
      <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">
        <strong>${escapeHtml(conversation.external_contact_id)}</strong>
        <div style="display:flex; gap:6px;">
          ${channelBadge(conversation.channel)}
          ${statusBadge(conversation.status)}
        </div>
      </div>
      <div class="item-meta">${escapeHtml(conversation.last_message_text || "Sem mensagens")}</div>
      <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-top:4px;">
        <span class="item-meta">${updated}</span>
        <button class="btn btn-ghost btn-sm" data-action="details" data-id="${conversation.id}" type="button">Ver conversa</button>
        <button class="btn btn-ghost btn-sm" data-action="delete" data-id="${conversation.id}" type="button" style="color:var(--red,#e53e3e);">Excluir</button>
      </div>
    </div>
  `;
}

async function loadConversations() {
  const button = $("btnLoadConversations");
  if (button) setLoading(button, true, "Carregando...");
  try {
    const status = $("convStatus")?.value;
    const channel = $("convChannel")?.value;
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (channel) params.set("channel", channel);
    const query = params.toString() ? `?${params.toString()}` : "";
    const data = await fetchJson(`/admin/conversations${query}`, { headers: headers() });
    const orderedData = [...data].sort((a, b) => {
      const left = new Date(a.last_message_at || a.updated_at || 0).getTime();
      const right = new Date(b.last_message_at || b.updated_at || 0).getTime();
      if (right !== left) return right - left;
      return String(b.id || "").localeCompare(String(a.id || ""));
    });
    const container = $("conversationsList");
    if (orderedData.length === 0) {
      container.innerHTML = renderEmptyState('conversations');
      bindEmptyStateCta(container, 'conversations');
    } else {
      container.innerHTML = orderedData.map(conversationItem).join("");
      container.querySelectorAll("button[data-action='details']").forEach((btn) => {
        btn.addEventListener("click", () => openConversation(btn.dataset.id));
      });
      container.querySelectorAll("button[data-action='delete']").forEach((btn) => {
        btn.addEventListener("click", () => deleteConversation(btn.dataset.id));
      });
    }
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    if (button) setLoading(button, false);
  }
}

async function loadConversationMessages(conversationId) {
  return fetchJson(`/admin/conversations/${conversationId}/messages`, { headers: headers() });
}

function renderMessages(messages) {
  const ordered = [...(messages || [])].sort((a, b) => {
    const left = new Date(a.created_at || 0).getTime();
    const right = new Date(b.created_at || 0).getTime();
    if (left !== right) return left - right;
    return String(a.id || "").localeCompare(String(b.id || ""));
  });
  drawerMessages.innerHTML = ordered
    .map(
      (msg) => `
      <div class="thread-item ${msg.direction === "outbound" ? "outbound" : ""}">
        <div class="msg-header">
          <span>${msg.direction === "inbound" ? "Cliente" : msg.direction === "outbound" ? "Bot" : "Sistema"}</span>
          <span>${new Date(msg.created_at).toLocaleString("pt-BR")}</span>
        </div>
        <div>${escapeHtml(msg.text)}</div>
      </div>
    `
    )
    .join("");
}

async function openConversation(conversationId) {
  activeConversationId = conversationId;
  drawer.hidden = false;
  drawerTitle.textContent = "Conversa";
  drawerMeta.textContent = `ID: ${conversationId}`;
  drawerMessages.innerHTML = '<div style="text-align:center; padding:16px; color:var(--muted);">Carregando...</div>';
  try {
    const messages = await loadConversationMessages(conversationId);
    renderMessages(messages);
  } catch (err) {
    drawerMessages.innerHTML = `<div style="color:var(--red);">Erro: ${escapeHtml(err.message)}</div>`;
  }
}

function closeDrawer() {
  drawer.hidden = true;
  activeConversationId = null;
}

async function sendManualMessage() {
  if (!activeConversationId) return;
  const text = manualMessage.value.trim();
  if (!text) {
    showToast("Digite uma mensagem", "error");
    return;
  }
  const button = $("btnSendManual");
  setLoading(button, true, "Enviando...");
  try {
    await fetchJson(`/admin/conversations/${activeConversationId}/messages/manual`, {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ text }),
    });
    manualMessage.value = "";
    showToast("Mensagem enviada", "success");
    const messages = await loadConversationMessages(activeConversationId);
    renderMessages(messages);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

async function setConversationHandoff(action) {
  if (!activeConversationId) return;
  try {
    await fetchJson(`/admin/conversations/${activeConversationId}/${action}`, {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ reason: `manual_${action}` }),
    });
    showToast(action === "handoff" ? "Atendimento assumido" : "Bot retomado", "info");
    await loadConversations();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function deleteConversation(conversationId) {
  if (!confirm("Tem certeza que deseja excluir esta conversa? Esta ação não pode ser desfeita.")) return;
  try {
    await fetchJson(`/admin/conversations/${conversationId}`, {
      method: "DELETE",
      headers: headers(),
    });
    showToast("Conversa excluída", "success");
    if (activeConversationId === conversationId) closeDrawer();
    await loadConversations();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ══════════════════════════════════════════
// ── Automations (Flow Builder) ──
// ══════════════════════════════════════════

const automationPresets = {
  welcome: {
    name: "Boas-vindas",
    description: "Fluxo de boas-vindas com menu inicial",
    trigger_keywords: ["oi", "olá", "bom dia", "boa tarde", "boa noite", "comecar"],
    steps: [
      { type: "send_message", config: { text: "Olá! 👋 Seja bem-vindo(a) à nossa loja! Como posso te ajudar?" } },
      { type: "send_buttons", config: { text: "Escolha uma opção:", buttons: [{ id: "catalog", title: "Ver catálogo" }, { id: "pickup", title: "Retirar pedido" }, { id: "help", title: "Falar com atendente" }] }, on_response: { catalog: 2, pickup: 11, help: 13 } },
      { type: "send_buttons", config: { text: "No catálogo você quer:", buttons: [{ id: "categories", title: "Ver categorias" }, { id: "promotions", title: "Ver promoções" }, { id: "payment", title: "Método de pagamento" }] }, on_response: { categories: 3, promotions: 6, payment: 9 } },
      { type: "send_catalog", config: { view: "categories", interactive: true, variable: "catalog_category", page_size: 8, show_only_active: true }, next_step: 4 },
      { type: "send_catalog", config: { view: "products", interactive: true, category_from: "catalog_category", variable: "catalog_product_id", page_size: 8, show_only_active: true }, next_step: 5 },
      { type: "send_catalog", config: { view: "product_detail", product_from: "catalog_product_id", show_only_active: true }, next_step: 12 },
      { type: "send_catalog", config: { view: "categories", interactive: true, variable: "promo_category", page_size: 8, show_only_active: true, promotions_only: true }, next_step: 7 },
      { type: "send_catalog", config: { view: "products", interactive: true, category_from: "promo_category", variable: "promo_product_id", page_size: 8, show_only_active: true, promotions_only: true }, next_step: 8 },
      { type: "send_catalog", config: { view: "product_detail", product_from: "promo_product_id", show_only_active: true, promotions_only: true }, next_step: 12 },
      { type: "send_message", config: { text: "Formas de pagamento: PIX, cartão de crédito e cartão de débito 💳" }, next_step: 12 },
      { type: "ask_question", config: { text: "Perfeito! Qual o número do pedido para retirada?", variable: "order_number" }, next_step: 12 },
      { type: "send_buttons", config: { text: "Quer continuar?", buttons: [{ id: "menu", title: "Ver catálogo" }, { id: "help", title: "Falar com atendente" }, { id: "end", title: "Encerrar" }] }, on_response: { menu: 2, help: 13, end: 14 } },
      { type: "handoff", config: { text: "Perfeito! Te conecto com um atendente agora 😊" } },
      { type: "send_message", config: { text: "Se precisar de mais alguma coisa, é só chamar! 😊" } },
    ],
  },
  lead_capture: {
    name: "Cadastrar Cliente",
    description: "Coleta nome, email e telefone do cliente",
    trigger_keywords: ["cadastro", "registrar", "quero receber"],
    steps: [
      { type: "send_message", config: { text: "Vou te cadastrar para receber nosso catálogo e ofertas! 📋" } },
      { type: "ask_question", config: { text: "Qual é o seu nome?", variable: "name" } },
      { type: "ask_question", config: { text: "Qual seu telefone com DDD?", variable: "phone" } },
      { type: "ask_question", config: { text: "E o seu email?", variable: "email" } },
      { type: "ask_question", config: { text: "O que você procura hoje?", variable: "interest" } },
      { type: "capture_lead", config: { name_var: "name", phone_var: "phone", email_var: "email", interest_var: "interest" } },
      { type: "send_message", config: { text: "Pronto, {{name}}! Você foi cadastrado(a) com sucesso! 🎉" } },
      { type: "handoff", config: { text: "Se quiser, te conecto com um atendente agora 😊" } },
    ],
  },
  promo: {
    name: "Enviar Promoção",
    description: "Envia cupom de desconto para o cliente",
    trigger_keywords: ["promoção", "desconto", "cupom", "oferta"],
    steps: [
      { type: "send_message", config: { text: "Temos uma oferta especial para você! 🏷️" } },
      { type: "send_coupon", config: { coupon_code: "PROMO10" } },
      { type: "send_message", config: { text: "Use o cupom acima na sua próxima compra!" } },
    ],
  },
  schedule: {
    name: "Agendar Visita",
    description: "Agenda uma visita à loja",
    trigger_keywords: ["agendar", "visita", "marcar", "horário"],
    steps: [
      { type: "send_message", config: { text: "Vamos agendar sua visita! 📅" } },
      { type: "ask_question", config: { text: "Qual é o seu nome?", variable: "name" } },
      { type: "ask_question", config: { text: "Qual a melhor data? (ex: 15/01)", variable: "date" } },
      { type: "ask_question", config: { text: "E o horário preferido? (ex: 14:00)", variable: "time" } },
      { type: "ask_question", config: { text: "Qual o motivo da visita?", variable: "service" } },
      { type: "schedule", config: { name_var: "name", date_var: "date", time_var: "time", service_var: "service" } },
      { type: "send_message", config: { text: "Perfeito, {{name}}! Seu agendamento foi salvo para {{date}} às {{time}} 🙌" } },
      { type: "handoff", config: { text: "Se quiser, posso te conectar com um atendente para confirmar detalhes 😊" } },
    ],
  },
  catalog_flow: {
    name: "Ver Catálogo",
    description: "Mostra o catálogo de produtos",
    trigger_keywords: ["catálogo", "produtos", "cardápio", "menu"],
    steps: [
      { type: "send_buttons", config: { text: "No catálogo você quer:", buttons: [{ id: "categories", title: "Ver categorias" }, { id: "promotions", title: "Ver promoções" }, { id: "payment", title: "Método de pagamento" }] }, on_response: { categories: 1, promotions: 4, payment: 7 } },
      { type: "send_catalog", config: { view: "categories", interactive: true, variable: "catalog_category", page_size: 8, show_only_active: true }, next_step: 2 },
      { type: "send_catalog", config: { view: "products", interactive: true, category_from: "catalog_category", variable: "catalog_product_id", page_size: 8, show_only_active: true }, next_step: 3 },
      { type: "send_catalog", config: { view: "product_detail", product_from: "catalog_product_id", show_only_active: true }, next_step: 8 },
      { type: "send_catalog", config: { view: "categories", interactive: true, variable: "promo_category", page_size: 8, show_only_active: true, promotions_only: true }, next_step: 5 },
      { type: "send_catalog", config: { view: "products", interactive: true, category_from: "promo_category", variable: "promo_product_id", page_size: 8, show_only_active: true, promotions_only: true }, next_step: 6 },
      { type: "send_catalog", config: { view: "product_detail", product_from: "promo_product_id", show_only_active: true, promotions_only: true }, next_step: 8 },
      { type: "send_message", config: { text: "Formas de pagamento: PIX, cartão de crédito e cartão de débito 💳" }, next_step: 8 },
      { type: "send_buttons", config: { text: "Gostou de algo? Posso te ajudar!", buttons: [{ id: "buy", title: "Quero comprar" }, { id: "more", title: "Ver outro" }, { id: "help", title: "Falar com atendente" }] }, on_response: { buy: 10, more: 0, help: 9 } },
      { type: "handoff", config: { text: "Perfeito! Te conecto com um atendente agora 😊" } },
      { type: "send_message", config: { text: "Boa! Me fala o tamanho e cor que você curtiu que eu já separo 😉" } },
    ],
  },
  faq_flow: {
    name: "FAQ Interativo",
    description: "Menu de perguntas frequentes com botões",
    trigger_keywords: ["ajuda", "dúvida", "faq", "help"],
    steps: [
      { type: "send_buttons", config: { text: "Como posso te ajudar? Escolha um assunto:", buttons: [{ id: "sizes", title: "Tamanhos" }, { id: "shipping", title: "Entrega" }, { id: "returns", title: "Trocas" }] }, on_response: { sizes: 1, shipping: 2, returns: 3 } },
      { type: "send_message", config: { text: "Nossos tamanhos: P (36-38), M (40-42), G (44-46), GG (48-50). Precisa de mais ajuda?" }, next_step: 4 },
      { type: "send_message", config: { text: "Enviamos para todo o Brasil! Capitais: 3-7 dias. Interior: 7-15 dias. Frete grátis acima de R$199." }, next_step: 4 },
      { type: "send_message", config: { text: "Trocas em até 30 dias. Produto com etiqueta e sem uso. Envie o número do pedido para iniciar." }, next_step: 4 },
      { type: "send_message", config: { text: "Se precisar de mais alguma coisa, é só chamar! 😊" } },
    ],
  },
};

function getQuickFlowDefinition(kind) {
  if (kind === "lead_capture") {
    return {
      name: "Fluxo Contatos Automático",
      description: "Coleta contato e salva automaticamente na aba Contatos.",
      trigger_keywords: ["contato", "cadastro", "quero receber", "falar com vendedor"],
      status: "active",
      steps: [
        { type: "send_message", config: { text: "Perfeito! Vou salvar seu contato rapidinho 📋" }, next_step: 1 },
        { type: "ask_question", config: { text: "Como você se chama?", variable: "name" }, next_step: 2 },
        { type: "ask_question", config: { text: "Qual seu telefone com DDD?", variable: "phone" }, next_step: 3 },
        { type: "ask_question", config: { text: "Qual seu e-mail? (se não quiser, digite pular)", variable: "email" }, next_step: 4 },
        { type: "ask_question", config: { text: "O que você procura hoje? (camisa, short, etc)", variable: "interest" }, next_step: 5 },
        { type: "capture_lead", config: { name_var: "name", phone_var: "phone", email_var: "email", interest_var: "interest" }, next_step: 6 },
        { type: "send_buttons", config: { text: "Contato salvo ✅ Quer seguir?", buttons: [{ id: "catalog", title: "Ver catálogo" }, { id: "human", title: "Falar com atendente" }, { id: "end", title: "Encerrar" }] }, on_response: { catalog: 7, human: 8, end: 9 } },
        { type: "send_message", config: { text: "Perfeito! Já posso te mostrar o catálogo 😉" }, next_step: 9 },
        { type: "handoff", config: { text: "Claro! Vou te conectar com um atendente agora 😊" } },
        { type: "send_message", config: { text: "Fechado! Se precisar, é só me chamar 😊" } },
      ],
    };
  }
  if (kind === "schedule") {
    return {
      name: "Fluxo Agendamento Automático",
      description: "Coleta dados e cria agendamento automaticamente na aba Agendamentos.",
      trigger_keywords: ["agendar", "marcar", "horário", "agenda"],
      status: "active",
      steps: [
        { type: "send_message", config: { text: "Bora agendar! 📅" }, next_step: 1 },
        { type: "ask_question", config: { text: "Qual seu nome?", variable: "name" }, next_step: 2 },
        { type: "ask_question", config: { text: "Qual dia prefere? (ex: 12/03)", variable: "date" }, next_step: 3 },
        { type: "ask_question", config: { text: "E o horário? (ex: 16h ou 16:00)", variable: "time" }, next_step: 4 },
        { type: "ask_question", config: { text: "Para qual serviço/assunto é o agendamento?", variable: "service" }, next_step: 5 },
        { type: "schedule", config: { name_var: "name", date_var: "date", time_var: "time", service_var: "service" }, next_step: 6 },
        { type: "send_buttons", config: { text: "Agendamento registrado ✅ Quer mais alguma coisa?", buttons: [{ id: "human", title: "Falar com atendente" }, { id: "end", title: "Encerrar" }] }, on_response: { human: 7, end: 8 } },
        { type: "handoff", config: { text: "Perfeito! Vou te conectar com um atendente 😊" } },
        { type: "send_message", config: { text: "Combinado! Te espero por aqui 😉" } },
      ],
    };
  }
  return {
    name: "Fluxo Cupom Automático",
    description: "Envia cupom ativo e registra uso por contato na aba Cupons.",
    trigger_keywords: ["cupom", "desconto", "promoção", "promocao", "oferta"],
    status: "active",
    steps: [
      { type: "send_message", config: { text: "Perfeito! Vou liberar um cupom para você agora 🏷️" }, next_step: 1 },
      { type: "send_coupon", config: {}, next_step: 2 },
      { type: "send_buttons", config: { text: "Quer que eu continue te ajudando?", buttons: [{ id: "catalog", title: "Ver catálogo" }, { id: "human", title: "Falar com atendente" }, { id: "end", title: "Encerrar" }] }, on_response: { catalog: 3, human: 4, end: 5 } },
      { type: "send_message", config: { text: "Boa! Te mostro o catálogo e já te ajudo a escolher 👕" }, next_step: 5 },
      { type: "handoff", config: { text: "Claro! Te conecto com um atendente agora 😊" } },
      { type: "send_message", config: { text: "Fechado! Se quiser outro cupom depois, me chama 😉" } },
    ],
  };
}

function normalizeFlowName(value) {
  return String(value || "").trim().toLowerCase();
}

async function upsertQuickFlow(kind) {
  const payload = getQuickFlowDefinition(kind);
  const list = await fetchJson("/admin/automations?limit=100", { headers: headers() });
  const existing = Array.isArray(list)
    ? list.find((flow) => normalizeFlowName(flow?.name) === normalizeFlowName(payload.name))
    : null;

  if (existing?.id) {
    await fetchJson(`/admin/automations/${existing.id}`, {
      method: "PATCH",
      headers: headers(),
      body: JSON.stringify(payload),
    });
    return { updated: true, name: payload.name };
  }

  await fetchJson("/admin/automations", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(payload),
  });
  return { updated: false, name: payload.name };
}

async function createQuickFlowFromPage(kind) {
  try {
    const result = await upsertQuickFlow(kind);
    const verb = result.updated ? "atualizado" : "criado";
    showToast(`Fluxo ${verb}: ${result.name}`, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
}

let flowSteps = [];
let editingStepIndex = null;
let selectedStepType = null;

function renderFlowSteps() {
  const container = $("flowSteps");
  if (!container) return;
  if (flowSteps.length === 0) {
    container.innerHTML = '<div class="flow-empty">Nenhum passo adicionado. Clique em "Adicionar passo" ou use um modelo pronto.</div>';
    updateFlowPreview();
    return;
  }
  container.innerHTML = flowSteps.map((step, i) => {
    const typeLabels = {
      send_message: "💬 Enviar mensagem",
      send_buttons: "🔘 Enviar botões",
      send_list: "📋 Lista de opções",
      ask_question: "❓ Fazer pergunta",
      send_catalog: "📦 Mostrar catálogo",
      capture_lead: "📋 Salvar contato",
      send_coupon: "🏷️ Enviar cupom",
      schedule: "📅 Agendar",
      condition: "🔀 Condição",
      delay: "⏱️ Aguardar",
      handoff: "🙋 Transferir",
    };
    const label = typeLabels[step.type] || step.type;
    const configPreview = getStepConfigPreview(step);
    const hasBranches = step.on_response && Object.keys(step.on_response).length > 0;
    const branchHtml = hasBranches
      ? `<div class="flow-step-branches">${Object.entries(step.on_response).map(([btnId, target]) => {
          const btn = (step.config?.buttons || []).find(b => b.id === btnId);
          const btnLabel = btn ? btn.title : btnId;
          return `<span class="flow-branch-badge">"${escapeHtml(btnLabel)}" → Passo ${target + 1}</span>`;
        }).join('')}</div>`
      : '';
    return `<div class="flow-step-card" data-index="${i}" data-type="${step.type}">
      <div class="flow-step-header">
        <span class="flow-step-num">${i + 1}</span>
        <span class="flow-step-type">${label}</span>
        <div class="flow-step-actions">
          <button class="btn btn-ghost btn-sm flow-step-edit" data-index="${i}" type="button" title="Editar">✏️</button>
          <button class="btn btn-ghost btn-sm flow-step-up" data-index="${i}" type="button" title="Mover para cima" ${i === 0 ? 'disabled' : ''}>↑</button>
          <button class="btn btn-ghost btn-sm flow-step-down" data-index="${i}" type="button" title="Mover para baixo" ${i === flowSteps.length - 1 ? 'disabled' : ''}>↓</button>
          <button class="btn btn-ghost btn-sm flow-step-remove" data-index="${i}" type="button" title="Remover" style="color:var(--red,#e53e3e);">✕</button>
        </div>
      </div>
      <div class="flow-step-preview">${escapeHtml(configPreview)}</div>
      ${branchHtml}
    </div>`;
  }).join('<div class="flow-connector"><div class="flow-connector-line"></div><div class="flow-connector-arrow">▼</div><div class="flow-connector-line"></div></div>');

  // Bind step actions
  container.querySelectorAll(".flow-step-remove").forEach(btn => {
    btn.addEventListener("click", (e) => { e.stopPropagation(); flowSteps.splice(+btn.dataset.index, 1); renderFlowSteps(); });
  });
  container.querySelectorAll(".flow-step-up").forEach(btn => {
    btn.addEventListener("click", (e) => { e.stopPropagation(); const i = +btn.dataset.index; [flowSteps[i - 1], flowSteps[i]] = [flowSteps[i], flowSteps[i - 1]]; renderFlowSteps(); });
  });
  container.querySelectorAll(".flow-step-down").forEach(btn => {
    btn.addEventListener("click", (e) => { e.stopPropagation(); const i = +btn.dataset.index; [flowSteps[i], flowSteps[i + 1]] = [flowSteps[i + 1], flowSteps[i]]; renderFlowSteps(); });
  });
  container.querySelectorAll(".flow-step-edit").forEach(btn => {
    btn.addEventListener("click", (e) => { e.stopPropagation(); editFlowStep(+btn.dataset.index); });
  });
  container.querySelectorAll(".flow-step-card").forEach(card => {
    card.addEventListener("dblclick", () => editFlowStep(+card.dataset.index));
  });

  updateFlowPreview();
}

function getStepConfigPreview(step) {
  const c = step.config || {};
  switch (step.type) {
    case "send_message": return c.text || "(vazio)";
    case "send_buttons": return (c.text || "") + " [" + (c.buttons || []).map(b => b.title).join(", ") + "]";
    case "send_list": return (c.text || "") + " (lista de opções)";
    case "ask_question": return `Pergunta: ${c.text || ""} → salva em: ${c.variable || "?"}`;
    case "send_catalog": {
      const view = c.view || "categories";
      const viewLabel = {
        legacy: "lista",
        categories: "categorias",
        products: "produtos",
        product_detail: "detalhe",
      }[view] || view;
      const scope = c.category ? ` (${c.category})` : "";
      return `Catálogo [${viewLabel}]${scope}`;
    }
    case "capture_lead": return "Salvar contato do cliente";
    case "send_coupon": return c.coupon_code ? `Cupom: ${c.coupon_code}` : "Cupom ativo mais recente";
    case "delay": return `Aguardar ${c.seconds || 2}s`;
    case "condition": return `Se ${c.variable || "?"} = ${c.equals || "?"}`;
    case "handoff": return c.text || "Transferir para atendente";
    case "http_request": return `🌐 ${c.method || "GET"} ${c.url || "?"} → {{${c.response_variable || "resultado"}}}`;
    default: return JSON.stringify(c);
  }
}

function addFlowStep() {
  editingStepIndex = null;
  selectedStepType = null;
  openStepEditor();
}

function editFlowStep(index) {
  const step = flowSteps[index];
  if (!step) return;
  editingStepIndex = index;
  selectedStepType = step.type;
  openStepEditor(step);
}

// ── Step Editor Modal ──

function openStepEditor(existingStep) {
  const overlay = $("stepEditorOverlay");
  overlay.hidden = false;
  document.body.style.overflow = "hidden";

  if (existingStep) {
    $("stepEditorTitle").textContent = "Editar passo";
    $("stepTypeSelector").hidden = true;
    $("stepConfigForm").hidden = false;
    $("btnBackToTypes").hidden = true;
    renderStepConfigForm(existingStep.type, existingStep.config || {}, existingStep.on_response || {});
  } else {
    $("stepEditorTitle").textContent = "Adicionar passo";
    $("stepTypeSelector").hidden = false;
    $("stepConfigForm").hidden = true;
  }
}

function closeStepEditor() {
  $("stepEditorOverlay").hidden = true;
  document.body.style.overflow = "";
  editingStepIndex = null;
  selectedStepType = null;
}

function selectStepType(type) {
  selectedStepType = type;
  $("stepTypeSelector").hidden = true;
  $("stepConfigForm").hidden = false;
  $("btnBackToTypes").hidden = false;
  renderStepConfigForm(type, {}, {});
}

function renderStepConfigForm(type, config, onResponse) {
  const typeInfo = {
    send_message:  { icon: "💬", label: "Enviar mensagem", color: "#6366f1" },
    send_buttons:  { icon: "🔘", label: "Enviar botões", color: "#10b981" },
    send_list:     { icon: "📋", label: "Lista de opções", color: "#10b981" },
    ask_question:  { icon: "❓", label: "Fazer pergunta", color: "#f59e0b" },
    capture_lead:  { icon: "📋", label: "Salvar contato", color: "#f59e0b" },
    send_catalog:  { icon: "📦", label: "Mostrar catálogo", color: "#6366f1" },
    send_coupon:   { icon: "🏷️", label: "Enviar cupom", color: "#ec4899" },
    condition:     { icon: "🔀", label: "Condição", color: "#8b5cf6" },
    delay:         { icon: "⏱️", label: "Aguardar", color: "#64748b" },
    handoff:       { icon: "🙋", label: "Transferir", color: "#ef4444" },
    schedule:      { icon: "📅", label: "Agendar", color: "#14b8a6" },
    http_request:  { icon: "🌐", label: "Requisição HTTP", color: "#0ea5e9" },
  };

  const info = typeInfo[type] || { icon: "⚙️", label: type, color: "#64748b" };

  $("stepTypeIndicator").innerHTML = `
    <span class="step-type-icon" style="background:${info.color}20;color:${info.color};">${info.icon}</span>
    <span style="color:${info.color};">${info.label}</span>
  `;

  let fieldsHtml = '';
  const c = config;

  switch (type) {
    case 'send_message':
      fieldsHtml = `
        <div class="field">
          <span>Texto da mensagem</span>
          <textarea id="stepText" rows="4" placeholder="Ex: Olá! 👋 Seja bem-vindo(a) à nossa loja!">${escapeHtml(c.text || '')}</textarea>
          <small style="color:var(--muted);">Use {{nome}}, {{email}}, etc. para variáveis coletadas</small>
        </div>`;
      break;

    case 'send_buttons':
      const buttons = c.buttons || [];
      fieldsHtml = `
        <div class="field">
          <span>Texto da mensagem</span>
          <textarea id="stepText" rows="3" placeholder="Ex: Escolha uma opção:">${escapeHtml(c.text || '')}</textarea>
        </div>
        <div class="field">
          <span>Botões (máximo 3 para WhatsApp)</span>
          <div id="buttonsList">${buttons.map((b, i) => `
            <div class="button-editor-item">
              <input type="text" class="step-btn-input" data-index="${i}" value="${escapeHtml(b.title || '')}" placeholder="Texto do botão ${i+1}" maxlength="20" />
              <button type="button" class="btn-remove-button" data-index="${i}" title="Remover">✕</button>
            </div>
          `).join('')}</div>
          <button type="button" class="btn-add-button" id="btnAddButtonInEditor" ${buttons.length >= 3 ? 'disabled' : ''}>+ Adicionar botão</button>
        </div>`;
      break;

    case 'send_list':
      fieldsHtml = `
        <div class="field">
          <span>Texto da mensagem</span>
          <textarea id="stepText" rows="3" placeholder="Ex: Escolha um assunto:">${escapeHtml(c.text || '')}</textarea>
        </div>
        <div class="field">
          <span>Texto do botão da lista</span>
          <input id="stepListButtonText" type="text" value="${escapeHtml(c.button_text || 'Ver opções')}" placeholder="Ver opções" />
        </div>
        <div class="step-config-info">ℹ️ As opções da lista podem ser configuradas no formato JSON avançado ou usando o editor de automação.</div>`;
      break;

    case 'ask_question':
      fieldsHtml = `
        <div class="field">
          <span>Pergunta para o cliente</span>
          <textarea id="stepText" rows="3" placeholder="Ex: Qual é o seu nome?">${escapeHtml(c.text || '')}</textarea>
        </div>
        <div class="field">
          <span>Salvar resposta como</span>
          <select id="stepVariable">
            <option value="name" ${c.variable === 'name' ? 'selected' : ''}>nome (name)</option>
            <option value="email" ${c.variable === 'email' ? 'selected' : ''}>email (email)</option>
            <option value="phone" ${c.variable === 'phone' ? 'selected' : ''}>telefone (phone)</option>
            <option value="cpf" ${c.variable === 'cpf' ? 'selected' : ''}>CPF (cpf)</option>
            <option value="address" ${c.variable === 'address' ? 'selected' : ''}>endereço (address)</option>
            <option value="custom" ${!['name','email','phone','cpf','address',''].includes(c.variable) ? 'selected' : ''}>personalizado...</option>
          </select>
        </div>
        <div class="field" id="customVariableField" ${['name','email','phone','cpf','address',''].includes(c.variable || '') ? 'hidden' : ''}>
          <span>Nome da variável personalizada</span>
          <input id="stepCustomVariable" type="text" value="${escapeHtml(!['name','email','phone','cpf','address'].includes(c.variable) ? (c.variable || '') : '')}" placeholder="ex: tamanho, cor" />
        </div>`;
      break;

    case 'capture_lead':
      fieldsHtml = `
        <div class="step-config-info">
          <strong>📋 Salvar contato do cliente</strong><br><br>
          Este passo salva automaticamente os dados coletados pelas perguntas anteriores:<br><br>
          • <strong>nome</strong> → variável {{name}}<br>
          • <strong>email</strong> → variável {{email}}<br>
          • <strong>telefone</strong> → variável {{phone}}<br><br>
          Certifique-se de ter passos "Fazer pergunta" ANTES deste passo para coletar esses dados.
        </div>`;
      break;

    case 'send_catalog':
      const catalogView = (c.view || 'categories');
      const catalogInteractive = c.interactive !== false;
      const catalogOnlyActive = c.show_only_active !== false;
      const catalogPromotionsOnly = c.promotions_only === true;
      fieldsHtml = `
        <div class="field">
          <span>Modo do catálogo</span>
          <select id="stepCatalogView">
            <option value="categories" ${catalogView === 'categories' ? 'selected' : ''}>Categoria → escolher</option>
            <option value="products" ${catalogView === 'products' ? 'selected' : ''}>Produtos da categoria → escolher</option>
            <option value="product_detail" ${catalogView === 'product_detail' ? 'selected' : ''}>Detalhe do produto (foto + preço)</option>
            <option value="legacy" ${catalogView === 'legacy' ? 'selected' : ''}>Lista simples (legado)</option>
          </select>
        </div>
        <label class="checkbox-field" id="stepCatalogInteractiveField">
          <input id="stepCatalogInteractive" type="checkbox" ${catalogInteractive ? 'checked' : ''} />
          <span>Esperar resposta do cliente neste passo</span>
        </label>
        <div class="field" id="stepCatalogVariableField">
          <span>Salvar seleção em (variável)</span>
          <input id="stepCatalogVariable" type="text" value="${escapeHtml(c.variable || '')}" placeholder="Ex: catalog_category ou catalog_product_id" />
        </div>
        <div class="field" id="stepCatalogCategoryFromField">
          <span>Ler categoria da variável</span>
          <input id="stepCatalogCategoryFrom" type="text" value="${escapeHtml(c.category_from || '')}" placeholder="Ex: catalog_category" />
        </div>
        <div class="field" id="stepCatalogProductFromField">
          <span>Ler produto da variável</span>
          <input id="stepCatalogProductFrom" type="text" value="${escapeHtml(c.product_from || '')}" placeholder="Ex: catalog_product_id" />
        </div>
        <div class="field" id="stepCatalogCategoryField">
          <span>Categoria fixa (opcional)</span>
          <input id="stepCategory" type="text" value="${escapeHtml(c.category || '')}" placeholder="Ex: Camisas, Shorts" />
        </div>
        <div class="field" id="stepCatalogPageSizeField">
          <span>Itens por página</span>
          <input id="stepCatalogPageSize" type="number" min="3" max="30" value="${escapeHtml(String(c.page_size || 8))}" />
        </div>
        <label class="checkbox-field">
          <input id="stepCatalogOnlyActive" type="checkbox" ${catalogOnlyActive ? 'checked' : ''} />
          <span>Mostrar apenas produtos ativos</span>
        </label>
        <label class="checkbox-field">
          <input id="stepCatalogPromotionsOnly" type="checkbox" ${catalogPromotionsOnly ? 'checked' : ''} />
          <span>Mostrar apenas promoções (Sale + OFF)</span>
        </label>
        <div class="step-config-info">ℹ️ Os produtos são gerenciados na página <strong>Catálogo</strong> do menu lateral.</div>`;
      break;

    case 'send_coupon':
      fieldsHtml = `
        <div class="field">
          <span>Código do cupom (opcional)</span>
          <input id="stepCouponCode" type="text" value="${escapeHtml(c.coupon_code || '')}" placeholder="Vazio = cupom ativo mais recente" style="text-transform:uppercase;" />
        </div>
        <div class="step-config-info">ℹ️ Os cupons são gerenciados na página <strong>Cupons</strong> do menu lateral. Se deixar vazio, o bot envia o cupom ativo mais recente.</div>`;
      break;

    case 'delay':
      fieldsHtml = `
        <div class="field">
          <span>Segundos de espera: <strong id="delayValue">${c.seconds || 2}</strong>s</span>
          <input id="stepDelay" type="range" min="1" max="60" value="${c.seconds || 2}" style="width:100%;" oninput="document.getElementById('delayValue').textContent=this.value" />
          <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--muted);"><span>1s</span><span>30s</span><span>60s</span></div>
        </div>`;
      break;

    case 'condition':
      const stepsOptions = flowSteps.map((s, si) => {
        const preview = getStepConfigPreview(s).substring(0, 25);
        return `<option value="${si}">Passo ${si + 1}: ${escapeHtml(preview)}</option>`;
      }).join('');
      fieldsHtml = `
        <div class="field">
          <span>Qual variável verificar?</span>
          <input id="stepCondVar" type="text" value="${escapeHtml(c.variable || '')}" placeholder="Ex: nome, email" />
        </div>
        <div class="field">
          <span>Se o valor for igual a:</span>
          <input id="stepCondEquals" type="text" value="${escapeHtml(c.equals || '')}" placeholder="Ex: sim, não" />
        </div>
        <div class="field-row">
          <div class="field">
            <span>Se verdadeiro, ir para:</span>
            <select id="stepCondThen">
              <option value="">Próximo passo</option>
              ${stepsOptions}
            </select>
          </div>
          <div class="field">
            <span>Se falso, ir para:</span>
            <select id="stepCondElse">
              <option value="">Próximo passo</option>
              ${stepsOptions}
            </select>
          </div>
        </div>`;
      // Set selected values
      setTimeout(() => {
        if (c.then_step !== undefined && $("stepCondThen")) $("stepCondThen").value = c.then_step;
        if (c.else_step !== undefined && $("stepCondElse")) $("stepCondElse").value = c.else_step;
      }, 0);
      break;

    case 'handoff':
      fieldsHtml = `
        <div class="field">
          <span>Mensagem de despedida (antes de transferir)</span>
          <textarea id="stepText" rows="3" placeholder="Ex: Transferindo para um atendente... 🙋">${escapeHtml(c.text || '')}</textarea>
        </div>`;
      break;

    case 'schedule':
      fieldsHtml = `
        <div class="step-config-info">
          <strong>📅 Criar agendamento</strong><br><br>
          Este passo cria um agendamento usando os dados coletados:<br><br>
          • <strong>nome</strong> → variável {{name}}<br>
          • <strong>data</strong> → variável {{date}}<br>
          • <strong>horário</strong> → variável {{time}}<br><br>
          Certifique-se de ter perguntas ANTES para coletar esses dados.
        </div>`;
      break;

    case 'http_request':
      fieldsHtml = `
        <div class="field">
          <span>URL da API</span>
          <input id="stepHttpUrl" type="text" value="${escapeHtml(c.url || '')}" placeholder="Ex: https://viacep.com.br/ws/{{cep}}/json/" />
          <small style="color:var(--muted);">Use <strong>{{variavel}}</strong> para inserir respostas coletadas anteriormente na URL</small>
        </div>
        <div class="field">
          <span>Método</span>
          <select id="stepHttpMethod">
            <option value="GET" ${(c.method || 'GET') === 'GET' ? 'selected' : ''}>GET</option>
            <option value="POST" ${c.method === 'POST' ? 'selected' : ''}>POST</option>
            <option value="PUT" ${c.method === 'PUT' ? 'selected' : ''}>PUT</option>
          </select>
        </div>
        <div class="field">
          <span>Caminho do resultado no JSON</span>
          <input id="stepHttpPath" type="text" value="${escapeHtml(c.response_path || '')}" placeholder="Ex: localidade  ou  USDBRL.bid  ou  data.0.status" />
          <small style="color:var(--muted);">Use ponto para acessar campos aninhados. Deixe vazio para guardar a resposta completa.</small>
        </div>
        <div class="field">
          <span>Salvar resultado na variável</span>
          <input id="stepHttpVar" type="text" value="${escapeHtml(c.response_variable || '')}" placeholder="Ex: cidade, dolar, empresa" />
          <small style="color:var(--muted);">Use <strong>{{cidade}}</strong> nas mensagens seguintes para exibir o valor.</small>
        </div>
        <div class="field" id="httpBodyField" ${(c.method || 'GET') === 'GET' ? 'style="display:none"' : ''}>
          <span>Body (JSON, opcional para POST/PUT)</span>
          <textarea id="stepHttpBody" rows="3" placeholder='Ex: {"nome": "{{name}}", "email": "{{email}}"}'>${escapeHtml(c.body || '')}</textarea>
        </div>
        <div class="step-config-info" style="margin-top:8px;">
          💡 <strong>Exemplos:</strong> ViaCEP (CEP→endereço), BrasilAPI (CNPJ→empresa), AwesomeAPI (câmbio), Linketrack (rastreio Correios)
        </div>`;
      break;
  }

  $("stepConfigFields").innerHTML = fieldsHtml;

  // Setup branching for send_buttons
  const branchingEditor = $("branchingEditor");
  if (type === 'send_buttons') {
    setupBranchingEditor(config.buttons || [], onResponse);
  } else {
    branchingEditor.hidden = true;
  }

  // Bind dynamic elements
  bindStepConfigEvents(type, config);
}

function bindStepConfigEvents(type, config) {
  // ask_question: custom variable toggle
  if (type === 'ask_question') {
    const select = $("stepVariable");
    if (select) {
      select.addEventListener("change", () => {
        const field = $("customVariableField");
        if (field) field.hidden = select.value !== "custom";
      });
    }
  }

  // send_buttons: button list management
  if (type === 'send_buttons') {
    bindButtonEditorEvents();
  }

  // send_catalog: mode-based fields
  if (type === 'send_catalog') {
    const viewSelect = $("stepCatalogView");
    const syncVisibility = () => {
      const view = viewSelect?.value || 'legacy';
      const isLegacy = view === 'legacy';
      const isCategories = view === 'categories';
      const isProducts = view === 'products';
      const isDetail = view === 'product_detail';

      if ($("stepCatalogInteractiveField")) $("stepCatalogInteractiveField").hidden = isLegacy || isDetail;
      if ($("stepCatalogVariableField")) $("stepCatalogVariableField").hidden = isLegacy || isDetail;
      if ($("stepCatalogCategoryFromField")) $("stepCatalogCategoryFromField").hidden = !isProducts;
      if ($("stepCatalogProductFromField")) $("stepCatalogProductFromField").hidden = !isDetail;
      if ($("stepCatalogCategoryField")) $("stepCatalogCategoryField").hidden = isCategories || isDetail;
      if ($("stepCatalogPageSizeField")) $("stepCatalogPageSizeField").hidden = isLegacy || isDetail;
    };

    if (viewSelect) viewSelect.addEventListener("change", syncVisibility);
    syncVisibility();
  }

  // http_request: toggle body field visibility based on method
  if (type === 'http_request') {
    const methodSelect = $("stepHttpMethod");
    if (methodSelect) {
      methodSelect.addEventListener("change", () => {
        const bodyField = $("httpBodyField");
        if (bodyField) bodyField.style.display = methodSelect.value === 'GET' ? 'none' : '';
      });
    }
  }
}

function bindButtonEditorEvents() {
  const list = $("buttonsList");
  const addBtn = $("btnAddButtonInEditor");
  if (!list) return;

  // Remove button handlers
  list.querySelectorAll(".btn-remove-button").forEach(btn => {
    btn.addEventListener("click", () => {
      btn.closest(".button-editor-item").remove();
      updateButtonEditorState();
      updateBranchingFromButtons();
    });
  });

  // Add button handler
  if (addBtn) {
    addBtn.onclick = () => {
      const count = list.querySelectorAll(".button-editor-item").length;
      if (count >= 3) return;
      const idx = count;
      const div = document.createElement("div");
      div.className = "button-editor-item";
      div.innerHTML = `
        <input type="text" class="step-btn-input" data-index="${idx}" value="" placeholder="Texto do botão ${idx+1}" maxlength="20" />
        <button type="button" class="btn-remove-button" data-index="${idx}" title="Remover">✕</button>
      `;
      list.appendChild(div);
      div.querySelector(".btn-remove-button").addEventListener("click", () => {
        div.remove();
        updateButtonEditorState();
        updateBranchingFromButtons();
      });
      div.querySelector("input").focus();
      updateButtonEditorState();
    };
  }
}

function updateButtonEditorState() {
  const list = $("buttonsList");
  const addBtn = $("btnAddButtonInEditor");
  if (!list || !addBtn) return;
  const count = list.querySelectorAll(".button-editor-item").length;
  addBtn.disabled = count >= 3;
}

function setupBranchingEditor(buttons, onResponse) {
  const editor = $("branchingEditor");
  const branchList = $("branchingList");
  if (!editor || !branchList) return;

  if (buttons.length === 0) {
    editor.hidden = true;
    return;
  }

  editor.hidden = false;
  const stepsOptions = flowSteps.map((s, si) => {
    const preview = getStepConfigPreview(s).substring(0, 25);
    return `<option value="${si}">Passo ${si + 1}: ${escapeHtml(preview)}</option>`;
  }).join('');

  branchList.innerHTML = buttons.map((btn, i) => {
    const currentTarget = onResponse && onResponse[btn.id] !== undefined ? onResponse[btn.id] : '';
    return `<div class="branch-row">
      <span class="branch-btn-label">"${escapeHtml(btn.title || `Botão ${i+1}`)}"</span>
      <span class="branch-arrow">→</span>
      <select class="branch-target" data-btn-id="${btn.id}">
        <option value="">Próximo passo</option>
        ${stepsOptions}
      </select>
    </div>`;
  }).join('');

  // Set selected values after render
  setTimeout(() => {
    branchList.querySelectorAll(".branch-target").forEach(select => {
      const btnId = select.dataset.btnId;
      if (onResponse && onResponse[btnId] !== undefined) {
        select.value = onResponse[btnId];
      }
    });
  }, 0);
}

function updateBranchingFromButtons() {
  const list = $("buttonsList");
  if (!list) return;
  const buttons = [];
  list.querySelectorAll(".step-btn-input").forEach((input, i) => {
    buttons.push({ id: `btn_${i + 1}`, title: input.value.trim() });
  });
  setupBranchingEditor(buttons.filter(b => b.title), {});
}

function collectStepConfig(type) {
  const config = {};

  switch (type) {
    case 'send_message':
    case 'handoff':
      config.text = ($("stepText")?.value || '').trim();
      break;

    case 'send_buttons': {
      config.text = ($("stepText")?.value || '').trim();
      const buttons = [];
      const list = $("buttonsList");
      if (list) {
        list.querySelectorAll(".step-btn-input").forEach((input, i) => {
          const title = input.value.trim();
          if (title) buttons.push({ id: `btn_${i + 1}`, title });
        });
      }
      config.buttons = buttons;
      break;
    }

    case 'send_list':
      config.text = ($("stepText")?.value || '').trim();
      config.button_text = ($("stepListButtonText")?.value || 'Ver opções').trim();
      break;

    case 'ask_question': {
      config.text = ($("stepText")?.value || '').trim();
      const varSelect = $("stepVariable")?.value;
      if (varSelect === 'custom') {
        config.variable = ($("stepCustomVariable")?.value || '').trim();
      } else {
        config.variable = varSelect || '';
      }
      break;
    }

    case 'capture_lead':
      config.name_var = "name";
      config.email_var = "email";
      break;

    case 'send_catalog':
      {
        const view = ($("stepCatalogView")?.value || 'categories').trim();
        config.view = view;
        config.show_only_active = $("stepCatalogOnlyActive")?.checked !== false;
        config.promotions_only = $("stepCatalogPromotionsOnly")?.checked === true;
        if (view !== 'legacy' && view !== 'product_detail') {
          config.interactive = $("stepCatalogInteractive")?.checked !== false;
          const variable = ($("stepCatalogVariable")?.value || '').trim();
          if (variable) {
            config.variable = variable;
          } else {
            config.variable = view === 'categories' ? 'catalog_category' : 'catalog_product_id';
          }
          const pageSize = parseInt($("stepCatalogPageSize")?.value || '8', 10);
          if (!Number.isNaN(pageSize)) config.page_size = pageSize;
        }
        const category = ($("stepCategory")?.value || '').trim();
        if (category) config.category = category;

        const categoryFrom = ($("stepCatalogCategoryFrom")?.value || '').trim();
        if (categoryFrom) {
          config.category_from = categoryFrom;
        } else if (view === 'products') {
          config.category_from = 'catalog_category';
        }

        const productFrom = ($("stepCatalogProductFrom")?.value || '').trim();
        if (productFrom) {
          config.product_from = productFrom;
        } else if (view === 'product_detail') {
          config.product_from = 'catalog_product_id';
        }
      }
      break;

    case 'send_coupon':
      {
        const code = ($("stepCouponCode")?.value || '').trim().toUpperCase();
        if (code) config.coupon_code = code;
      }
      break;

    case 'delay':
      config.seconds = parseInt($("stepDelay")?.value || '2', 10);
      break;

    case 'condition':
      config.variable = ($("stepCondVar")?.value || '').trim();
      config.equals = ($("stepCondEquals")?.value || '').trim();
      const thenVal = $("stepCondThen")?.value;
      const elseVal = $("stepCondElse")?.value;
      if (thenVal !== '') config.then_step = parseInt(thenVal, 10);
      if (elseVal !== '') config.else_step = parseInt(elseVal, 10);
      break;

    case 'schedule':
      break;

    case 'http_request':
      config.url = ($("stepHttpUrl")?.value || '').trim();
      config.method = ($("stepHttpMethod")?.value || 'GET');
      config.response_path = ($("stepHttpPath")?.value || '').trim();
      config.response_variable = ($("stepHttpVar")?.value || '').trim();
      const httpBody = ($("stepHttpBody")?.value || '').trim();
      if (httpBody) config.body = httpBody;
      break;
  }

  return config;
}

function collectBranchingConfig(type) {
  if (type !== 'send_buttons') return null;
  const onResponse = {};
  const list = $("branchingList");
  if (!list) return null;
  list.querySelectorAll(".branch-target").forEach(select => {
    if (select.value !== '') {
      onResponse[select.dataset.btnId] = parseInt(select.value, 10);
    }
  });
  return Object.keys(onResponse).length > 0 ? onResponse : null;
}

function saveStepFromEditor() {
  const type = selectedStepType;
  if (!type) return;

  const config = collectStepConfig(type);

  // Basic validation
  if ((type === 'send_message' || type === 'handoff') && !config.text) {
    showToast("Digite o texto da mensagem", "error");
    return;
  }
  if (type === 'send_buttons' && (!config.buttons || config.buttons.length === 0)) {
    showToast("Adicione pelo menos um botão", "error");
    return;
  }
  if (type === 'ask_question' && (!config.text || !config.variable)) {
    showToast("Preencha a pergunta e a variável", "error");
    return;
  }
  const step = { type, config };

  const onResponse = collectBranchingConfig(type);
  if (onResponse) {
    step.on_response = onResponse;
  }

  if (editingStepIndex !== null) {
    flowSteps[editingStepIndex] = step;
  } else {
    flowSteps.push(step);
  }

  renderFlowSteps();
  closeStepEditor();
  showToast(editingStepIndex !== null ? "Passo atualizado" : "Passo adicionado", "info");
}

// ── Flow Preview ──

function updateFlowPreview() {
  const container = $("flowPreviewBody");
  if (!container) return;

  if (flowSteps.length === 0) {
    container.innerHTML = '<span class="preview-placeholder">Adicione passos para ver o preview...</span>';
    return;
  }

  let html = '';

  flowSteps.forEach((step) => {
    const c = step.config || {};

    switch (step.type) {
      case 'send_message':
        html += `<div class="flow-preview-bubble flow-preview-bot">${formatPreviewText(c.text || '(vazio)')}</div>`;
        break;

      case 'send_buttons':
        html += `<div class="flow-preview-bubble flow-preview-bot">${formatPreviewText(c.text || '')}</div>`;
        if (c.buttons && c.buttons.length) {
          html += '<div class="flow-preview-buttons">';
          c.buttons.forEach(btn => {
            html += `<div class="flow-preview-btn">${escapeHtml(btn.title)}</div>`;
          });
          html += '</div>';
        }
        break;

      case 'send_list':
        html += `<div class="flow-preview-bubble flow-preview-bot">${formatPreviewText(c.text || '')}</div>`;
        html += `<div class="flow-preview-buttons"><div class="flow-preview-btn">📋 ${escapeHtml(c.button_text || 'Ver opções')}</div></div>`;
        break;

      case 'ask_question':
        html += `<div class="flow-preview-bubble flow-preview-bot">${formatPreviewText(c.text || '')}</div>`;
        html += `<div class="flow-preview-bubble flow-preview-user"><span class="flow-preview-var">{{${escapeHtml(c.variable || '?')}}}</span></div>`;
        break;

      case 'send_catalog':
        html += `<div class="flow-preview-bubble flow-preview-bot">📦 [Catálogo${c.view ? `: ${escapeHtml(c.view)}` : ''}${c.category ? ` — ${escapeHtml(c.category)}` : ''}]</div>`;
        break;

      case 'capture_lead':
        html += '<div class="flow-preview-system">📋 Dados do cliente salvos</div>';
        break;

      case 'send_coupon':
        html += `<div class="flow-preview-bubble flow-preview-bot">🏷️ ${c.coupon_code ? `Seu cupom: <strong>${escapeHtml(c.coupon_code)}</strong>` : "Enviando cupom ativo mais recente"}</div>`;
        break;

      case 'delay':
        html += `<div class="flow-preview-system">⏱️ Aguardando ${c.seconds || 2}s</div>`;
        break;

      case 'condition':
        html += `<div class="flow-preview-system">🔀 Se {{${escapeHtml(c.variable || '?')}}} = "${escapeHtml(c.equals || '?')}"</div>`;
        break;

      case 'handoff':
        if (c.text) html += `<div class="flow-preview-bubble flow-preview-bot">${formatPreviewText(c.text)}</div>`;
        html += '<div class="flow-preview-system">🙋 Transferido para atendente</div>';
        break;

      case 'schedule':
        html += '<div class="flow-preview-system">📅 Agendamento criado</div>';
        break;
    }
  });

  container.innerHTML = html;
  container.scrollTop = container.scrollHeight;
}

function formatPreviewText(text) {
  let safe = escapeHtml(text);
  safe = safe.replace(/\{\{(\w+)\}\}/g, '<span class="flow-preview-var">{{$1}}</span>');
  safe = safe.replace(/\n/g, '<br>');
  return safe;
}

function loadPresetAutomation(presetId) {
  const preset = automationPresets[presetId];
  if (!preset) return;
  $("flowName").value = preset.name;
  $("flowDescription").value = preset.description;
  $("flowKeywords").value = preset.trigger_keywords.join(", ");
  flowSteps = JSON.parse(JSON.stringify(preset.steps));
  $("editingFlowId").value = "";
  $("automationFormTitle").textContent = "Criar nova automação";
  renderFlowSteps();
  showToast(`Modelo "${preset.name}" carregado`, "info");
}

async function saveAutomation() {
  const name = $("flowName").value.trim();
  if (!name) { showToast("Informe o nome da automação", "error"); return; }
  if (flowSteps.length === 0) { showToast("Adicione pelo menos um passo à automação", "error"); return; }

  const keywords = $("flowKeywords").value.split(",").map(k => k.trim()).filter(Boolean);
  const payload = {
    name,
    description: $("flowDescription").value.trim(),
    trigger_keywords: keywords,
    steps: flowSteps,
    status: "active",
  };

  const editId = $("editingFlowId").value;
  const button = $("btnSaveFlow");
  setLoading(button, true, "Salvando...");
  try {
    if (editId) {
      await fetchJson(`/admin/automations/${editId}`, { method: "PATCH", headers: headers(), body: JSON.stringify(payload) });
    } else {
      await fetchJson("/admin/automations", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
    }
    showToast("Automação salva!", "success");
    clearAutomationForm();
    await loadAutomations();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

function clearAutomationForm() {
  $("flowName").value = "";
  $("flowDescription").value = "";
  $("flowKeywords").value = "";
  $("editingFlowId").value = "";
  $("automationFormTitle").textContent = "Criar nova automação";
  flowSteps = [];
  renderFlowSteps();
}

async function loadAutomations() {
  try {
    const data = await fetchJson("/admin/automations", { headers: headers() });
    const container = $("automationsList");
    if (!data.length) {
      container.innerHTML = renderEmptyState('automations');
      bindEmptyStateCta(container, 'automations');
      return;
    }
    container.innerHTML = data.map(flow => {
      const statusBdg = flow.status === "active"
        ? '<span class="badge badge-green">Ativo</span>'
        : '<span class="badge badge-default">Rascunho</span>';
      const keywords = (flow.trigger_keywords || []).join(", ");
      const stepsCount = (flow.steps || []).length;
      return `<div class="list-item">
        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <strong>${escapeHtml(flow.name)}</strong>
          <div style="display:flex; gap:6px; align-items:center;">
            ${statusBdg}
            <button class="btn btn-ghost btn-sm flow-edit-btn" data-id="${flow.id}" type="button">Editar</button>
            <button class="btn btn-ghost btn-sm flow-delete-btn" data-id="${flow.id}" type="button" style="color:var(--red,#e53e3e);">Excluir</button>
          </div>
        </div>
        <div class="item-meta">${escapeHtml(flow.description || "")}</div>
        <div class="item-meta">Ativa quando escrever: ${escapeHtml(keywords || "nenhuma palavra definida")} · ${stepsCount} passo(s)</div>
      </div>`;
    }).join("");

    container.querySelectorAll(".flow-edit-btn").forEach(btn => {
      btn.addEventListener("click", () => editAutomation(btn.dataset.id, data));
    });
    container.querySelectorAll(".flow-delete-btn").forEach(btn => {
      btn.addEventListener("click", () => deleteAutomation(btn.dataset.id));
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function editAutomation(id, flows) {
  const flow = flows.find(f => f.id === id);
  if (!flow) return;
  $("flowName").value = flow.name || "";
  $("flowDescription").value = flow.description || "";
  $("flowKeywords").value = (flow.trigger_keywords || []).join(", ");
  $("editingFlowId").value = id;
  $("automationFormTitle").textContent = "Editar automação";
  flowSteps = JSON.parse(JSON.stringify(flow.steps || []));
  renderFlowSteps();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function deleteAutomation(id) {
  if (!confirm("Excluir esta automação?")) return;
  try {
    await fetchJson(`/admin/automations/${id}`, { method: "DELETE", headers: headers() });
    showToast("Automação excluída", "info");
    await loadAutomations();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function migrateLegacyCatalogFlows() {
  if (!confirm("Migrar automaticamente passos antigos de catálogo para o modo guiado (categoria → produto → detalhe)?")) return;
  const button = $("btnMigrateCatalogLegacy");
  if (button) setLoading(button, true, "Migrando...");
  try {
    const result = await fetchJson("/admin/automations/migrations/catalog-guided", {
      method: "POST",
      headers: headers(),
    });
    showToast(
      `Migração concluída: ${result.migrated || 0} fluxo(s) atualizado(s), ${result.unchanged || 0} sem alteração.`,
      "success",
    );
    await loadAutomations();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    if (button) setLoading(button, false);
  }
}

// ══════════════════════════════════════════
// ── Catalog ──
// ══════════════════════════════════════════

let catalogFilterMode = "all";
let selectedCatalogIds = new Set();
let loadedCatalogCache = [];
let catalogPromoCache = [];

function updateCatalogFilterButtons() {
  const allBtn = $("btnCatalogFilterAll");
  const promoBtn = $("btnCatalogFilterPromo");
  if (allBtn) allBtn.className = catalogFilterMode === "all" ? "btn btn-primary btn-sm" : "btn btn-ghost btn-sm";
  if (promoBtn) promoBtn.className = catalogFilterMode === "promo" ? "btn btn-primary btn-sm" : "btn btn-ghost btn-sm";
}

function updateCatalogSelectionUI() {
  const countEl = $("catSelectedCount");
  if (countEl) countEl.textContent = `${selectedCatalogIds.size} selecionado(s)`;
  const selectAllEl = $("catSelectAll");
  const currentData = catalogFilterMode === "promo" ? catalogPromoCache : loadedCatalogCache;
  if (selectAllEl) {
    const allIds = currentData.map((i) => i.id);
    selectAllEl.checked = allIds.length > 0 && allIds.every((id) => selectedCatalogIds.has(id));
  }
}

function syncCatalogSelectionAgainstLoaded() {
  const validIds = new Set(
    [...loadedCatalogCache, ...catalogPromoCache].map((item) => item.id),
  );
  selectedCatalogIds.forEach((id) => {
    if (!validIds.has(id)) selectedCatalogIds.delete(id);
  });
}

function renderCatalogList(data) {
  const container = $("catalogList");
  if (!data.length) {
    container.innerHTML = renderEmptyState("catalog");
    bindEmptyStateCta(container, "catalog");
    updateCatalogSelectionUI();
    return;
  }

  container.innerHTML = data.map(item => {
    const statusBdg = item.is_active ? '<span class="badge badge-green">Ativo</span>' : '<span class="badge badge-default">Inativo</span>';
    return `<div class="list-item">
      <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
        <div style="display:flex; align-items:center; gap:8px;">
          <input type="checkbox" class="cat-select" data-id="${item.id}" ${selectedCatalogIds.has(item.id) ? "checked" : ""} />
          <strong>${escapeHtml(item.name)}</strong>
        </div>
        <div style="display:flex; gap:6px; align-items:center;">
          ${item.category ? `<span class="badge badge-blue">${escapeHtml(item.category)}</span>` : ""}
          ${statusBdg}
          ${item.price ? `<span style="font-weight:600;">R$ ${escapeHtml(item.price)}</span>` : ""}
          <button class="btn btn-ghost btn-sm cat-edit-btn" data-id="${item.id}" type="button">Editar</button>
          <button class="btn btn-ghost btn-sm cat-delete-btn" data-id="${item.id}" type="button" style="color:var(--red,#e53e3e);">✕</button>
        </div>
      </div>
      ${item.description ? `<div class="item-meta">${escapeHtml(item.description)}</div>` : ""}
    </div>`;
  }).join("");

  container.querySelectorAll(".cat-edit-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const item = [...loadedCatalogCache, ...catalogPromoCache].find(i => i.id === btn.dataset.id);
      if (!item) return;
      $("catName").value = item.name || "";
      $("catCategory").value = item.category || "";
      $("catPrice").value = item.price || "";
      $("catImage").value = item.image_url || "";
      $("catDescription").value = item.description || "";
      $("catActive").checked = item.is_active !== false;
      $("editingCatalogId").value = item.id;
      $("catalogFormTitle").textContent = "Editar item";
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  container.querySelectorAll(".cat-delete-btn").forEach(btn => {
    btn.addEventListener("click", async () => {
      if (!confirm("Excluir este item?")) return;
      try {
        await fetchJson(`/admin/catalog/${btn.dataset.id}`, { method: "DELETE", headers: headers() });
        showToast("Item excluído", "info");
        selectedCatalogIds.delete(btn.dataset.id);
        await loadCatalog();
      } catch (err) { showToast(err.message, "error"); }
    });
  });

  container.querySelectorAll(".cat-select").forEach((input) => {
    input.addEventListener("change", () => {
      const id = input.dataset.id;
      if (input.checked) selectedCatalogIds.add(id);
      else selectedCatalogIds.delete(id);
      updateCatalogSelectionUI();
    });
  });

  updateCatalogSelectionUI();
}

async function saveCatalogItem() {
  const name = $("catName").value.trim();
  if (!name) { showToast("Nome é obrigatório", "error"); return; }

  const payload = {
    name,
    category: $("catCategory").value.trim() || null,
    price: $("catPrice").value.trim() || null,
    image_url: $("catImage").value.trim() || null,
    description: $("catDescription").value.trim() || null,
    is_active: $("catActive").checked,
  };

  const editId = $("editingCatalogId").value;
  const button = $("btnSaveCatalog");
  setLoading(button, true, "Salvando...");
  try {
    if (editId) {
      await fetchJson(`/admin/catalog/${editId}`, { method: "PATCH", headers: headers(), body: JSON.stringify(payload) });
    } else {
      await fetchJson("/admin/catalog", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
    }
    showToast("Item salvo!", "success");
    clearCatalogForm();
    await loadCatalog();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

function clearCatalogForm() {
  $("catName").value = "";
  $("catCategory").value = "";
  $("catPrice").value = "";
  $("catImage").value = "";
  $("catDescription").value = "";
  $("catActive").checked = true;
  $("editingCatalogId").value = "";
  $("catalogFormTitle").textContent = "Adicionar item ao catálogo";
}

async function loadCatalog() {
  try {
    const [allData, promoData] = await Promise.all([
      fetchJson("/admin/catalog", { headers: headers() }),
      fetchJson("/admin/catalog?promotions_only=true", { headers: headers() }),
    ]);
    loadedCatalogCache = allData || [];
    catalogPromoCache = promoData || [];
    syncCatalogSelectionAgainstLoaded();
    updateCatalogFilterButtons();

    const counters = $("catalogCounters");
    if (counters) {
      counters.textContent = `Total catálogo: ${loadedCatalogCache.length} | Total promoções detectadas: ${catalogPromoCache.length}`;
    }

    const source = catalogFilterMode === "promo" ? catalogPromoCache : loadedCatalogCache;
    renderCatalogList(source);
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function syncCatalogH7() {
  const button = $("btnSyncH7Catalog");
  const meta = $("catalogSyncMeta");
  if (meta) meta.textContent = "";
  setLoading(button, true, "Sincronizando...");
  try {
    const result = await fetchJson("/admin/catalog/sync/h7", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ upsert: true, only_active: true }),
    });
    const warnings = result.warnings || [];
    if (meta) {
      const warningText = warnings.length
        ? `<br><span style="color:var(--warning);">Avisos: ${escapeHtml(warnings.slice(0, 3).join(" | "))}${warnings.length > 3 ? "..." : ""}</span>`
        : "";
      meta.innerHTML = `Sync H7 concluído: escaneados ${result.scanned} | criados ${result.created} | atualizados ${result.updated} | ignorados ${result.skipped} | categorias ${result.categories_count} | produtos válidos ${result.products_count} | promoções ${result.promo_detected_count || 0} (${escapeHtml(result.promo_rule_used || "sale_or_off")})${warningText}`;
    }
    showToast(
      `Catálogo H7 atualizado. C:${result.created} U:${result.updated} (ignorados: ${result.skipped})`,
      "success",
    );
    await loadCatalog();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

async function deleteSelectedCatalogItems() {
  const ids = Array.from(selectedCatalogIds);
  if (ids.length === 0) {
    showToast("Selecione pelo menos um item do catálogo", "warning");
    return;
  }
  if (!confirm(`Excluir ${ids.length} item(ns) selecionado(s)?`)) return;
  const btn = $("btnDeleteSelectedCatalog");
  setLoading(btn, true, "Excluindo...");
  try {
    const result = await fetchJson("/admin/catalog/bulk-delete", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ ids }),
    });
    showToast(`${result.deleted_count || 0} item(ns) excluído(s).`, "success");
    selectedCatalogIds.clear();
    await loadCatalog();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function purgeCatalogAll() {
  const typed = prompt("Para confirmar a exclusão total, digite EXCLUIR CATALOGO");
  if (typed === null) return;
  if (typed.trim().toUpperCase() !== "EXCLUIR CATALOGO") {
    showToast("Confirmação inválida. Nada foi excluído.", "warning");
    return;
  }

  const button = $("btnPurgeCatalog");
  const meta = $("catalogSyncMeta");
  setLoading(button, true, "Excluindo...");
  try {
    const result = await fetchJson("/admin/catalog/purge-all?confirm=EXCLUIR%20CATALOGO", {
      method: "DELETE",
      headers: headers(),
    });
    clearCatalogForm();
    if (meta) meta.textContent = `Catálogo excluído com sucesso. Itens removidos: ${result.deleted || 0}.`;
    showToast(`Catálogo excluído (${result.deleted || 0} itens).`, "success");
    await loadCatalog();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

// ══════════════════════════════════════════
// ── Leads ──
// ══════════════════════════════════════════

async function loadLeads() {
  try {
    const channel = $("leadsChannel")?.value;
    const params = channel ? `?channel=${channel}` : "";
    const data = await fetchJson(`/admin/leads${params}`, { headers: headers() });
    const container = $("leadsList");
    const stats = $("leadsStats");

    if (stats) {
      stats.innerHTML = `<div class="stats-grid" style="margin-bottom:16px;">
        <div class="stat-card"><div class="stat-icon">📋</div><div class="stat-label">Total de leads</div><div class="stat-value">${data.length}</div></div>
        <div class="stat-card"><div class="stat-icon">📱</div><div class="stat-label">WhatsApp</div><div class="stat-value">${data.filter(l => l.channel === "whatsapp").length}</div></div>
        <div class="stat-card"><div class="stat-icon">📸</div><div class="stat-label">Instagram</div><div class="stat-value">${data.filter(l => l.channel === "instagram").length}</div></div>
      </div>`;
    }

    if (!data.length) {
      container.innerHTML = renderEmptyState('leads');
      bindEmptyStateCta(container, 'leads');
      return;
    }
    container.innerHTML = data.map(lead => {
      const date = lead.created_at ? new Date(lead.created_at).toLocaleDateString("pt-BR") : "—";
      return `<div class="list-item">
        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <strong>${escapeHtml(lead.name || "Sem nome")}</strong>
          <div style="display:flex; gap:6px;">
            ${lead.channel ? `<span class="badge badge-blue">${escapeHtml(lead.channel)}</span>` : ""}
            <span class="item-meta">${date}</span>
          </div>
        </div>
        <div class="item-meta">${lead.email ? `📧 ${escapeHtml(lead.email)}` : ""} ${lead.phone ? `📱 ${escapeHtml(lead.phone)}` : ""}</div>
        ${lead.source ? `<div class="item-meta">Origem: ${escapeHtml(lead.source)}</div>` : ""}
      </div>`;
    }).join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function exportLeadsCsv() {
  try {
    const response = await fetch(`${apiBase()}/admin/leads/export?format=csv`, { headers: headers() });
    const csv = await response.text();
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "leads-chatflow.csv";
    link.click();
    URL.revokeObjectURL(url);
    showToast("CSV de leads exportado", "info");
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ══════════════════════════════════════════
// ── Appointments ──
// ══════════════════════════════════════════

async function saveAppointment() {
  const name = $("aptName").value.trim();
  const date = $("aptDate").value;
  if (!name || !date) { showToast("Nome e data são obrigatórios", "error"); return; }

  const payload = {
    contact_id: $("aptPhone").value.trim() || "manual",
    contact_name: name,
    channel: "whatsapp",
    scheduled_date: date,
    scheduled_time: $("aptTime").value || "00:00",
    notes: $("aptNotes").value.trim() || null,
  };

  const editId = $("editingAppointmentId").value;
  if (editId) {
    // For updates, only send mutable fields
    delete payload.contact_id;
    delete payload.channel;
    if ($("aptTime").value) payload.scheduled_time = $("aptTime").value;
    payload.status = undefined; // keep current
  }

  const button = $("btnSaveAppointment");
  setLoading(button, true, "Salvando...");
  try {
    if (editId) {
      await fetchJson(`/admin/appointments/${editId}`, { method: "PATCH", headers: headers(), body: JSON.stringify(payload) });
    } else {
      await fetchJson("/admin/appointments", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
    }
    showToast("Agendamento salvo!", "success");
    clearAppointmentForm();
    await loadAppointments();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

function clearAppointmentForm() {
  $("aptName").value = "";
  $("aptPhone").value = "";
  $("aptDate").value = "";
  $("aptTime").value = "";
  $("aptNotes").value = "";
  $("editingAppointmentId").value = "";
  $("appointmentFormTitle").textContent = "Novo agendamento";
}

async function loadAppointments() {
  try {
    const status = $("aptStatusFilter")?.value;
    const params = status ? `?status=${status}` : "";
    const data = await fetchJson(`/admin/appointments${params}`, { headers: headers() });
    const container = $("appointmentsList");
    if (!data.length) {
      container.innerHTML = renderEmptyState('appointments');
      bindEmptyStateCta(container, 'appointments');
      return;
    }
    const statusMap = { pending: ["Pendente", "badge-yellow"], confirmed: ["Confirmado", "badge-green"], cancelled: ["Cancelado", "badge-default"], completed: ["Concluído", "badge-blue"] };
    container.innerHTML = data.map(apt => {
      const [label, cls] = statusMap[apt.status] || [apt.status, "badge-default"];
      const dateStr = apt.scheduled_date || "—";
      const timeStr = apt.scheduled_time || "";
      return `<div class="list-item">
        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <strong>${escapeHtml(apt.contact_name || apt.contact_id)}</strong>
          <div style="display:flex; gap:6px; align-items:center;">
            <span class="badge ${cls}">${label}</span>
            <span style="font-weight:500;">${escapeHtml(dateStr)} ${escapeHtml(timeStr)}</span>
            <select class="apt-status-select" data-id="${apt.id}" style="font-size:12px; padding:2px 6px; border-radius:4px; border:1px solid var(--border);">
              <option value="pending" ${apt.status === "pending" ? "selected" : ""}>Pendente</option>
              <option value="confirmed" ${apt.status === "confirmed" ? "selected" : ""}>Confirmado</option>
              <option value="completed" ${apt.status === "completed" ? "selected" : ""}>Concluído</option>
              <option value="cancelled" ${apt.status === "cancelled" ? "selected" : ""}>Cancelado</option>
            </select>
            <button class="btn btn-ghost btn-sm apt-edit-btn" data-id="${apt.id}" type="button">Editar</button>
            <button class="btn btn-ghost btn-sm apt-delete-btn" data-id="${apt.id}" type="button" style="color:var(--red,#e53e3e);">✕</button>
          </div>
        </div>
        ${apt.contact_id ? `<div class="item-meta">📱 ${escapeHtml(apt.contact_id)}</div>` : ""}
        ${apt.notes ? `<div class="item-meta">${escapeHtml(apt.notes)}</div>` : ""}
      </div>`;
    }).join("");

    container.querySelectorAll(".apt-status-select").forEach(sel => {
      sel.addEventListener("change", async () => {
        try {
          await fetchJson(`/admin/appointments/${sel.dataset.id}`, { method: "PATCH", headers: headers(), body: JSON.stringify({ status: sel.value }) });
          showToast("Status atualizado", "info");
          await loadAppointments();
        } catch (err) { showToast(err.message, "error"); }
      });
    });
    container.querySelectorAll(".apt-edit-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const apt = data.find(a => a.id === btn.dataset.id);
        if (!apt) return;
        $("aptName").value = apt.contact_name || "";
        $("aptPhone").value = apt.contact_id || "";
        $("aptDate").value = apt.scheduled_date || "";
        $("aptTime").value = apt.scheduled_time || "";
        $("aptNotes").value = apt.notes || "";
        $("editingAppointmentId").value = apt.id;
        $("appointmentFormTitle").textContent = "Editar agendamento";
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    });
    container.querySelectorAll(".apt-delete-btn").forEach(btn => {
      btn.addEventListener("click", async () => {
        if (!confirm("Excluir este agendamento?")) return;
        try {
          await fetchJson(`/admin/appointments/${btn.dataset.id}`, { method: "DELETE", headers: headers() });
          showToast("Agendamento excluído", "info");
          await loadAppointments();
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ══════════════════════════════════════════
// ── Coupons ──
// ══════════════════════════════════════════

async function saveCoupon() {
  const code = $("cpnCode").value.trim().toUpperCase();
  if (!code) { showToast("Código é obrigatório", "error"); return; }

  const payload = {
    code,
    description: $("cpnDescription").value.trim() || null,
    discount_percent: $("cpnPercent").value ? parseInt($("cpnPercent").value, 10) : null,
    discount_value: $("cpnValue").value.trim() || null,
    coupon_type: $("cpnType").value || "geral",
    max_uses: $("cpnMaxUses").value ? parseInt($("cpnMaxUses").value, 10) : null,
    max_uses_per_contact: $("cpnMaxPerPerson").value ? parseInt($("cpnMaxPerPerson").value, 10) : null,
    valid_until: $("cpnValidUntil").value || null,
    is_active: $("cpnActive").checked,
  };

  const editId = $("editingCouponId").value;
  const button = $("btnSaveCoupon");
  setLoading(button, true, "Salvando...");
  try {
    if (editId) {
      await fetchJson(`/admin/coupons/${editId}`, { method: "PATCH", headers: headers(), body: JSON.stringify(payload) });
    } else {
      await fetchJson("/admin/coupons", { method: "POST", headers: headers(), body: JSON.stringify(payload) });
    }
    showToast("Cupom salvo!", "success");
    clearCouponForm();
    await loadCoupons();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

function clearCouponForm() {
  $("cpnCode").value = "";
  $("cpnDescription").value = "";
  $("cpnPercent").value = "";
  $("cpnValue").value = "";
  $("cpnType").value = "geral";
  $("cpnMaxUses").value = "";
  $("cpnMaxPerPerson").value = "";
  $("cpnValidUntil").value = "";
  $("cpnActive").checked = true;
  $("editingCouponId").value = "";
  $("couponFormTitle").textContent = "Criar cupom";
}

async function loadCoupons() {
  try {
    const data = await fetchJson("/admin/coupons", { headers: headers() });
    const container = $("couponsList");
    if (!data.length) {
      container.innerHTML = renderEmptyState('coupons');
      bindEmptyStateCta(container, 'coupons');
      return;
    }
    container.innerHTML = data.map(cpn => {
      const statusBdg = cpn.is_active ? '<span class="badge badge-green">Ativo</span>' : '<span class="badge badge-default">Inativo</span>';
      let discount = "";
      if (cpn.discount_percent) discount = `${cpn.discount_percent}% OFF`;
      else if (cpn.discount_value) discount = `R$ ${cpn.discount_value} OFF`;
      const usage = cpn.max_uses ? `${cpn.current_uses || 0}/${cpn.max_uses} usos` : `${cpn.current_uses || 0} usos`;
      const perPerson = cpn.max_uses_per_contact ? `${cpn.max_uses_per_contact} por pessoa` : "sem limite por pessoa";
      const typeBadge = `<span class="badge badge-default">${escapeHtml(String(cpn.coupon_type || "geral"))}</span>`;
      const usedBy = Array.isArray(cpn.used_by) ? cpn.used_by : [];
      const usedByHtml = usedBy.length
        ? `<div class="item-meta" style="margin-top:6px;"><strong>Utilizaram:</strong> ${usedBy.slice(0, 5).map((u) => `${escapeHtml(u.contact_name || u.contact_id)} (${u.uses}x)`).join(" · ")}</div>`
        : '<div class="item-meta" style="margin-top:6px;">Ainda não houve uso registrado por contato.</div>';
      return `<div class="list-item">
        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <strong style="font-family:monospace; font-size:15px;">${escapeHtml(cpn.code)}</strong>
          <div style="display:flex; gap:6px; align-items:center;">
            ${statusBdg}
            ${typeBadge}
            ${discount ? `<span class="badge badge-blue">${discount}</span>` : ""}
            <button class="btn btn-ghost btn-sm cpn-edit-btn" data-id="${cpn.id}" type="button">Editar</button>
            <button class="btn btn-ghost btn-sm cpn-delete-btn" data-id="${cpn.id}" type="button" style="color:var(--red,#e53e3e);">✕</button>
          </div>
        </div>
        <div class="item-meta">${escapeHtml(cpn.description || "")} · ${usage} · ${perPerson} · ${cpn.unique_contacts || 0} contatos${cpn.valid_until ? ` · Até ${cpn.valid_until}` : ""}</div>
        ${usedByHtml}
      </div>`;
    }).join("");

    container.querySelectorAll(".cpn-edit-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const cpn = data.find(c => c.id === btn.dataset.id);
        if (!cpn) return;
        $("cpnCode").value = cpn.code || "";
        $("cpnDescription").value = cpn.description || "";
        $("cpnPercent").value = cpn.discount_percent || "";
        $("cpnValue").value = cpn.discount_value || "";
        $("cpnType").value = cpn.coupon_type || "geral";
        $("cpnMaxUses").value = cpn.max_uses || "";
        $("cpnMaxPerPerson").value = cpn.max_uses_per_contact || "";
        $("cpnValidUntil").value = cpn.valid_until || "";
        $("cpnActive").checked = cpn.is_active !== false;
        $("editingCouponId").value = cpn.id;
        $("couponFormTitle").textContent = "Editar cupom";
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    });
    container.querySelectorAll(".cpn-delete-btn").forEach(btn => {
      btn.addEventListener("click", async () => {
        if (!confirm("Excluir este cupom?")) return;
        try {
          await fetchJson(`/admin/coupons/${btn.dataset.id}`, { method: "DELETE", headers: headers() });
          showToast("Cupom excluído", "info");
          await loadCoupons();
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ── Settings ──

function openAdminAccessModal() {
  if (dashboard.hidden || currentPage !== "settings") return;
  const overlay = $("adminAccessOverlay");
  if (!overlay) return;
  overlay.hidden = false;
  document.body.style.overflow = "hidden";
  refreshAdminModeStatus().then(() => loadAdminH7MonitorStatus().catch(() => {})).catch(() => {});
  if ($("adminModeUnlockPassword")) $("adminModeUnlockPassword").focus();
}

function closeAdminAccessModal() {
  const overlay = $("adminAccessOverlay");
  if (!overlay) return;
  overlay.hidden = true;
  document.body.style.overflow = "";
}

function handleSettingsSecretShortcut(e) {
  if (dashboard.hidden || currentPage !== "settings") return;

  const key = (e.key || "").toLowerCase();
  const isAdminHotkey =
    (e.metaKey || e.ctrlKey) &&
    e.shiftKey &&
    key === "a";

  if (isAdminHotkey) {
    e.preventDefault();
    openAdminAccessModal();
    return;
  }

  if (!/^[a-z]$/.test(key) || e.metaKey || e.ctrlKey || e.altKey) return;
  settingsSecretBuffer = (settingsSecretBuffer + key).slice(-10);
  if (settingsSecretTimer) clearTimeout(settingsSecretTimer);
  settingsSecretTimer = setTimeout(() => {
    settingsSecretBuffer = "";
    settingsSecretTimer = null;
  }, 1800);
  if (settingsSecretBuffer.includes("admin")) {
    settingsSecretBuffer = "";
    openAdminAccessModal();
  }
}

function updateAdminModeStatusUi() {
  const label = $("adminModeStatusLabel");
  if (!label) return;
  if (adminModeUnlocked) {
    label.textContent = "Desbloqueado nesta sessão";
    label.style.color = "var(--green,#16a34a)";
    return;
  }
  if (adminModeConfigured) {
    label.textContent = "Configurado (bloqueado)";
    label.style.color = "var(--yellow,#d97706)";
    return;
  }
  label.textContent = "Não configurado";
  label.style.color = "var(--muted)";
}

function _formatMonitorTimestamp(value) {
  if (!value) return "—";
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return String(value);
  return dt.toLocaleString("pt-BR");
}

async function loadAdminH7MonitorStatus() {
  const el = $("adminH7MonitorStatus");
  if (!el) return;
  if (!adminModeUnlocked) {
    el.textContent = "Desbloqueie o modo admin para ver o monitoramento.";
    return;
  }
  el.textContent = "Carregando monitoramento...";
  try {
    const data = await fetchJson("/admin/settings/h7-monitor/status", { headers: headers() });
    const last = data?.last_run;
    if (!last) {
      el.textContent = "Sem execuções ainda. Clique em 'Sincronizar H7 agora' na aba Catálogo.";
      return;
    }
    const started = _formatMonitorTimestamp(last.started_at);
    const finished = _formatMonitorTimestamp(last.finished_at);
    const nextRun = _formatMonitorTimestamp(data?.next_run_at);
    el.textContent =
      `Último run: ${last.status} | início: ${started} | fim: ${finished} | ` +
      `C:${last.created ?? 0} U:${last.updated ?? 0} D:${last.deactivated ?? 0} | ` +
      `Próximo: ${nextRun} | Falhas recentes: ${data?.recent_failures_count ?? 0}`;
  } catch (err) {
    el.textContent = `Erro ao carregar monitoramento: ${err.message || "erro desconhecido"}`;
  }
}

async function refreshAdminModeStatus() {
  try {
    const data = await fetchJson("/admin/settings/admin-mode/status", { headers: headers() });
    adminModeConfigured = !!data.admin_mode_configured;
    adminModeUnlocked = !!data.admin_mode_unlocked;
    if (!adminModeUnlocked) setAdminModeToken(null);
  } catch {
    adminModeConfigured = false;
    adminModeUnlocked = false;
    setAdminModeToken(null);
  }
  applySidebarVisibility();
  updateAdminModeStatusUi();
  loadAdminH7MonitorStatus().catch(() => {});
  if (!canAccessPage(currentPage) && !dashboard.hidden) {
    navigateTo("settings");
  }
}

async function setupAdminMode() {
  const password = ($("adminModeSetupPassword")?.value || "").trim();
  const currentPassword = ($("adminModeSetupCurrentPassword")?.value || "").trim();
  if (!password || password.length < 8) {
    showToast("Senha admin deve ter pelo menos 8 caracteres.", "warning");
    return;
  }
  const btn = $("btnAdminModeSetup");
  setLoading(btn, true, "Salvando...");
  try {
    await fetchJson("/admin/settings/admin-mode/setup", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({
        password,
        current_password: currentPassword || null,
      }),
    });
    $("adminModeSetupPassword").value = "";
    $("adminModeSetupCurrentPassword").value = "";
    showToast("Senha admin salva com sucesso.", "success");
    await refreshAdminModeStatus();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function unlockAdminMode() {
  const password = ($("adminModeUnlockPassword")?.value || "").trim();
  if (!password) {
    showToast("Digite a senha admin para desbloquear.", "warning");
    return;
  }
  const btn = $("btnAdminModeUnlock");
  setLoading(btn, true, "Desbloqueando...");
  try {
    const data = await fetchJson("/admin/settings/admin-mode/unlock", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ password }),
    });
    setAdminModeToken(data.admin_mode_token);
    $("adminModeUnlockPassword").value = "";
    await refreshAdminModeStatus();
    await loadAdminH7MonitorStatus();
    showToast("Modo Admin desbloqueado.", "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function lockAdminMode() {
  const btn = $("btnAdminModeLock");
  setLoading(btn, true, "Bloqueando...");
  try {
    await fetchJson("/admin/settings/admin-mode/lock", {
      method: "POST",
      headers: headers(),
    });
  } catch {
    // noop: lock is local-session state
  } finally {
    setAdminModeToken(null);
    adminModeUnlocked = false;
    applySidebarVisibility();
    updateAdminModeStatusUi();
    loadAdminH7MonitorStatus().catch(() => {});
    if (!canAccessPage(currentPage) && !dashboard.hidden) navigateTo("settings");
    setLoading(btn, false);
    showToast("Modo Admin bloqueado.", "info");
  }
}

async function loadSettings() {
  await refreshAdminModeStatus();

  // Load handoff keywords
  try {
    const data = await fetchJson("/admin/settings", { headers: headers() });
    const keywordSetting = data.find((item) => item.key === "handoff_keywords");
    if (keywordSetting && Array.isArray(keywordSetting.value)) {
      $("handoffKeywords").value = keywordSetting.value.join(", ");
    }

    const memoryEnabledSetting = data.find((item) => item.key === "memory_enabled");
    const memoryTtlSetting = data.find((item) => item.key === "memory_ttl_days");
    if ($("memoryEnabled")) {
      const raw = memoryEnabledSetting ? memoryEnabledSetting.value : true;
      $("memoryEnabled").checked = !(raw === false || raw === "false" || raw === 0 || raw === "0");
    }
    if ($("memoryTtlDays")) {
      const ttl = Number(memoryTtlSetting ? memoryTtlSetting.value : 90);
      $("memoryTtlDays").value = Number.isFinite(ttl) && ttl > 0 ? String(Math.min(ttl, 365)) : "90";
    }
  } catch {
    // Settings may not exist yet
  }

  // Load profile
  try {
    const user = await fetchJson("/auth/me", { headers: headers() });
    localStorage.setItem("chatflow_user", JSON.stringify(user));
    if ($("settingsName")) $("settingsName").value = user.name || "";
    if ($("settingsEmail")) $("settingsEmail").value = user.email || "";
    if ($("currentPlan")) $("currentPlan").textContent = user.plan || "—";

    // Trial info
    const trialEl = $("trialInfo");
    if (trialEl && user.trial_ends_at) {
      const trialEnd = new Date(user.trial_ends_at);
      const now = new Date();
      const daysLeft = Math.max(0, Math.ceil((trialEnd - now) / (1000 * 60 * 60 * 24)));
      if (daysLeft > 0) {
        trialEl.textContent = `Período de teste: ${daysLeft} dia${daysLeft !== 1 ? "s" : ""} restante${daysLeft !== 1 ? "s" : ""}`;
        trialEl.hidden = false;
      }
    }
  } catch {
    // Profile load failed silently
  }
}

async function saveSettings() {
  const button = $("btnSaveSettings");
  setLoading(button, true, "Salvando...");
  try {
    const raw = $("handoffKeywords").value;
    const keywords = raw
      .split(",")
      .map((item) => item.trim())
      .filter((item) => item.length > 0);
    const memoryEnabled = !!$("memoryEnabled") && !!$("memoryEnabled").checked;
    const memoryTtlRaw = Number($("memoryTtlDays")?.value || 90);
    const memoryTtlDays = Number.isFinite(memoryTtlRaw) && memoryTtlRaw > 0
      ? Math.min(Math.floor(memoryTtlRaw), 365)
      : 90;

    await Promise.all([
      fetchJson("/admin/settings/handoff_keywords", {
        method: "PUT",
        headers: headers(),
        body: JSON.stringify({ value: keywords }),
      }),
      fetchJson("/admin/settings/memory_enabled", {
        method: "PUT",
        headers: headers(),
        body: JSON.stringify({ value: memoryEnabled }),
      }),
      fetchJson("/admin/settings/memory_ttl_days", {
        method: "PUT",
        headers: headers(),
        body: JSON.stringify({ value: memoryTtlDays }),
      }),
      fetchJson("/admin/settings/memory_fields", {
        method: "PUT",
        headers: headers(),
        body: JSON.stringify({ value: ["name", "phone", "email", "interest"] }),
      }),
    ]);
    showToast("Configurações salvas", "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(button, false);
  }
}

async function updateProfile() {
  const btn = $("btnUpdateProfile");
  setLoading(btn, true, "Salvando...");
  try {
    const name = $("settingsName").value.trim();
    if (!name) { showToast("Nome é obrigatório", "warning"); return; }
    await fetchJson("/auth/me", {
      method: "PATCH",
      headers: headers(),
      body: JSON.stringify({ name }),
    });
    showToast("Perfil atualizado", "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function changePassword() {
  const btn = $("btnChangePassword");
  const currentPw = $("settingsCurrentPassword").value;
  const newPw = $("settingsNewPassword").value;
  if (!currentPw || !newPw) {
    showToast("Preencha ambos os campos de senha", "warning");
    return;
  }
  if (newPw.length < 6) {
    showToast("Nova senha deve ter pelo menos 6 caracteres", "warning");
    return;
  }
  setLoading(btn, true, "Alterando...");
  try {
    await fetchJson("/auth/me/change-password", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ current_password: currentPw, new_password: newPw }),
    });
    $("settingsCurrentPassword").value = "";
    $("settingsNewPassword").value = "";
    showToast("Senha alterada com sucesso", "success");
  } catch (err) {
    if (err.payload?.error?.code === "wrong_password") {
      showToast("Senha atual incorreta", "error");
    } else {
      showToast(err.message, "error");
    }
  } finally {
    setLoading(btn, false);
  }
}

async function redirectToCheckout(plan) {
  try {
    const data = await fetchJson("/billing/checkout-session", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ plan }),
    });
    window.location.href = data.url;
  } catch (err) {
    showToast(err.payload?.error?.message || "Erro ao iniciar pagamento", "error");
  }
}

async function redirectToPortal() {
  try {
    const data = await fetchJson("/billing/portal-session", { headers: headers() });
    window.location.href = data.url;
  } catch (err) {
    showToast(err.payload?.error?.message || "Nenhuma assinatura ativa", "error");
  }
}

// ── Chat Simulator ──

let chatSending = false;

function chatTimeStr() {
  const d = new Date();
  return d.getHours().toString().padStart(2, "0") + ":" + d.getMinutes().toString().padStart(2, "0");
}

function appendChatBubble(container, html) {
  const welcome = container.querySelector(".chat-welcome");
  if (welcome) welcome.remove();
  container.insertAdjacentHTML("beforeend", html);
  container.scrollTop = container.scrollHeight;
}

function renderUserBubble(text) {
  return `<div class="chat-bubble chat-bubble-user">${escapeHtml(text)}<div class="chat-bubble-time">${chatTimeStr()}</div></div>`;
}

function renderBotBubble(reply) {
  let content = escapeHtml(reply.text || "");
  let buttonsHtml = "";
  let mediaHtml = "";

  if (reply.type === "buttons" && reply.buttons) {
    buttonsHtml = '<div class="chat-bubble-buttons">' +
      reply.buttons.map(b => `<button class="chat-bubble-btn" onclick="chatClickButton('${escapeAttr(b.title || b.id)}')">${escapeHtml(b.title)}</button>`).join("") +
      "</div>";
  }

  if (reply.type === "list" && reply.sections) {
    buttonsHtml = '<div class="chat-bubble-buttons">';
    for (const section of reply.sections) {
      for (const row of (section.rows || [])) {
        buttonsHtml += `<button class="chat-bubble-btn" onclick="chatClickButton('${escapeAttr(row.title || row.id)}')">${escapeHtml(row.title)}</button>`;
      }
    }
    buttonsHtml += "</div>";
  }

  if (reply.header) {
    content = `<strong>${escapeHtml(reply.header)}</strong>\n${content}`;
  }
  if (reply.footer) {
    content += `\n<span style="color:var(--muted); font-size:0.8em;">${escapeHtml(reply.footer)}</span>`;
  }

  if (reply.type === "media" && reply.media_url) {
    const mediaUrl = escapeHtml(reply.media_url);
    if ((reply.media_type || "").toLowerCase() === "image") {
      mediaHtml = `<div class="chat-bubble-media"><img src="${mediaUrl}" alt="Imagem do produto" style="max-width:100%; border-radius:12px; margin-bottom:8px;" /></div>`;
    } else {
      mediaHtml = `<div class="chat-bubble-media"><a href="${mediaUrl}" target="_blank" rel="noopener noreferrer">Abrir mídia</a></div>`;
    }
  }

  return `<div class="chat-bubble chat-bubble-bot">${mediaHtml}${content}${buttonsHtml}<div class="chat-bubble-time">${chatTimeStr()}</div></div>`;
}

function showTypingIndicator(container) {
  const div = document.createElement("div");
  div.className = "chat-typing";
  div.id = "chatTyping";
  div.innerHTML = '<div class="chat-typing-dot"></div><div class="chat-typing-dot"></div><div class="chat-typing-dot"></div>';
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function hideTypingIndicator() {
  const el = $("chatTyping");
  if (el) el.remove();
}

// escapeHtml is defined at the top of the file (line ~214) — do not redefine here.

function escapeAttr(str) {
  if (!str) return "";
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

async function sendChatMessage(text) {
  if (!text || chatSending) return;
  chatSending = true;

  const container = $("chatMessages");
  const input = $("chatInput");
  const debugPanel = $("chatDebugPanel");
  const debugContent = $("chatDebugContent");

  // Show user bubble
  appendChatBubble(container, renderUserBubble(text));
  input.value = "";
  input.focus();

  // Show typing indicator
  showTypingIndicator(container);

  try {
    const data = await fetchJson("/admin/chat/test", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ text }),
    });

    hideTypingIndicator();

    if (data.replies && data.replies.length > 0) {
      for (const reply of data.replies) {
        appendChatBubble(container, renderBotBubble(reply));
      }
    } else {
      const reason = data.action === "no_match"
        ? "Nenhum template ou fluxo correspondente"
        : data.action === "duplicate"
        ? "Mensagem duplicada"
        : data.action || "Sem resposta";
      appendChatBubble(container, `<div class="chat-system-msg">${escapeHtml(reason)}</div>`);
    }

    // Debug panel
    if (debugPanel && debugContent) {
      debugPanel.hidden = false;
      debugContent.textContent = JSON.stringify(data, null, 2);
    }
  } catch (err) {
    hideTypingIndicator();
    appendChatBubble(container, `<div class="chat-system-msg" style="color:var(--danger);">Erro: ${escapeHtml(err.message)}</div>`);
  } finally {
    chatSending = false;
  }
}

async function chatClickButton(label) {
  await sendChatMessage(label);
}

async function resetChatSimulator() {
  try {
    await fetchJson("/admin/chat/reset", {
      method: "POST",
      headers: headers(),
    });
  } catch { /* ignore */ }

  const container = $("chatMessages");
  container.innerHTML = '<div class="chat-welcome"><p>Envie uma mensagem para testar seus templates e fluxos.</p><p style="color:var(--muted); font-size: 0.85rem;">As respostas simulam exatamente o que o WhatsApp enviaria.</p></div>';

  const debugPanel = $("chatDebugPanel");
  if (debugPanel) debugPanel.hidden = true;

  showToast("Chat reiniciado", "success");
}

window.chatClickButton = chatClickButton;

// ── WhatsApp Connection (Evolution API) ──

let _qrPollTimer = null;
let _qrRefreshing = false;
let _channelStatusTimer = null;
let _qrLastRefreshAt = 0;
let _qrHasVisibleCode = false;

async function checkWhatsAppStatus() {
  const statusEl = $("whatsappStatus");
  const actionsEl = $("whatsappActions");
  if (!statusEl) return;

  try {
    const data = await fetchJson("/admin/channels/whatsapp/status", { headers: headers() });
    const state = data.state;

    if (state === "open") {
      statusEl.innerHTML = '<span class="status-dot status-connected"></span> Conectado';
      if (actionsEl) actionsEl.innerHTML =
        '<button class="btn btn-ghost btn-sm" onclick="disconnectWhatsApp()" type="button">Desconectar</button>';
    } else if (state === "connecting") {
      statusEl.innerHTML = '<span class="status-dot status-pending"></span> Conectando...';
      if (actionsEl) actionsEl.innerHTML =
        '<button class="btn btn-primary btn-sm" onclick="connectWhatsApp()" type="button">Escanear QR</button>';
    } else {
      statusEl.innerHTML = '<span class="status-dot status-disconnected"></span> Desconectado';
      if (actionsEl) actionsEl.innerHTML =
        '<button class="btn btn-primary btn-sm" onclick="connectWhatsApp()" type="button">Conectar</button>';
    }
    updateInstagramStatus("unknown");
  } catch (err) {
    statusEl.innerHTML = '<span class="status-dot status-disconnected"></span> Não configurado';
    if (actionsEl) actionsEl.innerHTML =
      '<button class="btn btn-primary btn-sm" onclick="connectWhatsApp()" type="button">Conectar WhatsApp</button>';
    updateInstagramStatus("error");
  }
}

async function connectWhatsApp() {
  // Open modal immediately and fetch QR in background for faster UX.
  showQrCodeModal();
  const canvas = $("qrCodeCanvas");
  const statusText = $("qrStatusText");
  if (canvas) canvas.innerHTML = '<span style="color:var(--muted);">Preparando QR...</span>';
  if (statusText) statusText.textContent = "Gerando QR code...";

  await refreshQrCode(true);

  // Poll status and refresh QR while connecting.
  startQrPolling();
}

async function refreshQrCode(force = false) {
  const now = Date.now();
  // Avoid refreshing QR too often; frequent regenerations make scan fail.
  if (!force && now - _qrLastRefreshAt < 12000) return;
  if (_qrRefreshing) return;
  _qrRefreshing = true;
  _qrLastRefreshAt = now;
  const canvas = $("qrCodeCanvas");
  const pairingText = $("pairingCodeText");
  const statusText = $("qrStatusText");

  if (canvas) canvas.innerHTML = '<span style="color:var(--muted);">Carregando...</span>';

  try {
    const data = await fetchJson("/admin/channels/whatsapp/qrcode", { headers: headers() });

    if (data.qr_code) {
      if (data.qr_code.startsWith("data:image")) {
        canvas.innerHTML = `<img src="${data.qr_code}" alt="QR Code" style="max-width:280px;">`;
      } else if (typeof qrcode !== "undefined") {
        canvas.innerHTML = "";
        const qr = qrcode(0, "M");
        qr.addData(data.qr_code);
        qr.make();
        canvas.innerHTML = qr.createSvgTag(5, 0);
      } else {
        canvas.innerHTML = `<p style="color:var(--muted); word-break:break-all;">${escapeHtml(data.qr_code)}</p>`;
      }
      _qrHasVisibleCode = true;
      if (statusText) statusText.textContent = "Escaneie com o WhatsApp.";
    } else if (data.pairing_code) {
      canvas.innerHTML = '<p style="color:var(--muted);">QR indisponível no momento. Use o código de pareamento abaixo.</p>';
      _qrHasVisibleCode = true;
      if (statusText) statusText.textContent = "Use o código no WhatsApp em Dispositivos conectados.";
    } else {
      _qrHasVisibleCode = false;
      canvas.innerHTML = '<p style="color:var(--muted);">Gerando QR code... isso pode levar alguns segundos.</p>';
      if (statusText) statusText.textContent = "Aguardando QR code da Evolution...";
    }

    if (data.pairing_code && pairingText) {
      pairingText.textContent = data.pairing_code;
    } else if (pairingText) {
      pairingText.textContent = "";
    }
  } catch (err) {
    if (canvas) canvas.innerHTML = '';
    if (err?.status === 401) {
      if (statusText) statusText.textContent = "Sessão expirada. Faça login novamente.";
      return;
    }
    if (statusText) statusText.textContent = "Erro ao gerar QR code. Feche e tente novamente.";
  } finally {
    _qrRefreshing = false;
  }
}

function showQrCodeModal() {
  const overlay = $("qrCodeOverlay");
  if (overlay) {
    overlay.hidden = false;
    document.body.style.overflow = "hidden";
  }
}

function closeQrCodeModal() {
  const overlay = $("qrCodeOverlay");
  if (overlay) {
    overlay.hidden = true;
    document.body.style.overflow = "";
  }
  stopQrPolling();
  _qrHasVisibleCode = false;
  _qrLastRefreshAt = 0;
}

function startQrPolling() {
  stopQrPolling();
  _qrPollTimer = setInterval(async () => {
    try {
      const data = await fetchJson("/admin/channels/whatsapp/status", { headers: headers() });
      if (data.state === "open") {
        closeQrCodeModal();
        showToast("WhatsApp conectado com sucesso!", "success");
        checkWhatsAppStatus();
        return;
      }
      if (data.state === "connecting") {
        const elapsed = Date.now() - _qrLastRefreshAt;
        // Keep current QR stable for scan; refresh only when likely expired.
        if (!_qrHasVisibleCode || elapsed > 45000) {
          refreshQrCode().catch(() => {});
        }
      } else if (data.state === "close") {
        // Closed means no active pairing; force one refresh to generate a new QR.
        refreshQrCode(true).catch(() => {});
      }
    } catch { /* ignore polling errors */ }
  }, 2500);
}

function stopQrPolling() {
  if (_qrPollTimer) {
    clearInterval(_qrPollTimer);
    _qrPollTimer = null;
  }
}

function updateInstagramStatus(mode = "unknown") {
  const statusEl = $("instagramStatus");
  if (!statusEl) return;
  if (mode === "error") {
    statusEl.innerHTML = '<span class="status-dot status-disconnected"></span> Não configurado';
    return;
  }
  statusEl.innerHTML = '<span class="status-dot status-disconnected"></span> Não conectado';
}

function startChannelStatusPolling() {
  stopChannelStatusPolling();
  checkWhatsAppStatus().catch(() => {});
  _channelStatusTimer = setInterval(() => {
    if (dashboard.hidden || currentPage !== "home") return;
    checkWhatsAppStatus().catch(() => {});
  }, 10000);
}

function stopChannelStatusPolling() {
  if (_channelStatusTimer) {
    clearInterval(_channelStatusTimer);
    _channelStatusTimer = null;
  }
}

async function disconnectWhatsApp() {
  if (!confirm("Deseja desconectar o WhatsApp?")) return;
  try {
    await fetchJson("/admin/channels/whatsapp/disconnect", {
      method: "POST",
      headers: headers(),
    });
    showToast("WhatsApp desconectado", "info");
    checkWhatsAppStatus();
  } catch (err) {
    showToast(err.message || "Erro ao desconectar", "error");
  }
}

// ── Export ──

async function exportCsv() {
  try {
    const response = await fetch(`${apiBase()}/admin/conversations/export?format=csv`, {
      headers: headers(),
    });
    const csv = await response.text();
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "conversas-chatflow.csv";
    link.click();
    URL.revokeObjectURL(url);
    showToast("CSV exportado", "info");
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ── Onboarding Checklist ──

async function updateOnboarding() {
  try {
    const [templates, conversations, settings] = await Promise.all([
      adminModeUnlocked ? fetchJson("/admin/templates", { headers: headers() }) : Promise.resolve([]),
      fetchJson("/admin/conversations", { headers: headers() }),
      fetchJson("/admin/settings", { headers: headers() }),
    ]);

    const hasTemplates = adminModeUnlocked ? templates.length > 0 : false;
    const hasConversations = conversations.length > 0;
    const hasKeywords = settings.some(s => s.key === "handoff_keywords" && s.value?.length > 0);

    updateStep("templates", hasTemplates);
    updateStep("handoff", hasKeywords);
    updateStep("webhook", true);
    updateStep("conversations", hasConversations);

    // Hide onboarding if all done
    const allDone = hasConversations && hasKeywords && (adminModeUnlocked ? hasTemplates : true);
    const card = $("onboardingCard");
    if (card && allDone) card.style.display = "none";
  } catch {}
}

function updateStep(name, done) {
  const step = document.querySelector(`.onboarding-step[data-check="${name}"]`);
  if (step) step.classList.toggle("done", done);
}

// ── Recent Conversations (Home) ──

async function loadRecentConversations() {
  try {
    const data = await fetchJson("/admin/conversations?limit=5", { headers: headers() });
    const container = $("recentConversations");
    if (!container) return;
    if (data.length === 0) {
      container.innerHTML = '<div style="text-align:center; padding:16px; color:var(--muted); font-size:13px;">Nenhuma conversa ainda</div>';
    } else {
      container.innerHTML = data.slice(0, 5).map(c => {
        const status = statusBadge(c.status);
        return `<div class="list-item" style="cursor:pointer;" onclick="navigateTo('conversations')">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <strong>${escapeHtml(c.external_contact_id)}</strong>
            ${status}
          </div>
          <div class="item-meta">${escapeHtml(c.last_message_text || "—")}</div>
        </div>`;
      }).join("");
    }
  } catch {}
}

// ══════════════════════════════════════════
// ── POLISH: Scroll Reveal Animations ──
// ══════════════════════════════════════════

function initScrollAnimations() {
  const targets = document.querySelectorAll('.benefit-card, .step, .testimonial-card, .pricing-card, .faq-item, .feature-item, .counter-item');
  if (!targets.length) return;

  // Add reveal class and stagger delays
  const groups = {};
  targets.forEach(el => {
    el.classList.add('reveal');
    const parent = el.parentElement;
    if (!groups[parent?.className]) groups[parent?.className] = 0;
    const idx = groups[parent?.className]++ % 4;
    if (idx > 0) el.classList.add(`reveal-delay-${idx}`);
  });

  const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add('visible');
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.15 });

  targets.forEach(el => observer.observe(el));
}

// ══════════════════════════════════════════
// ── POLISH: Animated Counters ──
// ══════════════════════════════════════════

function initCounterAnimations() {
  const counters = document.querySelectorAll('.counter-value[data-target]');
  if (!counters.length) return;

  let animated = false;
  const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting && !animated) {
        animated = true;
        animateCounters(counters);
        observer.disconnect();
      }
    });
  }, { threshold: 0.3 });

  counters.forEach(el => observer.observe(el));
}

function animateCounters(counters) {
  counters.forEach(el => {
    const target = parseInt(el.dataset.target, 10);
    const suffix = el.dataset.suffix || '';
    const format = el.dataset.format;
    const duration = 2000;
    const start = performance.now();

    el.classList.add('counting');

    function update(now) {
      const elapsed = now - start;
      const progress = Math.min(elapsed / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3); // easeOutCubic
      const current = Math.round(eased * target);

      if (format === 'k' && current >= 1000) {
        el.textContent = Math.round(current / 1000) + 'k' + suffix;
      } else {
        el.textContent = current.toLocaleString('pt-BR') + suffix;
      }

      if (progress < 1) {
        requestAnimationFrame(update);
      } else {
        el.classList.remove('counting');
      }
    }
    requestAnimationFrame(update);
  });
}

// ══════════════════════════════════════════
// ── POLISH: Skeleton Loading ──
// ══════════════════════════════════════════

const skeletonTemplates = {
  templates: `<div class="skeleton-wrapper">
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
  </div>`,
  conversations: `<div class="skeleton-wrapper">
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
  </div>`,
  automations: `<div class="skeleton-wrapper">
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
  </div>`,
  catalog: `<div class="skeleton-wrapper">
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
  </div>`,
  leads: `<div class="skeleton-wrapper">
    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:16px;">
      <div class="skeleton skeleton-stat"></div>
      <div class="skeleton skeleton-stat"></div>
      <div class="skeleton skeleton-stat"></div>
    </div>
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
  </div>`,
  appointments: `<div class="skeleton-wrapper">
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
  </div>`,
  coupons: `<div class="skeleton-wrapper">
    <div class="skeleton skeleton-list-item"></div>
    <div class="skeleton skeleton-list-item"></div>
  </div>`,
};

const skeletonContainers = {
  templates: 'templatesList',
  conversations: 'conversationsList',
  automations: 'automationsList',
  catalog: 'catalogList',
  leads: 'leadsList',
  appointments: 'appointmentsList',
  coupons: 'couponsList',
};

function showPageSkeleton(page) {
  const containerId = skeletonContainers[page];
  const template = skeletonTemplates[page];
  if (!containerId || !template) return;
  const container = $(containerId);
  if (!container) return;
  // Only show skeleton if container is empty or has no real data
  if (container.querySelector('.skeleton-wrapper')) return;
  container.dataset.preSkeleton = container.innerHTML;
  container.innerHTML = template;
}

function hidePageSkeleton(page) {
  const containerId = skeletonContainers[page];
  if (!containerId) return;
  const container = $(containerId);
  if (!container) return;
  const skeleton = container.querySelector('.skeleton-wrapper');
  if (skeleton) skeleton.remove();
  delete container.dataset.preSkeleton;
}

// ══════════════════════════════════════════
// ── POLISH: Connection Error Banner ──
// ══════════════════════════════════════════

let _bannerEl = null;
let _retryTimer = null;

function showConnectionBanner() {
  if (_bannerEl) return;
  const mainContent = document.querySelector('.main-content');
  if (!mainContent) return;

  _bannerEl = document.createElement('div');
  _bannerEl.className = 'connection-banner banner-error';
  _bannerEl.innerHTML = `
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
    <span>Erro de conexão com o servidor. Verifique se o banco de dados está rodando.</span>
    <button class="btn btn-ghost btn-sm" id="btnRetryConnection" type="button">Tentar novamente</button>
  `;
  mainContent.insertBefore(_bannerEl, mainContent.firstChild);
  _bannerEl.querySelector('#btnRetryConnection').onclick = retryConnection;

  // Auto-retry every 10s
  clearInterval(_retryTimer);
  _retryTimer = setInterval(retryConnection, 10000);
}

function hideConnectionBanner() {
  if (_bannerEl) {
    _bannerEl.remove();
    _bannerEl = null;
  }
  clearInterval(_retryTimer);
  _retryTimer = null;
}

async function retryConnection() {
  try {
    await fetchJson("/admin/health", { headers: headers() });
    // If success, reload current page
    navigateTo(currentPage);
  } catch {
    // Still failing, banner stays
  }
}

// ══════════════════════════════════════════
// ── POLISH: Mini Chart (Canvas) ──
// ══════════════════════════════════════════

function renderMiniChart(conversations) {
  const canvas = $("chartConversations");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");

  // Group conversations by day (last 7 days)
  const days = [];
  const dayLabels = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];
  const now = new Date();

  for (let i = 6; i >= 0; i--) {
    const d = new Date(now);
    d.setDate(d.getDate() - i);
    const key = d.toISOString().split('T')[0];
    const label = dayLabels[d.getDay()];
    const count = conversations
      ? conversations.filter(c => c.created_at && c.created_at.startsWith(key)).length
      : Math.floor(Math.random() * 15) + 2;
    days.push({ label, count, key });
  }

  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = rect.width * dpr;
  canvas.height = 200 * dpr;
  ctx.scale(dpr, dpr);

  const w = rect.width;
  const h = 200;
  const padding = { top: 20, right: 20, bottom: 30, left: 40 };
  const chartW = w - padding.left - padding.right;
  const chartH = h - padding.top - padding.bottom;

  const maxVal = Math.max(...days.map(d => d.count), 1);
  const niceMax = Math.ceil(maxVal / 5) * 5 || 5;

  ctx.clearRect(0, 0, w, h);

  // Grid lines
  ctx.strokeStyle = '#f0f0f0';
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = padding.top + (chartH / 4) * i;
    ctx.beginPath();
    ctx.moveTo(padding.left, y);
    ctx.lineTo(w - padding.right, y);
    ctx.stroke();

    // Y axis labels
    ctx.fillStyle = '#94a3b8';
    ctx.font = '11px Inter, sans-serif';
    ctx.textAlign = 'right';
    ctx.fillText(Math.round(niceMax - (niceMax / 4) * i), padding.left - 8, y + 4);
  }

  // Plot points
  const points = days.map((d, i) => ({
    x: padding.left + (chartW / (days.length - 1)) * i,
    y: padding.top + chartH - (d.count / niceMax) * chartH,
    count: d.count,
    label: d.label,
  }));

  // Area fill
  const gradient = ctx.createLinearGradient(0, padding.top, 0, h - padding.bottom);
  gradient.addColorStop(0, 'rgba(99,102,241,0.15)');
  gradient.addColorStop(1, 'rgba(99,102,241,0.01)');
  ctx.fillStyle = gradient;
  ctx.beginPath();
  ctx.moveTo(points[0].x, h - padding.bottom);
  points.forEach(p => ctx.lineTo(p.x, p.y));
  ctx.lineTo(points[points.length - 1].x, h - padding.bottom);
  ctx.closePath();
  ctx.fill();

  // Line
  ctx.strokeStyle = '#6366f1';
  ctx.lineWidth = 2.5;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.beginPath();
  points.forEach((p, i) => (i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
  ctx.stroke();

  // Dots
  points.forEach(p => {
    ctx.fillStyle = '#fff';
    ctx.beginPath();
    ctx.arc(p.x, p.y, 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#6366f1';
    ctx.lineWidth = 2;
    ctx.stroke();
  });

  // X axis labels
  ctx.fillStyle = '#94a3b8';
  ctx.font = '11px Inter, sans-serif';
  ctx.textAlign = 'center';
  points.forEach(p => {
    ctx.fillText(p.label, p.x, h - padding.bottom + 18);
  });

  // Value labels above dots
  ctx.fillStyle = '#6366f1';
  ctx.font = '600 11px Inter, sans-serif';
  points.forEach(p => {
    if (p.count > 0) {
      ctx.fillText(p.count, p.x, p.y - 10);
    }
  });
}

// ══════════════════════════════════════════
// ── POLISH: Improved Empty States ──
// ══════════════════════════════════════════

const emptyStateConfig = {
  automations: {
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M13 10V3L4 14h7v7l9-11h-7z"/></svg>',
    title: 'Nenhuma automação configurada',
    desc: 'Crie fluxos de conversa automáticos para atender seus clientes 24h.',
    cta: 'Criar automação',
    action: () => { $("flowName")?.focus(); },
  },
  catalog: {
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"/></svg>',
    title: 'Nenhum item no catálogo',
    desc: 'Adicione produtos para que o bot possa mostrar seu catálogo aos clientes.',
    cta: 'Adicionar produto',
    action: () => { $("catName")?.focus(); },
  },
  leads: {
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4-4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 00-3-3.87M16 3.13a4 4 0 010 7.75"/></svg>',
    title: 'Nenhum lead capturado ainda',
    desc: 'Configure um fluxo de captura de leads para coletar dados dos clientes automaticamente.',
    cta: 'Criar fluxo de leads',
    action: () => createQuickFlowFromPage('lead_capture'),
  },
  appointments: {
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
    title: 'Nenhum agendamento encontrado',
    desc: 'Os agendamentos aparecerão aqui quando clientes marcarem pelo bot.',
    cta: 'Criar fluxo de agendamento',
    action: () => createQuickFlowFromPage('schedule'),
  },
  coupons: {
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M20.59 13.41l-7.17 7.17a2 2 0 01-2.83 0L2 12V2h10l8.59 8.59a2 2 0 010 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>',
    title: 'Nenhum cupom configurado',
    desc: 'Crie cupons de desconto para enviar automaticamente nas conversas.',
    cta: 'Criar cupom',
    action: () => { $("cpnCode")?.focus(); },
  },
  conversations: {
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>',
    title: 'Nenhuma conversa encontrada',
    desc: 'As conversas aparecerão aqui quando clientes entrarem em contato.',
    cta: 'Testar bot',
    action: () => navigateTo('chat-test'),
  },
  templates: {
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
    title: 'Nenhuma resposta configurada',
    desc: 'Use os modelos prontos acima ou crie suas próprias respostas automáticas.',
    cta: null,
  },
};

function renderEmptyState(pageKey) {
  const config = emptyStateConfig[pageKey];
  if (!config) return '<div class="list-empty">Nenhum item encontrado.</div>';
  return `<div class="empty-state">
    <div class="empty-state-icon">${config.icon}</div>
    <div class="empty-state-title">${config.title}</div>
    <div class="empty-state-desc">${config.desc}</div>
    ${config.cta ? `<button class="btn btn-primary btn-sm empty-state-cta" data-page="${pageKey}" type="button">${config.cta}</button>` : ''}
  </div>`;
}

function bindEmptyStateCta(container, pageKey) {
  const btn = container.querySelector('.empty-state-cta');
  const config = emptyStateConfig[pageKey];
  if (btn && config?.action) {
    btn.addEventListener('click', config.action);
  }
}

// ── FAQ Accordion (Landing Page) ──

function initFaq() {
  document.querySelectorAll(".faq-question").forEach(q => {
    q.addEventListener("click", () => {
      q.closest(".faq-item").classList.toggle("open");
    });
  });
}

// ── Mobile Nav Toggle (Landing Page) ──

function toggleMobileNav() {
  const links = document.querySelector(".nav-links");
  if (links) links.classList.toggle("mobile-open");
}

// ── Blueprint Builder ──

let currentBlueprint = null;
let currentBlueprintSource = null;

async function loadBlueprints() {
  // No server data to load on page init
}

function setBlueprintImportMeta(text, type = "info") {
  const el = $("blueprintImportMeta");
  if (!el) return;
  el.textContent = text || "";
  const colors = {
    info: "var(--muted)",
    success: "var(--green,#16a34a)",
    error: "var(--red,#dc2626)",
  };
  el.style.color = colors[type] || colors.info;
}

async function generateBlueprint() {
  const niche = $("blueprintNiche").value;
  const btn = $("btnGenerateBlueprint");
  setLoading(btn, true, "Gerando...");
  try {
    const data = await fetchJson("/admin/blueprints/generate", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ niche }),
    });
    currentBlueprint = data;
    currentBlueprintSource = "generated";
    renderBlueprintPreview(data);
    $("blueprintPreview").hidden = false;
    setBlueprintImportMeta("Blueprint gerado. Revise o preview e clique em aplicar.", "success");
    showToast(
      `Blueprint gerado: ${data.summary.template_count} templates, ${data.summary.flow_count} automacoes, ${data.summary.product_count ?? 0} produtos`,
      "success",
    );
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

function renderBlueprintPreview(data) {
  $("blueprintTemplateCount").textContent = data.templates.length;
  $("blueprintFlowCount").textContent = data.flows.length;
  const products = Array.isArray(data.products) ? data.products : [];
  $("blueprintProductCount").textContent = products.length;

  $("blueprintTemplatesList").innerHTML = data.templates.map(t => `
    <div class="list-item">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>${escapeHtml(t.name)}</strong>
        <span class="badge badge-default">${escapeHtml(t.match_mode)}: "${escapeHtml(t.match_value)}"</span>
      </div>
      <div class="item-meta">${escapeHtml((t.response_text || "").substring(0, 120))}${(t.response_text || "").length > 120 ? "..." : ""}</div>
    </div>
  `).join("");

  $("blueprintFlowsList").innerHTML = data.flows.map(f => `
    <div class="list-item">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>${escapeHtml(f.name)}</strong>
        <span class="badge badge-green">${(f.steps || []).length} passos</span>
      </div>
      <div class="item-meta">${escapeHtml(f.description || "")}</div>
      <div class="item-meta" style="margin-top:4px;">Keywords: ${escapeHtml((f.trigger_keywords || []).join(", "))}</div>
    </div>
  `).join("");

  if (products.length === 0) {
    $("blueprintProductsList").innerHTML = `<div class="list-empty">Nenhum produto no blueprint.</div>`;
    return;
  }
  const previewLimit = 12;
  const shown = products.slice(0, previewLimit);
  const hiddenCount = products.length - shown.length;
  $("blueprintProductsList").innerHTML = shown.map(p => `
    <div class="list-item">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>${escapeHtml(p.name || "Produto")}</strong>
        <span class="badge badge-default">R$ ${escapeHtml(String(p.price || ""))}</span>
      </div>
      <div class="item-meta">${escapeHtml(p.category || "Sem categoria")}</div>
    </div>
  `).join("") + (hiddenCount > 0 ? `<div class="list-empty">+${hiddenCount} produto(s) no payload.</div>` : "");
}

async function applyBlueprint() {
  if (!currentBlueprint) return;
  const btn = $("btnApplyBlueprint");
  setLoading(btn, true, "Aplicando...");
  try {
    const result = await fetchJson("/admin/blueprints/apply", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({
        templates: currentBlueprint.templates,
        flows: currentBlueprint.flows,
        products: currentBlueprint.products || [],
        upsert_catalog: true,
      }),
    });
    const catalogCreated = result?.catalog?.created ?? 0;
    const catalogUpdated = result?.catalog?.updated ?? 0;
    showToast(
      `Aplicado! ${result.templates_applied} templates + ${result.flows_applied} automacoes + Catálogo C:${catalogCreated} U:${catalogUpdated}`,
      "success",
    );
    currentBlueprint = null;
    currentBlueprintSource = null;
    $("blueprintPreview").hidden = true;
    await Promise.all([loadTemplates(), loadAutomations(), loadCatalog()]);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function previewBlueprintImport() {
  const payloadText = ($("blueprintImportPayload")?.value || "").trim();
  if (!payloadText) {
    showToast("Cole um JSON para validar", "error");
    setBlueprintImportMeta("Cole um JSON para validar.", "error");
    return;
  }
  const btn = $("btnPreviewBlueprintImport");
  setLoading(btn, true, "Validando...");
  try {
    const data = await fetchJson("/admin/blueprints/import/preview", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ payload_text: payloadText }),
    });
    currentBlueprint = data;
    currentBlueprintSource = "import_preview";
    renderBlueprintPreview(data);
    $("blueprintPreview").hidden = false;
    const warnings = data.warnings || [];
    setBlueprintImportMeta(
      warnings.length
        ? `Formato detectado: ${data.detected_format}. ${warnings.length} aviso(s). Produtos: ${data.summary.product_count ?? 0}.`
        : `Formato detectado: ${data.detected_format}. Pronto para importar. Produtos: ${data.summary.product_count ?? 0}.`,
      warnings.length ? "info" : "success",
    );
    if (warnings.length) {
      showToast(`JSON validado com ${warnings.length} aviso(s)`, "warning");
    } else {
      showToast("JSON validado com sucesso", "success");
    }
  } catch (err) {
    setBlueprintImportMeta(`Falha na validacao: ${err.message}`, "error");
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

async function applyBlueprintImport() {
  const payloadText = ($("blueprintImportPayload")?.value || "").trim();
  if (!payloadText) {
    showToast("Cole um JSON para importar", "error");
    setBlueprintImportMeta("Cole um JSON para importar.", "error");
    return;
  }
  const btn = $("btnApplyBlueprintImport");
  setLoading(btn, true, "Importando...");
  try {
    const result = await fetchJson("/admin/blueprints/import/apply", {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({
        payload_text: payloadText,
        upsert_flows: $("blueprintImportUpsertFlows")?.checked ?? true,
        activate_flows: $("blueprintImportActivateFlows")?.checked ?? true,
        upsert_catalog: $("blueprintImportUpsertCatalog")?.checked ?? true,
      }),
    });
    const tplCreated = result?.templates?.created ?? 0;
    const tplUpdated = result?.templates?.updated ?? 0;
    const flowCreated = result?.flows?.created ?? 0;
    const flowUpdated = result?.flows?.updated ?? 0;
    const catalogCreated = result?.catalog?.created ?? 0;
    const catalogUpdated = result?.catalog?.updated ?? 0;
    showToast(
      `Importado! Templates C:${tplCreated} U:${tplUpdated} | Fluxos C:${flowCreated} U:${flowUpdated} | Catálogo C:${catalogCreated} U:${catalogUpdated}`,
      "success",
    );
    setBlueprintImportMeta("Importacao concluida com sucesso.", "success");
    currentBlueprint = null;
    currentBlueprintSource = null;
    $("blueprintPreview").hidden = true;
    await Promise.all([loadTemplates(), loadAutomations(), loadCatalog()]);
  } catch (err) {
    setBlueprintImportMeta(`Falha na importacao: ${err.message}`, "error");
    showToast(err.message, "error");
  } finally {
    setLoading(btn, false);
  }
}

function discardBlueprint() {
  currentBlueprint = null;
  currentBlueprintSource = null;
  $("blueprintPreview").hidden = true;
  setBlueprintImportMeta("", "info");
  showToast("Blueprint descartado", "info");
}

// ── Event Binding ──

function bind() {
  // Login
  $("btnLogin").addEventListener("click", () => login().catch(() => {}));
  loginPassword.addEventListener("keydown", (e) => {
    if (e.key === "Enter") login().catch(() => {});
  });
  loginEmail.addEventListener("keydown", (e) => {
    if (e.key === "Enter") loginPassword.focus();
  });

  // Logout
  $("btnLogout").addEventListener("click", logout);

  // Sidebar nav
  document.querySelectorAll(".nav-item[data-page]").forEach((item) => {
    item.addEventListener("click", () => navigateTo(item.dataset.page));
  });

  // Mobile sidebar
  $("burgerBtn").addEventListener("click", openSidebar);
  sidebarOverlay.addEventListener("click", closeSidebar);

  // Health
  $("btnHealth").addEventListener("click", () => checkHealth().catch(() => {}));

  // Templates
  $("btnCreateTemplate").addEventListener("click", () => createTemplate().catch(() => {}));
  $("btnLoadTemplates").addEventListener("click", () => loadTemplates().catch(() => {}));
  if ($("tplSelectAll")) {
    $("tplSelectAll").addEventListener("change", () => {
      const checked = $("tplSelectAll").checked;
      if (checked) {
        loadedTemplatesCache.forEach((t) => selectedTemplateIds.add(t.id));
      } else {
        loadedTemplatesCache.forEach((t) => selectedTemplateIds.delete(t.id));
      }
      loadTemplates().catch(() => {});
    });
  }
  if ($("btnDeleteSelectedTemplates")) {
    $("btnDeleteSelectedTemplates").addEventListener("click", () => deleteSelectedTemplates().catch(() => {}));
  }
  if ($("btnCancelTemplateEdit")) {
    $("btnCancelTemplateEdit").addEventListener("click", () => {
      clearTemplateForm();
      updateChatPreview();
      showToast("Edição cancelada", "info");
    });
  }

  // Chat preview listeners
  const tplResponse = $("tplResponse");
  const tplMatchValue = $("tplMatchValue");
  if (tplResponse) tplResponse.addEventListener("input", updateChatPreview);
  if (tplMatchValue) tplMatchValue.addEventListener("input", updateChatPreview);

  // Webhooks
  $("btnSendWebhook").addEventListener("click", () => sendWebhook().catch(() => {}));
  $("btnCopyWebhook").addEventListener("click", () => copyWebhookPayload().catch(() => {}));
  $("whPreset").addEventListener("change", (e) => {
    const text = webhookPresets[e.target.value] || "";
    $("whText").value = text;
  });

  // Conversations
  $("btnLoadConversations").addEventListener("click", () => loadConversations().catch(() => {}));
  $("btnExportCsv").addEventListener("click", () => exportCsv().catch(() => {}));
  $("btnExportCsvHome").addEventListener("click", () => exportCsv().catch(() => {}));

  // Settings
  $("btnSaveSettings").addEventListener("click", () => saveSettings().catch(() => {}));
  if ($("btnUpdateProfile")) $("btnUpdateProfile").addEventListener("click", () => updateProfile().catch(() => {}));
  if ($("btnChangePassword")) $("btnChangePassword").addEventListener("click", () => changePassword().catch(() => {}));
  if ($("btnAdminModeSetup")) $("btnAdminModeSetup").addEventListener("click", () => setupAdminMode().catch(() => {}));
  if ($("btnAdminModeUnlock")) $("btnAdminModeUnlock").addEventListener("click", () => unlockAdminMode().catch(() => {}));
  if ($("btnAdminModeLock")) $("btnAdminModeLock").addEventListener("click", () => lockAdminMode().catch(() => {}));
  if ($("btnAdminH7MonitorRefresh")) $("btnAdminH7MonitorRefresh").addEventListener("click", () => loadAdminH7MonitorStatus().catch(() => {}));
  if ($("btnCloseAdminAccess")) $("btnCloseAdminAccess").addEventListener("click", closeAdminAccessModal);
  if ($("adminAccessOverlay")) {
    $("adminAccessOverlay").addEventListener("click", (e) => {
      if (e.target === $("adminAccessOverlay")) closeAdminAccessModal();
    });
  }
  document.addEventListener("keydown", handleSettingsSecretShortcut);
  if ($("settingsTitle")) {
    $("settingsTitle").addEventListener("dblclick", () => {
      if (currentPage === "settings") openAdminAccessModal();
    });
  }
  if ($("btnUpgradePlan")) $("btnUpgradePlan").addEventListener("click", () => {
    const user = getCurrentUser();
    const nextPlan = (user && user.plan === "starter") ? "pro" : "business";
    redirectToCheckout(nextPlan).catch(() => {});
  });
  if ($("btnManageBilling")) $("btnManageBilling").addEventListener("click", () => redirectToPortal().catch(() => {}));

  // Chat Simulator
  if ($("btnChatSend")) $("btnChatSend").addEventListener("click", () => {
    const text = $("chatInput").value.trim();
    if (text) sendChatMessage(text).catch(() => {});
  });
  if ($("chatInput")) $("chatInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      const text = e.target.value.trim();
      if (text) sendChatMessage(text).catch(() => {});
    }
  });
  if ($("btnChatReset")) $("btnChatReset").addEventListener("click", () => resetChatSimulator().catch(() => {}));

  // Signup
  if ($("btnSignup")) $("btnSignup").addEventListener("click", () => signup().catch(() => {}));
  if (signupPasswordConfirm) signupPasswordConfirm.addEventListener("keydown", (e) => {
    if (e.key === "Enter") signup().catch(() => {});
  });

  // Drawer
  $("btnCloseDrawer").addEventListener("click", closeDrawer);
  $("btnSendManual").addEventListener("click", () => sendManualMessage().catch(() => {}));
  $("btnHandoff").addEventListener("click", () => setConversationHandoff("handoff").catch(() => {}));
  $("btnResume").addEventListener("click", () => setConversationHandoff("resume").catch(() => {}));

  // Automations
  $("btnSaveFlow").addEventListener("click", () => saveAutomation().catch(() => {}));
  $("btnCancelFlow").addEventListener("click", clearAutomationForm);
  $("btnAddStep").addEventListener("click", addFlowStep);
  if ($("btnMigrateCatalogLegacy")) $("btnMigrateCatalogLegacy").addEventListener("click", () => migrateLegacyCatalogFlows().catch(() => {}));
  document.querySelectorAll("#automationPresetsGrid .preset-btn").forEach(btn => {
    btn.addEventListener("click", () => loadPresetAutomation(btn.dataset.preset));
  });

  // Step Editor Modal
  $("btnCloseStepEditor").addEventListener("click", closeStepEditor);
  $("btnSaveStep").addEventListener("click", saveStepFromEditor);
  $("btnBackToTypes").addEventListener("click", () => {
    $("stepTypeSelector").hidden = false;
    $("stepConfigForm").hidden = true;
  });
  $("stepEditorOverlay").addEventListener("click", (e) => {
    if (e.target === $("stepEditorOverlay")) closeStepEditor();
  });
  document.querySelectorAll(".step-type-card").forEach(card => {
    card.addEventListener("click", () => selectStepType(card.dataset.type));
  });

  // Blueprints
  if ($("btnGenerateBlueprint")) $("btnGenerateBlueprint").addEventListener("click", () => generateBlueprint().catch(() => {}));
  if ($("btnApplyBlueprint")) $("btnApplyBlueprint").addEventListener("click", () => applyBlueprint().catch(() => {}));
  if ($("btnDiscardBlueprint")) $("btnDiscardBlueprint").addEventListener("click", discardBlueprint);
  if ($("btnPreviewBlueprintImport")) $("btnPreviewBlueprintImport").addEventListener("click", () => previewBlueprintImport().catch(() => {}));
  if ($("btnApplyBlueprintImport")) $("btnApplyBlueprintImport").addEventListener("click", () => applyBlueprintImport().catch(() => {}));

  // Catalog
  $("btnSaveCatalog").addEventListener("click", () => saveCatalogItem().catch(() => {}));
  $("btnCancelCatalog").addEventListener("click", clearCatalogForm);
  if ($("btnSyncH7Catalog")) $("btnSyncH7Catalog").addEventListener("click", () => syncCatalogH7().catch(() => {}));
  if ($("btnPurgeCatalog")) $("btnPurgeCatalog").addEventListener("click", () => purgeCatalogAll().catch(() => {}));
  if ($("btnCatalogFilterAll")) $("btnCatalogFilterAll").addEventListener("click", () => { catalogFilterMode = "all"; loadCatalog().catch(() => {}); });
  if ($("btnCatalogFilterPromo")) $("btnCatalogFilterPromo").addEventListener("click", () => { catalogFilterMode = "promo"; loadCatalog().catch(() => {}); });
  if ($("btnDeleteSelectedCatalog")) $("btnDeleteSelectedCatalog").addEventListener("click", () => deleteSelectedCatalogItems().catch(() => {}));
  if ($("catSelectAll")) {
    $("catSelectAll").addEventListener("change", () => {
      const currentData = catalogFilterMode === "promo" ? catalogPromoCache : loadedCatalogCache;
      if ($("catSelectAll").checked) currentData.forEach((item) => selectedCatalogIds.add(item.id));
      else currentData.forEach((item) => selectedCatalogIds.delete(item.id));
      renderCatalogList(currentData);
    });
  }

  // Leads
  if ($("btnLoadLeads")) $("btnLoadLeads").addEventListener("click", () => loadLeads().catch(() => {}));
  if ($("btnExportLeadsCsv")) $("btnExportLeadsCsv").addEventListener("click", () => exportLeadsCsv().catch(() => {}));
  if ($("leadsChannel")) $("leadsChannel").addEventListener("change", () => loadLeads().catch(() => {}));
  if ($("btnCreateLeadFlow")) $("btnCreateLeadFlow").addEventListener("click", () => createQuickFlowFromPage("lead_capture").catch(() => {}));

  // Appointments
  $("btnSaveAppointment").addEventListener("click", () => saveAppointment().catch(() => {}));
  $("btnCancelAppointment").addEventListener("click", clearAppointmentForm);
  if ($("aptStatusFilter")) $("aptStatusFilter").addEventListener("change", () => loadAppointments().catch(() => {}));
  if ($("btnCreateScheduleFlow")) $("btnCreateScheduleFlow").addEventListener("click", () => createQuickFlowFromPage("schedule").catch(() => {}));

  // Coupons
  $("btnSaveCoupon").addEventListener("click", () => saveCoupon().catch(() => {}));
  $("btnCancelCoupon").addEventListener("click", clearCouponForm);
  if ($("btnCreateCouponFlow")) $("btnCreateCouponFlow").addEventListener("click", () => createQuickFlowFromPage("coupon").catch(() => {}));

  // Close drawer/modal on Escape
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if ($("adminAccessOverlay") && !$("adminAccessOverlay").hidden) {
        closeAdminAccessModal();
      } else if (!$("stepEditorOverlay").hidden) {
        closeStepEditor();
      } else if (!drawer.hidden) {
        closeDrawer();
      }
    }
  });

  // FAQ accordion for landing page
  initFaq();

  // QR Code modal
  if ($("btnCloseQrCode")) $("btnCloseQrCode").addEventListener("click", closeQrCodeModal);
  if ($("qrCodeOverlay")) $("qrCodeOverlay").addEventListener("click", (e) => {
    if (e.target === $("qrCodeOverlay")) closeQrCodeModal();
  });
}

// ── Bootstrap ──

async function bootstrap() {
  renderPresets();
  renderFlowSteps();

  await loadSettings();
  const startupLoads = [loadHomeStats()];
  if (adminModeUnlocked) startupLoads.push(loadTemplates());
  await Promise.all(startupLoads);

  // Also run onboarding and recent conversations after initial load
  updateOnboarding();
  loadRecentConversations();
  startChannelStatusPolling();
}

// ── Init ──

bind();

// Always init landing page animations (even if going to dashboard, user might log out)
initScrollAnimations();
initCounterAnimations();

if (isLoggedIn()) {
  showDashboard();
  bootstrap().catch(() => {});
} else {
  showLandingPage();
}

// Expose navigation functions for onclick handlers
window.showLoginPage = showLoginPage;
window.showLandingPage = showLandingPage;
window.showSignupPage = showSignupPage;
window.showTermsPage = showTermsPage;
window.showPrivacyPage = showPrivacyPage;
window.navigateTo = navigateTo;
window.toggleMobileNav = toggleMobileNav;
window.connectWhatsApp = connectWhatsApp;
window.disconnectWhatsApp = disconnectWhatsApp;
