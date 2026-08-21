// Афіша: сеанси по днях, згруповані за фільмом і залом.

import { api, el, qs, clock, dayLabel, parseLocal, minutes, money, toast } from './common.js';

const daysHost = qs('#days');
const moviesHost = qs('#movies');

let showtimes = [];
let activeDay = null;

function dayKey(showtime) {
    return showtime.starts_at.slice(0, 10);
}

function occupancy(showtime) {
    const busy = showtime.seats_sold + showtime.seats_held;
    return showtime.seats_total ? busy / showtime.seats_total : 0;
}

function renderDays() {
    const keys = [...new Set(showtimes.map(dayKey))].sort();
    daysHost.replaceChildren(...keys.map((key) => {
        const date = parseLocal(`${key} 00:00`);
        return el('button', {
            type: 'button',
            'aria-pressed': String(key === activeDay),
            text: dayLabel(date),
            onclick: () => {
                activeDay = key;
                renderDays();
                renderMovies();
            },
        });
    }));
}

function poster(movie) {
    return el('div', {
        class: 'movie__poster',
        style: `background: linear-gradient(155deg, ${movie.accent}, ${movie.accent}22 62%, #0d1220);`,
    }, [el('span', { text: movie.title })]);
}

function slot(showtime) {
    const busy = occupancy(showtime);
    const left = showtime.seats_total - showtime.seats_sold - showtime.seats_held;
    const classes = ['slot'];
    if (busy > 0.75) classes.push('slot--tight');
    if (left <= 0) classes.push('slot--full');

    return el('a', {
        class: classes.join(' '),
        href: `/hall?showtime=${showtime.id}`,
        title: `${showtime.hall_name} · ${showtime.format}`,
    }, [
        el('span', { class: 'slot__time', text: clock(parseLocal(showtime.starts_at)) }),
        el('span', {
            class: 'slot__info',
            text: left <= 0 ? 'усе продано'
                : busy > 0.75 ? `лишилось ${left}`
                    : `від ${money(Math.round(showtime.base_price * 0.75 / 5) * 5)}`,
        }),
    ]);
}

function hallRow(hallName, tagline, vipOnly, slots) {
    return el('div', { class: 'showtimes__hall' }, [
        el('strong', {}, [
            hallName,
            vipOnly ? el('span', { class: 'pill pill--vip', text: 'VIP', style: 'margin-left:8px' }) : null,
        ]),
        ...slots,
        el('span', { class: 'tiny muted', text: tagline }),
    ]);
}

function renderMovies() {
    const today = showtimes.filter((s) => dayKey(s) === activeDay);
    if (!today.length) {
        moviesHost.replaceChildren(el('p', { class: 'muted', text: 'На цей день сеансів немає.' }));
        return;
    }

    const byMovie = new Map();
    for (const showtime of today) {
        if (!byMovie.has(showtime.movie_id)) byMovie.set(showtime.movie_id, []);
        byMovie.get(showtime.movie_id).push(showtime);
    }

    const cards = [...byMovie.values()].map((group) => {
        const movie = group[0];
        const byHall = new Map();
        for (const showtime of group) {
            if (!byHall.has(showtime.hall_id)) byHall.set(showtime.hall_id, []);
            byHall.get(showtime.hall_id).push(showtime);
        }
        const formats = [...new Set(group.map((s) => s.format))];

        return el('article', { class: 'movie' }, [
            poster(movie),
            el('div', {}, [
                el('div', { class: 'movie__title' }, [
                    el('h2', { text: movie.title }),
                    el('span', { class: 'pill', text: movie.age_rating }),
                ]),
                el('div', { class: 'movie__meta' }, [
                    el('span', { class: 'pill', text: movie.genre }),
                    el('span', { class: 'pill', text: minutes(movie.duration_min) }),
                    ...formats.map((f) => el('span', { class: 'pill pill--accent', text: f })),
                ]),
                el('p', { class: 'movie__synopsis', text: movie.synopsis }),
                el('div', { class: 'showtimes' },
                    [...byHall.values()].map((hallGroup) => hallRow(
                        hallGroup[0].hall_name,
                        hallGroup[0].tagline,
                        hallGroup[0].vip_only,
                        hallGroup
                            .sort((a, b) => a.starts_at.localeCompare(b.starts_at))
                            .map(slot),
                    ))),
            ]),
        ]);
    });

    moviesHost.replaceChildren(...cards);
}

async function load() {
    try {
        const data = await api('/api/showtimes');
        showtimes = data.showtimes;
        if (!showtimes.length) {
            moviesHost.replaceChildren(el('p', { class: 'muted', text: 'Розклад порожній.' }));
            return;
        }
        const keys = [...new Set(showtimes.map(dayKey))].sort();
        if (!activeDay || !keys.includes(activeDay)) activeDay = keys[0];
        renderDays();
        renderMovies();
    } catch (error) {
        moviesHost.replaceChildren(el('p', { class: 'muted', text: 'Не вдалося завантажити розклад.' }));
        toast(error.message, 'error');
    }
}

load();
// Зайнятість змінюється, поки людина дивиться афішу.
setInterval(load, 20000);
