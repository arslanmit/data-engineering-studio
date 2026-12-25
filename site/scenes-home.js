// The first picture of the studio: three deliveries set off, two sales arrive.
import deliveries from './fixture.js';
import {bead, box, line, text} from './scene-kit.js';
import {language} from './studio-state.js';

const t = (en, tr) => ({en, tr});
const money = cents => language() === 'tr' ? `${(cents / 100).toFixed(2).replace('.', ',')} $` : `$${(cents / 100).toFixed(2)}`;
const TONES = {A: 'ok', B: 'twin'};

/** Which deliveries share a slot when this rule recognises a repeat. */
export function slots(rule, rows = deliveries) {
  const found = new Map();
  rows.forEach((row, index) => {
    const key = {all: index, id: row.transaction_id, amount: row.cents}[rule];
    if (!found.has(key)) found.set(key, {key, first: row, members: []});
    found.get(key).members.push(index);
  });
  return [...found.values()];
}

const receipts = {
  id: 'receipts', source: 'simulation',
  ask: t(`Two players bought the same game for ${'$4.99'}. One confirmation arrived twice. How much did the studio really earn?`,
    'İki oyuncu aynı oyunu 4,99 $’a aldı. Onaylardan biri iki kez ulaştı. Stüdyo gerçekte kaç dolar kazandı?'),
  choices: [t('$14.97', '14,97 $'), t('$9.98', '9,98 $'), t('$4.99', '4,99 $')], right: 1,
  covered: t('Three deliveries wait in front of the report.', 'Üç teslimat raporun önünde bekliyor.'),
  start: {rule: 'id', step: 0}, after: {rule: 'id'}, play: {key: 'step', from: 0, to: deliveries.length, pace: 850},
  controls: [
    {kind: 'slide', key: 'step', label: t('Delivery', 'Teslimat'), min: 0, max: deliveries.length},
    {kind: 'pick', key: 'rule', label: t('A sale is', 'Bir satış demek'), options: [['all', t('every delivery', 'her teslimat')], ['id', t('every ID', 'her kimlik')], ['amount', t('every amount', 'her tutar')]]},
  ],
  draw({rule, step}, {small, width}) {
    const groups = slots(rule), room = small ? 74 : 108, gap = small ? 8 : 14, left = small ? 0 : 128, top = small ? 92 : 34, high = 96;
    const waiting = index => small ? [22 + index * 56, 40] : [36, 48 + index * 46], slotX = index => left + index * (room + gap);
    let svg = text(0, 14, t('Arriving', 'Gelenler'), 'b') + (small ? '' : text(left, 14, t('Counted as sales', 'Satış sayılanlar'), 'b'));
    if (small) svg += text(0, 84, t('Counted as sales', 'Satış sayılanlar'), 'b');
    let earned = 0;
    groups.forEach((group, index) => {
      const open = group.members[0] < step, x = slotX(index);
      if (open) earned += group.first.cents;
      svg += box(x, top, room, high, open ? 'good' : 'free', 12) + text(x + room / 2, top + high - 11, rule === 'id' ? 'ID ' + group.key : rule === 'amount' ? money(group.key) : `${index + 1}.`, 's', 'middle');
    });
    deliveries.forEach((row, index) => {
      const slot = groups.findIndex(group => group.members.includes(index)), inside = groups[slot].members.indexOf(index), again = inside > 0;
      const swallowed = again && rule === 'amount' && row.transaction_id !== groups[slot].first.transaction_id;
      const counted = index < step, [wx, wy] = waiting(index), r = small ? 14 : 17;
      const x = counted ? slotX(slot) + room / 2 + (again ? (small ? 17 : 26) : groups[slot].members.length > 1 && step > groups[slot].members[1] ? -(small ? 14 : 20) : 0) : wx;
      // Two repeats stand below each other. The one that gets lost by mistake must not hide behind the other.
      const y = !counted ? wy : !again ? top + 40 : groups[slot].members.length > 2 ? top + (inside === 1 ? 24 : 56) : top + 32;
      svg += bead('delivery' + index, x, y, row.transaction_id, counted && again ? 'ghost' : TONES[row.transaction_id], {r: counted && again ? r - 3 : r, mark: swallowed && counted ? 'stop' : undefined});
      if (!small && !counted) svg += text(wx + 26, wy + 5, money(row.cents), 's');
    });
    const truth = 998, scale = (small ? 84 : 106) / 1497, base = small ? top + high : 142, mx = small ? 262 : 540, wide = small ? 40 : 52;
    svg += line(`M${mx - 8} ${base}H${mx + wide + 8}`, 'ink') + box(mx, base - earned * scale, wide, earned * scale, earned > truth ? 'stop' : step === deliveries.length && earned < truth ? 'wait' : 'ok', 5) +
      line(`M${mx - 10} ${base - truth * scale}H${mx + wide + 10}`, 'ink dash') + text(mx + wide / 2, base + 19, money(earned), 'b', 'middle') + (small ? '' : text(mx - 14, base - truth * scale + 5, t('true', 'gerçek'), 's', 'end'));
    return {svg, height: Math.max(base + 28, small ? 0 : 160), label: t(`${step} of ${deliveries.length} deliveries have arrived. The report shows ${money(earned)}. The true revenue is ${money(truth)}.`,
      `${deliveries.length} teslimattan ${step} tanesi ulaştı. Rapor ${money(earned)} gösteriyor. Gerçek gelir ${money(truth)}.`)};
  },
  tell: ({rule}) => ({
    id: t('A third delivery came, but its ID was already there. Same ID, same sale: the money counts once.', 'Üçüncü teslimat geldi, ama kimliği zaten vardı. Aynı kimlik aynı satıştır: para bir kez sayılır.'),
    all: t('Every delivery counts here, and the report shows $4.99 that nobody paid.', 'Burada her teslimat sayılıyor ve rapor kimsenin ödemediği 4,99 $’ı gösteriyor.'),
    amount: t('Here the amount decides. Player B paid the same price, so the second sale disappears.', 'Burada tutara bakılıyor. B aynı fiyatı ödediği için ikinci satış kayboluyor.'),
  })[rule],
};

export const scenes = {receipts};
