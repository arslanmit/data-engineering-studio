import assert from 'node:assert/strict';
import test from 'node:test';
import {capacity, createFlow} from '../site/flow-model.js';

const node = (id, type) => ({id, type});
const edge = (id, from, to) => ({id, from, to});
const workload = {dau: 86400, events: 100, peak: 1};
const chain = {
  ...workload,
  nodes: [node('n1', 'source'), node('n2', 'kafka'), node('n3', 'spark'), node('n4', 'lake')],
  edges: [edge('e1', 'n1', 'n2'), edge('e2', 'n2', 'n3'), edge('e3', 'n3', 'n4')],
};

test('uses the drawn direction and declared rates even when node order is reversed', () => {
  const {initial, tick} = createFlow({...chain, nodes: [...chain.nodes].reverse()});
  assert.equal(initial.time, 0);
  assert.equal(initial.nodes.n2.capacity, capacity('kafka'));
  assert.equal(initial.nodes.n2.status, 'idle');
  assert.deepEqual(initial.edges, {e1: 0, e2: 0, e3: 0});
  const result = tick();
  assert.equal(result.time, 1);
  assert.deepEqual(result.edges, {e1: 100, e2: 100, e3: 100});
  assert.equal(result.nodes.n4.processed, 100);
  assert.equal(result.nodes.n4.status, 'flow');
});

test('builds a queue at the configured bottleneck and drains it with spare capacity', () => {
  const {tick} = createFlow(chain);
  const first = tick({load: 2, capacities: {n3: 125}});
  assert.equal(first.nodes.n3.queue, 75);
  assert.equal(first.nodes.n3.status, 'bottleneck');
  assert.equal(first.edges.e3, 125);
  const second = tick({load: 1, capacities: {n3: 125}});
  assert.equal(second.nodes.n3.queue, 50);
  assert.equal(second.nodes.n3.status, 'recovering');
  const third = tick({load: 0, capacities: {n3: 125}});
  assert.equal(third.nodes.n3.queue, 0);
  assert.equal(third.nodes.n3.status, 'recovering');
  assert.equal(third.edges.e3, 50);
  assert.equal(tick({load: 0}).nodes.n3.status, 'idle');
});

test('simulates an outage and preserves all waiting records for recovery', () => {
  const {tick} = createFlow(chain);
  for (const expectedQueue of [100, 200]) {
    const result = tick({failed: 'n2'});
    assert.equal(result.nodes.n2.status, 'failed');
    assert.equal(result.nodes.n2.queue, expectedQueue);
    assert.equal(result.edges.e1, 100);
    assert.equal(result.edges.e2, 0);
    assert.equal(result.edges.e3, 0);
  }
  const recovered = tick({capacities: {n2: 300}});
  assert.equal(recovered.nodes.n2.status, 'recovering');
  assert.equal(recovered.nodes.n2.queue, 0);
  assert.equal(recovered.nodes.n4.processed, 300);
});

test('Databricks uses the modeled Spark rate and resumes queued processing after recovery', () => {
  const {initial, tick} = createFlow({
    ...workload,
    events: 40000,
    nodes: [node('n1', 'source'), node('n2', 'databricks'), node('n3', 'lake')],
    edges: [edge('e1', 'n1', 'n2'), edge('e2', 'n2', 'n3')],
  });
  assert.equal(initial.nodes.n2.capacity, capacity('spark'));

  const overload = tick();
  assert.equal(overload.nodes.n2.status, 'bottleneck');
  assert.equal(overload.nodes.n2.queue, 14000);
  assert.equal(overload.edges.e2, 26000);

  const failed = tick({failed: 'n2'});
  assert.equal(failed.nodes.n2.status, 'failed');
  assert.equal(failed.nodes.n2.queue, 54000);
  assert.equal(failed.edges.e2, 0);

  const recovered = tick({load: 0, capacities: {n2: 54000, n3: 54000}});
  assert.equal(recovered.nodes.n2.status, 'recovering');
  assert.equal(recovered.nodes.n2.queue, 0);
  assert.equal(recovered.nodes.n3.processed, 54000);
});

test('copies fan-out traffic, sums at a merge and leaves control links idle', () => {
  const {tick} = createFlow({
    ...workload,
    nodes: [
      node('n1', 'source'), node('n2', 'lake'), node('n3', 'snowflake'), node('n4', 'bi'),
      node('n5', 'airflow'), node('n6', 'terraform'),
    ],
    edges: [
      edge('e1', 'n1', 'n2'), edge('e2', 'n1', 'n3'), edge('e3', 'n2', 'n4'),
      edge('e4', 'n3', 'n4'), edge('e5', 'n5', 'n3'), edge('e6', 'n6', 'n5'),
      edge('e7', 'n2', 'n5'), edge('e8', 'n5', 'n2'),
    ],
  });
  const result = tick();
  assert.deepEqual(result.edges, {e1: 100, e2: 100, e3: 100, e4: 100, e5: 0, e6: 0, e7: 0, e8: 0});
  assert.equal(result.nodes.n4.incoming, 200);
  assert.equal(result.nodes.n4.processed, 200);
  assert.equal(result.nodes.n5.status, 'idle');
  assert.equal(result.nodes.n6.status, 'idle');
});

test('shares one total workload across sources and carries fractional arrivals forward', () => {
  const {tick} = createFlow({
    ...workload,
    dau: 43200,
    events: 1,
    nodes: [node('n1', 'source'), node('n2', 'source'), node('n3', 'lake')],
    edges: [edge('e1', 'n1', 'n3'), edge('e2', 'n2', 'n3')],
  });
  assert.deepEqual(tick().edges, {e1: 0, e2: 0});
  assert.deepEqual(tick().edges, {e1: 1, e2: 0});
  assert.deepEqual(tick().edges, {e1: 0, e2: 0});
  assert.deepEqual(tick().edges, {e1: 0, e2: 1});
});

test('rejects invalid graph structures and a source with only control connections', () => {
  assert.throws(() => createFlow({...chain, edges: []}), /downstream/);
  assert.throws(() => createFlow({...chain, edges: [...chain.edges, edge('e4', 'n3', 'n2')]}), /cycle/);
  assert.throws(() => createFlow({...chain, edges: [edge('e1', 'n1', 'missing')]}), /valid components/);
  assert.throws(() => createFlow({...chain, nodes: [...chain.nodes, node('n4', 'bi')]}), /unique ID/);
  assert.throws(() => createFlow({...chain, edges: [...chain.edges, edge('e4', 'n1', 'n2')]}), /ordered pair/);
  assert.throws(() => createFlow({
    ...workload,
    nodes: [node('n1', 'source'), node('n2', 'terraform'), node('n3', 'snowflake')],
    edges: [edge('e1', 'n1', 'n2'), edge('e2', 'n2', 'n3')],
  }), /downstream/);
});

test('invalid inputs leave the current tick usable and snapshots are independent', () => {
  const flow = createFlow(chain);
  assert.throws(() => createFlow({...chain, dau: NaN}), /positive workload/);
  assert.throws(() => flow.tick({load: -1}), /load multiplier/);
  assert.throws(() => flow.tick({failed: 'unknown'}), /data component/);
  assert.throws(() => flow.tick({capacities: {n3: 2.5}}), /whole number/);

  const first = flow.tick({capacities: {n3: 0}});
  assert.equal(first.time, 1);
  assert.equal(first.nodes.n3.queue, 100);
  first.nodes.n3.queue = -999;
  const next = flow.tick({load: 0});
  assert.equal(next.nodes.n3.processed, 100);
  assert.equal(next.nodes.n3.queue, 0);
  assert.equal(next.time, 2);
});
