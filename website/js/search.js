const searchInput = document.getElementById("docs-search");
const resultsBox = document.getElementById("search-results");

if (searchInput && resultsBox) {
  searchInput.setAttribute("role", "combobox");
  searchInput.setAttribute("aria-controls", "search-results");
  searchInput.setAttribute("aria-expanded", "false");
  searchInput.setAttribute("aria-autocomplete", "list");
  resultsBox.setAttribute("role", "listbox");
  resultsBox.id = "search-results";

  const searchIndex = [
    { title: "Try a cleaning plan · ar.preview", page: "docs.html#preview" },
    { title: "CleaningPreview.summary and apply", page: "api.html#preview" },
    { title: "Install Arnio", page: "docs.html#install" },
    { title: "CLI · Command line, arnio --version, arnio -v, arnio --help", page: "docs.html#cli" },
    { title: "arnio steps and arnio info · JSON output", page: "docs.html#cli" },
    { title: "Quick start", page: "docs.html#quickstart" },
    { title: "Cleaning and profiling", page: "docs.html#clean" },
    { title: "Preview key collisions", page: "docs.html#keys" },
    { title: "Migrating from V1", page: "docs.html#migration" },
    { title: "Troubleshooting", page: "docs.html#troubleshooting" },
    { title: "Read data with pandas", page: "api.html#io" },
    { title: "DataFrame inputs", page: "api.html#frame" },
    { title: "Schema and fields", page: "api.html#schema" },
    { title: "validate and check", page: "api.html#validate" },
    { title: "profile and suggest", page: "api.html#quality" },
    { title: "clean and Pipeline", page: "api.html#clean" },
    { title: "preview_keys and KeyPreview", page: "api.html#keys" },
    { title: "Exceptions", page: "api.html#exceptions" },
    { title: "Installation", page: "docs.html#install" },
    { title: "Quickstart", page: "docs.html#quickstart" },
    { title: "CSV and ArFrame migration", page: "docs.html#migration" },
    { title: "Int, String, DateTime, Email, URL and Regex", page: "api.html#schema" },
    { title: "Validation errors", page: "api.html#validate" },
    { title: "KeyConflict, strip, casefold and unpad_digits", page: "api.html#keys" },
  ];

  const shortcut = searchInput.parentElement.querySelector("kbd");
  if (shortcut && /mac/i.test(navigator.platform)) shortcut.textContent = "⌘ K";
  let selectedIndex = -1;

  function closeResults() {
    selectedIndex = -1;
    resultsBox.classList.remove("show");
    searchInput.setAttribute("aria-expanded", "false");
    searchInput.removeAttribute("aria-activedescendant");
  }

  function render(items) {
    closeResults();
    resultsBox.replaceChildren();
    if (!items.length) {
      if (searchInput.value.trim()) {
        const empty = document.createElement("div");
        empty.className = "no-matches";
        empty.setAttribute("role", "option");
        empty.setAttribute("aria-disabled", "true");
        empty.textContent = "No matches. Try “schema” or “install”.";
        resultsBox.appendChild(empty);
        resultsBox.classList.add("show");
        searchInput.setAttribute("aria-expanded", "true");
      }
      return;
    }

    items.forEach((item, idx) => {
      const link = document.createElement("a");
      link.className = "search-result";
      link.href = item.page;
      link.id = `search-result-${idx}`;
      link.tabIndex = -1;
      link.setAttribute("role", "option");
      link.setAttribute("aria-selected", "false");
      link.textContent = item.title;
      link.addEventListener("click", closeResults);
      resultsBox.appendChild(link);
    });
    resultsBox.classList.add("show");
    searchInput.setAttribute("aria-expanded", "true");
  }

  function search() {
    const query = searchInput.value.trim().toLowerCase();
    render(query ? searchIndex.filter((item) =>
      item.title.toLowerCase().includes(query)
    ) : []);
  }

  searchInput.addEventListener("input", search);
  searchInput.addEventListener("focus", search);
  document.addEventListener("click", (event) => {
    if (event.target !== searchInput && !resultsBox.contains(event.target)) {
      closeResults();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (document.querySelector("dialog[open]")) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      searchInput.focus();
      searchInput.select();
      return;
    }
    if (document.activeElement !== searchInput) return;
    if (e.key === "Escape" || e.key === "Tab") {
      closeResults();
      return;
    }
    if (!resultsBox.classList.contains("show")) return;
    const results = resultsBox.querySelectorAll("a");
    if (!results.length) return;
    if (e.key === "Enter") {
      e.preventDefault();
      results[Math.max(0, selectedIndex)].click();
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    if (selectedIndex >= 0) {
      results[selectedIndex].classList.remove("active");
      results[selectedIndex].setAttribute("aria-selected", "false");
    }
    const last = results.length - 1;
    if (e.key === "ArrowDown") {
      selectedIndex = selectedIndex === last ? 0 : selectedIndex + 1;
    } else {
      selectedIndex = selectedIndex <= 0 ? last : selectedIndex - 1;
    }

    const selected = results[selectedIndex];
    selected.classList.add("active");
    selected.setAttribute("aria-selected", "true");
    searchInput.setAttribute("aria-activedescendant", selected.id);
    selected.scrollIntoView({ block: "nearest" });
  });
}
