// The pictures of the labs. Recorded numbers come from pictures.json, which scripts/pictures.py builds from the evidence.
import {createFlow, capacity} from './flow-model.js';
import {batches} from './lakehouse-batches.js';
import {every, glue, LANGUAGES, t} from './languages.js';
import {amount, arrow, bead, box, flag, lamp, line, lines, money, place, text, within} from './scene-kit.js';
import {calculate, presets} from './sizing.js';
import {count as exact, language} from './studio-state.js';

const count = value => exact(value, 0);
const sum = values => values.reduce((total, value) => total + value, 0);

/** Marks the kill that the slider has chosen: a bolt above the row. On a phone a frame, because a bolt would cover the words. */
const struck = (x, y, wide, high, small) => place('kill', x, y, small
  ? `<path class="b-ink" d="M${(wide / 2).toFixed(1)}-2.5l-3.5-5h7z"/><rect class="l-ink" x="-1.5" y="-1.5" width="${(wide + 3).toFixed(1)}" height="${high + 3}" rx="3"/>`
  : '<path class="b-sun" d="M0-3L-7-14H7Z"/><circle class="b-sun" cy="-20" r="10"/>' + line('M2-27l-5 8h6l-5 7', 'ink'));
const both = (one, two) => glue(one, ' ', two);

/* ---------- Ingestion: where can the worker die? ---------- */

const ORDERS = [['before_data', t('Bookmark first', 'Erst Lesezeichen', 'Önce yer imi')], ['after_data', t('Data first', 'Erst Daten', 'Önce veri')], ['with_data', t('Both together', 'Beides zusammen', 'İkisi birlikte')]];
const kills = {
  id: 'kills', recorded: true, source: 'recorded', note: t('One cell is one SQL statement, and the worker was killed before each of them', 'Eine Zelle ist eine SQL-Anweisung. Vor jeder davon wurde der Worker hart gestoppt', 'Bir hücre bir SQL deyimidir ve işçi her birinden önce durduruldu'),
  ask: t('The worker moves its bookmark first and writes the data afterwards. What happens if it dies in between?', 'Der Worker setzt zuerst sein Lesezeichen weiter und schreibt danach die Daten. Was passiert, wenn er genau dazwischen abstürzt?', 'İşçi önce yer imini ilerletiyor, sonra veriyi yazıyor. Tam arada ölürse ne olur?'),
  choices: [t('The page comes twice', 'Die Seite kommt zweimal', 'Sayfa iki kez gelir'), t('The page is lost', 'Die Seite geht verloren', 'Sayfa kaybolur'), t('Nothing, it reads on', 'Nichts, er liest weiter', 'Bir şey olmaz, devam eder')], right: 1,
  covered: t('Three orders of saving, with 36 to 40 SQL statements each. The results are covered.', 'Drei Reihenfolgen beim Speichern, mit je 36 bis 40 SQL-Anweisungen. Die Ergebnisse sind noch verdeckt.', 'Üç kayıt sırası, her birinde 36 ile 40 arası SQL deyimi. Sonuçlar henüz kapalı.'),
  start: {order: 'before_data', kill: 20},
  controls: (state, {data}) => [
    {kind: 'pick', key: 'order', label: t('Order', 'Reihenfolge', 'Sıra'), options: ORDERS, replay: false},
    {kind: 'slide', key: 'kill', label: t('Kill before statement', 'Stopp vor Anweisung', 'Şu deyimden önce durdur'), min: 1, max: data[state.order].lost.length},
  ],
  draw({order, kill}, {small, width, data, open}) {
    const left = small ? 2 : 128, cell = (width - left - 4) / 40, tone = {tables: 'rest', cursor: 'sun', data: 'field', both: 'sun'};
    let svg = '';
    ORDERS.forEach(([name, words], row) => {
      const {lost, groups} = data[name], y = small ? 44 + row * 78 : 34 + row * 64, high = 26, at = Math.min(kill, lost.length), bad = lost.filter(names => names.length).length;
      const cost = open ? t(`${bad} of ${lost.length} lose data`, `Verlust: ${bad} von ${lost.length}`, `${lost.length} yerden ${bad} kayıp`) : '';
      svg += text(0, small ? y - 14 : y + 12, words, name === order ? 'b' : '') + text(small ? width : 0, small ? y - 14 : y + 29, cost, bad ? 's stop' : 's', small ? 'end' : 'start');
      groups.forEach(([from, to, kind]) => {
        const x = left + (from - 1) * cell, wide = (to - from + 1) * cell;
        svg += box(x, y + high + 3, wide - 2, 5, tone[kind], 2);
        if (name === order && kind !== 'tables') svg += text(within(x + wide / 2, small ? 0 : 42, width), y + high + 21, {cursor: small ? '' : t('bookmark', 'Lesezeichen', 'yer imi'), data: t('data', 'Daten', 'veri'), both: small ? t('both', 'beides', 'ikisi') : t('data and bookmark', 'Daten und Lesezeichen', 'veri ve yer imi')}[kind], 's', 'middle');
      });
      lost.forEach((names, index) => {
        const x = left + index * cell, wide = cell - 1.5, arm = Math.min(3, wide / 3);
        svg += box(x, y, wide, high, open ? (names.length ? 'stop' : 'ok') : 'rest', 2) + (open && names.length ? `<path class="l-white" style="stroke-width:1.6" d="M${(x + wide / 2 - arm).toFixed(1)} ${y + high / 2 - arm}l${2 * arm} ${2 * arm}m0 ${-2 * arm}l${-2 * arm} ${2 * arm}"/>` : '');
      });
      if (name === order) svg += struck(left + (at - 1) * cell - (small ? 0 : .7), y, cell - 1.5, high, small);
    });
    const base = small ? 282 : 236, {lost} = data[order], gone = lost[Math.min(kill, lost.length) - 1];
    svg += text(0, base + 6, t('In the end the database holds', 'Am Ende in der Datenbank', 'Sonunda veritabanında'), 'b');
    ['A', 'B', 'C'].forEach((name, index) => {
      const x = (small ? 22 : 236) + index * 44, y = small ? base + 34 : base + 1;
      svg += open && gone.includes(name) ? `<circle class="b-hole" cx="${x}" cy="${y}" r="14"/>` + text(x, y + 5, name, 'b stop', 'middle') : open ? bead('award' + name, x, y, name, 'ok', {r: 14}) : `<circle class="b-free" cx="${x}" cy="${y}" r="14"/>`;
    });
    const held = ['A', 'B', 'C'].filter(name => !gone.includes(name)).join(', ');
    return {svg, height: small ? base + 56 : base + 24, label: t(`Three orders of saving. ${ORDERS.map(([name, words]) => `${words.en}: ${data[name].lost.filter(names => names.length).length} of ${data[name].lost.length} kills lose an award`).join('. ')}. Chosen: before statement ${Math.min(kill, lost.length)}. In the end the database holds ${held}.`,
      `Drei Reihenfolgen beim Speichern. ${ORDERS.map(([name, words]) => `${words.de}: Bei ${data[name].lost.filter(names => names.length).length} von ${data[name].lost.length} Stopps geht eine Belohnung verloren`).join('. ')}. Gewählt: vor Anweisung ${Math.min(kill, lost.length)}. Am Ende in der Datenbank: ${held}.`,
      `Üç kayıt sırası. ${ORDERS.map(([name, words]) => `${words.tr}: ${data[name].lost.length} durdurmadan ${data[name].lost.filter(names => names.length).length} tanesi ödül kaybettiriyor`).join('. ')}. Seçilen: ${Math.min(kill, lost.length)}. deyimden önce. Sonunda veritabanında ${held} var.`)};
  },
  tell({order, kill}, {data}) {
    const {lost} = data[order], at = Math.min(kill, lost.length), gone = lost[at - 1], bad = lost.filter(names => names.length).length;
    const here = gone.length
      ? t(`Killed before statement ${at}: the bookmark says "done", but the page was never written. The next worker skips it, and award ${gone.join(' and ')} is lost.`, `Harter Stopp vor Anweisung ${at}: Das Lesezeichen sagt „fertig“, aber die Seite wurde nie geschrieben. Der nächste Worker überspringt sie, und Belohnung ${gone.join(' und ')} ist verloren.`, `${at}. deyimden önce durunca yer imi “tamam” diyor, ama sayfa hiç yazılmadı. Sıradaki işçi onu atlıyor ve ${gone.join(' ve ')} ödülü kayboluyor.`)
      : t(`Killed before statement ${at}: nothing is lost.`, `Harter Stopp vor Anweisung ${at}: Nichts geht verloren.`, `${at}. deyimden önce durunca kayıp yok.`);
    return both(here, order === 'before_data' ? t(`${bad} of ${lost.length} places cost an award.`, `${bad} von ${lost.length} Stellen kosten eine Belohnung.`, `${lost.length} yerden ${bad} tanesi bir ödüle mal oluyor.`)
      : order === 'after_data' ? t('In the worst case a page is read twice, and the event ID recognises it.', 'Schlimmstenfalls wird eine Seite zweimal gelesen, und die Event-ID deckt die Wiederholung auf.', 'En kötü ihtimalle bir sayfa iki kez okunur ve olay kimliği onu tanır.')
        : t('One transaction saves both or neither, so there is no gap to die in.', 'Eine Transaktion speichert beides oder nichts. Dazwischen bleibt keine Lücke für einen Absturz.', 'Tek işlem ikisini birden kaydeder ya da hiçbirini, arada ölünecek bir boşluk kalmaz.'));
  },
};

/* ---------- Bookmarks: streaming, simulator ---------- */

const offsets = {
  id: 'offsets', recorded: true, source: 'recorded',
  ask: t('Spark has worked through all 600 events. A second group, the audit, will read from the beginning and has not started yet. What is the lag of this group?', 'Spark hat alle 600 Events verarbeitet. Eine zweite Gruppe, das Audit, liest von Anfang an und hat noch nicht begonnen. Wie groß ist der Rückstand (Lag) dieser Gruppe?', 'Spark 600 olayın hepsini işledi. İkinci grup, denetim, baştan okuyacak ve henüz başlamadı. Bu grubun gecikmesi kaçtır?'),
  choices: [t('0, all is done', '0, alles ist fertig', '0, her şey bitti'), t('480', '480', '480'), t('600', '600', '600')], right: 2,
  start: {step: 0}, after: {step: 3}, play: {key: 'step', from: 0, to: 3, pace: 1100},
  controls: [{kind: 'slide', key: 'step', label: t('Moment', 'Moment', 'An'), min: 0, max: 4}],
  draw({step}, {small, width, data}) {
    const blocks = data.events / data.cap, left = 0, room = (width - left) / blocks, y = 46, high = 40, written = step < 2 ? 1 : blocks;
    const spark = [0, data.first, data.first, data.events, data.events][step], audit = step === 4 ? data.events : 0, x = events => left + events / data.cap * room;
    let svg = '';
    for (let index = 0; index < blocks; index++) svg += box(x(index * data.cap) + 2, y, room - 4, high, index < written ? 'rest' : 'free', 7) + (index < written ? text(x(index * data.cap) + room / 2, y + 25, `${index * data.cap + 1}–${(index + 1) * data.cap}`, small ? 's' : '', 'middle') : '');
    svg += box(x(0) + 2, y + high + 5, Math.max(0, x(spark) - 4), 8, 'ok', 4) + box(x(0) + 2, y + high + 17, Math.max(0, x(audit) - 4), 8, 'twin', 4);
    svg += flag('spark', x(spark) + (spark ? -2 : 3), y - 2, t('Spark checkpoint', 'Spark-Checkpoint', 'Spark kontrol noktası'), 'ok', {height: 14, left: spark > 300});
    svg += place('audit', x(audit) + (audit ? -2 : 3), y + high + 30, line('M0-4V16', 'twin') + `<rect class="b-twin" x="${audit ? -106 : 0}" y="16" width="106" height="21" rx="5"/>` + text(audit ? -53 : 53, 31, t('Audit group', 'Audit-Gruppe', 'Denetim grubu'), 's w', 'middle'));
    const end = written * data.cap, by = y + high + 92;
    svg += text(0, by, t(`Lag of Spark: ${end - spark}`, `Rückstand von Spark: ${end - spark}`, `Spark’ın gecikmesi: ${end - spark}`), end - spark ? 'b wait' : 'b ok') + text(small ? 0 : width, small ? by + 22 : by, t(`Lag of the audit group: ${end - audit}`, `Rückstand der Audit-Gruppe: ${end - audit}`, `Denetim grubunun gecikmesi: ${end - audit}`), end - audit ? 'b wait' : 'b ok', small ? 'start' : 'end');
    return {svg, height: by + (small ? 30 : 10), label: t(`The log holds ${end} events. Spark has read ${spark}, the audit group ${audit}.`, `Im Log stehen ${end} Events. Spark hat ${spark} gelesen, die Audit-Gruppe ${audit}.`, `Günlükte ${end} olay var. Spark ${spark}, denetim grubu ${audit} olay okudu.`)};
  },
  tell: ({step}, {data}) => [
    t(`${data.cap} events wait in the log. Nobody has read anything.`, `${data.cap} Events warten im Log. Noch hat niemand etwas gelesen.`, `Günlükte ${data.cap} olay bekliyor. Henüz kimse bir şey okumadı.`),
    t(`Spark reads ${data.first} events, writes its checkpoint and stops.`, `Spark liest ${data.first} Events, schreibt seinen Checkpoint und hält an.`, `Spark ${data.first} olay okuyor, kontrol noktasını yazıyor ve duruyor.`),
    t(`While Spark is away, ${data.peak} more events arrive.`, `Während Spark weg ist, kommen ${data.peak} weitere Events an.`, `Spark yokken ${data.peak} olay daha geliyor.`),
    t('Spark went on from its own checkpoint and is done. The audit group still has all 600 events in front of it, because it has its own bookmark. Both numbers are right.', 'Spark hat an seinem eigenen Checkpoint weitergemacht und ist fertig. Die Audit-Gruppe hat noch alle 600 Events vor sich, denn sie hat ihr eigenes Lesezeichen. Beide Zahlen stimmen.', 'Spark kendi kontrol noktasından devam etti ve bitirdi. Denetim grubunun önünde ise hâlâ 600 olayın hepsi var, çünkü yer imi ayrı. İki sayı da doğru.'),
    t('Now the audit group has read everything too, and its lag falls to zero.', 'Jetzt hat auch die Audit-Gruppe alles gelesen, und ihr Rückstand fällt auf null.', 'Şimdi denetim grubu da hepsini okudu ve gecikmesi sıfıra indi.'),
  ][step],
};

const bookmark = {
  id: 'bookmark', source: 'example',
  ask: t('Consumer A has written event 42 and dies before it commits. Where does consumer B start?', 'Consumer A hat Event 42 geschrieben und stürzt vor dem Commit ab. Wo fängt Consumer B an?', 'Tüketici A 42. olayı yazdı ve commit etmeden öldü. Tüketici B nereden başlar?'),
  choices: [t('At 42 again', 'Noch mal bei 42', 'Yeniden 42’den'), t('At 43', 'Bei 43', '43’ten'), t('At the beginning', 'Ganz am Anfang', 'En baştan')], right: 0,
  start: {step: 0}, after: {step: 3}, play: {key: 'step', from: 0, to: 3, pace: 1000},
  controls: [{kind: 'slide', key: 'step', label: t('Moment', 'Moment', 'An'), min: 0, max: 3}],
  draw({step}, {small, width}) {
    const cells = [40, 41, 42, 43], room = small ? 46 : 72, y = 64, x = index => index * room, sinkX = small ? 210 : 420, mark = step === 3 ? 3 : 2;
    let svg = text(0, 14, t('Partition 0', 'Partition 0', 'Bölüm 0'), 'b') + text(sinkX, 14, t('Table', 'Tabelle', 'Tablo'), 'b');
    cells.forEach((offset, index) => { svg += box(x(index) + 2, y, room - 4, 42, index < 3 ? 'rest' : 'free', 7) + (index < 3 ? text(x(index) + room / 2, y + 26, offset, 'b', 'middle') : ''); });
    svg += flag('commit', x(mark), y - 2, 'commit', 'ink', {height: 12, left: small && mark === 3});
    const who = step < 2 ? 'A' : 'B', alive = step !== 1;
    svg += place('consumer', x(2) + room / 2, y + 74, `<circle class="b-${alive ? 'sun' : 'ghost'}" r="16"/>` + text(0, 5, who, 'b', 'middle') + (alive ? '' : line('M-11-11l22 22', 'stop'))) + arrow(x(2) + room / 2, y + 56, x(2) + room / 2, y + 46, alive ? 'ink' : 'rest');
    svg += text(x(2) + room / 2 + 26, y + 79, [t('writes 42', 'schreibt 42', '42’yi yazıyor'), t('dies', 'stürzt ab', 'öldü'), t('reads 42 again', 'liest 42 noch mal', '42’yi yeniden okuyor'), t('commits 43', 'committet 43', '43’ü commit ediyor')][step], step === 1 ? 's stop' : 's');
    if (!small && step !== 1) svg += arrow(x(2) + 216, y + 74, sinkX - 10, step ? 104 : 64, 'soft');
    svg += box(sinkX, 26, width - sinkX, 96, 'field', 10);
    [40, 41, 42].forEach((offset, index) => { svg += bead('row' + offset, sinkX + (small ? 22 : 40) + index * (small ? 38 : 60), 60, offset, 'ok', {r: small ? 15 : 18}); });
    if (step >= 2) svg += bead('again', sinkX + (small ? 98 : 160), 100, '42', 'ghost', {r: 13}) + text(sinkX + (small ? 80 : 140), 105, t('known', 'bekannt', 'zaten var'), 's', 'end');
    return {svg, height: y + 98, label: t(`Offsets 40 to 42 are in the log. The commit stands before ${40 + mark}. The table holds one row for each of the three events.`, `Im Log stehen die Offsets 40 bis 42. Der Commit steht vor ${40 + mark}. Die Tabelle enthält für jedes der drei Events eine Zeile.`, `Günlükte 40–42 var. Commit ${40 + mark} öncesinde duruyor. Tabloda üç olayın her biri için bir satır var.`)};
  },
  tell: ({step}) => [
    t('Consumer A has written event 42 into the table. The commit still stands in front of it.', 'Consumer A hat Event 42 in die Tabelle geschrieben. Der Commit steht noch davor.', 'Tüketici A 42. olayı tabloya yazdı. Commit hâlâ onun önünde duruyor.'),
    t('A dies. The row is there, but nobody has moved the bookmark.', 'A stürzt ab. Die Zeile ist da, aber niemand hat das Lesezeichen weitergesetzt.', 'A öldü. Satır yerinde, ama yer imini kimse ilerletmedi.'),
    t('B begins at the bookmark and reads event 42 once more.', 'B fängt beim Lesezeichen an und liest Event 42 noch einmal.', 'B yer iminden başlıyor ve 42. olayı bir kez daha okuyor.'),
    t('B starts at the bookmark, not at the last written row. The table knows evt-042 already, so the repeat adds nothing. Only then the commit moves to 43.', 'B startet beim Lesezeichen, nicht bei der zuletzt geschriebenen Zeile. Die Tabelle kennt evt-042 schon, darum fügt die Wiederholung nichts hinzu. Erst danach rückt der Commit auf 43 vor.', 'B son yazılan satırdan değil, yer iminden başlar. Tablo evt-042’yi zaten tanıdığı için tekrar bir şey eklemez. Commit ancak ondan sonra 43’e geçer.'),
  ][step],
};

/* ---------- Resilience: when is late too late? ---------- */

const closes = second => (Math.floor(second / 10) + 1) * 10;
const watermark = {
  id: 'watermark', recorded: true, source: state => [5, 21].includes(state.late) ? 'recorded' : 'rule', note: t('The test sent events for second 5 and 21 after the watermark had reached 15', 'Der Test schickte Events für Sekunde 5 und 21, nachdem die Watermark 15 erreicht hatte', 'Test, filigran 15’e ulaştıktan sonra 5. ve 21. saniyeye ait olaylar gönderdi'),
  ask: t('The newest event is from second 25, so the watermark stands 10 seconds behind it, at 15. Now an event from second 5 arrives. What happens to it?', 'Das neueste Event stammt aus Sekunde 25. Die Watermark liegt 10 Sekunden dahinter, also bei 15. Jetzt kommt ein Event aus Sekunde 5 an. Was passiert damit?', 'En yeni olay 25. saniyeden, filigran 10 saniye geride, yani 15’te. Şimdi 5. saniyeye ait bir olay geliyor. Ona ne olur?'),
  choices: [t('It counts', 'Es zählt', 'Sayılır'), t('It is dropped', 'Es wird verworfen', 'Düşer'), t('The watermark moves back', 'Die Watermark geht zurück', 'Filigran geri gider')], right: 1,
  covered: t('Four windows of ten seconds. The watermark stands at 15, and a late event from second 5 arrives. It is covered which windows are closed.', 'Vier Fenster von je zehn Sekunden. Die Watermark steht bei 15, und ein verspätetes Event aus Sekunde 5 kommt an. Welche Fenster geschlossen sind, ist noch verdeckt.', 'On saniyelik dört pencere. Filigran 15’te ve 5. saniyeye ait geç bir olay geliyor. Hangi pencerelerin kapandığı henüz gizli.'),
  start: {late: 5},
  controls: [{kind: 'slide', key: 'late', label: t('Late event from second', 'Verspätetes Event aus Sekunde', 'Geç gelen olayın saniyesi'), min: 0, max: 24}],
  draw({late}, {small, width, data, open}) {
    const x = second => 6 + second * (width - 12) / 40, y = 60, high = 92, counts = closes(late) > data.behind;
    let svg = '';
    for (let from = 0; from < 40; from += 10) {
      const shut = closes(from) <= data.behind;
      svg += box(x(from) + 2, y, x(10) - x(0) - 4, high, open && shut ? 'rest' : 'card', 9) + (open ? text(x(from) + (small ? 7 : 12), y + high - 8, shut ? t('closed', 'zu', 'kapandı') : t('open', 'offen', 'açık'), shut ? 's' : 's ok') : '') + text(x(from), y + high + 18, from, 's', from ? 'middle' : 'start');
    }
    svg += text(x(40), y + high + 18, t('40 s', '40 s', '40 sn'), 's', 'end');
    for (const second of data.batches[0]) svg += bead('seen' + second, x(second), y + 20, second, 'ok', {r: 13});
    svg += place('watermark', x(data.behind), y - 6, line(`M0 0V${high + 10}`, 'wait')) + text(x(data.behind), y - 13, t(`watermark ${data.behind}`, `Watermark ${data.behind}`, `filigran ${data.behind}`), 'b wait', 'middle');
    const landed = open, ty = landed ? (counts ? y + 54 : y + high + 52) : 22;
    svg += bead('late', x(late), ty, late, landed ? (counts ? 'ok' : 'stop') : 'sun', {r: 14, mark: landed ? (counts ? 'ok' : 'stop') : 'wait'});
    if (landed && !counts) svg += text(x(late) + 26, y + high + 57, t('dropped', 'verworfen', 'düştü'), 'b stop');
    return {svg, height: y + high + 74, label: t(`Windows of ten seconds. The watermark stands at ${data.behind}, so the window from 0 to 10 is closed. An event from second ${late} ${counts ? 'counts' : 'is dropped'}.`,
      `Fenster von je zehn Sekunden. Die Watermark steht bei ${data.behind}, darum ist das Fenster von 0 bis 10 geschlossen. Ein Event aus Sekunde ${late} ${counts ? 'zählt' : 'wird verworfen'}.`,
      `On saniyelik pencereler. Filigran ${data.behind}’te, bu yüzden 0–10 penceresi kapalı. ${late}. saniyeye ait olay ${counts ? 'sayılır' : 'düşer'}.`)};
  },
  tell({late}, {data}) {
    const end = closes(late);
    if (end <= data.behind) return t(`Its window ended at ${end}, and the watermark has already passed that point. Spark has given the result away and forgets the event.`, `Sein Fenster endete bei ${end}, und die Watermark ist schon daran vorbei. Spark hat das Ergebnis bereits ausgegeben und verwirft das Event.`, `Penceresi ${end}. saniyede bitti ve filigran bu noktayı çoktan geçti. Spark sonucu teslim etmiş, bu olayı artık saymaz.`);
    return late < data.behind
      ? t(`The event is older than the watermark, and still it counts: its window runs until ${end} and is open. The window decides, not the event.`, `Das Event ist älter als die Watermark und zählt trotzdem: Sein Fenster läuft bis ${end} und ist noch offen. Das Fenster entscheidet, nicht das Event.`, `Olay filigrandan eski, yine de sayılıyor: penceresi ${end}. saniyeye kadar sürüyor ve hâlâ açık. Kararı olay değil, pencere verir.`)
      : t(`It comes out of order, but its window until ${end} is still open. It counts.`, `Es kommt nicht in der richtigen Reihenfolge, aber sein Fenster bis ${end} ist noch offen. Es zählt.`, `Sırasız geldi, ama ${end}. saniyede bitecek penceresi hâlâ açık. Sayılır.`);
  },
};

/* ---------- Spark Explorer: three runs are few ---------- */

const RUNS = {join: t('Join', 'Join', 'Birleştirme'), salting: t('Salting', 'Salting', 'Tuzlama'), aqe: t('AQE', 'AQE', 'AQE'), cache: t('Cache', 'Cache', 'Önbellek'), repartition: t('Partitions', 'Partitionen', 'Bölümleme'), pruning: t('Pruning', 'Pruning', 'Budama')};
export const apart = plans => Math.max(...plans[0].ms) < Math.min(...plans[1].ms) || Math.max(...plans[1].ms) < Math.min(...plans[0].ms);
const runs = {
  id: 'runs', recorded: true, source: 'recorded', note: t('Each dot is one run on one computer', 'Jeder Punkt ist ein Lauf auf einem einzigen Rechner', 'Her nokta tek bir bilgisayardaki tek bir koşudur'),
  ask: t('One plan took 310, 333 and 383 ms. The other took 259, 399 and 1026 ms. Which one is faster?', 'Ein Plan brauchte 310, 333 und 383 ms. Der andere brauchte 259, 399 und 1026 ms. Welcher ist schneller?', 'Bir plan 310, 333 ve 383 ms sürdü. Diğeri 259, 399 ve 1026 ms. Hangisi daha hızlı?'),
  choices: [t('The first', 'Der erste', 'Birincisi'), t('The second', 'Der zweite', 'İkincisi'), t('Three runs cannot tell', 'Drei Läufe reichen nicht', 'Üç koşu bunu göstermez')], right: 2,
  covered: t('Three runs of each plan as dots on one time scale. Five more experiments are covered.', 'Drei Läufe jedes Plans als Punkte auf einer gemeinsamen Zeitachse. Fünf weitere Experimente sind noch verdeckt.', 'Her planın üç koşusu, aynı zaman ölçeğinde birer nokta. Beş deney daha henüz kapalı.'),
  start: {},
  draw(state, {small, width, data, open}) {
    const shown = open ? data : data.filter(entry => entry.id === 'pruning'), left = small ? 0 : 118, right = small ? 0 : 108, x = ms => left + 8 + ms * (width - left - right - 16) / 1900, step = small ? 66 : 48;
    let svg = '';
    for (const ms of [0, 500, 1000, 1500]) svg += line(`M${x(ms)} 20V${24 + shown.length * step}`, 'hair') + text(x(ms), 13, ms ? count(ms) : '0 ms', 's', ms ? 'middle' : 'start');
    shown.forEach((entry, row) => {
      const y = 38 + row * step + (small ? 14 : 0), clear = apart(entry.plans);
      svg += text(0, small ? y - 12 : y + 12, RUNS[entry.id], 'b halo') + (open ? text(width, small ? y - 12 : y + 12, clear ? t('clear', 'klar', 'net') : t('undecided', 'offen', 'belirsiz'), clear ? 'b ok' : 'b wait', 'end') : '');
      entry.plans.forEach((plan, index) => {
        const ly = y + index * 17, low = Math.min(...plan.ms), high = Math.max(...plan.ms);
        svg += line(`M${x(low)} ${ly}H${x(high)}`, index ? 'twin' : 'soft') + plan.ms.map(ms => `<circle class="b-${index ? 'twin' : 'rest'}" stroke="currentColor" stroke-width="1.4" cx="${x(ms).toFixed(1)}" cy="${ly}" r="5.5"/>`).join('');
      });
    });
    const base = 40 + shown.length * step + (small ? 14 : 0);
    svg += `<circle class="b-rest" stroke="currentColor" stroke-width="1.4" cx="${left + 14}" cy="${base}" r="5.5"/>` + text(left + 26, base + 5, t('first plan', 'erster Plan', 'ilk plan'), 's') +
      `<circle class="b-twin" stroke="currentColor" stroke-width="1.4" cx="${left + 118}" cy="${base}" r="5.5"/>` + text(left + 130, base + 5, t('changed plan', 'geänderter Plan', 'değiştirilen plan'), 's');
    return {svg, height: base + 12, label: t(`Run times of two plans in ${amount(shown.length, 'experiment')}. Clearly apart: ${shown.filter(entry => apart(entry.plans)).map(entry => RUNS[entry.id].en).join(', ') || 'none'}.`,
      `Laufzeiten zweier Pläne in ${amount(shown.length, 'Experiment', 'Experimenten')}. Klar getrennt: ${shown.filter(entry => apart(entry.plans)).map(entry => RUNS[entry.id].de).join(', ') || 'keins'}.`,
      `${shown.length} deneyde iki planın süreleri. Net biçimde ayrılanlar: ${shown.filter(entry => apart(entry.plans)).map(entry => RUNS[entry.id].tr).join(', ') || 'yok'}.`)};
  },
  tell: (state, {data}) => {
    const clear = data.filter(entry => apart(entry.plans)).map(entry => RUNS[entry.id]);
    return t(`The runs of one plan differ by almost four times, so the dots of both plans mix. Only ${clear.map(words => words.en.toLowerCase()).join(' and ')} are clearly apart. Before you say "faster", look at the spread.`,
      `Die Läufe eines Plans unterscheiden sich um fast das Vierfache, darum mischen sich die Punkte beider Pläne. Nur bei ${clear.map(words => `„${words.de}“`).join(' und ')} liegen sie klar auseinander. Bevor du „schneller“ sagst, sieh dir die Streuung an.`,
      `Aynı planın koşuları arasında neredeyse dört kat fark var, iki planın noktaları birbirine karışıyor. Yalnızca ${clear.map(words => words.tr.toLocaleLowerCase('tr')).join(' ve ')} net biçimde ayrılıyor. “Daha hızlı” demeden önce dağılıma bak.`);
  },
};

/* ---------- Notebook: files never change ---------- */

const delta = {
  id: 'delta', recorded: true, source: 'recorded', note: t('Delta Lake 4.0.1 on one computer, without deletion vectors', 'Delta Lake 4.0.1 auf einem Rechner, ohne Deletion Vectors', 'Tek bilgisayarda Delta Lake 4.0.1, deletion vector olmadan'),
  ask: t('A table has 400 rows in two files. You change one single row. How many rows does MERGE write?', 'Eine Tabelle hat 400 Zeilen in zwei Dateien. Du änderst eine einzige Zeile. Wie viele Zeilen schreibt MERGE?', 'Tabloda iki dosyada 400 satır var. Tek bir satırı değiştiriyorsun. MERGE kaç satır yazar?'),
  choices: [t('1', '1', '1'), t('200', '200', '200'), t('400', '400', '400')], right: 1,
  start: {version: 1}, after: {version: 2}, play: {key: 'version', from: 1, to: 2, pace: 1000},
  controls: [{kind: 'slide', key: 'version', label: t('Table version', 'Tabellenversion', 'Tablo sürümü'), min: 0, max: 2, show: version => 'v' + version}],
  draw({version}, {small, width, data, open}) {
    const files = [...Array.from({length: 8}, (_, index) => ({id: 's' + index, born: 0, gone: 1, rows: 50})), {id: 'big0', born: 1, gone: 2, rows: 200}, {id: 'big1', born: 1, gone: 9, rows: 200}, {id: 'new', born: 2, gone: 9, rows: 200, changed: true}];
    const unit = small ? 34 : 46, y = 26;
    let svg = '';
    const tile = (file, x, top, wide, high) => {
      const here = file.born <= version && version < file.gone, dead = version >= file.gone, future = file.born > version;
      if (future) return '';
      let dots = '';
      if (file.rows === 200) for (let row = 0; row < 40; row++) if (here || row < 10 || row > 29) dots += `<circle class="b-${file.changed && row === 17 ? 'wait' : here ? 'white' : 'rest'}" cx="${x + 14 + row % 10 * (wide - 28) / 9}" cy="${top + 15 + Math.floor(row / 10) * (high - 30) / 3}" r="${file.changed && row === 17 ? 5 : 2.6}"/>`;
      return box(x, top, wide, high, here ? 'ok' : 'free', 8) + dots + (dead ? text(x + wide / 2, top + high / 2 + 5, file.rows === 200 ? t('kept for v1', 'bleibt für v1', 'v1 için duruyor') : '', 's halo', 'middle') : file.rows === 50 ? text(x + wide / 2, top + high / 2 + 5, file.rows, 's w', 'middle') : '');
    };
    svg += text(0, 15, t('8 small files', '8 kleine Dateien', '8 küçük dosya'), 's');
    files.slice(0, 8).forEach((file, index) => { svg += tile(file, index % (small ? 8 : 4) * (unit + 5), y + (small ? 0 : Math.floor(index / 4) * (unit + 5)), unit, unit); });
    const left = small ? 0 : 232, top = small ? y + 72 : y, wide = small ? 104 : 126, high = 97;
    if (version >= 1) svg += text(left, top - 11, open ? t('2 larger files with 200 rows each', '2 größere Dateien mit je 200 Zeilen', '200’er satırlık 2 büyük dosya') : t('2 larger files', '2 größere Dateien', '2 büyük dosya'), 's');
    files.slice(8).forEach((file, index) => { svg += tile(file, left + index * (wide + 8), top, wide, high); });
    if (version === 2) svg += text(left + 3 * wide + 16, top + high + 19, t(`${data.copied} copied, ${data.updated} new`, `${data.copied} kopiert, ${data.updated} neu`, `${data.copied} kopya, ${data.updated} yeni`), 'b wait', 'end');
    const now = version === 0 ? 8 : 2;
    return {svg, height: top + high + 28, label: t(`Version ${version} of the table is a list of ${now} files${open ? ` with ${data.rows / now} rows each` : ''}. Older files stay for older versions.`, `Version ${version} der Tabelle ist eine Liste von ${now} Dateien${open ? ` mit je ${data.rows / now} Zeilen` : ''}. Ältere Dateien bleiben für ältere Versionen liegen.`, `Tablonun ${version}. sürümü ${open ? `her birinde ${data.rows / now} satır olan ` : ''}${now} dosyalık bir listedir. Eski dosyalar eski sürümler için kalır.`)};
  },
  tell: ({version}, {data}) => [
    t('Version 0 is a list of eight small files. This is what the table looked like after the first write.', 'Version 0 ist eine Liste von acht kleinen Dateien. So sah die Tabelle nach dem ersten Schreiben aus.', 'v0 sekiz küçük dosyanın listesi. Tablo ilk yazmadan sonra böyleydi.'),
    t('OPTIMIZE wrote two larger files and took the small ones off the list. They are still on the disk, so version 0 stays readable.', 'OPTIMIZE hat zwei größere Dateien geschrieben und die kleinen von der Liste gestrichen. Sie liegen noch auf der Platte, darum bleibt Version 0 lesbar.', 'OPTIMIZE iki büyük dosya yazdı ve küçükleri listeden çıkardı. Hâlâ diskte dururlar, bu yüzden v0 okunabilir kalır.'),
    t(`A file never changes. To change ${data.updated} row, MERGE writes a new file with ${data.updated + data.copied} rows and copies ${data.copied} of them. The old file stays for version 1.`, `Eine Datei ändert sich nie. Um ${amount(data.updated, 'Zeile', 'Zeilen')} zu ändern, schreibt MERGE eine neue Datei mit ${data.updated + data.copied} Zeilen und kopiert davon ${data.copied}. Die alte Datei bleibt für Version 1.`, `Bir dosya hiç değişmez. MERGE ${data.updated} satırı değiştirmek için ${data.updated + data.copied} satırlık yeni bir dosya yazar, ${data.copied} satırı kopyalar. Eski dosya v1 için durur.`),
  ][version],
};

/* ---------- Reliability: whole, undamaged and still wrong ---------- */

const FAULTS = [['late', t('Late event', 'Event verspätet', 'Geç olay')], ['missing', t('Missing file', 'Datei fehlt', 'Eksik dosya')], ['corrupt', t('Damaged file', 'Datei beschädigt', 'Bozuk dosya')]];
const late = {
  id: 'late', recorded: true, source: 'recorded',
  ask: t('The file of 11:00 is whole and undamaged. After it was written, one more event for 11:00 arrives in the source. Which check notices?', 'Die Datei von 11:00 ist vollständig und unbeschädigt. Nachdem sie geschrieben wurde, kommt in der Quelle noch ein Event für 11:00 an. Welche Prüfung bemerkt das?', '11:00 dosyası eksiksiz ve sağlam. O yazıldıktan sonra kaynağa 11:00’e ait bir olay daha geliyor. Bunu hangi kontrol fark eder?'),
  choices: [t('The checksum of the file', 'Die Prüfsumme der Datei', 'Dosyanın sağlama toplamı'), t('The comparison with the source', 'Der Abgleich mit der Quelle', 'Kaynakla karşılaştırma'), t('None, it is lost', 'Keine, es ist verloren', 'Hiçbiri, kaybolur')], right: 1,
  start: {fault: 'late', step: 1}, lab: {fault: 'input[name=scenario]'}, after: {step: 2}, play: {key: 'step', from: 0, to: 2, pace: 1000},
  controls: [{kind: 'pick', key: 'fault', label: t('Fault', 'Fehler', 'Hata'), options: FAULTS}, {kind: 'slide', key: 'step', label: t('Moment', 'Moment', 'An'), min: 0, max: 3}],
  draw({fault, step}, {small, width, data, open}) {
    const run = data[fault], room = small ? 98 : 176, mid = small ? 104 : 226, hours = ['11:00', '12:00'], gateX = small ? 214 : 470, repaired = step === 3;
    let svg = text(small ? 0 : 60, 14, t('Source', 'Quelle', 'Kaynak'), 'b') + text(small ? mid : mid + 60, 14, t('File', 'Datei', 'Dosya'), 'b') + text(gateX, 14, t('Checks', 'Prüfungen', 'Kontroller'), 'b');
    hours.forEach((hour, row) => {
      const y = 28 + row * 76, own = row === 0 && step > 0, rows = row === 0 && fault === 'late' && step > 0 ? 4 : 3, inFile = row === 0 ? (repaired ? rows : 3) : 3;
      const broken = own && !repaired && fault !== 'late', gone = broken && fault === 'missing', r = small ? 8 : 12, gap = small ? 21 : 32, left = small ? 0 : 60;
      if (!small) svg += text(0, y + 32, hour, 'b');
      svg += box(left, y, room - (small ? 6 : 20), 54, 'field', 9) + box(mid + (small ? 0 : 60), y, room - (small ? 6 : 20), 54, gone ? 'hole' : broken ? 'bad' : own && fault === 'late' && !repaired && open ? 'late' : 'good', 9);
      for (let index = 0; index < rows; index++) svg += bead(`source${row}-${index}`, left + 16 + index * gap, y + 27, '', index === 3 ? 'wait' : 'ok', {r});
      if (!gone) for (let index = 0; index < inFile; index++) svg += bead(`file${row}-${index}`, mid + (small ? 0 : 60) + 16 + index * gap, y + 27, broken ? '✗' : '', broken ? 'stop' : index === 3 ? 'wait' : 'ok', {r});
      if (small) svg += text(mid + room - 12, y + 68, hour, 's', 'end');
    });
    const checks = [['report', t('File whole?', 'Datei intakt?', 'Dosya sağlam mı?')], ['archive', t('Same as source?', 'Wie in der Quelle?', 'Kaynakla aynı mı?')]];
    svg += box(gateX - 9, 28, width - gateX + 8, 130, 'free', 10);
    checks.forEach(([gate, words], row) => {
      // The report stops at the first check that fails. The second one never runs then.
      const y = 62 + row * 58, reached = open && step >= 2 && (repaired || gate === 'report' || run.gate === 'archive'), ok = repaired || run.gate !== gate;
      svg += reached ? lamp(gateX + 13, y, ok) : `<circle class="b-free" cx="${gateX + 13}" cy="${y}" r="13"/>`;
      svg += lines(gateX + (small ? 32 : 34), y - (small ? 4 : -5), words, small ? 82 : 130, reached && !ok ? 's stop' : 's', 'start', 14);
      if (open && step >= 2 && !reached) svg += text(gateX + (small ? 32 : 34), y + (small ? 26 : 21), t('not reached', 'entfällt', 'sıra gelmedi'), 's');
    });
    const hurt = step > 0 && !repaired, inSource = run.before + (fault === 'late' && step > 0 ? 1 : 0), inFiles = repaired ? run.after : hurt && fault !== 'late' ? run.before - 3 : run.before;
    const damaged = hurt && fault === 'corrupt' ? t(' One of the two files is damaged.', ' Eine der beiden Dateien ist beschädigt.', ' İki dosyadan biri bozuk.')
      : hurt && open && fault === 'late' ? t(' The file of 11:00 lacks one event.', ' In der Datei von 11:00 fehlt ein Event.', ' 11:00 dosyasında bir olay eksik.') : t('', '', '');
    return {svg, height: 182, label: t(`Two hours, each with a source and a file. The source holds ${inSource} events, the readable files ${inFiles}.${damaged.en}${step >= 2 ? ` The ${run.gate === 'archive' ? 'comparison with the source' : 'check of the file'} ${repaired ? 'passes again' : 'stops the report'}.` : ''}`,
      `Zwei Stunden, jede mit einer Quelle und einer Datei. Die Quelle enthält ${inSource} Events, die lesbaren Dateien enthalten ${inFiles}.${damaged.de}${step >= 2 ? ` ${run.gate === 'archive' ? 'Der Abgleich mit der Quelle' : 'Die Prüfung der Datei'} ${repaired ? 'ist wieder in Ordnung' : 'stoppt den Bericht'}.` : ''}`,
      `İki saat, her birinin kaynağı ve dosyası var. Kaynakta ${inSource}, okunabilen dosyalarda ${inFiles} olay var.${damaged.tr}${step >= 2 ? ` ${run.gate === 'archive' ? 'Kaynakla karşılaştırma' : 'Dosya kontrolü'} ${repaired ? 'yeniden geçiyor' : 'raporu durduruyor'}.` : ''}`)};
  },
  tell({fault, step}, {data}) {
    const run = data[fault];
    if (step === 0) return t(`Both hours hold three events, in the source and in the files. ${run.before} of ${run.before} match.`, `Beide Stunden enthalten drei Events, in der Quelle und in den Dateien. ${run.before} von ${run.before} stimmen überein.`, `İki saatte de üçer olay var, hem kaynakta hem dosyalarda. ${run.before} olayın ${run.before} tanesi tutuyor.`);
    if (step === 3) return t('The repair rebuilt 11:00 from the source and left 12:00 alone. A second repair would change nothing.', 'Die Reparatur hat 11:00 aus der Quelle neu aufgebaut und 12:00 in Ruhe gelassen. Eine zweite Reparatur würde nichts mehr ändern.', 'Onarım 11:00 saatini kaynaktan yeniden kurdu, 12:00’ye dokunmadı. İkinci bir onarım hiçbir şeyi değiştirmezdi.');
    if (step === 2) return fault === 'late'
      ? t('The checksum has nothing to complain about: the file is exactly what was written. Only the comparison with the source finds the fourth event.', 'Die Prüfsumme hat nichts zu beanstanden: Die Datei ist genau so, wie sie geschrieben wurde. Erst der Abgleich mit der Quelle findet das vierte Event.', 'Sağlama toplamının diyeceği bir şey yok: dosya tam yazıldığı gibi. Dördüncü olayı ancak kaynakla karşılaştırma buluyor.')
      : t('This time the first check stops the report, before anybody sees a wrong number. The second one never runs.', 'Diesmal stoppt schon die erste Prüfung den Bericht, bevor jemand eine falsche Zahl sieht. Die zweite läuft gar nicht erst.', 'Bu kez raporu ilk kontrol durduruyor, kimse yanlış bir sayı görmeden. İkincisine sıra gelmiyor.');
    return {late: t('A fourth event for 11:00 has reached the source. The file does not know it.', 'Ein viertes Event für 11:00 ist in der Quelle angekommen. Die Datei weiß nichts davon.', '11:00’e ait dördüncü olay kaynağa ulaştı. Dosyanın bundan haberi yok.'),
      missing: t('The file of 11:00 is gone. The report must not treat the hour as empty.', 'Die Datei von 11:00 ist weg. Der Bericht darf die Stunde nicht als leer behandeln.', '11:00 dosyası yok. Rapor bu saati boş saymamalı.'), corrupt: t('The file of 11:00 is damaged. Its checksum no longer fits.', 'Die Datei von 11:00 ist beschädigt. Ihre Prüfsumme passt nicht mehr.', '11:00 dosyası bozuk. Sağlama toplamı artık tutmuyor.')}[fault];
  },
};

/* ---------- Lakehouse: three layers ---------- */

const layers = {
  id: 'layers', source: 'simulation',
  ask: t('Purchase 2 arrives twice in the first batch. How often does it stand in the Silver layer?', 'Kauf 2 kommt im ersten Batch zweimal an. Wie oft steht er in der Silver-Schicht?', '2 numaralı satın alma ilk partide iki kez geliyor. Silver katmanında kaç kez durur?'),
  choices: [t('Twice', 'Zweimal', 'İki kez'), t('Once', 'Einmal', 'Bir kez'), t('Never', 'Gar nicht', 'Hiç')], right: 1,
  start: {batch: 1, silver: 0}, after: {silver: 1},
  controls: [{kind: 'slide', key: 'batch', label: t('Batches', 'Batches', 'Parti'), min: 1, max: 3}],
  draw({batch}, {small, width, open}) {
    const bronze = batches.slice(0, batch).flat(), seen = new Set(), silver = [], notes = new Map();
    bronze.forEach((row, index) => {
      if (row[2] <= 0) notes.set(index, 'stop');
      else if (seen.has(row[0])) notes.set(index, 'ghost');
      else { seen.add(row[0]); silver.push({row, index}); }
    });
    const r = small ? 13 : 16, gap = small ? 34 : 50, from = small ? 66 : 118, high = 52, y = [8, 82, 156]; // On a phone the name of a layer stands beside the lines.
    const shelf = (row, name, sub) => box(small ? 0 : 88, y[row], width - (small ? 0 : 88), high, 'field', 10) + text(0, small ? y[row] - 4 : y[row] + 24, name, 'b') + (small || !sub ? '' : text(0, y[row] + 41, sub, 's'));
    const shift = small ? 14 : 0;
    y.forEach((_, row) => { y[row] += shift * (row + 1); });
    let svg = shelf(0, 'Bronze', t('everything', 'alles', 'her şey')) + shelf(1, 'Silver', open ? t('each once', 'je einmal', 'birer kez') : '') + shelf(2, 'Gold', t('the sum', 'die Summe', 'toplam'));
    bronze.forEach((row, index) => { svg += bead('bronze' + index, from + index * gap, y[0] + high / 2, row[0], open && notes.get(index) || 'ok', {r, mark: open && notes.has(index) ? (notes.get(index) === 'stop' ? 'stop' : 'wait') : undefined}); });
    if (open) {
      silver.forEach(({row, index}, place) => { svg += line(`M${from + index * gap} ${y[0] + high / 2 + r + 2}L${from + place * gap} ${y[1] + high / 2 - r - 2}`, 'soft') + bead('silver' + row[0], from + place * gap, y[1] + high / 2, row[0], 'ok', {r}); });
      svg += text(small ? 12 : 106, y[2] + 34, money(sum(silver.map(({row}) => row[2]))), 'l');
      if (!small) svg += text(230, y[2] + 32, t(`from ${silver.length} purchases`, `aus ${silver.length} Käufen`, `${silver.length} satın almadan`), 's');
    } else svg += text(small ? 12 : 106, y[1] + 32, '?', 'l') + text(small ? 12 : 106, y[2] + 34, '?', 'l');
    return {svg, height: y[2] + high + 6, label: t(`Bronze holds ${bronze.length} rows, Silver ${open ? silver.length : 'an unknown number of'} purchases${open ? `, Gold shows ${money(sum(silver.map(({row}) => row[2])))}` : ''}.`,
      `Bronze enthält ${bronze.length} Zeilen, Silver ${open ? silver.length : 'eine unbekannte Zahl von'} ${open ? 'Käufe' : 'Käufen'}${open ? `, Gold zeigt ${money(sum(silver.map(({row}) => row[2])))}` : ''}.`,
      `Bronze katmanında ${bronze.length} satır var${open ? `, Silver’da ${silver.length} satın alma. Gold ${money(sum(silver.map(({row}) => row[2])))} gösteriyor` : ''}.`)};
  },
  tell: ({batch}) => batch === 1
    ? t('Bronze keeps the repeat and even the row with a negative price, so that you can always look back. Silver takes each valid purchase once.', 'Bronze behält die Wiederholung und sogar die Zeile mit dem negativen Preis, damit du jederzeit zurückschauen kannst. Silver übernimmt jeden gültigen Kauf einmal.', 'Bronze tekrarı, hatta eksi fiyatlı satırı bile saklar, böylece geriye dönüp bakabilirsin. Silver her geçerli satın almayı bir kez alır.')
    : t('A later batch brings purchase 1 again. Silver already knows it, so the sum does not grow.', 'Ein späterer Batch bringt Kauf 1 noch einmal. Silver kennt ihn schon, darum wächst die Summe nicht.', 'Sonraki partide 1 numaralı satın alma yeniden geliyor. Silver onu zaten tanıyor, bu yüzden toplam artmıyor.'),
};

/* ---------- Workspace: one pointer ---------- */

const pointer = {
  id: 'pointer', recorded: true, source: 'recorded', note: t('The recorded run was cancelled after its first row', 'Der aufgezeichnete Lauf wurde nach seiner ersten Zeile abgebrochen', 'Kaydedilen koşu ilk satırdan sonra iptal edildi'),
  ask: t('A run writes a new result and dies after the first row. What do the readers see now?', 'Ein Lauf schreibt ein neues Ergebnis und stürzt nach der ersten Zeile ab. Was sehen die Leser jetzt?', 'Bir çalıştırma yeni sonucu yazarken ilk satırdan sonra ölüyor. Okuyucular şimdi ne görür?'),
  choices: [t('The half-written result', 'Das halb fertige Ergebnis', 'Yarım kalan sonucu'), t('The old, whole result', 'Das alte, ganze Ergebnis', 'Eski ve bütün sonucu'), t('Nothing', 'Nichts', 'Hiçbir şey')], right: 1,
  covered: t('Two results. The first is whole, the second has 1 of 3 rows. It is covered which one the pointer shows.', 'Zwei Ergebnisse. Das erste ist vollständig, das zweite hat 1 von 3 Zeilen. Auf welches der Zeiger zeigt, ist noch verdeckt.', 'İki sonuç. Birincisi bütün, ikincisinde 3 satırdan 1 tanesi var. İşaretçinin hangisini gösterdiği henüz kapalı.'),
  start: {rows: 1, end: 'killed'},
  controls: state => [{kind: 'pick', key: 'end', label: t('The run', 'Der Lauf', 'Çalıştırma'), options: [['killed', t('dies', 'stürzt ab', 'ölüyor')], ['done', t('finishes', 'wird fertig', 'bitiyor')]]}, ...(state.end === 'killed' ? [{kind: 'slide', key: 'rows', label: t('Rows written', 'Zeilen geschrieben', 'Yazılan satır'), min: 0, max: 2}] : [])],
  draw({rows, end}, {small, width, data, open}) {
    const room = small ? 158 : 224, right = width - room, y = 26, done = end === 'done', written = done ? data.awards : rows, target = done && open ? right : 0;
    const folder = (x, name, have, tone, sub) => {
      let inside = box(x, y, room, 78, tone, 12) + text(x + room / 2, 15, name, 'b', 'middle') + text(x + room / 2, y + 68, sub, 's', 'middle');
      for (let index = 0; index < data.awards; index++) {
        const bx = x + room / 2 + (index - 1) * (small ? 40 : 52);
        inside += index < have ? bead(name.en + index, bx, y + 28, 'ABC'[index], 'ok', {r: 15}) : `<circle class="b-free" cx="${bx}" cy="${y + 28}" r="15"/>`;
      }
      return inside;
    };
    let svg = folder(0, t('Result 1', 'Ergebnis 1', '1. sonuç'), data.awards, 'good', t(`${data.points} points`, `${data.points} Punkte`, `${data.points} puan`)) + folder(right, t('Result 2', 'Ergebnis 2', '2. sonuç'), written, done ? 'good' : 'late', done ? t(`${data.points} points`, `${data.points} Punkte`, `${data.points} puan`) : t('unfinished', 'nicht fertig', 'bitmedi'));
    if (!done) svg += line(`M${right + room - 14} ${y - 4}l-7 13h12l-8 14`, 'stop');
    const px = open ? target + room / 2 : width / 2;
    svg += place('pointer', px, y + 90, line('M0 30V0M-7 9L0 0L7 9', 'ink') + box(-44, 30, 88, 24, 'sun', 7) + text(0, 47, t('current', 'aktuell', 'güncel'), 'b', 'middle'));
    if (!open) svg += text(width / 2 + 56, y + 137, '?', 'l');
    svg += open ? text(small ? 0 : target ? px - 58 : px + 58, small ? y + 172 : y + 137, t(`Readers: ${data.points} points`, `Leser: ${data.points} Punkte`, `Okuyucular: ${data.points} puan`), 'b ok', target && !small ? 'end' : 'start') : '';
    return {svg, height: y + (small ? 182 : 152), label: t(`Two results. The first is whole. The second has ${written} of ${data.awards} rows. The pointer shows the ${done && open ? 'second' : 'first'} one.`, `Zwei Ergebnisse. Das erste ist vollständig. Das zweite hat ${written} von ${data.awards} Zeilen. Der Zeiger zeigt auf das ${done && open ? 'zweite' : 'erste'}.`, `İki sonuç. Birincisi bütün. İkincisinde ${data.awards} satırdan ${written} tanesi var. İşaretçi ${done && open ? 'ikinciyi' : 'birinciyi'} gösteriyor.`)};
  },
  tell: ({end}) => end === 'done'
    ? t('Only when the new result is whole does the pointer move, in one single step. Nobody ever sees a mixture.', 'Erst wenn das neue Ergebnis vollständig ist, springt der Zeiger, in einem einzigen Schritt. Niemand sieht je eine Mischung.', 'Yeni sonuç ancak bütünlenince işaretçi tek adımda ona geçer. Kimse hiçbir zaman karışık bir sonuç görmez.')
    : t('Readers follow the pointer, and it still shows the old result. The unfinished folder is invisible to them and gets thrown away.', 'Die Leser folgen dem Zeiger, und der zeigt noch auf das alte Ergebnis. Den unfertigen Ordner sehen sie nicht, und er wird weggeworfen.', 'Okuyucular işaretçiyi izler, o da hâlâ eski sonucu gösterir. Yarım klasörü kimse görmez ve o silinir.'),
};

/* ---------- Analytics: players by day ---------- */

export const activeIn = (players, days) => players.filter(row => row.slice(-days).includes('1')).length;
export const daySum = (players, days) => sum(players.map(row => [...row.slice(-days)].filter(sign => sign === '1').length));
const actives = {
  id: 'actives', recorded: true, source: 'simulation', note: t('One row is one player, one column is one day, a dot is a day with a visit', 'Eine Zeile ist ein Spieler, eine Spalte ein Tag, ein Punkt ein Tag mit Besuch', 'Bir satır bir oyuncu, bir sütun bir gün, nokta ise girilen gündür'),
  ask: t('Add up the daily players of the last 7 days and you get 111. How many different players visited in this week?', 'Zähl die täglichen Spieler der letzten 7 Tage zusammen, und du kommst auf 111. Wie viele verschiedene Spieler waren in dieser Woche da?', 'Son 7 günün günlük oyuncularını toplarsan 111 çıkar. Bu hafta kaç farklı oyuncu girdi?'),
  choices: [t('111', '111', '111'), t('56', '56', '56'), t('16', '16', '16')], right: 1,
  start: {days: 7},
  controls: [{kind: 'pick', key: 'days', label: t('Window', 'Fenster', 'Pencere'), options: [[1, t('1 day, DAU', '1 Tag, DAU', '1 gün, DAU')], [7, t('7 days, WAU', '7 Tage, WAU', '7 gün, WAU')], [30, t('30 days, MAU', '30 Tage, MAU', '30 gün, MAU')]]}],
  draw({days}, {small, width, data, open}) {
    const {players} = data, right = small ? 0 : 128, cell = (width - right) / data.days, high = small ? 3.9 : 4.3, top = 24, from = (data.days - days) * cell;
    let svg = box(from, top - 4, days * cell, players.length * high + 8, 'sun', 4), dots = '';
    players.forEach((row, index) => {
      const hit = row.slice(-days).includes('1');
      if (open && hit && !small) svg += box(width - right + 8, top + index * high, 18, high - 1, 'ok', 1);
      [...row].forEach((sign, day) => { if (sign === '1') dots += `<rect class="b-${day >= data.days - days ? (open ? 'ok' : 'ink') : 'rest'}" x="${(day * cell + 1).toFixed(1)}" y="${(top + index * high).toFixed(1)}" width="${(cell - 2).toFixed(1)}" height="${high - 1}" rx="1"/>`; });
    });
    svg += dots + text(0, 13, t('1 January', '1. Januar', '1 Ocak'), 's') + text(width - right, 13, t('15 February', '15. Februar', '15 Şubat'), 's', 'end');
    const base = top + players.length * high + 26, visits = daySum(players, days), people = activeIn(players, days);
    if (!small) svg += text(width - right + 34, top + 40, open ? people : '?', 'xl') + text(width - right + 34, top + 60, t('players', 'Spieler', 'oyuncu'), 's') + text(width - right + 34, top + 110, visits, 'l') + text(width - right + 34, top + 128, t('active days', 'aktive Tage', 'aktif gün'), 's');
    else svg += text(0, base, t(`${visits} active days, ${open ? people : '?'} players`, `${visits} aktive Tage, ${open ? people : '?'} Spieler`, `${visits} aktif gün, ${open ? people : '?'} oyuncu`), 'b');
    return {svg, height: small ? base + 8 : base - 10, label: t(`A grid of ${players.length} players and ${data.days} days. In the last ${amount(days, 'day')}: ${amount(visits, 'active day')}${open ? ` of ${amount(people, 'different player')}` : ''}.`, `Ein Raster aus ${players.length} Spielern und ${data.days} Tagen. ${days === 1 ? 'Am letzten Tag' : `In den letzten ${days} Tagen`}: ${amount(visits, 'aktiver Tag', 'aktive Tage')}${open ? ` von ${people === 1 ? 'einem Spieler' : `${people} verschiedenen Spielern`}` : ''}.`, `${players.length} oyuncu ve ${data.days} günlük tablo. Son ${days} günde ${visits} aktif gün var${open ? `, ${people} farklı oyuncudan` : ''}.`)};
  },
  tell({days}, {data}) {
    const visits = daySum(data.players, days), people = activeIn(data.players, days);
    return days === 1 ? t(`With a window of one day nobody is counted twice: ${people} players.`, `In einem Fenster von einem Tag wird niemand doppelt gezählt: ${people} Spieler.`, `Bir günlük pencerede kimse iki kez sayılmaz: ${people} oyuncu.`)
      : t(`${visits} active days, but only ${people} different players. Whoever comes on three days is one player and three active days. Distinct counts must be counted anew for each window.`, `${visits} aktive Tage, aber nur ${people} verschiedene Spieler. Wer an drei Tagen kommt, ist ein Spieler mit drei aktiven Tagen. Verschiedene Spieler (Distinct Count) musst du für jedes Fenster neu zählen.`, `${visits} aktif gün var ama yalnızca ${people} farklı oyuncu. Üç gün giren biri, bir oyuncu ve üç aktif gündür. Tekil sayılar her pencere için yeniden sayılmalıdır.`);
  },
};

/* ---------- Modelling: the country of its own day ---------- */

const SALES = [{day: 9, cents: 499}, {day: 23, cents: 299}, {day: 40, cents: 999}], MOVE = 31;
const versions = {
  id: 'versions', source: 'example',
  ask: t('A player buys twice in January and moves from the US to Germany on 1 February. Which country do the January sales belong to?', 'Ein Spieler kauft im Januar zweimal und zieht am 1. Februar aus den USA nach Deutschland. Zu welchem Land gehören die Verkäufe vom Januar?', 'Bir oyuncu ocakta iki kez satın alıyor ve 1 Şubat’ta ABD’den Almanya’ya taşınıyor. Ocak satışları hangi ülkeye yazılır?'),
  choices: [t('Germany, he lives there now', 'Deutschland, da wohnt er jetzt', 'Almanya, artık orada yaşıyor'), t('The US, as on that day', 'USA, wie damals', 'ABD, o günkü ülke'), t('Half and half', 'Halb und halb', 'Yarı yarıya')], right: 1,
  start: {type: 2}, lab: {type: '#join'},
  controls: [{kind: 'pick', key: 'type', label: t('Join with', 'Join mit', 'Birleştir'), options: [[1, t('today’s profile, Type 1', 'Profil von heute, Typ 1', 'bugünkü profil, Tip 1')], [2, t('profile of that day, Type 2', 'Profil von damals, Typ 2', 'o günkü profil, Tip 2')]]}],
  draw({type}, {small, width, open}) {
    const x = day => 4 + day * (width - 8) / 46, y = 44, totals = {US: 0, DE: 0}, tower = {US: small ? 60 : 200, DE: small ? 230 : 430}, base = 246, counts = {US: 0, DE: 0};
    let svg = text(x(0), 14, t('1 January', '1. Januar', '1 Ocak'), 's') + text(x(MOVE), 14, t('1 February', '1. Februar', '1 Şubat'), 's', 'middle') + text(x(46), 14, t('15 Feb', '15. Feb.', '15 Şub'), 's', 'end');
    const past = type === 2 || !open;
    svg += box(x(0), 24, x(MOVE) - x(0) - 2, 18, past ? 'ok' : 'free', 5) + box(x(MOVE), 24, x(46) - x(MOVE), 18, 'twin', 5) + text(x(0) + 9, 37, past ? t('US', 'USA', 'ABD') : t('overwritten', 'überschrieben', 'üzerine yazıldı'), past ? 's w' : 's') + text(x(MOVE) + 9, 37, t('Germany', 'Deutschland', 'Almanya'), 's w');
    svg += line(`M${x(0)} ${y + 40}H${x(46)}`, 'ink');
    for (const [name, words] of [['US', t('US', 'USA', 'ABD')], ['DE', t('Germany', 'Deutschland', 'Almanya')]]) svg += line(`M${tower[name] - 44} ${base}H${tower[name] + 44}`, 'ink') + text(tower[name], base + 20, words, 'b', 'middle');
    SALES.forEach((sale, index) => {
      const home = type === 1 ? 'DE' : sale.day < MOVE ? 'US' : 'DE';
      const cx = open ? tower[home] : x(sale.day), cy = open ? base - 18 - counts[home] * 34 : y + 40;
      counts[home]++;
      totals[home] += sale.cents;
      svg += `<circle class="b-ink" cx="${x(sale.day)}" cy="${y + 40}" r="4"/>` + (open ? line(`M${x(sale.day)} ${y + 46}L${cx} ${cy - 18}`, 'soft') : '') + bead('sale' + index, cx, cy, String(index + 1), !open ? 'rest' : home === 'US' ? 'ok' : 'twin', {r: 15}) + (open ? text(cx + 24, cy + 5, money(sale.cents), 's') : '');
    });
    if (open) for (const name of ['US', 'DE']) svg += text(tower[name], base + 45, money(totals[name]), 'l', 'middle');
    return {svg, height: base + 54, label: open ? t(`Joined by Type ${type}: US ${money(totals.US)}, Germany ${money(totals.DE)}.`, `Join mit Typ ${type}: USA ${money(totals.US)}, Deutschland ${money(totals.DE)}.`, `Tip ${type} ile: ABD ${money(totals.US)}, Almanya ${money(totals.DE)}.`) : t('Three sales on a time line. The player moves on 1 February.', 'Drei Verkäufe auf einer Zeitachse. Der Spieler zieht am 1. Februar um.', 'Zaman çizgisinde üç satış. Oyuncu 1 Şubat’ta taşınıyor.')};
  },
  tell: ({type}) => type === 2
    ? t('Type 2 keeps every version of the profile with its dates. Each sale finds the version of its own day, and January stays as it was.', 'Typ 2 behält jede Version des Profils mit ihrem Zeitraum. Jeder Verkauf findet die Version seines eigenen Tages, und der Januar bleibt, wie er war.', 'Tip 2 profilin her sürümünü tarihleriyle saklar. Her satış kendi gününün sürümünü bulur ve ocak olduğu gibi kalır.')
    : t('Type 1 knows only today. The move carries old money to Germany, and a report that was closed in January changes afterwards.', 'Typ 1 kennt nur das Heute. Mit dem Umzug wandert altes Geld nach Deutschland, und ein Bericht, der im Januar abgeschlossen wurde, ändert sich nachträglich.', 'Tip 1 yalnızca bugünü bilir. Taşınma eski parayı Almanya’ya götürür ve ocakta kapanan rapor sonradan değişir.'),
};

/* ---------- Delivery: code, state, real world ---------- */

const drift = {
  id: 'drift', recorded: true, source: 'recorded', note: t('Exit codes of terraform plan -detailed-exitcode', 'Exit-Codes von terraform plan -detailed-exitcode', 'terraform plan -detailed-exitcode çıkış kodları'),
  ask: t('Nobody touched the code. But somebody deletes a file of the staging environment by hand. What does the next plan say?', 'Niemand hat den Code angefasst. Aber jemand löscht von Hand eine Datei der Staging-Umgebung. Was sagt der nächste Plan?', 'Koda kimse dokunmadı. Ama biri staging ortamının bir dosyasını elle siliyor. Sıradaki plan ne der?'),
  choices: [t('0: nothing to do', '0: nichts zu tun', '0: yapılacak bir şey yok'), t('2: there is a difference', '2: es gibt Unterschiede', '2: fark var'), t('1: an error', '1: ein Fehler', '1: hata')], right: 1,
  start: {step: 1}, after: {step: 2},
  controls: [{kind: 'slide', key: 'step', label: t('Moment', 'Moment', 'An'), min: 0, max: 3}],
  draw({step}, {small, width, data, open}) {
    const names = [t('Code', 'Code', 'Kod'), t('State', 'State', 'State'), small ? t('Files', 'Dateien', 'Dosyalar') : t('Real files', 'Echte Dateien', 'Gerçek dosyalar')], subs = [t('what you want', 'was du willst', 'istediğin'), t('what it remembers', 'was er sich merkt', 'hatırladığı'), t('what is there', 'was da ist', 'var olan')];
    const gap = small ? 10 : 42, room = (width - 2 * gap) / 3, y = 44;
    const there = [[true, true], step === 0 ? [false, false] : [true, true], step === 0 ? [false, false] : step === 2 ? [true, false] : [true, true]];
    let svg = '';
    names.forEach((name, column) => {
      const x = column * (room + gap);
      svg += text(x + room / 2, 15, name, 'b', 'middle') + text(x + room / 2, 32, subs[column], 's', 'middle') + box(x, y, room, 104, 'field', 12);
      data.environments.forEach((environment, row) => {
        const has = there[column][row], ry = y + 10 + row * 45, words = small ? environment.slice(0, 3) : environment;
        svg += box(x + 9, ry, room - 18, 38, has ? 'good' : 'hole', 8) + text(x + room / 2, ry + 24, words, has ? 's' : 's stop', 'middle');
      });
      if (column) svg += text(x - gap / 2, y + 58, step === 0 && column === 1 || step === 2 && column === 2 ? '≠' : '=', step === 0 && column === 1 || step === 2 && column === 2 ? 'l stop' : 'l ok', 'middle');
    });
    const code = data.exits[step];
    svg += text(0, y + 136, t('Plan:', 'Plan:', 'Plan:'), 'b') + text(small ? 46 : 52, y + 136, open ? t(`exit code ${code}, ${code ? 'there is a difference' : 'no changes'}`, `Exit-Code ${code}, ${code ? 'es gibt Unterschiede' : 'keine Änderungen'}`, `çıkış kodu ${code}, ${code ? 'fark var' : 'değişiklik yok'}`) : '?', open ? code ? 'b wait' : 'b ok' : 'b');
    return {svg, height: y + 146, label: t(`Code, state and real files of two environments. The plan ends with exit code ${open ? code : 'unknown'}.`, `Code, State und echte Dateien zweier Umgebungen. ${open ? `Der Plan endet mit Exit-Code ${code}` : 'Der Exit-Code des Plans ist noch verdeckt'}.`, `İki ortamın kodu, state’i ve gerçek dosyaları. Plan ${open ? code : 'bilinmeyen'} koduyla bitiyor.`)};
  },
  tell: ({step}) => [
    t('Only the code exists so far. The first plan wants to create everything.', 'Bisher gibt es nur den Code. Der erste Plan will alles anlegen.', 'Şimdilik yalnızca kod var. İlk plan her şeyi oluşturmak istiyor.'),
    t('After the apply all three agree. An empty second plan proves it.', 'Nach dem Apply stimmen alle drei überein. Ein leerer zweiter Plan beweist es.', 'Uygulamadan sonra üçü de aynı. Boş çıkan ikinci plan bunu kanıtlar.'),
    t('The code is the same, but the real world is not. This is drift. The plan finds it because it looks at the real files and not only at the code.', 'Der Code ist gleich geblieben, die echte Welt nicht. Das nennt man Drift. Der Plan findet sie, weil er sich die echten Dateien ansieht und nicht nur den Code.', 'Kod aynı, ama gerçek dünya değil. Buna sapma denir. Plan bunu bulur, çünkü yalnızca koda değil gerçek dosyalara da bakar.'),
    t('The next apply puts the file back, and all three agree again.', 'Das nächste Apply stellt die Datei wieder her, und alle drei stimmen wieder überein.', 'Sıradaki uygulama dosyayı geri koyar ve üçü yeniden aynı olur.'),
  ][step],
};

/* ---------- Operations: an empty queue is no proof ---------- */

const SIGNALS = [['stale_source', t('Source stops', 'Quelle stoppt', 'Kaynak durdu')], ['slow_consumer', t('Consumer slows down', 'Consumer wird langsam', 'Tüketici yavaşladı')]];
const signals = {
  id: 'signals', recorded: true, source: 'simulation',
  ask: t('The queue is empty in every second. Is the pipeline healthy?', 'Die Queue ist in jeder Sekunde leer. Ist die Pipeline gesund?', 'Kuyruk her saniye boş. Veri hattı sağlıklı mı?'),
  choices: [t('Yes, nothing is waiting', 'Ja, nichts wartet', 'Evet, bekleyen yok'), t('Not certain, the data may be getting old', 'Nicht sicher, die Daten könnten veralten', 'Belli değil, veri eskiyor olabilir'), t('Yes, the consumer is fast enough', 'Ja, der Consumer ist schnell genug', 'Evet, tüketici yeterince hızlı')], right: 1,
  covered: t('No event waits in any of the 8 seconds. The age of the data and the arriving events are covered.', 'In keiner der 8 Sekunden wartet ein Event. Das Alter der Daten und die neuen Events sind noch verdeckt.', '8 saniyenin hiçbirinde bekleyen olay yok. Verinin yaşı ve gelen olaylar henüz kapalı.'),
  start: {scenario: 'stale_source', second: 5}, lab: {scenario: '#scenario', second: '#time-step'}, play: {key: 'second', from: 0, to: 5, pace: 620},
  controls: [{kind: 'pick', key: 'scenario', label: t('Incident', 'Störung', 'Arıza'), options: SIGNALS}, {kind: 'slide', key: 'second', label: t('Second', 'Sekunde', 'Saniye'), min: 0, max: 7}],
  draw({scenario, second}, {small, width, data, open}) {
    const {timeline} = data.simulations[scenario], limits = data.thresholds, left = small ? 0 : 150, cell = (width - left - (small ? 0 : 66)) / timeline.length;
    const tracks = [['lag', t('Waiting events', 'Wartende Events', 'Bekleyen olay'), limits.lag, 12], ['freshness_s', t('Age of the data', 'Alter der Daten', 'Verinin yaşı'), limits.freshness_s, 6], ['arrivals', t('Arriving events', 'Neue Events', 'Gelen olay'), null, 6]];
    let svg = '';
    tracks.forEach(([key, words, limit, top], row) => {
      const y = small ? 24 + row * 88 : 10 + row * 74, high = 52, hidden = !open && row > 0;
      svg += text(0, small ? y - 8 : y + 24, words, 'b') + (limit !== null && !small ? text(0, y + 42, t(`limit ${limit}${key === 'freshness_s' ? ' s' : ''}`, `Grenze ${limit}${key === 'freshness_s' ? ' s' : ''}`, `sınır ${limit}${key === 'freshness_s' ? ' sn' : ''}`), 's') : '') + box(left, y, cell * timeline.length, high, 'field', 6);
      if (hidden) { svg += text(left + cell * timeline.length / 2, y + 33, '?', 'l', 'middle'); return; }
      timeline.forEach((tick, index) => {
        const value = tick[key], size = Math.max(3, value / top * (high - 8)), past = !open || index <= second, bad = limit !== null && value > limit;
        if (past) svg += box(left + index * cell + 4, y + high - size, cell - 8, size, bad ? 'stop' : key === 'arrivals' ? 'twin' : 'ok', 3) + (value && value >= (limit ?? 0) ? text(left + (index + .5) * cell, y + high - size - (size > high - 20 ? -14 : 5), value, size > high - 20 ? 's w' : 's', 'middle') : '');
      });
      if (limit !== null) svg += line(`M${left} ${y + high - limit / top * (high - 8)}H${left + cell * timeline.length}`, 'ink dash');
    });
    const now = timeline[Math.min(second, 7)], base = small ? 24 + 3 * 88 - 14 : 10 + 3 * 74 - 6;
    timeline.forEach((tick, index) => { svg += text(left + (index + .5) * cell, base + 4, index, index === second && open ? 'b' : 's', 'middle'); });
    if (open) svg += place('now', left + (second + .5) * cell, base + 9, line('M-9 0H9', 'ink'));
    return {svg, height: base + 16, label: t(`Second ${second}: ${amount(now.lag, 'event')} waiting, the newest data is ${amount(now.freshness_s, 'second')} old, ${amount(now.arrivals, 'event')} arriving.`, `Sekunde ${second}: ${amount(now.lag, 'Event wartet', 'Events warten')}, die neuesten Daten sind ${amount(now.freshness_s, 'Sekunde', 'Sekunden')} alt, ${amount(now.arrivals, 'Event kommt', 'Events kommen')} an.`, `${second}. saniye: ${now.lag} olay bekliyor, en yeni veri ${now.freshness_s} saniyelik, ${now.arrivals} olay geliyor.`)};
  },
  tell({scenario, second}, {data}) {
    const {timeline} = data.simulations[scenario], now = timeline[second], first = key => timeline.findIndex(tick => tick[key] > data.thresholds[key]);
    if (scenario === 'slow_consumer') {
      const before = timeline[second - 1]?.lag ?? 0, what = now.lag > before ? t('Events keep arriving and pile up.', 'Es kommen weiter Events an, und sie stauen sich.', 'Olaylar gelmeye devam edip birikiyor.')
        : now.lag ? t('The consumer is fast again and works the queue off.', 'Der Consumer ist wieder schnell und arbeitet die Queue ab.', 'Tüketici yeniden hızlandı ve kuyruğu eritiyor.')
          : timeline.slice(0, second).some(tick => tick.lag) ? t('The queue is empty again.', 'Die Queue ist wieder leer.', 'Kuyruk yeniden boş.') : t('The consumer still keeps up.', 'Der Consumer hält noch mit.', 'Tüketici henüz yetişiyor.');
      return t(`Second ${second}: ${now.lag} events wait, and the data is ${now.freshness_s} s old. ${what.en} The queue passes its limit first, at second ${first('lag')}, and the age follows at second ${first('freshness_s')}.`,
        `Sekunde ${second}: ${amount(now.lag, 'Event wartet', 'Events warten')}, und die Daten sind ${now.freshness_s} s alt. ${what.de} Zuerst überschreitet die Queue ihre Grenze, in Sekunde ${first('lag')}. Das Alter folgt in Sekunde ${first('freshness_s')}.`,
        `${second}. saniye: ${now.lag} olay bekliyor, veri ${now.freshness_s} saniyelik. ${what.tr} Sınırı önce ${first('lag')}. saniyede kuyruk aşıyor, ${first('freshness_s')}. saniyede de verinin yaşı.`);
    }
    if (!now.arrivals) return t(`Second ${second}: nothing arrives any more, so nothing can wait. The queue looks perfect, but the newest data is ${now.freshness_s} s old. Watch the age and not only the queue.`,
      `Sekunde ${second}: Es kommt nichts mehr an, also kann auch nichts warten. Die Queue sieht perfekt aus, aber die neuesten Daten sind ${now.freshness_s} s alt. Achte auf das Alter und nicht nur auf die Queue.`,
      `${second}. saniye: artık hiçbir şey gelmiyor, o yüzden bekleyen de yok. Kuyruk kusursuz görünüyor, ama en yeni veri ${now.freshness_s} saniyelik. Yalnızca kuyruğa değil, yaşa da bak.`);
    return timeline.slice(0, second).some(tick => !tick.arrivals)
      ? t(`Second ${second}: the source is back. Events arrive again, and the data is only ${now.freshness_s} s old.`, `Sekunde ${second}: Die Quelle ist wieder da. Es kommen wieder Events an, und die Daten sind nur ${now.freshness_s} s alt.`, `${second}. saniye: kaynak geri geldi. Olaylar yeniden geliyor ve veri yalnızca ${now.freshness_s} saniyelik.`)
      : t(`Second ${second}: events arrive, nobody waits, and the data is ${now.freshness_s} s old. All is well so far.`, `Sekunde ${second}: Events kommen an, nichts wartet, und die Daten sind ${now.freshness_s} s alt. So weit ist alles in Ordnung.`, `${second}. saniye: olaylar geliyor, bekleyen yok ve veri ${now.freshness_s} saniyelik. Şimdilik her şey yolunda.`);
  },
};

/* ---------- Architecture: two kinds of loss ---------- */

const planOf = ({plan, own}) => own?.plan === plan ? own.inputs : presets[plan].inputs;
/** The numbers that somebody has typed into the lab, as long as the lab can compute with them. */
function ownPlan({plan}, inputs) {
  if (Object.entries(presets[plan].inputs).every(([key, value]) => inputs[key] === value)) return {own: undefined};
  try {
    calculate(inputs);
    return {own: {plan, inputs}};
  } catch {
    return {};
  }
}
const PLANS = [['global', t('Global game', 'Globales Spiel', 'Küresel oyun')], ['launch', t('New launch', 'Neuer Launch', 'Yeni çıkış')], ['liveops', t('Live event', 'Live-Event', 'Canlı etkinlik')]];
const outage = {
  id: 'outage', source: 'example',
  note: ({plan, own}) => own?.plan === plan ? t('Your own numbers from the lab below', 'Deine eigenen Zahlen aus dem Labor unten', 'Aşağıdaki laboratuvara yazdığın sayılar') : t('Planning values of the three scenarios on this page', 'Planungswerte der drei Szenarien auf dieser Seite', 'Bu sayfadaki üç senaryonun planlama değerleri'),
  ask: t('During a live event the platform fails. It is back after 20 minutes, and the copy was 3 minutes behind. Which of the events that it had already stored are gone?', 'Während eines Live-Events fällt die Plattform aus. Nach 20 Minuten ist sie wieder da, und die Kopie lag 3 Minuten zurück. Welche der bereits gespeicherten Events sind weg?', 'Canlı etkinlikte platform çöküyor. 20 dakikada geri geliyor, kopyası ise 3 dakika gerideydi. Daha önce sakladığı olaylardan hangileri kayboldu?'),
  choices: [t('None, the copy has them all', 'Keine, die Kopie hat alle', 'Hiçbiri, hepsi kopyada'), t('Those of the last 3 minutes', 'Die der letzten 3 Minuten', 'Son 3 dakikadakiler'), t('Those of the last 20 minutes', 'Die der letzten 20 Minuten', 'Son 20 dakikadakiler')], right: 1,
  covered: t(`A time line with the failure. The copy was ${presets.liveops.inputs.replicationLagMinutes} minutes behind, and the platform is back after ${presets.liveops.inputs.restoreMinutes} minutes. It is covered what is lost.`,
    `Eine Zeitachse mit dem Ausfall. Die Kopie lag ${presets.liveops.inputs.replicationLagMinutes} Minuten zurück, und nach ${presets.liveops.inputs.restoreMinutes} Minuten ist die Plattform wieder da. Was verloren ist, ist noch verdeckt.`,
    `Çökmeyi gösteren bir zaman çizgisi. Kopya ${presets.liveops.inputs.replicationLagMinutes} dakika gerideydi, platform ${presets.liveops.inputs.restoreMinutes} dakika sonra geri geldi. Neyin kaybolduğu henüz gizli.`),
  start: {plan: 'liveops'}, lab: {plan: '#preset'}, keep: '#inputs input, #pattern, #compute, #cloud, #sink', form: {place: '#inputs', drawn: planOf, take: ownPlan},
  controls: [{kind: 'pick', key: 'plan', label: t('Scenario', 'Szenario', 'Senaryo'), options: PLANS}],
  draw(state, {small, width, open}) {
    // The same scale for every plan. Otherwise 3 minutes and 10 minutes would look alike. A longer bar is cut and marked.
    const inputs = planOf(state), scale = (width - 12) / 92, zero = 6 + 16 * scale, y = 48, high = 32, room = way => way < 0 ? 15.5 : 75.5;
    const short = value => (value && value < .01 ? '<' : '') + exact(value && Math.max(value, .01));
    const sides = [
      {way: -1, now: inputs.replicationLagMinutes, most: inputs.targetRpoMinutes, words: open ? t(`${short(inputs.replicationLagMinutes)} min of data lost`, `${short(inputs.replicationLagMinutes)} min Daten verloren`, `${short(inputs.replicationLagMinutes)} dk veri kayıp`) : t('Data lost: ?', 'Verlorene Daten: ?', 'Kaybolan veri: ?'), rule: 'RPO'},
      {way: 1, now: inputs.restoreMinutes, most: inputs.targetRtoMinutes, words: open ? t(`${short(inputs.restoreMinutes)} min without service`, `${short(inputs.restoreMinutes)} min ohne Dienst`, `${short(inputs.restoreMinutes)} dk hizmet yok`) : t('Time without service: ?', 'Zeit ohne Dienst: ?', 'Hizmetsiz süre: ?'), rule: 'RTO'},
    ];
    const bar = (way, begin, end, tone) => {
      const from = Math.min(begin, room(way)), to = Math.min(end, room(way));
      return to > from ? box(zero + (way > 0 ? from : -to) * scale, y, (to - from) * scale, high, tone, 3) : '';
    };
    let svg = line(`M4 ${y + high + 14}H${width - 4}`, 'soft');
    sides.forEach(({way, now, most, words, rule}, row) => {
      const edge = zero + way * most * scale, over = now > most, ty = y + high + 44 + row * 44;
      svg += (open ? bar(way, 0, Math.min(now, most), 'ok') + bar(way, most, now, 'stop') : bar(way, 0, now, 'free')) + (most > room(way) ? '' : line(`M${edge} ${y - 9}V${y + high + 14}`, 'ink dash')) +
        (open && now > room(way) ? text(zero + way * (room(way) - (small ? 3 : 1.6)) * scale, y + high / 2 + 5, way < 0 ? '«' : '»', 'b w', 'middle') : '') +
        text(4, ty, words, 'b') + text(4, ty + 18, t(`allowed: ${short(most)} (${rule})`, `erlaubt: ${short(most)} (${rule})`, `izin verilen: ${short(most)} (${rule})`), 's') +
        (open ? text(small ? width - 4 : 250, small ? ty + 18 : ty, over ? t('✗ too much', '✗ zu viel', '✗ fazla') : t('✓ within the target', '✓ im Ziel', '✓ hedefin içinde'), over ? 'b stop' : 'b ok', small ? 'end' : 'start') : '');
    });
    svg += line(`M${zero} ${y - 34}l-8 17h14l-7 17`, 'stop') + text(zero + 14, y - 20, t('failure', 'Ausfall', 'çökme'), 'b stop');
    const lost = sides[0].now, peak = calculate(inputs).peakEventsPerSecond, base = y + high + 128;
    if (open && lost) svg += lines(4, base, t(`At the peak ${lost === 1 ? 'this minute holds' : `these ${short(lost)} minutes hold`} ${count(lost * 60 * peak)} events.`, `In ${lost === 1 ? 'dieser Minute' : `diesen ${short(lost)} Minuten`} kommen zur Spitzenzeit ${count(lost * 60 * peak)} Events an.`, `En yoğun anda bu ${short(lost)} dakikada ${count(lost * 60 * peak)} olay var.`), width - 8);
    return {svg, height: base + (open && lost ? (small ? 38 : 8) : -16), label: t(`Data lost: ${amount(short(lost), 'minute')}, allowed: ${short(inputs.targetRpoMinutes)}. Service away: ${amount(short(inputs.restoreMinutes), 'minute')}, allowed: ${short(inputs.targetRtoMinutes)}.${open && lost ? ` The lost minutes hold ${count(lost * 60 * peak)} events.` : ''}`,
      `Daten verloren: ${amount(short(lost), 'Minute', 'Minuten')}, erlaubt: ${short(inputs.targetRpoMinutes)}. Ohne Dienst: ${amount(short(inputs.restoreMinutes), 'Minute', 'Minuten')}, erlaubt: ${short(inputs.targetRtoMinutes)}.${open && lost ? ` In der verlorenen Zeit stecken ${count(lost * 60 * peak)} Events.` : ''}`,
      `${short(lost)} dakikalık veri kayıp, ${short(inputs.targetRpoMinutes)} dakikaya izin var. Hizmet ${short(inputs.restoreMinutes)} dakika yok, ${short(inputs.targetRtoMinutes)} dakikaya izin var.${open && lost ? ` Kayıp dakikalarda ${count(lost * 60 * peak)} olay var.` : ''}`)};
  },
  tell(state) {
    const inputs = planOf(state), lost = inputs.replicationLagMinutes > inputs.targetRpoMinutes, back = inputs.restoreMinutes > inputs.targetRtoMinutes;
    const verdict = lost && back ? t('This plan misses both targets.', 'Dieser Plan verfehlt beide Ziele.', 'Bu plan iki hedefi de kaçırıyor.') : back ? t('This plan stays within the data target but comes back too late.', 'Dieser Plan hält das Ziel für die Daten ein, kommt aber zu spät zurück.', 'Bu plan veri hedefinin içinde kalıyor ama çok geç geri geliyor.')
      : lost ? t('This plan comes back in time but loses too much data.', 'Dieser Plan kommt rechtzeitig zurück, verliert aber zu viele Daten.', 'Bu plan zamanında geri geliyor ama fazla veri kaybediyor.') : t('This plan meets both targets.', 'Dieser Plan erreicht beide Ziele.', 'Bu plan iki hedefi de tutturuyor.');
    return t(`Service that was away comes back. Data that was never copied does not. RPO limits the lost data, RTO the lost time. ${verdict.en}`, `Ein Dienst, der weg war, kommt zurück. Daten, die nie kopiert wurden, nicht. RPO begrenzt die verlorenen Daten, RTO die verlorene Zeit. ${verdict.de}`, `Giden hizmet geri gelir, hiç kopyalanmamış veri gelmez. RPO kaybolan veriyi, RTO kaybolan zamanı sınırlar. ${verdict.tr}`);
  },
};

/* ---------- Whiteboard: how long does catching up take? ---------- */

const GRAPH = {nodes: [{id: 'source', type: 'source'}, {id: 'kafka', type: 'kafka'}, {id: 'spark', type: 'spark'}], edges: [{id: 'a', from: 'source', to: 'kafka'}, {id: 'b', from: 'kafka', to: 'spark'}], dau: 1e7, events: 40, peak: 5};
const known = new Map();
/** The queue in front of Spark, second by second, computed with the same model as the board below. */
export function catchUp(pause) {
  if (!known.has(pause)) {
    const flow = createFlow(GRAPH), queue = [0];
    for (let second = 1; second < 400 && (second <= pause || queue.at(-1) > 0); second++) queue.push(flow.tick({failed: second <= pause ? 'spark' : null}).nodes.spark.queue);
    known.set(pause, queue);
  }
  return known.get(pause);
}
const backlog = {
  id: 'backlog', source: 'simulation', note: t('Default workload of the board', 'Voreingestellte Last des Whiteboards', 'Tahtanın varsayılan yükü'),
  ask: t('Spark stands still for 10 seconds. How long does it then need to work off the queue?', 'Spark steht 10 Sekunden still. Wie lange braucht es danach, um die Queue abzuarbeiten?', 'Spark 10 saniye duruyor. Sonra kuyruğu eritmesi ne kadar sürer?'),
  choices: [t('10 seconds', '10 Sekunden', '10 saniye'), t('About 30 seconds', 'Rund 30 Sekunden', 'Yaklaşık 30 saniye'), t('More than 80 seconds', 'Mehr als 80 Sekunden', '80 saniyeden fazla')], right: 2,
  start: {pause: 10},
  controls: [{kind: 'slide', key: 'pause', label: t('Spark stands still for', 'Spark steht still für', 'Spark’ın durduğu süre'), min: 0, max: 20, show: value => t(`${value} s`, `${value} s`, `${value} sn`)}],
  draw({pause}, {small, width, open}) {
    const queue = catchUp(pause), last = 190, top = 480000, left = small ? 4 : 70, base = 172, x = second => left + second * (width - left - 8) / last, y = value => base - value / top * 140;
    const shown = open ? queue : queue.slice(0, pause + 1);
    let svg = line(`M${left} ${base}H${width - 4}M${left} ${base}V20`, 'ink') + box(x(0), 24, x(pause) - x(0), base - 24, 'late', 0) + text(x(0), 17, t('stopped', 'gestoppt', 'durdu'), 's wait');
    svg += `<path class="b-wait" fill-opacity=".85" d="M${x(0)} ${base}${shown.map((value, second) => `L${x(second).toFixed(1)} ${y(value).toFixed(1)}`).join('')}L${x(shown.length - 1).toFixed(1)} ${base}Z"/>`;
    for (const second of open ? [0, 50, 100, 150] : [0]) svg += text(x(second), base + 18, t(`${second} s`, `${second} s`, `${second} sn`), 's', second ? 'middle' : 'start');
    const peak = Math.max(...queue);
    if (peak) svg += text(x(pause) + 8, Math.min(40, y(peak) - 6), t(`${count(peak)} events wait`, `${count(peak)} Events warten`, `${count(peak)} olay bekliyor`), 'b');
    if (open && peak) {
      // The words stand above the slope, wherever the queue ends.
      const end = x(queue.length - 1), middle = Math.max(left + 72, Math.min(end, width - 70)), under = queue[Math.max(0, Math.round((middle - 70 - left) / (x(1) - x(0))))] ?? 0, lift = Math.max(42, base - y(under) + 10);
      svg += place('end', end, base, line(`M0 0V${(8 - lift).toFixed(1)}`, 'ok') + text(middle - end, -lift, t(`empty after ${queue.length - 1} s`, `leer nach ${queue.length - 1} s`, `${queue.length - 1}. saniyede boş`), 'b ok', 'middle'));
    }
    if (!open) svg += text(x(110), 152, '?', 'xl', 'middle');
    return {svg, height: base + 26, label: t(`Spark stops for ${amount(pause, 'second')}. ${count(peak)} events pile up${open ? `, and the queue is empty after ${amount(queue.length - 1, 'second')}` : ''}.`, `Spark steht ${amount(pause, 'Sekunde', 'Sekunden')} still. ${count(peak)} Events stauen sich${open ? `, und die Queue ist nach ${amount(queue.length - 1, 'Sekunde', 'Sekunden')} leer` : ''}.`, `Spark ${pause} saniye duruyor. ${count(peak)} olay birikiyor${open ? ` ve kuyruk ${queue.length - 1}. saniyede boşalıyor` : ''}.`)};
  },
  tell({pause}) {
    const arriving = GRAPH.dau * GRAPH.events * GRAPH.peak / 86400, spare = capacity('spark') - arriving, seconds = catchUp(pause).length - 1 - pause;
    if (!pause) return t('No stop, no queue. Spark keeps up, but with little to spare.', 'Kein Stopp, keine Queue. Spark hält mit, aber mit wenig Reserve.', 'Duruş yoksa kuyruk da yok. Spark yetişiyor, ama payı az.');
    return t(`${count(arriving)} events arrive every second, and Spark can do ${count(capacity('spark'))}. Only the difference of ${count(spare)} works off the queue. ${amount(pause, 'second')} of standstill ${pause === 1 ? 'costs' : 'cost'} ${amount(seconds, 'second')} of catching up.`,
      `Jede Sekunde kommen ${count(arriving)} Events an, und Spark schafft ${count(capacity('spark'))}. Nur die Differenz von ${count(spare)} baut die Queue ab. Nach ${amount(pause, 'Sekunde', 'Sekunden')} Stillstand dauert das Aufholen ${amount(seconds, 'Sekunde', 'Sekunden')}.`,
      `Her saniye ${count(arriving)} olay geliyor, Spark ise ${count(capacity('spark'))} işleyebiliyor. Kuyruğu yalnızca aradaki ${count(spare)} olaylık fark eritir. ${pause} saniyelik duruşun kuyruğunu eritmek ${seconds} saniye sürer.`);
  },
};

/* ---------- Interview: what never gets asked ---------- */

/** The topics and the default choice of the page. tests/test_design_rules.mjs compares both with site/interview.js. */
export const TOPICS = ['Scala', 'Terraform', 'CI/CD', 'Python', 'SQL', 'Spark', 'Kafka', 'Airflow', 'Databricks', 'Snowflake', 'Data Modeling', 'System Design', 'Data Reliability'];
export const ASKED = {15: 3, 30: 5, 45: 7, 60: 9, 90: 13};
function practised() {
  try {
    const rounds = JSON.parse(localStorage.getItem('studio-interviews-v1') || '[]');
    return Array.isArray(rounds) ? rounds.flatMap(round => (round.questions ?? []).map(question => question.topic)) : [];
  } catch {
    return [];
  }
}
const topics = {
  id: 'topics', source: 'yours',
  ask: t('There are 13 topics. How many of them does a round of 30 minutes ask if you change nothing?', 'Es gibt 13 Themen. Wie viele davon fragt eine Runde von 30 Minuten ab, wenn du nichts änderst?', '13 konu var. Hiçbir şeyi değiştirmezsen 30 dakikalık bir tur bunların kaçını sorar?'),
  choices: [t('13', '13', '13'), t('8', '8', '8'), t('5', '5', '5')], right: 2,
  start: {minutes: 30}, lab: {minutes: '#times button'}, keep: '#topics input',
  controls: [{kind: 'pick', key: 'minutes', label: t('Round', 'Runde', 'Tur'), options: Object.keys(ASKED).map(minutes => [Number(minutes), t(`${minutes} min`, `${minutes} min`, `${minutes} dk`)])}],
  draw({minutes}, {small, width, open}) {
    const columns = small ? 2 : 5, gap = 8, room = (width - (columns - 1) * gap) / columns, high = 44, done = practised();
    let svg = '';
    TOPICS.forEach((name, index) => {
      const x = index % columns * (room + gap), y = 4 + Math.floor(index / columns) * (high + gap), asked = open && index < ASKED[minutes], often = done.filter(topic => topic === name).length;
      svg += box(x, y, room, high, open ? (asked ? 'good' : 'free') : 'card', 10) + text(x + 12, y + (often ? 20 : 27), name, asked || !open ? 'b' : '') + (often ? text(x + 12, y + 36, t(`practised ${often}×`, `${often}× geübt`, `${often} kez çalışıldı`), 's ok') : '') + (asked ? line(`M${x + room - 24} ${y + 21}l5 5 9-11`, 'ok') : '');
    });
    const rows = Math.ceil(TOPICS.length / columns);
    return {svg, height: 4 + rows * (high + gap), label: t(`Of 13 topics, a round of ${minutes} minutes asks ${open ? ASKED[minutes] : 'an unknown number'}. You have practised ${new Set(done).size}.`, `Eine Runde von ${minutes} Minuten fragt ${open ? ASKED[minutes] : 'eine noch verdeckte Zahl'} von 13 Themen ab. Geübt hast du ${new Set(done).size}.`, `13 konudan ${minutes} dakikalık turda ${open ? ASKED[minutes] : 'bilinmeyen sayıda'} konu sorulur. Sen ${new Set(done).size} konu çalıştın.`)};
  },
  tell({minutes}) {
    const never = TOPICS.slice(ASKED[minutes]), open = TOPICS.filter(name => !practised().includes(name));
    return never.length
      ? t(`Always the first ${ASKED[minutes]}. ${never.slice(0, 3).join(', ')}${never.length > 3 ? ' and others' : ''} never come up unless you tick them yourself.`, `Immer die ersten ${ASKED[minutes]}. ${never.slice(0, 3).join(', ')}${never.length > 3 ? ' und andere' : ''} kommen nie dran, außer du kreuzt sie selbst an.`, `Hep ilk ${ASKED[minutes]} konu. ${never.slice(0, 3).join(', ')}${never.length > 3 ? ' ve diğerleri' : ''}, kendin işaretlemezsen hiç sorulmaz.`)
      : t(`All topics come up. ${open.length} of them you have not practised yet.`, `Alle Themen kommen dran. ${open.length} davon hast du noch nicht geübt.`, `Bütün konular sorulur. Bunlardan ${open.length} tanesini henüz çalışmadın.`);
  },
};

/* ---------- Warehouse: when it happened, when it arrived ---------- */

const TEAMS = ['Fox', 'Elk', 'Owl'], TINTS = {Fox: 'rest', Elk: 'sun', Owl: 'twin'};
const teams = {
  id: 'teams', recorded: true, source: 'recorded', note: t('The distances on the time line are not to scale', 'Die Abstände auf der Zeitachse sind nicht maßstäblich', 'Zaman çizgisindeki aralıklar ölçekli değildir'),
  ask: t('Player 7 earns award A at 10:00, in team Fox. At 10:07 late news arrives: the player had moved to team Elk at 9:00 already. Which team gets the points of A?',
    'Spieler 7 bekommt Belohnung A um 10:00, im Team Fox. Um 10:07 kommt eine späte Nachricht: Der Spieler war schon um 9:00 ins Team Elk gewechselt. Welches Team bekommt die Punkte von A?',
    '7 numaralı oyuncu A ödülünü 10:00’da, Fox takımındayken kazanıyor. 10:07’de geç bir haber geliyor: oyuncu daha 9:00’da Elk takımına geçmiş. A’nın puanları hangi takıma yazılır?'),
  choices: [t('Fox, as first booked', 'Fox, wie zuerst gebucht', 'Fox, ilk yazıldığı gibi'), t('Elk, the team at 10:00', 'Elk, das Team um 10:00', 'Elk, saat 10:00’daki takım'), t('Owl, the team of today', 'Owl, das Team von heute', 'Owl, bugünkü takım')], right: 1,
  start: {news: 0, versions: 'rebuild'}, after: {news: 1},
  controls: [
    {kind: 'pick', key: 'news', label: t('Late news', 'Späte Nachricht', 'Geç haber'), options: [[0, t('not here yet', 'noch nicht da', 'henüz gelmedi')], [1, t('has arrived', 'ist da', 'geldi')]]},
    {kind: 'pick', key: 'versions', label: t('The build', 'Der Build', 'Derleme'), options: [['rebuild', t('writes the history again', 'schreibt den Verlauf neu', 'geçmişi yeniden yazar')], ['close_current', t('closes only the newest entry', 'schließt nur den letzten Eintrag', 'yalnızca son kaydı kapatır')]]},
  ],
  draw({news, versions}, {small, width, data}) {
    const {spans, awards} = data[versions][news], left = small ? 0 : 124, stops = [['', 0], ['09:00', .24], ['10:00', .5], ['10:01', .66], ['', 1]];
    const x = share => left + share * (width - left - 4), at = time => x(stops.find(([name]) => name === time)[1]);
    const right = {A: news ? 'Elk' : 'Fox', B: 'Owl'}, y = 58, step = 26, order = TEAMS.filter(team => spans.some(([name]) => name === team));
    let svg = small ? '' : lines(0, y + 14, t('Team of player 7', 'Team von Spieler 7', 'Oyuncunun takımı'), 104, 'b');
    for (const [name, share] of stops.slice(1, 4)) svg += line(`M${x(share)} ${y - 8}V${y + order.length * step + 8}`, 'hair') + text(x(share), y + order.length * step + 24, name, 's', 'middle');
    order.forEach((team, row) => {
      for (const [name, from, to] of spans) if (name === team) {
        const start = from ? at(from) : x(0), end = to ? at(to) : x(1);
        svg += box(start + 1, y + row * step, end - start - 2, 22, TINTS[team], 5) + text(start + 9, y + row * step + 16, team, team === 'Owl' ? 's w' : 's');
      }
    });
    for (const [name, time] of [['A', '10:00'], ['B', '10:01']]) svg += bead('happened' + name, at(time), 30, name, 'ok', {r: 13});
    const base = y + order.length * step + 40;
    svg += news ? place('news', x(0), base, `<rect class="b-card" width="${small ? 326 : 330}" height="28" rx="7"/>` + line('M9 8h16v12H9zl8 6 8-6', 'wait') + text(34, 19, t(`${data.arrived}: moved to Elk at ${data.moved}`, `${data.arrived}: Wechsel zu Elk um ${data.moved}`, `${data.arrived}: ${data.moved}’da Elk’e geçmiş`), 's')) : '';
    const floor = base + 102, gap = (width - left) / 3;
    TEAMS.forEach((team, index) => {
      const cx = left + gap * (index + .5), mine = awards.filter(([, , name]) => name === team);
      svg += line(`M${cx - 44} ${floor}H${cx + 44}`, 'ink') + text(cx, floor + 19, team, 'b', 'middle') + text(cx, floor + 37, t(`${mine.length * 8} points`, `${mine.length * 8} Punkte`, `${mine.length * 8} puan`), 's', 'middle');
      mine.forEach(([name], number) => {
        const good = right[name] === team;
        svg += bead(name + team, cx, floor - 17 - number * 31, name, good ? 'ok' : 'stop', {r: 14, mark: good ? undefined : 'stop'});
      });
    });
    const told = awards.map(([name, , team]) => `${name}: ${team}`).join(', ');
    return {svg, height: floor + 44, label: t(`Points by team. ${told}.`, `Punkte je Team. ${told}.`, `Takımlara göre puanlar. ${told}.`)};
  },
  tell({news, versions}) {
    if (!news) return t('Before the news, everybody believes that the player was in Fox at 10:00. The booking is right for what is known.', 'Vor der Nachricht glauben alle, dass der Spieler um 10:00 bei Fox war. Nach allem, was bekannt ist, stimmt die Buchung.', 'Haber gelmeden önce herkes oyuncunun 10:00’da Fox’ta olduğunu sanıyor. Bilinenlere göre kayıt doğru.');
    return versions === 'rebuild'
      ? t('A happened at 10:00, and at that moment the player was in Elk. Only the news came later. The build writes the history of the player again, and A moves from Fox to Elk.', 'Belohnung A gab es um 10:00, und in diesem Moment war der Spieler bei Elk. Nur die Nachricht kam später. Der Build schreibt den Verlauf des Spielers neu, und A wandert von Fox zu Elk.', 'A saat 10:00’da oldu ve oyuncu o anda Elk’teydi. Geç gelen yalnızca haberdi. Derleme oyuncunun geçmişini yeniden yazar ve A, Fox’tan Elk’e geçer.')
      : t('This build knows only the newest entry. Fox keeps the time until 10:01 and Elk claims everything from 9:00 on. A counts twice, and B is in the wrong team.', 'Dieser Build kennt nur den letzten Eintrag. Fox behält die Zeit bis 10:01, und Elk beansprucht alles ab 9:00. A zählt doppelt, und B landet im falschen Team.', 'Bu derleme yalnızca son kaydı tanır. Fox 10:01’e kadarki zamanı bırakmaz, Elk ise 9:00’dan sonrasının tamamını ister. A iki kez sayılır, B yanlış takımda kalır.');
  },
};

/* ---------- Release: the moment of the switch ---------- */

const SWITCH = [['copy', t('One table after another', 'Tabelle für Tabelle', 'Tablolar art arda')], ['pointer', t('One pointer', 'Ein Zeiger', 'Tek işaretçi')]];
const TABLES = [t('days', 'Tage', 'günler'), t('players', 'Spieler', 'oyuncular'), t('awards', 'Prämien', 'ödüller'), t('set aside', 'beiseite', 'ayrılanlar'), t('points', 'Punkte', 'puanlar')];
/** What the readers find after the chosen kill. */
function chosenKill(points, kill) {
  const at = Math.min(kill, points.length), {view, tables} = points[at - 1], cut = tables.indexOf('cut'), fresh = tables.filter(state => state === 'new').length;
  if (cut >= 0) return t(`Kill ${at}: the table "${TABLES[cut].en}" is cut off in the middle of a line.`, `Stopp ${at}: Die Tabelle „${TABLES[cut].de}“ bricht mitten in einer Zeile ab.`, `${at}. durdurma: “${TABLES[cut].tr}” tablosu satırın ortasında kesik.`);
  const old = tables.length - fresh;
  if (view === 'broken') return t(`Kill ${at}: ${amount(fresh, 'table')} ${fresh === 1 ? 'is' : 'are'} new, ${old} ${old === 1 ? 'is' : 'are'} old.`, `Stopp ${at}: ${amount(fresh, 'Tabelle ist', 'Tabellen sind')} neu, ${old} ${old === 1 ? 'ist' : 'sind'} alt.`, `${at}. durdurma: ${fresh} tablo yeni, ${old} tablo eski.`);
  if (view === 'new') return t(`Kill ${at}: the readers have the whole new release.`, `Stopp ${at}: Die Leser haben das ganze neue Release.`, `${at}. durdurma: okuyucularda yeni sürümün tamamı var.`);
  return fresh ? t(`Kill ${at}: only the table "${TABLES[0].en}" is new, and it is the same in both releases.`, `Stopp ${at}: Nur die Tabelle „${TABLES[0].de}“ ist neu, und sie ist in beiden Releases gleich.`, `${at}. durdurma: yalnızca “${TABLES[0].tr}” tablosu yeni, o da iki sürümde aynı.`)
    : t(`Kill ${at}: the readers still have the whole old release.`, `Stopp ${at}: Die Leser haben noch das ganze alte Release.`, `${at}. durdurma: okuyucularda hâlâ eski sürümün tamamı var.`);
}
const swap = {
  id: 'swap', recorded: true, source: 'recorded', note: t('One cell is one kill: before a change on the disk, in the middle of a file or at the end', 'Eine Zelle ist ein harter Stopp: vor einer Änderung auf der Platte, mitten in einer Datei oder am Ende', 'Bir hücre bir durdurmadır: diskteki bir değişiklikten önce, bir dosyanın ortasında ya da en sonda'),
  ask: t('A new release replaces five tables, one after another. The process dies in the middle. What do the readers see?', 'Ein neues Release ersetzt fünf Tabellen, eine nach der anderen. Mittendrin stirbt der Prozess. Was sehen die Leser?', 'Yeni sürüm beş tabloyu art arda değiştiriyor. İşlem tam ortada ölüyor. Okuyucular ne görür?'),
  choices: [t('The old release', 'Das alte Release', 'Eski sürümü'), t('Old and new mixed', 'Alt und neu gemischt', 'Eski ve yeniyi karışık'), t('Nothing at all', 'Überhaupt nichts', 'Hiçbir şey')], right: 1,
  covered: t('Two ways to switch, with 14 and 4 recorded kills. The results are covered.', 'Zwei Arten umzuschalten, mit 14 und 4 aufgezeichneten Stopps. Die Ergebnisse sind noch verdeckt.', 'İki geçiş yolu, 14 ve 4 kayıtlı durdurma. Sonuçlar henüz kapalı.'),
  start: {way: 'copy', kill: 7},
  controls: (state, {data}) => [
    {kind: 'pick', key: 'way', label: t('Switch', 'Umschalten', 'Geçiş'), options: SWITCH, replay: false},
    {kind: 'slide', key: 'kill', label: t('Kill', 'Stopp', 'Durdurma'), min: 1, max: data[state.way].length},
  ],
  draw({way, kill}, {small, width, data, open}) {
    const left = small ? 2 : 176, cell = (width - left - 4) / 14, tone = {old: 'rest', new: 'ok', broken: 'stop'};
    let svg = '';
    SWITCH.forEach(([name, words], row) => {
      const y = small ? 50 + row * 70 : 34 + row * 56, high = 26, points = data[name], bad = points.filter(({view}) => view === 'broken').length, at = Math.min(kill, points.length);
      svg += text(0, small ? y - 14 : y + 12, words, name === way ? 'b' : '') + (open ? text(small ? width : 0, small ? y - 14 : y + 29, t(`${bad} of ${points.length} broken`, `${bad} von ${points.length} kaputt`, `${points.length} yerden ${bad} bozuk`), bad ? 's stop' : 's', small ? 'end' : 'start') : '');
      points.forEach(({view}, index) => {
        const x = left + index * cell, cx = x + (cell - 3) / 2, cy = y + high / 2;
        svg += box(x, y, cell - 3, high, open ? tone[view] : 'rest', 4) + (open && view === 'broken' ? line(`M${cx - 4} ${cy - 4}l8 8m0-8l-8 8`, 'white') : open && view === 'new' ? line(`M${cx - 5} ${cy}l4 4 7-8`, 'white') : '');
      });
      if (name === way) svg += struck(left + (at - 1) * cell + (small ? 0 : (cell - 3) / 2), y, cell - 3, high, small);
    });
    const points = data[way], {tables, view} = points[Math.min(kill, points.length) - 1], y = small ? 208 : 172, room = width / 5, seen = {old: t('old', 'alt', 'eski'), new: t('new', 'neu', 'yeni'), cut: t('cut off', 'halb', 'yarım')};
    svg += text(0, y - 12, t('What the readers find', 'Was die Leser finden', 'Okuyucuların bulduğu'), 'b') + (open ? text(width, y - 12, {old: t('the old release', 'das alte Release', 'eski sürüm'), new: t('the new release', 'das neue Release', 'yeni sürüm'), broken: t('no release at all', 'gar kein Release', 'hiçbir sürüm değil')}[view], view === 'broken' ? 'b stop' : 'b ok', 'end') : '');
    tables.forEach((state, index) => {
      const x = index * room;
      svg += box(x + 1, y, room - 7, 48, open ? {old: 'card', new: 'good', cut: 'bad'}[state] : 'free', 8) + text(x + room / 2 - 3, y + 20, TABLES[index], 's', 'middle') + text(x + room / 2 - 3, y + 38, open ? seen[state] : '?', state === 'cut' && open ? 's stop' : 'b', 'middle');
    });
    return {svg, height: y + 56, label: t(`Two ways to switch. Broken after a kill: ${SWITCH.map(([name, words]) => `${words.en.toLowerCase()} ${data[name].filter(point => point.view === 'broken').length} of ${data[name].length}`).join(', ')}. ${chosenKill(points, kill).en}`,
      `Zwei Arten umzuschalten. Kaputt nach einem Stopp: ${SWITCH.map(([name, words]) => `„${words.de}“ ${data[name].filter(point => point.view === 'broken').length} von ${data[name].length}`).join(', ')}. ${chosenKill(points, kill).de}`,
      `İki geçiş yolu. Durdurmadan sonra bozuk: ${SWITCH.map(([name, words]) => `${words.tr.toLocaleLowerCase('tr')} ${data[name].length} yerden ${data[name].filter(point => point.view === 'broken').length}`).join(', ')}. ${chosenKill(points, kill).tr}`)};
  },
  tell({way, kill}, {data}) {
    const points = data[way], bad = points.filter(({view}) => view === 'broken').length;
    return both(chosenKill(points, kill), way === 'copy'
      ? t(`${bad} of ${points.length} kills left something that was never a release.`, `Bei ${bad} von ${points.length} Stopps blieb etwas zurück, das nie ein Release war.`, `${points.length} durdurmadan ${bad} tanesi hiç yayımlanmamış bir şey bıraktı.`)
      : t(`The new tables wait in a folder of their own, and one single rename moves the pointer. ${bad} of ${points.length} kills left a mix.`, `Die neuen Tabellen warten in einem eigenen Ordner, und ein einziges Umbenennen setzt den Zeiger um. Bei ${bad} von ${points.length} Stopps blieb eine Mischung zurück.`, `Yeni tablolar kendi klasöründe bekler ve tek bir yeniden adlandırma işaretçiyi çevirir. ${points.length} durdurmadan ${bad} tanesi karışık sonuç bıraktı.`));
  },
};

/* ---------- Cluster: whose list is it? ---------- */

const LISTS = [['one_state', t('one for both', 'einer für beide', 'ikisi için tek')], ['own_state', t('one for each', 'je einer', 'her birine ayrı')]];
const LINES = {program: t('program', 'Programm', 'program'), password: t('password', 'Passwort', 'parola'), ledger: t('ledger', 'Journal', 'defter'), worker: t('worker', 'Worker', 'işleyici')};
const ROOMS = {production: t('Production', 'Produktion', 'Production'), staging: t('Staging', 'Staging', 'Staging')};
const lists = {
  id: 'lists', recorded: true, source: 'recorded', note: t('Read from a real cluster, once before and once after somebody builds staging', 'Aus einem echten Cluster gelesen, einmal bevor und einmal nachdem jemand Staging baut', 'Gerçek bir kümeden okundu, biri staging ortamını kurmadan önce ve kurduktan sonra'),
  ask: t('Terraform notes in a list, the state, what it has built. Production is running. Now somebody builds staging with the same code and the same state. What happens to production?',
    'Terraform notiert in einer Liste, dem State, was es gebaut hat. Die Produktion läuft. Jetzt baut jemand Staging mit demselben Code und demselben State. Was passiert mit der Produktion?',
    'Terraform kurduğu her şeyi state denen bir listeye yazar. Production çalışıyor. Şimdi biri aynı kod ve aynı state ile staging ortamını kuruyor. Production ortamına ne olur?'),
  choices: [t('Nothing, staging has another name', 'Nichts, Staging hat einen anderen Namen', 'Hiçbir şey, staging ortamının adı başka'), t('Terraform removes it and builds staging in its place', 'Terraform entfernt sie und baut Staging an ihrer Stelle', 'Terraform onu siler ve yerine staging kurar'),
    t('Nothing, Terraform stops with an error', 'Nichts, Terraform bricht mit einem Fehler ab', 'Hiçbir şey, Terraform hata verip durur')], right: 1,
  start: {state: 'one_state', step: 0}, after: {step: 1}, play: {key: 'step', from: 0, to: 1, pace: 1300},
  lab: {state: '#controls [name=state]'}, knows: {state: LISTS.map(([value]) => value)}, joins: true,
  controls: [{kind: 'pick', key: 'state', label: t('The state', 'Der State', 'State'), options: LISTS}],
  draw({state, step}, {small, width, data}) {
    const {moments: [before], moments, planned} = data[state], now = moments[step], names = Object.keys(LINES), own = state === 'own_state' && step === 1;
    const room = small ? width : 196, step640 = 46, column = width / 4;
    // Where each thing stands: in rows beside the sheet on a screen, in columns above and below it on a phone.
    const spot = (environment, index) => small ? [index * column + 3, environment === 'production' ? 66 : 258, column - 6, 34] : [environment === 'production' ? 10 : width - room + 10, 46 + index * step640, room - 20, 38];
    const sheet = (at, count) => small ? [0, count === 1 ? 153 : at ? 184 : 122, width, 52] : [count === 1 ? width / 2 - 50 : at ? 328 : 212, 20, 100, 214];
    const cell = ([x, y, wide], index) => small ? [x + index * column + column / 2, y + 40] : [x + wide / 2, y + 50 + index * step640];
    let svg = '';
    for (const environment of Object.keys(ROOMS)) {
      const {things, awards} = now.rooms[environment], was = before.rooms[environment], left = environment === 'production' ? 0 : width - room, there = things.length > 0, lost = was.things.length > 0 && !there, first = environment === 'production';
      const top = small ? first ? 22 : 252 : 30, high = small ? 84 : 204, title = small ? first ? 15 : 354 : 20;
      const sign = lost ? t('✗ gone', '✗ weg', '✗ silindi') : !there ? t('not built', 'nicht gebaut', 'kurulmadı') : step === 0 ? t('running', 'läuft', 'çalışıyor') : was.things.length ? t('✓ untouched', '✓ unberührt', '✓ dokunulmadı') : t('✓ new', '✓ neu', '✓ yeni');
      svg += text(left + 2, title, ROOMS[environment], 'b') + text(left + room - 2, title, sign, lost ? 's stop' : there && step ? 's ok' : 's', 'end') + box(left, top, room, high, there ? 'field' : 'free', 12);
      names.forEach((name, index) => {
        const [x, y, wide, tall] = spot(environment, index), here = things.includes(name), gone = !here && was.things.includes(name);
        if (!here && !gone) return;
        svg += box(x, y, wide, tall, here ? step && !was.things.includes(name) ? 'good' : 'card' : 'free', 8) + (small ? text(x + wide / 2, y + 22, LINES[name], 's', 'middle') : text(x + 12, y + 24, LINES[name], here ? '' : 's'));
        if (gone && (small || name !== 'ledger')) svg += small ? line(`M${x + 8} ${y + 17}H${x + wide - 8}`, 'stop') : line(`M${x + wide - 24} ${y + 14}l10 10m0-10l-10 10`, 'stop');
      });
      const [x, y, wide] = spot(environment, names.indexOf('ledger')), all = [...new Set([...was.awards, ...awards])];
      all.forEach((award, index) => {
        const here = awards.includes(award), at = small ? [x + wide / 2 + (index - (all.length - 1) / 2) * 32, first ? 46 : 318] : [x + wide - 22 - (all.length - 1 - index) * 36, y + 19];
        svg += bead(`${environment}-${award}`, ...at, award, here ? 'ok' : 'ghost', {r: 12, mark: here ? undefined : 'stop'});
      });
    }
    now.states.forEach(({holds}, at) => {
      const place640 = sheet(at, own ? 2 : 1), [x, y, wide, tall] = place640, owner = holds[0]?.[1];
      holds.forEach(([name, environment]) => {
        const index = names.indexOf(name), [cx, cy] = cell(place640, index), [ox, oy, owide, otall] = spot(environment, index), first = environment === 'production';
        svg += small ? line(first ? `M${cx} ${y}V${oy + otall}` : `M${cx} ${y + tall}V${oy}`, 'ink') : line(first ? `M${x} ${cy - 4}H${ox + owide}` : `M${x + wide} ${cy - 4}H${ox}`, 'ink');
      });
      svg += place('sheet' + at, x, y, `<path class="b-card" d="M0 6q0-6 6-6h${wide - 20}l14 14v${tall - 20}q0 6-6 6h${12 - wide}q-6 0-6-6z"/>` + line(`M${wide - 14} 0v14h14`, 'ink') +
        text(small ? 10 : 12, 20, 'State', 'b') + names.map((name, index) => {
          const [cx, cy] = cell([0, 0, wide, tall], index);
          return holds.some(([held]) => held === name) ? text(cx, cy, LINES[name], 's', 'middle') + (small ? '' : line(`M12 ${cy + 9}H${wide - 12}`, 'hair')) : '';
        }).join(''));
      if (owner === undefined) svg += text(x + wide / 2, y + tall / 2, t('empty', 'leer', 'boş'), 's', 'middle');
    });
    const y = small ? 380 : 262, [added, , removed] = planned;
    if (step) svg += text(width / 2, y, t(`Terraform: ${added} added, ${removed} removed`, `Terraform: ${added} neu, ${removed} entfernt`, `Terraform: ${added} eklendi, ${removed} silindi`), removed ? 'b stop' : 'b ok', 'middle');
    const said = code => Object.keys(ROOMS).map(environment => {
      const {things, awards} = now.rooms[environment], name = ROOMS[environment][code];
      return things.length ? `${name}: ${things.map(thing => LINES[thing][code]).join(', ')}, ${{en: 'awards', de: 'Belohnungen', tr: 'ödüller'}[code]} ${awards.join(', ')}` : `${name}: ${{en: 'nothing', de: 'nichts', tr: 'hiçbir şey'}[code]}`;
    }).join('. ') + '. ' + now.states.map(({holds}, at) => `State ${now.states.length > 1 ? at + 1 : ''}`.trim() + ': ' + [...new Set(holds.map(([, environment]) => ROOMS[environment][code]))].join(', ')).join('. ') + '.';
    return {svg, height: y + 10, label: every(said)};
  },
  tell({state, step}, {data}) {
    const {moments, planned: [added, , removed]} = data[state], was = moments[0].rooms.production, now = moments[step].rooms.production, awards = every(code => was.awards.join({en: ' and ', de: ' und ', tr: ' ve '}[code]));
    if (!step) return t(`Production is running. Its ledger holds ${was.awards.length} awards, and the state lists what Terraform has built.`, `Die Produktion läuft. In ihrem Journal stehen ${was.awards.length} Belohnungen, und der State listet auf, was Terraform gebaut hat.`, `Production çalışıyor. Defterinde ${was.awards.length} ödül var ve Terraform’un kurduğu her şey state’te yazıyor.`);
    return now.things.length
      ? t(`Staging starts with a list of its own, and that list is empty. Terraform adds ${added} objects and removes ${removed || 'none'}. Production keeps its awards ${awards.en}.`, `Staging beginnt mit einer eigenen, leeren Liste. Terraform legt ${added} Objekte an und entfernt ${removed || 'keins'}. Die Produktion behält ihre Belohnungen ${awards.de}.`, `Staging kendi boş listesiyle başlıyor. Terraform ${added} nesne ekliyor, ${removed ? `${removed} nesne siliyor` : 'hiçbir şey silmiyor'}. Production ${awards.tr} ödüllerini koruyor.`)
      : t(`Terraform makes the world equal to the code. Its list holds production, but the code now says staging. So it removes ${removed} objects and builds ${added} new ones. The ledger goes too, with the awards ${awards.en}.`,
        `Terraform macht die Welt so, wie der Code sie beschreibt. In seiner Liste steht die Produktion, aber der Code sagt jetzt Staging. Darum entfernt es ${removed} Objekte und baut ${added} neue. Auch das Journal geht, mit den Belohnungen ${awards.de}.`,
        `Terraform dünyayı koda uydurur. Listesinde production var, ama kod artık staging diyor. Bu yüzden ${removed} nesneyi silip ${added} yenisini kuruyor. Defter de ${awards.tr} ödülleriyle birlikte gidiyor.`);
  },
};

/* ---------- Metrics: where does a late refund count? ---------- */

const date = (iso, month = 'long') => every(code => {
  const moment = new Date(iso + 'T00:00:00Z');
  return `${moment.getUTCDate()}${code === 'de' ? '.' : ''} ${moment.toLocaleDateString(LANGUAGES[code].locale, {month, timeZone: 'UTC'})}`;
});
const BOOKED = [['award_day', t('on the day of its award', 'am Tag der Belohnung', 'ödülünün gününde')], ['arrival_day', t('on the day it arrives', 'am Tag der Ankunft', 'geldiği gün')]];
const minus = value => String(value).replace('-', '−');
/** The day of the newest award that a build has read. In the evening of this day, somebody looks at the report. */
const evening = (data, build) => data.award_day[build - 1].map(([, day]) => day).sort().at(-1);
const cohorts = {
  id: 'cohorts', recorded: true, source: 'recorded', note: t('Each number is what a cohort has left of the points of one day', 'Jede Zahl ist, was einer Kohorte von den Punkten eines Tages bleibt', 'Her sayı, bir kohortun bir günkü puanından kalandır'),
  ask: t('On 4 January, a player earns 4 points. On 8 January, they are taken back. The report shows how much of each day’s points is left. Which day loses the 4 points?',
    'Am 4. Januar verdient ein Spieler 4 Punkte. Am 8. Januar werden sie erstattet. Der Bericht zeigt, was von den Punkten jedes Tages übrig ist. Welcher Tag verliert die 4 Punkte?',
    'Bir oyuncu 4 Ocak’ta 4 puan kazanıyor. Puanlar 8 Ocak’ta geri alınıyor. Rapor, her günün puanından ne kaldığını gösteriyor. 4 puanı hangi gün kaybeder?'),
  choices: [t('4 January', '4. Januar', '4 Ocak'), t('8 January', '8. Januar', '8 Ocak'), t('None, 4 January is closed', 'Keiner, der 4. Januar ist abgeschlossen', 'Hiçbiri, 4 Ocak kapandı')], right: 0,
  covered: t('Three cohorts with the points of each day on the evening of 7 January. A refund of 4 points waits beside them.', 'Drei Kohorten mit den Punkten jedes Tages am Abend des 7. Januar. Daneben wartet eine Erstattung von 4 Punkten.', '7 Ocak akşamı üç kohort ve her günün puanı. Yanlarında 4 puanlık bir iade bekliyor.'),
  start: {build: 3, booked: 'award_day'}, after: {build: 4}, play: {key: 'build', from: 3, to: 4, pace: 1100},
  lab: {booked: '#controls [name=refunds]'}, knows: {booked: BOOKED.map(([value]) => value)}, joins: true,
  controls: (state, {data}) => [
    {kind: 'pick', key: 'booked', label: t('The refund counts', 'Die Erstattung zählt', 'İade sayılır'), options: BOOKED, replay: false},
    {kind: 'slide', key: 'build', label: t('Evening of', 'Abend am', 'Akşam'), min: 1, max: data.award_day.length, show: build => date(evening(data, build), 'short')},
  ],
  draw({build, booked}, {small, width, data, open}) {
    const end = data.award_day.at(-1), rows = [...new Set(end.map(([cohort]) => cohort))], days = [];
    for (let day = rows[0]; day <= data.arrived; day = new Date(Date.parse(day) + 864e5).toISOString().slice(0, 10)) days.push(day);
    const left = small ? 62 : 128, room = (width - left) / days.length, top = 74, step = 50, x = day => left + days.indexOf(day) * room, y = cohort => top + rows.indexOf(cohort) * step;
    const now = data[booked][build - 1], here = build === data.award_day.length && open, goal = booked === 'award_day' ? data.earned : data.arrived;
    let svg = text(0, top - 12, t('Cohort', 'Kohorte', 'Kohort'), 's');
    days.forEach(day => { svg += text(x(day) + room / 2, top - 12, date(day, 'short'), 's', 'middle'); });
    rows.forEach(cohort => { svg += text(0, y(cohort) + 27, date(cohort, small ? 'short' : 'long'), 'b') + line(`M0 ${y(cohort) + step - 3}H${width}`, 'hair'); });
    for (const [cohort, day, points] of now) {
      const wrong = here && booked === 'arrival_day' && cohort === data.earned && [data.earned, data.arrived].includes(day), right = here && booked === 'award_day' && cohort === data.earned && day === data.earned;
      svg += box(x(day) + 2, y(cohort) + 4, room - 4, step - 12, wrong ? 'bad' : right ? 'good' : 'card', 7) + text(x(day) + room / 2 - (wrong ? 8 : 0), y(cohort) + 28, minus(points), wrong ? 'b stop' : 'b', 'middle');
      if (wrong) svg += line(`M${x(day) + room / 2 + (small ? 5 : 8)} ${y(cohort) + (small ? 21 : 18)}l8 8m0-8l-8 8`, 'stop');
    }
    const wait = [x(data.arrived) + room / 2, 24], spot = [x(goal) + room - (small ? 9 : 14), y(data.earned) + 8];
    svg += here ? '' : text(wait[0] - 24, 21, t('Refund', 'Erstattung', 'İade'), 'b', 'end') + text(wait[0] - 24, 37, date(data.arrived), 's', 'end');
    svg += bead('refund', ...(here ? spot : wait), '−' + data.points, here ? (booked === 'award_day' ? 'ok' : 'stop') : 'wait', {r: small && here ? 11 : 14});
    const said = code => now.map(([cohort, day, points]) => `${date(cohort)[code]}, ${date(day)[code]}: ${minus(points)}`).join('. ');
    return {svg, height: top + rows.length * step + 4, label: t(`Points left, by cohort and day, on the evening of ${date(evening(data, build)).en}. ${said('en')}.`,
      `Übrige Punkte je Kohorte und Tag am Abend des ${date(evening(data, build)).de}. ${said('de')}.`, `${date(evening(data, build)).tr} akşamı, kohortlara ve günlere göre kalan puanlar. ${said('tr')}.`)};
  },
  tell({build, booked}, {data}) {
    const last = build === data.award_day.length, first = date(data.earned), late = date(data.arrived), {points} = data;
    if (!last) return t(`On the evening of ${date(evening(data, build)).en}, the refund has not arrived. The ${points} points of ${first.en} are still there, and the report is right for what is known.`,
      `Am Abend des ${date(evening(data, build)).de} ist die Erstattung noch nicht da. Die ${points} Punkte vom ${first.de} stehen noch im Bericht, und nach allem, was bekannt ist, stimmt er.`,
      `${date(evening(data, build)).tr} akşamı iade henüz gelmedi. ${first.tr} gününün ${points} puanı duruyor ve rapor bilinenlere göre doğru.`);
    const rest = minus(data.award_day.at(-1).find(([cohort, day]) => cohort === data.earned && day === data.earned)[2]);
    if (booked === 'award_day') return t(`The refund belongs to its award, so the report of ${late.en} lowers ${first.en} to ${rest}. No other day of the older reports changes.`,
      `Die Erstattung gehört zu ihrer Belohnung. Darum senkt der Bericht vom ${late.de} den ${first.de} auf ${rest}. Kein anderer Tag der älteren Berichte ändert sich.`,
      `İade, ödülüne aittir. Bu yüzden ${late.tr} raporu ${first.tr} gününü ${rest} puana düşürüyor. Eski raporlardaki başka hiçbir gün değişmiyor.`);
    const shown = data.arrival_day.at(-1).find(([cohort, day]) => cohort === data.earned && day === data.arrived)[2], total = sum(data.arrival_day.at(-1).filter(([cohort]) => cohort === data.earned).map(([, , left]) => left));
    return t(`${first.en} keeps ${points} points that nobody has any more. ${late.en} shows ${minus(shown)}, although the player earned ${shown + points} points that day. The total of ${total} is still right, so it hides both.`,
      `Der ${first.de} behält ${points} Punkte, die niemand mehr hat. Der ${late.de} zeigt ${minus(shown)}, obwohl der Spieler an dem Tag ${shown + points} Punkte verdient hat. Die Summe von ${total} stimmt trotzdem und verdeckt beides.`,
      `${first.tr} artık kimsede olmayan ${points} puanı koruyor. ${late.tr}, oyuncu o gün ${shown + points} puan kazandığı hâlde ${minus(shown)} gösteriyor. ${total} puanlık toplam yine de doğru ve ikisini de gizliyor.`);
  },
};

/* ---------- Technical diagrams: the rule at the door ---------- */

/** The rule of infra/modules/traffic/main.tf. tests/test_design_rules.mjs compares both. */
export const WORKERS = {min: 1, max: 4};
export const allowed = workers => Number.isInteger(workers) && workers >= WORKERS.min && workers <= WORKERS.max;
const PATH = [t('Call the module', 'Modul aufrufen', 'Modülü çağır'), t('Check the input', 'Eingabe prüfen', 'Girdiyi denetle'), t('Save the plan', 'Plan speichern', 'Planı kaydet'), t('Apply it', 'Anwenden', 'Uygula'), t('Clean up', 'Aufräumen', 'Temizle')];
const number = value => String(value).replace('.', LANGUAGES[language()].point);
const gate = {
  id: 'gate', source: 'rule', note: t('The module accepts whole numbers from 1 to 4', 'Das Modul akzeptiert ganze Zahlen von 1 bis 4', 'Modül 1 ile 4 arasındaki tam sayıları kabul eder'),
  ask: t('Terraform is asked for 5 workers, but the module allows 1 to 4. When does it stop?', 'Terraform soll 5 Worker anlegen, aber das Modul erlaubt nur 1 bis 4. Wann bricht Terraform ab?', 'Terraform’dan 5 işleyici isteniyor, ama modül 1 ile 4 arasına izin veriyor. Ne zaman durur?'),
  choices: [t('While planning', 'Schon beim Planen', 'Planlarken'), t('Half-way through the change', 'Mitten in der Änderung', 'Değişikliğin ortasında'), t('It creates only 4', 'Es legt nur 4 an', '4 tane oluşturur')], right: 0,
  covered: t('Five steps from the call to the clean-up. 5 workers are asked for, and the rule allows 1 to 4.', 'Fünf Schritte vom Aufruf bis zum Aufräumen. Verlangt sind 5 Worker, und die Regel erlaubt 1 bis 4.', 'Çağrıdan temizliğe beş adım. 5 işleyici isteniyor, kural 1 ile 4 arasına izin veriyor.'),
  start: {workers: 5, step: 0}, after: {step: 4}, play: {key: 'step', from: 0, to: 4, pace: 620},
  controls: [{kind: 'slide', key: 'workers', label: t('Workers', 'Worker', 'İşleyici'), min: 0, max: 6, step: .5, show: number}],
  draw({workers, step}, {small, width, open}) {
    const fine = allowed(workers), at = Math.min(step, fine ? 4 : 1), arrived = step >= (fine ? 4 : 1), tone = !open || !arrived ? 'sun' : fine ? 'ok' : 'stop';
    let svg = '';
    PATH.forEach((name, index) => {
      const reached = open && index <= at, blocked = open && arrived && !fine && index > 1, look = blocked ? 'free' : reached ? (index === 1 && arrived && !fine ? 'bad' : 'good') : 'card';
      if (small) svg += box(52, 6 + index * 50, width - 54, 38, look, 9) + text(66, 30 + index * 50, `${index + 1}.`, 'b') + text(86, 30 + index * 50, name, blocked ? 's' : '') + (index < 4 ? line(`M${width / 2 + 26} ${45 + index * 50}V${55 + index * 50}`, blocked || index === 1 && open && arrived && !fine ? 'rest' : 'soft') : '');
      else {
        const x = index * 130;
        svg += box(x, 58, 114, 56, look, 10) + text(x + 57, 80, index + 1, 'b', 'middle') + text(x + 57, 101, name, 's', 'middle') + (index < 4 ? arrow(x + 116, 86, x + 128, 86, blocked || index === 1 && open && arrived && !fine ? 'rest' : 'soft') : '');
      }
    });
    svg += bead('workers', small ? 24 : at * 130 + 57, small ? 25 + at * 50 : 32, number(workers), tone, {r: 16, mark: open && arrived ? (fine ? 'ok' : 'stop') : undefined});
    const y = small ? 288 : 152, room = small ? width - 24 : 420, left = small ? 12 : 120, x = value => left + value / 6 * room;
    if (!small) svg += text(0, y + 5, t('The rule', 'Die Regel', 'Kural'), 'b');
    svg += box(x(WORKERS.min) - 12, y - 11, x(WORKERS.max) - x(WORKERS.min) + 24, 22, 'good', 11) + line(`M${x(0)} ${y}H${x(6)}`, 'soft');
    for (let value = 0; value <= 6; value++) svg += `<circle class="b-${allowed(value) ? 'ok' : 'rest'}" cx="${x(value)}" cy="${y}" r="5"/>` + text(x(value), y + 28, value, allowed(value) ? 'b' : 's', 'middle');
    svg += place('chosen', x(workers), y - 14, '<path class="b-ink" d="M0 0l-6-10h12z"/>');
    return {svg, height: y + 36, label: t(`${amount(workers, 'worker')}. ${fine ? 'The value passes the check and reaches the end.' : 'The check of the input stops the value, and nothing after it runs.'}`, `${number(workers)} Worker. ${fine ? 'Der Wert besteht die Prüfung und kommt bis zum Ende.' : 'Die Prüfung der Eingabe stoppt den Wert, und danach läuft nichts mehr.'}`, `${number(workers)} işleyici. ${fine ? 'Değer denetimden geçip sona ulaşıyor.' : 'Girdi denetimi değeri durduruyor, sonrası hiç çalışmıyor.'}`)};
  },
  tell: ({workers}) => allowed(workers)
    ? t('The value fits the rule. The plan is saved, and exactly this plan is applied.', 'Der Wert passt zur Regel. Der Plan wird gespeichert, und genau dieser Plan wird angewendet.', 'Değer kurala uyuyor. Plan kaydedilir ve tam olarak bu plan uygulanır.')
    : t(`${number(workers)} breaks the rule, so there is no plan at all. Nothing was created, and nothing has to be cleaned up. The earlier a check stands, the cheaper is the mistake.`, `${number(workers)} verletzt die Regel, darum gibt es gar keinen Plan. Nichts wurde angelegt, und nichts muss aufgeräumt werden. Je früher eine Prüfung steht, desto billiger ist der Fehler.`, `${number(workers)} kurala uymuyor, bu yüzden plan hiç oluşmuyor. Hiçbir şey kurulmadı, temizlenecek bir şey de yok. Denetim ne kadar öndeyse hata o kadar ucuzdur.`),
};

/* ---------- Atlas: where does a number come from? ---------- */

const SHELVES = [
  ['measured', t('Measured', 'Gemessen', 'Ölçüldü'), t('a program ran', 'ein Programm lief', 'program çalıştı'), 'good'],
  ['modelled', t('Computed', 'Berechnet', 'Hesaplandı'), t('from assumptions', 'aus Annahmen', 'varsayımlardan'), 'late'],
  ['invented', t('Made up', 'Erfunden', 'Uyduruldu'), t('input of the game', 'Eingabe im Spiel', 'oyunun girdisi'), 'card'],
];
/** Every number of the picture, taken from the same place as the page that shows it. */
export const numbers = data => [
  {kind: 'measured', value: count(data.events), what: t('events in the sink', 'Events im Ziel', 'hedefteki olay')},
  {kind: 'modelled', value: count(calculate(presets.liveops.inputs).peakEventsPerSecond), what: t('events/s at the peak', 'Events/s in der Spitze', 'tepe, olay/sn')},
  {kind: 'invented', value: money(998), what: t('revenue of two sales', 'Umsatz zweier Käufe', 'iki satışın geliri')},
  {kind: 'measured', value: `${data.kills[0]} / ${data.kills[1]}`, what: t('kills cost an award', 'Stopps mit Verlust', 'durdurmada ödül kayboldu')},
  {kind: 'modelled', value: t(`${catchUp(10).length - 11} s`, `${catchUp(10).length - 11} s`, `${catchUp(10).length - 11} sn`), what: t('to work off a queue', 'bis zur leeren Queue', 'kuyruğu eritmek')},
  {kind: 'invented', value: data.weekly, what: t('players in a week', 'Spieler einer Woche', 'haftalık oyuncu')},
  {kind: 'measured', value: `${Math.round(data.cached)} ms`, what: t('fastest cached run', 'Bestzeit mit Cache', 'önbellekli en hızlı')},
  {kind: 'modelled', value: t(`${presets.liveops.inputs.replicationLagMinutes} min`, `${presets.liveops.inputs.replicationLagMinutes} min`, `${presets.liveops.inputs.replicationLagMinutes} dk`), what: t('of data at risk', 'Daten in Gefahr', 'veri risk altında')},
  {kind: 'invented', value: money(sum([...new Map(batches.flat().filter(([, , cents]) => cents > 0).map(row => [row[0], row[2]])).values()])), what: t('Gold after 3 batches', 'Gold nach 3 Batches', '3 parti sonra Gold')},
];
const kinds = {
  id: 'kinds', recorded: true, source: 'recorded', note: t('Only the numbers on the first shelf', 'Nur die Zahlen im ersten Regal', 'Yalnızca ilk raftaki sayılar'),
  ask: t('This portfolio shows 600 events in the sink, a peak of 41,667 events per second and $9.98 of revenue. Which number was measured in a real run?', 'Dieses Portfolio zeigt 600 Events im Ziel (Sink), eine Spitze von 41.667 Events pro Sekunde und 9,98\u00a0$ Umsatz. Welche Zahl wurde in einem echten Lauf gemessen?', 'Bu portföyde hedefe ulaşan 600 olay, saniyede 41.667 olaylık bir tepe ve 9,98\u00a0$ gelir var. Hangi sayı gerçek bir koşuda ölçüldü?'),
  choices: [t('600 events', '600 Events', '600 olay'), t('41,667 per second', '41.667 pro Sekunde', 'saniyede 41.667'), t('$9.98', '9,98\u00a0$', '9,98\u00a0$')], right: 0,
  start: {shown: 3},
  controls: [{kind: 'slide', key: 'shown', label: t('Numbers of the studio', 'Zahlen des Studios', 'Stüdyodaki sayılar'), min: 3, max: 9}],
  draw({shown}, {small, width, data, open}) {
    const rows = open ? Math.ceil(shown / 3) : 1, cards = numbers(data).slice(0, shown), gap = small ? 6 : 14, room = (width - 2 * gap) / 3, high = small ? 60 : 50, top = high + 50, fill = {measured: 0, modelled: 0, invented: 0};
    let svg = '';
    SHELVES.forEach(([kind, name, words, tone], index) => {
      const x = index * (room + gap);
      svg += box(x, top - 40, room, 44 + rows * (high + 6), open ? 'field' : 'free', 10) + text(x + room / 2, top - 21, name, 'b', 'middle') + text(x + room / 2, top - 5, words, 's', 'middle');
    });
    cards.forEach(({kind, value, what}, index) => {
      const column = SHELVES.findIndex(([name]) => name === kind), x = (open ? column : (index + 1) % 3) * (room + gap) + 5, y = open ? top + 4 + fill[kind]++ * (high + 6) : 0;
      svg += place('card' + index, x, y, box(0, 0, room - 10, high, open ? SHELVES[column][3] : 'card', 8) + text((room - 10) / 2, 21, value, 'b', 'middle') + lines((room - 10) / 2, small ? 37 : 39, what, room - 16, 's', 'middle', 14));
    });
    return {svg, height: top + 8 + rows * (high + 6), label: open ? t(`Numbers by origin. ${cards.map(({kind, value, what}) => `${typeof value === 'object' ? value.en : value} ${what.en}: ${kind}`).join(', ')}.`, `Zahlen nach Herkunft. ${SHELVES.map(([shelf, name]) => `${name.de}: ${cards.filter(({kind}) => kind === shelf).map(({value, what}) => `${typeof value === 'object' ? value.de : value} ${what.de}`).join(', ')}`).join('. ')}.`, `Kaynağına göre sayılar. ${cards.map(({kind, value, what}) => `${typeof value === 'object' ? value.tr : value} ${what.tr}: ${SHELVES.find(([name]) => name === kind)[1].tr.toLocaleLowerCase('tr')}`).join(', ')}.`) : t('Three numbers without a shelf.', 'Drei Zahlen ohne Regal.', 'Henüz rafı olmayan üç sayı.')};
  },
  tell: () => t('A measured number comes from a program that ran and wrote it down. A computed one is as good as its assumptions. Made-up input shows that the logic is right, not that the business is big. Say which one it is before somebody asks.',
    'Eine gemessene Zahl stammt aus einem Programm, das gelaufen ist und sie aufgeschrieben hat. Eine berechnete ist so gut wie ihre Annahmen. Erfundene Eingaben zeigen, dass die Logik stimmt, nicht dass das Geschäft groß ist. Sag dazu, was es ist, bevor jemand fragt.',
    'Ölçülen sayıyı, çalışıp onu kaydeden bir program verir. Hesaplanan sayı, varsayımları kadar iyidir. Uydurma girdi mantığın doğru olduğunu gösterir, işin büyük olduğunu değil. Sorulmadan önce hangisi olduğunu söyle.'),
};

export const scenes = {kills, offsets, bookmark, watermark, runs, delta, late, layers, pointer, actives, versions, teams, drift, swap, lists, cohorts, gate, signals, outage, backlog, topics, kinds};
