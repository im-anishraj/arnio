// React Bits runs only inside the homepage illustration. Keep a still image
// until WebGL is ready and whenever the visitor requests less motion.
(() => {
  const scene = document.querySelector(".visual");
  const host = document.getElementById("antigravity");
  const control = scene.querySelector(".motion-control");
  const motion = matchMedia("(prefers-reduced-motion: reduce)");

  async function start() {
    if (!window.WebGL2RenderingContext || !window.ResizeObserver || !window.IntersectionObserver) return;
    await import("../vendor/react/react.production.min.js");
    const [, component] = await Promise.all([
      import("../vendor/react/react-dom.production.min.js"),
      import("./antigravity.generated.js")
    ]);
    const Antigravity = component.default;
    const root = ReactDOM.createRoot(host);

    let ready = false;
    let paused = false;

    function render() {
      const active = !motion.matches && !paused;
      control.hidden = motion.matches || !ready;
      control.title = paused ? "Play animation" : "Pause animation";
      control.setAttribute("aria-label", control.title);
      scene.classList.toggle("paused", paused);
      if (!active) scene.classList.remove("running");
      root.render(active ? React.createElement(Antigravity, {
        lightMode: document.documentElement.dataset.theme === "light"
      }) : null);
    }

    // The component sizes its canvas after a successful WebGL setup.
    new MutationObserver(() => {
      const sized = !!host.querySelector("canvas[width]");
      if (sized) ready = true;
      scene.classList.toggle("running", sized);
      control.hidden = motion.matches || !ready;
    }).observe(host, { childList: true, subtree: true, attributeFilter: ["width"] });
    new MutationObserver(render).observe(document.documentElement, { attributeFilter: ["data-theme"] });
    host.addEventListener("webglcontextlost", () => scene.classList.remove("running"), true);
    host.addEventListener("webglcontextrestored", () => scene.classList.add("running"), true);
    control.addEventListener("click", () => {
      paused = !paused;
      render();
    });
    motion.addEventListener("change", render);
    render();
  }

  function enableMotion() {
    if (motion.matches) return;
    motion.removeEventListener("change", enableMotion);
    start().catch(() => { control.hidden = true; });
  }
  motion.addEventListener("change", enableMotion);
  enableMotion();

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
