// Монітор: живий зріз по всіх сеансах — продано, тримають, вільно.

import { api, el, qs, clock, dayLabel, parseLocal, money } from './common.js';

const grid = qs('#grid');
let watchers = new Map();

function bar(showtime) {
    const total = showtime.seats_total || 1;
    const pct = (n) => `${(n / total) * 100}%`;
    return el('div', { class: 'gauge' }, [
        el('i', { class: 'sold', style: `width:${pct(showtime.seats_sold)}` }),
        el('i', { class: 'held', style: `width:${pct(showtime.seats_held)}` }),
        el('i', {
            class: 'free',
            style: `width:${pct(total - showtime.seats_sold - showtime.seats_held)}`,
        }),
    ]);
}

function card(showtime) {
    const starts = parseLocal(showtime.starts_at);
    const free = showtime.seats_total - showtime.seats_sold - showtime.seats_held;
    const eyes = watchers.get(showtime.id) || 0;

    return el('a', { class: 'card', href: `/hall?showtime=${showtime.id}`, style: 'color:inherit' }, [
        el('div', { class: 'card__head' }, [
            el('h3', { text: showtime.title }),
            el('span', { class: 'pill', text: showtime.format }),
        ]),
        el('div', { class: 'tiny muted', style: 'margin-top:-6px' },
            [`${showtime.hall_name} · ${dayLabel(starts)}, ${clock(starts)} · від ${money(Math.round(showtime.base_price * 0.75 / 5) * 5)}`]),
        bar(showtime),
        el('div', { class: 'legend', style: 'border:0;padding:0;margin:0' }, [
            el('span', {}, [el('i', { style: 'background:var(--seat-sold)' }), `продано ${showtime.seats_sold}`]),
            el('span', {}, [el('i', { style: 'background:var(--seat-held)' }), `тримають ${showtime.seats_held}`]),
            el('span', {}, [el('i', { style: 'background:var(--seat-standard)' }), `вільно ${free}`]),
            eyes ? el('span', {}, [el('i', { style: 'background:var(--accent)' }), `дивляться ${eyes}`]) : null,
        ]),
    ]);
}

async function load() {
    try {
        const data = await api('/api/showtimes');
        const soon = data.showtimes.slice(0, 12);

        // Кількість глядачів схеми знає лише окремий запит — беремо для видимих.
        const stats = await Promise.all(soon.map((s) =>
            api(`/api/showtimes/${s.id}/stats`).catch(() => null)));
        watchers = new Map(soon.map((s, index) => [s.id, stats[index] ? stats[index].watchers : 0]));

        grid.replaceChildren(...(soon.length
            ? soon.map(card)
            : [el('p', { class: 'muted', text: 'Сеансів немає.' })]));
    } catch {
        grid.replaceChildren(el('p', { class: 'muted', text: 'Сервер не відповідає.' }));
    }
}

load();
setInterval(load, 4000);
