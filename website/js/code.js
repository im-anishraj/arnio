/* ============================================================
   Arnio Code — Copy-to-clipboard for code blocks
   ============================================================ */

(function () {
  'use strict';

  document.addEventListener('DOMContentLoaded', function () {

    function fallbackCopyText(text) {
      const textarea = document.createElement('textarea');
      textarea.value = text;
      textarea.style.position = 'fixed';
      textarea.style.opacity = '0';
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      document.body.removeChild(textarea);
    }

    function copyText(text) {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        return navigator.clipboard.writeText(text).catch(function () {
          fallbackCopyText(text);
        });
      }

      fallbackCopyText(text);
      return Promise.resolve();
    }

    // ── Add copy buttons to all code blocks ──────────────────
    document.querySelectorAll('.code-block pre, pre[data-copy]').forEach(function (pre) {
      // Skip if already has a copy button
      if (pre.querySelector('.copy-btn')) return;

      const btn = document.createElement('button');
      btn.className = 'copy-btn';
      btn.textContent = 'Copy';
      btn.setAttribute('aria-label', 'Copy code to clipboard');

      btn.addEventListener('click', function () {
        const code = pre.querySelector('code') || pre;
        const text = code.textContent;

        copyText(text).then(function () {
          btn.textContent = 'Copied!';
          btn.classList.add('copied');
          setTimeout(function () {
            btn.textContent = 'Copy';
            btn.classList.remove('copied');
          }, 2000);
        });
      });

      // Anchor buttons to the outer header so horizontal scrolling keeps them visible.
      if (!pre.closest('.code-block')) pre.style.position = 'relative';
      pre.appendChild(btn);

      // Soft wrapping affects only the rendered lines. Copy the original text.
      const header = pre.closest('.code-block')?.querySelector('.code-block-header');
      if (!header) return;
      const wrap = document.createElement('button');
      wrap.type = 'button';
      wrap.className = 'wrap-code';
      wrap.textContent = 'Wrap';
      wrap.setAttribute('aria-label', 'Wrap long code lines');
      wrap.setAttribute('aria-pressed', 'false');
      header.appendChild(wrap);
      function updateWrap() {
        wrap.hidden = !pre.classList.contains('wrapped') && pre.scrollWidth <= pre.clientWidth + 1;
      }
      wrap.addEventListener('click', () => {
        const active = pre.classList.toggle('wrapped');
        wrap.setAttribute('aria-pressed', String(active));
        updateWrap();
      });
      if ('ResizeObserver' in window) new ResizeObserver(updateWrap).observe(pre);
      updateWrap();
    });

    // ── Install command click-to-copy ─────────────────────────
    // Handler function for copy action (triggered by click or keyboard)
    function handleInstallCommandCopy(el) {
      const cmd = el.getAttribute('data-cmd') || el.textContent.replace(/^\$\s*/, '').replace(/click to copy/i, '').trim();

      copyText(cmd).then(function () {
        showCopyFeedback(el);
      });
    }

    document.querySelectorAll('.install-cmd, .hero-install').forEach(function (el) {
      // Click handler
      el.addEventListener('click', function () {
        handleInstallCommandCopy(el);
      });

      // Keyboard handler for Enter and Space keys (WCAG 2.1 Level A)
      el.addEventListener('keydown', function (event) {
        // Enter (key code 13) or Space (key code 32)
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault(); // Prevent default Space scroll behavior
          handleInstallCommandCopy(el);
        }
      });
    });

    function showCopyFeedback(el) {
      const hint = el.querySelector('.copy-hint');
      if (!hint || hint.classList.contains('copied')) return;
      const original = Array.from(hint.childNodes);
      hint.classList.add('copied');
      hint.textContent = 'Copied!';
      setTimeout(function () {
        hint.replaceChildren(...original);
        hint.classList.remove('copied');
      }, 1800);
    }

    // Consume each token once, before creating any markup. The displayed and
    // copied text must be identical to the source, including quotes and hashes.
    const python = /("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(#[^\n]*)|\b(import|from|as|def|return|if|else|elif|for|in|while|class|with|try|except|raise|True|False|None|and|or|not|is|pass|lambda|yield|assert)\b|\b(\d+(?:\.\d+)?)\b/g;
    const shell = /("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(#[^\n]*)/g;
    const styles = ['string', 'comment', 'keyword', 'number'];
    function highlight(block, tokens) {
      const source = block.textContent;
      const parts = [];
      let start = 0;
      for (const match of source.matchAll(tokens)) {
        parts.push(source.slice(start, match.index));
        const span = document.createElement('span');
        const kind = match.slice(1).findIndex(group => group !== undefined);
        span.className = 'token-' + styles[kind];
        span.textContent = match[0];
        parts.push(span);
        start = match.index + match[0].length;
      }
      parts.push(source.slice(start));
      block.replaceChildren(...parts);
    }

    document.querySelectorAll('pre code.language-python').forEach(block => highlight(block, python));
    document.querySelectorAll('pre code.language-bash').forEach(block => highlight(block, shell));
  });
})();
