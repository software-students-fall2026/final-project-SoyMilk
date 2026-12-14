(() => {
  let map = null;
  let routeLayers = null;

  function render(itinerary) {
    const container = document.querySelector("#route-map");
    const message = document.querySelector("#map-status");
    if (!container || !message) return;

    if (!window.L) {
      container.hidden = true;
      message.textContent =
        "Map unavailable. Your stop list is still available.";
      return;
    }

    try {
      const stops = itinerary.stops;
      const points = stops.map((stop) => stop.place.coordinates);
      if (!points.length) throw new Error("No stops.");

      container.hidden = false;
      message.textContent = "";

      if (!map) {
        map = L.map(container, { scrollWheelZoom: false });
        routeLayers = L.layerGroup().addTo(map);

        L.tileLayer(
          "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
          {
            maxZoom: 19,
            attribution:
              '&copy; <a href="https://www.openstreetmap.org/copyright">' +
              "OpenStreetMap</a> contributors",
          }
        )
          .on("tileerror", () => {
            message.textContent =
              "Map background unavailable. Your stop list is still available.";
          })
          .addTo(map);
      }

      routeLayers.clearLayers();

      L.polyline(points, {
        color: "#245b43",
        weight: 4,
        dashArray: "6, 8",
      }).addTo(routeLayers);

      stops.forEach((stop, index) => {
        const number = index + 1;
        const popup = document.createElement("p");
        popup.textContent = number + ". " + stop.place.name;

        L.marker(points[index], {
          title: "Stop " + number + ": " + stop.place.name,
          icon: L.divIcon({
            className: "route-stop-marker",
            html: String(number),
            iconSize: [36, 36],
            iconAnchor: [18, 18],
          }),
        })
          .bindPopup(popup)
          .addTo(routeLayers);
      });

      map.invalidateSize({ pan: false });
      map.fitBounds(L.latLngBounds(points), {
        padding: [28, 28],
        maxZoom: 17,
        animate: false,
      });
    } catch {
      container.hidden = true;
      message.textContent =
        "Map unavailable. Your stop list is still available.";
    }
  }

  window.renderRouteMap = render;

  const savedData = document.querySelector("#saved-itinerary-data");

  if (savedData) {
    try {
      render(JSON.parse(savedData.textContent));
    } catch {
      const message = document.querySelector("#map-status");
      if (message) {
        message.textContent = "Could not display the saved route map.";
      }
    }
  }
})();