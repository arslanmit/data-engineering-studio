// The states that a learner can reach in a picture. The rule tests draw them, the browser test measures their words.
const call = (part, ...input) => typeof part === 'function' ? part(...input) : part;

export const valuesOf = control => control.kind === 'pick' ? control.options.map(([value]) => value)
  : Array.from({length: Math.floor((control.max - control.min) / (control.step ?? 1)) + 1}, (_, index) => control.min + index * (control.step ?? 1));

/** What stands there after the guess, when a picture that plays has come to its end. */
export function openedState(scene, data) {
  const now = {...scene.start, ...call(scene.after, scene.start, {data})};
  return scene.play ? {...now, [scene.play.key]: call(scene.play.to, now, {data})} : now;
}

/** States that only somebody who types into the lab can reach. The picture draws them too. */
const minutes = (targetRpoMinutes, replicationLagMinutes, targetRtoMinutes, restoreMinutes) => ({targetRpoMinutes, replicationLagMinutes, targetRtoMinutes, restoreMinutes});
const TYPED = {
  contract: ['', '{"a": 1}', '123456789012345', '<b>', 'true'].map(token => ({token})),
  roas: [{spend: 0}],
  outage: [minutes(1, .5, 10, 9.5), minutes(1, 1, 10, 1), minutes(0, 0, 0, 0), minutes(5, 7.25, 240, 90), minutes(10080, 10080, 10080, 10080), minutes(0, 10080, 0, 10080)]
    .map(own => ({own: {plan: 'liveops', inputs: {dau: 3000000, eventsPerPlayer: 60, peakMultiplier: 20, ...own}}})),
};

/** The start, the end of the guess, each value of each control, also after another choice, and what can be typed. */
export function statesOf(scene, data) {
  const opened = openedState(scene, data), found = [scene.start, opened];
  const walk = (now, depth) => {
    for (const control of call(scene.controls, now, {data}) ?? []) for (const value of valuesOf(control)) {
      const next = {...now, [control.key]: value};
      found.push(next);
      if (depth && control.kind === 'pick') walk(next, depth - 1);
    }
  };
  walk(opened, 1);
  for (const patch of TYPED[scene.id] ?? []) found.push({...opened, ...patch});
  return [...new Map(found.map(entry => [JSON.stringify(entry), entry])).values()];
}
