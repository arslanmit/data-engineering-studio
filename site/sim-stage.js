import {t, write} from './lab-words.js';

function element(tag, className, words) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  return words === undefined ? node : write(node, words);
}

/** The state of a lane, for a comparison. Two objects with the same words are the same state. */
const stateOf = lane => lane?.[1].en ?? lane?.[1];

function laneCard(frame, index, [label, value]) {
  const card = element('li', 'sim-stage-lane');
  card.dataset.lane = index;
  const active = frame.active.includes(index);
  card.dataset.active = String(active);
  card.append(element('span', 'sim-stage-label', label), element('strong', 'sim-stage-value', value));
  if (active) {
    card.append(element('span', 'sim-stage-indicator', frame.stop ? t('Paused here', 'Hier angehalten', 'Burada durdu') : t('Active', 'Aktiv', 'Etkin')));
    card.dataset.state = frame.stop ? 'stop' : 'active';
  }
  return card;
}

function flow(topic, frame) {
  const list = element('ol', 'sim-stage-flow');
  list.setAttribute('role', 'list');
  write(list, t('Execution flow', 'Schritte des Ablaufs', 'Akışın adımları'), 'aria-label');

  if (topic === 'kafka' || (topic === 'ci' && frame.jobs?.length)) {
    const kafka = topic === 'kafka';
    const group = element('li', 'sim-stage-group');
    const branch = element('ul', 'sim-stage-parallel');
    branch.setAttribute('role', 'list');
    group.append(element('span', 'sim-stage-group-label', kafka ? t('Topic partitions', 'Topic-Partitionen', 'Topic’in bölümleri') : t('Parallel checks', 'Parallele Prüfungen', 'Paralel kontroller')), branch);
    const lanes = kafka ? frame.lanes.slice(1, 4) : frame.jobs;
    lanes.forEach((lane, index) => {
      // The source timeline treats Airflow, Terraform, Delta, dbt and the release gate as a common stage.
      const card = laneCard(frame, Math.min(index + 1, 3), lane);
      if (!kafka && stateOf(lane) === 'Failed') card.dataset.state = 'stop';
      branch.append(card);
    });
    list.style.setProperty('--sim-lanes', 3);
    list.classList.add('sim-stage-flow-branch');
    list.append(laneCard(frame, 0, frame.lanes[0]), group, laneCard(frame, 4, frame.lanes[4]));
  } else {
    list.style.setProperty('--sim-lanes', frame.lanes.length);
    frame.lanes.forEach((lane, index) => list.append(laneCard(frame, index, lane)));
  }

  return list;
}

const nameOf = owner => owner ? t('Consumer ' + owner, 'Consumer ' + owner, 'Tüketici ' + owner) : t('Unassigned', 'Ohne Consumer', 'Sahipsiz');

function partitionMap(ownership, previous) {
  const region = element('section', 'sim-stage-branches');
  region.append(element('h3', '', t('Partition ownership', 'Wer liest welche Partition?', 'Bölümleri kim okuyor?')));
  const groups = element('ul', 'sim-stage-owners');
  groups.setAttribute('role', 'list');
  const owners = [...new Set(ownership)];

  for (const owner of owners) {
    const group = element('li', 'sim-stage-branch');
    group.append(element('strong', '', nameOf(owner)));
    const partitions = element('div', 'sim-stage-partitions');
    ownership.forEach((assigned, index) => {
      if (assigned !== owner) return;
      const chip = element('span', 'sim-stage-partition', 'P' + index);
      chip.dataset.partition = index;
      if (previous && previous[index] !== owner) {
        chip.dataset.moved = 'true';
        const before = nameOf(previous[index]);
        write(chip, t(`Partition ${index} reassigned from ${before.en}`, `Partition ${index}, neu zugeteilt, vorher: ${before.de}`, `Bölüm ${index}, önceki durumu: ${before.tr}`), 'aria-label');
      } else {
        write(chip, t('Partition ' + index, 'Partition ' + index, 'Bölüm ' + index), 'aria-label');
      }
      partitions.append(chip);
    });
    group.append(partitions);
    groups.append(group);
  }

  region.append(groups);
  return region;
}

function originOf(node, boundary) {
  const box = node.getBoundingClientRect();
  return [box.left + box.width / 2 - boundary.left, box.top + box.height / 2 - boundary.top];
}

function animateMovement(root, start, end, duration) {
  const particle = element('i', 'sim-stage-particle');
  particle.setAttribute('aria-hidden', 'true');
  const at = ([x, y]) => 'translate(' + x + 'px,' + y + 'px) translate(-50%,-50%)';
  root.append(particle);
  const motion = particle.animate([
    {transform: at(start), opacity: 0},
    {opacity: 1, offset: .14},
    {opacity: 1, offset: .88},
    {transform: at(end), opacity: 0}
  ], {duration, easing: 'cubic-bezier(.3,0,.3,1)'});
  motion.finished.then(() => particle.remove(), () => particle.remove());
}

export function renderStage(root, topic, frame, previous, duration) {
  const canAnimate = previous && duration > 0 &&
    !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const transitionTime = Math.min(duration, 900);
  const oldBounds = root.getBoundingClientRect();
  const oldPartitions = new Map();
  if (canAnimate && topic === 'kafka') {
    root.querySelectorAll('[data-partition]').forEach(node => {
      oldPartitions.set(node.dataset.partition, originOf(node, oldBounds));
    });
  }

  const list = flow(topic, frame);
  root.replaceChildren(list);
  if (topic === 'kafka' && frame.ownership?.length) {
    root.append(partitionMap(frame.ownership, previous?.ownership));
  }
  if (!canAnimate) return;

  const bounds = root.getBoundingClientRect();
  for (const card of list.querySelectorAll('[data-active="true"]')) {
    const destination = Number(card.dataset.lane);
    const value = card.querySelector('.sim-stage-value');
    if (stateOf(previous.lanes[destination]) !== stateOf(frame.lanes[destination])) {
      value.animate([{opacity: .38}, {opacity: 1}], {duration: transitionTime});
    }
    const branch = topic === 'kafka' || topic === 'ci';
    const column = index => branch ? (index === 0 ? 0 : index === 4 ? 2 : 1) : index;
    const routeKafkaEvent = topic === 'kafka' && destination > 0 && destination < 4 &&
      frame.active.includes(0) && stateOf(previous.lanes[destination]) !== stateOf(frame.lanes[destination]);
    if (previous.active.includes(destination) && !routeKafkaEvent) continue;
    const sources = previous.active.filter(index => Math.abs(column(index) - column(destination)) === 1);
    const source = routeKafkaEvent ? 0 : sources[0];
    const from = list.querySelector('[data-lane="' + source + '"]');
    if (source !== destination && from) {
      animateMovement(root, originOf(from, bounds), originOf(card, bounds), transitionTime);
    }
  }

  root.querySelectorAll('[data-partition][data-moved]').forEach(node => {
    const origin = oldPartitions.get(node.dataset.partition);
    if (origin) animateMovement(root, origin, originOf(node, bounds), transitionTime);
  });
}
