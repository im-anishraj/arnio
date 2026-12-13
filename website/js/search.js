const searchInput = document.getElementById("docs-search");
const resultsBox = document.getElementById("search-results");

if (searchInput && resultsBox) {
  searchInput.setAttribute("aria-controls", "search-results");
  searchInput.setAttribute("aria-expanded", "false");
  searchInput.setAttribute("aria-autocomplete", "list");
  resultsBox.setAttribute("role", "listbox");
  resultsBox.id = "search-results";

  const searchIndex = [
    { title: "Install Arnio", page: "docs.html#install" },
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

  let selectedIndex = -1;

  function closeResults() {
    selectedIndex = -1;
    resultsBox.classList.remove("show");

    resultsBox
      .querySelectorAll(".search-result.active")
      .forEach((result) => {
        result.classList.remove("active");
      });
  }

  function render(items) {
    resultsBox.innerHTML = "";

    if (!items.length) {
      resultsBox.classList.remove("show");
      searchInput.setAttribute("aria-expanded", "false");
      return;
    }

    resultsBox.setAttribute("role", "listbox");

    items.forEach((item, idx) => {
      const div = document.createElement("div");
      div.className = "search-result";
      div.setAttribute("role", "option");
      div.setAttribute("tabindex", "-1");
      div.setAttribute("id", `search-result-${idx}`);
      div.textContent = item.title;

      resultsBox.appendChild(link);
    });

    resultsBox.classList.add("show");
    searchInput.setAttribute("aria-expanded", "true");
  }

  searchInput.addEventListener("input", (e) => {
    const q = e.target.value.toLowerCase();

    if (!q) {
      resultsBox.classList.remove("show");
      searchInput.setAttribute("aria-expanded", "false");
      return;
    }

    const matches = searchIndex.filter((item) =>
      item.title.toLowerCase().includes(q),
    );

    selectedIndex = -1;
    render(matches);
  });

  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      searchInput.focus();
    }

    if (
      document.activeElement !== searchInput &&
      !resultsBox.contains(document.activeElement)
    ) {
      return;
    }

    const results = [...document.querySelectorAll(".search-result")];

    if (!resultsBox.classList.contains("show") || !results.length) {
      return;
    }

    if (e.key === "ArrowDown") {
      e.preventDefault();
      selectedIndex = (selectedIndex + 1) % results.length;
    }

    if (e.key === "ArrowUp") {
      e.preventDefault();
      selectedIndex = (selectedIndex - 1 + results.length) % results.length;
    }

    results.forEach((r) => {
      r.classList.remove("active");
      r.setAttribute("aria-selected", "false");
    });

    if (selectedIndex >= 0) {
      results[selectedIndex].classList.add("active");
      results[selectedIndex].focus();
      results[selectedIndex].setAttribute("aria-selected", "true");
    }

    if (e.key === "Enter" && selectedIndex >= 0 && results.length > 0) {
      e.preventDefault();
      results[selectedIndex].click();
    }

    if (e.key === "Escape") {
      closeResults();
      searchInput.blur();
      return;
    }

    if (e.key === "Enter" && !resultsBox.classList.contains("show")) {
      return;
    }
  });
}
