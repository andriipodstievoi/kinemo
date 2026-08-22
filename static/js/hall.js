// Схема залу: SVG із бази, живі оновлення через SSE, утримання з таймером.

import {
    api, post, el, svgEl, qs, toast, money, minutes, clock, fullDate,
    parseLocal, parseUtc, countdown, serverClock, t, count, errorText,
} from './common.js';
import { mountChrome } from './layout.js';

const showtimeId = Number(new URLSearchParams(location.search).get('showtime'));
const srvClock = serverClock();

const app = {
    map: null,
    seats: new Map(),          // id -> { data, node }
    session: '',
    selection: { seats: [], expires_at: null, total: 0 },
    pending: new Set(),
    stream: null,
    everConnected: false,
    holdTtl: 600,
};

const dom = {
    svg: qs('#seatmap'),
    legend: qs('#legend'),
    title: qs('#movieTitle'),
    head: qs('#showHead'),
    back: qs('#backLink'),
    hallName: qs('#hallName'),
    hallStats: qs('#hallStats'),
    live: qs('#liveState'),
    timerSlot: qs('#timerSlot'),
    chosen: qs('#chosen'),
    totals: qs('#totals'),
    pickCount: qs('#pickCount'),
    payBtn: qs('#payBtn'),
    rivalBtn: qs('#rivalBtn'),
    checkout: qs('#checkout'),
    checkoutForm: qs('#checkoutForm'),
    checkoutSummary: qs('#checkoutSummary'),
    confirmBtn: qs('#confirmBtn'),
};

const CATEGORY_COLORS = {
    econom: 'var(--seat-econom)',
    standard: 'var(--seat-standard)',
    comfort: 'var(--seat-comfort)',
    love: 'var(--seat-love)',
    vip: 'var(--seat-vip)',
    accessible: 'var(--seat-accessible)',
};

// --------------------------------------------------------------- малювання

/** Межі крісел — з них рахуємо viewBox, щоб схема заповнювала картку. */
function seatBounds(seats) {
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const seat of seats) {
        minX = Math.min(minX, seat.x);
        maxX = Math.max(maxX, seat.x + seat.w);
        minY = Math.min(minY, seat.y);
        maxY = Math.max(maxY, seat.y + seat.h);
    }
    return { minX, maxX, minY, maxY };
}

function drawScreen(hall, bounds) {
    const curve = hall.screen_curve;
    const centre = (bounds.minX + bounds.maxX) / 2;
    const span = bounds.maxX - bounds.minX;
    const baseY = bounds.minY - 76;

    const defs = svgEl('defs');
    defs.innerHTML = `
        <linearGradient id="screenGrad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="#2a2a34"/>
            <stop offset="50%" stop-color="#dcdce6"/>
            <stop offset="100%" stop-color="#2a2a34"/>
        </linearGradient>
        <radialGradient id="glowGrad" cx="50%" cy="0%" r="80%">
            <stop offset="0%" stop-color="#e8e8f2" stop-opacity=".34"/>
            <stop offset="100%" stop-color="#e8e8f2" stop-opacity="0"/>
        </radialGradient>`;

    return [
        defs,
        svgEl('ellipse', {
            cx: centre, cy: baseY + 30, rx: span * 0.5, ry: 64, fill: 'url(#glowGrad)',
        }),
        svgEl('path', {
            class: 'screen-arc',
            d: `M ${centre - span * 0.46} ${baseY} Q ${centre} ${baseY - curve}`
                + ` ${centre + span * 0.46} ${baseY}`,
        }),
        svgEl('text', { class: 'screen-caption', x: centre, y: baseY - curve - 18 }),
    ];
}

function seatTitle(seat, categories) {
    const category = categories.find((c) => c.code === seat.category);
    const parts = [t('Ряд {row}, місце {seat}', { row: seat.row_label, seat: seat.seat_no }),
        category ? t(category.title) : seat.category, money(seat.price)];
    if (seat.capacity > 1) parts.push(t('на {n}', { n: seat.capacity }));
    if (seat.food) parts.push(t('меню до крісла'));
    return parts.join(' · ');
}

function drawSeat(seat, categories) {
    const group = svgEl('g', {
        class: `seat seat--${seat.category} seat--${seat.state}`,
        'data-seat': seat.id,
        tabindex: seat.state === 'sold' ? -1 : 0,
        role: 'button',
        'aria-label': seatTitle(seat, categories),
    });
    const title = svgEl('title');
    title.textContent = seatTitle(seat, categories);
    group.append(
        title,
        svgEl('rect', {
            class: 'seat__base', x: seat.x, y: seat.y,
            width: seat.w, height: seat.h, rx: Math.min(7, seat.h / 4),
        }),
        svgEl('rect', {
            class: 'seat__cushion', x: seat.x + 3, y: seat.y + seat.h * 0.66,
            width: seat.w - 6, height: seat.h * 0.26, rx: 3, fill: 'rgba(0,0,0,.4)',
        }),
    );
    if (seat.w >= 30) {
        const label = svgEl('text', {
            class: 'seat__num', x: seat.x + seat.w / 2, y: seat.y + seat.h * 0.46,
        });
        label.textContent = seat.seat_no;
        group.appendChild(label);
    }
    return group;
}

function drawRowLabels(seats) {
    const rows = new Map();
    for (const seat of seats) {
        const row = rows.get(seat.row)
            || { label: seat.row_label, min: Infinity, max: -Infinity, y: 0 };
        row.min = Math.min(row.min, seat.x);
        row.max = Math.max(row.max, seat.x + seat.w);
        row.y = Math.max(row.y, seat.y + seat.h / 2);
        rows.set(seat.row, row);
    }
    const nodes = [];
    for (const row of rows.values()) {
        for (const x of [row.min - 20, row.max + 20]) {
            const node = svgEl('text', { class: 'row-label', x, y: row.y });
            node.textContent = row.label;
            nodes.push(node);
        }
    }
    return nodes;
}

function buildMap() {
    const { hall, seats, categories } = app.map;
    const bounds = seatBounds(seats);
    const top = bounds.minY - 76 - hall.screen_curve - 40;   // над екраном і підписом
    dom.svg.replaceChildren();
    dom.svg.setAttribute('viewBox', [
        bounds.minX - 62,
        top,
        bounds.maxX - bounds.minX + 124,
        bounds.maxY - top + 44,
    ].join(' '));

    const screen = drawScreen(hall, bounds);
    screen[screen.length - 1].textContent = `${t('екран')} · ${app.map.showtime.format}`;
    dom.svg.append(...screen, ...drawRowLabels(seats));

    app.seats.clear();
    const layer = svgEl('g');
    for (const seat of seats) {
        const node = drawSeat(seat, categories);
        layer.appendChild(node);
        app.seats.set(seat.id, { data: seat, node });
    }
    dom.svg.appendChild(layer);
}

function drawLegend() {
    const present = new Set(app.map.seats.map((s) => s.category));
    const chips = app.map.categories
        .filter((c) => present.has(c.code))
        .map((c) => el('span', { title: c.note }, [
            el('i', { style: `background:${CATEGORY_COLORS[c.code] || 'var(--seat-standard)'}` }),
            `${t(c.title)} · ${money(Math.round(app.map.showtime.base_price * c.multiplier / 50) * 50)}`,
        ]));
    dom.legend.replaceChildren(
        ...chips,
        el('span', {}, [el('i', { style: 'background:var(--accent)' }), t('ваш вибір')]),
        el('span', {}, [el('i', { style: 'background:var(--seat-held)' }), t('хтось обирає')]),
        el('span', {}, [el('i', { style: 'background:var(--seat-sold)' }), t('продано')]),
    );
}

// ----------------------------------------------------------------- стани

function setSeatState(seatId, nextState) {
    const entry = app.seats.get(seatId);
    if (!entry || entry.data.state === nextState) return;
    entry.node.classList.remove(`seat--${entry.data.state}`);
    entry.data.state = nextState;
    entry.node.classList.add(`seat--${nextState}`);
    entry.node.setAttribute('tabindex', nextState === 'sold' ? -1 : 0);
    entry.node.classList.add('seat--flash');
    setTimeout(() => entry.node.classList.remove('seat--flash'), 180);
}

function setPending(seatId, on) {
    const entry = app.seats.get(seatId);
    if (!entry) return;
    entry.node.classList.toggle('seat--pending', on);
    if (on) app.pending.add(seatId); else app.pending.delete(seatId);
}

function refreshStats() {
    const counts = { free: 0, held: 0, sold: 0, mine: 0 };
    for (const { data } of app.seats.values()) counts[data.state] += 1;
    dom.hallStats.textContent = [
        t('вільно {n}', { n: counts.free }),
        t('тримають {n}', { n: counts.held }),
        t('продано {n}', { n: counts.sold }),
    ].join(' · ');
}

// ---------------------------------------------------------------- таймер

let timerHandle = null;

function renderTimer() {
    const deadline = app.selection.expires_at
        ? parseUtc(app.selection.expires_at).getTime() : null;
    if (!deadline || !app.selection.seats.length) {
        dom.timerSlot.replaceChildren();
        return;
    }
    const left = deadline - srvClock.now();
    const ratio = Math.max(0, Math.min(1, left / (app.holdTtl * 1000)));
    const warn = left <= 120000;

    dom.timerSlot.replaceChildren(el('div', { class: `timer ${warn ? 'timer--warn' : ''}` }, [
        el('div', { style: 'flex:1' }, [
            el('div', { class: 'timer__value mono', text: countdown(left) }),
            el('div', { class: 'timer__bar' }, [
                el('i', { class: 'timer__fill', style: `width:${ratio * 100}%` }),
            ]),
            el('div', {
                class: 'timer__label',
                text: warn ? t('Час майже вийшов — місця повернуться в зал')
                    : t('Місця утримуються за вами · {n}',
                        { n: count('seats', app.selection.seats.length) }),
            }),
        ]),
        warn ? el('button', {
            class: 'btn btn--sm', type: 'button', text: t('+10 хв'), onclick: extendHold,
        }) : null,
    ]));
}

function startTimer() {
    if (timerHandle) clearInterval(timerHandle);
    timerHandle = setInterval(() => {
        if (!app.selection.seats.length) return;
        const deadline = parseUtc(app.selection.expires_at);
        if (deadline && deadline.getTime() - srvClock.now() <= 0) {
            toast(t('Час утримання вийшов — місця повернулися в зал'), 'warn');
            applySelection({ seats: [], expires_at: null, total: 0 });
            reload();
            return;
        }
        renderTimer();
    }, 500);
}

async function extendHold() {
    try {
        applySelection(await post(`/api/showtimes/${showtimeId}/extend`));
        toast(t('Утримання продовжено ще на 10 хвилин'), 'ok');
    } catch (error) {
        toast(errorText(error), 'error');
        reload();
    }
}

// -------------------------------------------------------------------- вибір

// Кліки летять паралельно, і відповіді можуть вернутися не в тому порядку,
// в якому пішли. Кожен запит отримує номер; старіша відповідь не має права
// затерти свіжішу картину вибору.
let selectionTicket = 0;
let appliedTicket = 0;

const nextTicket = () => (selectionTicket += 1);

function renderChosen() {
    dom.pickCount.textContent = app.selection.seats.length;
    if (!app.selection.seats.length) {
        dom.chosen.replaceChildren(el('div', {
            class: 'empty-hint',
            text: t('Клікніть по вільному кріслу на схемі — воно одразу закріпиться за вами.'),
        }));
        return;
    }
    dom.chosen.replaceChildren(el('div', { class: 'chosen' }, app.selection.seats.map((seat) => {
        const category = app.map.categories.find((c) => c.code === seat.category);
        return el('div', { class: 'chosen__row' }, [
            el('span', { class: 'chosen__seat', text: seat.label }),
            el('span', {
                class: 'chosen__cat',
                text: (category ? t(category.title) : seat.category)
                    + (seat.food ? ` · ${t('меню')}` : ''),
            }),
            el('span', { class: 'chosen__price mono', text: money(seat.price) }),
            el('button', {
                class: 'chosen__drop', type: 'button', title: t('Прибрати'), text: '✕',
                onclick: () => releaseSeat(seat.id),
            }),
        ]);
    })));
}

function renderTotals() {
    dom.totals.replaceChildren(
        el('div', { class: 'totals__row' }, [
            el('span', { text: t('Місця ({n})', { n: app.selection.seats.length }) }),
            el('span', { class: 'mono', text: money(app.selection.total) }),
        ]),
        el('div', { class: 'totals__row totals__row--grand' }, [
            el('span', { text: t('До сплати') }),
            el('span', { class: 'mono', text: money(app.selection.total) }),
        ]),
    );
    dom.payBtn.disabled = !app.selection.seats.length;
}

function applySelection(selection, ticket = nextTicket()) {
    if (ticket < appliedTicket) return;
    appliedTicket = ticket;
    app.selection = selection;
    renderChosen();
    renderTotals();
    renderTimer();
}

// ---------------------------------------------------------------- дії з місцями

async function holdSeat(seatId) {
    setPending(seatId, true);
    const ticket = nextTicket();
    try {
        const result = await post(`/api/showtimes/${showtimeId}/hold`, { seats: [seatId] });
        srvClock.sync(result.server_time);
        for (const rejection of result.rejected) {
            const messages = {
                held: 'Хтось встиг обрати це місце за мить до вас',
                sold: 'Місце вже викупили',
                limit: 'За раз можна взяти не більше 8 місць',
                unknown: 'Такого місця в залі немає',
            };
            toast(t(messages[rejection.reason] || 'Місце недоступне'), 'warn');
            setSeatState(rejection.seat, rejection.reason === 'sold' ? 'sold' : 'held');
        }
        for (const id of result.held) setSeatState(id, 'mine');
        applySelection(result.selection, ticket);
        refreshStats();
    } catch (error) {
        toast(errorText(error), 'error');
        if (error.code === 'started') reload();
    } finally {
        setPending(seatId, false);
    }
}

async function releaseSeat(seatId) {
    setPending(seatId, true);
    const ticket = nextTicket();
    try {
        const result = await post(`/api/showtimes/${showtimeId}/release`, { seats: [seatId] });
        srvClock.sync(result.server_time);
        for (const id of result.released) setSeatState(id, 'free');
        applySelection(result.selection, ticket);
        refreshStats();
    } catch (error) {
        toast(errorText(error), 'error');
    } finally {
        setPending(seatId, false);
    }
}

function onSeatActivate(node) {
    const seatId = Number(node.dataset.seat);
    const entry = app.seats.get(seatId);
    if (!entry || app.pending.has(seatId)) return;
    if (entry.data.state === 'sold') {
        toast(t('Це місце вже викупили'), 'warn');
        return;
    }
    if (entry.data.state === 'held') {
        toast(t('Місце саме тримає інший відвідувач — воно звільниться, якщо він не встигне'), 'warn');
        return;
    }
    if (entry.data.state === 'mine') releaseSeat(seatId);
    else holdSeat(seatId);
}

dom.svg.addEventListener('click', (event) => {
    const node = event.target.closest('.seat');
    if (node) onSeatActivate(node);
});

dom.svg.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    const node = event.target.closest('.seat');
    if (!node) return;
    event.preventDefault();
    onSeatActivate(node);
});

// ------------------------------------------------------------------- потік

function connectStream() {
    if (app.stream) app.stream.close();
    const stream = new EventSource(`/api/showtimes/${showtimeId}/stream`);
    app.stream = stream;

    stream.onopen = () => {
        dom.live.className = 'pill pill--live';
        dom.live.replaceChildren(el('span', { class: 'dot dot--pulse' }), document.createTextNode(t('наживо')));
        if (app.everConnected) reload();   // могли пропустити зміни, поки не було звʼязку
        app.everConnected = true;
    };

    stream.onerror = () => {
        dom.live.className = 'pill pill--warn';
        dom.live.replaceChildren(
            el('span', { class: 'dot' }), document.createTextNode(t('перепідключення…')));
    };

    stream.onmessage = (event) => {
        let message;
        try {
            message = JSON.parse(event.data);
        } catch {
            return;
        }
        if (message.type === 'resync') {
            reload();
            return;
        }
        if (message.type !== 'seats') return;

        let touchedMine = false;
        for (const change of message.changes) {
            const mine = change.by === app.session;
            if (mine) touchedMine = true;
            setSeatState(change.seat, change.state === 'held' && mine ? 'mine' : change.state);
        }
        refreshStats();
        if (touchedMine) refreshSelection();
    };
}

let selectionTimer = null;

function refreshSelection() {
    clearTimeout(selectionTimer);
    selectionTimer = setTimeout(async () => {
        const ticket = nextTicket();
        try {
            const selection = await api(`/api/showtimes/${showtimeId}/selection`);
            srvClock.sync(selection.server_time);
            applySelection(selection, ticket);
        } catch { /* наступна подія полагодить */ }
    }, 120);
}

// ----------------------------------------------------------------- оформлення

dom.payBtn.addEventListener('click', () => {
    const show = app.map.showtime;
    dom.checkoutSummary.textContent =
        `${show.title} · ${clock(parseLocal(show.starts_at))} · ${app.map.cinema.name}, `
        + `${t(app.map.hall.name)} · ${app.selection.seats.map((s) => s.label).join(', ')} · `
        + `${money(app.selection.total)}`;
    dom.checkout.showModal();
});

qs('#closeCheckout').addEventListener('click', () => dom.checkout.close());

dom.checkoutForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = new FormData(dom.checkoutForm);
    dom.confirmBtn.disabled = true;
    dom.confirmBtn.textContent = t('Підтверджую…');
    try {
        const ticket = await post(`/api/showtimes/${showtimeId}/confirm`, {
            customer: {
                name: data.get('name'),
                email: data.get('email'),
                phone: data.get('phone'),
            },
        });
        location.href = `/tickets?code=${encodeURIComponent(ticket.code)}`;
    } catch (error) {
        dom.checkout.close();
        toast(error.message, 'error', 6000);
        if (error.code === 'hold_expired' || error.code === 'seat_taken') reload();
    } finally {
        dom.confirmBtn.disabled = false;
        dom.confirmBtn.textContent = t('Підтвердити бронювання');
    }
});

dom.rivalBtn.addEventListener('click', async () => {
    dom.rivalBtn.disabled = true;
    try {
        const result = await post(`/api/showtimes/${showtimeId}/rival`, { count: 1 });
        toast(t(result.held.length
            ? 'Інший відвідувач щойно зайняв місце на 90 секунд — знайдіть оранжеве крісло'
            : 'Вільних місць не лишилося'), result.held.length ? 'info' : 'warn');
    } catch (error) {
        toast(errorText(error), 'error');
    } finally {
        setTimeout(() => { dom.rivalBtn.disabled = false; }, 1200);
    }
});

// ------------------------------------------------------------------ старт

function renderHead() {
    const { showtime, hall, cinema } = app.map;
    const starts = parseLocal(showtime.starts_at);
    document.title = `${showtime.title} · ${clock(starts)} — Кінемо`;
    dom.title.textContent = showtime.title;
    dom.hallName.textContent = `${cinema.name} · ${t(hall.name)}`;
    dom.back.href = `/movie?id=${showtime.movie_id}`;
    dom.back.textContent = t('← інші сеанси');
    dom.head.replaceChildren(...[
        el('span', { class: 'pill pill--accent', text: `${fullDate(starts)}, ${clock(starts)}` }),
        el('span', { class: 'pill', text: showtime.format }),
        el('span', { class: 'pill', text: minutes(showtime.duration_min) }),
        el('span', { class: 'pill', text: showtime.age_rating }),
        el('span', { class: 'pill', text: t(showtime.language) }),
        hall.food_service ? el('span', { class: 'pill pill--gold', text: t('меню до крісла') }) : null,
    ].filter(Boolean));
}

async function reload() {
    const data = await api(`/api/showtimes/${showtimeId}/seatmap`);
    app.map = data;
    app.session = data.session;
    app.holdTtl = data.hold_ttl;
    srvClock.sync(data.server_time);
    renderHead();
    buildMap();
    drawLegend();
    refreshStats();
    const ticket = nextTicket();
    applySelection(await api(`/api/showtimes/${showtimeId}/selection`), ticket);
}

async function start() {
    await mountChrome({ active: 'afisha' });
    if (!showtimeId) {
        toast(t('Сеанс не вказано'), 'error');
        return;
    }
    try {
        await reload();
        connectStream();
        startTimer();
    } catch (error) {
        toast(errorText(error) || t('Не вдалося відкрити зал'), 'error', 8000);
        dom.hallName.textContent = t('Сеанс не знайдено');
    }
}

document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshSelection();
});

start();
