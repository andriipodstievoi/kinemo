// Спільна шапка й підвал. Сторінок кілька, а розмітка одна — тримаємо її тут,
// щоб навігація й вибір кінотеатру не розʼїжджалися між сторінками.

import { api, el, qs, t, genre, lang, LANGS, setLang, applyStatic } from './common.js';

const STORAGE_KEY = 'kinemo.cinema';

const NAV = [
    { key: 'afisha', href: '/', label: 'Зараз у кіно' },
    { key: 'schedule', href: '/schedule', label: 'Розклад' },
    { key: 'soon', href: '/soon', label: 'Скоро у прокаті' },
    { key: 'promos', href: '/promos', label: 'Акції та знижки' },
    { key: 'cinemas', href: '/cinemas', label: 'Кінотеатри' },
    { key: 'tickets', href: '/tickets', label: 'Мої квитки' },
    { key: 'monitor', href: '/monitor', label: 'Монітор залів' },
    // label — українською; у шапці він проходить через t()
];

const LOGO = `<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2"
    stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="20" height="13" rx="2.5"/>
    <path d="M2 11h20M8 6v5M16 6v5"/></svg>`;

const PIN = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
    stroke-linecap="round" stroke-linejoin="round"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/>
    <circle cx="12" cy="10" r="3"/></svg>`;

/** 0 — «усі кінотеатри». */
export function selectedCinema() {
    const cookie = document.cookie.match(/(?:^|;\s*)kinemo\.cinema=(\d+)/);
    if (cookie) return Number(cookie[1]) || 0;
    return Number(localStorage.getItem(STORAGE_KEY)) || 0;
}

export function setSelectedCinema(id) {
    localStorage.setItem(STORAGE_KEY, String(id || 0));
    // Вибір їде і в cookie: сервер малює розклад саме обраного кінотеатру, а
    // localStorage він не бачить.
    document.cookie = `kinemo.cinema=${id || 0}; path=/; max-age=31536000; samesite=lax`;
}

let cinemasCache = null;

export async function loadCinemas() {
    if (!cinemasCache) {
        const data = await api('/api/cinemas');
        cinemasCache = data.cinemas;
    }
    return cinemasCache;
}

/** Перемикач мови: чотири короткі позначки, поточна підсвічена. */
function langPicker() {
    return el('div', { class: 'langs', role: 'group', 'aria-label': t('Мова') },
        LANGS.map((item) => el('button', {
            class: `langs__item ${item.code === lang() ? 'langs__item--on' : ''}`,
            type: 'button',
            lang: item.code,
            title: item.name,
            'aria-pressed': String(item.code === lang()),
            text: item.label,
            onclick: () => setLang(item.code),
        })));
}


function picker(cinemas, onChange) {
    const current = selectedCinema();
    const active = cinemas.find((c) => c.id === current);

    const name = el('div', {
        class: 'picker__name',
        text: active ? active.name : t('Усі кінотеатри'),
    });

    const select = el('select', {
        'aria-label': t('Кінотеатр'),
        onchange: (event) => {
            const id = Number(event.target.value);
            setSelectedCinema(id);
            const picked = cinemas.find((c) => c.id === id);
            name.textContent = picked ? picked.name : t('Усі кінотеатри');
            if (onChange) onChange(id);
        },
    }, [
        el('option', { value: '0', text: t('Усі кінотеатри') }),
        ...cinemas.map((c) => el('option', { value: String(c.id), text: c.name })),
    ]);
    select.value = String(current);

    return el('div', { class: 'picker' }, [
        el('span', { html: PIN }),
        el('div', { class: 'picker__text' }, [
            el('div', { class: 'picker__city', text: t(cinemas.length ? cinemas[0].city : 'Рига') }),
            name,
        ]),
        select,
    ]);
}

/**
 * Постер фільму. Якщо справжнє зображення завантажене (див. tools/fetch_posters.py),
 * показуємо його; інакше лишається намальований — з типографікою, а не порожня пляма.
 * Картинка кладеться поверх намальованого, тож поки вона вантажиться або якщо
 * файл зник, картка все одно виглядає закінченою.
 */
export function poster(movie, extraClass = '') {
    const art = el('div', { class: 'poster__art' }, [
        el('span', { class: 'poster__type', text: movie.title }),
        movie.original_title && movie.original_title !== movie.title
            ? el('span', { class: 'poster__orig', text: movie.original_title }) : null,
        el('span', { class: 'poster__rule' }),
        el('span', {
            class: 'poster__foot',
            text: [genre(movie.genre), movie.year, movie.age_rating]
                .filter(Boolean).join(' · '),
        }),
    ]);

    const node = el('div', {
        class: `poster ${extraClass}`,
        style: `--p1:${movie.accent}; --p2:${movie.accent_2}`,
    }, [art]);

    if (movie.poster_url) {
        const image = el('img', {
            class: 'poster__img',
            src: movie.poster_url,
            alt: t('Постер фільму «{title}»', { title: movie.title }),
            decoding: 'async',
        });
        // Без loading="lazy" і без приховування до події load. Постерів на
        // сторінці десяток, вони дрібні, а відкладене завантаження тут уміє
        // не спрацювати зовсім — і картка лишається з намальованим постером,
        // хоча справжній лежить поруч. Зображення просто малюється поверх
        // намальованого в міру завантаження.
        image.addEventListener('error', () => image.remove());
        node.appendChild(image);
    }

    if (movie.badge) node.appendChild(el('span', { class: 'poster__badge', text: t(movie.badge) }));
    return node;
}



/**
 * Вікно з трейлером. Створюється один раз і перевикористовується.
 *
 * Зупинку відео робимо явно, а не в обробнику події close: у частині рушіїв
 * dialog.close() її не надсилає, і трейлер продовжував грати за закритим
 * вікном — чутно, але не видно.
 */
let trailerBox = null;

function closeTrailer() {
    if (!trailerBox) return;
    trailerBox._frame.src = 'about:blank';
    if (trailerBox.open) trailerBox.close();
}

export function openTrailer(movie) {
    if (!movie.trailer_url) return;
    if (!trailerBox) {
        const frame = el('iframe', {
            allow: 'accelerometer; encrypted-media; picture-in-picture; fullscreen',
            allowfullscreen: true,
            referrerpolicy: 'strict-origin-when-cross-origin',
            title: 'Трейлер',
        });
        const caption = el('strong', {});
        trailerBox = el('dialog', { id: 'trailerBox' }, [
            frame,
            el('div', { class: 'trailer__bar' }, [
                caption,
                el('button', {
                    class: 'btn btn--sm', type: 'button', text: 'Закрити',
                    onclick: closeTrailer,
                }),
            ]),
        ]);
        trailerBox.addEventListener('close', () => { frame.src = 'about:blank'; });
        trailerBox.addEventListener('cancel', (event) => {   // Esc
            event.preventDefault();
            closeTrailer();
        });
        trailerBox.addEventListener('click', (event) => {    // клік по підкладці
            if (event.target === trailerBox) closeTrailer();
        });
        trailerBox._frame = frame;
        trailerBox._caption = caption;
        document.body.appendChild(trailerBox);
    }
    trailerBox._caption.textContent = movie.title;
    trailerBox._frame.title = `Трейлер: ${movie.title}`;
    trailerBox._frame.src = `${movie.trailer_url}?autoplay=1&rel=0`;
    trailerBox.showModal();
}


function footer() {
    return el('footer', { class: 'footer' }, [
        el('div', { class: 'footer__inner' }, [
            el('div', {}, [
                el('h4', { text: 'Кінемо' }),
                el('div', {}, [el('a', { href: '/', text: t('Зараз у кіно') })]),
                el('div', {}, [el('a', { href: '/schedule', text: t('Розклад') })]),
                el('div', {}, [el('a', { href: '/soon', text: t('Скоро у прокаті') })]),
                el('div', {}, [el('a', { href: '/promos', text: t('Акції та знижки') })]),
                el('div', {}, [el('a', { href: '/cinemas', text: t('Кінотеатри') })]),
                el('div', {}, [el('a', { href: '/tickets', text: t('Мої квитки') })]),
            ]),
            el('div', {}, [
                el('h4', { text: 'Кінемо Origo' }),
                el('div', { text: 'Satekles iela 2b, Rīga' }),
                el('div', { class: 'tiny', text: t('Центральний вокзал — 2 хвилини пішки') }),
            ]),
            el('div', {}, [
                el('h4', { text: 'Кінемо Alfa' }),
                el('div', { text: 'Brīvības gatve 372, Rīga' }),
                el('div', { class: 'tiny', text: t('ТРЦ Alfa — тролейбус 11, 18') }),
            ]),
            el('div', {}, [
                el('h4', { text: t('Каса') }),
                el('div', { text: t('Щодня 10:00 — 23:30') }),
                el('div', { class: 'tiny', text: t('Повернення квитка — не пізніше ніж за 30 хв до сеансу') }),
            ]),
            el('div', { class: 'footer__note' }, [
                t('Демонстраційний проєкт. Фільми в афіші — справжні, ті, що йдуть у прокаті '
                  + 'зараз; сеанси, ціни, зали й наявність місць вигадані. Оплата не проводиться. '
                  + 'Постери — з бази The Movie Database (TMDB); TMDB не схвалює цей проєкт.'),
            ]),
        ]),
    ]);
}

/**
 * Оживляє шапку, яку намалював сервер: вішає обробники на готові вузли.
 *
 * Перемальовувати її наново не можна — саме поява шапки посеред завантаження
 * і зсувала сторінку вниз (див. app/render.py).
 */
function adoptChrome(bar, cinemas, onCinemaChange) {
    for (const button of bar.querySelectorAll('.langs__item')) {
        button.addEventListener('click', () => setLang(button.getAttribute('lang')));
    }

    const select = bar.querySelector('.picker select');
    const name = bar.querySelector('.picker__name');
    if (select) {
        select.value = String(selectedCinema());
        select.addEventListener('change', (event) => {
            const id = Number(event.target.value);
            setSelectedCinema(id);
            const picked = cinemas.find((c) => c.id === id);
            if (name) name.textContent = picked ? picked.name : t('Усі кінотеатри');
            if (onCinemaChange) onCinemaChange(id);
        });
    }
}

/**
 * Малює шапку й підвал навколо вмісту сторінки.
 * onCinemaChange викликається, коли людина перемикає кінотеатр у селекторі.
 */
export async function mountChrome({ active, onCinemaChange } = {}) {
    const cinemas = await loadCinemas().catch(() => []);

    const ready = document.querySelector('header.topbar');
    if (ready) {
        adoptChrome(ready, cinemas, onCinemaChange);
        applyStatic();
        return cinemas;
    }

    const bar = el('header', { class: 'topbar' }, [
        el('div', { class: 'topbar__inner' }, [
            el('a', { class: 'brand', href: '/' }, [
                el('span', { class: 'brand__mark', html: LOGO, 'aria-hidden': 'true' }),
                'Кінемо',
            ]),
            el('nav', { class: 'nav' }, NAV.map((item) => el('a', {
                href: item.href,
                text: t(item.label),
                'aria-current': item.key === active ? 'page' : null,
            }))),
            el('div', { class: 'topbar__right' }, [
                langPicker(),
                picker(cinemas, onCinemaChange),
                el('a', { class: 'btn btn--primary btn--sm', href: '/tickets', text: t('Мої квитки') }),
            ]),
        ]),
    ]);

    document.body.prepend(bar);
    document.body.append(footer());
    applyStatic();          // статичний текст сторінки — теж потрібною мовою
    return cinemas;
}

/** Підпис поточного кінотеатру для заголовків сторінок. */
export function cinemaName(cinemas, id) {
    const found = cinemas.find((c) => c.id === id);
    return found ? found.name : 'усі кінотеатри';
}

export { qs };
