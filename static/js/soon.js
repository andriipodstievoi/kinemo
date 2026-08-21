// «Скоро у прокаті»: прем'єри без сеансів — дати з TMDB.

import { api, el, qs, toast, minutes, plural, parseLocal } from './common.js';
import { mountChrome, poster } from './layout.js';

const host = qs('#soon');
const statsHost = qs('#soonStats');

const MONTHS = ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня',
    'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'];

function premiereLabel(iso) {
    const date = parseLocal(`${iso} 00:00`);
    const days = Math.round((date - new Date().setHours(0, 0, 0, 0)) / 86400000);
    const when = `${date.getDate()} ${MONTHS[date.getMonth()]}`;
    if (days <= 0) return { when, note: 'уже сьогодні' };
    if (days === 1) return { when, note: 'завтра' };
    if (days <= 30) return { when, note: `через ${plural(days, 'день', 'дні', 'днів')}` };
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
                el('span', { class: 'pill', text: movie.genre }),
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
                el('h2', { text: 'Список прем’єр порожній' }),
                el('p', { class: 'muted', style: 'margin:8px auto 0;max-width:56ch' }, [
                    'Розділ наповнюється з TMDB командою python -m tools.fetch_upcoming — ',
                    'для неї потрібен ключ у файлі .env.',
                ]),
            ]));
            return;
        }
        statsHost.replaceChildren(el('span', {
            class: 'pill pill--accent',
            text: plural(data.movies.length, 'прем’єра', 'прем’єри', 'прем’єр'),
        }));
        host.replaceChildren(...data.movies.map(card));
    } catch (error) {
        host.replaceChildren(el('p', { class: 'muted', text: 'Не вдалося завантажити прем’єри.' }));
        toast(error.message, 'error');
    }
}

mountChrome({ active: 'soon' }).then(load);
