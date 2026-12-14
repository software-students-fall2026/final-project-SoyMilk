const form = document.querySelector("#trip-form");
const button = form.querySelector("button");
const lockedPlace = document.querySelector("#locked-place");
const placesStatus = document.querySelector("#places-status");
const status = document.querySelector("#status");
const results = document.querySelector("#results");
const summary = document.querySelector("#summary");
const stops = document.querySelector("#stops");
const saveButton = document.querySelector("#save-button");
const shareStatus = document.querySelector("#share-status");
const shareDetails = document.querySelector("#share-details");
const shareUrl = document.querySelector("#share-url");
const copyButton = document.querySelector("#copy-button");
const openShare = document.querySelector("#open-share");

let saveToken = null;
let busy = false;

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

async function loadPlaces() {
  try {
    const response = await fetch(form.dataset.placesUrl);

    if (!response.ok) {
      throw new Error("Could not load the place catalog.");
    }

    const { places } = await response.json();

    lockedPlace.append(
      ...places.map((place) => new Option(place.name, place.id))
    );

    lockedPlace.disabled = false;
    placesStatus.textContent = "";
    placesStatus.hidden = true;
  } catch {
    placesStatus.textContent =
      "Could not load places. Refresh to try again.";
  }
}

function renderItinerary(itinerary) {
  summary.textContent =
    `${itinerary.total_minutes} minutes · ` +
    `${money(itinerary.total_cost_cents)} estimated`;

  stops.replaceChildren();

  for (const stop of itinerary.stops) {
    const item = document.createElement("li");
    const title = document.createElement("h3");
    const details = document.createElement("p");

    title.textContent = stop.place.name;
    details.textContent =
      `${stop.walk_minutes} min walk · ` +
      `${stop.place.visit_minutes} min visit · ` +
      money(stop.place.cost_cents);

    item.append(title, details);
    stops.append(item);
  }

  results.hidden = false;
  window.renderRouteMap?.(itinerary);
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

  const lockedPlaceId = fields.get("locked_place_id");
  if (lockedPlaceId) {
    payload.locked_place_id = lockedPlaceId;
  }

  resetShare();
  setBusy(true);
  button.textContent = "Planning…";
  status.textContent = "Finding a walk for you…";
  results.hidden = true;

  try {
    const response = await fetch(form.dataset.generateUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const data = await response.json();

    if (!response.ok) {
      status.textContent =
        data.error || "Could not generate a walk. Please try again.";
      return;
    }

    renderItinerary(data.itinerary);
    saveToken = data.save_token;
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