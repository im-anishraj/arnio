/* ============================================================
   Arnio Theme — Dark/Light toggle with persistence
   ============================================================ */

(function () {
  'use strict';

  const STORAGE_KEY = 'arnio-theme';
  const DARK = 'dark';
  const LIGHT = 'light';

  function safeGet(key) {
    try {
      return localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  }

  function safeSet(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (e) {
      // Ignore quota or access errors
    }
  }

  function getPreferred() {
    const stored = safeGet(STORAGE_KEY);
    if (stored === DARK || stored === LIGHT) return stored;
    return LIGHT;
  }
  function applyWithoutSaving(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    updateToggleIcon(theme);
  }

  function apply(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    safeSet(STORAGE_KEY, theme);
    updateToggleIcon(theme);
  }

  function updateToggleIcon(theme) {
    const btn = document.querySelector('.theme-toggle');
    if (!btn) return;
    btn.setAttribute('aria-label', theme === DARK ? 'Switch to light mode' : 'Switch to dark mode');
    btn.setAttribute('aria-pressed', theme === DARK ? 'true' : 'false');
  }

  function toggle() {
    const current = document.documentElement.getAttribute('data-theme') || getPreferred();
    apply(current === DARK ? LIGHT : DARK);
  }

  // Apply immediately to prevent flash
  applyWithoutSaving(getPreferred());

  // Bind toggle button after DOM ready
  document.addEventListener('DOMContentLoaded', function () {
    const btn = document.querySelector('.theme-toggle');
    if (btn) {
      btn.addEventListener('click', toggle);
      updateToggleIcon(getPreferred());
    }
  });
})();
