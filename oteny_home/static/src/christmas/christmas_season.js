const DAY = 24 * 60 * 60 * 1000;

// Midnight of a calendar day, from all seven parts: the comparisons below need
// exact midnights, and a mocked Date (the HOOT tests) fills missing parts from
// its clock.
const midnight = (year, month, date) => new Date(year, month, date, 0, 0, 0, 0);

/** The first Sunday of Advent: the fourth Sunday before 25 December. */
export function firstSundayOfAdvent(year) {
    const christmas = midnight(year, 11, 25);
    return midnight(year, 11, 25 - (christmas.getDay() || 7) - 21);
}

/**
 * What the Christmas scene shows on a date, by the browser's local calendar, or
 * null outside the season. The season runs from the first Sunday of Advent to
 * Epiphany (6 January).
 *
 * - candles: for Hope, Peace, Joy and Love, the days the candle has burned; a
 *   candle is lit on its Sunday of Advent and is not lit while the number is
 *   negative. christCandle: the same for the Christ candle, lit on Christmas Eve.
 * - advent: how far Advent has come, from 0 on its first Sunday to 1 on
 *   Christmas Eve; the star climbs with it.
 * - door: the day of the Advent calendar (1 to 24 December), else null.
 *   journey: how far Mary and Joseph have come on their road, door / 24.
 * - eve, christmas, epiphany: from Christmas Eve, from Christmas Day, on Epiphany.
 * - magi: how far the Magi have come on their road from Christmas Day, else null.
 */
export function christmasSeason(date) {
    const day = midnight(date.getFullYear(), date.getMonth(), date.getDate());
    const year = day.getMonth() === 0 ? day.getFullYear() - 1 : day.getFullYear();
    const adventDate = firstSundayOfAdvent(year);
    const eveDate = midnight(year, 11, 24);
    const christmasDate = midnight(year, 11, 25);
    const epiphanyDate = midnight(year + 1, 0, 6);
    if (day < adventDate || day > epiphanyDate) {
        return null;
    }
    // Rounded, because a change to or from summer time makes a day 23 or 25 hours long.
    const daysSince = (from) => Math.round((day - from) / DAY);
    const days = daysSince(adventDate);
    const eve = day >= eveDate;
    const christmas = day >= christmasDate;
    const epiphany = day.getTime() === epiphanyDate.getTime();
    const door = day.getMonth() === 11 && day.getDate() <= 24 ? day.getDate() : null;
    return {
        days,
        candles: [0, 1, 2, 3].map((sunday) => days - 7 * sunday),
        christCandle: eve ? daysSince(eveDate) : -1,
        advent: eve ? 1 : days / Math.round((eveDate - adventDate) / DAY),
        door,
        journey: eve ? 1 : door ? door / 24 : 0,
        eve,
        christmas,
        epiphany,
        magi: christmas ? (epiphany ? 1 : (daysSince(christmasDate) + 1) / 13) : null,
    };
}
