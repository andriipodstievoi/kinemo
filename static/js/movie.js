// Сторінка фільму: опис і всі його сеанси по днях.

import { api, el, qs, clock, dayLabel, parseLocal, minutes, money, showsWord, t, genre, errorText, toast } from './common.js';
import { mountChrome, openTrailer, poster, selectedCinema } from './layout.js';

const movieId = Number(new URLSearchParams(location.search).get('id'));
const host = qs('#movie');
const state = { cinema: 0, data: null, day: null };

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
    const left = show.seats_total - show.seats_sold - show.seats_held;
    return el('a', {
        class: `slot ${left <= 0 ? 'slot--full' : ''}`,
        href: `/hall?showtime=${show.id}`,
    }, [
        el('span', { class: 'slot__time', text: clock(parseLocal(show.starts_at)) }),
        el('span', {
            class: 'slot__info',
            text: left <= 0 ? t('усе продано') : t('{n} вільних', { n: left }),
        }),
    ]);
}

function schedule(shows) {
    const byDay = groupBy(shows, (s) => s.starts_at.slice(0, 10));
    const days = [...byDay.keys()].sort();
    if (!state.day || !byDay.has(state.day)) state.day = days[0];

    const tabs = el('nav', { class: 'daybar', 'aria-label': 'Дні' }, days.map((key) =>
        el('button', {
            type: 'button',
            'aria-pressed': String(key === state.day),
            onclick: () => { state.day = key; render(); },
        }, [
            dayLabel(parseLocal(`${key} 00:00`)),
            el('small', { text: showsWord(byDay.get(key).length) }),
        ])));

    const blocks = [];
    for (const cinemaShows of groupBy(byDay.get(state.day) || [], (s) => s.cinema_id).values()) {
        blocks.push(el('div', { class: 'cinema-group' }, [
            el('h4', { text: `${cinemaShows[0].cinema_name} · ${cinemaShows[0].city}` }),
        ]));
        for (const hallShows of groupBy(cinemaShows, (s) => s.hall_id).values()) {
            blocks.push(el('div', { class: 'hall-line' }, [
                el('div', { class: 'hall-line__name' }, [
                    hallShows[0].hall_name,
                    el('small', { text: `${hallShows[0].format} · ${t(hallShows[0].language)}` }),
                ]),
                el('div', { class: 'hall-line__times' },
                    hallShows.sort((a, b) => a.starts_at.localeCompare(b.starts_at)).map(slot)),
            ]));
        }
    }
    if (!blocks.length) blocks.push(el('p', { class: 'muted', text: t('На цей день сеансів немає.') }));
    return [tabs, el('div', {}, blocks)];
}

function render() {
    const { movie, showtimes } = state.data;
    document.title = `${movie.title} — Кінемо`;

    const cheapest = showtimes.length
        ? Math.min(...showtimes.map((s) => Math.round(s.base_price * 0.75 / 50) * 50))
        : null;

    host.replaceChildren(
        el('section', { class: 'hero' }, [
            el('div', {}, [
                el('h1', { text: movie.title }),
                movie.original_title && movie.original_title !== movie.title
                    ? el('p', { class: 'movie__orig', text: movie.original_title }) : null,
            ]),
            el('div', { class: 'hero__aside' }, [
                movie.trailer_url
                    ? el('button', {
                        class: 'btn btn--primary', type: 'button',
                        onclick: () => openTrailer(movie),
                    }, [t('▶ Дивитись трейлер')])
                    : null,
                el('a', { class: 'btn btn--ghost', href: '/', text: t('← до афіші') }),
            ]),
        ]),
        el('article', { class: 'movie movie--detail' }, [
            poster(movie),
            el('div', { style: 'min-width:0' }, [
                el('div', { class: 'movie__meta' }, [
                    el('span', { class: 'pill', text: genre(movie.genre) }),
                    el('span', { class: 'pill', text: minutes(movie.duration_min) }),
                    el('span', { class: 'pill', text: movie.age_rating }),
                    el('span', { class: 'pill', text: String(movie.year) }),
                    movie.country ? el('span', { class: 'pill', text: movie.country }) : null,
                    movie.director && movie.director !== '—'
                        ? el('span', { class: 'pill', text: t('реж. {name}', { name: movie.director }) }) : null,
                    cheapest !== null
                        ? el('span', { class: 'pill pill--accent', text: t('квитки від {price}', { price: money(cheapest) }) })
                        : null,
                ]),
                el('p', { class: 'movie__synopsis', text: movie.synopsis }),
                ...schedule(showtimes),
            ]),
        ]),
    );
}

async function load() {
    try {
        const suffix = state.cinema ? `?cinema=${state.cinema}` : '';
        state.data = await api(`/api/movies/${movieId}${suffix}`);
        render();
    } catch (error) {
        host.replaceChildren(el('p', { class: 'muted', style: 'padding-top:48px' }, [error.message]));
        toast(errorText(error), 'error');
    }
}

async function start() {
    state.cinema = selectedCinema();
    await mountChrome({
        active: 'afisha',
        onCinemaChange: (id) => { state.cinema = id; state.day = null; load(); },
    });
    if (!movieId) {
        host.replaceChildren(el('p', { class: 'muted', text: t('Фільм не вказано.') }));
        return;
    }
    await load();
}

start();
