/* Theme switching, small-screen menu and soft page transitions. */
(function () {
  var root = document.documentElement;
  var body = document.body;
  var dark = window.matchMedia("(prefers-color-scheme: dark)");
  var reducedQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
  // "on" always animates, "off" never does, "auto" follows the Windows "show animations" setting.
  function motionOff() {
    var choice = root.getAttribute("data-motion");
    return choice === "off" || (choice !== "on" && reducedQuery.matches);
  }
  function explainMotion() {
    var choice = root.getAttribute("data-motion") || "auto";
    var text = "";
    if (choice === "auto") {
      text = reducedQuery.matches
        ? "Windows has animations switched off, so Auto keeps them off. Choose On to play them anyway."
        : "Follows your Windows setting (animations are on).";
    }
    document.querySelectorAll("[data-motion-note]").forEach(function (note) { note.textContent = text; });
  }

  function read(key, fallback) {
    try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; }
  }
  function save(key, value) {
    try { localStorage.setItem(key, value); } catch (e) { /* storage unavailable */ }
  }
  function applyTheme(choice) {
    var useDark = choice === "dark" || (choice === "auto" && dark.matches);
    root.setAttribute("data-bs-theme", useDark ? "dark" : "light");
  }
  function markChoices() {
    var theme = read("sis-theme", "auto");
    var accent = read("sis-accent", "green");
    var motion = read("sis-motion", "auto");
    document.querySelectorAll("[data-motion-choice]").forEach(function (button) {
      button.classList.toggle("active", button.dataset.motionChoice === motion);
    });
    document.querySelectorAll("[data-theme-choice]").forEach(function (button) {
      button.classList.toggle("active", button.dataset.themeChoice === theme);
    });
    document.querySelectorAll("[data-accent-choice]").forEach(function (button) {
      button.classList.toggle("active", button.dataset.accentChoice === accent);
    });
  }
  function softSwitch() {
    if (motionOff()) return;
    root.classList.add("theme-anim");
    setTimeout(function () { root.classList.remove("theme-anim"); }, 350);
  }

  document.addEventListener("click", function (event) {
    var themeButton = event.target.closest("[data-theme-choice]");
    if (themeButton) {
      softSwitch();
      save("sis-theme", themeButton.dataset.themeChoice);
      applyTheme(themeButton.dataset.themeChoice);
      markChoices();
      return;
    }
    var motionButton = event.target.closest("[data-motion-choice]");
    if (motionButton) {
      save("sis-motion", motionButton.dataset.motionChoice);
      root.setAttribute("data-motion", motionButton.dataset.motionChoice);
      markChoices();
      explainMotion();
      return;
    }
    var accentButton = event.target.closest("[data-accent-choice]");
    if (accentButton) {
      softSwitch();
      save("sis-accent", accentButton.dataset.accentChoice);
      root.setAttribute("data-accent", accentButton.dataset.accentChoice);
      markChoices();
    }
  });

  if (dark.addEventListener) {
    dark.addEventListener("change", function () {
      if (read("sis-theme", "auto") === "auto") applyTheme("auto");
    });
  }
  markChoices();
  explainMotion();

  // Menu button and backdrop on small screens.
  var toggle = document.getElementById("menu-toggle");
  var backdrop = document.getElementById("backdrop");
  if (toggle) toggle.addEventListener("click", function () { body.classList.toggle("sidebar-open"); });
  if (backdrop) backdrop.addEventListener("click", function () { body.classList.remove("sidebar-open"); });

  // Fade the page out briefly when moving between sections and tabs.
  document.addEventListener("click", function (event) {
    var link = event.target.closest("a[data-soft]");
    if (!link || motionOff() || event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (link.target && link.target !== "_self") return;
    var href = link.getAttribute("href");
    if (!href || href.charAt(0) === "#") return;
    event.preventDefault();
    body.classList.add("leaving");
    body.classList.remove("sidebar-open");
    setTimeout(function () { window.location.href = href; }, 130);
  });
  window.addEventListener("pageshow", function () { body.classList.remove("leaving"); });
})();
