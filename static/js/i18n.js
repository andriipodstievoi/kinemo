// Мова інтерфейсу: українська, російська, англійська, латиська.
//
// Ключами словника є самі українські рядки — відсутній переклад не перетворює
// сторінку на список ідентифікаторів, а лише лишає українську фразу.
//
// Сам словник переїхав у static/i18n.json: сторінки малюються на сервері, і
// йому потрібні ті самі рядки. Одна копія на два боки — інакше вони розійдуться.
// Сторінка приносить готову мову з собою, тому зайвого запиту тут немає.
//
// Дати, числа й суми віддані Intl: підставляти назви місяців чотирма мовами
// вручну — зайва робота й зайві помилки. На сервері Intl немає, тож там лежать
// таблиці (app/render.py) — браузер усе одно перемальовує ці підписи своїми.

const STORAGE_KEY = 'kinemo.lang';
const COOKIE_NAME = 'kinemo.lang';

export const LANGS = [
    { code: 'uk', label: 'Укр', locale: 'uk-UA', name: 'Українська' },
    { code: 'ru', label: 'Рус', locale: 'ru-RU', name: 'Русский' },
    { code: 'en', label: 'Eng', locale: 'en-GB', name: 'English' },
    { code: 'lv', label: 'Lat', locale: 'lv-LV', name: 'Latviešu' },
];

const CODES = LANGS.map((item) => item.code);

// --------------------------------------------------------------- словники
//
// Словник лежить у static/i18n.json — один файл і для сервера, і для браузера;
// дві копії тих самих рядків розійшлися б за тиждень. Сервер вкладає в сторінку
// лише активну мову (<script id="__i18n">), тому зайвого запиту немає, а
// розмітка приходить уже перекладеною.
//
// Ключами, як і раніше, є українські фрази: забутий переклад лишає українську.

const payload = (() => {
    const node = document.getElementById('__i18n');
    if (!node) return {};
    try {
        return JSON.parse(node.textContent) || {};
    } catch {
        return {};                       // зіпсований JSON не має ронити сторінку
    }
})();

const FORMS = payload.forms || {};

/** Мова сторінки: її обрав сервер, і розмітка вже намальована саме нею. */
function cookieLang() {
    const found = document.cookie.match(/(?:^|;\s*)kinemo\.lang=([a-z]{2})/);
    return found ? found[1] : null;
}

let current = (() => {
    if (CODES.includes(payload.lang)) return payload.lang;
    const saved = cookieLang() || localStorage.getItem(STORAGE_KEY);
    if (CODES.includes(saved)) return saved;
    const browser = (navigator.language || 'uk').slice(0, 2).toLowerCase();
    return CODES.includes(browser) ? browser : 'uk';
})();

const DICT = { [current]: payload.dict || {} };

export const lang = () => current;
export const locale = () => LANGS.find((item) => item.code === current).locale;

function writeCookie(code) {
    // Рік життя і Lax: вибір мови має пережити вкладку, але не їздити на чужі
    // сайти. Саме з цієї cookie сервер дізнається, якою мовою малювати сторінку.
    document.cookie = `${COOKIE_NAME}=${code}; path=/; max-age=31536000; samesite=lax`;
}

export function setLang(code) {
    if (!CODES.includes(code) || code === current) return;
    localStorage.setItem(STORAGE_KEY, code);
    writeCookie(code);
    current = code;
    // Рядки розкидані по всьому дереву й частина вже відмальована — простіше
    // й чесніше перемалювати сторінку, ніж полювати на кожен вузол. Тепер
    // перемальовує сервер, і нова мова приходить уже в розмітці.
    location.reload();
}

// Старий вибір жив у localStorage, якого сервер не бачить. Переносимо його в
// cookie один раз — інакше людина, яка колись обрала латиську, отримала б
// українську сторінку від сервера.
(() => {
    if (cookieLang()) return;
    const saved = localStorage.getItem(STORAGE_KEY);
    if (!CODES.includes(saved)) return;
    writeCookie(saved);
    if (saved !== payload.lang && !sessionStorage.getItem('kinemo.lang.moved')) {
        sessionStorage.setItem('kinemo.lang.moved', '1');
        location.reload();
    }
})();

function pluralIndex(code, count) {
    const mod10 = count % 10;
    const mod100 = count % 100;
    if (code === 'en') return count === 1 ? 0 : 1;
    if (code === 'lv') {
        if (mod10 === 0 || (mod100 >= 11 && mod100 <= 19)) return 2;
        if (mod10 === 1 && mod100 !== 11) return 0;
        return 1;
    }
    if (mod100 >= 11 && mod100 <= 14) return 2;
    if (mod10 === 1) return 0;
    if (mod10 >= 2 && mod10 <= 4) return 1;
    return 2;
}

/** «5 сеансів» / «5 showtimes» / «5 seansu». */
export function count(kind, value) {
    const forms = FORMS[kind]?.[current] || FORMS[kind]?.uk || [kind];
    return `${value} ${forms[pluralIndex(current, value)] ?? forms[forms.length - 1]}`;
}

// ------------------------------------------------------------------ переклад

/** t('Місця ({n})', {n: 3}) — ключем є українська фраза. */
export function t(text, params) {
    const table = DICT[current];
    let result = (table && table[text]) || text;
    if (params) {
        for (const [key, value] of Object.entries(params)) {
            result = result.replaceAll(`{${key}}`, value);
        }
    }
    return result;
}

/** Жанр приходить рядком «Драма · Комедія» — перекладаємо кожен складник. */
export function genre(value) {
    if (!value) return value;
    return value.split(' · ').map((part) => t(part.trim())).join(' · ');
}

// Помилки приходять із сервера українською, але мають код — за ним і перекладаємо.
const ERRORS = {
    hold_expired: 'Час утримання вийшов — місця повернулися в зал',
    seat_taken: 'Місце вже викупили',
    started: 'Сеанс не знайдено',
    not_found: 'Сеанс не знайдено',
    order_closed: 'Кухня вже не приймає замовлення на цей сеанс.',
};

export function errorText(error) {
    const known = ERRORS[error?.code];
    return known ? t(known) : (error?.message || t('Сервер не відповідає.'));
}

// -------------------------------------------------------- формати з Intl

// narrowSymbol — інакше українська локаль пише «9,50 EUR» замість «9,50 €».
const money = new Intl.NumberFormat(locale(), {
    style: 'currency', currency: 'EUR', currencyDisplay: 'narrowSymbol',
});

/** Ціни живуть у євроцентах. */
export const formatMoney = (cents) => money.format(cents / 100);

const dayShort = new Intl.DateTimeFormat(locale(), { weekday: 'short', day: 'numeric', month: 'short' });
const dayFull = new Intl.DateTimeFormat(locale(), { weekday: 'long', day: 'numeric', month: 'long' });
const dayMonth = new Intl.DateTimeFormat(locale(), { day: 'numeric', month: 'long' });

export const formatDayShort = (date) => dayShort.format(date);
export const formatDayFull = (date) => dayFull.format(date);
export const formatDayMonth = (date) => dayMonth.format(date);

// ------------------------------------------------- статичний текст сторінки

/**
 * Перекладає розмітку: у HTML лишається українська, а data-i18n позначає, що
 * рядок треба замінити. Так сторінка читабельна й без JavaScript.
 */
export function applyStatic(root = document) {
    for (const node of root.querySelectorAll('[data-i18n]')) {
        const source = node.dataset.i18n || node.textContent.trim();
        node.textContent = t(source);
    }
    for (const node of root.querySelectorAll('[data-i18n-attr]')) {
        for (const pair of node.dataset.i18nAttr.split(',')) {
            const [attr, source] = pair.split('|');
            if (attr && source) node.setAttribute(attr.trim(), t(source.trim()));
        }
    }
    // Заголовок вкладки має вигляд «Розділ — Кінемо»: перекладаємо перший бік.
    const whole = t(document.title);
    if (whole !== document.title) {
        document.title = whole;
    } else {
        const [head, ...rest] = document.title.split(' — ');
        if (rest.length) document.title = [t(head), ...rest].join(' — ');
    }

    document.documentElement.lang = current;
}
