// Монітор: живий зріз по найближчих сеансах — продано, тримають, вільно.

import { api, post, el, qs, clock, dayLabel, parseLocal, money, count, t, errorText, toast } from './common.js';
import { mountChrome, selectedCinema } from './layout.js';

const grid = qs('#grid');
const state = { cinema: 0, watchers: new Map(), titles: new Map() };

function gauge(show) {
    const total = show.seats_total || 1;
    const pct = (n) => `${(n / total) * 100}%`;
    return el('div', { class: 'gauge' }, [
        el('i', { class: 'sold', style: `width:${pct(show.seats_sold)}` }),
        el('i', { class: 'held', style: `width:${pct(show.seats_held)}` }),
        el('i', {
            class: 'free',
            style: `width:${pct(total - show.seats_sold - show.seats_held)}`,
        }),
    ]);
}

function card(show) {
    const starts = parseLocal(show.starts_at);
    const free = show.seats_total - show.seats_sold - show.seats_held;
    const eyes = state.watchers.get(show.id) || 0;

    return el('a', { class: 'card', href: `/hall?showtime=${show.id}` }, [
        el('div', { class: 'card__head' }, [
            el('h3', { text: state.titles.get(show.movie_id) || '—' }),
            el('span', { class: 'pill pill--accent', text: show.format }),
        ]),
        el('div', { class: 'tiny muted', style: 'margin-top:-6px' }, [
            `${show.cinema_name} · ${t(show.hall_name)} · ${dayLabel(starts)}, ${clock(starts)}`
            + ` · ` + t('від {price}', { price: money(Math.round(show.base_price * 0.75 / 50) * 50) }),
        ]),
        gauge(show),
        el('div', { class: 'legend', style: 'border:0;padding:0;margin:0' }, [
            el('span', {}, [el('i', { style: 'background:var(--seat-sold)' }), t('продано {n}', { n: show.seats_sold })]),
            el('span', {}, [el('i', { style: 'background:var(--seat-held)' }), t('тримають {n}', { n: show.seats_held })]),
            el('span', {}, [el('i', { style: 'background:var(--seat-standard)' }), t('вільно {n}', { n: free })]),
            eyes ? el('span', {}, [el('i', { style: 'background:var(--accent)' }), t('дивляться {n}', { n: eyes })]) : null,
        ]),
    ]);
}

async function load() {
    try {
        const suffix = state.cinema ? `?cinema=${state.cinema}` : '';
        const data = await api(`/api/afisha${suffix}`);
        // /api/afisha віддає фільми окремо від сеансів — зшиваємо їх за id.
        state.titles = new Map(data.movies.map((m) => [m.id, m.title]));
        const soon = data.showtimes.slice(0, 12);

        // Кількість глядачів схеми знає лише окремий запит — беремо для видимих.
        const stats = await Promise.all(soon.map((s) =>
            api(`/api/showtimes/${s.id}/stats`).catch(() => null)));
        state.watchers = new Map(soon.map((s, i) => [s.id, stats[i] ? stats[i].watchers : 0]));

        grid.replaceChildren(...(soon.length
            ? soon.map(card)
            : [el('p', { class: 'muted', text: t('Сеансів немає.') })]));
    } catch {
        grid.replaceChildren(el('p', { class: 'muted', text: t('Сервер не відповідає.') }));
    }
}

const botButton = qs('#botRun');
const botCount = qs('#botCount');
const note = qs('#botNote');

botButton.addEventListener('click', async () => {
    // Не count: так зветься імпортована функція множини — і локальна змінна
    // з тим самим іменем її перекривала.
    const bots = Math.max(1, Math.round(Number(botCount.value) || 5));
    botCount.value = bots;
    botButton.disabled = true;
    const label = botButton.textContent;
    botButton.textContent = t('Купують…');
    // Сотня ботів — це сотня транзакцій; хай видно, що процес іде.
    note.textContent = bots > 40 ? t('Це може зайняти кілька секунд…') : '';
    try {
        const result = await post('/api/demo/bots', {
            count: bots,
            cinema: state.cinema || undefined,
        });
        // Без «на {n} сеансах»: відмінок довелося б підбирати чотирма мовами.
        toast(t('Викупили: {bought} · тримають: {held} · місць: {seats} · сеансів: {shows}', {
            bought: result.bought,
            held: result.held,
            seats: result.seats,
            shows: result.showtimes,
        }), 'ok', 6000);
        // Ботів могло бути більше, ніж вільних місць — про це варто сказати.
        note.textContent = result.sold_out
            ? t('Вільних місць більше немає: спрацювало {ran} з {asked}.',
                { ran: result.ran, asked: result.requested })
            : '';
        await load();
    } catch (error) {
        toast(errorText(error), 'error');
    } finally {
        botButton.disabled = false;
        botButton.textContent = label;
    }
});

async function start() {
    state.cinema = selectedCinema();
    await mountChrome({
        active: 'monitor',
        onCinemaChange: (id) => { state.cinema = id; load(); },
    });
    await load();
    setInterval(load, 4000);
}

start();
