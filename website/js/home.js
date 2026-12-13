// The illustration stays static if scripts or motion are disabled.
(() => {
  const scene = document.querySelector(".visual");
  const control = scene.querySelector(".motion-control");
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  let paused = false;

  function resetTilt() {
    scene.style.removeProperty("--rx");
    scene.style.removeProperty("--ry");
  }
  function update() {
    resetTilt();
    control.hidden = motion.matches;
    scene.classList.toggle("animated", !motion.matches);
    scene.classList.toggle("paused", paused);
    control.title = paused ? "Play animation" : "Pause animation";
    control.setAttribute("aria-label", control.title);
  }

  control.addEventListener("click", () => {
    paused = !paused;
    update();
  });
  motion.addEventListener("change", update);
  update();

  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(([entry]) => {
      scene.classList.toggle("offscreen", !entry.isIntersecting);
    });
    observer.observe(scene);
  }

  scene.addEventListener("pointermove", event => {
    if (paused || motion.matches || event.pointerType !== "mouse") return;
    const rect = scene.getBoundingClientRect();
    scene.style.setProperty("--rx", (0.5 - (event.clientY - rect.top) / rect.height) * 8 + "deg");
    scene.style.setProperty("--ry", ((event.clientX - rect.left) / rect.width - 0.5) * 12 + "deg");
  });
  scene.addEventListener("pointerleave", resetTilt);

  // The examples remain readable in document order without JavaScript.
  const list = document.querySelector(".feature-tabs");
  const tabs = Array.from(list.querySelectorAll("button"));
  const panels = tabs.map(tab => document.getElementById(tab.dataset.panel));

  function select(index) {
    tabs.forEach((tab, i) => {
      tab.setAttribute("aria-selected", i === index ? "true" : "false");
      tab.tabIndex = i === index ? 0 : -1;
      panels[i].hidden = i !== index;
    });
    list.style.setProperty("--position", index * 100 + "%");
  }

  function reveal(index) {
    select(index);
    // The tab strip is often the last visible row under the homepage illustration.
    // Keep the user's scroll position when the example is already in view.
    const bounds = list.getBoundingClientRect();
    if (bounds.bottom > window.innerHeight * .45 || bounds.top < 0) {
      list.scrollIntoView({ block: "start" });
    }
  }

  list.setAttribute("role", "tablist");
  tabs.forEach((tab, index) => {
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-controls", panels[index].id);
    panels[index].setAttribute("role", "tabpanel");
    panels[index].setAttribute("aria-labelledby", tab.id);
    panels[index].tabIndex = 0;
    tab.addEventListener("click", () => reveal(index));
    tab.addEventListener("keydown", event => {
      const targets = {
        ArrowRight: (index + 1) % tabs.length,
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1
      };
      if (!Object.prototype.hasOwnProperty.call(targets, event.key)) return;
      event.preventDefault();
      reveal(targets[event.key]);
      tabs[targets[event.key]].focus({ preventScroll: true });
    });
  });
  select(Math.max(0, panels.findIndex(panel => "#" + panel.id === location.hash)));
  list.hidden = false;
})();
