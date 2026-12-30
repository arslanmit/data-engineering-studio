import { numbers, t } from './languages.js';

/**
 * Planning model for an event platform. All inputs are scenario assumptions.
 * MB and GB are decimal. Executor memory is expressed in GiB.
 */
export const fields = {
  dau: { label: t('Daily active players', 'Aktive Spieler pro Tag', 'Günlük aktif oyuncu'), min: 1, max: 500_000_000, step: 1, unit: t('players', 'Spieler', 'kişi') },
  eventsPerPlayer: { label: t('Events per player per day', 'Events pro Spieler und Tag', 'Oyuncu başına günlük olay'), min: 1, max: 10_000, step: 1, unit: t('events', 'Events', 'adet') },
  eventBytes: { label: t('Average serialized event size', 'Mittlere Größe eines serialisierten Events', 'Serileştirilmiş olayın ortalama boyutu'), min: 1, max: 1_000_000, step: 1, unit: t('bytes', 'Byte', 'bayt') },
  peakMultiplier: { label: t('Peak-to-average traffic ratio', 'Spitzenlast im Verhältnis zum Durchschnitt', 'Tepe trafiğin ortalamaya oranı'), min: 1, max: 100, step: 'any', unit: '×' },
  headroom: { label: t('Provisioning headroom', 'Reserve bei der Kapazität', 'Yedek kapasite payı'), min: 1, max: 10, step: 'any', unit: '×' },
  hotDays: { label: t('Hot lake retention', 'Aufbewahrung im Hot Tier des Lakes', 'Veri gölünde sıcak saklama süresi'), min: 0, max: 10_000, step: 1, unit: t('days', 'Tage', 'gün') },
  archiveDays: { label: t('Total lake retention', 'Aufbewahrung im Lake insgesamt', 'Veri gölünde toplam saklama süresi'), min: 0, max: 10_000, step: 1, unit: t('days', 'Tage', 'gün') },
  compressionRatio: { label: t('Lake stored bytes / raw bytes', 'Gespeicherte Bytes im Lake / Rohbytes', 'Gölde saklanan bayt / ham bayt'), min: 0.01, max: 1, step: 'any', unit: '×' },
  kafkaRetentionHours: { label: t('Kafka retention', 'Aufbewahrung in Kafka', 'Kafka saklama süresi'), min: 1, max: 8_760, step: 1, unit: t('hours', 'Stunden', 'saat') },
  replicationFactor: { label: t('Kafka replication factor', 'Replikationsfaktor in Kafka', 'Kafka replikasyon faktörü'), min: 1, max: 9, step: 1, unit: t('replicas', 'Replikate', 'kopya') },
  partitionMBps: { label: t('Assumed ingress per Kafka partition', 'Angenommener Zufluss je Kafka-Partition', 'Kafka bölümü başına giriş varsayımı'), min: 0.01, max: 1_000, step: 'any', unit: t('MB/s', 'MB/s', 'MB/sn') },
  partitionEventsPerSecond: { label: t('Assumed consumer rate per partition', 'Angenommene Consumer-Rate je Partition', 'Bölüm başına tüketici hızı varsayımı'), min: 1, max: 10_000_000, step: 1, unit: t('events/s', 'Events/s', 'olay/sn') },
  sparkEventsPerCore: { label: t('Assumed Spark processing rate per core', 'Angenommene Spark-Rate je Kern', 'Çekirdek başına Spark işleme hızı varsayımı'), min: 1, max: 10_000_000, step: 1, unit: t('events/s/core', 'Events/s/Kern', 'olay/sn/çekirdek') },
  coresPerExecutor: { label: t('Spark cores per executor', 'Spark-Kerne je Executor', 'Executor başına Spark çekirdeği'), min: 1, max: 64, step: 1, unit: t('cores', 'Kerne', 'adet') },
  gibPerExecutor: { label: t('Spark memory per executor', 'Spark-Speicher je Executor', 'Executor başına Spark belleği'), min: 1, max: 1_024, step: 'any', unit: 'GiB' },
  computeHoursPerMonth: { label: t('Spark runtime per month', 'Spark-Laufzeit pro Monat', 'Spark’ın aylık çalışma süresi'), min: 0, max: 744, step: 'any', unit: t('hours', 'Stunden', 'saat') },
  computeUsdPerCoreHour: { label: t('Illustrative compute rate', 'Beispielpreis für Rechenleistung', 'Örnek işlem ücreti'), min: 0, max: 100, step: 'any', unit: t('USD/core-hour', 'USD/Kernstunde', 'USD/çekirdek-saat') },
  hotUsdPerGBMonth: { label: t('Illustrative hot storage rate', 'Beispielpreis für Hot Storage', 'Örnek sıcak saklama ücreti'), min: 0, max: 100, step: 'any', unit: t('USD/GB-month', 'USD/GB-Monat', 'USD/GB-ay') },
  archiveUsdPerGBMonth: { label: t('Illustrative archive storage rate', 'Beispielpreis für Archivspeicher', 'Örnek arşiv saklama ücreti'), min: 0, max: 100, step: 'any', unit: t('USD/GB-month', 'USD/GB-Monat', 'USD/GB-ay') },
  kafkaUsdPerGBMonth: { label: t('Illustrative Kafka disk rate', 'Beispielpreis für Kafka-Disks', 'Örnek Kafka disk ücreti'), min: 0, max: 100, step: 'any', unit: t('USD/GB-month', 'USD/GB-Monat', 'USD/GB-ay') },
  targetRtoMinutes: { label: t('Recovery time objective', 'Ziel für die Wiederherstellungszeit, RTO', 'Kurtarma süresi hedefi, RTO'), min: 0, max: 10_080, step: 'any', unit: t('minutes', 'Minuten', 'dakika') },
  restoreMinutes: { label: t('Assumed end-to-end restore time', 'Angenommene Wiederherstellungszeit, Ende zu Ende', 'Uçtan uca geri yükleme süresi varsayımı'), min: 0, max: 10_080, step: 'any', unit: t('minutes', 'Minuten', 'dakika') },
  targetRpoMinutes: { label: t('Recovery point objective', 'Ziel für den höchsten Datenverlust, RPO', 'Kurtarma noktası hedefi, RPO'), min: 0, max: 10_080, step: 'any', unit: t('minutes', 'Minuten', 'dakika') },
  replicationLagMinutes: { label: t('Assumed recovery point lag', 'Angenommener Rückstand der Kopie', 'Kurtarma noktası gecikmesi varsayımı'), min: 0, max: 10_080, step: 'any', unit: t('minutes', 'Minuten', 'dakika') },
};

const globalInputs = {
  dau: 10_000_000,
  eventsPerPlayer: 40,
  eventBytes: 800,
  peakMultiplier: 5,
  headroom: 1.3,
  hotDays: 14,
  archiveDays: 365,
  compressionRatio: 0.35,
  kafkaRetentionHours: 48,
  replicationFactor: 3,
  partitionMBps: 4,
  partitionEventsPerSecond: 2_500,
  sparkEventsPerCore: 1_200,
  coresPerExecutor: 4,
  gibPerExecutor: 16,
  computeHoursPerMonth: 730,
  computeUsdPerCoreHour: 0.05,
  hotUsdPerGBMonth: 0.025,
  archiveUsdPerGBMonth: 0.004,
  kafkaUsdPerGBMonth: 0.09,
  targetRtoMinutes: 30,
  restoreMinutes: 20,
  targetRpoMinutes: 5,
  replicationLagMinutes: 2,
};

export const presets = {
  global: {
    name: t('Global game telemetry', 'Globale Spieltelemetrie', 'Küresel oyun verisi'),
    description: t('Daily players generate product, economy and client reliability events across regions.',
      'Die Spieler erzeugen jeden Tag in allen Regionen Events zu Produkt, Spielwirtschaft und Stabilität des Clients.',
      'Günlük oyuncular her bölgede ürün, ekonomi ve istemci güvenilirliği olayları üretiyor.'),
    inputs: { ...globalInputs },
  },
  launch: {
    name: t('Regional launch', 'Regionaler Launch', 'Bölgesel çıkış'),
    description: t('A new title needs inexpensive daily reporting and a short recovery window for the launch dashboard.',
      'Ein neues Spiel braucht günstige tägliche Berichte und eine kurze Wiederherstellungszeit für das Launch-Dashboard.',
      'Yeni bir oyun, ucuz bir günlük rapor ile çıkış panosu için kısa bir kurtarma süresi istiyor.'),
    inputs: {
      ...globalInputs, dau: 180_000, eventsPerPlayer: 24, peakMultiplier: 8, hotDays: 7,
      archiveDays: 90, computeHoursPerMonth: 120, targetRtoMinutes: 45, restoreMinutes: 75,
      targetRpoMinutes: 15, replicationLagMinutes: 10,
    },
  },
  liveops: {
    name: t('Live event and store sale', 'Live-Event mit Rabatt', 'Canlı etkinlik ve indirim'),
    description: t('A scheduled tournament and limited offer create a synchronized traffic spike and stricter recovery targets.',
      'Ein geplantes Turnier und ein befristetes Angebot lassen den Traffic auf einen Schlag steigen und verschärfen die Ziele für die Wiederherstellung.',
      'Planlı bir turnuva ile kısa süreli bir teklif trafiği aynı anda yükseltiyor ve kurtarma hedeflerini sıkılaştırıyor.'),
    inputs: {
      ...globalInputs, dau: 3_000_000, eventsPerPlayer: 60, peakMultiplier: 20, headroom: 1.5,
      targetRtoMinutes: 10, restoreMinutes: 20, targetRpoMinutes: 1, replicationLagMinutes: 3,
    },
  },
};

const secondsPerDay = 86_400;
const bytesPerMB = 1_000_000;
const bytesPerGB = 1_000_000_000;

/** Says in each language why the model cannot compute with an input. */
class InputError extends RangeError {
  constructor(words) {
    super(words.en);
    this.words = words;
  }
}

/**
 * Return steady-state storage, peak-load sizing, partial monthly cost and objective gaps.
 *
 * Lake compression applies to both storage tiers. Kafka disk uses raw payloads
 * multiplied by retention and replication. Network, protocol overhead, state,
 * filesystem overhead and failover spare capacity require separate sizing.
 * Compute cost prices allocated Spark cores. Kafka cost prices disk only.
 * Restore time and recovery-point lag are user inputs in this planning model.
 */
export function calculate(input = {}) {
  const values = { ...globalInputs, ...input };
  for (const [key, { label, min, max, step }] of Object.entries(fields)) {
    const value = values[key];
    if (!Number.isFinite(value) || value < min || value > max || (step === 1 && !Number.isInteger(value))) {
      const whole = step === 1, [least, most] = [min, max].map(numbers);
      throw new InputError(t(`${label.en} must be ${whole ? 'a whole number' : 'a finite number'} between ${min} and ${max}.`,
        `„${label.de}“ braucht eine ${whole ? 'ganze Zahl' : 'Zahl'} zwischen ${least.de} und ${most.de}.`,
        `${label.tr}: ${least.tr} ile ${most.tr} arasında bir ${whole ? 'tam sayı' : 'sayı'} gir.`));
    }
  }
  if (values.hotDays > values.archiveDays) {
    throw new InputError(t('Hot lake retention must fit within total lake retention.', 'Die Aufbewahrung im Hot Tier darf nicht länger sein als die gesamte Aufbewahrung im Lake.', 'Sıcak saklama süresi toplam saklama süresini aşamaz.'));
  }

  const dailyEvents = values.dau * values.eventsPerPlayer;
  const averageEventsPerSecond = dailyEvents / secondsPerDay;
  const peakEventsPerSecond = averageEventsPerSecond * values.peakMultiplier;
  const provisionedEventsPerSecond = peakEventsPerSecond * values.headroom;
  const peakIngressMBps = (provisionedEventsPerSecond * values.eventBytes) / bytesPerMB;
  const kafkaIngressPartitions = Math.ceil(peakIngressMBps / values.partitionMBps);
  const kafkaConsumerPartitions = Math.ceil(provisionedEventsPerSecond / values.partitionEventsPerSecond);
  const kafkaPartitions = Math.max(kafkaIngressPartitions, kafkaConsumerPartitions);

  const dailyRawGB = dailyEvents * values.eventBytes / bytesPerGB;
  const dailyCompressedGB = dailyRawGB * values.compressionRatio;
  const hotStorageGB = dailyCompressedGB * values.hotDays;
  const archiveStorageGB = dailyCompressedGB * (values.archiveDays - values.hotDays);
  const kafkaStorageGB = dailyRawGB * (values.kafkaRetentionHours / 24) * values.replicationFactor;

  const sparkRequiredCores = Math.ceil(provisionedEventsPerSecond / values.sparkEventsPerCore);
  const sparkExecutors = Math.ceil(sparkRequiredCores / values.coresPerExecutor);
  const sparkCores = sparkExecutors * values.coresPerExecutor;
  const sparkMemoryGiB = sparkExecutors * values.gibPerExecutor;
  const monthlyStorageUsd = hotStorageGB * values.hotUsdPerGBMonth + archiveStorageGB * values.archiveUsdPerGBMonth;
  const monthlyComputeUsd = sparkCores * values.computeHoursPerMonth * values.computeUsdPerCoreHour;
  const monthlyKafkaUsd = kafkaStorageGB * values.kafkaUsdPerGBMonth;

  const rtoGapMinutes = Math.max(0, values.restoreMinutes - values.targetRtoMinutes);
  const rpoGapMinutes = Math.max(0, values.replicationLagMinutes - values.targetRpoMinutes);

  return {
    dailyEvents,
    averageEventsPerSecond,
    peakEventsPerSecond,
    provisionedEventsPerSecond,
    peakIngressMBps,
    dailyRawGB,
    dailyCompressedGB,
    hotStorageGB,
    archiveStorageGB,
    kafkaPartitions,
    kafkaIngressPartitions,
    kafkaConsumerPartitions,
    kafkaStorageGB,
    sparkRequiredCores,
    sparkCores,
    sparkExecutors,
    sparkMemoryGiB,
    monthlyStorageUsd,
    monthlyComputeUsd,
    monthlyKafkaUsd,
    monthlyTotalUsd: monthlyStorageUsd + monthlyComputeUsd + monthlyKafkaUsd,
    rtoGapMinutes,
    rpoGapMinutes,
    rtoMet: rtoGapMinutes === 0,
    rpoMet: rpoGapMinutes === 0,
  };
}
