import assert from 'node:assert/strict';
import test from 'node:test';
import { review } from '../site/board-review.js';

const workload = { dau: 10_000_000, events: 40, peak: 5, bytes: 800, days: 30, realtime: true };
const node = type => ({ id: type, type, label: type, x: 0, y: 0 });
const edge = (from, to) => ({ id: from + to, from, to, label: '' });

test('whiteboard calculates the configured workload while starting from an empty graph', () => {
  const result = review({ ...workload, nodes: [], edges: [] });
  assert.deepEqual(result.metrics.map(([, value]) => value),
    ['400,000,000', '23,148.15 events/s', '13 partitions', '28 cores', '3,360 GB']);
  assert.match(result.notes[0], /Add a source/);
});

test('sequential data path satisfies streaming and serving checks', () => {
  const nodes = ['source', 'kafka', 'spark', 'lake', 'bi'].map(node);
  const edges = [edge('source', 'kafka'), edge('kafka', 'spark'), edge('spark', 'lake'), edge('lake', 'bi')];
  const { notes } = review({ ...workload, nodes, edges });
  assert.equal(notes.length, 2);
  assert.match(notes[0], /skew/);
  assert.match(notes[1], /checkpoint/);
});

test('Databricks on the Kafka serving path satisfies the streaming check', () => {
  const nodes = ['source', 'kafka', 'databricks', 'lake', 'bi'].map(node);
  const edges = [edge('source', 'kafka'), edge('kafka', 'databricks'), edge('databricks', 'lake'), edge('lake', 'bi')];
  const {notes} = review({ ...workload, nodes, edges });
  assert.ok(notes.every(note => !note.includes('streaming requirement')));
  assert.ok(notes.some(note => /Databricks.*checkpoint.*Delta table retention/.test(note)));
});

test('parallel branches and control nodes cannot imply a continuous Kafka to Spark path', () => {
  const nodes = ['source', 'kafka', 'spark', 'lake', 'bi', 'airflow'].map(node);
  const edges = [edge('source', 'kafka'), edge('source', 'spark'), edge('spark', 'lake'),
    edge('lake', 'bi'), edge('kafka', 'airflow'), edge('airflow', 'spark'), edge('bi', 'source')];
  const { notes } = review({ ...workload, nodes, edges });
  // There is still no path out of Kafka when the orchestrator is excluded.
  assert.ok(notes.some(note => note.includes('streaming requirement')));
  assert.ok(notes.every(note => !note.includes('outside the directed path')));
});

test('invalid sizing input preserves useful graph feedback', () => {
  const result = review({ ...workload, dau: 0, nodes: [node('source')], edges: [] });
  assert.deepEqual(result.metrics, []);
  assert.match(result.notes[0], /Daily active players/);
  assert.ok(result.notes.some(note => note.includes('durable storage')));
});
