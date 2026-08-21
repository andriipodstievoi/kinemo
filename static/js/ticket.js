// Сторінка квитка: те, що людина показує на вході.

import { api, el, qs, money, minutes, clock, fullDate, parseLocal, toast } from './common.js';

const code = (new URLSearchParams(location.search).get('code') || '').toUpperCase();
const host = qs('#ticket');

/** Декоративні смуги, детерміновані від коду бронювання. */
function stripes(value) {
    let seed = 0;
    for (const char of value) seed = (seed * 31 + char.charCodeAt(0)) >>> 0;
    const bars = [];
    let x = 0;
    for (let i = 0; i < 44; i += 1) {
        seed = (seed * 1103515245 + 12345) >>> 0;
        const width = 1 + (seed >> 16) % 3;
        if (i % 2 === 0) bars.push(`<rect x="${x}" y="0" width="${width}" height="64" fill="#0a0d14"/>`);
        x += width + 1;
    }
    return `<svg class="qr" viewBox="0 0 ${x} 64" width="${Math.min(x * 2, 190)}" height="64"
                 role="img" aria-label="Код бронювання ${value}">${bars.join('')}</svg>`;
}

function cell(label, value) {
    return el('div', { class: 'ticket__cell' }, [
        el('span', { text: label }),
        el('strong', { text: value }),
    ]);
}

function render(ticket) {
    const show = ticket.showtime;
    const starts = parseLocal(show.starts_at);
    document.title = `Квиток ${ticket.code} — Кінемо`;

    const items = ticket.items.length
        ? el('div', { style: 'margin-top:18px' }, [
            el('span', {
                class: 'tiny muted',
                text: 'ЗАМОВЛЕННЯ ДО КРІСЛА',
                style: 'letter-spacing:.08em',
            }),
            el('div', { class: 'chosen', style: 'margin-top:8px' }, ticket.items.map((item) =>
                el('div', { class: 'chosen__row' }, [
                    el('span', { class: 'chosen__cat', style: 'margin-right:auto;color:var(--text)' },
                        [`${item.name} × ${item.qty}`]),
                    item.seat ? el('span', { class: 'pill', text: `до ${item.seat}` }) : null,
                    el('span', { class: 'chosen__price mono', text: money(item.price * item.qty) }),
                ]))),
        ])
        : null;

    host.replaceChildren(el('article', { class: 'ticket' }, [
        el('div', {
            class: 'ticket__top',
            style: `border-top:4px solid ${show.accent}`,
        }, [
            el('div', { class: 'movie__title' }, [
                el('h1', { text: show.title }),
                el('span', { class: 'pill', text: show.age_rating }),
                el('span', { class: 'pill pill--live', style: 'margin-left:auto', text: 'оплачено' }),
            ]),
            el('div', { class: 'movie__meta' }, [
                el('span', { class: 'pill', text: show.genre }),
                el('span', { class: 'pill', text: minutes(show.duration_min) }),
                el('span', { class: 'pill pill--accent', text: show.format }),
            ]),
            el('div', { class: 'ticket__grid' }, [
                cell('Коли', `${fullDate(starts)}, ${clock(starts)}`),
                cell('Зал', show.hall_name),
                el('div', { class: 'ticket__cell' }, [
                    el('span', { text: 'Місця' }),
                    el('div', { class: 'ticket__seats' }, ticket.seats.map((seat) =>
                        el('span', {
                            class: 'ticket__seat',
                            title: seat.category_title,
                            text: seat.label,
                        }))),
                ]),
                cell('На кого', ticket.customer.name),
            ]),
            items,
            el('div', { class: 'totals' }, [
                el('div', { class: 'totals__row' }, [
                    el('span', { text: `Місця (${ticket.seats.length})` }),
                    el('span', { class: 'mono', text: money(ticket.seats_total) }),
                ]),
                ticket.food_total ? el('div', { class: 'totals__row' }, [
                    el('span', { text: 'Меню до крісла' }),
                    el('span', { class: 'mono', text: money(ticket.food_total) }),
                ]) : null,
                el('div', { class: 'totals__row totals__row--grand' }, [
                    el('span', { text: 'Сплачено' }),
                    el('span', { class: 'mono', text: money(ticket.total) }),
                ]),
            ]),
        ]),
        el('div', { class: 'ticket__stub' }, [
            el('div', { html: stripes(ticket.code) }),
            el('div', {}, [
                el('div', { class: 'tiny muted', text: 'КОД БРОНЮВАННЯ' }),
                el('div', { class: 'ticket__code mono', text: ticket.code }),
                el('div', { class: 'tiny muted', text: `Надіслано на ${ticket.customer.email}` }),
            ]),
        ]),
    ]));

    host.appendChild(el('p', { style: 'text-align:center;margin-top:22px' }, [
        el('a', { class: 'btn btn--ghost', href: '/', text: 'Обрати ще один сеанс' }),
    ]));
}

async function load() {
    if (!code) {
        host.replaceChildren(el('p', { class: 'muted', style: 'text-align:center;margin-top:48px' },
            ['Код бронювання не вказано.']));
        return;
    }
    try {
        render(await api(`/api/bookings/${encodeURIComponent(code)}`));
    } catch (error) {
        host.replaceChildren(el('p', { class: 'muted', style: 'text-align:center;margin-top:48px' },
            [error.message]));
        toast(error.message, 'error');
    }
}

load();
