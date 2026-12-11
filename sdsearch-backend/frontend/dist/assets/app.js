const $ = (selector, root = document) => root.querySelector(selector);
const make = (tag, className, text) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
};

const elements = {
  home: $("#home"),
  homeSearch: $("#home-search"),
  resultsView: $("#results-view"),
  resultsSearch: $("#results-search"),
  savedView: $("#saved-view"),
  searchForm: $("#search-form"),
  query: $("#query"),
  suggestions: $("#suggestions"),
  results: $("#results"),
  resultStatus: $("#result-status"),
  pagination: $("#pagination"),
  sort: $("#sort"),
  filters: $("#filter-form"),
  savedList: $("#saved-list"),
  savedCount: $("#saved-count"),
  toast: $("#toast"),
};

const savedPagesKey = "sdsearch.saved-pages";
const preferencesKey = "sdsearch.preferences";
const defaultConfig = {
  apiBase: "/api/v1",
  maxQueryLength: 256,
  defaultLimit: 10,
  maxLimit: 50,
  suggestionLimit: 6,
};

let config = defaultConfig;
let preferences = { limit: defaultConfig.defaultLimit, openNewTab: false };
let searchController;
let suggestionController;
let suggestionTimer;
let toastTimer;
let renderId = 0;
let activeSuggestion = -1;
let suggestions = [];
let currentResults = [];
let suggestionWarningShown = false;

function showToast(message) {
  elements.toast.textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    elements.toast.textContent = "";
  }, 3200);
}

function readStorage(key, fallback) {
  try {
    const value = localStorage.getItem(key);
    return value ? JSON.parse(value) : fallback;
  } catch (error) {
    console.warn(`Unable to read ${key} from local storage`, error);
    showToast("Browser storage is unavailable; saved data may not persist.");
    return fallback;
  }
}

function writeStorage(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch (error) {
    console.warn(`Unable to write ${key} to local storage`, error);
    showToast("Browser storage is unavailable; this change was not saved.");
    return false;
  }
}

async function loadConfig() {
  try {
    const response = await fetch(new URL("../web-config.json", import.meta.url), {
      headers: { Accept: "application/json" },
      cache: "no-cache",
    });
    if (!response.ok) throw new Error(`Configuration request failed (${response.status})`);
    const value = await response.json();
    if (!value || typeof value.apiBase !== "string") {
      throw new Error("web-config.json must provide an apiBase path or URL");
    }
    const apiBase = new URL(value.apiBase, window.location.origin);
    if (!["http:", "https:"].includes(apiBase.protocol)) {
      throw new Error("The API base must use HTTP or HTTPS");
    }
    return { ...defaultConfig, ...value };
  } catch (error) {
    console.error("Unable to load frontend configuration", error);
    showToast("Using default API settings because frontend configuration could not be loaded.");
    return defaultConfig;
  }
}

async function api(path, { params, signal } = {}) {
  const url = new URL(`${config.apiBase.replace(/\/$/, "")}${path}`, window.location.origin);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== "" && value !== undefined && value !== null) {
        url.searchParams.set(key, String(value));
      }
    }
  }

  const response = await fetch(url, {
    headers: { Accept: "application/json" },
    signal,
  });
  let payload;
  try {
    payload = await response.json();
  } catch (error) {
    throw new Error(`The API returned an unreadable response (${response.status}).`, { cause: error });
  }
  if (!response.ok || payload?.success !== true) {
    const message = payload?.error?.details || payload?.message || `Request failed (${response.status})`;
    throw new Error(message);
  }
  return payload.data;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `./assets/icons.svg#${name}`);
  svg.append(use);
  return svg;
}

function safeWebUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

function configureLink(link, url) {
  const safeUrl = safeWebUrl(url);
  if (!safeUrl) {
    link.removeAttribute("href");
    link.setAttribute("aria-disabled", "true");
    return;
  }
  link.href = safeUrl;
  if (preferences.openNewTab) {
    link.target = "_blank";
    link.rel = "noopener noreferrer";
  }
}

function dateLabel(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" }).format(date);
}

function appendHighlightedText(container, text, terms) {
  const source = String(text || "");
  const lower = source.toLocaleLowerCase();
  const ranges = [];
  for (const term of Array.isArray(terms) ? terms : []) {
    const needle = String(term).trim().toLocaleLowerCase();
    if (!needle) continue;
    let start = 0;
    while ((start = lower.indexOf(needle, start)) !== -1) {
      ranges.push([start, start + needle.length]);
      start += needle.length;
    }
  }
  ranges.sort((left, right) => left[0] - right[0] || right[1] - left[1]);
  const merged = [];
  for (const range of ranges) {
    const last = merged[merged.length - 1];
    if (last && range[0] <= last[1]) last[1] = Math.max(last[1], range[1]);
    else merged.push([...range]);
  }

  let cursor = 0;
  for (const [start, end] of merged) {
    container.append(document.createTextNode(source.slice(cursor, start)));
    container.append(make("mark", "", source.slice(start, end)));
    cursor = end;
  }
  container.append(document.createTextNode(source.slice(cursor)));
}

function currentRoute() {
  const params = new URLSearchParams(window.location.search);
  return {
    params,
    query: (params.get("q") || "").trim(),
    view: params.get("view") === "saved" ? "saved" : "explore",
  };
}

function setNavigation(view) {
  $("#explore-nav").removeAttribute("aria-current");
  $("#saved-nav").removeAttribute("aria-current");
  (view === "explore" ? $("#explore-nav") : $("#saved-nav"))
    .setAttribute("aria-current", "page");
}

function navigate(params, { replace = false, focus = false } = {}) {
  const query = params.toString();
  const next = `${window.location.pathname}${query ? `?${query}` : ""}`;
  if (replace) history.replaceState(null, "", next);
  else history.pushState(null, "", next);
  renderRoute({ focus });
}

function updateSavedCount() {
  const count = savedPages().length;
  elements.savedCount.textContent = String(count);
  elements.savedCount.hidden = count === 0;
}

function resultRow(result, saved = false) {
  const row = make("article", "result-row");
  const copy = make("div", "row-copy");
  const source = make("div", "result-source");
  source.append(icon("globe"));
  const domainLink = make("a", "", result.domain || result.url || "Web page");
  configureLink(domainLink, result.url || result.canonical_url);
  source.append(domainLink);
  const date = dateLabel(result.published_at);
  if (date) {
    source.append(make("span", "", "|"));
    source.append(make("time", "", date));
  }

  const heading = make("h2");
  const titleLink = make("a", "", result.title || result.url || "Untitled page");
  configureLink(titleLink, result.url || result.canonical_url);
  heading.append(titleLink);

  copy.append(source, heading);
  if (result.snippet || result.description) {
    const snippet = make("p");
    appendHighlightedText(snippet, result.snippet || result.description, result.highlighted_terms);
    copy.append(snippet);
  }

  const tools = make("div", "row-tools");
  if (!saved) {
    const bookmark = make("button", "tool");
    bookmark.type = "button";
    bookmark.dataset.action = "bookmark";
    bookmark.dataset.id = result.id;
    bookmark.setAttribute("aria-label", "Save page");
    bookmark.setAttribute("aria-pressed", isSaved(result.id) ? "true" : "false");
    bookmark.title = isSaved(result.id) ? "Remove saved page" : "Save page";
    bookmark.append(icon("bookmark"));
    tools.append(bookmark);
  }

  const details = make("button", "tool");
  details.type = "button";
  details.dataset.action = "details";
  details.dataset.id = result.id;
  details.setAttribute("aria-label", "View page details");
  details.title = "View page details";
  details.append(icon("info"));
  tools.append(details);
  row.append(copy, tools);
  return row;
}

function savedPages() {
  const value = readStorage(savedPagesKey, []);
  return Array.isArray(value) ? value.filter((page) => page && page.id) : [];
}

function isSaved(id) {
  return savedPages().some((page) => page.id === id);
}

function toggleSaved(result) {
  const saved = savedPages();
  const index = saved.findIndex((page) => page.id === result.id);
  if (index >= 0) {
    saved.splice(index, 1);
    if (!writeStorage(savedPagesKey, saved)) return;
    showToast("Removed from saved pages.");
  } else {
    saved.unshift({
      id: result.id,
      title: result.title,
      url: result.url,
      domain: result.domain,
      snippet: result.snippet,
      highlighted_terms: result.highlighted_terms,
      published_at: result.published_at,
      saved_at: new Date().toISOString(),
    });
    if (!writeStorage(savedPagesKey, saved)) return;
    showToast("Page saved on this device.");
  }
  updateSavedCount();
  const route = currentRoute();
  if (route.view === "saved") renderSaved();
  else {
    const button = [...elements.results.querySelectorAll('[data-action="bookmark"]')]
      .find((item) => item.dataset.id === result.id);
    if (button) {
      const active = isSaved(result.id);
      button.setAttribute("aria-pressed", String(active));
      button.setAttribute("aria-label", active ? "Remove saved page" : "Save page");
      button.title = active ? "Remove saved page" : "Save page";
    }
  }
}

function renderSaved() {
  const pages = savedPages();
  elements.savedList.replaceChildren();
  if (!pages.length) {
    elements.savedList.append(emptyState(
      "Nothing saved yet",
      "Bookmark a search result to keep it here on this device.",
      "bookmark",
    ));
    return;
  }
  for (const page of pages) elements.savedList.append(resultRow(page, true));
}

function emptyState(title, message, symbol = "search") {
  const section = make("section", "empty-state");
  section.append(icon(symbol), make("h2", "", title), make("p", "", message));
  return section;
}

function setFilterDialog(params) {
  for (const name of ["domain", "language", "date_from", "date_to"]) {
    elements.filters.elements.namedItem(name).value = params.get(name) || "";
  }
}

function renderActiveFilters(params) {
  const container = $("#active-filters");
  container.replaceChildren();
  const labels = {
    domain: "Domain",
    language: "Language",
    date_from: "From",
    date_to: "Through",
  };
  let count = 0;
  for (const key of Object.keys(labels)) {
    const value = params.get(key);
    if (!value) continue;
    count += 1;
    const chip = make("button", "filter-chip");
    chip.type = "button";
    chip.dataset.removeFilter = key;
    chip.append(document.createTextNode(`${labels[key]}: ${value} `), icon("close"));
    container.append(chip);
  }
  const badge = $("#filter-count");
  badge.textContent = String(count);
  badge.hidden = count === 0;
}

function renderPagination(pagination) {
  const container = elements.pagination;
  container.replaceChildren();
  if (!pagination || pagination.total_pages < 2) {
    container.hidden = true;
    return;
  }
  container.hidden = false;
  const route = currentRoute();
  const button = (label, page, disabled, symbol) => {
    const control = make("button", "secondary");
    control.type = "button";
    control.dataset.page = String(page);
    control.disabled = disabled;
    if (symbol) control.append(icon(symbol));
    control.append(document.createTextNode(label));
    return control;
  };
  container.append(button("Previous", pagination.page - 1, !pagination.has_previous, "left"));
  container.append(make("span", "", `Page ${pagination.page} of ${pagination.total_pages}`));
  container.append(button("Next", pagination.page + 1, !pagination.has_next, "right"));
  container.dataset.query = route.query;
}

function renderResults(data, params) {
  currentResults = data.results;
  elements.results.replaceChildren();
  renderActiveFilters(params);
  const resultCount = new Intl.NumberFormat().format(data.total_results);
  const duration = Number.isFinite(data.execution_time_ms)
    ? ` in ${Math.round(data.execution_time_ms)} ms`
    : "";
  const scope = data.count_scope === "deduplicated_candidates"
    ? " within the indexed candidate window"
    : "";
  elements.resultStatus.textContent = `${resultCount} ${data.total_results === 1 ? "result" : "results"}${scope}${duration}.`;
  if (data.candidate_limit_reached) {
    elements.resultStatus.append(document.createTextNode(" The index limit was reached; there may be more matches."));
  }

  if (!data.results.length) {
    elements.results.append(emptyState(
      "No matching pages",
      "Try a broader query or remove one of the filters. SDSearch searches pages in its own index.",
    ));
  } else {
    for (const result of data.results) elements.results.append(resultRow(result));
  }
  renderPagination(data.pagination);
}

async function runSearch(params, id) {
  searchController?.abort();
  searchController = new AbortController();
  elements.results.replaceChildren();
  currentResults = [];
  elements.pagination.replaceChildren();
  elements.pagination.hidden = true;
  elements.resultStatus.textContent = "Searching the index...";
  renderActiveFilters(params);

  const request = Object.fromEntries(
    ["q", "page", "sort", "domain", "language", "date_from", "date_to"]
      .map((key) => [key, params.get(key)]),
  );
  request.limit = Number(params.get("limit")) || preferences.limit;
  try {
    const data = await api("/search", { params: request, signal: searchController.signal });
    if (id !== renderId) return;
    renderResults(data, params);
  } catch (error) {
    if (error.name === "AbortError" || id !== renderId) return;
    console.error("Search request failed", error);
    elements.resultStatus.textContent = "The search could not be completed.";
    currentResults = [];
    elements.results.replaceChildren(emptyState("Search unavailable", error.message));
  }
}

async function renderRoute({ focus = false } = {}) {
  const id = ++renderId;
  const route = currentRoute();
  const hasQuery = route.query.length > 0;
  const isResults = route.view === "explore" && hasQuery;
  suggestionController?.abort();
  hideSuggestions();
  if (!isResults) {
    searchController?.abort();
    currentResults = [];
  }
  elements.home.hidden = route.view !== "explore" || hasQuery;
  elements.resultsView.hidden = !isResults;
  elements.savedView.hidden = route.view !== "saved";
  setNavigation(route.view);
  if (elements.query.value !== route.query) elements.query.value = route.query;

  const host = isResults ? elements.resultsSearch : elements.homeSearch;
  if (elements.searchForm.parentElement !== host) host.append(elements.searchForm);
  if (isResults) {
    $("#result-heading").textContent = `Results for "${route.query}"`;
    elements.sort.value = route.params.get("sort") || "relevance";
    setFilterDialog(route.params);
    await runSearch(route.params, id);
  } else if (route.view === "saved") {
    renderSaved();
  } else {
    hideSuggestions();
  }
  updateSavedCount();
  if (focus) elements.query.focus();
}

function hideSuggestions() {
  elements.suggestions.hidden = true;
  elements.query.setAttribute("aria-expanded", "false");
  elements.query.removeAttribute("aria-activedescendant");
  activeSuggestion = -1;
}

function renderSuggestions(items) {
  suggestions = items;
  activeSuggestion = -1;
  elements.suggestions.replaceChildren();
  for (const [index, item] of items.entries()) {
    const option = make("li", "", item);
    option.id = `suggestion-${index}`;
    option.setAttribute("role", "option");
    option.setAttribute("aria-selected", "false");
    option.append(icon("search"));
    option.addEventListener("pointerdown", (event) => event.preventDefault());
    option.addEventListener("click", () => submitQuery(item));
    elements.suggestions.append(option);
  }
  elements.suggestions.hidden = items.length === 0;
  elements.query.setAttribute("aria-expanded", String(items.length > 0));
}

async function fetchSuggestions(value) {
  suggestionController?.abort();
  const trimmed = value.trim();
  if (!trimmed) {
    hideSuggestions();
    return;
  }
  suggestionController = new AbortController();
  try {
    const data = await api("/search/suggestions", {
      params: { q: trimmed, limit: config.suggestionLimit },
      signal: suggestionController.signal,
    });
    if (elements.query.value.trim() !== trimmed) return;
    renderSuggestions(Array.isArray(data.suggestions) ? data.suggestions : []);
  } catch (error) {
    if (error.name !== "AbortError") {
      console.error("Search suggestions are unavailable", error);
      if (!suggestionWarningShown) {
        suggestionWarningShown = true;
        showToast("Search suggestions are temporarily unavailable.");
      }
      hideSuggestions();
    }
  }
}

function moveSuggestion(direction) {
  if (elements.suggestions.hidden || !suggestions.length) return false;
  activeSuggestion = activeSuggestion < 0
    ? (direction > 0 ? 0 : suggestions.length - 1)
    : (activeSuggestion + direction + suggestions.length) % suggestions.length;
  for (const [index, option] of [...elements.suggestions.children].entries()) {
    const selected = index === activeSuggestion;
    option.setAttribute("aria-selected", String(selected));
    if (selected) {
      elements.query.setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({ block: "nearest" });
    }
  }
  return true;
}

function submitQuery(query) {
  const value = String(query || "").trim();
  if (!value) {
    elements.query.focus();
    return;
  }
  const params = new URLSearchParams();
  params.set("q", value.slice(0, config.maxQueryLength));
  params.set("limit", String(preferences.limit));
  navigate(params);
}

function openDialog(id) {
  const dialog = document.getElementById(id);
  if (dialog && !dialog.open) dialog.showModal();
  if (id === "settings") {
    $("#preferred-limit").value = String(preferences.limit);
    $("#preferred-tab").checked = preferences.openNewTab;
  }
  if (id === "filters") setFilterDialog(currentRoute().params);
  if (id === "status") refreshStatus();
}

async function refreshStatus() {
  const message = $("#status-message");
  const stats = $("#index-stats");
  const light = $("#status-light");
  const label = $("#status-label");
  message.textContent = "Checking API and index...";
  stats.replaceChildren();
  light.className = "";
  label.textContent = "Checking index";
  try {
    const [health, overview] = await Promise.all([api("/health"), api("/statistics")]);
    light.className = health.database_ready ? "ready" : "offline";
    label.textContent = health.database_ready ? "Index available" : "Index unavailable";
    message.textContent = health.database_ready
      ? "The search API is ready."
      : "The API is responding, but the database is not ready.";
    const values = [
      ["Indexed pages", overview.total_indexed_webpages],
      ["Active pages", overview.active_indexed_webpages],
      ["Discovered domains", overview.total_discovered_domains],
    ];
    for (const [name, value] of values) {
      const row = make("div");
      row.append(make("dt", "", name), make("dd", "", new Intl.NumberFormat().format(value)));
      stats.append(row);
    }
  } catch (error) {
    console.error("Index status request failed", error);
    light.className = "offline";
    label.textContent = "Index unavailable";
    message.textContent = `Could not connect to the search API: ${error.message}`;
  }
}

async function showPageDetails(id) {
  const dialog = $("#page-info");
  const content = $("#page-content");
  content.replaceChildren(make("p", "", "Loading page details..."));
  dialog.showModal();
  try {
    const page = await api(`/webpages/${encodeURIComponent(id)}`);
    content.replaceChildren();
    const fields = [
      ["Domain", page.domain],
      ["Language", page.language || "Not specified"],
      ["Published", dateLabel(page.published_at) || "Not specified"],
      ["Last crawled", dateLabel(page.last_crawled_at) || "Not specified"],
    ];
    const list = make("dl", "stat-list");
    for (const [name, value] of fields) {
      const row = make("div");
      row.append(make("dt", "", name), make("dd", "", String(value)));
      list.append(row);
    }
    const description = make("p", "", page.description || "No description is available.");
    const link = make("a", "secondary", "Visit page");
    configureLink(link, page.canonical_url || page.url);
    link.style.marginTop = "14px";
    content.append(make("h3", "", page.title || "Untitled page"), description, list, link);
  } catch (error) {
    console.error("Unable to retrieve page details", error);
    content.replaceChildren(make("p", "", `Page details could not be loaded: ${error.message}`));
  }
}

function initPreferences() {
  const savedPreferences = readStorage(preferencesKey, {});
  const stored = savedPreferences && typeof savedPreferences === "object" && !Array.isArray(savedPreferences)
    ? savedPreferences
    : {};
  const maxLimit = Number(config.maxLimit) || defaultConfig.maxLimit;
  const allowedLimits = [5, 10, 20, 50].filter((value) => value <= maxLimit);
  if (maxLimit > 0 && !allowedLimits.includes(maxLimit)) allowedLimits.push(maxLimit);
  const limitInput = $("#preferred-limit");
  for (const limit of allowedLimits.sort((a, b) => a - b)) {
    limitInput.append(new Option(`${limit} results`, String(limit)));
  }
  const defaultLimit = Math.min(Number(config.defaultLimit) || 10, maxLimit);
  const storedLimit = Number(stored.limit);
  preferences = {
    limit: allowedLimits.includes(storedLimit) ? storedLimit : defaultLimit,
    openNewTab: stored.openNewTab === true,
  };
  elements.query.maxLength = Number(config.maxQueryLength) || defaultConfig.maxQueryLength;
}

elements.searchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submitQuery(elements.query.value);
});

elements.query.addEventListener("input", () => {
  clearTimeout(suggestionTimer);
  if (!elements.query.value.trim()) {
    hideSuggestions();
    return;
  }
  suggestionTimer = setTimeout(() => fetchSuggestions(elements.query.value), 180);
});

elements.query.addEventListener("keydown", (event) => {
  if (event.key === "ArrowDown" && moveSuggestion(1)) event.preventDefault();
  else if (event.key === "ArrowUp" && moveSuggestion(-1)) event.preventDefault();
  else if (event.key === "Escape") hideSuggestions();
  else if (event.key === "Enter" && activeSuggestion >= 0 && suggestions[activeSuggestion]) {
    event.preventDefault();
    submitQuery(suggestions[activeSuggestion]);
  }
});

elements.query.addEventListener("blur", () => setTimeout(hideSuggestions, 120));

document.addEventListener("click", (event) => {
  const target = event.target.closest("button, a");
  if (!target) return;

  if (target.matches("[data-nav]")) {
    const destination = new URL(target.href, window.location.href);
    if (destination.origin === window.location.origin && destination.pathname === window.location.pathname) {
      event.preventDefault();
      history.pushState(null, "", `${destination.pathname}${destination.search}`);
      renderRoute();
    }
    return;
  }
  if (target.dataset.dialog) {
    openDialog(target.dataset.dialog);
    return;
  }
  if (target.hasAttribute("data-close")) {
    target.closest("dialog")?.close();
    return;
  }
  if (target.dataset.action === "bookmark") {
    const result = currentResults.find((page) => page.id === target.dataset.id);
    if (result) toggleSaved(result);
    return;
  }
  if (target.dataset.action === "details") {
    showPageDetails(target.dataset.id);
    return;
  }
  if (target.dataset.page) {
    const params = new URLSearchParams(window.location.search);
    params.set("page", target.dataset.page);
    navigate(params);
    return;
  }
  if (target.dataset.removeFilter) {
    const params = new URLSearchParams(window.location.search);
    params.delete(target.dataset.removeFilter);
    params.set("page", "1");
    navigate(params);
  }
});

elements.sort.addEventListener("change", () => {
  const params = new URLSearchParams(window.location.search);
  params.set("sort", elements.sort.value);
  params.set("page", "1");
  navigate(params);
});

elements.filters.addEventListener("submit", (event) => {
  event.preventDefault();
  const params = new URLSearchParams(window.location.search);
  for (const [key, value] of new FormData(elements.filters).entries()) {
    if (String(value).trim()) params.set(key, String(value).trim());
    else params.delete(key);
  }
  params.set("page", "1");
  $("#filters").close();
  navigate(params);
});

$("#reset-filters").addEventListener("click", () => {
  const params = new URLSearchParams(window.location.search);
  for (const key of ["domain", "language", "date_from", "date_to"]) params.delete(key);
  params.set("page", "1");
  $("#filters").close();
  navigate(params);
});

$("#preferences-form").addEventListener("submit", (event) => {
  event.preventDefault();
  preferences = {
    limit: Number($("#preferred-limit").value),
    openNewTab: $("#preferred-tab").checked,
  };
  if (!writeStorage(preferencesKey, preferences)) return;
  $("#settings").close();
  const params = new URLSearchParams(window.location.search);
  if (params.has("q")) {
    params.set("limit", String(preferences.limit));
    params.set("page", "1");
    navigate(params, { replace: true });
  } else {
    renderRoute();
    showToast("Search preferences saved.");
  }
});

$("#refresh-status").addEventListener("click", refreshStatus);

document.addEventListener("keydown", (event) => {
  if (event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey) {
    const target = event.target;
    if (target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return;
    event.preventDefault();
    elements.query.focus();
  }
});

window.addEventListener("popstate", () => renderRoute());

const configReady = loadConfig();
configReady.then((loaded) => {
  config = loaded;
  initPreferences();
  renderRoute();
  refreshStatus();
});
