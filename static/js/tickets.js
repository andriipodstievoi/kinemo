// «Мої квитки»: усі квитки цього браузера та замовлення їжі до крісла.
//
// Кількість позиції надсилається абсолютним числом, а не приростом: якщо клік
// загубився в дорозі, наступний усе одно приводить сервер і кнопки до згоди.

import {
    api, post, el, qs, toast, money, minutes, clock, fullDate, parseLocal,
    count, t, errorText,
} from './common.js';
import { mountChrome, poster } from './layout.js';

const host = qs('#tickets');
const statsHost = qs('#ticketStats');
const highlight = (new URLSearchParams(location.search).get('code') || '').toUpperCase();

const state = { tickets: [], menu: [] };
const targetSeat = new Map();   // code -> seat_id, куди нести замовлення

// Ключі розділів приходять із бази англійською — назви показуємо свої.
const SECTIONS = {
    snacks: 'Снеки',
    drinks: 'Напої',
    hot: 'Гаряча кухня',
    bar: 'Бар',
};

/** Декоративні смуги, детерміновані від коду бронювання. */
function barcode(code) {
    let seed = 0;
    for (const char of code) seed = (seed * 31 + char.charCodeAt(0)) >>> 0;
    const bars = [];
    let x = 0;
    for (let i = 0; i < 46; i += 1) {
        seed = (seed * 1103515245 + 12345) >>> 0;
        const width = 1 + ((seed >>> 16) % 3);   // саме >>>: знаковий зсув давав би відʼємну ширину
        if (i % 2 === 0) bars.push(`<rect x="${x}" y="0" width="${width}" height="52" fill="#08080a"/>`);
        x += width + 1;
    }
    return `<svg class="barcode" viewBox="0 0 ${x} 52" width="150" height="46" role="img"
                 aria-label="${t('Код бронювання')} ${code}">${bars.join('')}</svg>`;
}

function fact(label, value) {
    return el('div', { class: 'ticket__fact' }, [
        el('span', { text: label }),
        el('strong', { text: value }),
    ]);
}

// ------------------------------------------------------------- замовлення

function foodSeats(ticket) {
    return ticket.seats.filter((seat) => seat.food);
}

function seatFor(ticket) {
    const seats = foodSeats(ticket);
    if (!seats.length) return null;
    const chosen = targetSeat.get(ticket.code);
    return seats.find((seat) => seat.id === chosen) || seats[0];
}

function qtyOf(ticket, itemId, seatId) {
    const line = ticket.items.find((i) => i.item_id === itemId && i.seat_id === seatId);
    return line ? line.qty : 0;
}

async function setQty(ticket, itemId, seatId, qty) {
    try {
        const fresh = await post(`/api/bookings/${ticket.code}/items`, {
            items: [{ item_id: itemId, seat_id: seatId, qty: Math.max(0, Math.min(10, qty)) }],
        });
        replaceTicket(fresh);
    } catch (error) {
        toast(errorText(error), 'error');
        if (error.code === 'order_closed') reload();
    }
}

function orderLines(ticket) {
    if (!ticket.items.length) return null;
    return el('div', { class: 'order-lines' }, ticket.items.map((line) =>
        el('div', { class: 'order-line' }, [
            el('span', { class: 'order-line__name', text: `${t(line.name)} × ${line.qty}` }),
            el('span', { class: 'pill', text: t('до {seat}', { seat: line.seat }) }),
            el('span', { class: 'mono', text: money(line.price * line.qty) }),
            el('button', {
                class: 'chosen__drop', type: 'button', text: '✕',
                title: t('Прибрати з замовлення'),
                onclick: () => setQty(ticket, line.item_id, line.seat_id, 0),
            }),
        ])));
}

function menuBlock(ticket) {
    const seat = seatFor(ticket);
    const sections = new Map();
    for (const item of state.menu) {
        if (!sections.has(item.section)) sections.set(item.section, []);
        sections.get(item.section).push(item);
    }

    return el('div', { class: 'menu-grid' }, [...sections.entries()].map(([section, items]) =>
        el('div', { class: 'menu-section' }, [
            el('h4', { text: t(SECTIONS[section] || section) }),
            ...items.map((item) => {
                const allowed = !item.vip_only || seat.vip || ticket.showtime.hall_food_service;
                const qty = qtyOf(ticket, item.id, seat.id);
                return el('div', { class: `menu-item ${allowed ? '' : 'menu-item--off'}` }, [
                    el('div', { class: 'menu-item__body' }, [
                        el('div', { class: 'menu-item__name' }, [
                            t(item.name),
                            item.vip_only
                                ? el('span', { class: 'pill pill--gold', text: 'VIP', style: 'margin-left:6px' })
                                : null,
                        ]),
                        item.note ? el('div', { class: 'menu-item__note', text: t(item.note) }) : null,
                    ]),
                    el('span', { class: 'menu-item__price mono', text: money(item.price) }),
                    el('div', { class: 'stepper' }, [
                        el('button', {
                            type: 'button', text: '−', disabled: !qty,
                            'aria-label': t('Прибрати {name}', { name: item.name }),
                            onclick: () => setQty(ticket, item.id, seat.id, qty - 1),
                        }),
                        el('span', { class: 'mono', text: String(qty) }),
                        el('button', {
                            type: 'button', text: '+', disabled: !allowed || qty >= 10,
                            'aria-label': t('Додати {name}', { name: item.name }),
                            onclick: () => setQty(ticket, item.id, seat.id, qty + 1),
                        }),
                    ]),
                ]);
            }),
        ])));
}

function orderSection(ticket) {
    const seats = foodSeats(ticket);

    if (!seats.length) {
        return el('div', { class: 'ticket__order' }, [
            el('div', { class: 'order-note order-note--off' }, [
                t('Обслуговування до крісла працює для категорій Комфорт, Love і VIP. '
                  + 'На цьому квитку таких місць немає — снеки можна взяти в барі кінотеатру.'),
            ]),
        ]);
    }

    if (!ticket.food_open) {
        return el('div', { class: 'ticket__order' }, [
            el('div', { class: 'order-note order-note--off' }, [
                t(ticket.upcoming
                    ? 'Кухня вже не приймає замовлення на цей сеанс.'
                    : 'Сеанс завершився — замовлення закрите.'),
            ]),
            orderLines(ticket),
        ]);
    }

    const seat = seatFor(ticket);
    const until = clock(parseLocal(ticket.order_until));

    return el('div', { class: 'ticket__order' }, [
        el('div', { class: 'order-note' }, [
            ticket.showtime.hall_food_service
                ? t('{hall}: офіціант приносить замовлення просто до крісла протягом сеансу. '
                    + 'Кухня приймає замовлення до {until}.',
                    { hall: t(ticket.showtime.hall_name), until })
                : t('Ваші місця з обслуговуванням: {seats}. Замовлення приймаємо до {until}.',
                    { seats: seats.map((s) => s.label).join(', '), until }),
        ]),
        el('div', { class: 'order-bar' }, [
            el('label', { for: `seat-${ticket.code}`, text: t('Нести до місця') }),
            seats.length > 1
                ? el('select', {
                    id: `seat-${ticket.code}`,
                    class: 'select-inline',
                    onchange: (event) => {
                        targetSeat.set(ticket.code, Number(event.target.value));
                        replaceTicket(ticket);
                    },
                }, seats.map((s) => el('option', {
                    value: String(s.id),
                    text: `${s.label} · ${t(s.category_title)}`,
                    selected: s.id === seat.id,
                })))
                : el('span', { class: 'pill pill--gold', text: `${seat.label} · ${t(seat.category_title)}` }),
            el('span', { class: 'tiny muted', style: 'margin-left:auto' },
                [t('Позиції з позначкою VIP подають лише на VIP і Love')]),
        ]),
        orderLines(ticket),
        menuBlock(ticket),
    ]);
}

// ------------------------------------------------------------------ квиток

function ticketCard(ticket) {
    const show = ticket.showtime;
    const starts = parseLocal(show.starts_at);
    const classes = ['ticket'];
    if (!ticket.upcoming) classes.push('ticket--past');
    if (ticket.code === highlight) classes.push('ticket--new');

    const node = el('article', { class: classes.join(' '), 'data-code': ticket.code }, [
        el('div', { class: 'ticket__top' }, [
            el('a', { href: `/movie?id=${show.movie_id}` }, [
                // Постер малюється тим самим компонентом, що й на афіші, тож
                // йому потрібні всі поля фільму — і поготів poster_url.
                poster({
                    title: show.title,
                    original_title: show.original_title,
                    genre: show.genre,
                    year: show.year,
                    age_rating: show.age_rating,
                    poster_url: show.poster_url,
                    accent: show.accent,
                    accent_2: show.accent_2,
                    badge: ticket.upcoming ? '' : t('минулий'),
                }, 'poster--sm'),
            ]),
            el('div', { style: 'min-width:0' }, [
                el('div', { class: 'ticket__title' }, [
                    el('h2', { text: show.title }),
                    el('span', { class: 'pill', text: show.age_rating }),
                    ticket.upcoming
                        ? el('span', { class: 'pill pill--live', text: t('дійсний') })
                        : el('span', { class: 'pill', text: t('сеанс минув') }),
                ]),
                el('div', { class: 'ticket__meta' }, [
                    el('span', { class: 'pill pill--accent', text: show.format }),
                    el('span', { class: 'pill', text: minutes(show.duration_min) }),
                    el('span', { class: 'pill', text: t(show.language) }),
                ]),
                el('div', { class: 'ticket__facts' }, [
                    fact(t('Коли'), `${fullDate(starts)}, ${clock(starts)}`),
                    fact(t('Де'), `${show.cinema_name} · ${t(show.hall_name)}`),
                    el('div', { class: 'ticket__fact' }, [
                        el('span', { text: t('Місця') }),
                        el('div', { class: 'ticket__seats' }, ticket.seats.map((seat) =>
                            el('span', {
                                class: `ticket__seat ${seat.vip ? 'ticket__seat--vip' : ''}`,
                                title: t(seat.category_title),
                                text: seat.label,
                            }))),
                    ]),
                    fact(t('На кого'), ticket.customer.name),
                ]),
                el('div', { class: 'totals' }, [
                    el('div', { class: 'totals__row' }, [
                        el('span', { text: t('Місця ({n})', { n: ticket.seats.length }) }),
                        el('span', { class: 'mono', text: money(ticket.seats_total) }),
                    ]),
                    ticket.food_total ? el('div', { class: 'totals__row' }, [
                        el('span', { text: t('Меню до крісла') }),
                        el('span', { class: 'mono', text: money(ticket.food_total) }),
                    ]) : null,
                    el('div', { class: 'totals__row totals__row--grand' }, [
                        el('span', { text: t('Разом') }),
                        el('span', { class: 'mono', text: money(ticket.total) }),
                    ]),
                ]),
            ]),
            el('div', { class: 'ticket__stub' }, [
                el('div', { html: barcode(ticket.code) }),
                el('div', { class: 'ticket__code mono', text: ticket.code }),
                el('div', { class: 'tiny muted', text: show.address }),
            ]),
        ]),
        orderSection(ticket),
    ]);
    return node;
}

function replaceTicket(fresh) {
    const index = state.tickets.findIndex((t) => t.code === fresh.code);
    if (index < 0) return;
    state.tickets[index] = fresh;
    const old = host.querySelector(`[data-code="${fresh.code}"]`);
    if (old) old.replaceWith(ticketCard(fresh)); else render();
    renderStats();   // сума замовлення змінилася — шапка має це показати
}

function renderStats() {
    if (!state.tickets.length) {
        statsHost.replaceChildren();
        return;
    }
    const active = state.tickets.filter((t) => t.upcoming).length;
    const spend = state.tickets.reduce((sum, t) => sum + t.total, 0);
    statsHost.replaceChildren(
        el('span', { class: 'pill pill--live', text: count('active', active) }),
        el('span', { class: 'pill', text: count('tickets', state.tickets.length) }),
        el('span', { class: 'pill pill--gold mono', text: t('на {sum}', { sum: money(spend) }) }),
    );
}

function render() {
    if (!state.tickets.length) {
        host.replaceChildren(el('div', { class: 'card', style: 'text-align:center;padding:34px' }, [
            el('h2', { text: t('Квитків поки немає') }),
            el('p', { class: 'muted', style: 'margin:8px auto 16px;max-width:52ch' }, [
                t('Куплені квитки зберігаються за цим браузером. Оберіть сеанс в афіші, '
                  + 'візьміть місце категорії Комфорт, Love або VIP — і зможете замовити '
                  + 'їжу просто до крісла.'),
            ]),
            el('a', { class: 'btn btn--primary', href: '/', text: t('До афіші') }),
        ]));
        statsHost.replaceChildren();
        return;
    }

    renderStats();
    host.replaceChildren(...state.tickets.map(ticketCard));

    if (highlight) {
        const node = host.querySelector(`[data-code="${highlight}"]`);
        if (node) node.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }
}

async function reload() {
    try {
        const data = await api('/api/tickets');
        state.tickets = data.tickets;
        state.menu = data.menu;
        render();
    } catch (error) {
        host.replaceChildren(el('p', { class: 'muted', text: t('Не вдалося завантажити квитки.') }));
        toast(errorText(error), 'error');
    }
}

mountChrome({ active: 'tickets' }).then(reload);
