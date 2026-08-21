// Монітор: живий зріз по найближчих сеансах — продано, тримають, вільно.

import { api, el, qs, clock, dayLabel, parseLocal, money } from './common.js';
import { mountChrome, selectedCinema } from './layout.js';

const grid = qs('#grid');
const state = { cinema: 0, watchers: new Map(), titles: new Map() };

function gauge(show) {
    const total = show.seats_total || 1;
    const pct = (n) => `${(n / total) * 100}%`;
    return el('div', { class: 'gauge' }, [
        el('i', { class: 'sold', style: `width:${pct(show.seats_sold)}` }),
        el('i', { class: 'held', style: `width:${pct(show.seats_held)}` }),
        el('i', {
            class: 'free',
            style: `width:${pct(total - show.seats_sold - show.seats_held)}`,
        }),
    ]);
}

function card(show) {
    const starts = parseLocal(show.starts_at);
    const free = show.seats_total - show.seats_sold - show.seats_held;
    const eyes = state.watchers.get(show.id) || 0;

    return el('a', { class: 'card', href: `/hall?showtime=${show.id}` }, [
        el('div', { class: 'card__head' }, [
            el('h3', { text: state.titles.get(show.movie_id) || '—' }),
            el('span', { class: 'pill pill--accent', text: show.format }),
        ]),
        el('div', { class: 'tiny muted', style: 'margin-top:-6px' }, [
            `${show.cinema_name} · ${show.hall_name} · ${dayLabel(starts)}, ${clock(starts)}`
            + ` · від ${money(Math.round(show.base_price * 0.75 / 50) * 50)}`,
        ]),
        gauge(show),
        el('div', { class: 'legend', style: 'border:0;padding:0;margin:0' }, [
            el('span', {}, [el('i', { style: 'background:var(--seat-sold)' }), `продано ${show.seats_sold}`]),
            el('span', {}, [el('i', { style: 'background:var(--seat-held)' }), `тримають ${show.seats_held}`]),
            el('span', {}, [el('i', { style: 'background:var(--seat-standard)' }), `вільно ${free}`]),
            eyes ? el('span', {}, [el('i', { style: 'background:var(--accent)' }), `дивляться ${eyes}`]) : null,
        ]),
    ]);
}

async function load() {
    try {
        const suffix = state.cinema ? `?cinema=${state.cinema}` : '';
        const data = await api(`/api/afisha${suffix}`);
        // /api/afisha віддає фільми окремо від сеансів — зшиваємо їх за id.
        state.titles = new Map(data.movies.map((m) => [m.id, m.title]));
        const soon = data.showtimes.slice(0, 12);

        // Кількість глядачів схеми знає лише окремий запит — беремо для видимих.
        const stats = await Promise.all(soon.map((s) =>
            api(`/api/showtimes/${s.id}/stats`).catch(() => null)));
        state.watchers = new Map(soon.map((s, i) => [s.id, stats[i] ? stats[i].watchers : 0]));

        grid.replaceChildren(...(soon.length
            ? soon.map(card)
            : [el('p', { class: 'muted', text: 'Сеансів немає.' })]));
    } catch {
        grid.replaceChildren(el('p', { class: 'muted', text: 'Сервер не відповідає.' }));
    }
}

async function start() {
    state.cinema = selectedCinema();
    await mountChrome({
        active: 'monitor',
        onCinemaChange: (id) => { state.cinema = id; load(); },
    });
    await load();
    setInterval(load, 4000);
}

start();
