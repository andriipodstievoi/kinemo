// «Акції та знижки»: постійні пропозиції мережі.

import { api, el, qs, t, errorText, toast } from './common.js';
import { mountChrome } from './layout.js';
import { promoArt } from './promo-art.js';

const host = qs('#promos');

function card(promo, featured = false) {
    return el('article', {
        class: `promo ${featured ? 'promo--featured' : ''}`,
        style: `--p1:${promo.accent}; --p2:${promo.accent_2}`,
        id: promo.slug,
    }, [
        el('div', { class: 'promo__art', html: promoArt(promo.slug) }, [
            promo.badge ? el('span', { class: 'promo__badge', text: t(promo.badge) }) : null,
            el('h2', { class: 'promo__title', text: t(promo.title) }),
            el('div', { class: 'promo__subtitle', text: t(promo.subtitle) }),
        ]),
        el('div', { class: 'promo__body' }, [
            el('p', { style: 'margin:0 0 12px', text: t(promo.body) }),
            promo.terms
                ? el('div', { class: 'promo__terms' }, [
                    el('span', { class: 'tiny muted', text: t('Умови') }),
                    el('div', { class: 'tiny', text: t(promo.terms) }),
                ])
                : null,
            el('a', {
                class: 'btn btn--primary',
                style: 'margin-top:14px',
                href: '/',
                text: t('Обрати сеанс'),
            }),
        ]),
    ]);
}

async function load() {
    try {
        const { promos } = await api('/api/promos');
        if (!promos.length) {
            host.replaceChildren(el('p', { class: 'muted', text: t('Акцій зараз немає.') }));
            return;
        }
        host.replaceChildren(...promos.map((promo, index) => card(promo, index === 0)));
        if (location.hash) {
            const node = document.getElementById(location.hash.slice(1));
            if (node) node.scrollIntoView({ block: 'center', behavior: 'smooth' });
        }
    } catch (error) {
        host.replaceChildren(el('p', { class: 'muted', text: t('Не вдалося завантажити акції.') }));
        toast(errorText(error), 'error');
    }
}

mountChrome({ active: 'promos' }).then(load);
