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

    // ── Minimal syntax highlighting ──────────────────────────
    //
    // The previous implementation read block.innerHTML and ran keyword regexes
    // over it.  Because the injected <span> tags contain attributes like
    // class="token-keyword", subsequent keyword passes (e.g. "class", "in")
    // matched inside those attribute strings, producing malformed HTML such as:
    //
    //   <span <span class="token-keyword">class</span>="token-keyword">import</span>
    //
    // The browser then exposed the broken attribute text ("class=\"token-keyword\">")
    // as DOM text nodes, so code.textContent — used by the copy button — returned
    // corrupted content instead of valid Python code.  By always starting from the original raw text, we avoid this problem.
    function escapeHTML(str) {
      return str
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function applyToTextOnly(html, re, replacement) {
      // Split into alternating [text, tag, text, tag, ...] segments.
      // Even indices are plain text; odd indices are tag strings like "<span ...>".
      var parts = html.split(/(<[^>]*>)/);
      for (var i = 0; i < parts.length; i += 2) {
        parts[i] = parts[i].replace(re, replacement);
      }
      return parts.join('');
    }

    document.querySelectorAll('pre code.language-python').forEach(function (block) {
      var raw = block.textContent;
      var html = escapeHTML(raw);

      // Comments — must run first so later passes don't highlight inside them.
      html = applyToTextOnly(html, /(#[^\n]*)/g, '<span class="token-comment">$1</span>');

      // Strings: after escapeHTML, double-quotes are &quot; and single-quotes are &#39;.
      html = applyToTextOnly(html, /(&quot;(?:[^&]|&(?!quot;))*&quot;)/g, '<span class="token-string">$1</span>');
      html = applyToTextOnly(html, /(&#39;(?:[^&]|&(?!#39;))*&#39;)/g, '<span class="token-string">$1</span>');

      // Keywords — \b anchors prevent partial-word matches.
      var keywords = ['import', 'from', 'as', 'def', 'return', 'if', 'else', 'elif', 'for', 'in', 'while', 'class', 'with', 'try', 'except', 'raise', 'True', 'False', 'None', 'and', 'or', 'not', 'is', 'pass', 'lambda', 'yield', 'assert'];
      keywords.forEach(function (kw) {
        var re = new RegExp('\\b(' + kw + ')\\b', 'g');
        html = applyToTextOnly(html, re, '<span class="token-keyword">$1</span>');
      });

      // Numbers.
      html = applyToTextOnly(html, /\b(\d+\.?\d*)\b/g, '<span class="token-number">$1</span>');

      block.innerHTML = html;
    });

    document.querySelectorAll('pre code.language-bash').forEach(function (block) {
      var raw = block.textContent;
      var html = escapeHTML(raw);

      // Comments.
      html = applyToTextOnly(html, /(#[^\n]*)/g, '<span class="token-comment">$1</span>');
      // Strings.
      html = applyToTextOnly(html, /(&quot;(?:[^&]|&(?!quot;))*&quot;)/g, '<span class="token-string">$1</span>');

      block.innerHTML = html;
    });
  });
})();
