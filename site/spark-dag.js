// The frame of this section stands in notebook.html. This script fills it with one join in five strategies, in English and Turkish.
import {t, write} from './lab-words.js';

const HASH = t('Hash shuffle on player_id', 'player_id üzerinden hash shuffle');
const scenarios = {
  smj: {
    title: t('Sort-merge join', 'Sıralayarak birleştirme'),
    join: 'SortMergeJoin',
    exchange: HASH,
    right: HASH,
    partitions: [68, 8, 8, 8, 8],
    lesson: t('Spark repartitions both inputs by join key, then sorts matching partitions. A hot key concentrates rows in one partition and can leave one task running after the other tasks finish.',
      'Spark iki girdiyi de birleştirme anahtarına göre yeniden bölümlere dağıtır, sonra eşleşen bölümleri sıralar. Yoğun bir anahtar satırları tek bölümde toplar. O zaman diğer görevler biterken bir görev hâlâ çalışabilir.'),
    check: t('Inspect Exchange and SortMergeJoin in the physical plan. Compare the largest task with the median.',
      'Fiziksel planda “Exchange” ve SortMergeJoin adımlarına bak. En büyük görevi ortancayla karşılaştır.'),
  },
  salt: {
    title: t('Salt the hot key', 'Yoğun anahtarı tuzla'),
    join: t('SortMergeJoin on (player_id, salt)', 'SortMergeJoin, player_id ve tuz ile'),
    exchange: t('Hash shuffle on player_id + salt', 'player_id + tuz üzerinden hash shuffle'),
    right: t('Replicate the hot dimension row for each salt', 'Yoğun anahtarın boyut satırını her tuz için çoğalt'),
    partitions: [25, 25, 25, 25],
    lesson: t('Assign hot-key fact rows a deterministic salt and copy the matching dimension row to every salt. Each fact row still matches once for a unique dimension key. The fact data is redistributed before the join.',
      'Yoğun anahtarlı olgu satırlarına belirli bir kurala göre tuz ekle ve eşleşen boyut satırını her tuz için kopyala. Boyut anahtarı tekil olduğu sürece her olgu satırı yine bir kez eşleşir. Olgu verisi birleştirmeden önce yeniden dağıtılır.'),
    check: t('Compare row counts and matched IDs with the baseline. Check the cost of replicating the dimension rows.',
      'Satır sayılarını ve eşleşen kimlikleri ilk planla karşılaştır. Boyut satırlarını çoğaltmanın bedeline de bak.'),
  },
  aqe: {
    title: t('Adaptive Query Execution', 'AQE · uyarlanan plan'),
    join: t('SortMergeJoin with split reads', 'SortMergeJoin, bölünmüş okumalarla'),
    exchange: t('Run the original shuffle, then inspect partition sizes', 'İlk plandaki shuffle’ı çalıştır, sonra bölümlerin boyuna bak'),
    right: t('Reuse matching dimension data for the split reads', 'Bölünmüş okumalarda eşleşen boyut verisini yeniden kullan'),
    partitions: [23, 23, 22, 8, 8, 8, 8],
    lesson: t('AQE uses runtime shuffle statistics. When an eligible sort-merge join partition exceeds both skew thresholds, Spark can split its read and replicate corresponding data from the other side.',
      'AQE, koşu sırasında shuffle’dan topladığı istatistikleri kullanır. Birleştirmenin uygun bir bölümü iki dengesizlik eşiğini de aşarsa Spark onu parça parça okuyabilir ve öbür tarafta ona karşılık gelen veriyi çoğaltabilir.'),
    check: t('Inspect the final adaptive plan and compare heavy task durations. The initial plan can differ from the final plan.',
      'Uyarlanmış son plana bak ve ağır görevlerin sürelerini karşılaştır. İlk plan son plandan farklı olabilir.'),
    split: true,
  },
  broadcast: {
    title: t('Broadcast hash join', 'Herkese dağıt (broadcast)'),
    join: 'BroadcastHashJoin',
    exchange: t('Keep fact scan partitions', 'Olgu taramasının bölümlerini koru'),
    right: t('Broadcast the small build side to executors', 'Küçük tarafı bütün executor’lara dağıt (broadcast)'),
    partitions: [25, 25, 25, 25],
    lesson: t('Spark builds a hash table from the small dimension and shares it with executors. Fact partitions can probe it locally. This removes the fact-side join shuffle in this example.',
      'Spark küçük boyut tablosundan bir hash tablosu kurar ve onu executor’larla paylaşır. Olgu bölümleri bu tabloya kendi yerlerinde bakar. Böylece bu örnekte olgu tarafının birleştirme için shuffle yapması gerekmez.'),
    check: t('Inspect BroadcastExchange and BroadcastHashJoin. Check whether the build side fits in executor memory and compare shuffle bytes.',
      'BroadcastExchange ve BroadcastHashJoin adımlarına bak. Küçük taraf executor belleğine sığıyor mu, kontrol et ve shuffle baytlarını karşılaştır.'),
  },
  cache: {
    title: t('Cache a reused result', 'Sonucu önbelleğe al'),
    join: t('InMemoryTableScan on the next action', 'Sonraki işlemde InMemoryTableScan'),
    exchange: t('Materialize the joined result on the first action', 'Birleştirmenin sonucunu ilk işlemde sakla'),
    right: t('Read the small dimension while filling the cache', 'Önbelleği doldururken küçük boyut tablosunu oku'),
    partitions: [25, 25, 25, 25],
    lesson: t('The first action fills the cache. The diagram shows the later action reusing the materialized partitions. Persisting an intermediate result trades memory for avoided recomputation.',
      'İlk işlem önbelleği doldurur. Diyagram, sonraki işlemin saklanan bölümleri yeniden kullandığını gösteriyor. Ara sonucu saklayınca bellek harcarsın ama aynı şeyi yeniden hesaplamazsın.'),
    check: t('Compare first-action and repeated-action costs separately. Unpersist cached data when the workload no longer needs it.',
      'İlk işlemin ve tekrarlanan işlemin maliyetini ayrı ayrı karşılaştır. İş yükünün artık ihtiyacı kalmayınca önbelleği boşalt.'),
  },
};

const mount = document.getElementById('dag');
if (mount) {
  const byId = id => mount.querySelector('#' + id);
  const strategy = byId('spark-strategy');
  const stepButton = byId('spark-step');
  const playButton = byId('spark-play');
  const phaseNav = byId('spark-phases');
  const phases = [t('Scan', 'Tarama'), t('Exchange', 'Dağıtım'), t('Join', 'Birleştirme'), t('Result', 'Sonuç')];
  const phaseDescriptions = [
    t('The scan reads the fact and dimension inputs. Each scan partition can be processed by its own task.',
      'Tarama, olgu ve boyut girdilerini okur. Her tarama bölümünü ayrı bir görev işleyebilir.'),
    t('The exchange determines where rows move. A shuffle creates a stage boundary. A local read can retain the current partitioning.',
      'Dağıtım (exchange), satırların nereye gideceğini belirler. Shuffle bir aşama sınırı oluşturur. Yerel okuma ise şimdiki bölümlemeyi koruyabilir.'),
    t('A task processes one partition or adaptive partition split. This model shows two executors, each with two task slots.',
      'Bir görev tek bir bölümü ya da AQE’nin böldüğü bir parçayı işler. Bu modelde iki executor var, her birinde iki görev yeri.'),
    t('The logical join result is the same for equivalent plans. Compare the work required to arrive here.',
      'Eşdeğer planlarda birleştirmenin mantıksal sonucu aynıdır. Buraya varmak için gereken işi karşılaştır.'),
  ];
  let phase = 0;
  let timer;

  function make(tag, look, words) {
    const element = document.createElement(tag);
    if (look) element.className = look;
    return words === undefined ? element : write(element, words);
  }

  for (const [id, scenario] of Object.entries(scenarios)) {
    strategy.add(write(new Option('', id), scenario.title));
  }
  phases.forEach((name, index) => {
    const item = document.createElement('li');
    const button = make('button', '', name);
    button.type = 'button';
    button.addEventListener('click', () => {
      stop();
      phase = index;
      render();
    });
    item.append(button);
    phaseNav.append(item);
  });

  function stop() {
    clearInterval(timer);
    timer = undefined;
    write(playButton, t('Play', 'Oynat'));
    playButton.setAttribute('aria-pressed', 'false');
  }

  function step() {
    if (phase < phases.length - 1) phase++;
    if (phase === phases.length - 1) stop();
    render();
  }

  function card(label, text) {
    const box = make('div', 'spark-card');
    box.append(make('span', '', label), make('strong', '', text));
    return box;
  }

  const rowsOf = rows => t(`${rows} rows`, `${rows} satır`);

  function partitionList(values) {
    const list = make('ul', 'spark-partitions');
    list.append(...values.map((rows, index) => {
      const hot = rows > 45, item = make('li', hot ? 'spark-hot' : ''), {en, tr} = rowsOf(rows);
      item.style.setProperty('--fill', `${Math.round(rows / Math.max(...values) * 100)}%`);
      item.append(make('span', '', t(`P${index + 1} · ${en}${hot ? ' · hot' : ''}`, `P${index + 1} · ${tr}${hot ? ' · yoğun' : ''}`)));
      return item;
    }));
    return list;
  }

  function executorList(values) {
    const place = make('div', 'spark-workers');
    const lists = [0, 1].map(index => {
      const worker = make('div', 'spark-worker'), tasks = make('ul');
      worker.append(make('strong', '', `Executor ${index + 1}`), make('span', '', t('2 task slots', '2 görev yeri')), tasks);
      place.append(worker);
      return tasks;
    });
    values.forEach((rows, index) => {
      const executor = Math.floor((index % 4) / 2), wave = Math.floor(index / 4) + 1, {en, tr} = rowsOf(rows);
      const task = make('li', rows > 45 ? 'spark-hot' : '');
      task.append(`T${index + 1} → P${index + 1}`, make('small', '', t(`${en} · wave ${wave}`, `${tr} · ${wave}. tur`)));
      lists[executor].append(task);
    });
    return place;
  }

  function render() {
    const scenario = scenarios[strategy.value];
    const cachedRead = strategy.value === 'cache';
    const FIRST = t('First action', 'İlk işlem');
    const states = [
      cachedRead ? [card(FIRST, t('Materialize the join', 'Birleştirmeyi sakla')), card(t('Storage', 'Saklama'), t('Persist result partitions', 'Sonucun bölümlerini tut'))]
        : [card(t('Fact input', 'Olgu girdisi'), t('Game events', 'Oyun olayları')), card(t('Build input', 'Küçük girdi'), t('Player dimension', 'Oyuncu tablosu (boyut)'))],
      [card(cachedRead ? FIRST : t('Fact path', 'Olgu tablosunun yolu'), scenario.exchange), card(cachedRead ? FIRST : t('Dimension path', 'Boyut tablosunun yolu'), scenario.right)],
      [card(cachedRead ? t('Repeated action', 'Tekrarlanan işlem') : t('Join stage', 'Birleştirme aşaması'), scenario.join)],
      [card(t('Result', 'Sonuç'), t('Joined game events', 'Birleştirilmiş oyun olayları'))],
    ];
    byId('spark-graph').replaceChildren(...states.map((cards, index) => {
      const row = make('div', `spark-row spark-row-${index}${phase === index ? ' spark-current' : ''}`);
      row.append(...cards);
      return row;
    }));
    const now = phases[phase];
    const status = [make('h3', '', t(`${now.en} phase`, `Evre: ${now.tr.toLocaleLowerCase('tr')}`)), make('p', '', phaseDescriptions[phase])];
    if (phase === 2) {
      const details = make('div', 'spark-stage-details'), left = make('div'), right = make('div');
      left.append(make('h4', '', scenario.split ? t('Join-stage partition reads', 'Birleştirme aşamasında okunan parçalar') : t('Join-stage fact partitions', 'Birleştirme aşamasının olgu bölümleri')), partitionList(scenario.partitions));
      right.append(make('h4', '', t('Example task placement', 'Örnek görev dağılımı')), executorList(scenario.partitions));
      details.append(left, right);
      status.push(details);
    }
    byId('spark-stage').replaceChildren(...status);
    write(byId('spark-explanation'), scenario.lesson);
    write(byId('spark-check'), scenario.check);
    [...phaseNav.querySelectorAll('button')].forEach((button, index) => {
      button.setAttribute('aria-current', phase === index ? 'step' : 'false');
    });
    stepButton.disabled = phase === phases.length - 1;
  }

  strategy.addEventListener('change', () => {
    stop();
    phase = 1;
    render();
  });
  stepButton.addEventListener('click', () => {
    stop();
    step();
  });
  playButton.addEventListener('click', () => {
    if (timer) {
      stop();
      return;
    }
    if (phase === phases.length - 1) phase = 0;
    write(playButton, t('Pause', 'Duraklat'));
    playButton.setAttribute('aria-pressed', 'true');
    render();
    timer = setInterval(step, 1900);
  });
  byId('spark-reset').addEventListener('click', () => {
    stop();
    phase = 0;
    render();
  });
  stop();
  render();
}
