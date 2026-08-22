// Ілюстрації до акцій.
//
// Намальовані, а не фотографії: жодних зовнішніх файлів, питань із ліцензіями
// й розмитих країв на великих екранах. Малюнок одноколірний — біле по прозорому
// — тому лягає на будь-який градієнт картки, не сперечаючись із її кольором.

const ART = {
    // Понеділок — день кіно: квиток із зіркою.
    monday: `
        <g transform="translate(12 10) rotate(-8 60 44)">
            <path d="M6 14h108a6 6 0 0 1 6 6v14a10 10 0 0 0 0 20v14a6 6 0 0 1-6 6H6a6 6 0 0 1-6-6V54a10 10 0 0 0 0-20V20a6 6 0 0 1 6-6Z"/>
            <path d="M62 14v10M62 32v10M62 50v10M62 68v6" stroke-dasharray="6 6"/>
            <path d="m30 30 4 9 10 1-7 7 2 10-9-5-9 5 2-10-7-7 10-1z" class="fill"/>
            <path d="M86 36h22M86 46h22M86 56h14"/>
        </g>`,

    // Студентський: картка з фото й смужкою.
    student: `
        <g transform="translate(14 12)">
            <rect x="0" y="12" width="120" height="76" rx="9"/>
            <rect x="0" y="12" width="120" height="16" rx="9" class="fill soft"/>
            <circle cx="30" cy="52" r="13"/>
            <path d="M14 78c2-10 8-15 16-15s14 5 16 15"/>
            <path d="M58 44h48M58 56h48M58 68h30"/>
            <path d="M84 0v12" />
            <circle cx="84" cy="4" r="4"/>
        </g>`,

    // Кіно з малюком: візочок.
    baby: `
        <g transform="translate(14 14)">
            <path d="M18 56h74a0 0 0 0 1 0 0c0 20-17 36-37 36S18 76 18 56Z"/>
            <path d="M55 56V12c24 0 43 20 43 44"/>
            <path d="M8 22h12l10 34"/>
            <circle cx="36" cy="100" r="8"/>
            <circle cx="82" cy="100" r="8"/>
            <path d="M92 56h22"/>
        </g>`,

    // День народження: торт зі свічками.
    birthday: `
        <g transform="translate(16 10)">
            <path d="M6 52h104v34a8 8 0 0 1-8 8H14a8 8 0 0 1-8-8Z"/>
            <path d="M6 68c10 0 10 8 20 8s10-8 20-8 10 8 20 8 10-8 20-8 10 8 24 8"/>
            <path d="M32 52V36M58 52V30M84 52V36"/>
            <path d="M32 30c0-5 5-6 5-10 3 4 5 5 5 10a5 5 0 0 1-10 0Z" class="fill"/>
            <path d="M58 24c0-5 5-6 5-10 3 4 5 5 5 10a5 5 0 0 1-10 0Z" class="fill"/>
            <path d="M84 30c0-5 5-6 5-10 3 4 5 5 5 10a5 5 0 0 1-10 0Z" class="fill"/>
        </g>`,

    // Родинний пакет: ряд крісел різного зросту.
    family: `
        <g transform="translate(10 16)">
            <path d="M4 84V54a10 10 0 0 1 10-10h16a10 10 0 0 1 10 10v30"/>
            <path d="M8 44V28a8 8 0 0 1 8-8h12a8 8 0 0 1 8 8v16"/>
            <path d="M48 84V60a9 9 0 0 1 9-9h14a9 9 0 0 1 9 9v24"/>
            <path d="M52 51V38a7 7 0 0 1 7-7h10a7 7 0 0 1 7 7v13"/>
            <path d="M88 84V64a8 8 0 0 1 8-8h12a8 8 0 0 1 8 8v20"/>
            <path d="M92 56V46a6 6 0 0 1 6-6h8a6 6 0 0 1 6 6v10"/>
            <path d="M0 84h124"/>
        </g>`,

    // Retro Tuesday: бобіна плівки.
    retro: `
        <g transform="translate(18 8)">
            <circle cx="52" cy="52" r="46"/>
            <circle cx="52" cy="52" r="9" class="fill"/>
            <circle cx="52" cy="24" r="10"/>
            <circle cx="52" cy="80" r="10"/>
            <circle cx="24" cy="52" r="10"/>
            <circle cx="80" cy="52" r="10"/>
            <path d="M96 84h28a6 6 0 0 1 6 6v6a6 6 0 0 1-6 6H60"/>
        </g>`,

    // Ранкова кава: чашка й пара.
    morning: `
        <g transform="translate(16 12)">
            <path d="M14 44h72v26a26 26 0 0 1-26 26H40a26 26 0 0 1-26-26Z"/>
            <path d="M86 52h10a14 14 0 0 1 0 28h-10"/>
            <path d="M6 100h94"/>
            <path d="M34 30c0-8 8-8 8-16M52 28c0-9 9-9 9-18M70 30c0-8 8-8 8-16"/>
        </g>`,
};

/**
 * Малюнок для акції. Повертає готовий SVG або порожній рядок, якщо для цієї
 * акції картинки немає — картка від цього не ламається.
 */
export function promoArt(slug) {
    const shape = ART[slug];
    if (!shape) return '';
    return `<svg class="promo__figure" viewBox="0 0 140 110" aria-hidden="true"
                 fill="none" stroke="currentColor" stroke-width="3.4"
                 stroke-linecap="round" stroke-linejoin="round">${shape}</svg>`;
}

export const hasArt = (slug) => Boolean(ART[slug]);
