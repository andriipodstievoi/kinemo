// Спільні дрібниці: запити, тости, формати дат і сум.

export async function api(path, options = {}) {
    const response = await fetch(path, {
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

const MONTHS = ['січ', 'лют', 'бер', 'кві', 'тра', 'чер', 'лип', 'сер', 'вер', 'жов', 'лис', 'гру'];
const MONTHS_FULL = ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня',
    'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'];
const WEEKDAYS = ['неділя', 'понеділок', 'вівторок', 'середа', 'четвер', "п'ятниця", 'субота'];
const WEEKDAYS_SHORT = ['нд', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'];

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
    if (same(date, today)) return 'Сьогодні';
    if (same(date, tomorrow)) return 'Завтра';
    return `${WEEKDAYS_SHORT[date.getDay()]}, ${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

export const fullDate = (date) =>
    `${WEEKDAYS[date.getDay()]}, ${date.getDate()} ${MONTHS_FULL[date.getMonth()]}`;

/** Ціни живуть у євроцентах: 950 -> "9,50 €". */
export const money = (cents) => `${(cents / 100).toFixed(2).replace('.', ',')} €`;

/** Українська множина: 1 сеанс, 2 сеанси, 5 сеансів. */
export function plural(count, one, few, many) {
    const mod100 = count % 100;
    const mod10 = count % 10;
    if (mod100 >= 11 && mod100 <= 14) return `${count} ${many}`;
    if (mod10 === 1) return `${count} ${one}`;
    if (mod10 >= 2 && mod10 <= 4) return `${count} ${few}`;
    return `${count} ${many}`;
}

export const showsWord = (n) => plural(n, 'сеанс', 'сеанси', 'сеансів');
export const seatsWord = (n) => plural(n, 'місце', 'місця', 'місць');

export function minutes(total) {
    const h = Math.floor(total / 60);
    const m = total % 60;
    return h ? `${h} год ${m} хв` : `${m} хв`;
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
