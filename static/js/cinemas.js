// Сторінка «Кінотеатри»: жива мапа з обома адресами і картки залів.

import { api, el, qs, seatsWord, t, errorText, toast } from './common.js';
import { mountChrome, setSelectedCinema } from './layout.js';

const host = qs('#cinemas');
const mapHost = qs('#map');

const LEAFLET_CSS = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
const LEAFLET_JS = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';

let map = null;
const markers = new Map();

/** Завантажує Leaflet з CDN. Якщо не вийшло — сторінка працює далі без мапи. */
function loadLeaflet() {
    if (window.L) return Promise.resolve(window.L);
    return new Promise((resolve, reject) => {
        const style = document.createElement('link');
        style.rel = 'stylesheet';
        style.href = LEAFLET_CSS;
        document.head.appendChild(style);

        const script = document.createElement('script');
        script.src = LEAFLET_JS;
        script.onload = () => resolve(window.L);
        script.onerror = () => reject(new Error('Leaflet не завантажився'));
        document.head.appendChild(script);
    });
}

function routeUrl(cinema) {
    return `https://www.openstreetmap.org/directions?to=${cinema.lat}%2C${cinema.lon}`;
}

function buildMap(L, cinemas) {
    map = L.map(mapHost, { scrollWheelZoom: false });
    L.tileLayer(TILES, {
        maxZoom: 19,
        attribution: '&copy; учасники <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);

    const icon = L.divIcon({
        className: 'map-pin',
        html: '<span></span>',
        iconSize: [22, 22],
        iconAnchor: [11, 11],
    });

    for (const cinema of cinemas) {
        const marker = L.marker([cinema.lat, cinema.lon], { icon, title: cinema.name })
            .addTo(map)
            .bindPopup(
                `<strong>${cinema.name}</strong><br>${cinema.address}<br>`
                + `<a href="${routeUrl(cinema)}" target="_blank" rel="noopener">Маршрут</a>`);
        markers.set(cinema.id, marker);
    }

    map.fitBounds(cinemas.map((c) => [c.lat, c.lon]), { padding: [60, 60], maxZoom: 13 });
    // Колесо зумить лише після кліку по мапі — інакше сторінка застрягала б,
    // щойно курсор проходить над нею.
    map.on('click', () => map.scrollWheelZoom.enable());
    map.on('mouseout', () => map.scrollWheelZoom.disable());
}

function showOnMap(cinema) {
    if (!map) return;
    map.flyTo([cinema.lat, cinema.lon], 16, { duration: 0.8 });
    markers.get(cinema.id)?.openPopup();
    mapHost.scrollIntoView({ block: 'center', behavior: 'smooth' });
}

function card(cinema, halls) {
    return el('section', { class: 'card' }, [
        el('div', { class: 'card__head' }, [
            el('h2', { text: cinema.name }),
            el('span', { class: 'pill', text: cinema.city }),
        ]),
        el('p', { class: 'muted', style: 'margin:0 0 4px', text: cinema.tagline }),
        el('div', { class: 'tiny muted', text: cinema.address }),
        el('div', { class: 'tiny muted', text: cinema.transit }),
        el('div', { class: 'hall-list' }, halls.map((hall) => el('div', { class: 'hall-row' }, [
            el('div', { class: 'hall-row__name' }, [
                t(hall.name),
                el('small', { text: hall.tagline }),
            ]),
            hall.food_service
                ? el('span', { class: 'pill pill--gold', text: t('меню до крісла') }) : null,
            el('span', { class: 'pill mono', text: seatsWord(hall.seats) }),
        ]))),
        el('div', { class: 'cinema__actions' }, [
            el('a', {
                class: 'btn btn--primary',
                href: '/schedule',
                text: t('Розклад'),
                onclick: () => setSelectedCinema(cinema.id),
            }),
            el('button', {
                class: 'btn', type: 'button', text: t('Показати на мапі'),
                onclick: () => showOnMap(cinema),
            }),
            el('a', {
                class: 'btn btn--ghost',
                href: routeUrl(cinema),
                target: '_blank',
                rel: 'noopener',
                text: t('Маршрут'),
            }),
        ]),
    ]);
}

async function load() {
    let data;
    try {
        data = await api('/api/cinemas');
    } catch (error) {
        host.replaceChildren(el('p', { class: 'muted', text: t('Не вдалося завантажити кінотеатри.') }));
        toast(errorText(error), 'error');
        return;
    }

    host.replaceChildren(...data.cinemas.map((cinema) =>
        card(cinema, data.halls[cinema.id] || [])));

    try {
        const L = await loadLeaflet();
        buildMap(L, data.cinemas);
    } catch {
        // Мапа — приємне доповнення, а не умова роботи сторінки.
        mapHost.classList.add('map--off');
        mapHost.replaceChildren(el('div', { class: 'muted tiny' }, [
            t('Мапа не завантажилася. Адреси й маршрути — у картках нижче.'),
        ]));
    }
}

mountChrome({ active: 'cinemas' }).then(load);
