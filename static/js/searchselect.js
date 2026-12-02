/* Type-to-search dropdowns.
   Any <select data-searchable> becomes a text box with a filtered, alphabetical list.
   Every typed word must appear somewhere in the option text (any order, any case), so
   "choc milk" finds "Milk, Chocolate 500ml". The original <select> stays in the page and
   is what gets submitted, so forms and the server code work exactly as before. */
(function () {
  var MAX_ROWS = 100;

  function words(text) {
    return text.toLowerCase().split(/\s+/).filter(Boolean);
  }

  function matches(label, terms) {
    var lower = label.toLowerCase();
    return terms.every(function (term) { return lower.indexOf(term) !== -1; });
  }

  // Ranges of `label` to highlight, merged so overlapping matches become one.
  function highlightRanges(label, terms) {
    var lower = label.toLowerCase();
    var ranges = [];
    terms.forEach(function (term) {
      var at = lower.indexOf(term);
      while (at !== -1) {
        ranges.push([at, at + term.length]);
        at = lower.indexOf(term, at + term.length);
      }
    });
    ranges.sort(function (a, b) { return a[0] - b[0]; });
    var merged = [];
    ranges.forEach(function (range) {
      var last = merged[merged.length - 1];
      if (last && range[0] <= last[1]) last[1] = Math.max(last[1], range[1]);
      else merged.push([range[0], range[1]]);
    });
    return merged;
  }

  function fillRow(target, label, terms) {
    target.textContent = "";
    var position = 0;
    highlightRanges(label, terms).forEach(function (range) {
      if (range[0] > position) target.appendChild(document.createTextNode(label.slice(position, range[0])));
      var mark = document.createElement("mark");
      mark.textContent = label.slice(range[0], range[1]);
      target.appendChild(mark);
      position = range[1];
    });
    if (position < label.length) target.appendChild(document.createTextNode(label.slice(position)));
  }

  function enhance(select) {
    if (select.dataset.ssReady) return;
    select.dataset.ssReady = "1";

    var blank = null;
    var options = [];
    Array.prototype.forEach.call(select.options, function (option) {
      if (option.value === "") blank = option;
      else options.push({ value: option.value, label: option.textContent.trim() });
    });
    var blankText = blank ? blank.textContent.trim() : "";
    var blankIsMeaningful = blankText !== "" && !/^[-\s]*$/.test(blankText); // "All products", "Walk-in customer"
    var placeholder = select.dataset.placeholder || (blankIsMeaningful ? blankText : "Type to search...");

    var wrap = document.createElement("div");
    wrap.className = "ss";
    var input = document.createElement("input");
    input.type = "text";
    input.className = "form-control ss-input";
    input.autocomplete = "off";
    input.placeholder = placeholder;
    input.id = (select.id || "ss" + Math.random().toString(36).slice(2)) + "-search";
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    var clear = document.createElement("button");
    clear.type = "button";
    clear.className = "ss-clear";
    clear.setAttribute("aria-label", "Clear");
    clear.textContent = "\u00d7";
    var list = document.createElement("ul");
    list.className = "ss-list";
    list.setAttribute("role", "listbox");
    list.hidden = true;
    wrap.appendChild(input);
    wrap.appendChild(clear);
    wrap.appendChild(list);
    select.parentNode.insertBefore(wrap, select);
    select.style.display = "none";

    // A hidden required <select> would block the form without a message, so the text box carries it.
    input.required = select.required;
    select.required = false;
    if (select.id) {
      var label = document.querySelector('label[for="' + select.id + '"]');
      if (label) label.setAttribute("for", input.id);
    }

    var rows = [];   // what the list currently shows: {value, label}
    var active = -1;

    function selectedLabel() {
      for (var i = 0; i < options.length; i++) if (options[i].value === select.value) return options[i].label;
      return "";
    }
    function sync() {
      input.value = selectedLabel();
      clear.style.display = select.value ? "" : "none";
    }
    function close() {
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      active = -1;
    }
    function setActive(index) {
      active = index;
      Array.prototype.forEach.call(list.children, function (item) {
        var on = Number(item.dataset.index) === index;
        item.classList.toggle("active", on);
        item.setAttribute("aria-selected", on ? "true" : "false");
        if (on) item.scrollIntoView({ block: "nearest" });
      });
    }
    function choose(row) {
      select.value = row.value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      sync();
      close();
    }
    function note(text) {
      var item = document.createElement("li");
      item.className = "ss-note";
      item.textContent = text;
      list.appendChild(item);
    }
    function render(query) {
      var terms = words(query);
      list.textContent = "";
      rows = [];
      if (blankIsMeaningful && !terms.length) rows.push({ value: "", label: blankText });
      var found = options.filter(function (option) { return matches(option.label, terms); });
      var shown = found.slice(0, MAX_ROWS);
      shown.forEach(function (option) { rows.push(option); });
      rows.forEach(function (row, index) {
        var item = document.createElement("li");
        item.setAttribute("role", "option");
        item.dataset.index = String(index);
        fillRow(item, row.label, row.value === "" ? [] : terms);
        item.addEventListener("click", function () { choose(row); });
        list.appendChild(item);
      });
      if (found.length > MAX_ROWS) note("Keep typing to narrow down (" + (found.length - MAX_ROWS) + " more)");
      if (!found.length) note("No matches");
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      var current = rows.findIndex(function (row) { return row.value === select.value && row.value !== ""; });
      setActive(!terms.length && current >= 0 ? current : (rows.length ? 0 : -1));
    }

    input.addEventListener("focus", function () { input.select(); render(""); });
    input.addEventListener("click", function () { if (list.hidden) render(""); });
    input.addEventListener("input", function () { render(input.value); });
    input.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (list.hidden) { render(""); return; }
        var step = event.key === "ArrowDown" ? 1 : -1;
        if (rows.length) setActive((active + step + rows.length) % rows.length);
      } else if (event.key === "Enter") {
        if (!list.hidden && active >= 0 && rows[active]) { event.preventDefault(); choose(rows[active]); }
      } else if (event.key === "Escape") {
        close();
        sync();
      } else if (event.key === "Tab") {
        // Tab accepts the highlighted match when something was typed.
        if (!list.hidden && active >= 0 && rows[active] && input.value !== selectedLabel()) choose(rows[active]);
      }
    });
    // Keep focus in the box while clicking inside the list.
    list.addEventListener("mousedown", function (event) { event.preventDefault(); });
    wrap.addEventListener("focusout", function (event) {
      if (!wrap.contains(event.relatedTarget)) { close(); sync(); }
    });
    clear.addEventListener("click", function () {
      if (blank) select.value = ""; else select.selectedIndex = -1;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      sync();
      input.focus();
    });
    sync();
  }

  if (typeof document !== "undefined") {
    var start = function () { document.querySelectorAll("select[data-searchable]").forEach(enhance); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
  }
  if (typeof module !== "undefined") module.exports = { words: words, matches: matches, highlightRanges: highlightRanges };
})();
