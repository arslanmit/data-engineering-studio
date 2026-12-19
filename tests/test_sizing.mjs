import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

// The studio serves this file as a browser module. Import it without changing
// the repository's Node module defaults.
const source = await readFile(new URL('../site/sizing.js', import.meta.url));
const { calculate, fields, presets } = await import(
  'data:text/javascript;base64,' + source.toString('base64')
);

function close(actual, expected) {
  assert.ok(Math.abs(actual - expected) < 1e-8, `Expected ${expected} but got ${actual}`);
}

test('global workload matches an independently calculated 10M-player example', () => {
  const result = calculate(presets.global.inputs);
  assert.equal(presets.global.inputs.dau, 10_000_000);
  assert.equal(result.dailyEvents, 400_000_000);
  close(result.averageEventsPerSecond, 4_629.62962962963);
  close(result.peakEventsPerSecond, 23_148.14814814815);
  close(result.provisionedEventsPerSecond, 30_092.59259259259);
  close(result.peakIngressMBps, 24.074074074074073);
  assert.equal(result.dailyRawGB, 320);
  close(result.dailyCompressedGB, 112);
  close(result.hotStorageGB, 1_568);
  close(result.archiveStorageGB, 39_312);
  assert.equal(result.kafkaStorageGB, 1_920);
  assert.equal(result.kafkaIngressPartitions, 7);
  assert.equal(result.kafkaConsumerPartitions, 13);
  assert.equal(result.kafkaPartitions, 13);
  assert.equal(result.sparkRequiredCores, 26);
  assert.equal(result.sparkExecutors, 7);
  assert.equal(result.sparkCores, 28);
  assert.equal(result.sparkMemoryGiB, 112);
  close(result.monthlyStorageUsd, 196.448);
  close(result.monthlyKafkaUsd, 172.8);
  close(result.monthlyComputeUsd, 1_022);
  close(result.monthlyTotalUsd, 1_391.248);
});

test('the larger Kafka requirement wins when ingest carries larger events', () => {
  const result = calculate({
    dau: 86_400,
    eventsPerPlayer: 1,
    eventBytes: 600_000,
    peakMultiplier: 1,
    headroom: 1,
    partitionMBps: 0.25,
    partitionEventsPerSecond: 1,
  });
  assert.equal(result.peakIngressMBps, 0.6);
  assert.equal(result.kafkaIngressPartitions, 3);
  assert.equal(result.kafkaConsumerPartitions, 1);
  assert.equal(result.kafkaPartitions, 3);
});

test('hot lake retention also counts toward total retention', () => {
  const sameTier = calculate({ hotDays: 3, archiveDays: 3 });
  assert.equal(sameTier.archiveStorageGB, 0);
  close(sameTier.hotStorageGB, 336);
  const compressed = calculate({ hotDays: 1, archiveDays: 2, compressionRatio: 0.25 });
  assert.equal(compressed.hotStorageGB, 80);
  assert.equal(compressed.archiveStorageGB, 80);
  assert.equal(compressed.kafkaStorageGB, 1_920);
});

test('compute cost prices allocated cores, and zero illustrative rates are accepted', () => {
  const changed = calculate({
    sparkEventsPerCore: 10_000,
    coresPerExecutor: 6,
    gibPerExecutor: 20.5,
    computeHoursPerMonth: 10,
    computeUsdPerCoreHour: 0.5,
    hotUsdPerGBMonth: 0,
    archiveUsdPerGBMonth: 0,
    kafkaUsdPerGBMonth: 0,
  });
  assert.equal(changed.sparkRequiredCores, 4);
  assert.equal(changed.sparkCores, 6);
  assert.equal(changed.sparkExecutors, 1);
  assert.equal(changed.sparkMemoryGiB, 20.5);
  assert.equal(changed.monthlyTotalUsd, 30);
});

test('the objective gap is zero at the limit and positive when assumptions miss', () => {
  const atTarget = calculate({
    targetRtoMinutes: 20, restoreMinutes: 20, targetRpoMinutes: 0, replicationLagMinutes: 0,
  });
  assert.equal(atTarget.rtoMet, true);
  assert.equal(atTarget.rpoMet, true);
  assert.equal(atTarget.rtoGapMinutes, 0);
  assert.equal(atTarget.rpoGapMinutes, 0);

  const missed = calculate(presets.liveops.inputs);
  assert.equal(missed.rtoMet, false);
  assert.equal(missed.rpoMet, false);
  assert.equal(missed.rtoGapMinutes, 10);
  assert.equal(missed.rpoGapMinutes, 2);
});

test('every preset provides the same supported input fields without side effects', () => {
  assert.equal(Object.keys(presets).length, 3);
  for (const preset of Object.values(presets)) {
    assert.deepEqual(Object.keys(preset.inputs).sort(), Object.keys(fields).sort());
    const before = { ...preset.inputs };
    const result = calculate(preset.inputs);
    assert.deepEqual(preset.inputs, before);
    assert.ok(result.dailyEvents > 0);
    assert.ok(result.monthlyTotalUsd >= 0);
  }
});

test('invalid, missing, negative and non-finite assumptions fail before division', () => {
  for (const input of [
    { dau: NaN },
    { dau: '10000000' },
    { dau: 10.5 },
    { dau: undefined },
    { headroom: 0.9 },
    { partitionMBps: 0 },
    { sparkEventsPerCore: 0 },
    { compressionRatio: Infinity },
    { hotUsdPerGBMonth: -0.1 },
    { hotDays: 11, archiveDays: 10 },
  ]) {
    assert.throws(() => calculate(input), RangeError);
  }
});
