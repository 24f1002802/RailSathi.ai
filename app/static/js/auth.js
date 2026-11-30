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

  if (!ent) return;

  const isPro = ent.plan === 'pro';
  if (ent.authenticated && ent.user) {
    if (topBtnLabel) topBtnLabel.textContent = ent.user.name;
    if (topDot) topDot.className = isPro ? 'w-2 h-2 rounded-full bg-amber-400' : 'w-2 h-2 rounded-full bg-emerald-400';
  } else {
    if (topBtnLabel) topBtnLabel.textContent = 'Sign In';
    if (topDot) topDot.className = 'w-2 h-2 rounded-full bg-slate-400';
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
  } else {
    const rem = ent.ai_queries_remaining ?? 0;
    const lim = ent.ai_queries_limit ?? 3;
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
  }
}

function openAuthOrAccountModal() {
  const modal = document.getElementById('auth-modal');
  const formView = document.getElementById('auth-form-view');
  const acctView = document.getElementById('auth-account-view');
  document.getElementById('auth-error-text').classList.add('hidden');

  if (currentEntitlement && currentEntitlement.authenticated && currentEntitlement.user) {
    const u = currentEntitlement.user;
    document.getElementById('auth-modal-title').textContent = 'Your RailSaathi Account';
    document.getElementById('acct-name').textContent = u.name;
    document.getElementById('acct-email').textContent = u.email;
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
      errEl.textContent = data.error || 'Authentication failed';
      errEl.classList.remove('hidden');
      return;
    }
    authToken = data.access_token;
    try { localStorage.setItem(AUTH_TOKEN_KEY, authToken); } catch (e) {}
    await refreshEntitlement();
    const planToActivate = pendingCheckoutPlan;
    closeAuthModal();
    if (planToActivate) await activateProPlan(planToActivate);
  } catch (err) {
    errEl.textContent = `Network error: ${err.message}`;
    errEl.classList.remove('hidden');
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
  grid.innerHTML = '<div class="col-span-full text-xs text-slate-500 py-6 text-center">Loading subscription plans...</div>';
  if (view) showPage('subscription', { pushHash: false });

  try {
    const res = await fetch('/api/subscriptions/plans');
    const plans = await res.json();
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
        btnHtml = `<button type="button" onclick="activateProPlan('${p.plan_id}')" class="w-full py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-400 hover:to-orange-400 text-slate-950 font-bold text-xs shadow transition">Activate ${escapeHtml(p.name)}</button>`;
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

async function activateProPlan(planId) {
  if (!authToken) {
    pendingCheckoutPlan = planId;
    closeSubscriptionModal();
    openAuthOrAccountModal();
    setAuthTab('register');
    return;
  }

  const paymentMethod = document.getElementById('sub-payment-method')?.value || 'upi_instant';
  try {
    const res = await fetch('/api/subscriptions/checkout', {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ plan_id: planId, payment_method: paymentMethod }),
    });
    const data = await res.json();
    if (res.status === 401) {
      authToken = '';
      pendingCheckoutPlan = planId;
      closeSubscriptionModal();
      openAuthOrAccountModal();
      return;
    }
    if (!res.ok) {
      alert(`Checkout Error: ${data.error || res.status}`);
      return;
    }
    await refreshEntitlement();
    closeSubscriptionModal();
    alert('🎉 RailSaathi Pro activated! Unlimited AI Voice Chatbot is now unlocked.');
  } catch (err) {
    alert(`Network error: ${err.message}`);
  }
}
