// Small drawings that say what a station does to the data. Each one shows an action, none is an ornament.
// Colours come from the CSS classes of studio-look.css, so that every page draws alike.
export const node = (name, attributes = {}, inside = '') =>
  `<${name}${Object.entries(attributes).map(([key, value]) => ` ${key}="${value}"`).join('')}>${inside}</${name}>`;

const dot = (x, y, tone, r = 6) => node('circle', {cx: x, cy: y, r, class: 'b-' + tone});
const line = (d, tone = 'soft') => node('path', {d, class: 'l-' + tone});
const box = (x, y, width, height, tone, rx = 4) => node('rect', {x, y, width, height, rx, class: 'b-' + tone});

/** Each drawing fills a field of 96 by 72. */
const drawings = {
  // Three events reach a gate. The broken one stays outside.
  capture: () => dot(16, 22, 'ok') + dot(30, 38, 'twin') + dot(14, 50, 'ok') + line('M50 8V64', 'gate') +
    dot(74, 24, 'ok') + dot(82, 42, 'twin') + line('M38 56l9 9m0-9l-9 9', 'stop'),
  // Three lanes. The upper one is crowded, the others have room.
  move: () => [14, 36, 58].map((y, lane) => box(8, y - 8, 80, 16, 'field', 8) +
    [0, 1, 2, 3, 4].slice(0, [5, 1, 2][lane]).map(place => dot(78 - place * 15, y, lane ? 'ok' : 'wait', 5)).join('')).join(''),
  // Six hours. One is a hole.
  store: () => [0, 1, 2, 3, 4, 5].map(hour => box(9 + hour % 3 * 28, 8 + (hour > 2 ? 30 : 0), 23, 25, hour === 4 ? 'hole' : 'ok')).join(''),
  // Three deliveries become two sales.
  model: () => line('M22 14L52 24M22 36L52 48M22 58L52 26') + dot(16, 14, 'ok') + dot(16, 36, 'twin') + dot(16, 58, 'ok') +
    box(54, 16, 34, 16, 'ok') + box(54, 42, 34, 16, 'twin'),
  // Checks in a row open the way to one number.
  decide: () => [14, 36, 58].map(y => line(`M8 ${y}l6 6 11-13`, 'ok')).join('') + line('M32 14L48 34M32 36H48M32 58L48 38') +
    box(50, 20, 38, 32, 'sun', 8) + line('M60 45V38M69 45V31M78 45V26', 'ink'),
  // A new box goes up, the old one stays ready.
  ship: () => box(12, 40, 30, 24, 'field') + box(54, 40, 30, 24, 'ok') + line('M69 32V8m-10 10L69 8l10 10', 'ink') + line('M20 52h14', 'soft'),
  // A plan of boxes and arrows.
  design: () => line('M34 22H60M34 26L60 50') + box(8, 10, 26, 24, 'ok', 6) + box(60, 8, 28, 24, 'field', 6) + box(60, 42, 28, 24, 'field', 6) +
    line('M12 62l14-14 5 5-14 14-7 2z', 'ink'),
};

export const art = station => node('svg', {viewBox: '0 0 96 72', class: 'art', 'aria-hidden': 'true', focusable: 'false'}, drawings[station]());

/** The kind of a stop as a sign, so that nobody has to tell stops apart by colour. */
const signs = {
  lesson: 'M4 5c3-1 6-1 8 1 2-2 5-2 8-1v13c-3-1-6-1-8 1-2-2-5-2-8-1zM12 6v13',
  mission: 'M6 21V4m0 1c4-3 7 3 12 0v9c-5 3-8-3-12 0',
  lab: 'M9 3h6M10 3v6L5 18c-1 2 0 3 2 3h10c2 0 3-1 2-3l-5-9V3M8 15h8',
};
export const sign = kind => node('svg', {viewBox: '0 0 24 24', class: 'sign', 'aria-hidden': 'true', focusable: 'false'}, node('path', {d: signs[kind]}));

/** Evt-042 is the event that travels through the studio. Its face says how the learner is doing. */
export function evt(mood = 'curious', size = 64) {
  const mouth = {curious: 'M26 41q6 3 12 0', happy: 'M23 38q9 11 18 0', surprised: 'M29 41a3 3.5 0 1 0 6 0a3 3.5 0 1 0-6 0'}[mood];
  return node('svg', {viewBox: '0 0 64 64', width: size, height: size, class: 'evt evt-' + mood, 'aria-hidden': 'true', focusable: 'false'},
    node('circle', {cx: 32, cy: 33, r: 25, class: 'evt-body'}) +
    node('circle', {cx: 24, cy: 29, r: 3.4, class: 'evt-eye'}) + node('circle', {cx: 40, cy: 29, r: 3.4, class: 'evt-eye'}) +
    node('path', {d: mouth, class: 'evt-mouth'}));
}
