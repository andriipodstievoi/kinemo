// Головна — сам слайдер і нічого більше. Решта живе на своїх сторінках:
// розклад, прем'єри, акції, кінотеатри.

import { api, el, qs, clock, dayLabel, parseLocal, showsWord, t, errorText, toast } from './common.js';
import { mountChrome, openTrailer, selectedCinema } from './layout.js';
import { promoArt } from './promo-art.js';

const reel = qs('#reel');
const reelTrack = qs('#reelTrack');
const empty = qs('#reelEmpty');

const state = { movies: [], showtimes: [], promos: [], cinema: 0 };

function groupBy(rows, key) {
    const map = new Map();
    for (const row of rows) {
        const value = key(row);
        if (!map.has(value)) map.set(value, []);
        map.get(value).push(row);
    }
    return map;
}

/** Плитка слайдера: постер, а під курсором — дії та сеанси цього дня. */
function reelTile(movie, shows) {
    const manyCinemas = new Set(shows.map((show) => show.cinema_id)).size > 1;
    return el('div', {
        class: 'reel__tile',
        style: movie.poster_url
            ? `background-image:url("${movie.poster_url}")`
            : `background-image:linear-gradient(158deg, ${movie.accent}, ${movie.accent_2})`,
    }, [
        movie.badge ? el('span', { class: 'reel__badge', text: t(movie.badge) }) : null,
        el('div', { class: 'reel__caption', text: movie.title }),
        el('div', { class: 'reel__over' }, [
            el('div', { class: 'reel__actions' }, [
                el('a', { class: 'reel__action', href: `/movie?id=${movie.id}` }, [
                    el('i', { text: 'i' }),
                    el('span', { html: t('Детальніше<br>про фільм') }),
                ]),
                movie.trailer_url
                    ? el('button', {
                        class: 'reel__action', type: 'button',
                        onclick: () => openTrailer(movie),
                    }, [
                        el('i', { text: '▶' }),
                        el('span', { html: t('Дивитись<br>Трейлер') }),
                    ])
                    : null,
            ]),
            // Фільм може йти в обох кінотеатрах — тоді підпис «Кінемо Origo» над
            // списком часів брехав би про половину сеансів.
            el('div', {
                class: 'reel__cinema',
                text: manyCinemas ? t('Обидва кінотеатри') : shows[0].cinema_name,
            }),
            el('div', { class: 'reel__day', text: dayLabel(parseLocal(shows[0].starts_at)) }),
            el('div', { class: 'reel__label', text: t('Розклад сеансів') }),
            el('div', { class: 'reel__times' }, shows.slice(0, 8).map((show) =>
                el('a', {
                    class: 'reel__time',
                    href: `/hall?showtime=${show.id}`,
                    title: `${show.cinema_name} · ${t(show.hall_name)}`,
                }, [
                    clock(parseLocal(show.starts_at)),
                    el('small', {
                        text: manyCinemas
                            ? show.cinema_name.replace('Кінемо ', '') : show.format,
                    }),
                ]))),
            shows.length > 8
                ? el('div', { class: 'reel__more', text: t('ще {n}', { n: shows.length - 8 }) }) : null,
        ]),
    ]);
}

function promoTile(promo) {
    return el('a', {
        class: 'reel__tile reel__tile--flat reel__tile--art',
        href: '/promos',
        style: `--p1:${promo.accent}; --p2:${promo.accent_2}`,
        html: promoArt(promo.slug),
    }, [
        promo.badge ? el('span', { class: 'reel__badge', text: t(promo.badge) }) : null,
        el('strong', { text: t(promo.title) }),
        el('span', { text: t(promo.subtitle) }),
        el('span', { class: 'btn btn--sm', style: 'margin-top:8px', text: t('Усі акції') }),
    ]);
}

/** Остання плитка веде туди, де решта днів і залів. */
function scheduleTile(count) {
    return el('a', {
        class: 'reel__tile reel__tile--flat',
        href: '/schedule',
        style: '--p1:#2f2f3a; --p2:#0c0c10',
    }, [
        el('strong', { text: t('Повний розклад') }),
        el('span', { text: t('{n} на найближчі дні', { n: showsWord(count) }) }),
        el('span', { class: 'btn btn--sm', style: 'margin-top:8px', text: t('Дивитись розклад') }),
    ]);
}

function render() {
    // Слайдер показує один день — найближчий, на який узагалі є сеанси.
    const day = state.showtimes.length ? state.showtimes[0].starts_at.slice(0, 10) : null;
    const shows = state.showtimes.filter((show) => show.starts_at.slice(0, 10) === day);

    if (!shows.length) {
        reel.hidden = true;
        empty.hidden = false;
        return;
    }

    const byMovie = groupBy(shows, (show) => show.movie_id);
    const tiles = state.movies
        .filter((movie) => byMovie.has(movie.id))
        .map((movie) => reelTile(movie, byMovie.get(movie.id)
            .sort((a, b) => a.starts_at.localeCompare(b.starts_at))));

    const featured = state.promos.find((promo) => promo.featured);
    if (featured) tiles.unshift(promoTile(featured));
    tiles.push(scheduleTile(state.showtimes.length));

    reel.hidden = false;
    empty.hidden = true;
    reelTrack.replaceChildren(...tiles);
    updateNav();
}

/** Кому анімації заважають — тому прокручуємо миттєво. */
const scrollMotion = () =>
    (window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth');

function scrollReel(direction) {
    const tile = reelTrack.querySelector('.reel__tile');
    const step = tile ? tile.getBoundingClientRect().width * 2 : reelTrack.clientWidth * 0.8;
    reelTrack.scrollBy({ left: direction * step, behavior: scrollMotion() });
    // Подія scroll для програмної прокрутки приходить не всюди й не одразу,
    // тож стан стрілок оновлюємо ще й самі, коли рух уже мав завершитися.
    setTimeout(updateNav, 60);
    setTimeout(updateNav, 500);
}

/** Стрілку, якою нікуди не поїхати, ховаємо — інакше вона обманює. */
function updateNav() {
    const max = reelTrack.scrollWidth - reelTrack.clientWidth - 4;
    qs('#reelPrev').disabled = reelTrack.scrollLeft <= 4;
    qs('#reelNext').disabled = reelTrack.scrollLeft >= max;
}

/**
 * Прокрутка колесом: вертикальний рух колеса везе стрічку вбік.
 *
 * Колесо перехоплюємо лише тоді, коли стрічці справді є куди їхати — інакше
 * на краю сторінка переставала б скролитися до підвалу. Плавність тут не
 * потрібна: подій від колеса багато, і анімація за ними не встигає.
 */
const WHEEL_STEP = { 0: 1, 1: 18, 2: 320 };   // px, рядки, сторінки

reelTrack.addEventListener('wheel', (event) => {
    if (event.ctrlKey) return;                             // масштабування — не наше
    if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) return;   // трекпад уже везе вбік

    // Список сеансів на плитці має власну прокрутку — не відбираємо в нього колесо.
    const inner = event.target.closest('.reel__times');
    if (inner && inner.scrollHeight > inner.clientHeight
        && ((event.deltaY < 0 && inner.scrollTop > 0)
            || (event.deltaY > 0 && inner.scrollTop < inner.scrollHeight - inner.clientHeight))) {
        return;
    }

    const delta = event.deltaY * (WHEEL_STEP[event.deltaMode] || 1);
    const max = reelTrack.scrollWidth - reelTrack.clientWidth;
    const room = delta < 0 ? reelTrack.scrollLeft : max - reelTrack.scrollLeft;
    if (room <= 0) return;                                 // край — далі скролить сторінка

    event.preventDefault();
    reelTrack.scrollLeft += delta;
    updateNav();
}, { passive: false });

qs('#reelPrev').addEventListener('click', () => scrollReel(-1));
qs('#reelNext').addEventListener('click', () => scrollReel(1));
reelTrack.addEventListener('scroll', updateNav, { passive: true });
window.addEventListener('resize', updateNav);

document.addEventListener('keydown', (event) => {
    if (event.target.closest('input, select, textarea, dialog')) return;
    if (event.key === 'ArrowRight') scrollReel(1);
    if (event.key === 'ArrowLeft') scrollReel(-1);
});

async function load() {
    const suffix = state.cinema ? `?cinema=${state.cinema}` : '';
    try {
        const data = await api(`/api/afisha${suffix}`);
        state.movies = data.movies;
        state.showtimes = data.showtimes;
        state.promos = data.promos || [];
        render();
    } catch (error) {
        reel.hidden = true;
        empty.hidden = false;
        empty.textContent = t('Не вдалося завантажити афішу.');
        toast(errorText(error), 'error');
    }
}

async function start() {
    state.cinema = selectedCinema();
    await mountChrome({
        active: 'afisha',
        onCinemaChange: (id) => {
            state.cinema = id;
            load();
        },
    });
    await load();
}

start();
