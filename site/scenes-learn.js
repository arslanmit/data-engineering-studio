// The pictures of the Academy and of the Mission Lab. Each one asks first and draws the project's own numbers.
// The numbers come from mission-fixtures.js, which scripts/public_missions.py writes with the Python pipeline.
import fixtures from './mission-fixtures.js';
import {lessons} from './curriculum.js';
import {amount, arrow, bead, box, flag, lamp, line, lines, money, place, text, within} from './scene-kit.js';
import {language} from './studio-state.js';

const t = (en, tr) => ({en, tr});
export const share = (value, digits = 0) => language() === 'tr' ? `%${value.toFixed(digits).replace('.', ',')}` : `${value.toFixed(digits)}%`;
const sum = values => values.reduce((total, value) => total + value, 0);

/* ---------- Queues: lesson stream, lesson terraform, mission traffic ---------- */

const EVENTS_PER_DOT = 15;
const trafficCase = ({workers, routing}) => fixtures.traffic[`${workers} workers · ${routing}`];

function queues(report, second, {small}) {
  // Second 0 is the moment before the rush. The local Studio stands there until somebody runs the choice.
  const lags = report.timeline[second - 1]?.partition_lag ?? [0, 0, 0, 0], loads = report.busy[second - 1] ?? report.assignments.map(() => 0);
  const place = small ? {first: 40, gap: 62, x: 0, width: 206, height: 28, step: 6.7, r: 2.9, split: 5.4, worker: 234, room: 96, bar: 42}
    : {first: 28, gap: 54, x: 104, width: 372, height: 32, step: 12.2, r: 4.8, split: 6.8, worker: 520, room: 120, bar: 56};
  const row = index => place.first + index * place.gap, end = place.x + place.width;
  let svg = '';
  lags.forEach((lag, partition) => {
    const y = row(partition), owner = report.assignments.findIndex(owned => owned.includes(partition));
    const wait = lag ? t(`${lag} waiting`, `${lag} bekliyor`) : t('empty', 'boş');
    svg += line(`M${end} ${y}L${place.worker} ${row(owner)}`) + box(place.x, y - place.height / 2, place.width, place.height, 'field', 9);
    svg += text(0, small ? y - 21 : y - 3, t(`Partition ${partition}`, `Bölüm ${partition}`), 'b') + text(small ? end : 0, small ? y - 21 : y + 14, wait, lag ? 's wait' : 's', small ? 'end' : 'start');
    for (let index = 0; index < Math.ceil(lag / EVENTS_PER_DOT); index++) {
      svg += `<circle class="b-wait" cx="${(end - place.step * .66 - (index >> 1) * place.step).toFixed(1)}" cy="${y + (index % 2 ? place.split : -place.split)}" r="${place.r}"/>`;
    }
  });
  for (let worker = 0; worker < 4; worker++) {
    const y = row(worker), x = place.worker, load = loads[worker];
    if (load === undefined) {
      svg += box(x, y - 21, place.room, 42, 'free', 9);
      continue;
    }
    svg += box(x, y - 21, place.room, 42, 'card', 9) + text(x + 9, y - 4, t(`Worker ${worker + 1}`, `İşleyici ${worker + 1}`), 'b') +
      box(x + 9, y + 6, place.bar, 8, 'rest', 4) + box(x + 9, y + 6, Math.max(3, load * place.bar / 100), 8, 'ok', 4) +
      text(x + place.room - 7, y + 14, t(`${load}%`, `%${load}`), 's', 'end');
  }
  const words = lags.map((lag, partition) => `${partition}: ${lag}`).join(', '), busy = loads.map(load => share(load)).join(', ');
  return {svg, height: row(3) + 32, label: t(`Second ${second}. Waiting events by partition: ${words}. Load of the workers: ${busy}.`,
    `${second}. saniye. Bölümlere göre bekleyen olay: ${words}. İşleyicilerin doluluğu: ${busy}.`)};
}

const seconds = {kind: 'slide', key: 'second', label: t('Second', 'Saniye'), min: 1, max: 12};
const clock = {key: 'second', from: 1, to: 12, pace: 380};

/** The sentence tells how it ends. While the slider stands somewhere else, it says so. */
function during(report, second, told) {
  const lag = report.timeline[second - 1]?.lag ?? 0;
  return second === report.timeline.at(-1).second ? told : t(`Second ${second}: ${amount(lag, 'event')} waiting. ${told.en}`, `${second}. saniye: ${lag} olay bekliyor. ${told.tr}`);
}

const tellQueues = ({workers, routing, second = 12}) => during(trafficCase({workers, routing}), second, tellEnd(trafficCase({workers, routing}), workers, routing));

function tellEnd(report, workers, routing) {
  const others = report.busy[5].slice(1), rest = Math.max(0, ...others);
  if (!report.peak_lag) return t(`No queue at all. But four workers cost ${report.cost_units} units, and the budget is 36.`,
    `Kuyruk hiç oluşmuyor. Ama dört işleyici ${report.cost_units} birim tutuyor, bütçe 36.`);
  if (report.drain_second) return t(`The queue is empty at second ${report.drain_second}. Every worker gets its share.`,
    `Kuyruk ${report.drain_second}. saniyede boş. Her işleyici payını alıyor.`);
  if (workers === 1) return routing === 'skewed'
    ? t(`At the end ${report.final_lag} events still wait, all in one partition. Switch to balanced: the total stays the same, the picture does not.`,
      `Sonunda ${report.final_lag} olay hâlâ bekliyor, hepsi tek bölümde. Dengeliye geç: toplam aynı kalır, resim değişir.`)
    : t(`At the end ${report.final_lag} events still wait, spread over four partitions. Switch to skewed: the total stays the same, the picture does not.`,
      `Sonunda ${report.final_lag} olay hâlâ bekliyor, dört bölüme dağılmış. Dengesize geç: toplam aynı kalır, resim değişir.`);
  const shared = workers === 3 ? t(' Worker 1 also keeps partition 3.', ' 1. işleyici ayrıca bölüm 3’ü de okuyor.') : t('', '');
  const idle = workers === 2 ? t(`The other one is ${share(rest)} busy, even in the rush.`, `Diğeri yoğun anda bile ${share(rest)} dolu.`)
    : t(`The others are ${share(rest)} busy at most, even in the rush.`, `Diğerleri yoğun anda bile en çok ${share(rest)} dolu.`);
  return t(`At the end ${report.final_lag} events still wait. Three of four events go to partition 0, and only one worker may read it.${shared.en} ${idle.en}`,
    `Sonunda ${report.final_lag} olay hâlâ bekliyor. Dört olaydan üçü bölüm 0’a gidiyor ve onu yalnızca bir işleyici okuyabiliyor.${shared.tr} ${idle.tr}`);
}

const lanes = {
  id: 'lanes', source: 'simulation', note: t(`One dot stands for ${EVENTS_PER_DOT} events`, `Bir nokta ${EVENTS_PER_DOT} olay demektir`),
  ask: t('Two workers cannot keep up. What happens to the queue if you add a third one?', 'İki işleyici yetişemiyor. Üçüncüyü eklersen kuyruğa ne olur?'),
  choices: [t('It drains', 'Boşalır'), t('It shrinks to half', 'Yarıya iner'), t('It gets no shorter', 'Kısalmaz')], right: 2,
  start: {workers: 2, routing: 'skewed', second: 12}, after: {workers: 3, routing: 'skewed'}, play: clock,
  controls: [seconds],
  fromLab: lab => ({workers: Number(lab.workers ?? 1), routing: lab.route ?? 'skewed'}),
  toLab: state => ({workers: String(state.workers), route: state.routing}),
  draw: (state, view) => queues(trafficCase(state), state.second, view),
  tell: tellQueues,
};

const budget = {
  id: 'budget', source: 'simulation', note: lanes.note,
  ask: t('The queue has to be empty by second 10, for at most 36 units. Which is the cheapest plan that works?',
    'Kuyruk en geç 10. saniyede boşalmalı, maliyet 36 birimi aşmamalı. İşe yarayan en ucuz plan hangisi?'),
  choices: [t('1 worker, 12 units', '1 işleyici, 12 birim'), t('2 workers, 24 units', '2 işleyici, 24 birim'), t('3 workers, 36 units', '3 işleyici, 36 birim')], right: 1,
  start: {workers: 1, routing: 'balanced', second: 12}, after: {workers: 2, routing: 'balanced'}, play: clock,
  controls: [seconds], fromLab: lanes.fromLab, toLab: lanes.toLab,
  draw(state, view) {
    const report = trafficCase(state), {svg, height, label} = queues(report, state.second, view);
    const x = view.small ? 0 : 104, width = view.small ? 250 : 372, scale = width / 48, y = height + 26, over = report.cost_units > 36;
    return {height: y + 42, label, svg: svg + text(0, view.small ? y - 9 : y + 11, t('Cost', 'Maliyet'), 'b') + box(x, y, width, 16, 'field', 8) +
      box(x, y, report.cost_units * scale, 16, over ? 'stop' : 'ok', 8) + line(`M${x + 36 * scale} ${y - 7}V${y + 23}`, 'ink') +
      text(x + 36 * scale, y + 34, t('budget 36', 'bütçe 36'), 's', 'middle') + text(x + width + 10, y + 13, String(report.cost_units), over ? 'b stop' : 'b')};
  },
  tell(state) {
    const report = trafficCase(state);
    if (report.passed) {
      const more = trafficCase({workers: 3, routing: 'balanced'}), why = state.workers === 2 && more.drain_second >= report.drain_second
        ? t(` Three workers are no faster and cost ${more.cost_units}.`, ` Üç işleyici daha hızlı değil ve ${more.cost_units} birim tutuyor.`) : t('', '');
      return during(report, state.second, t(`Empty at second ${report.drain_second} for ${report.cost_units} units. Deadline and budget are met.${why.en}`,
        `${report.drain_second}. saniyede boş ve ${report.cost_units} birim. Süre de bütçe de tutuyor.${why.tr}`));
    }
    return tellQueues(state);
  },
};

const parseTraffic = key => ({workers: Number(key[0]), routing: key.split(' · ')[1]});
const traffic = {
  id: 'traffic', source: 'simulation', note: lanes.note,
  ask: t('Three of four events go to partition 0, and it overflows. How many workers can read this one partition?',
    'Dört olaydan üçü bölüm 0’a gidiyor ve bölüm taşıyor. Bu tek bölümü kaç işleyici okuyabilir?'),
  choices: [t('Only one', 'Yalnızca biri'), t('Two', 'İkisi'), t('All four', 'Dördü de')], right: 0,
  start: {case: '1 workers · skewed', second: 12}, after: {case: '4 workers · skewed'}, play: clock, controls: [seconds],
  draw: (state, view) => queues(fixtures.traffic[state.case], state.second, view),
  tell: state => tellQueues({...parseTraffic(state.case), second: state.second}),
};

/* ---------- Gates: lesson scala, mission packets ---------- */

/** A level is a JSON integer from 1 to 999. The lab of the lesson uses this rule too. */
export function readLevel(token) {
  let value;
  try {
    value = JSON.parse(token);
  } catch {
    return {gate: 'json', result: 'Left(invalid_json)'};
  }
  if (/^[1-9][0-9]{0,2}$/.test(token)) return {gate: null, result: `Right(${token})`};
  // JSON has one number type. The contract wants an integer, so 1.0 stops at the type gate like text does.
  return {gate: typeof value === 'number' && /^-?\d+$/.test(token) ? 'range' : 'type', result: 'Left(invalid_level)'};
}

const contract = {
  id: 'contract', source: 'rule',
  ask: t('The level arrives as "6", with quotes. Where does it stop?', 'Seviye "6" diye, tırnak içinde geldi. Nerede durur?'),
  choices: [t('At the type gate', 'Tip kapısında'), t('At the range gate', 'Aralık kapısında'), t('Nowhere, it gets through', 'Hiçbir yerde, geçer')], right: 0,
  covered: t('The token “6” in front of two gates, the type gate and the range gate. The result is covered.', '“6” değeri iki kapının önünde: tip kapısı ve aralık kapısı. Sonuç henüz kapalı.'),
  start: {token: '"6"', at: 0}, play: {key: 'at', from: 0, to: 2, pace: 520}, after: {at: 2},
  controls: [{kind: 'pick', key: 'token', label: t('Try', 'Dene'), options: ['6', '"6"', '1.0', '0', '999', '1000'].map(token => [token, token])}],
  fromLab: lab => ({token: (lab.token ?? '"6"').trim()}),
  toLab: ({token}) => ({token}),
  draw({token, at}, {small, width, open}) {
    const {gate, result} = readLevel(token), first = small ? 104 : 210, second = small ? 206 : 400, y = small ? 74 : 70, passed = gate === null;
    const stopAt = {json: 0, type: 1, range: 2}[gate] ?? 3, shown = open ? at : 0, halted = shown >= Math.min(2, stopAt - 1) && open;
    const spots = [small ? 44 : 84, (first + second) / 2, small ? 286 : 545], where = Math.min(shown, stopAt - (stopAt ? 1 : 0));
    const down = halted && !passed && shown >= stopAt - 1, most = small ? 6 : 8, name = !token ? t('empty', 'boş') : token.length > most ? token.slice(0, most - 1) + '…' : token;
    const gates = [[first, t('Type', 'Tip'), t('whole number?', 'tam sayı mı?')], [second, t('Range', 'Aralık'), t('1 to 999?', '1–999 mu?')]];
    let svg = line(`M0 ${y}H${width}`, 'hair') + box(0, y + 48, width, 50, 'field', 9) + text(small ? 0 : 12, small ? y + 114 : y + 78, t('Quarantine', 'Karantina'), 's');
    gates.forEach(([x, title, question], index) => {
      const shut = down && stopAt === index + 1;
      svg += line(`M${x} ${y - 34}V${y + 34}`, shut ? 'stop' : open && shown > index && !down ? 'ok' : 'gate') + text(x, y - 56, title, 'b', 'middle') + text(x, y - 41, question, 's', 'middle');
    });
    const x = down ? (stopAt ? (stopAt === 1 ? first : second) - (small ? 30 : 46) : small ? 44 : 136) : spots[where]; // Beside the word in the quarantine.
    svg += place('token', x, down ? y + 73 : y, box(-(small ? 28 : 38), -18, small ? 56 : 76, 36, !open || !halted && !passed ? 'card' : passed && shown === 2 ? 'good' : down ? 'bad' : 'card', 9) + text(0, 5, name, 'b m', 'middle'));
    if (open && (down || shown === 2)) svg += text(small ? width : width - 10, !down ? y - 24 : small ? y + 114 : y + 78, result, down ? 'b m stop' : 'b m ok', 'end');
    return {svg, height: y + (small ? 122 : 104), label: t(`The token ${token || 'in an empty field'} ${passed ? 'passes both gates' : gate === 'type' ? 'stops at the type gate' : gate === 'range' ? 'stops at the range gate' : 'is no valid JSON'}. Result ${result}.`,
      `${token || 'Boş alanın'} değeri ${passed ? 'iki kapıdan da geçer' : gate === 'type' ? 'tip kapısında durur' : gate === 'range' ? 'aralık kapısında durur' : 'geçerli JSON değil'}. Sonuç ${result}.`)};
  },
  tell({token}) {
    const {gate, result} = readLevel(token);
    if (gate === null) return t(`${result}. A whole number between 1 and 999 passes both gates.`, `${result}. 1 ile 999 arasındaki bir tam sayı iki kapıdan da geçer.`);
    if (gate === 'range') return t(`${result}. The type is right, the value is outside 1 to 999.`, `${result}. Tip doğru, değer 1–999 dışında.`);
    if (gate === 'json') return t(`${result}. This is no JSON at all, so no gate gets to see it.`, `${result}. Bu geçerli JSON değil, kapılara hiç ulaşmaz.`);
    return token.startsWith('"')
      ? t(`${result}. The quotes make it a text. The range gate never gets to see it.`, `${result}. Tırnaklar onu metne çevirir. Aralık kapısı bu değeri hiç görmez.`)
      : t(`${result}. This is no whole number for the contract.`, `${result}. Sözleşmeye göre bu bir tam sayı değil.`);
  },
};

/** The rules that stop a packet of the fixture, in the order of pipeline/packets.py. */
export const GATES = [
  ['invalid_json', t('Valid JSON', 'Geçerli JSON'), t('JSON', 'JSON')], ['duplicate_key', t('No twins', 'Tekrar yok'), t('Twins', 'Tekrar')],
  ['missing_field', t('Complete', 'Eksiksiz'), t('Full', 'Tam')], ['unsupported_schema', t('Version 1', 'Sürüm 1'), t('Version', 'Sürüm')],
  ['invalid_level', t('Level', 'Seviye'), t('Level', 'Seviye')],
];
const packetRows = Object.values(fixtures.packets).flat().sort((a, b) => a.line - b.line);
const gateOf = packet => GATES.findIndex(([reason]) => reason === packet.reason);

const packets = {
  id: 'packets', source: 'simulation', note: t('Four more rules exist, but none of them stopped one of these packets', 'Dört kural daha var, ama bu paketlerin hiçbiri onlara takılmadı'),
  ask: t('Packet 7 holds the level twice, once 6 and once 7. What should the validator do?', '7. pakette seviye iki kez yazıyor: bir 6, bir 7. Doğrulayıcı ne yapmalı?'),
  choices: [t('Take the last value, 7', 'Son değeri al, 7'), t('Take the first value, 6', 'İlk değeri al, 6'), t('Stop the packet', 'Paketi durdur')], right: 2,
  covered: t('Seven packets in front of five gates. The decisions are covered.', 'Yedi paket beş kapının önünde. Kararlar henüz kapalı.'),
  start: {gate: 0}, after: {gate: 6}, play: {key: 'gate', from: 0, to: 6, pace: 560},
  controls: [{kind: 'slide', key: 'gate', label: t('Gate', 'Kapı'), min: 0, max: 6}],
  draw({gate: at}, {small, width, open}) {
    const left = small ? 18 : 40, right = small ? 246 : 500, step = (right - left) / 5, top = 44, gap = small ? 27 : 30;
    const x = index => left + (index + .5) * step;
    let svg = '';
    GATES.forEach(([, name, short], index) => {
      svg += line(`M${x(index) + step / 2} ${top - 8}V${top + 6.6 * gap}`, 'gate') + text(x(index) + step / 2, 22, !open ? String(index + 1) : small ? short : name, 's', 'middle');
    });
    svg += box(right + (small ? 36 : 56), top - 6, width - right - (small ? 36 : 56), 7 * gap - 4, 'field', 10) + text(width - 2, top + 7 * gap + 12, t('Game funnel', 'Oyun hunisi'), 's', 'end');
    let through = 0;
    packetRows.forEach((packet, index) => {
      const stop = packet.reason ? gateOf(packet) : 6, y = top + 8 + index * gap, now = Math.min(at, stop);
      const halted = packet.reason && at > stop, end = !packet.reason && at === 6;
      if (end) through++;
      svg += line(`M${left - 8} ${y}H${right + (small ? 34 : 54)}`, 'hair') + bead('packet' + packet.line, end ? right + (small ? 60 : 98) : x(now) - (now ? 0 : step * .2), y, packet.line, halted ? 'stop' : end ? 'ok' : 'twin', {r: small ? 11 : 12});
      if (halted && !small) svg += text(x(stop) + (stop > 1 ? -20 : 20), y + 4.5, packet.reason, 's m stop halo', stop > 1 ? 'end' : 'start');
    });
    const fate = (packet, way, fine) => packet.reason && at > gateOf(packet) ? packet.reason : at === 6 ? fine : way;
    return {svg, height: top + 7 * gap + 20, label: t(`Seven packets meet five gates. ${packetRows.map(packet => `${packet.line}: ${fate(packet, 'on the way', 'accepted')}`).join(', ')}.`,
      `Yedi paket beş kapıdan geçiyor. ${packetRows.map(packet => `${packet.line}: ${fate(packet, 'yolda', 'kabul')}`).join(', ')}.`), through};
  },
  tell({gate}) {
    if (!gate) return t('Seven packets wait in front of the first gate.', 'Yedi paket ilk kapının önünde bekliyor.');
    if (gate < 6) {
      const [, name] = GATES[gate - 1], here = packetRows.filter(packet => packet.reason && gateOf(packet) === gate - 1).map(packet => packet.line);
      const why = GATES[gate - 1][0] === 'duplicate_key' ? t(' Nobody can know which of its two levels is meant.', ' İki seviyeden hangisinin kastedildiği bilinemez.') : t('', '');
      return here.length ? t(`At the gate "${name.en}" packet ${here.join(' and packet ')} stops.${why.en} The others go on.`, `“${name.tr}” kapısında ${here.join('. ve ')}. paket duruyor.${why.tr} Diğerleri ilerliyor.`)
        : t(`At the gate "${name.en}" nobody stops.`, `“${name.tr}” kapısında kimse durmuyor.`);
    }
    return t('Two of seven get through. Packet 7 stops because nobody can know which level is meant. An ordinary JSON parser would silently keep the 7.',
      'Yedi paketten ikisi geçer. 7. paket durur, çünkü hangi seviyenin kastedildiği bilinemez. Sıradan bir JSON okuyucu sessizce 7’yi alırdı.');
  },
};

/* ---------- Rows: lesson sql, lesson warehouse ---------- */

const KEYS = {raw: t('every delivery', 'her teslimat'), amount: t('the amount', 'tutar'), transaction: t('the transaction ID', 'işlem kimliği')};
const TONES = {A: 'ok', B: 'twin', X: 'ok', Y: 'twin', Z: 'wait'};

export function bucketsOf(strategy, dataset) {
  const rows = fixtures.sql.raw.results[dataset], groups = new Map();
  rows.forEach(([id, cents], index) => {
    const key = {raw: index, amount: cents, transaction: id}[strategy];
    if (!groups.has(key)) groups.set(key, {key, rows: []});
    groups.get(key).rows.push({id, cents, index});
  });
  return [...groups.values()];
}

const buckets = {
  id: 'buckets', source: 'simulation',
  ask: t('Three deliveries arrived, and one of them is a repeat. You group them by amount. What does the revenue look like?',
    'Üç teslimat geldi, biri tekrar. Bunları tutara göre gruplarsan gelir nasıl çıkar?'),
  choices: [t('Right', 'Doğru'), t('Too high', 'Fazla'), t('Too low', 'Eksik')], right: 2,
  start: {strategy: 'raw', dataset: 'replay'}, after: {strategy: 'amount'},
  controls: [
    {kind: 'pick', key: 'strategy', label: t('Group by', 'Grupla'), options: [['raw', t('nothing', 'gruplama yok')], ['amount', t('amount', 'tutar')], ['transaction', t('transaction ID', 'işlem kimliği')]]},
    {kind: 'pick', key: 'dataset', label: t('Data', 'Veri'), options: [['replay', t('3 deliveries', '3 teslimat')], ['alternate', t('5 deliveries', '5 teslimat')]]},
  ],
  fromLab: lab => ({strategy: lab.strategy ?? 'raw', dataset: lab.dataset ?? 'replay'}),
  toLab: state => ({strategy: state.strategy, dataset: state.dataset}),
  draw({strategy, dataset}, {small, width}) {
    const groups = bucketsOf(strategy, dataset), rows = fixtures.sql.raw.results[dataset];
    const truth = sum(fixtures.sql.transaction.results[dataset].map(([, cents]) => cents)), total = sum(fixtures.sql[strategy].results[dataset].map(([, cents]) => cents));
    const room = Math.min(small ? 108 : 124, (width - 8 * (rows.length - 1)) / rows.length), gap = 8, left = (width - groups.length * room - (groups.length - 1) * gap) / 2, y = 24, high = 92;
    let svg = '';
    groups.forEach((group, index) => {
      const x = left + index * (room + gap), counted = fixtures.sql[strategy].results[dataset][index];
      svg += box(x, y, room, high, 'field', 12) + text(x + room / 2, y + high + 17, strategy === 'raw' ? t(`row ${index + 1}`, `satır ${index + 1}`) : strategy === 'amount' ? money(group.key) : 'ID ' + group.key, 'b', 'middle') +
        text(x + room / 2, y + high + 33, room < 90 ? money(counted[1]) : t(`counts ${money(counted[1])}`, `${money(counted[1])} sayılır`), 's', 'middle');
      const names = new Set(group.rows.map(row => row.id));
      if (strategy === 'amount' && names.size > 1) svg += text(x + room / 2, y - 7, t('two sales in one!', 'iki satış birleşti!'), 's stop', 'middle');
      group.rows.forEach((row, inside) => {
        // As many beads side by side as fit, the others in a second row.
        const again = rows.findIndex(([id]) => id === row.id) !== row.index, r = small ? 12 : 16, many = group.rows.length, columns = many * (2 * r + 2) <= room - 4 ? many : Math.ceil(many / 2);
        const across = Math.min(38, (room - 2 * r - 4) / Math.max(1, columns - 1)), down = Math.floor(inside / columns) - (Math.ceil(many / columns) - 1) / 2;
        svg += bead('row' + row.index, x + room / 2 + (inside % columns - (columns - 1) / 2) * across, y + high / 2 + down * (2 * r + 6), row.id, TONES[row.id], {r, mark: again ? 'wait' : undefined});
      });
    });
    const by = y + high + 62, scale = (width - (small ? 0 : 150)) / Math.max(1800, 1), from = small ? 0 : 76;
    svg += text(0, small ? by - 6 : by + 14, t('Revenue', 'Gelir'), 'b') + box(from, small ? by + 2 : by, total * scale, 20, total === truth ? 'ok' : 'stop', 6) +
      line(`M${from + truth * scale} ${by - 6}V${by + 28}`, 'ink') + text(from + truth * scale, by + 43, t(`true ${money(truth)}`, `gerçek ${money(truth)}`), 's', 'middle') +
      (from + Math.max(total, truth) * scale + 60 > width ? text(from + total * scale - 9, by + (small ? 17 : 15), money(total), 'b w', 'end') : text(from + Math.max(total, truth) * scale + 9, by + (small ? 17 : 15), money(total), total === truth ? 'b ok' : 'b stop'));
    return {svg, height: by + 50, label: t(`Grouped by ${KEYS[strategy].en}: ${amount(groups.length, 'row')}, revenue ${money(total)}. The true revenue is ${money(truth)}.`,
      `${KEYS[strategy].tr} başına bir satır: ${groups.length} satır, gelir ${money(total)}. Gerçek gelir ${money(truth)}.`)};
  },
  tell({strategy, dataset}) {
    const truth = sum(fixtures.sql.transaction.results[dataset].map(([, cents]) => cents)), total = sum(fixtures.sql[strategy].results[dataset].map(([, cents]) => cents)), off = money(Math.abs(total - truth));
    if (strategy === 'raw') return t(`Without a key, every delivery counts. The clock marks a repeated delivery. The revenue is ${off} too high.`, `Anahtar yoksa her teslimat sayılır. Saat işareti tekrar gelen teslimatı gösterir. Gelir ${off} fazla.`);
    if (strategy === 'amount') return t(`Two different sales have the same price, so they fall into one bucket. The revenue is ${off} too low.`, `İki ayrı satışın fiyatı aynı, bu yüzden aynı kovaya düşerler. Gelir ${off} eksik.`);
    return t('One bucket for each transaction ID. A repeat falls into the bucket of its first delivery, and the revenue is right.', 'Her işlem kimliğine bir kova. Tekrar gelen teslimat ilkinin kovasına düşer ve gelir doğru çıkar.');
  },
};

const towers = {
  id: 'towers', source: 'example', note: t('The local side comes from the simulation, the warehouse side is made up', 'Yerel taraf simülasyondan, ambar tarafı uydurma'),
  ask: t('Both sides add up to $9.98. Does that prove that they hold the same sales?', 'İki tarafın toplamı da 9,98 $. Bu, içlerindeki satışların aynı olduğunu kanıtlar mı?'),
  choices: [t('Yes', 'Evet'), t('Yes, if the number of rows matches too', 'Evet, satır sayısı da aynıysa'), t('No', 'Hayır')], right: 2,
  start: {scenario: 'identity'},
  fromLab: lab => ({scenario: lab.warehouse ?? 'identity'}),
  toLab: ({scenario}) => ({warehouse: scenario}),
  draw({scenario}, {small, width, open}) {
    const local = fixtures.sql.transaction.results.replay.map(([id, cents]) => ({id, cents}));
    const other = scenario === 'cutoff' ? local.slice(0, -1) : scenario === 'identity' ? [...local.slice(0, -1), {id: 'C', cents: local.at(-1).cents}] : local;
    const room = small ? 104 : 170, high = 46, floor = 158, left = small ? 6 : 90, right = width - left - room;
    const tile = (side, row, index, x, alone) => box(x, floor - (index + 1) * (high + 4), room, high, open ? (alone ? 'late' : 'good') : 'rest', 8) +
      (open ? bead(side + row.id, x + 24, floor - (index + 1) * (high + 4) + high / 2, row.id, alone ? 'wait' : 'ok') : text(x + 24, floor - (index + 1) * (high + 4) + high / 2 + 5, '?', 'b', 'middle')) +
      text(x + room - 10, floor - (index + 1) * (high + 4) + high / 2 + 5, money(row.cents), 'b', 'end');
    const has = (rows, id) => rows.some(row => row.id === id);
    let svg = line(`M${left - 6} ${floor}H${left + room + 6}M${right - 6} ${floor}H${right + room + 6}`, 'ink');
    svg += text(left + room / 2, 22, t('Local', 'Yerel'), 'b', 'middle') + text(right + room / 2, 22, t('Warehouse', 'Ambar'), 'b', 'middle');
    if (open) local.forEach((row, index) => {
      const partner = other.findIndex(entry => entry.id === row.id);
      const y = place => floor - (place + 1) * (high + 4) + high / 2;
      if (partner >= 0) svg += line(`M${left + room} ${y(index)}L${right} ${y(partner)}`, 'ok');
      else svg += line(`M${left + room} ${y(index)}h${small ? 22 : 46}`, 'wait dash') + text(left + room + (small ? 28 : 54), y(index) + 5, '?', 'b wait');
    });
    local.forEach((row, index) => { svg += tile('local', row, index, left, !has(other, row.id)); });
    other.forEach((row, index) => { svg += tile('other', row, index, right, !has(local, row.id)); });
    const totals = [sum(local.map(row => row.cents)), sum(other.map(row => row.cents))];
    svg += text(left + room / 2, floor + 22, money(totals[0]), 'b', 'middle') + text(right + room / 2, floor + 22, money(totals[1]), totals[0] === totals[1] ? 'b' : 'b stop', 'middle');
    const alone = local.filter(row => !has(other, row.id)).length + other.filter(row => !has(local, row.id)).length;
    return {svg, height: floor + 30, label: open ? t(`Local ${money(totals[0])}, warehouse ${money(totals[1])}. ${amount(alone, 'tile')} ${alone === 1 ? 'has' : 'have'} no partner.`, `Yerel ${money(totals[0])}, ambar ${money(totals[1])}. ${alone} kutunun eşi yok.`)
      : t(`Two towers of the same height, ${money(totals[0])} each. Their rows are covered.`, `Aynı yükseklikte iki kule, her biri ${money(totals[0])}. Satırları kapalı.`)};
  },
  tell: ({scenario}) => ({
    identity: t('Total and number of rows are the same, and still one sale on each side has no partner. Only a comparison by ID proves it.', 'Toplam da satır sayısı da aynı, yine de her iki yanda eşi olmayan bir satış var. Bunu ancak kimlik karşılaştırması kanıtlar.'),
    cutoff: t('Here even the total shows the hole. One sale never arrived in the warehouse.', 'Burada boşluğu toplam bile gösteriyor. Bir satış ambara hiç ulaşmamış.'),
    matched: t('Every tile has its partner. Now the equal totals mean something.', 'Her kutunun eşi var. Şimdi eşit toplamlar bir anlam taşıyor.'),
  })[scenario],
};

/* ---------- Hours: lesson airflow, lesson quality, mission revenue ---------- */

const half = hour => `${String(hour).padStart(2, '0')}:30`;
const interval = {
  id: 'interval', source: 'example', note: t('In Airflow 3 a run has such an interval if its timetable gives it one. This project uses CronDataIntervalTimetable', 'Airflow 3’te bir çalıştırmanın böyle bir aralığı olması zamanlama tablosuna bağlıdır. Bu proje CronDataIntervalTimetable kullanır'),
  ask: t('The hour 08:00 is missing. You run its backfill at 14:30. Which box fills up?', '08:00 saati eksik kalmış. Onu 14:30’da geriye dönük çalıştırıyorsun. Hangi kutu dolar?'),
  choices: [t('14:00', '14:00'), t('08:00', '08:00'), t('Both', 'İkisi de')], right: 1,
  covered: t('The hours of a day as boxes. The box of 08:00 is empty, and the backfill starts at 14:30.', 'Günün saatleri kutular hâlinde. 08:00 kutusu boş, doldurma 14:30’da başlıyor.'),
  start: {clock: 14, runs: 1},
  controls: [{kind: 'slide', key: 'clock', label: t('Run it at', 'Çalıştırma saati'), min: 9, max: 15, show: half},
    {kind: 'pick', key: 'runs', label: t('How often', 'Kaç kez'), options: [[1, t('once', 'bir kez')], [2, t('twice', 'iki kez')]]}],
  draw({clock: hour, runs}, {small, width, open}) {
    const first = 8, last = 16, step = (width - 16) / (last - first), x = value => 8 + (value - first) * step, top = 60, low = 158;
    let svg = text(8, 18, t('Clock', 'Duvar saati'), 'b') + line(`M8 ${top}H${width - 8}`, 'ink') + text(8, low + 66, t('Data hours', 'Veri saatleri'), 'b');
    for (let tick = first; tick <= last; tick++) svg += line(`M${x(tick)} ${top - 5}V${top + 5}`, 'ink') + (small && tick % 2 ? '' : text(x(tick), top - 11, String(tick).padStart(2, '0'), 's', tick === first ? 'start' : tick === last ? 'end' : 'middle'));
    for (let tick = first; tick < 14; tick++) {
      const missing = tick === first;
      svg += box(x(tick) + 2, low, step - 4, 40, missing ? (open ? 'ok' : 'hole') : 'rest', 7) + text(x(tick) + step / 2, low + 25, String(tick).padStart(2, '0'), missing && open ? 'b w' : 'b', 'middle');
    }
    const at = x(hour + .5);
    for (let run = 0; run < runs; run++) {
      const from = at + run * (small ? 15 : 24);
      if (open) svg += line(`M${from} ${top + 14}C${from} ${top + 66} ${x(first) + step / 2} ${top + 30} ${x(first) + step / 2} ${low - 6}`, run ? 'soft dash' : 'ok');
      svg += bead('run' + run, from, top, '', run ? 'ghost' : 'sun', {r: 9});
    }
    if (open && runs === 2) svg += text(x(first) + step + 8, low - 9, t('same box, nothing new', 'aynı kutu, yeni bir şey yok'), 's');
    return {svg, height: low + 72, label: t(`A backfill at ${half(hour)} fills the data hour 08:00.`, `${half(hour)}’daki geriye dönük çalıştırma 08:00 veri saatini doldurur.`)};
  },
  tell: ({clock: hour, runs}) => runs === 2
    ? t('The second run finds the hour complete and adds nothing. The task has to make sure of that: one that only appends rows would double the hour.', 'İkinci çalıştırma saati eksiksiz bulur ve bir şey eklemez. Bunu görevin kendisi sağlamalı: yalnızca satır ekleyen bir görev saati ikiye katlardı.')
    : t(`It runs at ${half(hour)}, and still it belongs to the data of 08:00 to 09:00.`, `Saat ${half(hour)}’da çalışıyor, yine de 08:00–09:00 verisinden sorumlu.`),
};

const digest = value => value ? value.slice(0, 6) + '…' : '—';
const fingerprint = {
  id: 'fingerprint', source: 'simulation', note: t('The list of the project holds only the number of rows and the fingerprint. Amounts and total stand here to explain it', 'Projenin listesinde yalnızca satır sayısı ve parmak izi var. Tutarlar ve toplam burada açıklamak için gösteriliyor'),
  ask: t('The archive offers two rows, as expected, and their total is right as well. Is it the original?', 'Arşivde beklendiği gibi iki satır var, toplamları da doğru. Bu özgün veri mi?'),
  choices: [t('Yes, both match', 'Evet, ikisi de tutuyor'), t('No, the total is wrong', 'Hayır, toplam yanlış'), t('Only a fingerprint can tell', 'Bunu ancak parmak izi gösterir')], right: 2,
  start: {archive: 'mismatch'},
  controls: [{kind: 'pick', key: 'archive', label: t('Archive', 'Arşiv'), options: [['available', t('original', 'özgün')], ['mismatch', t('changed', 'değişmiş')], ['unavailable', t('empty', 'boş')]]}],
  fromLab: lab => ({archive: lab.archive ?? 'available'}),
  toLab: ({archive}) => ({archive}),
  draw({archive}, {small, width, open}) {
    const original = fixtures.revenue['available · audit'], offered = fixtures.revenue[`${archive} · audit`], hour = offered.hours[1];
    const room = small ? 156 : 236, right = width - room, y = 30, total = rows => sum(rows.map(row => row.cents)), same = hour.source_digest === hour.expected_digest;
    const receipt = (x, title, rows, shown) => box(x, y, room, 92, 'card', 10) + text(x + room / 2, y - 10, title, 'b', 'middle') + rows.map((row, index) => {
      const changed = shown && original.archive_rows[index].cents !== row.cents;
      return text(x + 12, y + 28 + index * 24, row.event_id, 'm') + text(x + room - 12, y + 28 + index * 24, shown ? money(row.cents) : '?', changed ? 'b stop' : 'b', 'end');
    }).join('') + line(`M${x + 12} ${y + 64}H${x + room - 12}`, 'hair') + text(x + room - 12, y + 82, money(total(rows)), 'b', 'end');
    let svg = receipt(0, t('Expected', 'Beklenen'), original.archive_rows, open) + receipt(right, t('Archive', 'Arşiv'), offered.archive_rows, open);
    const full = offered.archive_rows.length === original.archive_rows.length, sign = full ? '=' : '≠';
    const checks = [[t('Rows', 'Satır'), `${original.archive_rows.length} ${sign} ${offered.archive_rows.length}`, full], [t('Total', 'Toplam'), full ? money(total(original.archive_rows)) : `${money(total(original.archive_rows))} ≠ ${money(0)}`, full],
      [t('Fingerprint', 'Parmak izi'), open ? `${digest(hour.expected_digest)} ${same ? '=' : '≠'} ${digest(hour.source_digest)}` : '?', same]];
    checks.forEach(([name, words, ok], index) => {
      const x = small ? 16 : 24 + index * 212, line0 = small ? y + 122 + index * 36 : y + 132, hidden = index === 2 && !open;
      svg += hidden ? `<circle class="b-free" cx="${x}" cy="${line0}" r="13"/>` : lamp(x, line0, ok);
      svg += text(x + 22, line0 - 2, name, 'b') + text(x + 22, line0 + 14, words, 's m');
    });
    return {svg, height: small ? y + 216 : y + 158, label: full ? t(`Two receipts with two rows and a total of ${money(598)} each. The fingerprints ${open ? same ? 'match' : 'differ' : 'are covered'}.`,
      `İki satırlı ve toplamı ${money(598)} olan iki fiş. Parmak izleri ${open ? same ? 'aynı' : 'farklı' : 'kapalı'}.`)
      : t('Two rows are expected, and the receipt of the archive is empty.', 'İki satır bekleniyor, arşivin fişi ise boş.')};
  },
  tell: ({archive}) => archive === 'unavailable' ? t('The archive is empty, so every check fails. The report stays blocked, and nobody makes up a number.', 'Arşiv boş, bu yüzden her kontrol kalıyor. Rapor bekletilir ve kimse sayı uydurmaz.')
    : archive === 'mismatch'
    ? t('One cent moved from the first sale to the second. The count and the total notice nothing, the fingerprint does. The report stays blocked.', 'Bir sent ilk satıştan ikincisine kaymış. Satır sayısı ve toplam bunu fark etmez, parmak izi eder. Rapor bekletilir.')
    : t('All three checks agree. Only now may the hour be restored.', 'Üç kontrol de tutuyor. Saat ancak şimdi geri yüklenebilir.'),
};

const STATUS = {
  verified: t('complete', 'eksiksiz'), verified_empty: t('rightly empty', 'boş olması doğru'), recoverable: t('hole', 'boşluk'), recovered: t('restored', 'geri yüklendi'),
  source_missing: t('hole, no source', 'boşluk, kaynak yok'), source_mismatch: t('hole, source changed', 'boşluk, kaynak değişmiş'),
};
const drawers = {
  id: 'drawers', source: 'simulation',
  ask: t('Two hours have no rows: 11:00 and 13:00. Which one is a problem?', 'İki saatte hiç satır yok: 11:00 ve 13:00. Hangisi sorun?'),
  choices: [t('Only 11:00', 'Yalnızca 11:00'), t('Only 13:00', 'Yalnızca 13:00'), t('You cannot tell yet', 'Henüz bilinemez')], right: 2,
  covered: t('Rows found. 10:00: 1, 11:00: 0, 12:00: 1, 13:00: 0. The expected numbers are covered.', 'Bulunan satırlar. 10:00: 1, 11:00: 0, 12:00: 1, 13:00: 0. Beklenen sayılar henüz kapalı.'),
  start: {case: 'available · audit'},
  draw({case: name}, {small, width, open}) {
    const report = fixtures.revenue[name], gap = small ? 6 : 16, room = (width - 3 * gap) / 4, y = 30, high = 92;
    let svg = '';
    report.hours.forEach((hour, index) => {
      const x = index * (room + gap), time = hour.hour.slice(11, 16), fine = ['verified', 'verified_empty', 'recovered'].includes(hour.status);
      svg += text(x + room / 2, 18, time, 'b', 'middle') + box(x, y, room, high, open ? (fine ? 'good' : 'bad') : 'card', 10);
      for (let slot = 0; slot < hour.expected; slot++) {
        const place = x + room / 2 + (slot - (hour.expected - 1) / 2) * (small ? 32 : 40);
        svg += open && slot >= hour.target_after ? `<circle class="b-hole" cx="${place}" cy="${y + 38}" r="${small ? 12 : 14}"/>`
          : slot < hour.target_after ? bead(`hour${index}-${slot}`, place, y + 38, '', 'ok', {r: small ? 12 : 14}) : '';
      }
      svg += text(x + room / 2, y + high - 12, open ? t(`${hour.target_after} of ${hour.expected}`, `${hour.target_after} / ${hour.expected}`) : t(amount(hour.target_after, 'row'), `${hour.target_after} satır`), 's', 'middle');
      if (open) svg += lines(x + room / 2, y + high + 17, STATUS[hour.status], room + 8, fine ? 's ok' : 's stop', 'middle', 14);
    });
    let height = y + high + (open ? small ? 48 : 34 : 8);
    if (open) {
      const x = room + gap + room / 2, top = height + 22, rows = report.archive_rows, given = report.hours[1].status === 'recovered';
      svg += arrow(x, top - 2, x, top - 20, given ? 'ok' : 'soft') + box(small ? 0 : room / 2, top, small ? width : room * 2 + gap * 2, 50, 'field', 10) + text((small ? 0 : room / 2) + 12, top + 30, t('Archive', 'Arşiv'), 'b');
      const from = (small ? 0 : room / 2) + (small ? 80 : 98);
      svg += rows.length ? rows.map((row, index) => bead('archive' + index, from + index * 34, top + 25, '', given ? 'ghost' : report.hours[1].status === 'source_mismatch' ? 'stop' : 'twin', {r: 12})).join('') +
        text(from + 60, top + 30, given ? t('copied back', 'geri kopyalandı') : report.hours[1].status === 'source_mismatch' ? t('fingerprint differs', 'parmak izi farklı') : t('original rows', 'özgün satırlar'), 's')
        : text(from, top + 30, t('nothing left', 'hiçbir şey kalmamış'), 's stop');
      height = top + 56;
    }
    return {svg, height, label: t(`Rows found and expected. ${report.hours.map(hour => `${hour.hour.slice(11, 16)}: ${hour.target_after} of ${hour.expected}`).join(', ')}.`,
      `Bulunan ve beklenen satır. ${report.hours.map(hour => `${hour.hour.slice(11, 16)}: ${hour.target_after} / ${hour.expected}`).join(', ')}.`)};
  },
  tell({case: name}) {
    const status = fixtures.revenue[name].hours[1].status;
    const why = {
      recoverable: t('The original rows are in the archive, so the hole can be filled.', 'Özgün satırlar arşivde duruyor, boşluk doldurulabilir.'),
      recovered: t('The original rows are back, and the report opens.', 'Özgün satırlar geri geldi ve rapor açılıyor.'),
      source_missing: t('The archive is empty too. An invented number would be worse than none.', 'Arşiv de boş. Uydurma bir sayı, hiç sayı olmamasından kötüdür.'),
      source_mismatch: t('The archive has two rows, but they are not the original ones. They must not go in.', 'Arşivde iki satır var ama özgün değiller. Geri konmamalılar.'),
    }[status];
    return t(`An empty hour proves nothing. The list of expected rows decides: none at 13:00, but two at 11:00. ${why.en}`, `Boş bir saat tek başına bir şey kanıtlamaz. Kararı beklenen satırların listesi verir: 13:00 için sıfır, 11:00 için iki. ${why.tr}`);
  },
};

/* ---------- Bookmark: mission recovery ---------- */

/** Where the checkpoint stands after some sales of a restart. Like advance_checkpoint in pipeline/recovery.py it never passes a gap. */
export function checkpointAt(name, step) {
  const {resume_offset: from, persisted_before: before, checkpoint_before: old} = fixtures.recovery[name], here = index => index < before.length || index >= from && index < from + step;
  let offset = old;
  if (step) while (here(offset)) offset++;
  return offset;
}
const tape = {
  id: 'tape', source: 'simulation',
  ask: t('The process died after sale 3, but its checkpoint still stands after sale 2. Which restart loses a sale?', 'İşlem 3. satıştan sonra öldü, ama kontrol noktası hâlâ 2. satışın ardında. Hangi başlangıç satış kaybettirir?'),
  choices: [t('From the very beginning', 'En baştan'), t('From the checkpoint', 'Kontrol noktasından'), t('After sale 4', '4. satıştan sonra')], right: 2,
  start: {case: 'committed', step: 0}, after: {case: 'optimistic'},
  play: {key: 'step', from: 0, to: state => 5 - fixtures.recovery[state.case].resume_offset, pace: 700},
  controls: state => [{kind: 'slide', key: 'step', label: t('Sales read after the restart', 'Yeniden başlayınca okunan satış'), min: 0, max: 5 - fixtures.recovery[state.case].resume_offset}],
  draw({case: name, step}, {small, width, open}) {
    const run = fixtures.recovery[name], from = run.resume_offset, room = width / 5, y = 62, high = small ? 58 : 66, all = fixtures.recovery.committed.sales;
    const x = index => index * room, reached = open ? from + step : -1;
    let svg = '';
    all.forEach((sale, index) => {
      const before = run.persisted_before.includes(sale.event_id), now = open && index >= from && index < reached, ended = open && reached >= 5;
      const lost = ended && run.missing_ids.includes(sale.event_id), kept = before || now;
      svg += box(x(index) + 3, y, room - 6, high, lost ? 'bad' : kept ? 'good' : 'card', 10) + text(x(index) + room / 2, y + high - 9, money(sale.cents), lost ? 's stop' : 's', 'middle');
      if (kept) svg += bead(sale.event_id, x(index) + room / 2, y + 23, String(index + 1), 'ok', {r: small ? 12 : 14});
      else svg += `<circle class="${lost ? 'b-hole' : 'b-free'}" cx="${x(index) + room / 2}" cy="${y + 23}" r="${small ? 12 : 14}"/>` + text(x(index) + room / 2, y + 28, lost ? '?' : String(index + 1), lost ? 'b stop' : 's', 'middle');
      if (now && before) svg += bead('again' + index, x(index) + room / 2 + (small ? 13 : 20), y + 13, '', 'ghost', {r: 8}) + text(x(index) + room / 2, y + high + 16, t('again', 'yine'), 's', 'middle');
    });
    const mark = checkpointAt(name, open ? step : 0);
    svg += flag('checkpoint', x(mark), y - 2, t('Checkpoint', 'Kontrol noktası'), 'ink', {height: small ? 26 : 14, left: small || mark === 3 || mark === 5});
    svg += line(`M${x(3)} ${y - 6}l-7 13h12l-8 14`, 'stop') + text(x(3) + (small ? 6 : 10), y - 14, t('crash', 'çökme'), 's stop');
    if (open) svg += place('restart', x(from), y + high + 26, line(`M0 0V24M-6 8L0 0L6 8`, 'ok') + text(from > 2 ? -13 : 13, 20, t('restart here', 'buradan başla'), 'b ok', from > 2 ? 'end' : 'start'));
    const have = all.filter((sale, index) => run.persisted_before.includes(sale.event_id) || open && index >= from && index < reached), total = sum(have.map(sale => sale.cents));
    const by = y + high + (open ? 74 : 44);
    svg += text(0, by, t(`In the ledger: ${have.length} sales, ${money(total)}`, `Defterde: ${have.length} satış, ${money(total)}`), 'b') + (small ? '' : text(width, by, t(`Expected: 5 sales, ${money(sum(all.map(sale => sale.cents)))}`, `Beklenen: 5 satış, ${money(sum(all.map(sale => sale.cents)))}`), 's', 'end'));
    return {svg, height: by + 12, label: open ? t(`Five sales in a row. Three were written before the crash. The restart begins ${from ? `after sale ${from}` : 'before sale 1'}. ${have.length} sales are in the ledger, and the checkpoint stands after sale ${mark}.`,
      `Yan yana beş satış. Çökmeden önce üçü yazıldı. Yeniden başlama ${from ? `${from}. satışın ardından` : '1. satıştan önce'}. Defterde ${have.length} satış var, kontrol noktası ${mark}. satışın ardında.`)
      : t('Five sales in a row. Three were written before the crash, the checkpoint stands after two.', 'Yan yana beş satış. Çökmeden önce üçü yazıldı, kontrol noktası ikinin ardında.')};
  },
  tell({case: name, step}) {
    const run = fixtures.recovery[name], again = run.replayed_ids.length, all = 5 - run.resume_offset;
    if (step < all) return t(`${step} of ${all} read after the restart. The checkpoint stands after sale ${checkpointAt(name, step)}.`, `Yeniden başlayınca ${all} satıştan ${step} tanesi okundu. Kontrol noktası ${checkpointAt(name, step)}. satışın ardında.`);
    if (run.missing_ids.length) return t(`Nothing is read twice, which looks cheap. But sale 4 is skipped, and ${money(199)} is missing. The checkpoint moves on to sale ${run.checkpoint_after} and stops in front of the gap. A restart from there still finds sale 4.`,
      `Hiçbir şey iki kez okunmuyor, ucuz görünüyor. Ama 4. satış atlanıyor ve ${money(199)} eksik kalıyor. Kontrol noktası ${run.checkpoint_after}. satışa ilerleyip boşluğun önünde duruyor. Oradan başlatınca 4. satış yine bulunur.`);
    return t(`${again === 1 ? 'One sale is' : `${again} sales are`} read again. The ledger knows the IDs and writes each of them only once, so nothing is lost and nothing counts twice.`,
      `${again} satış yeniden okunuyor. Defter kimlikleri tanıyor ve her birini yalnızca bir kez yazıyor. Kayıp da yok, çift sayım da.`);
  },
};

/* ---------- Time: lesson design ---------- */

/** Two values and the limit for their age, for the picture and for the lab. Minutes count from 10:00. */
const FEATURES = [{level: 4, event: 0, known: 5}, {level: 8, event: 20, known: 45}];
const FRESH = 30;
export function knownAt(minute) {
  const feature = FEATURES.findLast(entry => entry.event <= minute && entry.known <= minute);
  return !feature ? {why: 'early'} : minute - feature.event > FRESH ? {why: 'stale', level: feature.level} : {level: feature.level, age: minute - feature.event};
}
const time = minute => `10:${String(minute).padStart(2, '0')}`;

const known = {
  id: 'known', source: 'rule', note: t('A value older than 30 minutes no longer counts', '30 dakikadan eski bir değer artık sayılmaz'),
  ask: t('It is 10:25. The player reached level 8 at 10:20, but the value only arrives at 10:45. Which level may you use now?', 'Saat 10:25. Oyuncu 8. seviyeye 10:20’de ulaştı, ama değer ancak 10:45’te geliyor. Şimdi hangi seviyeyi kullanabilirsin?'),
  choices: [t('Level 4', 'Seviye 4'), t('Level 8', 'Seviye 8'), t('None', 'Hiçbirini')], right: 0,
  covered: t('Two values on a time line. Level 4 happened at 10:00 and was known at 10:05. Level 8 happened at 10:20 and is known at 10:45. The decision is at 10:25.', 'Zaman çizgisinde iki değer. Seviye 4: oldu 10:00, bilindi 10:05. Seviye 8: oldu 10:20, bilinecek 10:45. Karar anı 10:25.'),
  start: {minute: 25},
  controls: [{kind: 'slide', key: 'minute', label: t('Decision at', 'Karar anı'), min: 0, max: 59, show: time}],
  fromLab: lab => ({minute: Number((lab.decision ?? '10:25').slice(3))}),
  toLab: ({minute}) => ({decision: time(minute)}),
  draw({minute}, {small, width, open}) {
    const left = small ? 8 : 90, scale = (width - left - 12) / 60, x = value => left + value * scale, top = 50, gap = 64;
    let svg = '', words = ''; // The words come last, so that the line of the moment does not cross them.
    for (let tick = 0; tick <= 60; tick += small ? 20 : 10) svg += line(`M${x(tick)} ${top - 12}V${top + 2 * gap}`, 'hair') + text(x(tick), top + 2 * gap + 17, tick === 60 ? '11:00' : time(tick), 's', tick === 60 ? 'end' : tick ? 'middle' : 'start');
    FEATURES.forEach((feature, index) => {
      const y = top + index * gap + 14, end = Math.min(60, feature.event + FRESH), active = open && knownAt(minute).level === feature.level && !knownAt(minute).why;
      words += text(small ? left : 0, small ? y - 6 : y + 17, t(`Level ${feature.level}`, `Seviye ${feature.level}`), active ? 'b ok halo' : 'b halo');
      svg += box(x(feature.event), y, (feature.known - feature.event) * scale, 24, 'free', 5) + (end > feature.known ? box(x(feature.known), y, (end - feature.known) * scale, 24, active ? 'ok' : 'rest', 5) : '');
      words += text(x(feature.event) + (small && !index ? 74 : 2), y - 6, t(`happened ${time(feature.event)}`, `oldu ${time(feature.event)}`), 's halo') + text(x(feature.known) + (index ? 0 : 2), y + 39, t(`known ${time(feature.known)}`, `biliniyor ${time(feature.known)}`), 's halo', index && small ? 'middle' : 'start');
    });
    const aside = within(x(minute), 25, width) - x(minute);
    svg += place('now', x(minute), top - 16, line(`M0 0V${2 * gap + 16}`, 'stop') + box(aside - 25, -22, 50, 22, 'ink', 6) + text(aside, -6, time(minute), 'b w', 'middle')) + words;
    const state = knownAt(minute);
    return {svg, height: top + 2 * gap + 24, label: t(`At ${time(minute)} ${state.why ? 'no usable value is known' : `level ${state.level} is known`}. Hollow bars show the time between an event and its arrival.`,
      `${time(minute)} anında ${state.why ? 'kullanılabilir bir değer yok' : `seviye ${state.level} biliniyor`}. İçi boş çubuklar, olay ile ulaşması arasındaki süreyi gösterir.`)};
  },
  tell({minute}) {
    const state = knownAt(minute);
    if (state.why === 'early') return t(`At ${time(minute)} nothing has arrived yet. The default offer is the honest answer.`, `${time(minute)} anında henüz hiçbir şey ulaşmadı. Dürüst cevap varsayılan tekliftir.`);
    if (state.why === 'stale') return t(`At ${time(minute)} the last known value is ${minute - FEATURES.find(entry => entry.level === state.level).event} minutes old. That is too old, so the default offer goes out.`, `${time(minute)} anında bilinen son değer ${minute - FEATURES.find(entry => entry.level === state.level).event} dakikalık. Bu çok eski, varsayılan teklif verilir.`);
    return state.level === 4 && minute >= 20
      ? t('Level 8 has happened, but nobody can know it yet. Training a model with it would teach it to look into the future.', 'Seviye 8 oldu ama bunu henüz kimse bilemez. Modeli bu değerle eğitmek, ona geleceğe bakmayı öğretmek olur.')
      : t(`Level ${state.level} has arrived and is ${state.age} minutes old. It may be used.`, `Seviye ${state.level} ulaştı ve ${state.age} dakikalık. Kullanılabilir.`);
  },
};

/* ---------- Money: lesson growth ---------- */

const REVENUE = {raw: sum(fixtures.sql.raw.results.replay.map(([, cents]) => cents)), once: sum(fixtures.sql.transaction.results.replay.map(([, cents]) => cents))};
const roas = {
  id: 'roas', source: 'simulation', note: t('ROAS is revenue divided by ad spend. Store fees and other costs are left out here', 'ROAS, gelirin reklam harcamasına oranıdır. Mağaza payı ve diğer giderler burada yok'),
  ask: t('You spent $10 on ads. The report shows a ROAS of 149.7%, but one delivery was counted twice. Did the ads bring back more than they cost?', 'Reklama 10 $ harcadın. Rapor %149,7 ROAS gösteriyor, ama bir teslimat iki kez sayılmış. Reklam, maliyetinden fazlasını geri getirdi mi?'),
  choices: [t('Yes, more', 'Evet, fazlasını'), t('No, less', 'Hayır, daha azını')], right: 1,
  start: {spend: 10},
  controls: [{kind: 'slide', key: 'spend', label: t('Ad spend', 'Reklam harcaması'), min: 8, max: 20, show: value => money(value * 100)}],
  fromLab: lab => ({spend: Number(lab.spend ?? 10)}),
  toLab: ({spend}) => ({spend: String(spend)}),
  draw({spend}, {small, width, open}) {
    const scale = (width - 20) / 200, x = value => 10 + value * scale, y = 92, raw = REVENUE.raw / spend, once = REVENUE.once / spend;
    if (!spend) return {svg: box(x(0), y - 16, 200 * scale, 32, 'free', 0) + text(x(100), y + 5, t('no spend, no ROAS', 'harcama yok, ROAS yok'), 'b', 'middle'), height: y + 66,
      label: t('No ad spend. The scale is empty, because there is nothing to divide by.', 'Reklam harcaması yok. Bölünecek bir şey olmadığı için ölçek boş.')};
    let svg = box(x(0), y - 16, 100 * scale, 32, 'late', 0) + box(x(100), y - 16, 100 * scale, 32, 'good', 0) + text(x(50), y + 38, t('less than it cost', 'maliyetinden az'), 's wait', 'middle') + text(x(150), y + 38, t('more than it cost', 'maliyetinden çok'), 's ok', 'middle');
    svg += line(`M${x(100)} ${y - (open ? 16 : 30)}V${y + 26}`, 'ink') + text(x(100), y + 56, t('100%: money back', '%100: para geri döndü'), 'b', 'middle');
    if (open) svg += line(`M${x(once)} ${y}H${x(raw)}`, 'stop dash') + (small ? '' : text((x(once) + x(raw)) / 2, y - 24, t('one delivery, counted twice', 'iki kez sayılan teslimat'), 's stop', 'middle'));
    svg += place('raw', x(raw), y, `<circle class="b-stop" r="11"/>` + text(within(x(raw), 42, width) - x(raw), -42, share(raw, 1), 'l', 'middle') + text(0, 5, '2', 'b w', 'middle'));
    if (open) svg += place('once', x(once), y, `<circle class="b-ok" r="11"/>` + text(0, -42, share(once, 1), 'l', raw - once < 60 && small ? 'end' : 'middle') + text(0, 5, '1', 'b w', 'middle'));
    return {svg, height: y + 66, label: t(`Return on ad spend of ${money(spend * 100)}. Every delivery counted: ${share(raw, 1)}.${open ? ` Every sale counted once: ${share(once, 1)}.` : ''}`,
      `${money(spend * 100)} harcamanın getirisi. Her teslimat sayılınca ${share(raw, 1)}.${open ? ` Her satış bir kez sayılınca ${share(once, 1)}.` : ''}`)};
  },
  tell({spend}) {
    if (!spend) return t('Without ad spend there is nothing to divide by. A report has to say so. Neither 0% nor an endless number would be true.', 'Reklam harcaması yoksa bölünecek bir şey de yok. Rapor bunu söylemeli. Ne %0 doğru olur ne de sonsuz bir sayı.');
    const raw = REVENUE.raw / spend, once = REVENUE.once / spend;
    if (raw > 100 && once < 100) return t(`Counted right, ${money(REVENUE.once)} came back for ${money(spend * 100)}. One repeated delivery made a loss look like a gain.`, `Doğru sayınca ${money(spend * 100)} karşılığında ${money(REVENUE.once)} geri gelmiş. Tekrar gelen tek teslimat, zararı kâr gibi göstermiş.`);
    return once >= 100 ? t('Here the revenue covers the ad spend either way. The mistake is just as big, but it changes no decision.', 'Burada gelir iki durumda da reklam harcamasını karşılıyor. Hata aynı büyüklükte, ama kararı değiştirmiyor.')
      : t('Here the ads cost more than they brought back either way.', 'Burada reklam iki durumda da geri getirdiğinden fazlasına mal oluyor.');
  },
};

/* ---------- Doors, jobs, tags ---------- */

const REQUESTS = {read: t('Read the KPI', 'KPI’ı oku'), raw: t('Raw table', 'Ham tablo'), publish: t('Publish', 'Yayımla')};
/** The same rule as in site/labs.js. */
const verdict = ({request, review}) => request === 'raw' ? 'denied' : request === 'publish' && review === 'pending' ? 'waiting' : 'allowed';
const doors = {
  id: 'doors', source: 'rule',
  ask: t('A person has already approved the agent. Now it asks for the restricted raw table. What happens?', 'Bir insan ajana zaten onay verdi. Ajan şimdi kısıtlı ham tabloyu istiyor. Ne olur?'),
  choices: [t('It may read, it has an approval', 'Okur, çünkü onayı var'), t('It stops at the first door', 'İlk kapıda durur'), t('It waits for a second approval', 'İkinci bir onay bekler')], right: 1,
  covered: t('The request for the raw table stands in front of the doors.', 'Ham tablo isteği kapıların önünde duruyor.'),
  start: {request: 'raw', review: 'approved', at: 0}, after: {at: 1}, play: {key: 'at', from: 0, to: 1, pace: 500},
  fromLab: lab => ({request: lab.toolRequest ?? 'read', review: lab.toolReview ?? 'pending'}),
  toLab: state => ({toolRequest: state.request, toolReview: state.review}),
  draw({request, review, at}, {small, width, open}) {
    const y = 78, doorsAt = [width * .36, width * .66], result = verdict({request, review}), moved = open && at === 1;
    const names = [t('Allowed table?', 'İzinli tablo mu?'), t('Human approval?', 'İnsan onayı?')];
    const states = !moved ? ['gate', 'gate'] : result === 'denied' ? ['stop', 'gate'] : [('ok'), result === 'waiting' ? 'wait' : 'ok'];
    let svg = line(`M0 ${y}H${width}`, 'hair');
    doorsAt.forEach((x, index) => {
      const shut = states[index] === 'stop' || states[index] === 'wait' || states[index] === 'gate';
      svg += box(x - 7, y - 40, 14, 80, 'card', 4) + line(shut ? `M${x} ${y - 32}V${y + 32}` : `M${x} ${y - 32}l${small ? 16 : 24} -8`, states[index]) + (small ? lines(x, y - 62, names[index], 84, 's b', 'middle', 14) : text(x, y - 52, names[index], 'b', 'middle'));
    });
    if (request !== 'publish' && moved && result === 'allowed') svg += text(doorsAt[1], y + 56, t('not needed', 'gerekmez'), 's', 'middle');
    if (moved && result === 'waiting') svg += text(doorsAt[1], y + 56, t('waits for a person', 'insanı bekliyor'), 's wait', 'middle');
    const stops = {denied: doorsAt[0] - (small ? 48 : 66), waiting: doorsAt[1] - (small ? 48 : 66), allowed: width - (small ? 34 : 56)};
    const x = moved ? stops[result] : small ? 34 : 56, half = small ? 33 : 52;
    svg += place('request', x, y, box(-half, -20, half * 2, 40, moved ? {denied: 'bad', waiting: 'late', allowed: 'good'}[result] : 'sun', 10) + (small ? lines(0, -2, REQUESTS[request], 62, 's b', 'middle', 14) : text(0, 5, REQUESTS[request], 'b', 'middle')));
    if (moved && result === 'denied') svg += text(doorsAt[0], y + 56, 'restricted_table', 's m stop', 'middle');
    return {svg, height: y + 66, label: t(`The request "${REQUESTS[request].en}" is ${result}.`, `“${REQUESTS[request].tr}” isteği: ${{denied: 'reddedildi', waiting: 'onay bekliyor', allowed: 'izin verildi'}[result]}.`)};
  },
  tell: state => ({
    denied: t('The first door belongs to the database, not to the model. No approval opens a table that is outside the scope.', 'İlk kapı modele değil, veritabanına ait. Hiçbir onay, kapsam dışındaki bir tabloyu açmaz.'),
    waiting: t('The draft is ready, but it waits at the second door until a person has read it.', 'Taslak hazır, ama bir insan okuyana kadar ikinci kapıda bekler.'),
    allowed: state.request === 'read' ? t('A verified total is inside the scope and changes nothing. It needs no approval.', 'Doğrulanmış toplam kapsam içinde ve hiçbir şeyi değiştirmiyor. Onay gerekmez.') : t('Allowed table, approved text: both doors are open.', 'İzinli tablo, onaylı metin: iki kapı da açık.'),
  })[verdict(state)],
};

/** The lesson shows the line of the real workflow. The picture reads the jobs from it, so that both always agree. */
export const JOBS = lessons.find(entry => entry.id === 'ci').code.match(/needs: \[([^\]]+)\]/)[1].split(', ');
export const JOB_NAMES = {test: 'Python + Chromium', airflow: 'Airflow', scala: 'Scala', terraform: 'Terraform', delta: 'Spark + Delta', warehouse: 'dbt', gate: t('Release tests', 'Yayın testleri')};
const inWords = (words, language) => typeof words === 'string' ? words : words[language];

const jobs = {
  id: 'jobs', source: 'example', note: t('The jobs are those of the real workflow, the red one is made up', 'İşler gerçek iş akışından, kırmızı olan ise uydurma'),
  ask: t(`${JOBS.length} jobs check a change. One of them is red. Which version do visitors see?`, `Bir değişikliği ${JOBS.length} iş denetliyor. Biri kırmızı. Ziyaretçiler hangi sürümü görür?`),
  choices: [t('The new one', 'Yeni sürümü'), t('The last verified one', 'Son doğrulanmış sürümü'), t('An empty page', 'Boş bir sayfa')], right: 1,
  covered: t('Jobs side by side in front of a gate. One of them is red. The version online is covered.', 'Bir kapının önünde yan yana işler. Biri kırmızı. Yayındaki sürüm henüz kapalı.'),
  start: {failed: ['scala']},
  fromLab: lab => ({failed: JOBS.filter(job => (lab[job] ?? job !== 'scala') === false)}),
  toLab: ({failed}) => Object.fromEntries(JOBS.map(job => [job, !failed.includes(job)])),
  draw({failed}, {small, width, open}) {
    const y = index => 20 + index * 27, middle = y((JOBS.length - 1) / 2), left = small ? 26 : 70, right = small ? 176 : 350, green = failed.length === 0;
    let svg = JOBS.map((job, index) => {
      const bad = failed.includes(job);
      return line(`M${left} ${middle}C${left + 26} ${middle} ${left + 8} ${y(index)} ${left + 34} ${y(index)}H${right - 26}C${right} ${y(index)} ${right - 14} ${middle} ${right + 6} ${middle}`, 'hair') +
        box(left + 30, y(index) - 11, small ? 118 : 190, 22, bad ? 'bad' : 'good', 11) + text(left + 44, y(index) + 4.5, small && {test: 'Python', delta: 'Delta', gate: t('Release', 'Yayın')}[job] || JOB_NAMES[job], bad ? 's stop' : 's') +
        text(left + (small ? 139 : 208), y(index) + 5, bad ? '✗' : '✓', bad ? 'b stop' : 'b ok', 'middle');
    }).join('');
    const gate = small ? 200 : 400, site = small ? 240 : 470;
    svg += place('commit', left - (small ? 12 : 30), middle, `<circle class="b-sun" r="13"/>`) + (small ? '' : text(left - 30, middle + 32, t('change', 'değişiklik'), 's', 'middle'));
    svg += box(gate - 8, middle - 44, 16, 88, 'card', 5) + line(open && green ? `M${gate} ${middle - 36}l18 -12` : `M${gate} ${middle - 36}V${middle + 36}`, !open ? 'gate' : green ? 'ok' : 'stop');
    svg += box(site, middle - 46, width - site, 92, 'card', 10) + box(site, middle - 46, width - site, 20, 'ink', 6) + text(site + 10, middle - 32, t('Live site', 'Canlı site'), 's w');
    const shown = open ? (green ? t('new', 'yeni') : t('last good', 'son sağlam')) : '?';
    svg += lines(site + (width - site) / 2, middle + 6, shown, width - site - 8, open && !green ? 'b' : 'b ok', 'middle', 17) + (open ? text(site + (width - site) / 2, middle + 36, green ? 'v2' : 'v1', 's m', 'middle') : '');
    return {svg, height: y(JOBS.length - 1) + 22, label: t(`${JOBS.length} jobs side by side. ${failed.length ? `Red: ${failed.map(job => inWords(JOB_NAMES[job], 'en')).join(', ')}. The gate is shut and the last verified version stays online.` : 'All are green. The new version goes online.'}`,
      `Yan yana ${JOBS.length} iş. ${failed.length ? `Kırmızı: ${failed.map(job => inWords(JOB_NAMES[job], 'tr')).join(', ')}. Kapı kapalı, son doğrulanmış sürüm yayında kalıyor.` : 'Hepsi yeşil. Yeni sürüm yayına çıkıyor.'}`)};
  },
  tell: ({failed}) => failed.length
    ? t('The gate needs every job. Until all are green, visitors keep the version that passed last time. Nobody sees the fault.', 'Kapı bütün işleri ister. Hepsi yeşil olana kadar ziyaretçiler son geçen sürümde kalır. Hatayı kimse görmez.')
    : t('All green on the main branch: the gate opens, and the new version replaces the old one.', 'Ana dalda hepsi yeşil: kapı açılır ve yeni sürüm eskisinin yerini alır.'),
};

const tags = {
  id: 'tags', source: 'example',
  ask: t('Today’s image is broken. You go back by pulling the tag "latest". Which image do you get?', 'Bugünkü imaj bozuk. Geri dönmek için “latest” etiketini çekiyorsun. Hangi imaj gelir?'),
  choices: [t('Yesterday’s', 'Dünkü'), t('Today’s, the broken one', 'Bugünkü, bozuk olan'), t('Neither', 'Hiçbiri')], right: 1,
  covered: t('Yesterday’s image, today’s image and the tag latest. It is covered which image the tag hangs on.', 'Dünkü ve bugünkü imaj, bir de latest etiketi. Etiketin hangi imajda asılı olduğu henüz kapalı.'),
  start: {image: 'tag', schema: 'v2'},
  fromLab: lab => ({image: lab.image ?? 'tag', schema: lab.schema ?? 'v2'}),
  toLab: ({image, schema}) => ({image, schema}),
  draw({image, schema}, {small, width, open}) {
    const room = small ? 140 : 210, one = small ? 6 : 60, two = width - room - one, y = 74, high = 74, pick = image === 'tag' ? two : one;
    const card = (x, title, digest, reads, broken) => box(x, y, room, high, 'card', 12) + text(x + 14, y + 26, title, 'b') + text(x + 14, y + 46, `sha256:${digest}`, 's m') + text(x + 14, y + 63, t(`reads ${reads}`, `${reads} okur`), 's') + (broken ? lamp(x + room - 18, y + 20, false, 11) : lamp(x + room - 18, y + 20, true, 11));
    let svg = card(one, t('Yesterday', 'Dün'), '4e1f…', 'v1', false) + card(two, t('Today', 'Bugün'), '9c07…', 'v1, v2', true);
    const hangs = open ? two + room / 2 : (one + two + room) / 2;
    svg += (open ? line(`M${hangs} ${y}v-14`, 'ink') : text(hangs + 46, y - 20, '?', 'b')) + place('latest', hangs, y - 26, box(-36, -13, 72, 26, 'sun', 7) + text(0, 5, 'latest', 'b m', 'middle'));
    if (open) {
      svg += line(`M${one + room / 2 + 28} ${y - 26}H${two + room / 2 - 42}`, 'soft dash') + text(one + room / 2 + 22, y - 21, t('moved', 'taşındı'), 's', 'end');
      svg += place('hook', pick + room / 2, y + high + 8, line('M0 0V20M-6 7L0 0L6 7', image === 'tag' ? 'stop' : 'ok')) + text(pick + room / 2, y + high + 44, image === 'tag' ? t('you get this one', 'gelen bu') : t('pinned by digest', 'digest ile sabit'), image === 'tag' ? 'b stop' : 'b ok', 'middle');
      const fits = image === 'tag' || schema === 'v1', by = y + high + 66;
      svg += box(one, by, two + room - one, 34, fits ? 'good' : 'bad', 9) + text(one + 14, by + 22, t(`Data today: schema ${schema}`, `Bugünkü veri: ${schema} şeması`), 'b') + text(two + room - 14, by + 22, fits ? t('fits', 'uyuyor') : t('does not fit', 'uymuyor'), fits ? 'b ok' : 'b stop', 'end');
      return {svg, height: by + 42, label: t(`The tag latest hangs on today's image. ${image === 'tag' ? 'The tag brings the broken image.' : 'The digest brings yesterday\'s image.'} The data has schema ${schema}.`,
        `latest etiketi bugünkü imajda. ${image === 'tag' ? 'Etiket bozuk imajı getirir.' : 'Digest dünkü imajı getirir.'} Verinin şeması ${schema}.`)};
    }
    return {svg, height: y + high + 10, label: tags.covered};
  },
  tell: ({image, schema}) => image === 'tag'
    ? t('The tag moved on when today’s image was built. Going back needs the digest, which never moves.', 'Bugünkü imaj üretilince etiket ona taşındı. Geri dönmek için hiç yer değiştirmeyen digest gerekir.')
    : schema === 'v1' ? t('Right image, and it can still read the data. Now a rehearsal makes sense.', 'Doğru imaj ve veriyi hâlâ okuyabiliyor. Şimdi prova yapmak anlamlı.')
      : t('Right image, but the data has moved on to v2. Old code that cannot read today’s data is no way back.', 'Doğru imaj, ama veri v2’ye geçmiş. Bugünkü veriyi okuyamayan eski kod, geri dönüş yolu değildir.'),
};

/* ---------- Four lamps and one circuit ---------- */

const LAMPS = [['capacity', t('Capacity', 'Kapasite')], ['packet_accounting', t('Packet count', 'Paket sayımı')], ['durable_replay', t('Replay', 'Tekrar okuma')], ['revenue_reconciliation', t('Revenue match', 'Gelir eşleşmesi')]];
const SALES = [101, 102, 103, 104, 105].map(number => 'sale-' + number), ARRIVING = [[0, 2, 3, 5, 6], [1, 4]]; // The sales and the two broken packets, in the order of pipeline/incident.py.
const lamps = {
  id: 'lamps', source: 'simulation',
  ask: t('Somebody throws two broken packets away instead of keeping them aside. The revenue is still right. Which check notices?', 'Biri iki bozuk paketi kenara ayırmak yerine çöpe atıyor. Gelir yine de doğru. Bunu hangi kontrol fark eder?'),
  choices: [t('Capacity', 'Kapasite'), t('Packet count', 'Paket sayımı'), t('Revenue match', 'Gelir eşleşmesi')], right: 1,
  start: {case: '2 workers · balanced · quarantine · committed', lamp: 0}, after: {case: '2 workers · balanced · discard · committed'},
  play: {key: 'lamp', from: 0, to: LAMPS.length, pace: 420},
  /** waits: the packets have set off and the run has not started. Only the local Studio stands there. */
  draw({case: name, lamp: lit, waits}, {small, width, open}) {
    const run = fixtures.incident[name], y = 30, gap = small ? 34 : 42, kept = run.quarantine.length, late = run.late.length, all = run.expected_payloads, thrown = name.includes('discard');
    const trayX = small ? 188 : 250, tray = small ? 142 : 200, aside = index => trayX + tray - 58 + index * 34, seen = open && !waits, looked = index => seen && index < lit, end = seen && lit >= LAMPS.length;
    let svg = text(0, 14, waits ? t(`${all} packets set off`, `${all} paket yola çıktı`) : late ? t(`${all - late} of ${all} arrived, ${late} still ${late === 1 ? 'waits' : 'wait'}`, `Ulaşan: ${all - late} / ${all}, bekleyen: ${late}`) : t(`${all} packets arrived`, `${all} paket geldi`), 'b');
    svg += box(trayX, y, tray, 42, 'field', 10) + text(trayX + 10, y + 26, t('Aside', 'Kenarda'), 's');
    const queue = index => 16 + index * (small ? 26 : 34);
    SALES.forEach((sale, index) => {
      const x = 16 + index * gap;
      svg += waits ? bead('sale' + index, queue(ARRIVING[0][index]), y + 20, String(index + 1), 'twin', {r: small ? 12 : 14})
        : run.late.includes(sale) ? bead('sale' + index, x, y + 20, String(index + 1), 'wait', {r: 14, mark: 'wait'})
          : open && run.missing_ids.includes(sale) ? `<circle class="b-hole" cx="${x}" cy="${y + 20}" r="14"/>` + text(x, y + 25, String(index + 1), 'b stop', 'middle') : bead('sale' + index, x, y + 20, String(index + 1), 'ok', {r: 14});
    });
    for (let index = 0; index < 2; index++) svg += waits ? `<circle class="b-free" cx="${aside(index)}" cy="${y + 21}" r="13"/>` + bead('bad' + index, queue(ARRIVING[1][index]), y + 20, '✗', 'stop', {r: small ? 12 : 13})
      : index < kept ? bead('bad' + index, aside(index), y + 21, '✗', 'stop', {r: 13})
        : index < kept + run.discarded ? `<circle class="b-hole" cx="${aside(index)}" cy="${y + 21}" r="13"/>` : bead('bad' + index, aside(index), y + 21, '✗', 'wait', {r: 13, mark: 'wait'});
    if (!small) svg += text(trayX + tray + 14, y + 26, waits ? thrown ? t('will be thrown away', 'çöpe atılacak') : t('will be kept', 'saklanacak') : thrown ? t('gone without a trace', 'iz bırakmadan yok oldu') : t('kept with a reason', 'nedeniyle saklandı'), thrown ? 's stop' : 's');
    const row = 118;
    LAMPS.forEach(([gate, words], index) => {
      const x = (index + .5) * width / 5 - (small ? 6 : 0), on = looked(index);
      svg += line(`M${x} ${row}H${x + width / 5}`, on && run.gates[gate] ? 'ok' : 'rest');
      svg += on ? lamp(x, row, run.gates[gate], small ? 13 : 16) : `<circle class="b-free" cx="${x}" cy="${row}" r="${small ? 13 : 16}"/>`;
      svg += lines(x, row + (small ? 32 : 36), words, small ? 62 : 118, on && !run.gates[gate] ? 's stop' : 's', 'middle', 15);
    });
    const x = 4.5 * width / 5;
    svg += box(x - (small ? 32 : 54), row - 26, small ? 64 : 108, 52, end ? (run.release ? 'good' : 'bad') : 'card', 10) + text(x, row - 3, 'KPI', 'b', 'middle') +
      text(x, row + 15, end ? (run.release ? money(run.revenue_cents) : t('held', 'bekliyor')) : '?', end && !run.release ? 's stop' : 's', 'middle');
    const verdict = ([gate], index) => !looked(index) ? t('not checked yet', 'henüz bakılmadı') : run.gates[gate] ? t('passes', 'geçti') : t('fails', 'kaldı');
    return {svg, height: row + 58, label: waits ? t(`Seven packets have set off. Two of them are broken and will be ${thrown ? 'thrown away' : 'kept aside'}. Four checks stand in front of one number, and none of them has looked yet.`,
      `Yedi paket yola çıktı. İkisi bozuk ve ${thrown ? 'çöpe atılacak' : 'kenarda saklanacak'}. Tek sayının önünde dört kontrol var, hiçbiri henüz bakmadı.`)
      : !open ? t('Seven packets arrived, two of them are kept aside. Four checks stand in front of one number, and their results are covered.', 'Yedi paket geldi, ikisi kenara ayrıldı. Tek sayının önünde dört kontrol var, sonuçları henüz kapalı.')
        : t(`Four checks in front of one number.${late ? ` ${all - late} of ${all} packets arrived.` : ''} ${LAMPS.map((entry, index) => `${entry[1].en}: ${verdict(entry, index).en}`).join(', ')}.`,
          `Tek sayının önünde dört kontrol.${late ? ` ${all} paketten ${all - late} tanesi ulaştı.` : ''} ${LAMPS.map((entry, index) => `${entry[1].tr}: ${verdict(entry, index).tr}`).join(', ')}.`)};
  },
  tell({case: name}) {
    const run = fixtures.incident[name], {traffic: queue} = run, late = run.late.length, held = LAMPS.filter(([gate]) => !run.gates[gate]).length;
    const skipped = run.missing_ids.filter(sale => !run.late.includes(sale)).map(sale => SALES.indexOf(sale) + 1);
    // Several faults at once: a few words for each.
    const reasons = [
      late && t(`${late} of ${run.expected_payloads} packets still ${late === 1 ? 'waits' : 'wait'} in the slow queue`, `${run.expected_payloads} paketten ${late} tanesi hâlâ yavaş kuyrukta`),
      !queue.within_budget && t(`${queue.workers} workers cost ${queue.cost_units} units instead of 36`, `${queue.workers} işleyici 36 yerine ${queue.cost_units} birim tutuyor`),
      run.discarded && t(`${amount(run.discarded, 'broken packet')} went into the bin without a trace`, `${run.discarded} bozuk paket iz bırakmadan çöpe gitti`),
      !run.gates.durable_replay && (skipped.length ? t(`the restart skipped sale ${skipped.join(' and ')}`, `yeniden başlama ${skipped.join('. ve ')}. satışı atladı`)
        : t('the restart begins beyond the last sale that arrived', 'yeniden başlama, ulaşan son satışın da ilerisinden başlıyor')),
    ].filter(Boolean), list = (words, and) => words.length > 1 ? words.slice(0, -1).join(', ') + and + words.at(-1) : words[0];
    if (reasons.length > 1 || held && !run.gates.capacity) return t(`${held === 1 ? 'One check holds' : `${held} checks hold`} the number back: ${list(reasons.map(reason => reason.en), ', and ')}.`,
      `Sayıyı ${held} kontrol bekletiyor: ${list(reasons.map(reason => reason.tr), ' ve ')}.`);
    if (run.release) return t('Five sales, two broken packets with a reason: seven arrived, seven are accounted for. The number may go out.', 'Beş satış ve nedeniyle saklanan iki bozuk paket: yedi geldi, yedisi de hesapta. Sayı yayımlanabilir.');
    if (run.discarded) return t('Seven packets arrived, only five can be explained. The sales match, but nobody can say any more what the other two were. The number is held.', 'Yedi paket geldi, yalnızca beşi açıklanabiliyor. Satışlar tutuyor, ama diğer ikisinin ne olduğunu artık kimse söyleyemez. Sayı bekletilir.');
    return t('The restart skipped sale 4. Two checks notice it: the replay misses an ID, and the revenue does not match the source.', 'Yeniden başlama 4. satışı atladı. Bunu iki kontrol fark ediyor: tekrar okumada bir kimlik eksik ve gelir kaynakla uyuşmuyor.');
  },
};

const SWITCHES = [['invalid', t('Keep bad packets', 'Bozukları sakla')], ['duplicate', t('Count once', 'Bir kez say')], ['lag', t('Balance keys', 'Anahtarı dengele')], ['missing', t('Restore the hour', 'Saati geri yükle')], ['kpi', t('Quality gate', 'Kalite kapısı')], ['ci', t('Checks pass', 'Testler geçsin')]];
const SIDE = [['cost', t('Measure first', 'Önce ölç')], ['ai', t('Review the text', 'Metni incele')]];
const LOOSE = ['lag', 'cost', 'kpi', 'duplicate', 'ci', 'missing', 'ai', 'invalid']; // The order before the guess. It tells nothing about the wires.
const circuit = {
  id: 'circuit', source: 'rule',
  ask: t('Which of these decisions can you skip, and the report still goes out?', 'Bu kararlardan hangisini atlarsan rapor yine de yayımlanır?'),
  choices: [t('Restore the missing hour', 'Eksik saati geri yükle'), t('Measure the query before resizing', 'Ambarı büyütmeden önce sorguyu ölç'), t('Balance the Kafka keys', 'Kafka anahtarlarını dengele')], right: 1,
  covered: t('Eight decisions as loose switches, and a lamp for the KPI. The wires between them are covered.', 'Bağlanmamış sekiz anahtar olarak sekiz karar ve KPI için bir lamba. Aralarındaki teller henüz kapalı.'),
  start: {off: []}, after: {off: ['cost']},
  fromLab: lab => ({off: lab.off ?? []}),
  toLab: state => ({off: state.off}),
  draw({off}, {small, width, open}) {
    const per = small ? 3 : 6, room = (width - (small ? 0 : 92)) / per, y = 44, gap = 74, low = small ? y + 2 * gap + 8 : y + gap + 12, lit = SWITCHES.every(([key]) => !off.includes(key));
    const skipped = language => [...SWITCHES, ...SIDE].filter(([key]) => off.includes(key)).map(([, words]) => words[language]).join(', ');
    const names = new Map([...SWITCHES, ...SIDE]), left = (room * .3).toFixed(1), right = (room * .7).toFixed(1);
    let svg = '', alive = true;
    const one = (key, x, at, main) => {
      const cut = off.includes(key), before = alive;
      if (main && cut) alive = false;
      const tone = !open ? 'ink' : !main || before ? 'ok' : 'rest', after = main ? (alive ? 'ok' : 'rest') : cut ? 'rest' : 'ok';
      return place('switch-' + key, x, at, (open ? line(`M0 0H${left}`, tone) + line(`M${right} 0H${room.toFixed(1)}`, after) : '') + line(cut ? `M${left} 0L${(room * .62).toFixed(1)} -18` : `M${left} 0H${right}`, cut ? 'stop' : tone) +
        `<circle class="b-ink" cx="${left}" r="4"/><circle class="b-ink" cx="${right}" r="4"/>` + lines(room / 2, 21, names.get(key), room - 4, cut ? 's stop' : 's', 'middle', 15));
    };
    if (open) SWITCHES.forEach(([key], index) => { svg += one(key, index % per * room, y + Math.floor(index / per) * gap, true); });
    else LOOSE.forEach((key, index) => {
      const columns = small ? 3 : 4, cell = (width - (small ? 0 : 92)) / columns;
      svg += one(key, index % columns * cell + (cell - room) / 2, small ? [y, y + gap, low][Math.floor(index / 3)] : [y, low][Math.floor(index / 4)], false);
    });
    const bulbX = small ? width - 26 : width - 44, bulbY = small ? low : y;
    if (small && open) svg += line(`M${width} ${y + gap}V${bulbY - 24}`, lit ? 'ok' : 'rest');
    svg += `<circle class="${!open ? 'b-free' : lit ? 'b-sun' : 'b-rest'}" cx="${bulbX}" cy="${bulbY}" r="${small ? 24 : 32}"/>` + text(bulbX, bulbY + 5, open ? 'KPI' : '?', 'b', 'middle');
    if (open) SIDE.forEach(([key], index) => { svg += one(key, index * room * (small ? 1 : 1.2), low, false); });
    if (open && !small) svg += text(room * 2.5, low + 4, t('On their own wires: they do not light the lamp', 'Kendi hatlarında: lambayı etkilemezler'), 's');
    return {svg, height: low + 40, label: t(`Six switches in one wire lead to the lamp of the KPI. Skipped: ${skipped('en') || 'none'}. The lamp is ${lit ? 'on' : 'off'}.`, `Tek hat üzerindeki altı anahtar KPI lambasına gider. Atlanan: ${skipped('tr') || 'yok'}. Lamba ${lit ? 'yanıyor' : 'sönük'}.`)};
  },
  tell({off}) {
    const broken = SWITCHES.filter(([key]) => off.includes(key));
    if (broken.length) return t(`The wire is cut at "${broken[0][1].en}". Everything behind it stays dark, however good the other decisions are.`, `Hat “${broken[0][1].tr}” noktasında kopuk. Diğer kararlar ne kadar iyi olursa olsun arkasındaki her şey karanlık kalır.`);
    return off.length
      ? t('The lamp stays on. Measuring saves money and a review protects the readers, but neither of them proves the number.', 'Lamba yanmaya devam eder. Ölçmek para kazandırır, inceleme okuyanı korur, ama ikisi de sayıyı kanıtlamaz.')
      : t('The main wire has no gap. The number may go out.', 'Ana hat kesintisiz. Sayı yayımlanabilir.');
  },
};

export const scenes = {contract, packets, lanes, budget, traffic, buckets, towers, interval, fingerprint, drawers, tape, known, roas, doors, jobs, tags, lamps, circuit};
