// Use the browser's same-origin navigation and history, including modified clicks.
// Older browsers can still animate the reading area on a fresh page load.
document.addEventListener("DOMContentLoaded", () => {
  if ("onpagereveal" in window || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const header = document.querySelector(".page-hero");
  if (header?.animate) {
    header.animate([
      { opacity: .45, transform: "translateY(6px)" },
      { opacity: 1, transform: "translateY(0)" }
    ], { duration: 220, easing: "ease-out" });
  }
});
