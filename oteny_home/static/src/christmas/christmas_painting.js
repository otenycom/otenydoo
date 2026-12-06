/**
 * The painting of the Christmas scene on the home screen: a Renaissance crib in
 * full colour, drawn as SVG markup for a date of the season (christmasSeason).
 *
 * paintScene() returns five layers that share one viewBox: the still layers 1,
 * 3 and 5 carry a grain filter and are painted once; only the layers 2 (the
 * star) and 4 (the figures, the stable and the window lights) move, so the
 * filter never runs again while the figures move. paintCandles() returns the
 * Advent candles in their gilded candlesticks.
 *
 * Every figure is drawn facing right with the light on its front; a mirror
 * turns it round. Every id gets the prefix "oxs_" (scoped), so the painting
 * never clashes with an id of the web client.
 */

// ---- Painting helpers ----
const f1 = (n) => (+n).toFixed(1);
const at = (x, y, s = 1, flip = false) => `translate(${f1(x)} ${f1(y)}) scale(${flip ? -s : s} ${s})`;
const lin = (id, stops, attrs = 'x1="0" y1="0" x2="1" y2="0"') => `<linearGradient id="${id}" ${attrs}>${stops.map(([o, c, a]) => `<stop offset="${o}" ${c.startsWith('var') ? `style="stop-color:${c}${a !== undefined ? `;stop-opacity:${a}` : ''}"` : `stop-color="${c}"${a !== undefined ? ` stop-opacity="${a}"` : ''}`}/>`).join('')}</linearGradient>`;
const rad = (id, stops, attrs = '') => `<radialGradient id="${id}" ${attrs}>${stops.map(([o, c, a]) => `<stop offset="${o}" stop-color="${c}"${a !== undefined ? ` stop-opacity="${a}"` : ''}/>`).join('')}</radialGradient>`;
const V = 'x1="0" y1="0" x2="0" y2="1"';
const cyl = (id, a, b, c, d) => lin(id, [[0, a], [.3, b], [.46, c], [.7, b], [1, d]]);
let seed = 7;
const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;

const GRADS = [
    lin('gGold', [[0, '#7a5418'], [.28, '#e3bf63'], [.45, '#fff0b3'], [.62, '#c99a3a'], [1, '#83591b']], 'x1="0" y1="0" x2="1" y2="1"'),
    cyl('gGoldC', '#5e4012', '#d3a848', '#fff1bc', '#6e4c16'),
    rad('gHalo', [[0, '#fff6cf'], [.5, '#f3d27a'], [.85, '#d4a443'], [1, '#b3832a']], 'cx=".42" cy=".38" r=".62"'),
    rad('gGlow', [[0, '#fff4cc', .95], [.3, '#ffdc85', .5], [1, '#ffcf66', 0]]),
    rad('gGlowW', [[0, '#ffffff', 1], [.25, '#fff2c6', .65], [1, '#ffe2a0', 0]]),
    lin('gSkin', [[0, '#b9805c'], [.65, '#eec4a0'], [1, '#f8dcc2']]),
    lin('gSkinD', [[0, '#3e2214'], [.6, '#6e4128'], [1, '#93603c']]),
    lin('gBlue', [[0, '#0e2152'], [.6, '#22479a'], [1, '#3d69c4']]),
    lin('gRed', [[0, '#5e1015'], [.6, '#a8262a'], [1, '#d04a3c']]),
    lin('gCloth', [[0, '#fffdf7'], [1, '#e2d5bb']], V),
    lin('gOchre', [[0, '#55300f'], [.6, '#9c6028'], [1, '#d09449']]),
    lin('gGreen', [[0, '#1f351c'], [.6, '#466b35'], [1, '#6f9550']]),
    lin('gGrey', [[0, '#6b6159'], [.6, '#a69c92'], [1, '#d6cfc6']]),
    lin('gWhiteB', [[0, '#a9a49d'], [.6, '#e6e2dc'], [1, '#ffffff']]),
    lin('gHairB', [[0, '#26170d'], [1, '#5e3d24']]),
    lin('gHairK', [[0, '#0d0a08'], [1, '#2e2520']]),
    lin('gHairG', [[0, '#94661f'], [.6, '#d6a84e'], [1, '#f1d48a']]),
    lin('gMadder', [[0, '#561811'], [.6, '#963825'], [1, '#c45b3a']]),
    lin('gMadderD', [[0, '#3c120c'], [.6, '#6e2a1c'], [1, '#93412b']]),
    lin('gOlive', [[0, '#30361a'], [.6, '#5c672f'], [1, '#808c48']]),
    lin('gLeg', [[0, '#3a2c20'], [1, '#6e5a42']]),
    lin('gFleece', [[0, '#ffffff'], [1, '#cfc6b8']], V),
    lin('gWood', [[0, '#3e2918'], [.6, '#6e4a2c'], [1, '#96693f']]),
    lin('gStone', [[0, '#6a5644'], [.55, '#a48a6a'], [1, '#cbb38e']]),
    lin('gThatch', [[0, '#d6b066'], [.5, '#a07c3a'], [1, '#5e4520']], V),
    lin('gWing', [[0, '#fffaf0'], [.4, '#f3dc9a'], [.72, '#e2a173'], [1, '#b9474b']], 'x1="1" y1="1" x2="0" y2="0"'),
    lin('gRobe', [[0, '#d6c8ad'], [.6, '#f6efe1'], [1, '#fffdf7']]),
    lin('gCrimson', [[0, '#470a11'], [.6, '#9b1b28'], [1, '#cf3a43']]),
    lin('gEmerald', [[0, '#09301f'], [.6, '#1c6a4e'], [1, '#3aa07a']]),
    lin('gPurple', [[0, '#2a1240'], [.6, '#5c2e85'], [1, '#8d5bb8']]),
    lin('gCamel', [[0, '#6a4a28'], [.6, '#a57a47'], [1, '#d2a96f']]),
    lin('gDonkey', [[0, '#45413c'], [.6, '#7f7a72'], [1, '#aaa49a']]),
    lin('gOx', [[0, '#3a1f10'], [.6, '#6e3f22'], [1, '#9d653a']]),
    lin('gHorn', [[0, '#9d8866'], [1, '#f0e6cf']]),
    lin('gFir', [[0, '#0a2219'], [.6, '#18402e'], [1, '#2d6246']]),
    lin('gCyp', [[0, '#09201a'], [.6, '#1a4230'], [1, '#2b5c42']]),
    lin('gOliveT', [[0, '#3a4636'], [1, '#76866a']], V),
    lin('gStarRay', [[0, '#fffef8'], [.5, '#ffe28a'], [1, '#e6af3a']], V),
    lin('gRay', [[0, '#fff3c4', .85], [1, '#ffe2a0', 0]], V),
    lin('gSnow', [[0, 'var(--OtenyChristmas-snowTop)'], [1, 'var(--OtenyChristmas-snowLow)']], V),
    lin('gSnowF', [[0, 'var(--OtenyChristmas-snowFTop)'], [1, 'var(--OtenyChristmas-snowFLow)']], V),
    lin('gFar', [[0, 'var(--OtenyChristmas-farTop)'], [1, 'var(--OtenyChristmas-farLow)']], V),
    lin('gFar2', [[0, 'var(--OtenyChristmas-far2Top)'], [1, 'var(--OtenyChristmas-far2Low)']], V),
    lin('gHaze', [[0, 'var(--OtenyChristmas-haze)', 0], [.5, 'var(--OtenyChristmas-haze)', 'var(--OtenyChristmas-hazeA)'], [1, 'var(--OtenyChristmas-haze)', 0]], V),
    // The glow at the horizon starts invisible at the top of the band, so the painting's sky is the home screen's own background.
    lin('gHorizon', [[0, 'var(--OtenyChristmas-horizon)', 0], [.25, 'var(--OtenyChristmas-horizon)', 0], [.88, 'var(--OtenyChristmas-horizon)', 'var(--OtenyChristmas-horizonA)'], [1, 'var(--OtenyChristmas-horizon)', 'var(--OtenyChristmas-horizonA)']], V),
    lin('gWinSky', [[0, 'var(--OtenyChristmas-winSkyTop)'], [1, 'var(--OtenyChristmas-winSkyLow)']], V),
    `<radialGradient id="gInDark" cx=".22" cy=".25" r=".9"><stop offset="0" style="stop-color:var(--OtenyChristmas-inTop)"/><stop offset="1" style="stop-color:var(--OtenyChristmas-inLow)"/></radialGradient>`,
    rad('gInLit', [[0, '#fff7dc'], [.3, '#f3d38f'], [.7, '#b98c56'], [1, '#6a4e33']], 'cx=".57" cy=".72" r=".75"'),
].join('');

// ---- Figures. Each faces right with the light on its front; a mirror turns it round. ----
const halo = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r}" fill="url(#gHalo)"/><circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="#fff3c0" stroke-width=".6" opacity=".8"/>`;
const FACE = 'M-1-11C3-12.5 7-10.5 7.6-6.5L8.4-5L7.6-4.4C7.6-2 6.6 0 5 .6H1C-1.5-.5-2.5-4-2.4-7C-2.3-9-1.8-10.3-1-11Z';
const HAIR = 'M-3-9C-1-13.5 5-14 7.4-10C5-11.5 2-11.5 0-10C-1-7-1.2-4-.5-1.5L-3.5-.5C-4.5-3.5-4.5-7-3-9Z';
const BEARD_L = 'M1.5-1.5C3.5-.6 6-1 7.4-2.6C7.8 2 6 7 2.5 8C.5 7.5-.6 4-.5 0Z';
const BEARD_S = 'M1.5-1.5C3.5-.6 6-1 7.4-2.6C7.6 0 6.4 2.6 3.6 3.2C1.6 3 .2 1.2 0-.8Z';
const CROWN = '<path fill="url(#gGold)" d="M-3.4-10.4L-3.8-17.6L-1.3-13.6L1-19.2L3.3-13.6L5.8-17.6L6-10.4Z"/><rect x="-3.8" y="-11.8" width="10" height="2.4" rx=".6" fill="url(#gGold)"/><circle cx="1.1" cy="-10.6" r=".9" fill="#b3262b"/><circle cx="-1.8" cy="-10.6" r=".6" fill="#2b5fb3"/><circle cx="4" cy="-10.6" r=".6" fill="#2b5fb3"/>';
const head = (skin, hair, beard, crown) => `<path fill="url(#${skin})" d="${FACE}"/>${hair ? `<path fill="url(#${hair})" d="${HAIR}"/>` : ''}${beard ? `<path fill="url(#${beard[0]})" d="${beard[1]}"/>` : ''}${crown ? CROWN : ''}`;
const GIFTS = [
    '<rect x="-3.5" y="-3" width="7" height="5" rx=".6" fill="url(#gGold)"/><rect x="-3.9" y="-4.4" width="7.8" height="1.8" rx=".7" fill="url(#gGold)"/><circle cx="0" cy="-.4" r=".9" fill="#b3262b"/>',
    '<path d="M-3-1C-3 2.4 3 2.4 3-1Z" fill="url(#gGold)"/><path d="M-2.6-1.2C-2.6-4.4 2.6-4.4 2.6-1.2Z" fill="url(#gGold)"/><path d="M1-5C3-7 0-9 2-11.5" stroke="#efe9de" stroke-width=".8" fill="none" opacity=".75"/>',
    '<path d="M-2 3C-4.2 1-4.2-3-1.5-4V-5.2H1.5V-4C4.2-3 4.2 1 2 3Z" fill="url(#gGold)"/><rect x="-2.3" y="-6.8" width="4.6" height="1.8" rx=".6" fill="url(#gGold)"/>',
];
const KINGS = [
    { robe: 'gCrimson', skin: 'gSkin', hair: 'gWhiteB', beard: ['gWhiteB', BEARD_L] },
    { robe: 'gEmerald', skin: 'gSkinD', hair: 'gHairK', beard: null },
    { robe: 'gPurple', skin: 'gSkin', hair: 'gHairB', beard: ['gHairB', BEARD_S] },
];
const ERMINE = (d, spots) => `<path fill="#f7f2e8" d="${d}"/>${spots.map(([x, y]) => `<ellipse cx="${x}" cy="${y}" rx=".45" ry=".8" fill="#1a1a1a"/>`).join('')}`;

const FIG = `
<g id="maryK">
    <ellipse cx="-4" cy="0" rx="24" ry="2.6" class="o_xs_shadow"/>
    ${halo(2, -54, 12.5)}
    <path fill="url(#gBlue)" d="M10-56C8-60 4-61.5 0-60C-4-58-6-53-7-47C-9-38-13-27-17-18C-20-11-24-5-28 0H11C13.5-5 14.5-12 14.5-18C14.5-24 16-28 16-31L10-40C9-43 8-45 8-46C10-48 11-52 10-56Z"/>
    <path fill="#081a42" opacity=".45" d="M-4-50C-8-36-12-24-20-6H-15C-10-22-6-34-2.5-46Z"/>
    <path fill="#081a42" opacity=".3" d="M3-30C1-20-1-10-5 0H-1C2-10 4-20 5-28Z"/>
    <path fill="#6a90de" opacity=".55" d="M10.5-22C11.5-13 10.5-6 8.5 0H10.8C13-6 14-13 13.2-20Z"/>
    <path fill="url(#gRed)" d="M8-45C11-44 13-41 14-37L17-32C16-30 14-29 12-30L9-35C8-38 7-42 8-45Z"/>
    <path fill="url(#gBlue)" d="M2-46C6-44 9-40 11-34C9-33 6-34 4-36C1-39 0-43 2-46Z"/>
    <path fill="url(#gSkin)" d="M14-36C16-38.5 19-39.5 20.5-37.5L19.5-33C17.5-31 15-31 14-33Z"/>
    <path fill="#f4eee0" d="M6-57C9-58.8 11.6-57.2 12.2-54.5C11-56.2 9-56.9 7-56.2C6-54 5.6-51 6-47.5C5-49.5 4.7-54 6-57Z"/>
    <path fill="url(#gSkin)" d="M7-56C10-56.5 12-54 12.4-51L13.4-49.5L12.4-49C12.6-47.5 12-46.2 10.6-45.8C9-45.4 7.5-46 6.5-47C5.6-49 5.4-53 7-56Z"/>
    <path fill="none" stroke="url(#gGold)" stroke-width=".9" d="M10.2-56C8-60 4-61.7 0-60.2C-4-58.2-6-53-7.2-47"/>
    <path fill="none" stroke="url(#gGold)" stroke-width=".9" d="M14.3-18C14.3-12 13.3-5 10.8 0"/>
</g>
<g id="joseph">
    <ellipse cx="0" cy="0" rx="13" ry="2.4" class="o_xs_shadow"/>
    ${halo(1, -75, 10.5)}
    <path fill="url(#gGreen)" d="M-6-64C-2-66 6-66 9-63C10-50 11-30 12-4H-9C-9-30-8-50-6-64Z"/>
    <path fill="#14240f" opacity=".35" d="M2-50C3-36 4-20 5-4H8C7-20 6-36 5-50Z"/>
    <path fill="url(#gOchre)" d="M-7-66C-2-68 4-67 8-64L10-58C4-50-1-40-2-26C-3-16-2-8 0-3H-12C-12-20-11-42-10-55C-9.5-60-8.5-64-7-66Z"/>
    <path fill="#371d07" opacity=".4" d="M-6-56C-7-40-8-24-8-4H-5C-5-24-4-40-3-54Z"/>
    <path fill="#f0b366" opacity=".45" d="M6-61C2-53-1.5-43-2.5-30L-1-30C0-43 3.5-53 8.5-60Z"/>
    <path fill="url(#gWood)" d="M12.4-97H14.8L14.2 0H11.8Z"/>
    <path fill="url(#gOchre)" d="M4-62C8-60 11-56 12-51L15-50C15-47.5 13.5-46.5 11.5-47L9-50C7-53 4-57 3-60Z"/>
    <ellipse cx="13.6" cy="-49" rx="2.5" ry="2.9" fill="url(#gSkin)"/>
    <g transform="translate(0 -69)">${head('gSkin', 'gGrey', ['gGrey', BEARD_S])}</g>
    <path fill="#46301e" d="M-8-4H-2L-1 0H-9.5ZM4-4H10L13 0H3Z"/>
</g>
<g id="oxHead">
    <path fill="url(#gOx)" d="M-11-6C-12 2-10 10-8 14H4C2 8 0 4-2 1Z"/>
    <path fill="#2a170b" d="M-9-15C-14-17-17-14-16-11C-13-11-10-12-8-13Z"/>
    <path fill="url(#gHorn)" d="M3-19C4-25 8-27 11-26C8-24 6-22 6-18Z"/>
    <path fill="url(#gOx)" d="M-10-14C-6-20 6-20 10-15C13-12 16-8 16-3C16 1 13 3 9 3C4 3 0 2-4 1C-8 0-11-4-11-8C-11-10-11-12-10-14Z"/>
    <ellipse cx="12" cy="-.5" rx="5" ry="3.8" fill="#c79a74"/><ellipse cx="14.6" cy="-1" rx=".9" ry=".6" fill="#3a2214"/>
    <path fill="url(#gHorn)" d="M-4-18C-6-24-3-28 1-28C-1-26-2-23-1-18Z"/>
    <ellipse cx="4" cy="-11" rx="1.4" ry="1.1" fill="#140a05"/><circle cx="4.4" cy="-11.4" r=".35" fill="#fff" opacity=".8"/>
</g>
<g id="donkeyHeadA">
    <path fill="url(#gDonkey)" d="M-10-6C-11 2-9 10-7 14H4C2 7 0 3-2 0Z"/>
    <path fill="#34302c" d="M-9-10C-11-4-11 4-9 10H-7C-8 4-8-4-7-9Z"/>
    <path fill="url(#gDonkey)" d="M-4-14C-6-24-4-31-1-32C0-27 0-20 0-14Z"/>
    <path fill="#26231f" opacity=".6" d="M-2.5-16C-3.5-23-2.5-28-1.2-29.5C-.8-25-.8-20-1-16Z"/>
</g>
<g id="donkeyEar"><path fill="url(#gDonkey)" d="M1-15C2-25 6-30 8-30C7-25 5-19 4-14Z"/></g>
<g id="donkeyHeadB">
    <path fill="url(#gDonkey)" d="M-8-12C-4-17 6-16 10-12C13-9 17-5 18-1C18 2 15 4 11 3.5C6 3 1 1-4 0C-8-1-10-5-10-8Z"/>
    <ellipse cx="14" cy="0" rx="4.6" ry="3.4" fill="#ddd6ca"/><ellipse cx="16.5" cy="-.6" rx=".8" ry=".55" fill="#2a2420"/>
    <ellipse cx="4" cy="-9" rx="1.3" ry="1" fill="#120c08"/><circle cx="4.4" cy="-9.3" r=".3" fill="#fff" opacity=".8"/>
</g>
<g id="lambHead">
    <path fill="#d9cfc0" d="M10-64C12.5-66 16-65.5 17-63C17.5-61 16-59.5 14-59.5C12-59.5 10.5-61.5 10-64Z"/>
    <path fill="#bfb3a1" d="M12-65.5L10.5-68L13.5-66Z"/>
</g>
<g id="shepLamb">
    <ellipse rx="12" ry="2.2" class="o_xs_shadow"/>
    <path fill="url(#gLeg)" d="M-6-23H-2L-2.5-3H-6.5ZM3-23H7L7.5-3H3.5Z"/>
    <path fill="#46301e" d="M-7.5-3H-1.5L-1 0H-8.5ZM2.5-3H8.5L10.5 0H2Z"/>
    <path fill="url(#gOlive)" d="M-8-61C-4-63 2-63 5-61L2-58C-2-50-5-40-7-26H-12C-11-40-10-52-8-61Z"/>
    <path fill="url(#gMadder)" d="M-7-60C-2-62 5-62 8-59C9-46 10-33 11-22H-10C-9-34-8-48-7-60Z"/>
    <path fill="#3d0f08" opacity=".35" d="M1-48C2-38 3-30 4-22H7C6-30 5-38 4-48Z"/>
    <path fill="#6b4a2a" d="M-8-40C-2-38.5 4-38.5 9-40V-38C4-36.5-2-36.5-8-38Z"/>
    <path fill="url(#gFleece)" d="M-13-63C-15-68-10-72-6-70C-5-74 1-74.5 2.5-71.5C5.5-73.5 10.5-71.5 10.5-67.5C13.5-66.5 13.5-61.5 9.5-60.5L-10-59.5C-13-59.5-14.5-61-13-63Z"/>
    <path fill="#d9cfc0" d="M6-60L7-54H8.4L8-60ZM-11-60L-12-54H-10.6L-9.5-60Z"/>
    <circle cx="8" cy="-55" r="1.8" fill="url(#gSkin)"/><circle cx="-11" cy="-55" r="1.8" fill="url(#gSkin)"/>
    <g transform="translate(0 -65.6)"><path fill="url(#gSkin)" d="${FACE}"/><path fill="url(#gHairB)" d="M-3-8C-3-13 2-15 6-13C7.5-12 7.8-10.5 7.4-9.5C5-11 1-11-.5-8C-1-6-1-4-.5-2L-3-2.5C-4-4.5-4-6.5-3-8Z"/></g>
</g>
<g id="shepCrook">
    <ellipse rx="12" ry="2.2" class="o_xs_shadow"/>
    <path fill="url(#gLeg)" d="M-6-23H-2L-2.5-3H-6.5ZM3-23H7L7.5-3H3.5Z"/>
    <path fill="#46301e" d="M-7.5-3H-1.5L-1 0H-8.5ZM2.5-3H8.5L10.5 0H2Z"/>
    <path fill="url(#gOlive)" d="M-7-60C-2-62 5-62 8-59C9-46 10-33 11-22H-10C-9-34-8-48-7-60Z"/>
    <path fill="url(#gMadderD)" d="M-9-70C-6-76 2-78 6-74C8-72 8-69 7-67L4-64C-1-55-4-42-6-24H-13C-12-40-11-56-9-70Z"/>
    <path fill="none" stroke="#6b4a2a" stroke-width="2.2" stroke-linecap="round" d="M13.5 0V-90C13.5-96 20-96.5 20-92C20-90 18.5-89.5 17.5-90.3"/>
    <path fill="url(#gOlive)" d="M4-58C8-56 11-52 12-47L15-46C15-43.5 13.5-42.5 11.5-43L9-46C7-49 4-53 3-56Z"/>
    <ellipse cx="13.6" cy="-45" rx="2.4" ry="2.8" fill="url(#gSkin)"/>
    <g transform="translate(-.5 -63.4)"><path fill="url(#gSkin)" d="M1-11C4.5-11.5 7-9.5 7.4-6L8.2-4.5L7.4-4C7.4-2 6.4-.5 5 0H2C0-1-.6-4-.4-7Z"/><path fill="url(#gGrey)" d="M1-1.5C3-.8 5.6-1 7.2-2.5C7.4 1 5.6 4.5 3 5C1 4.7-.2 2-.2-.5Z"/></g>
</g>
<g id="sheepBody">
    <ellipse cx="0" cy="0" rx="13" ry="2" class="o_xs_shadow"/>
    <path fill="#4a4038" d="M-8-6H-6.3V0H-8ZM-4-6H-2.3V0H-4ZM4-6H5.7V0H4ZM7.5-6H9.2V0H7.5Z"/>
    <path fill="url(#gFleece)" d="M-12-9C-14-13-11-17-7-16C-6-19-1-20 1-17C3-20 8-19 9-15C12-15 13-11 11-8C11-5 8-4 5-5H-8C-11-5-13-7-12-9Z"/>
</g>
<g id="sheepHead">
    <path fill="#5a4f45" d="M9-13C12-15 16-14 17-11C17-9 15-8 13-8.5C11-9 9.5-10.5 9-13Z"/>
    <path fill="#4a4038" d="M11.5-13.5L9.5-15.5L12.8-14.3Z"/>
</g>
<g id="angelWingB"><path fill="url(#gWing)" opacity=".8" transform="translate(7 -3)" d="M0-10C-6-24-18-38-34-44C-30-40-30-36-27-34C-33-34-36-30-37-27C-31-28-27-26-24-24C-29-22-31-18-31-15C-24-17-16-14-6-6Z"/></g>
<g id="angelBody">
    <path fill="#e2a198" d="M-4-10C-14-8-24 2-30 10C-22 8-14 4-6 0Z"/>
    <path fill="url(#gRobe)" d="M-2-12C4-13 9-9 10-3C11 4 8 12 2 18C-6 24-18 28-32 26C-24 22-16 16-12 8C-9 2-7-6-2-12Z"/>
    <path fill="#c4ad84" opacity=".5" d="M2-6C2 2-2 10-10 18H-6C1 11 4 3 4-5Z"/>
    <path fill="none" stroke="url(#gGold)" stroke-width="1.6" d="M2 18C-6 24-18 28-32 26"/>
</g>
<g id="angelWingF"><path fill="url(#gWing)" d="M0-10C-6-24-18-38-34-44C-30-40-30-36-27-34C-33-34-36-30-37-27C-31-28-27-26-24-24C-29-22-31-18-31-15C-24-17-16-14-6-6Z"/></g>
<g id="angelTop">
    ${halo(6, -19, 8)}
    <g transform="translate(5 -14)"><path fill="url(#gSkin)" d="M0-11C3.5-11.5 6-9.5 6.4-6L7.2-4.5L6.4-4C6.4-2 5.4-.5 4 0H1C-1-1-1.6-4-1.4-7Z"/><path fill="url(#gHairG)" d="M-2-8C-3-13 2-15.5 5.5-13C7-12 7.4-10.5 6.8-9.5C4-11 1-10.5 0-8C-.5-6-.2-4 .5-2.5L-2.5-2C-3.5-4-3-6-2-8Z"/></g>
    <path fill="url(#gRobe)" d="M6-8C10-10 15-13 19-16L20.5-14C17-11 12-7 8-5Z"/>
    <circle cx="20.5" cy="-15.5" r="1.7" fill="url(#gSkin)"/>
</g>
<g id="donkeyFBody">
    <ellipse cx="2" cy="0" rx="22" ry="2.4" class="o_xs_shadow"/>
    <path fill="#5a5650" d="M-17-19H-14.4V-1H-17ZM-12-19H-9.4V-1H-12ZM8-19H10.6V-1H8ZM12.5-19H15.1V-1H12.5Z"/>
    <path fill="#26221e" d="M-17.3-1.5H-14V0H-17.3ZM-12.3-1.5H-9V0H-12.3ZM7.7-1.5H11V0H7.7ZM12.2-1.5H15.5V0H12.2Z"/>
    <path fill="url(#gDonkey)" d="M-20-24C-20-32-12-35 0-35C10-35 16-32 18-26L17-18C10-16-10-16-18-18C-20-19-20-22-20-24Z"/>
    <path fill="none" stroke="#5a5650" stroke-width="1.4" stroke-linecap="round" d="M-20-27C-23-24-24-20-23-16"/>
    <path fill="url(#gRed)" d="M-12-35C-6-37 4-37 9-35L10-27H-13Z"/>
</g>
<g id="donkeyFHead">
    <path fill="url(#gDonkey)" d="M12-31C16-38 20-42 24-43L31-39C32.5-37 32-35 30-34.5L24-35.5C22-32 20-28 18-25Z"/>
    <path fill="url(#gDonkey)" d="M22-42L20-51L24.5-43ZM24.5-43L25.5-51.5L27-42Z"/>
    <ellipse cx="29.5" cy="-36.5" rx="3" ry="2.4" fill="#ddd6ca"/>
    <path fill="#34302c" d="M13-33C16-38 19-41 22-42.5L22.6-41.6C19.6-40 17-37 14.4-32.4Z"/>
    <ellipse cx="24.4" cy="-39.6" rx=".9" ry=".7" fill="#120c08"/>
</g>
<g id="maryRide">
    ${halo(.5, -62.5, 10.5)}
    <path fill="url(#gRed)" d="M-2-38C2-37 6-34 8-28L8.5-20H2.5C1.5-26 0-32-2-38Z"/>
    <path fill="url(#gBlue)" d="M2-67C-3-67-7-63-8-57C-10-50-12-42-13-32C-13-27-11-22-8-20H3C4-25 4.5-31 4-36L5-44C4.5-48 4.5-51 5.5-53C7-55 8-59 7-63C6-65.5 4-67 2-67Z"/>
    <path fill="#081a42" opacity=".4" d="M-5-56C-7-46-9-36-9-24H-6C-6-36-4.5-46-3-54Z"/>
    <path fill="#f4eee0" d="M2.8-65.6C5.6-66.2 7.6-64.4 7.8-61.6C6.8-63.4 5-64.2 3.2-63.8C2.4-61.8 2.2-59 2.6-56C1.6-58 1.6-62.6 2.8-65.6Z"/>
    <path fill="url(#gSkin)" d="M3.4-64.4C6.2-64.8 8-62.6 8.3-60L9.2-58.7L8.3-58.2C8.4-56.9 7.9-55.8 6.7-55.4C5.3-55.1 4-55.6 3.2-56.5C2.4-58.3 2.2-61.6 3.4-64.4Z"/>
    <path fill="url(#gSkin)" d="M2-40C4-41 7-41 8-39.5L7-37.5C5.5-37 3.5-37 2-38Z"/>
    <path fill="none" stroke="url(#gGold)" stroke-width=".8" d="M7-63C6-65.5 4-67 2-67C-3-67-7-63-8-57"/>
</g>
<g id="camelBody">
    <ellipse cx="-2" cy="0" rx="30" ry="2.8" class="o_xs_shadow"/>
    <g fill="url(#gCamel)"><rect x="-24.5" y="-35" width="3.4" height="34"/><rect x="-17.5" y="-35" width="3.4" height="34"/><rect x="8.5" y="-35" width="3.4" height="34"/><rect x="14.5" y="-35" width="3.4" height="34"/></g>
    <g fill="#8e6a40"><ellipse cx="-22.8" cy="-15" rx="2.4" ry="1.8"/><ellipse cx="-15.8" cy="-15" rx="2.4" ry="1.8"/><ellipse cx="10.2" cy="-16" rx="2.4" ry="1.8"/><ellipse cx="16.2" cy="-16" rx="2.4" ry="1.8"/></g>
    <g fill="#3a2a18"><rect x="-25" y="-1.6" width="4.4" height="1.6" rx=".6"/><rect x="-18" y="-1.6" width="4.4" height="1.6" rx=".6"/><rect x="8" y="-1.6" width="4.4" height="1.6" rx=".6"/><rect x="14" y="-1.6" width="4.4" height="1.6" rx=".6"/></g>
    <path fill="url(#gCamel)" d="M-28-42C-28-47-25-49-21-49C-18-58-11-63-4-63C3-63 8-59 11-51C15-51 19-48 20-44C21-39 19-35 16-33H-23C-26-34-28-38-28-42Z"/>
    <path fill="none" stroke="#7a5a36" stroke-width="1.4" stroke-linecap="round" d="M-28-44C-31-40-31.5-35-30.5-31"/>
</g>
<g id="camelHead">
    <path fill="url(#gCamel)" d="M12-51C17-49 21-46 25-45C28-45 30-50 32-55C33-58 35-60 38-59.5L43-57.5C44.5-56.5 44.5-54.5 43-54L38-53.5C36-48 32-40 26-38C22-37 19-38 16-39Z"/>
    <path fill="#8a6440" d="M34-60L33-63.5L36-60.5Z"/>
    <ellipse cx="38.2" cy="-57.4" rx=".9" ry=".7" fill="#1a1008"/>
</g>
<g id="fir">
    <rect x="-2.6" y="-14" width="5.2" height="14" fill="#3a2a1c"/>
    <path fill="url(#gFir)" d="M0-78C3-70 7-63 11-58H6C10-50 15-43 20-37H12C17-29 22-22 27-15H-27C-22-22-17-29-12-37H-20C-15-43-10-50-6-58H-11C-7-63-3-70 0-78Z"/>
    <path class="o_xs_cap_shade" d="M0-76C2-71 4-68 6-65C3-64 1-65.5-1-64.5C-3-65.5-5-64-6-65C-4-68-2-71 0-76ZM-6-57H6C8-54 9.5-52 11-50C8-49 6-50.5 3-49.5C0-50.5-2-49-5-49.5C-7-49-9-49.5-11-50C-9.5-52-8-54-6-57ZM-12-36H12C14-33 16-30 18-28C14-27 11-28.5 7-27.5C3-28.5 0-27-4-27.5C-8-27-11-28.5-14-27.5C-16-27.5-17-27.5-18-28C-16-30-14-33-12-36Z"/>
    <path class="o_xs_cap" d="M0-78C2-73 4-69 6-66C3-65.6 1-67-1-66C-3-67-5-65.6-6-66C-4-69-2-73 0-78ZM-6-58H6C8-55 9.5-53 11-51C8-50.6 6-52 3-51C0-52-2-50.6-5-51C-7-50.6-9-51-11-51C-9.5-53-8-55-6-58ZM-12-37H12C14-34 16-31 18-29C14-28.6 11-30 7-29C3-30 0-28.6-4-29C-8-28.6-11-30-14-29C-16-29-17-29-18-29C-16-31-14-34-12-37ZM-20-17.5C-14-19-8-18.4-2-19.2C4-18.4 10-19 16-18.2C20-17.4 24-16.2 27-15H-27C-25-16-22-16.8-20-17.5Z"/>
</g>
<g id="cypress">
    <rect x="-1.6" y="-8" width="3.2" height="8" fill="#3a2a1c"/>
    <path fill="url(#gCyp)" d="M0-96C5-80 9-56 9-34C9-18 6-8 0-6C-6-8-9-18-9-34C-9-56-5-80 0-96Z"/>
    <path class="o_xs_cap" opacity=".9" d="M0-96C2.2-88 4-80 5.6-72C3-74 1-74.6-1-73C-.8-80-.5-88 0-96Z"/>
    <path class="o_xs_cap" opacity=".7" d="M3-62C5-58 6.6-54 7.6-50C5.6-51 4-51 2.4-50C2.6-54 2.8-58 3-62Z"/>
</g>
<g id="olive">
    <path fill="#4a3a2a" d="M-3 0C-2-8-6-14-4-22C-3-26 1-28 2-34L4-33C3-27 0-24 1-20C2-14 4-8 4 0Z"/>
    <path fill="url(#gOliveT)" d="M-26-30C-30-38-22-46-14-44C-12-52 0-54 4-48C10-54 22-50 22-42C30-40 30-30 22-28C18-24 8-26 4-28C0-24-10-24-14-27C-20-24-28-26-26-30Z"/>
    <path class="o_xs_cap" opacity=".92" d="M-20-42C-16-46-10-46-8-44C-4-50 4-51 6-47C10-51 18-49 19-44C14-46 9-45 5-43C1-46-5-45-8-42C-12-44-16-43-20-42Z"/>
</g>
<g id="sparkle"><path fill="#fff" d="M0-2.4L.45-.45L2.4 0L.45.45L0 2.4L-.45.45L-2.4 0L-.45-.45Z"/></g>`;

function king(i, kneel) {
    const k = KINGS[i], r = `url(#${k.robe})`, skinFill = `url(#${k.skin})`;
    if (!kneel) {
        return `<path fill="${r}" d="M-21-50C-15-63 6-63 11-51L13-40H-23Z"/>${Array.from({ length: 15 }, (_, j) => `<rect x="${f1(-22.6 + j * 2.4)}" y="-40.4" width="1" height="2.8" fill="#e2b956"/>`).join('')}
            <path fill="${r}" d="M-10-86C-6-88 1-88 4-85C6-78 8-68 9-58L-15-56C-14-66-12-76-10-86Z"/>
            <path fill="#000" opacity=".25" d="M-6-80C-7-72-8-64-10-57H-7C-5.5-64-4.5-72-4-80Z"/>
            ${ERMINE('M-10.4-86.4C-6-84.4 1-84.4 4.4-85.4L4.8-82C0-80.5-6-80.5-10.8-82.5Z', [[-7, -82.6], [-3, -82], [1, -82.4]])}
            <path fill="none" stroke="url(#gGold)" stroke-width="1.1" d="M4.2-84C6.2-77 7.8-68 8.8-58"/>
            <path fill="${r}" d="M2-82C6-80 10-76 12-72L14.5-71C14.5-68.5 13-67.5 11-68L8.5-71C6.5-74 3-78 1.5-80Z"/>
            <circle cx="13.6" cy="-69.6" r="2.2" fill="${skinFill}"/>
            <path fill="none" stroke="#7a1c1c" stroke-width=".7" d="M13-68C22-63 30-60 37-56"/>
            <g transform="translate(17.5 -72.5)">${GIFTS[i]}</g>
            <g transform="translate(0 -87)">${head(k.skin, k.hair, k.beard, true)}</g>`;
    }
    return `<ellipse cx="-2" cy="0" rx="22" ry="2.4" class="o_xs_shadow"/>
        <path fill="${r}" d="M-6-50C-2-52 5-52 8-49C11-40 12-30 13-20C16-16 18-8 18 0H-22C-18-6-12-12-10-20C-9-32-8-42-6-50Z"/>
        <path fill="#000" opacity=".25" d="M0-44C-1-32-3-20-8-6H-4C-1-20 1-32 2-44Z"/>
        ${ERMINE('M-22 0C-18-6-12-12-10-20L-7.6-19.4C-9.8-12-15.6-5.4-18.6 0Z', [[-17, -4], [-13, -10], [-10, -15.6]])}
        ${ERMINE('M-6.4-50.4C-2-48.4 5-48.4 8.4-49.4L8.8-46C4-44.5-2-44.5-6.8-46.5Z', [[-3, -46.6], [1, -46.2], [5, -46.6]])}
        <path fill="none" stroke="url(#gGold)" stroke-width="1.1" d="M8.2-48C11-39 12-30 13-20C16-16 18-8 18 0"/>
        <path fill="${r}" d="M5-46C9-44 13-40 15-36L18-35C18-32.5 16.5-31.5 14.5-32L12-35C10-38 7-42 5-44Z"/>
        <circle cx="17" cy="-33.6" r="2.2" fill="${skinFill}"/>
        <g transform="translate(20.6 -36)">${GIFTS[i]}</g>
        <g transform="translate(1 -51)">${head(k.skin, k.hair, k.beard, i !== 0)}</g>
        ${i === 0 ? `<g transform="translate(27 9.4) scale(.9)">${CROWN}</g>` : ''}`;
}

// A fine grain on the still parts of the landscape, so they read as painted. It is drawn once per render, never animated.
const GRAIN = '<filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="4" stitchTiles="stitch" result="n"/><feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  .35 0 0 0 -.12" result="a"/><feComposite in="a" in2="SourceAlpha" operator="in" result="m"/><feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="m"/></feMerge></filter>';
const DEFS = `<defs>${GRADS}${GRAIN}${FIG}</defs>`;

// ---- The painting ----
const MJ = [[[420,213],[408,222],[388,231],[402,239]],[[402,239],[414,247],[426,251],[432,253]]];
const MG = [[[990,226],[950,228],[905,234],[870,240]],[[870,240],[835,246],[800,253],[772,255]]];
const bez = (s, t) => { const u = 1 - t; return [0, 1].map((k) => u*u*u*s[0][k] + 3*u*u*t*s[1][k] + 3*u*t*t*s[2][k] + t*t*t*s[3][k]); };
function along(p, t) {
    if (t <= 0) { const [x, y] = p[0][0]; const dir = Math.sign(p[0][3][0] - x); return [x + t * dir * 700, y]; }
    t = Math.min(t, 1);
    return t < 0.5 ? bez(p[0], t * 2) : bez(p[1], (t - 0.5) * 2);
}
const road = (p) => `<path class="o_xs_trail" style="stroke-width:5" d="M${p[0][0]}C${p[0][1]} ${p[0][2]} ${p[0][3]}"/><path class="o_xs_trail" style="stroke-width:9" d="M${p[1][0]}C${p[1][1]} ${p[1][2]} ${p[1][3]}"/>`;

// The star rises over Bethlehem, east of the stable, and climbs to stand over the
// stable on Christmas Eve. It stays near the middle, so a phone, which shows only
// the middle of the painting, shows it too.
function star(s) {
    const p = s.advent, x = 850 - 250 * p, y = 150 - 72 * (1 - (1 - p) ** 2), k = 0.75 + 0.45 * p;
    const fine = Array.from({ length: 16 }, (_, i) => { const a = i * Math.PI / 8 + Math.PI / 16, l = i % 2 ? 18 : 30; return `M0 0L${f1(Math.cos(a) * l)} ${f1(Math.sin(a) * l)}`; }).join('');
    return `<g transform="${at(x, y)}" opacity="${(0.6 + 0.4 * p).toFixed(2)}"><circle class="o_xs_star_glow" r="${(46 + 30 * p).toFixed(0)}" fill="url(#gGlow)" opacity=".7"/><g transform="scale(${k.toFixed(2)})"><circle r="24" fill="url(#gGlowW)" opacity=".9"/><path d="${fine}" stroke="#fff6d8" stroke-width=".5" opacity=".75"/><path class="o_xs_star_edge" fill="url(#gStarRay)" d="M0-32L2.6-2.6L23 0L2.6 2.6L0 46L-2.6 2.6L-23 0L-2.6-2.6Z"/><path class="o_xs_star_edge" fill="url(#gStarRay)" opacity=".9" d="M-12-12L0-2L12-12L2 0L12 12L0 2L-12 12L-2 0Z"/><circle r="4.2" fill="#fffefa"/></g></g>`;
}

// ---- Movement: slow and small, each figure on its own timing, so that nothing moves in step. ----
let aSeed = 3;
const ar = () => (aSeed = aSeed * 16807 % 2147483647) / 2147483647;
function an(name, base, ox, oy, inner, timing) {
    const d = timing ? timing[0] : base * (.85 + .3 * ar()), delay = timing ? timing[1] : -ar() * d;
    return `<g class="o_xs_move" style="transform-origin:${ox}px ${oy}px;animation:o_xs_${name} ${d.toFixed(2)}s ease-in-out ${delay.toFixed(2)}s infinite">${inner}</g>`;
}
const glowAnim = () => { const d = 4 + ar() * 4; return `class="o_xs_move" style="animation:o_xs_win ${d.toFixed(2)}s ease-in-out ${(-ar() * d).toFixed(2)}s infinite"`; };

function town() {
    const B = [[862,24,20],[884,20,28],[902,28,19],[946,32,24],[976,24,32],[998,30,21],[1026,22,27],[1046,32,17],[1076,24,23]];
    const base = 206, d = 5;
    let walls = '', glows = '', n = 0;
    const bld = ([x, w, h]) => {
        const t = base - h;
        walls += `<path class="o_xs_wall_shade" d="M${x} ${t}L${x - d} ${t + 2.5}V${base}H${x}Z"/><rect class="o_xs_wall" x="${x}" y="${t}" width="${w}" height="${h}"/><path class="o_xs_cap" d="M${x - d - .8} ${t + 2.3}L${x} ${t - .4}H${x + w + .8}V${t + 1.6}H${x}L${x - d - .8} ${t + 4}Z"/>`;
        for (let wx = x + 4; wx < x + w - 3; wx += 7) for (let wy = t + 6; wy < base - 5; wy += 9) {
            walls += `<path class="o_xs_win" d="M${wx} ${wy + 4}V${wy + 1.3}A1.3 1.3 0 0 1 ${wx + 2.6} ${wy + 1.3}V${wy + 4}Z"/>`;
            glows += `<circle cx="${wx + 1.3}" cy="${wy + 2.2}" r="3.2" fill="url(#gGlow)" ${n++ % 2 ? 'opacity=".8"' : glowAnim()}/>`;
        }
    };
    bld([930, 14, 44]);
    walls += `<path class="o_xs_wall_shade" d="M930 162L937 151L944 162Z"/><path class="o_xs_cap" d="M930 162L937 151L938.6 153.6L932 162Z"/>`;
    B.forEach(bld);
    walls += `<rect class="o_xs_wall" x="954" y="175" width="16" height="8"/><path class="o_xs_wall" d="M952 176A10 10 0 0 1 972 176Z"/><path class="o_xs_wall_shade" d="M952 176A10 10 0 0 1 958 167.5C955 170 953.6 173 953.6 176Z"/><path class="o_xs_cap" d="M955.6 170.4A10 10 0 0 1 968.4 170.4C965 169 959 169 955.6 170.4Z"/><path fill="url(#gGold)" d="M961.4 166.6H962.6V161.6H961.4Z"/>`;
    return { walls, glows: `<g class="o_xs_win_glow">${glows}</g>` };
}

function stable(s) {
    const o = [];
    // A ruined column with the springing of a broken pointed arch behind the stable: the old order that passes.
    const P = (a, r) => [520 + r * Math.cos(a * Math.PI / 180), 148 + r * Math.sin(a * Math.PI / 180)].map(f1).join(' ');
    o.push(`<path fill="url(#gStone)" d="M447 248V144H461V248Z"/><rect x="443" y="246" width="22" height="8" fill="url(#gStone)"/><rect x="442" y="138" width="24" height="7" fill="url(#gStone)"/><path d="M442 145H466" stroke="#000" stroke-opacity=".25" stroke-width=".8"/>`);
    o.push(`<path fill="url(#gStone)" d="M${P(180, 70)}A70 70 0 0 1 ${P(234, 70)}L${P(232, 66)}L${P(236, 61)}L${P(233, 56)}A56 56 0 0 0 ${P(180, 56)}Z"/><path d="M${P(195, 56)}L${P(195, 70)}M${P(210, 56)}L${P(210, 70)}M${P(224, 56)}L${P(224, 70)}" stroke="#000" stroke-opacity=".25" stroke-width=".8"/><path d="M${P(186, 71.5)}A71.5 71.5 0 0 1 ${P(231, 71.5)}" fill="none" stroke="var(--OtenyChristmas-capS)" stroke-width="3" stroke-linecap="round"/><rect class="o_xs_cap" x="441" y="135.6" width="26" height="3" rx="1.4"/>`);
    o.push(`<g stroke="#000" stroke-opacity=".16" stroke-width=".7">${[156, 168, 180, 192, 204, 216, 228, 240].map((y) => `<path d="M447 ${y}H461"/>`).join('')}</g>`);
    // The back wall: dressed stones of slightly different tone, lit by the Child from Christmas Eve, otherwise by one lantern.
    o.push(`<rect x="508" y="161" width="184" height="93" fill="url(#${s.eve ? 'gInLit' : 'gInDark'})"/>`);
    seed = 61;
    let stones = '', courses = '';
    for (let y = 161, r = 0; y < 254; y += 10, r++) {
        courses += `M508 ${y}H692`;
        for (let x = 508 - (r % 2 ? 11 : 0); x < 692; x += 22) {
            const x0 = Math.max(508, x), x1 = Math.min(692, x + 22), v = rnd();
            stones += `<rect x="${x0}" y="${y}" width="${x1 - x0}" height="${Math.min(10, 254 - y)}" fill="${v > .5 ? '#fff' : '#000'}" opacity="${(Math.abs(v - .5) * .14).toFixed(3)}"/>`;
            if (x > 508) courses += `M${x} ${y}V${Math.min(y + 10, 254)}`;
        }
    }
    o.push(stones + `<path d="${courses}" stroke="#000" stroke-opacity="${s.eve ? .16 : .26}" stroke-width=".7" fill="none"/>`);
    // The Gothic window with the night (or dusk) sky.
    o.push(`<path d="M652 226V200A32 32 0 0 1 668 172.3A32 32 0 0 1 684 200V226Z" fill="url(#gWinSky)"/><circle cx="661" cy="190" r=".7" fill="#fff" opacity=".8"/><circle cx="674" cy="202" r=".5" fill="#fff" opacity=".7"/><circle cx="667" cy="214" r=".6" fill="#fff" opacity=".6"/><path d="M652 226V200A32 32 0 0 1 668 172.3A32 32 0 0 1 684 200V226Z" fill="none" stroke="var(--OtenyChristmas-stoneEdge)" stroke-width="3"/><path d="M668 174V226M652 205H684" stroke="var(--OtenyChristmas-stoneEdge)" stroke-width="1.4"/>`);
    if (s.eve) o.push(`<circle cx="612" cy="226" r="118" fill="url(#gGlow)" opacity=".55"/>`);
    // The stall with the ox and the donkey (from Christmas Eve): now and then they nod, and the donkey flicks an ear.
    if (s.eve) {
        o.push(`<g transform="${at(546, 216, .92)}">${an('nod', 13, -3, 6, '<use href="#donkeyHeadA"/>' + an('ear', 8, 2.5, -14.5, '<use href="#donkeyEar"/>') + '<use href="#donkeyHeadB"/>')}</g>`);
        o.push(`<g transform="${at(524, 228, .92)}">${an('nod', 16, -4, 6, '<use href="#oxHead"/>')}</g>`);
        o.push(`<g fill="url(#gWood)"><rect x="508" y="222" width="56" height="4"/><rect x="508" y="233" width="56" height="4"/><rect x="511" y="216" width="3.4" height="38"/><rect x="558" y="216" width="3.4" height="38"/></g>`);
    }
    // Straw on the floor.
    let straw = '';
    seed = 23;
    for (let i = 0; i < 90; i++) { const x = 508 + rnd() * 184, y = 246 + rnd() * 8, a = (rnd() - .5) * 1.4, l = 3 + rnd() * 5; straw += `<path d="M${f1(x)} ${f1(y)}l${f1(Math.sin(a) * l)} ${f1(-Math.cos(a) * l * .5)}" stroke="${['#c9a24f', '#e2c06f', '#a8843f'][i % 3]}"/>`; }
    o.push(`<g stroke-width=".9" stroke-linecap="round" opacity="${s.eve ? .95 : .55}">${straw}</g>`);
    // The manger: the Child lies in it from Christmas Eve, with the cross halo, and slowly raises a hand in blessing.
    let hay = '';
    for (let i = 0; i < 40; i++) { const x = -26 + rnd() * 52, a = (rnd() - .5) * 1.6, l = 3 + rnd() * 5; hay += `<path d="M${f1(x)} -24l${f1(Math.sin(a) * l)} ${f1(-Math.cos(a) * l * .7)}" stroke="${['#d9b25a', '#f0d58a', '#b8913f'][i % 3]}"/>`; }
    const child = s.eve ? `<circle cx="10" cy="-30" r="34" fill="url(#gGlowW)" opacity=".9"/>
            <path fill="url(#gCloth)" d="M-26-26C-20-29 20-29 26-26L28-16C24-17 22-14 20-18H-18C-21-14-24-17-28-16Z"/>
            <circle cx="15" cy="-30.5" r="7.2" fill="url(#gHalo)"/><path d="M15-37.4V-23.6M8.2-30.5H21.8" stroke="#b3262b" stroke-width="1.5"/>
            <path fill="url(#gCloth)" d="M-14-27C-14-32 6-33 10-30C12-28.5 12-26 10-25H-12C-14-25.5-14.5-26.5-14-27Z"/>
            <path d="M-9-31.4C-8-28-8-26-8.6-25.2M-3-32C-2-28.6-2-26.4-2.6-25.2M3-31.6C4-28.4 4-26.4 3.4-25.2" stroke="#d8c9ac" stroke-width=".6" fill="none"/>
            <circle cx="14" cy="-29.5" r="4" fill="url(#gSkin)"/><path fill="url(#gHairG)" d="M11.4-31.6C12-34 15.6-34.4 17.2-32.4C15.4-33 13.4-32.8 11.4-31.6Z"/>
            ${an('bless', 6, 7, -31.5, '<path fill="url(#gSkin)" d="M6-31C6-34 8-36 9-35C9.5-34 8.5-32 7.5-31Z"/>')}` : '';
    o.push(`<g transform="${at(612, 254, .9)}"><path fill="url(#gWood)" d="M-24 0H-20L-8-16H-12ZM-8 0H-12L-24-16H-20ZM20 0H24L12-16H8ZM12 0H8L20-16H24Z"/><path fill="url(#gWood)" d="M-30-24H30L25-12H-25Z"/><path d="M-28-18H28" stroke="#3a2516" stroke-opacity=".5" stroke-width=".8"/><g stroke-width=".9" stroke-linecap="round">${hay}</g>${child}</g>`);
    // Mary bows a little over the manger; Joseph shifts his weight on his staff.
    if (s.eve) o.push(`<g transform="${at(572, 254, .88)}">${an('bow', 9, 0, 0, '<use href="#maryK"/>')}</g><g transform="${at(666, 254, .88, true)}">${an('stand', 7, 0, 0, '<use href="#joseph"/>')}</g>`);
    // The lantern hangs from the tie beam; its light flickers softly.
    o.push(`<g class="o_xs_lantern_glow"><circle cx="548" cy="178" r="${s.eve ? 26 : 40}" fill="url(#gGlow)" ${glowAnim()}/></g><path d="M548 161V171" stroke="#3a2a18" stroke-width=".8"/><path fill="url(#gGold)" d="M544 171H552L553 173H543ZM544 184H552L553 186H543Z"/><rect x="544.6" y="173" width="6.8" height="11" fill="#ffe08a" opacity=".95"/><path d="M546.8 173V184M549.2 173V184" stroke="#8a6420" stroke-width=".6"/><path fill="url(#gGold)" d="M545 171L548 167.6L551 171Z"/>`);
    // Stone piers, tie beam, king post, the underside of the roof.
    o.push(`<path d="M472 178L600 126L728 178Z" style="fill:var(--OtenyChristmas-roofIn)"/><path d="M486 176L600 128L714 176" stroke="#4a3220" stroke-width="3" fill="none"/>`);
    o.push(`<rect x="490" y="156" width="18" height="98" fill="url(#gStone)"/><rect x="692" y="156" width="18" height="98" fill="url(#gStone)"/>`);
    o.push(`<g stroke="#000" stroke-opacity=".18" stroke-width=".7">${[166, 178, 190, 202, 214, 226, 238, 250].map((y) => `<path d="M490 ${y}H508M692 ${y}H710"/>`).join('')}</g>`);
    o.push(`<rect x="484" y="154" width="232" height="7" fill="url(#gWood)"/><rect x="598" y="128" width="4.4" height="27" fill="url(#gWood)"/>`);
    // The thatched roof with its coat of snow and icicles.
    o.push(`<path fill="url(#gThatch)" d="M462 172L600 116L738 172L731 180L600 128L469 180Z"/>`);
    let th = '';
    for (let u = .06, i = 0; u <= 1; u += .018, i++) for (const sd of [-1, 1]) th += `<path d="M${f1(600 + sd * 138 * u)} ${f1(116 + 56 * u)}L${f1(600 + sd * 131 * u + sd * 1.2)} ${f1(128 + 52 * u + 1.4)}" stroke="${['#e9cb85', '#8a6a33', '#c4a258', '#6e5326'][i % 4]}"/>`;
    o.push(`<g stroke-width=".7" opacity=".55">${th}</g>`);
    let edge = '';
    for (let u = .1; u <= 1; u += .035) for (const sd of [-1, 1]) { const x = 600 + sd * 131 * u, y = 128 + 52 * u; edge += `<path d="M${f1(x - 1.4)} ${f1(y - .6)}L${f1(x + sd * .8)} ${f1(y + 2.6 + (u * 37 % 1.4))}L${f1(x + 1.4)} ${f1(y + .6)}Z"/>`; }
    o.push(`<g fill="#7a5c2c" opacity=".8">${edge}</g>`);
    o.push(`<path class="o_xs_cap_shade" d="M458 171L600 112L742 171C739 175.5 734 176 730 173.5L600 121L470 173.5C466 176 461 175.5 458 171Z"/><path class="o_xs_cap" d="M458 170L600 110L742 170C739 173.5 734 174 730 171.5L600 119L470 171.5C466 174 461 173.5 458 170Z"/>`);
    let ice = '';
    [[472,180],[481,177],[493,172],[707,172],[719,177],[728,180]].forEach(([x, y], i) => { ice += `<path d="M${x - 1.6} ${y - 2}L${x} ${y + 4 + (i % 3) * 2}L${x + 1.6} ${y - 2}Z"/>`; });
    o.push(`<g fill="#eef6fb" opacity=".9">${ice}</g>`);
    // Snow banked against the piers.
    o.push(`<path class="o_xs_cap" d="M484 254C486 246 494 244 500 247C506 244 512 248 514 254ZM686 254C688 247 696 244 702 247C708 245 714 249 716 254Z"/>`);
    return o.join('');
}

// The angel's wings beat slowly; the banderole carries the Gloria.
function angel(x, y, k) {
    const d = 3.6, delay = -ar() * d;
    return `<g transform="${at(x, y, k)}"><g class="o_xs_hover"><circle r="60" fill="url(#gGlow)" opacity=".8"/>${an('wing', 0, 0, -9, '<use href="#angelWingB"/>', [d, delay - .3])}<use href="#angelBody"/>${an('wing', 0, 0, -9, '<use href="#angelWingF"/>', [d, delay])}<use href="#angelTop"/><path id="bandPath" d="M20-16C32-26 48-8 64-18C74-24 86-24 96-17" fill="none"/><path d="M20-16C32-26 48-8 64-18C74-24 86-24 96-17" fill="none" stroke="#c8b083" stroke-width="9.4" stroke-linecap="butt"/><path d="M20-16C32-26 48-8 64-18C74-24 86-24 96-17" fill="none" stroke="#f8f1e2" stroke-width="8"/><path d="M95-21.4L101-22.6L97.6-17L101.4-11.6L95-12.6Z" fill="#f1e7d2"/><text class="o_xs_banner" dy="1.6"><textPath href="#bandPath" startOffset="50%" text-anchor="middle">GLORIA IN EXCELSIS DEO</textPath></text></g></g>`;
}
const sheep = (x, y, k, flip) => `<g transform="${at(x, y, k, flip)}"><use href="#sheepBody"/>${an('graze', 12, 10, -11, '<use href="#sheepHead"/>')}</g>`;
const shepLamb = (x, y, k, flip) => `<g transform="${at(x, y, k, flip)}">${an('stand', 7, 0, 0, '<use href="#shepLamb"/>' + an('look', 10, 11, -62, '<use href="#lambHead"/>'))}</g>`;
const shepCrook = (x, y, k, flip) => `<g transform="${at(x, y, k, flip)}">${an('stand', 7.5, 0, 0, '<use href="#shepCrook"/>')}</g>`;

// The scene is drawn in five layers with one viewBox. The still, grained layers (1, 3, 5) are painted once;
// only the layers with movement (2, 4) repaint, so the grain filter never runs again while the figures move.
function paintLayers(s) {
    aSeed = 3;
    const L1 = [DEFS, '<g filter="url(#grain)">'], L2 = [], L3 = ['<g filter="url(#grain)">'], L4 = [], L5 = [];
    L1.push(`<rect x="-1200" width="3600" height="320" fill="url(#gHorizon)"/>`);
    L1.push(`<path fill="url(#gFar)" d="M-1200 186C-1100 170 -1000 160 -900 166C-780 172 -700 150 -600 156C-500 162 -420 176 -300 178C-200 180 -100 176 0 196C60 180 110 168 170 172C230 176 270 160 330 150C380 142 420 158 470 166C540 176 600 170 660 160C720 150 780 154 840 162C900 170 960 158 1020 152C1080 147 1140 160 1200 168C1260 176 1340 150 1440 156C1540 162 1620 178 1740 172C1860 166 1960 150 2080 158C2200 166 2300 176 2400 180V320H-1200Z"/>`);
    L1.push(`<g style="fill:var(--OtenyChristmas-farCap)"><path d="M296 160C310 154 320 149 330 150C340 151 352 158 366 164C358 163 352 167 345 164C339 168 331 163 324 167C317 163 308 166 296 160Z"/><path d="M628 166C640 161 650 159 660 160C670 161 682 158 694 156C688 160 680 163 672 162C666 166 658 163 650 167C643 164 636 168 628 166Z"/><path d="M986 160C998 155 1010 151 1020 152C1032 153 1044 156 1056 160C1048 160 1042 163 1035 161C1028 165 1020 161 1012 164C1004 161 996 164 986 160Z"/><path d="M140 176C152 172 162 170 170 172C180 174 190 172 200 168C194 173 186 176 178 175C172 178 162 176 154 179C149 177 145 178 140 176Z"/></g>`);
    // Snow caps of the peaks beyond the middle of the scene, the same shape as the first cap.
    L1.push(`<g style="fill:var(--OtenyChristmas-farCap)">${[[-900, 166], [-600, 156], [1440, 156], [2080, 158]].map(([x, y]) => `<path d="M${x - 34} ${y + 10}C${x - 20} ${y + 4} ${x - 10} ${y - 1} ${x} ${y}C${x + 10} ${y + 1} ${x + 22} ${y + 8} ${x + 36} ${y + 14}C${x + 28} ${y + 13} ${x + 22} ${y + 17} ${x + 15} ${y + 14}C${x + 9} ${y + 18} ${x + 1} ${y + 13} ${x - 6} ${y + 17}C${x - 13} ${y + 13} ${x - 22} ${y + 16} ${x - 34} ${y + 10}Z"/>`).join('')}</g>`);
    L1.push(`<rect x="-1200" y="130" width="3600" height="110" fill="url(#gHaze)"/></g>`);
    L2.push(star(s));
    const t = town();
    L3.push(`<path fill="url(#gFar2)" d="M-1200 216C-1000 204 -800 218 -600 214C-400 210 -200 226 0 224C100 208 200 214 300 220C400 226 480 210 560 204C640 198 700 210 760 214C820 208 900 203 980 205C1060 207 1120 197 1200 199C1300 201 1450 214 1600 210C1800 205 2100 220 2400 214V320H-1200Z"/>`);
    L3.push(t.walls);
    L3.push(`<use href="#cypress" transform="${at(1038, 226, .55)}"/><use href="#cypress" transform="${at(1052, 228, .7)}"/><use href="#cypress" transform="${at(842, 214, .5)}"/>`);
    const mid = 'M-1200 246C-1000 232 -800 252 -600 244C-400 236 -200 262 0 250C60 236 140 206 230 202C300 199 350 216 420 212C470 209 500 236 540 250C565 257 585 255 600 255C630 255 680 256 720 254C800 250 880 232 980 226C1060 222 1130 230 1200 228C1300 226 1400 238 1500 242C1700 248 1900 230 2100 234C2250 237 2350 244 2400 242';
    L3.push(`<path fill="url(#gSnow)" d="${mid}V320H-1200Z"/><path d="${mid}" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width="1.4"/>`);
    L3.push(`<path fill="#7b97b8" opacity=".12" d="M230 202C300 199 350 216 420 212C470 209 500 236 540 250L540 270C470 250 380 236 230 214Z"/>`);
    L3.push(road(MJ) + road(MG));
    L3.push(`<use href="#olive" transform="${at(372, 215, .85)}"/><use href="#fir" transform="${at(338, 209, .6)}"/><use href="#fir" transform="${at(1110, 230, .75)}"/><use href="#fir" transform="${at(930, 230, .55)}"/>`);
    // A wide screen shows the hills beyond the middle of the scene: firs, cypresses and olive trees on them.
    L3.push([[-420, 243, .7], [-140, 256, .8], [-60, 252, .95], [1290, 230, .85], [1370, 236, 1], [1620, 246, .75]].map(([x, y, k]) => `<use href="#fir" transform="${at(x, y, k)}"/>`).join('')
        + [[-250, 249, .6], [-232, 250, .45], [1480, 242, .62], [1498, 243, .48]].map(([x, y, k]) => `<use href="#cypress" transform="${at(x, y, k)}"/>`).join('')
        + [[-700, 247, .8], [1850, 236, .8]].map(([x, y, k]) => `<use href="#olive" transform="${at(x, y, k)}"/>`).join('') + '</g>');
    // The live layer: window lights, the field, the stable and every figure.
    L4.push(t.glows, `<ellipse cx="600" cy="257" rx="150" ry="6" class="o_xs_shadow"/>`);
    if (s.eve) L4.push(`<circle cx="610" cy="232" r="200" fill="url(#gGlow)" opacity=".35"/>`);
    [[160,212,.8,false],[194,207,.8,true],[288,205,.78,false],[314,207,.8,true]].forEach(([x,y,k,fl],i) => { if (!(s.christmas && i === 2)) L4.push(sheep(x, y, k, fl)); });
    if (!s.christmas) L4.push(shepLamb(232, 204, .78) + shepCrook(262, 204, .78, true));
    if (s.eve && !s.christmas) L4.push(angel(224, 112, .85));
    L4.push(stable(s));
    if (s.christmas) L4.push(angel(428, 86, .74));
    if (s.eve) {
        const rays = Array.from({ length: 9 }, (_, i) => { const x = 590 + i * 5.5; return `<path d="M600 84L${f1(x - 2.6)} 226H${f1(x + 2.6)}Z"/>`; }).join('');
        L4.push(`<g fill="url(#gRay)" opacity=".42">${rays}</g>`);
    }
    // Mary and Joseph come over the crest and down the road (until Christmas Eve).
    if (!s.eve) {
        const [x, y] = along(MJ, s.journey), k = 0.55 + 0.45 * s.journey;
        L4.push(`<g transform="${at(x, y, k)}"><use href="#donkeyFBody"/>${an('walknod', 3.4, 14, -29, '<use href="#donkeyFHead"/>')}${an('breathe', 5, 0, -35, '<use href="#maryRide"/>')}<path d="M31-37C34-40 36-43 38-46" stroke="#5a4028" stroke-width=".7" fill="none"/><g transform="translate(44 1)">${an('stand', 6.5, 0, 0, '<use href="#joseph"/>')}</g></g>`);
    }
    // The shepherds at the crib.
    if (s.christmas) L4.push(sheep(416, 252, .9) + shepLamb(440, 254, .95) + shepCrook(464, 254, .95));
    // The Magi come over the eastern ridge; the camels nod as they walk and the kings sway in the saddle.
    if (s.christmas && !s.epiphany) {
        [2, 1, 0].forEach((i) => {
            const tt = s.magi - i * 0.22, [x, y] = along(MG, tt), k = (0.6 + 0.4 * Math.max(0, Math.min(1, tt))) * (1 - i * 0.02);
            L4.push(`<g transform="${at(x, y, k, true)}"><use href="#camelBody"/>${an('walknod', 4.2, 13, -47, '<use href="#camelHead"/>')}${an('ride', 5.5, 0, -58, king(i, false))}</g>`);
        });
    }
    // On Epiphany the kings kneel at the crib with their gifts; the camels rest behind them.
    if (s.epiphany) {
        [.58, .34, .1].forEach((tt, i) => { const [x, y] = along(MG, tt); L4.push(`<g transform="${at(x + 30, y, .82 - i * .04, true)}"><use href="#camelBody"/>${an('nod', 11, 13, -47, '<use href="#camelHead"/>')}</g>`); });
        [[784,255],[756,255],[728,255]].forEach(([x, y], j) => { const i = 2 - j; L4.push(`<g transform="${at(x, y, .95, true)}">${an('bow', 8.5, 0, 0, king(i, true))}</g>`); });
    }
    // The foreground drift with sparkles in the snow, and two large firs on the right.
    L5.push(`<path fill="url(#gSnowF)" filter="url(#grain)" d="M-1200 298C-900 290 -500 304 -200 300C-100 299 -40 299 0 300C150 290 300 294 450 302C600 310 760 298 900 296C1040 294 1120 300 1200 296C1400 292 1700 302 2000 298C2200 296 2300 300 2400 298V320H-1200Z"/>`);
    seed = 5;
    let sp = '';
    for (let i = 0; i < 90; i++) sp += `<use href="#sparkle" transform="${at(rnd() * 3600 - 1200, 262 + rnd() * 54, .5 + rnd() * .7)}" opacity="${(.4 + rnd() * .5).toFixed(2)}"/>`;
    L5.push(sp);
    L5.push(`<use href="#fir" transform="${at(1128, 306, 1.3)}"/><use href="#fir" transform="${at(1176, 314, 1.75)}"/><use href="#fir" transform="${at(1330, 310, 1.4)}"/><use href="#fir" transform="${at(1720, 312, 1.6)}"/>`);
    return [L1, L2, L3, L4, L5].map((l) => l.join(''));
}

// ---- The Advent candles: four candles and the Christ candle in gilded altar candlesticks. ----
function paintCandlesMarkup(s) {
    const C = [
        { x: 30, col: 'cV', days: s.candles[0] }, { x: 75, col: 'cV', days: s.candles[1] },
        { x: 120, col: 'cW', days: s.christCandle, christ: true },
        { x: 165, col: 'cR', days: s.candles[2] }, { x: 210, col: 'cV', days: s.candles[3] },
    ];
    const base = 164;
    const defs = `<defs>
        ${cyl('cV', '#36195a', '#7448ad', '#a07ad6', '#331756')}${cyl('cR', '#8e3f66', '#e294bb', '#f8cfe2', '#843a5f')}${cyl('cW', '#bdb29c', '#f4efe3', '#ffffff', '#b2a78f')}
        ${cyl('gGoldC', '#5e4012', '#d3a848', '#fff1bc', '#6e4c16')}
        ${lin('gGoldD', [[0, '#7a5418'], [.28, '#e3bf63'], [.45, '#fff0b3'], [.62, '#c99a3a'], [1, '#83591b']], 'x1="0" y1="0" x2="1" y2="1"')}
        ${rad('fGlow', [[0, '#fff1c0', .95], [.35, '#ffd673', .4], [1, '#ffcf66', 0]])}
        ${lin('fBody', [[0, '#ff9a2a'], [.45, '#ffcf55'], [.8, '#fff6d6'], [1, '#9db8ff', .7]], V)}
    </defs>`;
    const stick = (x, h) => {
        const b = base;
        return `<ellipse cx="${x}" cy="${b + 1.6}" rx="19" ry="2.6" fill="#000" opacity=".18"/>
            <path fill="url(#gGoldC)" d="M${x - 16} ${b}C${x - 16} ${b - 4} ${x - 10} ${b - 6} ${x - 5} ${b - 10}H${x + 5}C${x + 10} ${b - 6} ${x + 16} ${b - 4} ${x + 16} ${b}Z"/>
            <rect x="${x - 17}" y="${b - 1.6}" width="34" height="2.6" rx="1.2" fill="url(#gGoldC)"/>
            <path fill="url(#gGoldC)" d="M${x - 2.4} ${b - 10}H${x + 2.4}L${x + 1.8} ${b - h + 6}H${x - 1.8}Z"/>
            <ellipse cx="${x}" cy="${b - 12}" rx="5.2" ry="2.6" fill="url(#gGoldC)"/>
            <ellipse cx="${x}" cy="${b - h * .5}" rx="6.8" ry="4.8" fill="url(#gGoldC)"/><circle cx="${x}" cy="${b - h * .5}" r="1.5" fill="#b3202b"/><circle cx="${x - .5}" cy="${b - h * .5 - .5}" r=".5" fill="#fff" opacity=".8"/>
            <ellipse cx="${x}" cy="${b - h + 9}" rx="4.2" ry="2.2" fill="url(#gGoldC)"/>
            <path fill="url(#gGoldC)" d="M${x - 11} ${b - h + 2}C${x - 8} ${b - h + 5.5} ${x + 8} ${b - h + 5.5} ${x + 11} ${b - h + 2}L${x + 5} ${b - h + 7}H${x - 5}Z"/>
            <ellipse cx="${x}" cy="${b - h + 2}" rx="11" ry="2.6" fill="url(#gGoldD)"/>`;
    };
    const candle = (c, i) => {
        const sh = c.christ ? 62 : 52, full = c.christ ? 58 : 46, lit = c.days >= 0;
        const h = lit ? Math.max(18, full - 1.1 * c.days) : full, bot = base - sh + 2, top = bot - h;
        let g = `<rect x="${c.x - 5.6}" y="${top}" width="11.2" height="${h}" fill="url(#${c.col})"/>
            <ellipse cx="${c.x}" cy="${top}" rx="5.6" ry="1.7" fill="url(#${c.col})"/><ellipse cx="${c.x + .4}" cy="${top + .2}" rx="3.8" ry="1" fill="#000" opacity=".12"/>`;
        if (c.christ) g += `<path fill="url(#gGoldD)" d="M${c.x - .8} ${top + 12}h1.6v4h3.4v1.6h-3.4v7h-1.6v-7h-3.4v-1.6h3.4z"/>`;
        if (lit) g += `<path fill="url(#${c.col})" opacity=".95" d="M${c.x + 2.2} ${top}C${c.x + 3} ${top + 3} ${c.x + 3.4} ${top + 6} ${c.x + 3} ${top + 8.4}C${c.x + 2.6} ${top + 9.6} ${c.x + 1.6} ${top + 9.6} ${c.x + 1.4} ${top + 8.4}C${c.x + 1.2} ${top + 5} ${c.x + 1} ${top + 2} ${c.x + .6} ${top}Z"/>`;
        g += `<path d="M${c.x} ${top}C${c.x - .4} ${top - 2} ${c.x + .6} ${top - 3} ${c.x + .2} ${top - 4.4}" stroke="#2a2420" stroke-width="1" fill="none"/>`;
        if (lit) g += `<circle cx="${c.x}" cy="${top - 11}" r="22" fill="url(#fGlow)"/><g transform="translate(${c.x} ${top - 3})"><g class="o_xs_flame" style="animation-delay:${-i * .41}s"><path fill="url(#fBody)" d="M0-17C4.6-10 5-4 0 0C-5-4-4.6-10 0-17Z"/><path fill="#fffbea" d="M0-9.6C2.2-6 2.2-3 0-1.4C-2.2-3-2.2-6 0-9.6Z"/></g></g>`;
        return g;
    };
    return defs + C.map((c) => stick(c.x, c.christ ? 62 : 52)).join('') + C.map(candle).join('');
}

const scoped = (markup) => markup.replace(/(\bid="|href="#|url\(#)/g, "$1oxs_");

/** The five layers of the scene, from the back to the front. */
export function paintScene(season) {
    return paintLayers(season).map(scoped);
}

/** The four Advent candles and the Christ candle. */
export function paintCandles(season) {
    return scoped(paintCandlesMarkup(season));
}
