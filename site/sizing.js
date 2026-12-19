/**
 * Planning model for an event platform. All inputs are scenario assumptions.
 * MB and GB are decimal. Executor memory is expressed in GiB.
 */
export const fields = {
  dau: { label: 'Daily active players', min: 1, max: 500_000_000, step: 1, unit: 'players' },
  eventsPerPlayer: { label: 'Events per player per day', min: 1, max: 10_000, step: 1, unit: 'events' },
  eventBytes: { label: 'Average serialized event size', min: 1, max: 1_000_000, step: 1, unit: 'bytes' },
  peakMultiplier: { label: 'Peak-to-average traffic ratio', min: 1, max: 100, step: 'any', unit: '×' },
  headroom: { label: 'Provisioning headroom', min: 1, max: 10, step: 'any', unit: '×' },
  hotDays: { label: 'Hot lake retention', min: 0, max: 10_000, step: 1, unit: 'days' },
  archiveDays: { label: 'Total lake retention', min: 0, max: 10_000, step: 1, unit: 'days' },
  compressionRatio: { label: 'Lake stored bytes / raw bytes', min: 0.01, max: 1, step: 'any', unit: '×' },
  kafkaRetentionHours: { label: 'Kafka retention', min: 1, max: 8_760, step: 1, unit: 'hours' },
  replicationFactor: { label: 'Kafka replication factor', min: 1, max: 9, step: 1, unit: 'replicas' },
  partitionMBps: { label: 'Assumed ingress per Kafka partition', min: 0.01, max: 1_000, step: 'any', unit: 'MB/s' },
  partitionEventsPerSecond: { label: 'Assumed consumer rate per partition', min: 1, max: 10_000_000, step: 1, unit: 'events/s' },
  sparkEventsPerCore: { label: 'Assumed Spark processing rate per core', min: 1, max: 10_000_000, step: 1, unit: 'events/s/core' },
  coresPerExecutor: { label: 'Spark cores per executor', min: 1, max: 64, step: 1, unit: 'cores' },
  gibPerExecutor: { label: 'Spark memory per executor', min: 1, max: 1_024, step: 'any', unit: 'GiB' },
  computeHoursPerMonth: { label: 'Spark runtime per month', min: 0, max: 744, step: 'any', unit: 'hours' },
  computeUsdPerCoreHour: { label: 'Illustrative compute rate', min: 0, max: 100, step: 'any', unit: 'USD/core-hour' },
  hotUsdPerGBMonth: { label: 'Illustrative hot storage rate', min: 0, max: 100, step: 'any', unit: 'USD/GB-month' },
  archiveUsdPerGBMonth: { label: 'Illustrative archive storage rate', min: 0, max: 100, step: 'any', unit: 'USD/GB-month' },
  kafkaUsdPerGBMonth: { label: 'Illustrative Kafka disk rate', min: 0, max: 100, step: 'any', unit: 'USD/GB-month' },
  targetRtoMinutes: { label: 'Recovery time objective', min: 0, max: 10_080, step: 'any', unit: 'minutes' },
  restoreMinutes: { label: 'Assumed end-to-end restore time', min: 0, max: 10_080, step: 'any', unit: 'minutes' },
  targetRpoMinutes: { label: 'Recovery point objective', min: 0, max: 10_080, step: 'any', unit: 'minutes' },
  replicationLagMinutes: { label: 'Assumed recovery point lag', min: 0, max: 10_080, step: 'any', unit: 'minutes' },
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
    name: 'Global game telemetry',
    description: 'Daily players generate product, economy and client reliability events across regions.',
    inputs: { ...globalInputs },
  },
  launch: {
    name: 'Regional launch',
    description: 'A new title needs inexpensive daily reporting and a short recovery window for the launch dashboard.',
    inputs: {
      ...globalInputs, dau: 180_000, eventsPerPlayer: 24, peakMultiplier: 8, hotDays: 7,
      archiveDays: 90, computeHoursPerMonth: 120, targetRtoMinutes: 45, restoreMinutes: 75,
      targetRpoMinutes: 15, replicationLagMinutes: 10,
    },
  },
  liveops: {
    name: 'Live event and store sale',
    description: 'A scheduled tournament and limited offer create a synchronized traffic spike and stricter recovery targets.',
    inputs: {
      ...globalInputs, dau: 3_000_000, eventsPerPlayer: 60, peakMultiplier: 20, headroom: 1.5,
      targetRtoMinutes: 10, restoreMinutes: 20, targetRpoMinutes: 1, replicationLagMinutes: 3,
    },
  },
};

const secondsPerDay = 86_400;
const bytesPerMB = 1_000_000;
const bytesPerGB = 1_000_000_000;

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
      const kind = step === 1 ? 'a whole number' : 'a finite number';
      throw new RangeError(`${label} must be ${kind} between ${min} and ${max}.`);
    }
  }
  if (values.hotDays > values.archiveDays) {
    throw new RangeError('Hot lake retention must fit within total lake retention.');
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
