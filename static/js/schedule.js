// Розклад: сеанси обраного дня, згруповані за фільмом, кінотеатром і залом.

import {
    api, el, qs, clock, dayLabel, parseLocal, minutes, money, showsWord, t, genre, errorText, toast,
} from './common.js';
import { mountChrome, poster, selectedCinema } from './layout.js';

const daysHost = qs('#days');
const moviesHost = qs('#movies');
const heroNote = qs('#heroNote');

const state = { movies: [], showtimes: [], cinemas: [], day: null, cinema: 0 };

const dayKey = (show) => show.starts_at.slice(0, 10);

function groupBy(rows, key) {
    const map = new Map();
    for (const row of rows) {
        const value = key(row);
        if (!map.has(value)) map.set(value, []);
        map.get(value).push(row);
    }
    return map;
}

function slot(show) {
    const busy = show.seats_total
        ? (show.seats_sold + show.seats_held) / show.seats_total
        : 0;
    const left = show.seats_total - show.seats_sold - show.seats_held;
    const classes = ['slot'];
    if (busy > 0.75) classes.push('slot--tight');
    if (left <= 0) classes.push('slot--full');

    return el('a', {
        class: classes.join(' '),
        href: `/hall?showtime=${show.id}`,
        title: `${show.cinema_name} · ${show.hall_name} · ${show.format}`,
    }, [
        el('span', { class: 'slot__time', text: clock(parseLocal(show.starts_at)) }),
        el('span', {
            class: 'slot__info',
            text: left <= 0 ? t('усе продано')
                : busy > 0.75 ? t('лишилось {n}', { n: left })
                    : t('від {price}', { price: money(Math.round(show.base_price * 0.75 / 50) * 50) }),
        }),
    ]);
}

function hallLine(shows) {
    const first = shows[0];
    return el('div', { class: 'hall-line' }, [
        el('div', { class: 'hall-line__name' }, [
            t(first.hall_name),
            el('small', { text: `${first.format} · ${t(first.language)}` }),
        ]),
        el('div', { class: 'hall-line__times' }, shows.map(slot)),
    ]);
}

function movieCard(movie, shows) {
    const byCinema = groupBy(shows, (s) => s.cinema_id);
    const blocks = [];
    const manyCinemas = byCinema.size > 1;

    for (const cinemaShows of byCinema.values()) {
        if (manyCinemas) {
            blocks.push(el('div', { class: 'cinema-group' }, [
                el('h4', { text: cinemaShows[0].cinema_name }),
            ]));
        }
        for (const hallShows of groupBy(cinemaShows, (s) => s.hall_id).values()) {
            blocks.push(hallLine(hallShows.sort((a, b) => a.starts_at.localeCompare(b.starts_at))));
        }
    }

    // Найближчий сеанс і кнопка купівлі — головний елемент картки розкладу:
    // більшість іде «на найближчий».
    const next = shows.slice().sort((a, b) => a.starts_at.localeCompare(b.starts_at))[0];
    const action = el('div', { class: 'movie__action' }, [
        el('div', { class: 'tiny muted', text: t('Найближчий сеанс') }),
        el('div', { class: 'movie__next mono', text: clock(parseLocal(next.starts_at)) }),
        el('div', { class: 'tiny muted', text: t(next.hall_name) }),
        el('div', { class: 'tiny muted', style: 'margin-bottom:10px', text: next.cinema_name }),
        el('a', {
            class: 'btn btn--primary btn--wide',
            href: `/hall?showtime=${next.id}`,
            text: t('Купити квиток'),
        }),
        el('a', {
            class: 'btn btn--ghost btn--wide btn--sm',
            style: 'margin-top:6px',
            href: `/movie?id=${movie.id}`,
            text: t('Детальніше'),
        }),
    ]);

    return el('article', { class: 'movie' }, [
        el('a', { href: `/movie?id=${movie.id}`, 'aria-label': movie.title }, [poster(movie)]),
        el('div', { style: 'min-width:0' }, [
            el('div', { class: 'movie__head' }, [
                el('h2', {}, [
                    el('a', { href: `/movie?id=${movie.id}`, text: movie.title }),
                    movie.original_title && movie.original_title !== movie.title
                        ? el('span', { class: 'movie__orig', text: ` ${movie.original_title}` })
                        : null,
                ]),
                el('span', { class: 'pill', text: movie.age_rating }),
            ]),
            el('div', { class: 'movie__meta' }, [
                el('span', { class: 'pill', text: genre(movie.genre) }),
                el('span', { class: 'pill', text: minutes(movie.duration_min) }),
                movie.year < 2026 ? el('span', { class: 'pill pill--gold', text: `${movie.year}` }) : null,
                movie.director && movie.director !== '—'
                    ? el('span', { class: 'pill', text: movie.director }) : null,
                ...[...new Set(shows.map((s) => s.format))]
                    .map((f) => el('span', { class: 'pill pill--accent', text: f })),
            ]),
            el('p', { class: 'movie__synopsis', text: movie.synopsis }),
            el('div', {}, blocks),
        ]),
        action,
    ]);
}

function renderDays() {
    const keys = [...new Set(state.showtimes.map(dayKey))].sort();
    daysHost.replaceChildren(...keys.map((key) => {
        const date = parseLocal(`${key} 00:00`);
        const count = state.showtimes.filter((s) => dayKey(s) === key).length;
        return el('button', {
            type: 'button',
            'aria-pressed': String(key === state.day),
            onclick: () => {
                state.day = key;
                renderDays();
                renderMovies();
            },
        }, [
            dayLabel(date),
            el('small', { text: showsWord(count) }),
        ]);
    }));
}

function renderMovies() {
    const shows = state.showtimes.filter((s) => dayKey(s) === state.day);
    if (!shows.length) {
        moviesHost.replaceChildren(el('p', { class: 'muted', text: t('На цей день сеансів немає.') }));
        return;
    }
    const byMovie = groupBy(shows, (s) => s.movie_id);
    moviesHost.replaceChildren(...state.movies
        .filter((movie) => byMovie.has(movie.id))
        .map((movie) => movieCard(movie, byMovie.get(movie.id))));
}

async function load() {
    const suffix = state.cinema ? `?cinema=${state.cinema}` : '';
    try {
        const data = await api(`/api/afisha${suffix}`);
        state.movies = data.movies;
        state.showtimes = data.showtimes;
        state.cinemas = data.cinemas;

        const keys = [...new Set(state.showtimes.map(dayKey))].sort();
        if (!state.day || !keys.includes(state.day)) state.day = keys[0] || null;

        const picked = data.cinemas.find((c) => c.id === state.cinema);
        heroNote.textContent = picked
            ? `${picked.name}, ${picked.address}. `
              + t('Оберіть сеанс — далі відкриється схема залу. Місця, які хтось саме зараз обирає, підсвічуються оранжевим у вас на очах, а ваш вибір тримається 10 хвилин.')
            : t('Оберіть сеанс — далі відкриється схема залу. Місця, які хтось саме зараз обирає, підсвічуються оранжевим у вас на очах, а ваш вибір тримається 10 хвилин.');

        renderDays();
        renderMovies();
    } catch (error) {
        moviesHost.replaceChildren(el('p', { class: 'muted', text: t('Не вдалося завантажити розклад.') }));
        toast(errorText(error), 'error');
    }
}

async function start() {
    state.cinema = selectedCinema();
    await mountChrome({
        active: 'schedule',
        onCinemaChange: (id) => {
            state.cinema = id;
            state.day = null;
            load();
        },
    });
    await load();
    // Зайнятість змінюється, поки людина дивиться розклад.
    setInterval(load, 25000);
}

start();
