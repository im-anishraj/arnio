// Shared navigation and section tracking for the static site.
(() => {
  "use strict";

  const nav = document.querySelector(".top-nav");
  const trigger = document.querySelector(".nav-hamburger");
  const menu = document.querySelector("#mobile-navigation");
  const current = location.pathname.split("/").pop() || "index.html";
  for (const link of document.querySelectorAll(".nav-links a, .menu-links a")) {
    if (link.getAttribute("href") === current) link.setAttribute("aria-current", "page");
  }

  trigger.addEventListener("click", () => {
    menu.showModal();
    trigger.setAttribute("aria-expanded", "true");
  });
  menu.querySelector(".menu-close").addEventListener("click", () => menu.close());
  menu.addEventListener("click", event => {
    const box = menu.getBoundingClientRect();
    if (event.clientY > box.bottom || event.clientX < box.left || event.target.closest("a")) menu.close();
  });
  menu.addEventListener("close", () => {
    trigger.setAttribute("aria-expanded", "false");
    trigger.focus({ preventScroll: true });
  });

  const resources = nav.querySelector(".resources");
  let hoverTimer;
  let hovered = false;
  resources.addEventListener("pointerenter", event => {
    clearTimeout(hoverTimer);
    if (event.pointerType !== "mouse" || resources.open) return;
    hoverTimer = setTimeout(() => {
      resources.open = true;
      hovered = true;
    }, 110);
  });
  resources.querySelector("summary").addEventListener("click", event => {
    clearTimeout(hoverTimer);
    if (hovered && resources.open && event.detail > 0) event.preventDefault();
    hovered = false;
  });
  resources.addEventListener("pointerleave", () => {
    clearTimeout(hoverTimer);
    if (hovered) hoverTimer = setTimeout(() => {
      if (!resources.contains(document.activeElement)) resources.open = false;
      hovered = false;
    }, 140);
  });
  const closeResources = event => {
    if (resources.contains(event.target)) return;
    clearTimeout(hoverTimer);
    resources.open = hovered = false;
  };
  document.addEventListener("click", closeResources);
  document.addEventListener("focusin", closeResources);
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    clearTimeout(hoverTimer);
    if (resources.open) {
      resources.open = hovered = false;
      resources.querySelector("summary").focus();
    }
  });

  const up = document.createElement("button");
  up.className = "scroll-top-btn";
  up.type = "button";
  up.setAttribute("aria-label", "Scroll to top");
  up.textContent = "↑";
  up.addEventListener("click", () => {
    window.scrollTo(0, 0);
    document.querySelector(".nav-brand").focus({ preventScroll: true });
  });
  document.body.appendChild(up);
  const back = document.createElement("a");
  back.className = "back-to-top";
  back.textContent = "Back to top ↑";
  back.href = "#";
  back.addEventListener("click", event => {
    event.preventDefault();
    up.click();
  });
  document.querySelector(".footer-bottom").appendChild(back);

  const items = Array.from(document.querySelectorAll(".sidebar-nav-link"), link => ({
    link,
    section: document.getElementById(link.hash.slice(1))
  })).filter(item => item.section);
  let active;
  let pending = false;
  let previousY = 0;
  function update() {
    pending = false;
    nav.classList.toggle("scrolled", window.scrollY > 40);
    // Return the header as soon as the reader scrolls up.
    const y = window.scrollY;
    if (Math.abs(y - previousY) > 7 || y <= 80) {
      nav.classList.toggle("tucked", y > 150 && y > previousY && !resources.open);
      previousY = y;
    }
    up.hidden = y < 450;
    if (!items.length) return;
    const bottom = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2;
    let next = items[0].link;
    for (const { section, link } of items) {
      if (bottom || section.getBoundingClientRect().top <= window.innerHeight * .33) next = link;
    }
    if (active === next) return;
    active?.classList.remove("active");
    active?.removeAttribute("aria-current");
    active = next;
    active.classList.add("active");
    active.setAttribute("aria-current", "location");
  }
  function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(update);
  }
  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", schedule);
  window.addEventListener("pageshow", () => {
    schedule();
  });
  update();
})();

// Reveal words without moving line breaks or changing the accessible name.
(() => {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  function type(heading, duration) {
    if (reduced.matches || !heading) return;
    const text = heading.textContent;
    const intro = heading.closest('.hero')?.querySelector('.site-loader');
    const line = document.createElement('span');
    line.setAttribute('aria-hidden', 'true');
    heading.setAttribute('aria-label', text);
    const letters = Array.from(text, (character) => {
      const letter = document.createElement('span');
      letter.textContent = character;
      line.append(letter);
      return letter;
    });
    heading.replaceChildren(line);
    let start, count = 0;
    function tick(now) {
      start ??= now;
      const n = Math.floor(((now - start) / duration) * letters.length) + 1;
      if (n >= letters.length || reduced.matches || document.hidden ||
          (intro && !intro.isConnected)) {
        heading.textContent = text;
        heading.removeAttribute('aria-label');
        return;
      }
      if (n > count) {
        letters[count - 1]?.classList.remove('caret');
        while (count < n) letters[count++].style.visibility = 'visible';
        letters[count - 1].classList.add('caret');
      }
      requestAnimationFrame(tick);
    }
    line.className = 'typing-line';
    requestAnimationFrame(tick);
  }
  if (document.querySelector('.site-loader')) {
    const title = document.querySelector('.hero h1');
    title.classList.add('started');
    type(title, 1290);
  }
  if (!('IntersectionObserver' in window) || reduced.matches) return;
  const reveals = document.querySelectorAll(
    '.statement h2, .lab, .speed-layout > div, .merge-grid > div, .agent-band, ' +
    '.paths a, .footer-wordmark, .guide-header, .docs-content > h2'
  );
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      const node = entry.target;
      if (node.matches('.statement h2')) type(node, 1850);
      if (node.matches('.agent-band')) type(node.querySelector('h2'), 980);
      node.classList.add('arrived');
      observer.unobserve(node);
    }
  }, { rootMargin: '0px 0px -5% 0px' });
  for (const node of reveals) observer.observe(node);
})();