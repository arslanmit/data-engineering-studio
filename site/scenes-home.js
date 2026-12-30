// The first picture of the studio: three deliveries set off, two sales arrive.
import deliveries from './fixture.js';
import {t} from './languages.js';
import {bead, box, line, money, text} from './scene-kit.js';

const TONES = {A: 'ok', B: 'twin'};

/** Which deliveries share a slot when this rule recognises a repeat. "own": the learner has named the deliveries that count. */
export function slots(rule, rows = deliveries, own = []) {
  const found = new Map();
  rows.forEach((row, index) => {
    if (rule === 'own' && !own.includes(index)) return;
    const key = {all: index, own: index, id: row.transaction_id, amount: row.cents}[rule];
    if (!found.has(key)) found.set(key, {key, first: row, members: []});
    found.get(key).members.push(index);
  });
  return [...found.values()];
}

const TRUTH = slots('id').reduce((sum, group) => sum + group.first.cents, 0);
/** What the report shows after some deliveries, and which IDs it counts twice or not at all. */
function count({rule, step, own}) {
  const counted = slots(rule, deliveries, own).filter(group => group.members[0] < step), ids = counted.map(group => group.first.transaction_id);
  return {earned: counted.reduce((sum, group) => sum + group.first.cents, 0), twice: ids.filter((id, at) => ids.indexOf(id) < at),
    missing: [...new Set(deliveries.map(row => row.transaction_id))].filter(id => !ids.includes(id))};
}

const receipts = {
  id: 'receipts', source: 'simulation',
  ask: t(`Two players bought the same game for ${'$4.99'}. One confirmation arrived twice. How much did the studio really earn?`,
    'Zwei Spieler haben dasselbe Spiel für 4,99\u00a0$ gekauft. Eine Bestätigung kam zweimal an. Wie viel hat das Studio wirklich verdient?',
    'İki oyuncu aynı oyunu 4,99\u00a0$’a aldı. Onaylardan biri iki kez ulaştı. Stüdyo gerçekte kaç dolar kazandı?'),
  choices: [t('$14.97', '14,97\u00a0$', '14,97\u00a0$'), t('$9.98', '9,98\u00a0$', '9,98\u00a0$'), t('$4.99', '4,99\u00a0$', '4,99\u00a0$')], right: 1,
  covered: t('Three deliveries wait in front of the report.', 'Drei Zustellungen warten vor dem Bericht.', 'Üç teslimat raporun önünde bekliyor.'),
  start: {rule: 'id', step: 0}, after: {rule: 'id'}, play: {key: 'step', from: 0, to: deliveries.length, pace: 850},
  controls: [
    {kind: 'slide', key: 'step', label: t('Delivery', 'Zustellung', 'Teslimat'), min: 0, max: deliveries.length},
    {kind: 'pick', key: 'rule', label: t('A sale is', 'Ein Verkauf ist', 'Bir satış demek'), options: [['all', t('every delivery', 'jede Zustellung', 'her teslimat')], ['id', t('every ID', 'jede ID', 'her kimlik')], ['amount', t('every amount', 'jeder Betrag', 'her tutar')]]},
  ],
  draw({rule, step, own = []}, {small, width, open}) {
    // Before the guess the number of places would be the answer.
    const groups = open ? slots(rule, deliveries, own) : [], room = small ? 74 : 108, gap = small ? 8 : 14, left = small ? 0 : 128, top = small ? 92 : 34, high = 96;
    const waiting = index => small ? [22 + index * 56, 40] : [36, 48 + index * 46], slotX = index => left + index * (room + gap);
    let svg = text(0, 14, t('Arriving', 'Kommt an', 'Gelenler'), 'b') + (small ? '' : text(left, 14, t('Counted as sales', 'Als Verkauf gezählt', 'Satış sayılanlar'), 'b'));
    if (small) svg += text(0, 84, t('Counted as sales', 'Als Verkauf gezählt', 'Satış sayılanlar'), 'b');
    const {earned, twice} = count({rule, step, own});
    if (!open) svg += box(left, top, 3 * room + 2 * gap, high, 'free', 12) + text(left + (3 * room + 2 * gap) / 2, top + high / 2 + 6, '?', 'l', 'middle');
    groups.forEach((group, index) => {
      const x = slotX(index), name = group.first.transaction_id;
      svg += box(x, top, room, high, group.members[0] < step ? 'good' : 'free', 12) + text(x + room / 2, top + high - 11, rule === 'id' ? 'ID ' + group.key : rule === 'own' ? 'ID ' + name : rule === 'amount' ? money(group.key) : `${index + 1}.`, 's', 'middle');
    });
    deliveries.forEach((row, index) => {
      const slot = groups.findIndex(group => group.members.includes(index)), [wx, wy] = waiting(index), r = small ? 14 : 17;
      if (slot < 0) {
        // The learner has left this delivery out, or nobody has decided yet.
        const out = open && index < step;
        svg += bead('delivery' + index, wx, wy, row.transaction_id, out ? 'ghost' : TONES[row.transaction_id], {r});
        if (!small) svg += text(wx + 26, wy + 5, out ? t('left out', 'zählt nicht', 'dışarıda') : money(row.cents), 's');
        return;
      }
      const inside = groups[slot].members.indexOf(index), again = inside > 0;
      const swallowed = again && rule === 'amount' && row.transaction_id !== groups[slot].first.transaction_id || rule === 'own' && deliveries.some((other, at) => at < index && own.includes(at) && other.transaction_id === row.transaction_id);
      const counted = index < step;
      const x = counted ? slotX(slot) + room / 2 + (again ? (small ? 17 : 26) : groups[slot].members.length > 1 && step > groups[slot].members[1] ? -(small ? 14 : 20) : 0) : wx;
      // Two repeats stand below each other. The one that gets lost by mistake must not hide behind the other.
      const y = !counted ? wy : !again ? top + 40 : groups[slot].members.length > 2 ? top + (inside === 1 ? 24 : 56) : top + 32;
      svg += bead('delivery' + index, x, y, row.transaction_id, counted && again ? 'ghost' : TONES[row.transaction_id], {r: counted && again ? r - 3 : r, mark: swallowed && counted ? 'stop' : undefined});
      if (!small && !counted) svg += text(wx + 26, wy + 5, money(row.cents), 's');
    });
    const scale = (small ? 84 : 106) / 1497, base = small ? top + high : 142, mx = small ? 262 : 540, wide = small ? 40 : 52;
    svg += line(`M${mx - 8} ${base}H${mx + wide + 8}`, 'ink') + box(mx, base - earned * scale, wide, earned * scale, earned > TRUTH || twice.length ? 'stop' : step === deliveries.length && earned < TRUTH ? 'wait' : 'ok', 5) +
      text(mx + wide / 2, base + 19, open ? money(earned) : '?', 'b', 'middle');
    if (open) svg += line(`M${mx - 10} ${base - TRUTH * scale}H${mx + wide + 10}`, 'ink dash') + (small ? '' : text(mx - 14, base - TRUTH * scale + 5, t('true', 'echt', 'gerçek'), 's', 'end'));
    const names = own.map(index => deliveries[index].transaction_id).join(', '), choice = rule === 'own' ? t(`Your choice: ${names || 'nothing'}. `, `Deine Wahl: ${names || 'nichts'}. `, `Seçimin: ${names || 'yok'}. `) : t('', '', '');
    return {svg, height: Math.max(base + 28, small ? 0 : 160), label: t(`${choice.en}${step} of ${deliveries.length} deliveries have arrived. The report shows ${money(earned)}. The true revenue is ${money(TRUTH)}.`,
      `${choice.de}Angekommen: ${step} von ${deliveries.length} Zustellungen. Der Bericht zeigt ${money(earned)}. Der wahre Umsatz ist ${money(TRUTH)}.`,
      `${choice.tr}${deliveries.length} teslimattan ${step} tanesi ulaştı. Rapor ${money(earned)} gösteriyor. Gerçek gelir ${money(TRUTH)}.`)};
  },
  tell({rule, step, own}) {
    const {earned, twice, missing} = count({rule, step, own}), price = money(deliveries[0].cents);
    if (step < deliveries.length) return t(`${step} of ${deliveries.length} deliveries so far. The report shows ${money(earned)}.`, `Bisher ${step} von ${deliveries.length} Zustellungen. Der Bericht zeigt ${money(earned)}.`, `Şimdilik ${deliveries.length} teslimattan ${step} tanesi geldi. Rapor ${money(earned)} gösteriyor.`);
    return {
      id: t('A third delivery came, but its ID was already there. Same ID, same sale: the money counts once.', 'Eine dritte Zustellung kam an, aber ihre ID war schon da. Gleiche ID, gleicher Verkauf: Das Geld zählt einmal.', 'Üçüncü teslimat geldi, ama kimliği zaten vardı. Aynı kimlik aynı satıştır: para bir kez sayılır.'),
      all: t(`Every delivery counts here, and the report shows ${price} that nobody paid.`, `Hier zählt jede Zustellung, und der Bericht zeigt ${price}, die niemand bezahlt hat.`, `Burada her teslimat sayılıyor ve rapor kimsenin ödemediği ${price} fazlasını gösteriyor.`),
      amount: t('Here the amount decides. Player B paid the same price, so the second sale disappears.', 'Hier entscheidet der Betrag. Spieler B hat denselben Preis bezahlt, darum verschwindet der zweite Verkauf.', 'Burada tutara bakılıyor. B aynı fiyatı ödediği için ikinci satış kayboluyor.'),
      own: twice.length && missing.length ? t(`The total looks right, but ${twice[0]} counts twice and ${missing[0]} is missing.`, `Die Summe sieht richtig aus, aber ${twice[0]} zählt doppelt und ${missing[0]} fehlt.`, `Toplam doğru görünüyor, ama ${twice[0]} iki kez sayılıyor ve ${missing[0]} eksik.`)
        : twice.length ? t(`${twice[0]} counts twice, and the report shows ${price} that nobody paid.`, `${twice[0]} zählt doppelt, und der Bericht zeigt ${price}, die niemand bezahlt hat.`, `${twice[0]} iki kez sayılıyor ve rapor kimsenin ödemediği ${price} fazlasını gösteriyor.`)
          : missing.length > 1 ? t('No delivery counts, so the report shows no revenue at all.', 'Keine Zustellung zählt, darum zeigt der Bericht überhaupt keinen Umsatz.', 'Hiçbir teslimat sayılmıyor, rapor hiç gelir göstermiyor.')
            : missing.length ? t(`${missing[0]} is missing, and its ${price} with it.`, `${missing[0]} fehlt, und damit auch ${price}.`, `${missing[0]} eksik, onunla birlikte ${price} da.`)
              : t('One delivery for each ID. The report shows what the players really paid.', 'Eine Zustellung für jede ID. Der Bericht zeigt, was die Spieler wirklich bezahlt haben.', 'Her kimlik için bir teslimat. Rapor, oyuncuların gerçekten ödediğini gösteriyor.'),
    }[rule];
  },
};

export const scenes = {receipts};
