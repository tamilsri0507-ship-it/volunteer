(function () {
    const dataEl = document.getElementById('event-map-data');
    const mapContainer = document.getElementById('events-leaflet-map');
    if (!dataEl || !mapContainer || typeof L === 'undefined') return;

    const events = JSON.parse(dataEl.textContent);
    const geoStatusEl = document.getElementById('geo-status');
    const nearbyBtn = document.getElementById('find-nearby-btn');
    const listContainer = document.getElementById('nearby-events-list');

    const withCoords = events.filter((e) => e.lat !== null && e.lng !== null);
    const defaultCenter = withCoords.length ? [withCoords[0].lat, withCoords[0].lng] : [13.0827, 80.2707];

    const map = L.map('events-leaflet-map').setView(defaultCenter, 12);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);

    const bounds = [];
    withCoords.forEach((ev) => {
        const marker = L.marker([ev.lat, ev.lng]).addTo(map);
        marker.bindPopup(
            `<div style="min-width:180px;">
                <strong>${ev.title}</strong><br>
                <small>${ev.location} (${ev.city})</small><br>
                <small>${ev.dates} • ${ev.open_shifts} open shifts</small><br>
                <a href="${ev.url}" class="d-inline-block mt-1 fw-semibold">View Event &rarr;</a>
            </div>`
        );
        bounds.push([ev.lat, ev.lng]);
    });

    if (bounds.length > 1) {
        map.fitBounds(bounds, { padding: [35, 35] });
    }

    function haversineKm(lat1, lon1, lat2, lon2) {
        const toRad = (deg) => (deg * Math.PI) / 180;
        const R = 6371;
        const dLat = toRad(lat2 - lat1);
        const dLon = toRad(lon2 - lon1);
        const a =
            Math.sin(dLat / 2) ** 2 +
            Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
        return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    }

    if (nearbyBtn) {
        nearbyBtn.addEventListener('click', () => {
            if (!navigator.geolocation) {
                geoStatusEl.textContent = 'Geolocation is not supported by your browser.';
                return;
            }
            geoStatusEl.textContent = 'Detecting your location...';
            navigator.geolocation.getCurrentPosition(
                (pos) => {
                    const uLat = pos.coords.latitude;
                    const uLng = pos.coords.longitude;
                    geoStatusEl.textContent = `Showing distances from your location (${uLat.toFixed(3)}, ${uLng.toFixed(3)}).`;

                    L.circleMarker([uLat, uLng], {
                        radius: 8,
                        color: '#EC4899',
                        fillColor: '#6129D9',
                        fillOpacity: 0.9,
                    }).addTo(map).bindPopup('You are here').openPopup();
                    map.setView([uLat, uLng], 12);

                    const cards = Array.from(listContainer.querySelectorAll('[data-event-id]'));
                    const distances = {};
                    events.forEach((ev) => {
                        if (ev.lat !== null && ev.lng !== null) {
                            distances[ev.id] = haversineKm(uLat, uLng, ev.lat, ev.lng);
                        }
                    });
                    cards.forEach((card) => {
                        const dist = distances[card.dataset.eventId];
                        const labelEl = card.querySelector('.js-distance-label');
                        if (dist !== undefined && labelEl) {
                            labelEl.textContent = `${dist.toFixed(1)} km away`;
                            card.dataset.distance = dist;
                        } else {
                            card.dataset.distance = 999999;
                        }
                    });
                    cards.sort((a, b) => Number(a.dataset.distance) - Number(b.dataset.distance));
                    cards.forEach((card) => listContainer.appendChild(card));
                },
                () => {
                    geoStatusEl.textContent = 'Location permission denied. Use the city filter to find events.';
                }
            );
        });
    }
})();
