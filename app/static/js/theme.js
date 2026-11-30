/* theme.js — Light / Dark / System View Mode controller & Leaflet tile theme sync */

function isSystemDark() {
  return Boolean(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
}

function applyTheme(mode) {
  currentThemeMode = ['light', 'dark', 'system'].includes(mode) ? mode : 'system';
  try {
    localStorage.setItem(THEME_KEY, currentThemeMode);
  } catch (e) {}

  const effectiveDark = currentThemeMode === 'dark' || (currentThemeMode === 'system' && isSystemDark());
  document.documentElement.classList.toggle('dark', effectiveDark);

  document.querySelectorAll('[data-theme-btn]').forEach((btn) => {
    const active = btn.dataset.themeBtn === currentThemeMode;
    if (active) {
      btn.className = 'px-2 py-1 rounded-lg bg-sky-600 text-white font-semibold shadow-sm transition';
    } else {
      btn.className = 'px-2 py-1 rounded-lg text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white transition';
    }
  });

  if (typeof updateMapThemeTiles === 'function') {
    updateMapThemeTiles('td', effectiveDark);
    updateMapThemeTiles('vc', effectiveDark);
  }
}

function setThemeMode(mode) {
  applyTheme(mode);
}

if (window.matchMedia) {
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (currentThemeMode === 'system') applyTheme('system');
  });
}
