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
    if (event.clientX < box.left || event.target.closest("a")) menu.close();
  });
  menu.addEventListener("close", () => {
    trigger.setAttribute("aria-expanded", "false");
    trigger.focus({ preventScroll: true });
  });

  const resources = nav.querySelector(".resources");
  const closeResources = event => {
    if (!resources.contains(event.target)) resources.open = false;
  };
  document.addEventListener("click", closeResources);
  document.addEventListener("focusin", closeResources);
  document.addEventListener("keydown", event => {
    if (resources.open && event.key === "Escape") {
      resources.open = false;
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
  function update() {
    pending = false;
    nav.classList.toggle("scrolled", window.scrollY > 40);
    up.hidden = window.scrollY < 450;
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
