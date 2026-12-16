const overview = document.querySelector("#walk-overview");
const container = document.querySelector("#walk-map");
const start = JSON.parse(container.dataset.start);
const list = document.querySelector("#stops");

// Load Leaflet only when there is a walk. Planning and saving work without it.
function loadAsset(element, integrity) {
  return new Promise((resolve, reject) => {
    element.integrity = integrity;
    element.crossOrigin = "anonymous";
    element.onload = resolve;
    element.onerror = reject;
    document.head.append(element);
  });
}

async function setupMap() {
  const base = "https://unpkg.com/leaflet@1.9.4/dist/leaflet";
  const css = document.createElement("link");
  css.rel = "stylesheet";
  css.href = base + ".css";
  const script = document.createElement("script");
  script.src = base + ".js";
  await Promise.all([
    loadAsset(css, "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="),
    loadAsset(script, "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="),
  ]);

  overview.hidden = false;
  const accent = getComputedStyle(container).getPropertyValue("--accent").trim();
  const map = L.map(container, { scrollWheelZoom: false, zoomSnap: 0.25 });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  const route = L.layerGroup().addTo(map);
  L.circleMarker(start, {
    color: "white",
    weight: 3,
    fillColor: accent,
    fillOpacity: 1,
    radius: 7,
  }).bindTooltip("Start", { permanent: true, direction: "right", offset: [12, 0] }).addTo(map);

  let path;
  function fitRoute() {
    map.fitBounds(path, {
      paddingTopLeft: [56, 42],
      paddingBottomRight: [68, 44],
      maxZoom: 18,
      animate: false,
    });
  }
  map.on("resize", fitRoute);
  let zooming = false;
  map.on("zoomstart", () => { zooming = true; });
  map.on("zoomend", () => { zooming = false; });
  overview.querySelector("#fit-route").addEventListener("click", () => {
    // Leaflet ignores attempts to fit bounds during an active zoom.
    if (zooming) {
      map.once("zoomend", fitRoute);
    } else {
      fitRoute();
    }
  });

  return function drawRoute() {
    const items = Array.from(list.children);
    const points = items.map(item => JSON.parse(item.dataset.coordinates));
    path = [start, ...points];
    route.clearLayers();
    map.invalidateSize();
    fitRoute();
    L.polyline(path, { color: accent, weight: 4, dashArray: "6 8" }).addTo(route);

    for (const [index, item] of items.entries()) {
      const required = item.classList.contains("must-visit");
      const name = item.querySelector("h3").textContent;
      const label = document.createElement("span");
      label.textContent = required ? name + " · Must-visit" : name;
      const icon = L.divIcon({
        className: required ? "walk-pin must-visit" : "walk-pin",
        html: String(index + 1),
        iconSize: [30, 30],
      });
      const marker = L.marker(points[index], { icon, title: label.textContent });
      marker.bindPopup(label, { offset: [0, -12] }).addTo(route);
      marker.getElement().setAttribute("aria-label", `${index + 1}. ${label.textContent}`);
    }
  };
}

let mapReady;
async function updateMap() {
  if (!list.childElementCount) return;
  try {
    mapReady ??= setupMap();
    const drawRoute = await mapReady;
    drawRoute();
  } catch (error) {
    overview.hidden = true;
    console.warn("Walk map unavailable", error);
  }
}

// Shared walks already have a list. The trip form replaces it on each generation.
new MutationObserver(updateMap).observe(list, { childList: true });
updateMap();
