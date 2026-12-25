// Each tick is one simulated second. Edges have no modeled transit time.
// Every data branch receives a copy of the upstream output.
const modeledSparkRate = 26000;
const capacitiesByType = new Map([
  ['source', 60000],
  ['kafka', 32000],
  ['spark', modeledSparkRate],
  ['databricks', modeledSparkRate],
  ['lake', 48000],
  ['airflow', 0],
  ['snowflake', 36000],
  ['duckdb', 30000],
  ['dbt', 32000],
  ['bi', 40000],
  ['terraform', 0],
  ['redis', 50000],
]);

const controlTypes = new Set(['airflow', 'terraform']);

export function capacity(type) {
  return capacitiesByType.get(type) ?? 30000;
}

function validateGraph(nodes, edges) {
  if (!Array.isArray(nodes) || !Array.isArray(edges)) {
    throw new Error('Provide a diagram with components and connections.');
  }

  const byId = new Map();
  for (const {id, type} of nodes) {
    if (typeof id !== 'string' || !id || byId.has(id) || typeof type !== 'string' || !type) {
      throw new Error('Each component needs a unique ID and a type.');
    }
    byId.set(id, {id, type});
  }

  const dataNodes = [...byId.values()].filter(node => !controlTypes.has(node.type));
  const outgoing = new Map(dataNodes.map(({id}) => [id, []]));
  const indegree = new Map(dataNodes.map(({id}) => [id, 0]));
  const connections = new Map();
  for (const {id, from, to} of edges) {
    if (typeof id !== 'string' || !id || connections.has(id) || !byId.has(from) || !byId.has(to)) {
      throw new Error('Each connection needs a unique ID and two valid components.');
    }
    connections.set(id, {id, from, to});
    if (outgoing.has(from) && outgoing.has(to)) {
      if (outgoing.get(from).some(edge => edge.to === to)) {
        throw new Error('Each ordered pair of components can have one data connection.');
      }
      outgoing.get(from).push(connections.get(id));
      indegree.set(to, indegree.get(to) + 1);
    }
  }

  const sources = dataNodes.filter(node => node.type === 'source');
  if (!sources.length) throw new Error('Add an Event source to run the flow.');

  // Kahn's algorithm also rejects cycles in branches outside the source path.
  const order = dataNodes.filter(({id}) => indegree.get(id) === 0);
  for (let index = 0; index < order.length; index++) {
    for (const {to} of outgoing.get(order[index].id)) {
      const remaining = indegree.get(to) - 1;
      indegree.set(to, remaining);
      if (remaining === 0) order.push(byId.get(to));
    }
  }
  if (order.length !== dataNodes.length) {
    throw new Error('The data path contains a cycle. Remove a connection to make the flow acyclic.');
  }
  if (!sources.some(({id}) => outgoing.get(id).length)) {
    throw new Error('Connect an Event source to at least one downstream data component.');
  }

  return {byId, connections, order, outgoing, sources};
}

/** The next 1, 2 or 5 with zeros behind it. A chart that names this top shows equal bars only for equal queues. */
export function scaleTop(value) {
  const power = 10 ** Math.floor(Math.log10(Math.max(1, value)));
  return [1, 2, 5, 10].map(step => step * power).find(top => top >= value);
}

export function createFlow({nodes, edges, dau, events, peak}) {
  if (![dau, events, peak].every(value => Number.isFinite(value) && value > 0)) {
    throw new Error('Enter positive workload values for daily users, events and peak multiplier.');
  }

  const generatedPerSecond = dau * events * peak / 86400;
  if (!Number.isFinite(generatedPerSecond)) {
    throw new Error('The workload is too large for the simulator.');
  }

  const {byId, connections, order, outgoing, sources} = validateGraph(nodes, edges);

  let time = 0;
  let remainder = 0;
  let nextSource = 0;
  let queues = new Map(order.map(({id}) => [id, 0]));

  function emptySnapshot(at) {
    return {
      time: at,
      nodes: Object.fromEntries([...byId].map(([id, {type}]) => [id, {
        incoming: 0,
        processed: 0,
        queue: 0,
        capacity: capacity(type),
        status: 'idle',
      }])),
      edges: Object.fromEntries([...connections.keys()].map(id => [id, 0])),
    };
  }

  function tick({failed = null, load = 1, capacities = {}} = {}) {
    if (!Number.isFinite(load) || load < 0) {
      throw new Error('The load multiplier must be zero or greater.');
    }
    if (failed !== null && !outgoing.has(failed)) {
      throw new Error('Select a data component to simulate a failure.');
    }

    const demand = generatedPerSecond * load + remainder;
    const arrivals = Math.floor(demand);
    if (!Number.isSafeInteger(arrivals)) {
      throw new Error('The requested workload exceeds the simulator’s event counter.');
    }

    // Advance the clock and queues only after the full tick succeeds.
    const result = emptySnapshot(time + 1);
    const updatedQueues = new Map();
    const perSource = Math.floor(arrivals / sources.length);
    const excess = arrivals % sources.length;
    for (let offset = 0; offset < sources.length; offset++) {
      const source = sources[(nextSource + offset) % sources.length];
      result.nodes[source.id].incoming = perSource + (offset < excess ? 1 : 0);
    }

    for (const {id} of order) {
      const current = result.nodes[id];
      if (Object.hasOwn(capacities, id)) current.capacity = capacities[id];
      if (!Number.isSafeInteger(current.capacity) || current.capacity < 0) {
        throw new Error('Component capacity must be a nonnegative whole number of events per second.');
      }

      const before = queues.get(id);
      const ready = before + current.incoming;
      if (!Number.isSafeInteger(ready)) {
        throw new Error('A queue exceeds the simulator’s event counter.');
      }
      current.processed = failed === id ? 0 : Math.min(ready, current.capacity);
      current.queue = ready - current.processed;
      if (failed === id) {
        current.status = 'failed';
      } else if (current.queue < before) {
        current.status = 'recovering';
      } else if (current.queue > 0) {
        current.status = 'bottleneck';
      } else if (current.processed > 0) {
        current.status = 'flow';
      }
      updatedQueues.set(id, current.queue);

      for (const edge of outgoing.get(id)) {
        result.nodes[edge.to].incoming += current.processed;
        result.edges[edge.id] = current.processed;
      }
    }

    time = result.time;
    remainder = demand - arrivals;
    nextSource = (nextSource + excess) % sources.length;
    queues = updatedQueues;
    return result;
  }

  return {initial: emptySnapshot(time), tick};
}
