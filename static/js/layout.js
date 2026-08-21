// Спільна шапка й підвал. Сторінок кілька, а розмітка одна — тримаємо її тут,
// щоб навігація й вибір кінотеатру не розʼїжджалися між сторінками.

import { api, el, qs } from './common.js';

const STORAGE_KEY = 'kinemo.cinema';

const NAV = [
    { key: 'afisha', href: '/', label: 'Зараз у кіно' },
    { key: 'cinemas', href: '/cinemas', label: 'Кінотеатри' },
    { key: 'tickets', href: '/tickets', label: 'Мої квитки' },
    { key: 'monitor', href: '/monitor', label: 'Монітор залів' },
];

const LOGO = `<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2"
    stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="20" height="13" rx="2.5"/>
    <path d="M2 11h20M8 6v5M16 6v5"/></svg>`;

const PIN = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
    stroke-linecap="round" stroke-linejoin="round"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/>
    <circle cx="12" cy="10" r="3"/></svg>`;

/** 0 — «усі кінотеатри». */
export function selectedCinema() {
    return Number(localStorage.getItem(STORAGE_KEY)) || 0;
}

export function setSelectedCinema(id) {
    localStorage.setItem(STORAGE_KEY, String(id || 0));
}

let cinemasCache = null;

export async function loadCinemas() {
    if (!cinemasCache) {
        const data = await api('/api/cinemas');
        cinemasCache = data.cinemas;
    }
    return cinemasCache;
}

function picker(cinemas, onChange) {
    const current = selectedCinema();
    const active = cinemas.find((c) => c.id === current);

    const name = el('div', {
        class: 'picker__name',
        text: active ? active.name : 'Усі кінотеатри',
    });

    const select = el('select', {
        'aria-label': 'Кінотеатр',
        onchange: (event) => {
            const id = Number(event.target.value);
            setSelectedCinema(id);
            const picked = cinemas.find((c) => c.id === id);
            name.textContent = picked ? picked.name : 'Усі кінотеатри';
            if (onChange) onChange(id);
        },
    }, [
        el('option', { value: '0', text: 'Усі кінотеатри' }),
        ...cinemas.map((c) => el('option', { value: String(c.id), text: c.name })),
    ]);
    select.value = String(current);

    return el('div', { class: 'picker' }, [
        el('span', { html: PIN }),
        el('div', { class: 'picker__text' }, [
            el('div', { class: 'picker__city', text: cinemas.length ? cinemas[0].city : 'Рига' }),
            name,
        ]),
        select,
    ]);
}

/** Постер без картинки: градієнт бренду фільму плюс назва. */
export function poster(movie, extraClass = '') {
    return el('div', {
        class: `poster ${extraClass}`,
        style: `background: linear-gradient(158deg, ${movie.accent} 0%, ${movie.accent_2} 78%);`,
    }, [
        movie.badge ? el('span', { class: 'poster__badge', text: movie.badge }) : null,
        el('span', { class: 'poster__title', text: movie.title }),
    ]);
}


function footer() {
    return el('footer', { class: 'footer' }, [
        el('div', { class: 'footer__inner' }, [
            el('div', {}, [
                el('h4', { text: 'Кінемо' }),
                el('div', {}, [el('a', { href: '/', text: 'Зараз у кіно' })]),
                el('div', {}, [el('a', { href: '/cinemas', text: 'Кінотеатри' })]),
                el('div', {}, [el('a', { href: '/tickets', text: 'Мої квитки' })]),
            ]),
            el('div', {}, [
                el('h4', { text: 'Кінемо Origo' }),
                el('div', { text: 'Satekles iela 2b, Rīga' }),
                el('div', { class: 'tiny', text: 'Центральний вокзал — 2 хвилини пішки' }),
            ]),
            el('div', {}, [
                el('h4', { text: 'Кінемо Alfa' }),
                el('div', { text: 'Brīvības gatve 372, Rīga' }),
                el('div', { class: 'tiny', text: 'ТРЦ Alfa — тролейбус 11, 18' }),
            ]),
            el('div', {}, [
                el('h4', { text: 'Каса' }),
                el('div', { text: 'Щодня 10:00 — 23:30' }),
                el('div', { class: 'tiny', text: 'Повернення квитка — не пізніше ніж за 30 хв до сеансу' }),
            ]),
            el('div', { class: 'footer__note' }, [
                'Демонстраційний проєкт. Фільми в афіші — справжні, ті, що йдуть у прокаті '
                + 'зараз; сеанси, ціни, зали й наявність місць вигадані. Оплата не проводиться.',
            ]),
        ]),
    ]);
}

/**
 * Малює шапку й підвал навколо вмісту сторінки.
 * onCinemaChange викликається, коли людина перемикає кінотеатр у селекторі.
 */
export async function mountChrome({ active, onCinemaChange } = {}) {
    const cinemas = await loadCinemas().catch(() => []);

    const bar = el('header', { class: 'topbar' }, [
        el('div', { class: 'topbar__inner' }, [
            el('a', { class: 'brand', href: '/' }, [
                el('span', { class: 'brand__mark', html: LOGO, 'aria-hidden': 'true' }),
                'Кінемо',
            ]),
            el('nav', { class: 'nav' }, NAV.map((item) => el('a', {
                href: item.href,
                text: item.label,
                'aria-current': item.key === active ? 'page' : null,
            }))),
            el('div', { class: 'topbar__right' }, [
                picker(cinemas, onCinemaChange),
                el('a', { class: 'btn btn--primary btn--sm', href: '/tickets', text: 'Мої квитки' }),
            ]),
        ]),
    ]);

    document.body.prepend(bar);
    document.body.append(footer());
    return cinemas;
}

/** Підпис поточного кінотеатру для заголовків сторінок. */
export function cinemaName(cinemas, id) {
    const found = cinemas.find((c) => c.id === id);
    return found ? found.name : 'усі кінотеатри';
}

export { qs };
