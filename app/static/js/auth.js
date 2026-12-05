/* auth.js — Optional Passenger Login/Register & Paid Pro Subscription for AI Voice Chatbot */

function getAuthHeaders(extra = {}) {
  const headers = { ...extra };
  if (authToken) headers['Authorization'] = `Bearer ${authToken}`;
  return headers;
}

async function refreshEntitlement() {
  try {
    const res = await fetch('/api/subscriptions/entitlement', { headers: getAuthHeaders() });
    if (!res.ok) return;
    currentEntitlement = await res.json();
    updateAuthAndPlanUi();
  } catch (e) {}
}

function updateAuthAndPlanUi() {
  const ent = currentEntitlement;
  const topBtnLabel = document.getElementById('top-auth-label');
  const topDot = document.getElementById('top-auth-dot');
  const topUpgradeBtn = document.getElementById('top-upgrade-btn');
  const topPlanBadge = document.getElementById('top-plan-badge');
  const homePlanPill = document.getElementById('home-ai-plan-pill');
  const vcBadge = document.getElementById('vc-entitlement-badge');
  const vcUpgradeBtn = document.getElementById('vc-upgrade-btn');
  const vcPaywall = document.getElementById('vc-paywall-banner');
  const railAiPlanBar = document.getElementById('rail-ai-plan-bar');
  const railAiLimitBadge = document.getElementById('rail-ai-limit-badge');
  const railAiUpgradeBtn = document.getElementById('rail-ai-upgrade-btn');
  const railAiPaywall = document.getElementById('rail-ai-paywall-banner');

  if (!ent) return;

  const isPro = ent.plan === 'pro';
  const topProBadge = document.getElementById('top-auth-pro-badge');
  if (ent.authenticated && ent.user) {
    if (topBtnLabel) topBtnLabel.textContent = isPro ? ent.user.email : ent.user.name;
    if (topProBadge) topProBadge.classList.toggle('hidden', !isPro);
    if (topDot) topDot.className = isPro ? 'w-2 h-2 rounded-full bg-amber-400 shrink-0' : 'w-2 h-2 rounded-full bg-emerald-400 shrink-0';
    saveBrowserEmailAccount(ent.user.email, ent.user.name, ent.user.auth_provider || 'email', ent.user.plan || 'free');
  } else {
    if (topBtnLabel) topBtnLabel.textContent = 'Sign In';
    if (topProBadge) topProBadge.classList.add('hidden');
    if (topDot) topDot.className = 'w-2 h-2 rounded-full bg-slate-400 shrink-0';
  }

  if (isPro) {
    if (topPlanBadge) {
      topPlanBadge.textContent = 'PRO ✨';
      topPlanBadge.className = 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30';
    }
    if (topUpgradeBtn) topUpgradeBtn.classList.add('hidden');
    if (homePlanPill) homePlanPill.textContent = 'PRO Active ✨ Unlimited AI Voice';
    if (vcBadge) {
      vcBadge.textContent = 'PRO • Unlimited';
      vcBadge.className = 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30';
    }
    if (vcUpgradeBtn) vcUpgradeBtn.classList.add('hidden');
    if (vcPaywall) vcPaywall.classList.add('hidden');
    if (railAiPlanBar) {
      railAiPlanBar.className = 'flex items-center justify-between gap-2 px-3 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-[11px]';
    }
    if (railAiLimitBadge) {
      railAiLimitBadge.className = 'font-bold text-emerald-700 dark:text-emerald-300 truncate';
      railAiLimitBadge.textContent = 'PRO ✨ • Unlimited Voice Queries';
    }
    if (railAiUpgradeBtn) railAiUpgradeBtn.classList.add('hidden');
    if (railAiPaywall) railAiPaywall.classList.add('hidden');
  } else {
    const rem = ent.ai_queries_remaining ?? 0;
    const lim = ent.ai_queries_limit ?? 3;
    const used = ent.ai_queries_used ?? Math.max(0, lim - rem);
    if (topPlanBadge) {
      topPlanBadge.textContent = `${rem}/${lim} AI Free`;
      topPlanBadge.className = 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30';
    }
    if (topUpgradeBtn) topUpgradeBtn.classList.remove('hidden');
    if (homePlanPill) homePlanPill.textContent = `${rem}/${lim} Free AI Trial Left • Pro ₹149/mo`;
    if (vcBadge) {
      vcBadge.textContent = `Free Trial: ${rem}/${lim} left`;
      vcBadge.className = 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30';
    }
    if (vcUpgradeBtn) vcUpgradeBtn.classList.remove('hidden');
    if (vcPaywall) vcPaywall.classList.toggle('hidden', ent.ai_voice_allowed);
    if (railAiPlanBar) {
      railAiPlanBar.className = rem > 0
        ? 'flex items-center justify-between gap-2 px-3 py-1.5 rounded-xl bg-amber-500/10 border border-amber-500/25 text-[11px]'
        : 'flex items-center justify-between gap-2 px-3 py-1.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-[11px]';
    }
    if (railAiLimitBadge) {
      railAiLimitBadge.className = rem > 0
        ? 'font-bold text-amber-800 dark:text-amber-200 truncate'
        : 'font-bold text-rose-700 dark:text-rose-300 truncate';
      railAiLimitBadge.textContent = rem > 0
        ? `Free Trial: ${rem}/${lim} left (${used} used)`
        : `Limit Reached: 0/${lim} left`;
    }
    if (railAiUpgradeBtn) railAiUpgradeBtn.classList.remove('hidden');
    if (railAiPaywall) railAiPaywall.classList.toggle('hidden', ent.ai_voice_allowed);
  }
  if (typeof updateWakeAlarmIndicators === 'function') updateWakeAlarmIndicators();
  if (typeof renderBookedTicketsList === 'function') renderBookedTicketsList();
}

function openAuthOrAccountModal() {
  const formView = document.getElementById('auth-form-view');
  const acctView = document.getElementById('auth-account-view');
  const googlePicker = document.getElementById('google-account-picker');
  document.getElementById('auth-error-text').classList.add('hidden');
  document.getElementById('google-picker-error')?.classList.add('hidden');
  googlePicker?.classList.add('hidden');

  if (currentEntitlement && currentEntitlement.authenticated && currentEntitlement.user) {
    const u = currentEntitlement.user;
    document.getElementById('auth-modal-title').textContent = 'Your RailSaathi Account';
    document.getElementById('acct-name').textContent = u.name;
    document.getElementById('acct-email').textContent = u.email;
    const emailProBadge = document.getElementById('acct-email-pro-badge');
    if (emailProBadge) emailProBadge.classList.toggle('hidden', u.plan !== 'pro');
    const providerPill = document.getElementById('acct-provider-pill');
    if (providerPill) {
      providerPill.classList.toggle('hidden', u.auth_provider !== 'google');
    }
    document.getElementById('acct-plan-pill').textContent = u.plan === 'pro' ? 'PRO SUBSCRIPTION' : 'FREE PASSENGER';
    document.getElementById('acct-expiry').textContent = u.subscription_expires_at ? `Valid until ${u.subscription_expires_at.slice(0, 10)}` : '';
    formView.classList.add('hidden');
    acctView.classList.remove('hidden');
  } else {
    setAuthTab('login');
    formView.classList.remove('hidden');
    acctView.classList.add('hidden');
  }
  showPage('auth', { pushHash: false });
}

function closeAuthModal() {
  pendingCheckoutPlan = null;
  if (typeof returnFromPanelPage === 'function') {
    returnFromPanelPage();
  } else {
    document.getElementById('auth-modal')?.classList.add('hidden');
  }
}

function setAuthTab(tab) {
  authModalTab = tab;
  const isReg = tab === 'register';
  document.getElementById('auth-modal-title').textContent = isReg ? 'Create Passenger Account' : 'Sign In to RailSaathi';
  document.getElementById('auth-name-wrap').classList.toggle('hidden', !isReg);
  document.getElementById('auth-submit-btn').textContent = isReg ? 'Create Account' : 'Sign In';
  document.getElementById('auth-tab-login').className = !isReg
    ? 'py-2 rounded-lg font-semibold bg-sky-600 text-white'
    : 'py-2 rounded-lg font-medium text-slate-600 dark:text-slate-400';
  document.getElementById('auth-tab-register').className = isReg
    ? 'py-2 rounded-lg font-semibold bg-sky-600 text-white'
    : 'py-2 rounded-lg font-medium text-slate-600 dark:text-slate-400';
  document.getElementById('auth-error-text').classList.add('hidden');
}

async function submitAuthForm() {
  const email = document.getElementById('auth-email').value.trim();
  const password = document.getElementById('auth-password').value;
  const name = document.getElementById('auth-name').value.trim();
  const errEl = document.getElementById('auth-error-text');
  errEl.classList.add('hidden');

  const endpoint = authModalTab === 'register' ? '/api/auth/register' : '/api/auth/login';
  const body = authModalTab === 'register' ? { name, email, password } : { email, password };

  try {
    const res = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      const msg = data.error || (Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail) || 'Authentication failed';
      errEl.textContent = msg;
      errEl.classList.remove('hidden');
      return;
    }
    authToken = data.access_token;
    try { localStorage.setItem(AUTH_TOKEN_KEY, authToken); } catch (e) {}
    if (data.user) saveBrowserEmailAccount(data.user.email, data.user.name, data.user.auth_provider || 'email');
    await refreshEntitlement();
    const planToActivate = pendingCheckoutPlan;
    closeAuthModal();
    if (planToActivate) await activateProPlan(planToActivate);
  } catch (err) {
    errEl.textContent = `Network error: ${err.message}`;
    errEl.classList.remove('hidden');
  }
}

// ---------------------------------------------------------------------------
// Google Sign-In & Multi-Email Account Chooser
// ---------------------------------------------------------------------------
let googleAuthConfigCache = null;
let googleTokenClientInstance = null;

async function preloadGoogleAuthConfig() {
  try {
    const res = await fetch('/api/auth/google/config');
    if (!res.ok) return null;
    googleAuthConfigCache = await res.json();
    if (googleAuthConfigCache.oauth_configured && googleAuthConfigCache.google_client_id) {
      _loadGoogleGsiScript().then(() => _ensureGoogleTokenClient(googleAuthConfigCache.google_client_id)).catch(() => {});
    }
    return googleAuthConfigCache;
  } catch (e) {
    return null;
  }
}

function _ensureGoogleTokenClient(clientId) {
  if (!clientId || !window.google?.accounts?.oauth2) return null;
  if (googleTokenClientInstance) return googleTokenClientInstance;
  googleTokenClientInstance = window.google.accounts.oauth2.initTokenClient({
    client_id: clientId,
    scope: 'openid email profile',
    prompt: 'select_account',
    callback: async (tokenResponse) => {
      const errEl = document.getElementById('google-picker-error');
      if (tokenResponse?.error || !tokenResponse?.access_token) {
        if (errEl) {
          errEl.textContent = tokenResponse?.error_description || 'Google sign-in was cancelled.';
          errEl.classList.remove('hidden');
        }
        return;
      }
      await _completeGoogleLogin({ access_token: tokenResponse.access_token });
    },
  });
  return googleTokenClientInstance;
}

function getSavedBrowserEmailAccounts() {
  try {
    const raw = localStorage.getItem(GOOGLE_ACCOUNTS_KEY);
    const parsed = JSON.parse(raw || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch (e) {
    return [];
  }
}

function getDismissedBrowserEmails() {
  try {
    const raw = localStorage.getItem(GOOGLE_DISMISSED_EMAILS_KEY);
    const parsed = JSON.parse(raw || '[]');
    return new Set(Array.isArray(parsed) ? parsed.map((e) => String(e).toLowerCase()) : []);
  } catch (e) {
    return new Set();
  }
}

function dismissBrowserEmail(email) {
  const norm = (email || '').trim().toLowerCase();
  if (!norm) return;
  const set = getDismissedBrowserEmails();
  set.add(norm);
  try {
    localStorage.setItem(GOOGLE_DISMISSED_EMAILS_KEY, JSON.stringify(Array.from(set)));
  } catch (e) {}
}

function undismissBrowserEmail(email) {
  const norm = (email || '').trim().toLowerCase();
  if (!norm) return;
  const set = getDismissedBrowserEmails();
  if (set.delete(norm)) {
    try {
      localStorage.setItem(GOOGLE_DISMISSED_EMAILS_KEY, JSON.stringify(Array.from(set)));
    } catch (e) {}
  }
}

function saveBrowserEmailAccount(email, name, authProvider = 'google', plan = 'free') {
  const norm = (email || '').trim().toLowerCase();
  if (!norm || !norm.includes('@')) return;
  undismissBrowserEmail(norm);
  const existing = getSavedBrowserEmailAccounts().find((a) => (a.email || '').toLowerCase() === norm);
  const list = getSavedBrowserEmailAccounts().filter((a) => (a.email || '').toLowerCase() !== norm);
  list.unshift({
    email: norm,
    name: (name || '').trim() || existing?.name || norm.split('@')[0],
    auth_provider: authProvider || existing?.auth_provider || 'google',
    plan: plan || existing?.plan || 'free',
  });
  try {
    localStorage.setItem(GOOGLE_ACCOUNTS_KEY, JSON.stringify(list.slice(0, 20)));
  } catch (e) {}
}

function _loadGoogleGsiScript() {
  if (window.google?.accounts?.oauth2) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const existing = document.querySelector('script[data-google-gsi="1"]');
    if (existing) {
      existing.addEventListener('load', resolve, { once: true });
      existing.addEventListener('error', () => reject(new Error('Failed to load Google Sign-In script.')), { once: true });
      return;
    }
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client';
    script.async = true;
    script.defer = true;
    script.dataset.googleGsi = '1';
    script.onload = resolve;
    script.onerror = () => reject(new Error('Could not reach Google Sign-In script.'));
    document.head.appendChild(script);
  });
}

async function startGoogleSignIn() {
  const formView = document.getElementById('auth-form-view');
  const acctView = document.getElementById('auth-account-view');
  const picker = document.getElementById('google-account-picker');
  const listEl = document.getElementById('google-accounts-list');
  const oauthWrap = document.getElementById('google-oauth-trigger-wrap');
  const devNotice = document.getElementById('google-dev-notice');
  const customWrap = document.getElementById('google-custom-email-wrap');
  const errEl = document.getElementById('google-picker-error');

  if (errEl) errEl.classList.add('hidden');
  clearSelectedGoogleAccount();
  document.getElementById('auth-modal-title').textContent = 'Continue with Google';
  formView?.classList.add('hidden');
  acctView?.classList.add('hidden');
  picker?.classList.remove('hidden');

  // Trigger native Google Account Chooser SYNCHRONOUSLY if already preloaded (prevents browser popup block)
  if (googleAuthConfigCache?.oauth_configured && googleAuthConfigCache?.google_client_id) {
    const tc = _ensureGoogleTokenClient(googleAuthConfigCache.google_client_id);
    if (tc) {
      tc.requestAccessToken({ prompt: 'select_account' });
    }
  }

  if (listEl) {
    listEl.innerHTML = '<div class="text-xs text-slate-500 py-4 text-center">Loading available email accounts...</div>';
  }

  const cfg = (await preloadGoogleAuthConfig()) || {
    oauth_configured: false,
    google_client_id: null,
    dev_chooser_enabled: true,
    accounts: [],
  };

  if (oauthWrap) oauthWrap.classList.toggle('hidden', !cfg.oauth_configured);
  if (devNotice) devNotice.classList.toggle('hidden', cfg.oauth_configured);
  if (customWrap) customWrap.classList.toggle('hidden', cfg.oauth_configured && !cfg.dev_chooser_enabled);

  renderGoogleAccountsList(cfg);
}

function renderGoogleAccountsList(cfg = googleAuthConfigCache || { oauth_configured: false, accounts: [] }) {
  const listEl = document.getElementById('google-accounts-list');
  if (!listEl) return;

  const dismissed = getDismissedBrowserEmails();
  // Merge backend user accounts (in dev mode) + all emails saved in this browser
  const mergedMap = new Map();
  (cfg.accounts || []).forEach((a) => {
    const em = (a.email || '').trim().toLowerCase();
    if (em && !dismissed.has(em)) {
      mergedMap.set(em, { email: em, name: a.name || em.split('@')[0], auth_provider: a.auth_provider || 'email', plan: a.plan || 'free' });
    }
  });
  getSavedBrowserEmailAccounts().forEach((a) => {
    const em = (a.email || '').trim().toLowerCase();
    if (em && !dismissed.has(em) && !mergedMap.has(em)) {
      mergedMap.set(em, { email: em, name: a.name || em.split('@')[0], auth_provider: a.auth_provider || 'google', plan: a.plan || 'free' });
    }
  });

  const allAccounts = Array.from(mergedMap.values());
  if (!allAccounts.length) {
    listEl.innerHTML = cfg.oauth_configured
      ? '<div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs text-slate-500 text-center">Click "Open Google Account Chooser" above to choose from your signed-in Google emails.</div>'
      : '<div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs text-slate-500 text-center">No previously signed-in emails yet. Enter your working Google email and password below.</div>';
    return;
  }

  listEl.innerHTML = allAccounts.map((acc) => {
    const initials = (acc.name || acc.email || 'U').trim().slice(0, 2).toUpperCase();
    const isCurrent = currentEntitlement?.user?.email?.toLowerCase() === acc.email;
    const proTag = acc.plan === 'pro'
      ? '<span class="ml-1 px-1.5 py-0.5 rounded bg-amber-500 text-slate-950 text-[9px] font-black uppercase tracking-wider">PRO</span>'
      : '';
    return `
      <div class="w-full p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border ${isCurrent ? 'border-emerald-500/60' : 'border-slate-200 dark:border-slate-800 hover:border-sky-500/50'} flex items-center justify-between gap-2 transition">
        <button type="button" data-email="${escapeHtml(acc.email)}" data-name="${escapeHtml(acc.name)}" onclick="signInWithGoogleButton(this)"
          class="flex-1 text-left flex items-center gap-3 min-w-0 focus:outline-none">
          <div class="w-9 h-9 rounded-full bg-gradient-to-br from-sky-500 to-indigo-600 text-white font-bold text-xs flex items-center justify-center shrink-0">
            ${escapeHtml(initials)}
          </div>
          <div class="min-w-0">
            <div class="font-bold text-xs text-slate-900 dark:text-white truncate">${escapeHtml(acc.name)}</div>
            <div class="text-[11px] text-slate-500 dark:text-slate-400 truncate flex items-center flex-wrap gap-1">
              <span>${escapeHtml(acc.email)}</span>${proTag}
            </div>
          </div>
        </button>
        <div class="shrink-0 flex items-center gap-1.5">
          <button type="button" data-email="${escapeHtml(acc.email)}" data-name="${escapeHtml(acc.name)}" onclick="signInWithGoogleButton(this)"
            class="px-2.5 py-1 rounded-lg text-[10px] font-semibold transition ${isCurrent ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : 'bg-sky-600 hover:bg-sky-500 text-white'}">
            ${isCurrent ? 'Signed In' : 'Use →'}
          </button>
          <button type="button" data-email="${escapeHtml(acc.email)}" onclick="removeSavedGoogleEmail(this)" title="Remove email from saved list" aria-label="Remove ${escapeHtml(acc.email)}"
            class="px-2 py-1 rounded-lg text-[10px] font-semibold bg-rose-500/15 hover:bg-rose-500/25 text-rose-700 dark:text-rose-300 border border-rose-500/30 transition">
            Remove
          </button>
        </div>
      </div>
    `;
  }).join('');
}

function removeSavedGoogleEmail(btn) {
  const email = (btn?.dataset?.email || '').trim().toLowerCase();
  if (!email) return;
  try {
    const remaining = getSavedBrowserEmailAccounts().filter((a) => (a.email || '').toLowerCase() !== email);
    localStorage.setItem(GOOGLE_ACCOUNTS_KEY, JSON.stringify(remaining));
  } catch (e) {}
  dismissBrowserEmail(email);
  if (selectedLocalGoogleAccount?.email?.toLowerCase() === email) {
    clearSelectedGoogleAccount();
  }
  renderGoogleAccountsList();
}

function cancelGoogleAccountPicker() {
  document.getElementById('google-account-picker')?.classList.add('hidden');
  document.getElementById('google-picker-error')?.classList.add('hidden');
  if (currentEntitlement?.authenticated && currentEntitlement?.user) {
    document.getElementById('auth-modal-title').textContent = 'Your RailSaathi Account';
    document.getElementById('auth-account-view')?.classList.remove('hidden');
  } else {
    setAuthTab(authModalTab || 'login');
    document.getElementById('auth-form-view')?.classList.remove('hidden');
  }
}

async function triggerGoogleOAuthSelectAccount() {
  const errEl = document.getElementById('google-picker-error');
  const clientId = googleAuthConfigCache?.google_client_id;
  if (!clientId) return;
  try {
    await _loadGoogleGsiScript();
    const tokenClient = _ensureGoogleTokenClient(clientId);
    if (tokenClient) tokenClient.requestAccessToken({ prompt: 'select_account' });
  } catch (err) {
    if (errEl) {
      errEl.textContent = err.message;
      errEl.classList.remove('hidden');
    }
  }
}

let selectedLocalGoogleAccount = null;

function clearSelectedGoogleAccount() {
  selectedLocalGoogleAccount = null;
  document.getElementById('google-selected-account-form')?.classList.add('hidden');
  const pwEl = document.getElementById('google-selected-password');
  if (pwEl) pwEl.value = '';
}

function signInWithGoogleButton(btn) {
  const email = btn?.dataset?.email || '';
  const name = btn?.dataset?.name || '';
  return signInWithGoogleEmail(email, name);
}

async function signInWithGoogleEmail(email, name) {
  if (googleAuthConfigCache?.oauth_configured && !googleAuthConfigCache?.dev_chooser_enabled) {
    await triggerGoogleOAuthSelectAccount();
    return;
  }
  selectedLocalGoogleAccount = { email, name };
  const label = document.getElementById('google-selected-email-label');
  if (label) label.textContent = email;
  document.getElementById('google-picker-error')?.classList.add('hidden');
  document.getElementById('google-selected-account-form')?.classList.remove('hidden');
  document.getElementById('google-selected-password')?.focus();
}

async function submitSelectedGooglePassword() {
  const errEl = document.getElementById('google-picker-error');
  if (!selectedLocalGoogleAccount?.email) return;
  const password = document.getElementById('google-selected-password')?.value || '';
  if (password.length < 6) {
    if (errEl) {
      errEl.textContent = 'Please enter your password (at least 6 characters).';
      errEl.classList.remove('hidden');
    }
    return;
  }
  await _completeGoogleLogin({
    email: selectedLocalGoogleAccount.email,
    name: selectedLocalGoogleAccount.name,
    password,
  });
}

async function submitCustomGoogleEmail() {
  const emailEl = document.getElementById('google-custom-email');
  const pwEl = document.getElementById('google-custom-password');
  const nameEl = document.getElementById('google-custom-name');
  const email = (emailEl?.value || '').trim();
  const password = pwEl?.value || '';
  const name = (nameEl?.value || '').trim();
  const errEl = document.getElementById('google-picker-error');
  if (!email || !email.includes('@') || !email.split('@')[1]?.includes('.')) {
    if (errEl) {
      errEl.textContent = 'Please enter a valid Google email address (e.g. yourname@gmail.com).';
      errEl.classList.remove('hidden');
    }
    return;
  }
  if (!password || password.length < 6) {
    if (errEl) {
      errEl.textContent = 'Please enter a password (at least 6 characters) after your email.';
      errEl.classList.remove('hidden');
    }
    pwEl?.focus();
    return;
  }
  await _completeGoogleLogin({ email, password, name });
}

async function _completeGoogleLogin(payload) {
  const errEl = document.getElementById('google-picker-error');
  if (errEl) errEl.classList.add('hidden');
  try {
    const res = await fetch('/api/auth/google', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      const msg = data.error || (Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail) || 'Google Sign-In failed.';
      if (errEl) {
        errEl.textContent = msg;
        errEl.classList.remove('hidden');
      }
      return;
    }
    authToken = data.access_token;
    try { localStorage.setItem(AUTH_TOKEN_KEY, authToken); } catch (e) {}
    if (data.user) saveBrowserEmailAccount(data.user.email, data.user.name, 'google', data.user.plan || 'free');
    clearSelectedGoogleAccount();
    const customEmailEl = document.getElementById('google-custom-email');
    const customPwEl = document.getElementById('google-custom-password');
    const customNameEl = document.getElementById('google-custom-name');
    if (customEmailEl) customEmailEl.value = '';
    if (customPwEl) customPwEl.value = '';
    if (customNameEl) customNameEl.value = '';
    await refreshEntitlement();
    const planToActivate = pendingCheckoutPlan;
    closeAuthModal();
    if (planToActivate) await activateProPlan(planToActivate);
  } catch (err) {
    if (errEl) {
      errEl.textContent = `Network error: ${err.message}`;
      errEl.classList.remove('hidden');
    }
  }
}

async function logoutUser() {
  authToken = '';
  try { localStorage.removeItem(AUTH_TOKEN_KEY); } catch (e) {}
  await refreshEntitlement();
  closeAuthModal();
}

async function openSubscriptionModal() {
  const view = document.getElementById('subscription-modal');
  const grid = document.getElementById('sub-plans-grid');
  const payErrEl = document.getElementById('sub-payment-error');
  const gwStatusEl = document.getElementById('sub-gateway-status');
  if (payErrEl) payErrEl.classList.add('hidden');
  grid.innerHTML = '<div class="col-span-full text-xs text-slate-500 py-6 text-center">Loading subscription plans...</div>';
  if (view) showPage('subscription', { pushHash: false });

  try {
    const [plansRes, payCfgRes] = await Promise.all([
      fetch('/api/subscriptions/plans'),
      fetch('/api/subscriptions/payment-config'),
    ]);
    const plans = await plansRes.json();
    const payCfg = payCfgRes.ok ? await payCfgRes.json() : { real_payment_required: true, gateway_configured: false };

    if (gwStatusEl) {
      gwStatusEl.innerHTML = payCfg.gateway_configured
        ? '<span class="text-emerald-600 dark:text-emerald-400 font-semibold">✅ Razorpay Checkout active — real UPI / Card / NetBanking verification enabled.</span>'
        : '<span class="text-amber-600 dark:text-amber-400 font-semibold">🔒 Real payment required — configure RAZORPAY_KEY_ID &amp; RAZORPAY_KEY_SECRET in .env to accept live payments.</span>';
    }

    grid.innerHTML = '';

    const currentPlan = currentEntitlement?.plan || 'free';
    plans.forEach((p) => {
      const isProCard = p.plan_id !== 'free';
      const card = document.createElement('div');
      card.className = `rounded-2xl p-4 border flex flex-col justify-between space-y-4 ${
        p.plan_id === 'pro_monthly'
          ? 'bg-gradient-to-b from-amber-500/10 to-white dark:to-slate-950 border-amber-500/60 shadow-lg'
          : 'bg-slate-50 dark:bg-slate-950 border-slate-200 dark:border-slate-800'
      }`;

      const featuresHtml = (p.features || []).map((f) => `<li class="flex items-start gap-1.5"><span>✓</span><span>${escapeHtml(f)}</span></li>`).join('');
      const priceStr = p.price_inr === 0 ? '₹0' : `₹${p.price_inr}`;

      let btnHtml = '';
      if (!isProCard) {
        btnHtml = `<span class="block text-center py-2 rounded-xl bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-300 text-xs font-semibold">${currentPlan === 'free' ? 'Current Default' : 'Included'}</span>`;
      } else if (currentPlan === 'pro') {
        btnHtml = `<span class="block text-center py-2 rounded-xl bg-emerald-500/20 text-emerald-700 dark:text-emerald-300 text-xs font-bold">Active Plan ✨</span>`;
      } else {
        btnHtml = `<button type="button" onclick="activateProPlan('${p.plan_id}')" class="w-full py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-400 hover:to-orange-400 text-slate-950 font-bold text-xs shadow transition">Pay ${escapeHtml(priceStr)} &amp; Unlock Pro</button>`;
      }

      card.innerHTML = `
        <div class="space-y-2">
          <div class="flex items-center justify-between gap-1">
            <h4 class="font-bold text-sm text-slate-900 dark:text-white">${escapeHtml(p.name)}</h4>
            ${p.badge ? `<span class="px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-700 dark:text-amber-300 text-[10px] font-bold">${escapeHtml(p.badge)}</span>` : ''}
          </div>
          <div class="text-2xl font-black text-slate-900 dark:text-white">${escapeHtml(priceStr)} <span class="text-xs font-normal text-slate-500">/ ${escapeHtml(p.billing_cycle)}</span></div>
          <ul class="space-y-1.5 text-[11px] text-slate-600 dark:text-slate-300 pt-1">${featuresHtml}</ul>
        </div>
        <div>${btnHtml}</div>
      `;
      grid.appendChild(card);
    });
  } catch (e) {
    grid.innerHTML = '<div class="col-span-full text-xs text-rose-500 py-4 text-center">Failed to load plans.</div>';
  }
}

function closeSubscriptionModal() {
  if (typeof returnFromPanelPage === 'function') {
    returnFromPanelPage();
  } else {
    document.getElementById('subscription-modal')?.classList.add('hidden');
  }
}

function _loadRazorpayCheckoutScript() {
  if (window.Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const existing = document.querySelector('script[data-razorpay-checkout="1"]');
    if (existing) {
      existing.addEventListener('load', resolve, { once: true });
      existing.addEventListener('error', () => reject(new Error('Failed to load Razorpay Checkout script.')), { once: true });
      return;
    }
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.async = true;
    script.dataset.razorpayCheckout = '1';
    script.onload = resolve;
    script.onerror = () => reject(new Error('Could not load Razorpay Checkout. Check internet connection.'));
    document.head.appendChild(script);
  });
}

async function activateProPlan(planId) {
  const payErrEl = document.getElementById('sub-payment-error');
  if (payErrEl) payErrEl.classList.add('hidden');

  if (!authToken) {
    pendingCheckoutPlan = planId;
    closeSubscriptionModal();
    openAuthOrAccountModal();
    setAuthTab('register');
    return;
  }

  const paymentMethod = document.getElementById('sub-payment-method')?.value || 'upi';
  try {
    const orderRes = await fetch('/api/subscriptions/create-order', {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ plan_id: planId, payment_method: paymentMethod }),
    });
    const orderData = await orderRes.json();
    if (orderRes.status === 401) {
      authToken = '';
      pendingCheckoutPlan = planId;
      closeSubscriptionModal();
      openAuthOrAccountModal();
      return;
    }
    if (!orderRes.ok) {
      const msg = orderData.error || orderData.detail || `Payment setup error (${orderRes.status})`;
      if (payErrEl) {
        payErrEl.textContent = msg;
        payErrEl.classList.remove('hidden');
      } else {
        alert(msg);
      }
      return;
    }

    await _loadRazorpayCheckoutScript();
    const rzp = new window.Razorpay({
      key: orderData.razorpay_key_id,
      amount: orderData.amount_paise,
      currency: orderData.currency || 'INR',
      name: 'RailSaathi Pro',
      description: orderData.plan_name,
      order_id: orderData.order_id,
      prefill: {
        name: orderData.user_name,
        email: orderData.user_email,
        method: paymentMethod,
      },
      theme: { color: '#0284c7' },
      handler: async (paymentResp) => {
        try {
          const verifyRes = await fetch('/api/subscriptions/checkout', {
            method: 'POST',
            headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify({
              plan_id: planId,
              payment_method: paymentMethod,
              razorpay_order_id: paymentResp.razorpay_order_id,
              razorpay_payment_id: paymentResp.razorpay_payment_id,
              razorpay_signature: paymentResp.razorpay_signature,
            }),
          });
          const verifyData = await verifyRes.json();
          if (!verifyRes.ok) {
            const vMsg = verifyData.error || 'Payment verification failed.';
            if (payErrEl) {
              payErrEl.textContent = vMsg;
              payErrEl.classList.remove('hidden');
            }
            return;
          }
          await refreshEntitlement();
          closeSubscriptionModal();
          alert(`🎉 Payment verified! ${verifyData.email} PRO is now active.`);
        } catch (err) {
          if (payErrEl) {
            payErrEl.textContent = `Verification error: ${err.message}`;
            payErrEl.classList.remove('hidden');
          }
        }
      },
      modal: {
        ondismiss: () => {
          if (payErrEl) {
            payErrEl.textContent = 'Payment was cancelled before completion. Pro access was not activated.';
            payErrEl.classList.remove('hidden');
          }
        },
      },
    });
    rzp.open();
  } catch (err) {
    if (payErrEl) {
      payErrEl.textContent = `Payment error: ${err.message}`;
      payErrEl.classList.remove('hidden');
    }
  }
}
