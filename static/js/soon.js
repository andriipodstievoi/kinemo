// «Скоро у прокаті»: прем'єри без сеансів — дати з TMDB.

import { api, el, qs, toast, minutes, parseLocal, dayMonth, count, t, genre, errorText } from './common.js';
import { mountChrome, poster } from './layout.js';

const host = qs('#soon');
const statsHost = qs('#soonStats');

function premiereLabel(iso) {
    const date = parseLocal(`${iso} 00:00`);
    const days = Math.round((date - new Date().setHours(0, 0, 0, 0)) / 86400000);
    const when = dayMonth(date);
    if (days <= 0) return { when, note: t('уже сьогодні') };
    if (days === 1) return { when, note: t('завтра') };
    if (days <= 30) return { when, note: t('через {n}', { n: count('days', days) }) };
    return { when, note: `${date.getFullYear()}` };
}

function card(movie) {
    const premiere = premiereLabel(movie.release_date);
    return el('article', { class: 'soon-card' }, [
        poster(movie),
        el('div', { class: 'soon-card__body' }, [
            el('h3', { text: movie.title }),
            movie.original_title && movie.original_title !== movie.title
                ? el('div', { class: 'movie__orig', text: movie.original_title }) : null,
            el('div', { class: 'soon-card__date' }, [
                el('strong', { text: premiere.when }),
                el('span', { class: 'tiny muted', text: premiere.note }),
            ]),
            el('div', { class: 'movie__meta' }, [
                el('span', { class: 'pill', text: genre(movie.genre) }),
                movie.duration_min
                    ? el('span', { class: 'pill', text: minutes(movie.duration_min) }) : null,
                el('span', { class: 'pill', text: movie.age_rating }),
            ]),
            movie.synopsis
                ? el('p', { class: 'soon-card__text', text: movie.synopsis }) : null,
        ]),
    ]);
}

async function load() {
    try {
        const data = await api('/api/soon');
        if (!data.movies.length) {
            host.replaceChildren(el('div', { class: 'card', style: 'text-align:center;padding:32px' }, [
                el('h2', { text: t('Список прем’єр порожній') }),
                el('p', { class: 'muted', style: 'margin:8px auto 0;max-width:56ch' }, [
                    t('Розділ наповнюється з TMDB — для цього потрібен ключ.'),
                ]),
            ]));
            return;
        }
        statsHost.replaceChildren(el('span', {
            class: 'pill pill--accent',
            text: count('premieres', data.movies.length),
        }));
        host.replaceChildren(...data.movies.map(card));
    } catch (error) {
        host.replaceChildren(el('p', { class: 'muted', text: t('Не вдалося завантажити прем’єри.') }));
        toast(errorText(error), 'error');
    }
}

mountChrome({ active: 'soon' }).then(load);
