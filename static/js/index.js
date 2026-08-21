// Афіша: сеанси обраного дня, згруповані за фільмом, кінотеатром і залом.

import { api, el, qs, clock, dayLabel, parseLocal, minutes, money, showsWord, toast } from './common.js';
import { mountChrome, poster, selectedCinema } from './layout.js';

const daysHost = qs('#days');
const moviesHost = qs('#movies');
const heroNote = qs('#heroNote');

const state = { movies: [], showtimes: [], cinemas: [], soon: [], promos: [], day: null, cinema: 0 };

const strip = qs('#promoStrip');
const soonSection = qs('#soonStrip');
const soonRow = qs('#soonRow');

const PREMIERE_MONTHS = ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня',
    'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'];

const dayKey = (show) => show.starts_at.slice(0, 10);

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
            text: left <= 0 ? 'усе продано'
                : busy > 0.75 ? `лишилось ${left}`
                    : `від ${money(Math.round(show.base_price * 0.75 / 50) * 50)}`,
        }),
    ]);
}

function hallLine(shows) {
    const first = shows[0];
    return el('div', { class: 'hall-line' }, [
        el('div', { class: 'hall-line__name' }, [
            first.hall_name,
            el('small', { text: `${first.format} · ${first.language}` }),
        ]),
        el('div', { class: 'hall-line__times' }, shows.map(slot)),
    ]);
}

function groupBy(rows, key) {
    const map = new Map();
    for (const row of rows) {
        const value = key(row);
        if (!map.has(value)) map.set(value, []);
        map.get(value).push(row);
    }
    return map;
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

    // Найближчий сеанс і кнопка купівлі — головний елемент картки на афіші
    // мережевого кінотеатру: людина найчастіше йде «на найближчий».
    const next = shows.slice().sort((a, b) => a.starts_at.localeCompare(b.starts_at))[0];
    const action = el('div', { class: 'movie__action' }, [
        el('div', { class: 'tiny muted', text: 'Найближчий сеанс' }),
        el('div', { class: 'movie__next mono', text: clock(parseLocal(next.starts_at)) }),
        el('div', { class: 'tiny muted', text: `${next.hall_name}` }),
        el('div', { class: 'tiny muted', style: 'margin-bottom:10px', text: next.cinema_name }),
        el('a', {
            class: 'btn btn--primary btn--wide',
            href: `/hall?showtime=${next.id}`,
            text: 'Купити квиток',
        }),
        el('a', {
            class: 'btn btn--ghost btn--wide btn--sm',
            style: 'margin-top:6px',
            href: `/movie?id=${movie.id}`,
            text: 'Детальніше',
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
                el('span', { class: 'pill', text: movie.genre }),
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
        moviesHost.replaceChildren(el('p', { class: 'muted', text: 'На цей день сеансів немає.' }));
        return;
    }
    const byMovie = groupBy(shows, (s) => s.movie_id);
    const cards = state.movies
        .filter((movie) => byMovie.has(movie.id))
        .map((movie) => movieCard(movie, byMovie.get(movie.id)));
    moviesHost.replaceChildren(...cards);
}

/** Смуга з головною акцією вгорі — як банер на головній мережевого кінотеатру. */
function renderPromoStrip() {
    const featured = state.promos.find((p) => p.featured) || state.promos[0];
    if (!featured) {
        strip.hidden = true;
        return;
    }
    strip.hidden = false;
    strip.style.setProperty('--p1', featured.accent);
    strip.style.setProperty('--p2', featured.accent_2);
    strip.replaceChildren(
        featured.badge ? el('span', { class: 'promo-strip__badge', text: featured.badge }) : null,
        el('strong', { text: featured.title }),
        el('span', { class: 'promo-strip__sub', text: featured.subtitle }),
        el('span', { class: 'promo-strip__more', text: 'Усі акції →' }),
    );
}

function renderSoon() {
    if (!state.soon.length) {
        soonSection.hidden = true;
        return;
    }
    soonSection.hidden = false;
    soonRow.replaceChildren(...state.soon.map((movie) => {
        const date = parseLocal(`${movie.release_date} 00:00`);
        return el('a', { class: 'soon-tile', href: '/soon' }, [
            poster(movie),
            el('div', { class: 'soon-tile__name', text: movie.title }),
            el('div', { class: 'tiny muted', text: `з ${date.getDate()} ${PREMIERE_MONTHS[date.getMonth()]}` }),
        ]);
    }));
}

async function load() {
    const cinema = state.cinema;
    const suffix = cinema ? `?cinema=${cinema}` : '';
    try {
        const data = await api(`/api/afisha${suffix}`);
        state.movies = data.movies;
        state.showtimes = data.showtimes;
        state.cinemas = data.cinemas;
        state.soon = data.soon || [];
        state.promos = data.promos || [];

        const keys = [...new Set(state.showtimes.map(dayKey))].sort();
        if (!state.day || !keys.includes(state.day)) state.day = keys[0] || null;

        const picked = data.cinemas.find((c) => c.id === cinema);
        heroNote.textContent = picked
            ? `${picked.name}, ${picked.address}. Оберіть сеанс — далі відкриється схема залу `
              + 'з місцями, які оновлюються в реальному часі.'
            : 'Оберіть сеанс — далі відкриється схема залу. Місця, які хтось саме зараз '
              + 'обирає, підсвічуються оранжевим у вас на очах, а ваш вибір тримається 10 хвилин.';

        renderPromoStrip();
        renderDays();
        renderMovies();
        renderSoon();
    } catch (error) {
        moviesHost.replaceChildren(el('p', { class: 'muted', text: 'Не вдалося завантажити розклад.' }));
        toast(error.message, 'error');
    }
}

async function start() {
    state.cinema = selectedCinema();
    await mountChrome({
        active: 'afisha',
        onCinemaChange: (id) => {
            state.cinema = id;
            state.day = null;
            load();
        },
    });
    await load();
    // Зайнятість змінюється, поки людина дивиться афішу.
    setInterval(load, 25000);
}

start();
