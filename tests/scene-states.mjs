// The states that a learner can reach in a picture. The rule tests draw them, the browser test measures their words.
const call = (part, ...input) => typeof part === 'function' ? part(...input) : part;

export const valuesOf = control => control.kind === 'pick' ? control.options.map(([value]) => value)
  : Array.from({length: Math.floor((control.max - control.min) / (control.step ?? 1)) + 1}, (_, index) => control.min + index * (control.step ?? 1));

/** What stands there after the guess, when a picture that plays has come to its end. */
export function openedState(scene, data) {
  const now = {...scene.start, ...call(scene.after, scene.start, {data})};
  return scene.play ? {...now, [scene.play.key]: call(scene.play.to, now, {data})} : now;
}

/** States that only the lab or the list below a picture can reach. The picture draws them too. */
const minutes = (targetRpoMinutes, replicationLagMinutes, targetRtoMinutes, restoreMinutes) => ({targetRpoMinutes, replicationLagMinutes, targetRtoMinutes, restoreMinutes});
const BELOW = {
  traffic: [1, 2, 3, 4].flatMap(count => ['balanced', 'skewed'].map(route => ({case: `${count} workers · ${route}`}))),
  tape: ['committed', 'beginning', 'optimistic'].map(name => ({case: name, step: 0})),
  drawers: ['available', 'unavailable', 'mismatch'].flatMap(archive => ['audit', 'restore'].map(action => ({case: `${archive} · ${action}`}))),
  lamps: ['quarantine · committed', 'discard · committed', 'quarantine · optimistic'].map(name => ({case: '2 workers · balanced · ' + name})),
  towers: ['identity', 'cutoff', 'matched'].map(scenario => ({scenario})),
  tags: ['tag', 'digest'].flatMap(image => ['v1', 'v2'].map(schema => ({image, schema}))),
  jobs: [[], ['scala', 'gate'], ['test', 'airflow', 'scala', 'terraform', 'delta', 'warehouse', 'gate', 'cluster']].map(failed => ({failed})),
  circuit: [[], ['ai'], ['invalid'], ['kpi'], ['cost', 'ai'], ['invalid', 'duplicate', 'lag', 'missing', 'cost', 'ci', 'kpi', 'ai']].map(off => ({off})),
  contract: ['', '{"a": 1}', '123456789012345', '<b>', 'true'].map(token => ({token})),
  roas: [{spend: 0}],
  outage: [minutes(1, .5, 10, 9.5), minutes(0, .004, 0, .004), minutes(1440, 1440, 30, 60), minutes(1, 1, 10, 1), minutes(0, 0, 0, 0), minutes(5, 7.25, 240, 90), minutes(10080, 10080, 10080, 10080), minutes(0, 10080, 0, 10080)]
    .map(own => ({own: {plan: 'liveops', inputs: {dau: 3000000, eventsPerPlayer: 60, peakMultiplier: 20, ...own}}})),
};

/** The forms of the local Studio reach more: every choice of the last mission, and choices that still wait for their run. */
const incidents = [1, 2, 3, 4].flatMap(count => ['skewed', 'balanced'].flatMap(route => ['quarantine', 'discard'].flatMap(policy =>
  ['committed', 'beginning', 'optimistic'].map(restore => ({case: `${count} workers · ${route} · ${policy} · ${restore}`})))));
const LOCAL = {
  traffic: BELOW.traffic.map(choice => ({...choice, second: 0, waits: true})),
  tape: BELOW.tape.map(choice => ({...choice, waits: true})),
  lamps: incidents.flatMap(choice => [choice, {...choice, waits: true}]),
  receipts: [[], [0], [1], [2], [0, 1], [0, 2], [1, 2], [0, 1, 2]].flatMap(own => [0, 3].map(step => ({rule: 'own', own, step}))),
};

/** The start, the end of the guess, each value of each control, also after another choice, and what the lab can do. */
export function statesOf(scene, data, local = false) {
  const opened = openedState(scene, data), found = [scene.start, opened];
  const walk = (now, depth) => {
    for (const control of call(scene.controls, now, {data}) ?? []) for (const value of valuesOf(control)) {
      const next = {...now, [control.key]: value};
      found.push(next);
      if (depth && control.kind === 'pick') walk(next, depth - 1);
    }
  };
  walk(opened, 1);
  for (const patch of [...BELOW[scene.id] ?? [], ...local ? LOCAL[scene.id] ?? [] : []]) {
    found.push({...opened, ...patch});
    walk({...opened, ...patch}, 0);
  }
  return [...new Map(found.map(entry => [JSON.stringify(entry), entry])).values()];
}
