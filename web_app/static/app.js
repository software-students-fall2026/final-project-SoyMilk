const form = document.querySelector("#trip-form");
const button = form.querySelector("button");
const lockedPlace = document.querySelector("#locked-place");
const stopOptions = document.querySelector("#locked-place-options");
const placesStatus = document.querySelector("#places-status");
const status = document.querySelector("#status");
const results = document.querySelector("#results");
const summary = document.querySelector("#summary");
const stops = document.querySelector("#stops");
const downloadWalk = document.querySelector("#download-walk");
const saveButton = document.querySelector("#save-button");
const shareStatus = document.querySelector("#share-status");
const shareDetails = document.querySelector("#share-details");
const shareUrl = document.querySelector("#share-url");
const copyButton = document.querySelector("#copy-button");
const openShare = document.querySelector("#open-share");

let saveToken = null;
let busy = false;
let currentPlan = null;
let currentItinerary = null;
let placeCatalog = [];
let matches = [];
let activeMatch = -1;
let selectedStop = null;

const routeNotice = document.querySelector("#route-notice");

const currency = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

function money(cents) {
  return currency.format(cents / 100);
}

function setBusy(value) {
  busy = value;
  button.disabled = value;
  saveButton.disabled = value || !saveToken;
  copyButton.disabled = value || !shareUrl.value;
}

function resetShare() {
  saveToken = null;
  shareUrl.value = "";
  openShare.removeAttribute("href");
  shareDetails.hidden = true;
  shareStatus.textContent = "";
}

function searchableName(value) {
  return value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
    .replace(/['’]/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

function closeStopOptions() {
  activeMatch = -1;
  stopOptions.hidden = true;
  lockedPlace.setAttribute("aria-expanded", "false");
  lockedPlace.removeAttribute("aria-activedescendant");
}

function renderStopOptions() {
  closeStopOptions();
  const query = searchableName(lockedPlace.value);
  const words = query.split(" ");
  matches = query && !selectedStop ? placeCatalog
    .filter((place) => words.every((word) => place.searchName.includes(word)))
    .sort((left, right) => Number(right.searchName.startsWith(query)) - Number(left.searchName.startsWith(query)))
    .slice(0, 6) : [];

  stopOptions.replaceChildren(...matches.map((place, index) => {
    const option = document.createElement("li");
    option.id = `locked-place-option-${index}`;
    option.setAttribute("role", "option");
    option.setAttribute("aria-selected", "false");
    option.textContent = place.name;
    option.addEventListener("click", () => chooseStop(place));
    return option;
  }));
  stopOptions.hidden = matches.length === 0;
  lockedPlace.setAttribute("aria-expanded", String(!stopOptions.hidden));
  placesStatus.textContent = lockedPlace.value.trim() && !selectedStop && !matches.length
    ? "No matching stops." : "";
}

function chooseStop(place) {
  selectedStop = place;
  lockedPlace.value = place.name;
  lockedPlace.removeAttribute("aria-invalid");
  closeStopOptions();
  placesStatus.textContent = "";
}

lockedPlace.addEventListener("input", () => {
  selectedStop = null;
  lockedPlace.removeAttribute("aria-invalid");
  renderStopOptions();
});
lockedPlace.addEventListener("focus", renderStopOptions);
stopOptions.addEventListener("mousedown", (event) => event.preventDefault());
document.addEventListener("click", (event) => {
  // Keep the list in place until outside clicks reach their target.
  if (event.target !== lockedPlace && !stopOptions.contains(event.target)) closeStopOptions();
});

lockedPlace.addEventListener("keydown", (event) => {
  if (event.isComposing) return;
  if (event.key === "Tab") {
    closeStopOptions();
  } else if (event.key === "Escape" && !stopOptions.hidden) {
    event.preventDefault();
    closeStopOptions();
  } else if (event.key === "Enter" && activeMatch >= 0) {
    event.preventDefault();
    chooseStop(matches[activeMatch]);
  } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    if (stopOptions.hidden) renderStopOptions();
    if (stopOptions.hidden) return;
    event.preventDefault();
    stopOptions.children[activeMatch]?.setAttribute("aria-selected", "false");
    const step = event.key === "ArrowDown" ? 1 : -1;
    activeMatch = activeMatch < 0 && step < 0 ? matches.length - 1
      : (activeMatch + step + matches.length) % matches.length;
    const option = stopOptions.children[activeMatch];
    option.setAttribute("aria-selected", "true");
    lockedPlace.setAttribute("aria-activedescendant", option.id);
    option.scrollIntoView({ block: "nearest" });
  }
});

async function loadPlaces() {
  try {
    const response = await fetch(form.dataset.placesUrl);
    if (!response.ok) {
      throw new Error("Could not load the place catalog.");
    }

    const { places, categories } = await response.json();
    placeCatalog = places.map((place) => ({ ...place, searchName: searchableName(place.name) }));
    const interests = form.querySelector("#additional-interests");
    for (const label of interests.content.querySelectorAll("label")) {
      if (categories.includes(label.querySelector("input").value)) {
        interests.before(label);
      }
    }
    lockedPlace.disabled = false;
    placesStatus.textContent = "";
  } catch {
    placesStatus.textContent = "Could not load places. Refresh to try again.";
  }
}
function renderComparison(previous, next) {
  const panel = document.querySelector("#route-comparison");
  const message = document.querySelector("#comparison-status");
  const details = document.querySelector("#comparison-details");
  if (!panel || !message || !details) return;

  if (!previous) {
    panel.hidden = true;
    return;
  }

  const previousIds = new Set(previous.stops.map((stop) => stop.place.id));
  const nextIds = new Set(next.stops.map((stop) => stop.place.id));

  const added = next.stops.filter(
    (stop) => !previousIds.has(stop.place.id)
  );
  const removed = previous.stops.filter(
    (stop) => !nextIds.has(stop.place.id)
  );
  const kept = next.stops.filter(
    (stop) => previousIds.has(stop.place.id)
  );

  const names = (items) =>
    items.map((stop) => stop.place.name).join(", ") || "None";

  // Compare displayed details, order, totals, and must-visit selection.
  const signature = (route) => JSON.stringify([
    route.total_minutes,
    route.total_cost_cents,
    route.locked_place_id ?? null,
    route.stops.map((stop) => [
      stop.place.id,
      stop.place.name,
      stop.place.category,
      stop.place.coordinates,
      stop.place.cost_cents,
      stop.place.visit_minutes,
      stop.walk_minutes,
    ]),
  ]);

  const lines = [
    "Added stops: " + names(added),
    "Removed stops: " + names(removed),
    "Kept stops: " + names(kept),
    "Estimated cost: " + money(previous.total_cost_cents) +
      " → " + money(next.total_cost_cents),
    "Total time: " + previous.total_minutes +
      " min → " + next.total_minutes + " min",
  ];

    const previouslyKept = previous.stops.filter(
    (stop) => nextIds.has(stop.place.id)
  );

  if (kept.length >= 2) {
    const orderChanged = previouslyKept.some(
      (stop, index) => stop.place.id !== kept[index].place.id
    );

    lines.push(
      "Kept stop order: " + (orderChanged ? "Updated" : "Unchanged")
    );

    if (orderChanged) {
      const orderedNames = (items) =>
        items.map((stop) => stop.place.name).join(" → ");

      lines.push("Previous kept order: " + orderedNames(previouslyKept));
      lines.push("Current kept order: " + orderedNames(kept));
    }
  }

  const required = next.stops.find(
    (stop) => stop.place.id === next.locked_place_id
  );

  if (required) {
    lines.push("Must-visit stop: " + required.place.name);
  } else if (previous.locked_place_id) {
    lines.push("Must-visit requirement removed.");
  }

  const items = lines.map((line) => {
    const item = document.createElement("li");
    item.textContent = line;
    return item;
  });

  details.replaceChildren(...items);
  message.textContent = signature(previous) === signature(next)
    ? "No changes to this walk."
    : "Your walk was updated.";

  panel.hidden = false;
}

function renderItinerary(itinerary) {
  summary.textContent =
    `${itinerary.total_minutes} minutes · ` +
    `${money(itinerary.total_cost_cents)} estimated`;

  stops.replaceChildren();

  let origin = JSON.parse(form.dataset.start).join(",");
  for (const stop of itinerary.stops) {
    const item = document.createElement("li");
    const title = document.createElement("h3");
    const details = document.createElement("p");

    item.dataset.coordinates = JSON.stringify(stop.place.coordinates);
    item.classList.toggle("must-visit", stop.place.id === itinerary.locked_place_id);
    title.textContent = stop.place.name;
    details.textContent =
      `${stop.walk_minutes} min walk · ` +
      `${stop.place.visit_minutes} min visit · ` +
      money(stop.place.cost_cents);

    const destination = stop.place.coordinates.join(",");
    const params = new URLSearchParams({ api: "1", origin, destination, travelmode: "walking" });
    const directions = document.createElement("a");
    directions.className = "walking-directions";
    directions.href = `https://www.google.com/maps/dir/?${params}`;
    directions.target = "_blank";
    directions.rel = "noopener noreferrer";
    directions.textContent = "Walking directions";
    directions.setAttribute("aria-label", `Walking directions to ${stop.place.name}`);

    item.append(title, details, directions);
    stops.append(item);
    origin = destination;
  }

  // Export only the displayed route, without the token used to save it.
  const json = JSON.stringify({ itinerary }, null, 2);
  downloadWalk.href = "data:application/json;charset=utf-8," + encodeURIComponent(json);
  results.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;

  const fields = new FormData(form);
  const payload = {
    time_limit_minutes: Number(fields.get("time_limit_minutes")),
    budget_cents: Math.round(Number(fields.get("budget")) * 100),
    preferred_categories: fields.getAll("interests"),
  };

  if (!lockedPlace.disabled && lockedPlace.value.trim()) {
    if (selectedStop?.name !== lockedPlace.value) {
      const name = searchableName(lockedPlace.value);
      const exact = placeCatalog.filter((place) => place.searchName === name);
      if (exact.length !== 1) {
        lockedPlace.focus();
        lockedPlace.setAttribute("aria-invalid", "true");
        placesStatus.textContent = "Choose a matching stop or clear this field.";
        return;
      }
      chooseStop(exact[0]);
    }
    payload.locked_place_id = selectedStop.id;
  }

  setBusy(true);
  button.textContent = "Planning…";
  status.textContent = "Finding a walk for you…";

  routeNotice.textContent = currentPlan
    ? "Previous walk: planned for " +
      currentPlan.time_limit_minutes +
      " minutes with a " +
      money(currentPlan.budget_cents) +
      " budget. New settings have not been applied."
    : "";

  try {
    const response = await fetch(form.dataset.generateUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (response.status === 422) {
      status.textContent = payload.locked_place_id
        ? "No walk can include your must-visit stop with these settings. Try allowing more time, increasing your budget, or clearing the must-visit stop."
        : "No walk fits your time and budget. Try allowing more time or increasing your budget.";
      status.scrollIntoView({ block: "nearest" });
      return;
    }

    const data = await response.json();

    if (!response.ok) {
      status.textContent =
        data.error || "Could not generate a walk. Please try again.";
      return;
    }

    // Replace the previous route and share state only after success.
    renderItinerary(data.itinerary);
    renderComparison(currentItinerary, data.itinerary);
    currentItinerary = data.itinerary;

    resetShare();
    saveToken = data.save_token;
    currentPlan = payload;
    routeNotice.textContent = "";
    status.textContent = "Your walk is ready.";
  } catch {
    status.textContent =
      "Could not load your walk. Please check your connection and try again.";
  } finally {
    button.textContent = "Generate walk";
    setBusy(false);
  }
});

saveButton.addEventListener("click", async () => {
  if (busy || !saveToken) return;

  setBusy(true);
  saveButton.textContent = "Saving…";
  shareStatus.textContent = "Saving your walk…";

  try {
    const response = await fetch(results.dataset.saveUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ save_token: saveToken }),
    });

    const data = await response.json();

    if (!response.ok) {
      shareStatus.textContent =
        data.error || "Could not save your walk. Please try again.";
      return;
    }

    if (typeof data.share_path !== "string" || !data.share_path) {
      throw new Error("Missing share link.");
    }
    const url = new URL(data.share_path, window.location.origin);
    if (url.origin !== window.location.origin) {
      throw new Error("Invalid share link.");
    }

    shareUrl.value = url.href;
    openShare.href = url.href;
    shareDetails.hidden = false;
    shareStatus.textContent =
      "Walk saved. Share this link to reopen the same route.";
  } catch {
    shareStatus.textContent =
      "Could not save your walk. Please check your connection and try again.";
  } finally {
    saveButton.textContent = "Save walk";
    setBusy(false);
  }
});

copyButton.addEventListener("click", async () => {
  const url = shareUrl.value;
  if (busy || !url) return;

  copyButton.disabled = true;

  try {
    await navigator.clipboard.writeText(url);

    if (shareUrl.value === url) {
      shareStatus.textContent = "Link copied.";
    }
  } catch {
    if (shareUrl.value === url) {
      shareUrl.focus();
      shareUrl.select();
      shareStatus.textContent =
        "Please copy the selected link manually.";
    }
  } finally {
    copyButton.disabled = busy || !shareUrl.value;
  }
});

loadPlaces();
