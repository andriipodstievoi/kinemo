// Сторінка «Кінотеатри»: два наші адреси в Ризі та їхні зали.

import { api, el, qs, seatsWord, toast } from './common.js';
import { mountChrome, setSelectedCinema } from './layout.js';

const host = qs('#cinemas');

/** Схематична мітка на сітці — координати переводимо в межі картки. */
function miniMap(cinema, bounds) {
    const spanLat = (bounds.maxLat - bounds.minLat) || 1;
    const spanLon = (bounds.maxLon - bounds.minLon) || 1;
    const left = 12 + ((cinema.lon - bounds.minLon) / spanLon) * 76;
    const top = 12 + ((bounds.maxLat - cinema.lat) / spanLat) * 70;
    return el('div', { class: 'cinema__map' }, [
        el('span', { class: 'cinema__pin', style: `left:${left}%; top:${top}%` }),
        el('span', {
            class: 'tiny muted',
            style: 'position:absolute;left:12px;bottom:10px',
            text: `${cinema.lat.toFixed(4)}, ${cinema.lon.toFixed(4)}`,
        }),
    ]);
}

function card(cinema, halls, bounds) {
    return el('section', { class: 'card' }, [
        miniMap(cinema, bounds),
        el('div', { class: 'card__head' }, [
            el('h2', { text: cinema.name }),
            el('span', { class: 'pill', text: cinema.city }),
        ]),
        el('p', { class: 'muted', style: 'margin:0 0 4px', text: cinema.tagline }),
        el('div', { class: 'tiny muted', text: cinema.address }),
        el('div', { class: 'tiny muted', text: cinema.transit }),
        el('div', { class: 'hall-list' }, halls.map((hall) => el('div', { class: 'hall-row' }, [
            el('div', { class: 'hall-row__name' }, [
                hall.name,
                el('small', { text: hall.tagline }),
            ]),
            hall.food_service
                ? el('span', { class: 'pill pill--gold', text: 'меню до крісла' }) : null,
            el('span', { class: 'pill mono', text: seatsWord(hall.seats) }),
        ]))),
        el('a', {
            class: 'btn btn--primary btn--wide',
            style: 'margin-top:14px',
            href: '/',
            text: `Розклад — ${cinema.name}`,
            onclick: () => setSelectedCinema(cinema.id),
        }),
    ]);
}

async function load() {
    try {
        const data = await api('/api/cinemas');
        const lats = data.cinemas.map((c) => c.lat);
        const lons = data.cinemas.map((c) => c.lon);
        const bounds = {
            minLat: Math.min(...lats), maxLat: Math.max(...lats),
            minLon: Math.min(...lons), maxLon: Math.max(...lons),
        };
        host.replaceChildren(...data.cinemas.map((cinema) =>
            card(cinema, data.halls[cinema.id] || [], bounds)));
    } catch (error) {
        host.replaceChildren(el('p', { class: 'muted', text: 'Не вдалося завантажити кінотеатри.' }));
        toast(error.message, 'error');
    }
}

mountChrome({ active: 'cinemas' }).then(load);
