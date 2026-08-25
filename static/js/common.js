// Спільні дрібниці: запити, тости, формати дат і сум.

import * as i18n from './i18n.js';

/**
 * Відповіді, які сервер уже вклав у сторінку разом із розміткою.
 *
 * Сторінка малюється на сервері, тож ті самі дані їхали б по мережі вдруге:
 * спершу HTML, потім той самий JSON. Перший запит кожного шляху береться
 * звідси й одразу викидається — далі все йде в мережу, як і раніше, бо
 * зайнятість місць змінюється, поки людина дивиться.
 */
const preloaded = (() => {
    const node = document.getElementById('__preload');
    if (!node) return new Map();
    try {
        return new Map(Object.entries(JSON.parse(node.textContent) || {}));
    } catch {
        return new Map();
    }
})();

export async function api(path, options = {}) {
    // Мова їде з кожним запитом: назви фільмів приходять із бази вже потрібною.
    const url = new URL(path, location.origin);
    if (!url.searchParams.has('lang')) url.searchParams.set('lang', i18n.lang());
    const target = url.pathname + url.search;

    if (!options.method && preloaded.has(target)) {
        const ready = preloaded.get(target);
        preloaded.delete(target);
        return ready;
    }

    const response = await fetch(target, {
        credentials: 'same-origin',
        headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
        ...options,
    });
    let payload = null;
    try {
        payload = await response.json();
    } catch {
        payload = null;
    }
    if (!response.ok) {
        const error = new Error((payload && payload.message) || `Помилка ${response.status}`);
        error.code = (payload && payload.error) || 'http_error';
        error.status = response.status;
        error.payload = payload;
        throw error;
    }
    return payload;
}

export const post = (path, body) =>
    api(path, { method: 'POST', body: JSON.stringify(body || {}) });

// ------------------------------------------------------------------- тости

let toastHost = null;

export function toast(message, kind = 'info', ttl = 4200) {
    if (!toastHost) {
        toastHost = document.createElement('div');
        toastHost.className = 'toasts';
        toastHost.setAttribute('role', 'status');
        toastHost.setAttribute('aria-live', 'polite');
        document.body.appendChild(toastHost);
    }
    const node = document.createElement('div');
    node.className = `toast toast--${kind}`;
    node.textContent = message;
    toastHost.appendChild(node);
    setTimeout(() => {
        node.classList.add('toast--out');
        setTimeout(() => node.remove(), 260);
    }, ttl);
    return node;
}

// ------------------------------------------------------------------ формати
//
// Назви місяців і формат сум чотирма мовами дає Intl — див. i18n.js.

export {
    t, count, genre, errorText, formatMoney as money, lang, LANGS, setLang, applyStatic,
} from './i18n.js';

/** 'YYYY-MM-DD HH:MM' — локальний час сеансу, без зсувів. */
export function parseLocal(value) {
    const [date, time] = value.split(' ');
    const [y, m, d] = date.split('-').map(Number);
    const [hh, mm] = time.split(':').map(Number);
    return new Date(y, m - 1, d, hh, mm);
}

/** 'YYYY-MM-DD HH:MM:SS' у UTC — час сервера. */
export function parseUtc(value) {
    return value ? new Date(`${value.replace(' ', 'T')}Z`) : null;
}

export const clock = (date) =>
    `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`;

export function dayLabel(date, today = new Date()) {
    const same = (a, b) => a.toDateString() === b.toDateString();
    const tomorrow = new Date(today.getTime() + 86400000);
    if (same(date, today)) return i18n.t('Сьогодні');
    if (same(date, tomorrow)) return i18n.t('Завтра');
    return i18n.formatDayShort(date);
}

export const fullDate = (date) => i18n.formatDayFull(date);
export const dayMonth = (date) => i18n.formatDayMonth(date);

export const showsWord = (n) => i18n.count('shows', n);
export const seatsWord = (n) => i18n.count('seats', n);

export function minutes(total) {
    const h = Math.floor(total / 60);
    const m = total % 60;
    return h ? `${h} ${i18n.t('год')} ${m} ${i18n.t('хв')}` : `${m} ${i18n.t('хв')}`;
}

export function countdown(ms) {
    const total = Math.max(0, Math.ceil(ms / 1000));
    return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`;
}

// ------------------------------------------------------------------- DOM

export function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
        if (value === null || value === undefined || value === false) continue;
        if (key === 'class') node.className = value;
        else if (key === 'text') node.textContent = value;
        else if (key === 'html') node.innerHTML = value;
        else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
        else node.setAttribute(key, value === true ? '' : value);
    }
    for (const child of [].concat(children)) {
        if (child === null || child === undefined || child === false) continue;
        node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
    }
    return node;
}

export const svgEl = (tag, attrs = {}) => {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) {
        if (value === null || value === undefined) continue;
        node.setAttribute(key, value);
    }
    return node;
};

export const qs = (selector, scope = document) => scope.querySelector(selector);

/** Годинник сервера: тримає різницю, щоб таймер не брехав через зсув на клієнті. */
export function serverClock() {
    let offset = 0;
    return {
        sync(serverTime) {
            const parsed = parseUtc(serverTime);
            if (parsed) offset = parsed.getTime() - Date.now();
        },
        now() {
            return Date.now() + offset;
        },
    };
}
