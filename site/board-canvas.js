const SVG = 'http://www.w3.org/2000/svg';
const CARD = { width: 148, height: 64 };
const BOARD = { width: 960, height: 560 };
const STEP = 4;
const FLOW_STATUS = {
  idle: 'Idle',
  flow: 'Flowing',
  bottleneck: 'Bottleneck',
  failed: 'Failed',
  recovering: 'Recovering',
};
const eventCount = new Intl.NumberFormat('en-US', {maximumFractionDigits: 1});
const compactCount = new Intl.NumberFormat('en-US', {notation: 'compact', maximumFractionDigits: 1});

function point(x, y) {
  const snap = (value, maximum) => Math.max(0, Math.min(maximum, Math.round(value / STEP) * STEP));
  return {
    x: snap(x, BOARD.width - CARD.width),
    y: snap(y, BOARD.height - CARD.height),
  };
}

function svg(tag, attributes = {}) {
  const element = document.createElementNS(SVG, tag);
  Object.entries(attributes).forEach(([name, value]) => element.setAttribute(name, value));
  return element;
}

function route(from, to, opposite) {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const horizontal = Math.abs(dx) >= CARD.width || Math.abs(dy) < CARD.height;
  const direction = Math.sign(horizontal ? dx : dy) || 1;
  const spread = opposite ? direction * 11 : 0;
  const start = {
    x: from.x + (horizontal ? (direction > 0 ? CARD.width : 0) : CARD.width / 2 + spread),
    y: from.y + (horizontal ? CARD.height / 2 + spread : (direction > 0 ? CARD.height : 0)),
  };
  const end = {
    x: to.x + (horizontal ? (direction > 0 ? 0 : CARD.width) : CARD.width / 2 + spread),
    y: to.y + (horizontal ? CARD.height / 2 + spread : (direction > 0 ? 0 : CARD.height)),
  };
  const reach = Math.max(18, Math.abs(horizontal ? end.x - start.x : end.y - start.y) * .45);
  const handle = horizontal ? {x: reach * direction, y: 0} : {x: 0, y: reach * direction};
  return {
    path: `M ${start.x} ${start.y} C ${start.x + handle.x} ${start.y + handle.y}, ${end.x - handle.x} ${end.y - handle.y}, ${end.x} ${end.y}`,
    x: Math.max(60, Math.min(900, (start.x + end.x) / 2 + (!horizontal ? direction * 52 : 0))),
    y: Math.max(15, Math.min(545, (start.y + end.y) / 2 - (horizontal ? direction * 20 : 0))),
  };
}

export function createCanvas(root, hooks) {
  const stage = document.createElement('div');
  stage.className = 'board-stage';
  const arrows = svg('svg', {class: 'board-arrows', 'aria-hidden': 'true', width: BOARD.width, height: BOARD.height});
  const definition = svg('defs');
  const marker = svg('marker', {id: 'board-arrow-tip', viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 13, markerHeight: 13, markerUnits: 'userSpaceOnUse', orient: 'auto'});
  marker.append(svg('path', {d: 'M 0 0 L 10 5 L 0 10 Z', fill: 'context-stroke'}));
  definition.append(marker);
  const particles = svg('g', {class: 'board-flow-particles'});
  arrows.append(definition);
  const tags = document.createElement('div');
  tags.className = 'board-tags';
  const cards = document.createElement('div');
  cards.className = 'board-cards';
  const empty = document.createElement('p');
  empty.className = 'board-empty';
  empty.textContent = 'Add a component from the palette to start your design.';
  stage.append(arrows, tags, cards, empty);
  root.replaceChildren(stage);

  let state, selection, connecting, origin, drag, skipClick;
  let snapshot, frameRequest;
  const buttons = new Map();
  const badges = new Map();
  const edgeLabels = new Map();
  const strokes = new Map();

  function describeNode(node) {
    return node.label || node.name || node.type;
  }

  function clearParticles() {
    cancelAnimationFrame(frameRequest);
    frameRequest = undefined;
    particles.replaceChildren();
  }

  function animateTransfers(transfers, duration) {
    if (!transfers.length || !Number.isFinite(duration) || duration <= 0) return;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (reducedMotion.matches) return;
    const start = performance.now();
    // Each pulse signifies activity. The event totals remain available in the labels.
    const tracks = transfers.map(path => {
      const pulse = svg('circle', {class: 'board-flow-particle', r: 4});
      particles.append(pulse);
      return {pulse, path, length: path.getTotalLength()};
    });
    function drawFrame(now) {
      if (!root.isConnected || reducedMotion.matches || now - start >= duration) {
        clearParticles();
        return;
      }
      const progress = Math.max(0, (now - start) / duration);
      for (const {pulse, path, length} of tracks) {
        const position = path.getPointAtLength(progress * length);
        pulse.setAttribute('cx', position.x);
        pulse.setAttribute('cy', position.y);
      }
      frameRequest = requestAnimationFrame(drawFrame);
    }
    drawFrame(start);
  }

  function paint(nextSnapshot, duration = 0) {
    snapshot = nextSnapshot;
    clearParticles();
    for (const node of state?.nodes ?? []) {
      const button = buttons.get(node.id);
      const badge = badges.get(node.id);
      const stats = snapshot?.nodes[node.id];
      const status = stats && FLOW_STATUS[stats.status];
      badge.hidden = !status;
      if (status) {
        button.dataset.flowStatus = stats.status;
        const queue = stats.queue > 0 ? ` · ${compactCount.format(stats.queue)}` : '';
        badge.textContent = status + queue;
        const exact = `${status}. ${eventCount.format(stats.queue)} events queued.`;
        button.title = `${describeNode(node)} · ${exact}`;
        button.setAttribute('aria-label', button.title);
      } else {
        delete button.dataset.flowStatus;
        button.removeAttribute('title');
        button.removeAttribute('aria-label');
      }
    }
    const transfers = [];
    for (const edge of state?.edges ?? []) {
      const stroke = strokes.get(edge.id)?.[0];
      if (!stroke) continue;
      const label = edgeLabels.get(edge.id);
      const count = snapshot?.edges[edge.id];
      if (count > 0) {
        stroke.dataset.flow = 'true';
        transfers.push(stroke);
      } else {
        delete stroke.dataset.flow;
      }
      const description = label.dataset.description;
      const title = count === undefined ? description : `${description} · ${eventCount.format(count)} events moved`;
      label.setAttribute('aria-label', title);
      if (count === undefined) label.removeAttribute('title');
      else label.title = title;
    }
    animateTransfers(transfers, duration);
  }

  function updateGeometry(moving) {
    const positions = new Map(state.nodes.map(node => [node.id, node.id === moving?.id ? {...node, ...moving} : node]));
    for (const [id, node] of positions) {
      const button = buttons.get(id);
      button.style.left = node.x + 'px';
      button.style.top = node.y + 'px';
    }
    for (const edge of state.edges) {
      const from = positions.get(edge.from);
      const to = positions.get(edge.to);
      if (!from || !to || !edgeLabels.has(edge.id)) continue;
      const opposite = state.edges.some(other => other.from === edge.to && other.to === edge.from);
      const geometry = route(from, to, opposite);
      const [stroke, hit] = strokes.get(edge.id);
      stroke.setAttribute('d', geometry.path);
      hit.setAttribute('d', geometry.path);
      const label = edgeLabels.get(edge.id);
      label.style.left = geometry.x + 'px';
      label.style.top = geometry.y + 'px';
    }
  }

  function render(nextState, nextSelection, nextConnecting) {
    const oldFocus = root.contains(document.activeElement) ? document.activeElement.dataset.id : null;
    state = nextState;
    selection = nextSelection;
    if (!nextConnecting || !connecting || !state.nodes.some(node => node.id === origin)) origin = null;
    connecting = nextConnecting;
    stage.dataset.connecting = String(Boolean(connecting));
    empty.hidden = state.nodes.length > 0;
    cards.replaceChildren();
    tags.replaceChildren();
    arrows.replaceChildren(definition);
    buttons.clear();
    badges.clear();
    edgeLabels.clear();
    strokes.clear();

    for (const node of state.nodes) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'board-node';
      button.dataset.id = node.id;
      button.dataset.type = node.type;
      button.dataset.origin = String(origin === node.id);
      button.setAttribute('aria-pressed', String(selection === node.id));
      button.setAttribute('aria-keyshortcuts', 'ArrowUp ArrowDown ArrowLeft ArrowRight');
      const title = document.createElement('strong');
      title.textContent = describeNode(node);
      const type = document.createElement('span');
      type.className = 'board-node-type';
      type.textContent = node.type.replaceAll('-', ' ');
      if (origin === node.id) type.textContent += ' · connect from';
      const badge = document.createElement('span');
      badge.className = 'board-flow-badge';
      badge.hidden = true;
      button.append(title, type, badge);
      cards.append(button);
      buttons.set(node.id, button);
      badges.set(node.id, badge);
    }

    for (const edge of state.edges) {
      const from = state.nodes.find(node => node.id === edge.from);
      const to = state.nodes.find(node => node.id === edge.to);
      if (!from || !to) continue;
      const stroke = svg('path', {
        class: 'board-connector',
        'data-selected': String(selection === edge.id),
        'marker-end': 'url(#board-arrow-tip)',
      });
      const hit = svg('path', {class: 'board-connector-hit', 'data-id': edge.id});
      arrows.append(stroke, hit);
      strokes.set(edge.id, [stroke, hit]);
      const label = document.createElement('button');
      label.type = 'button';
      label.className = 'board-edge';
      label.dataset.id = edge.id;
      label.setAttribute('aria-pressed', String(selection === edge.id));
      label.dataset.description = describeNode(from) + ' to ' + describeNode(to) + (edge.label ? ' · ' + edge.label : '');
      label.textContent = edge.label || '→';
      tags.append(label);
      edgeLabels.set(edge.id, label);
    }
    arrows.append(particles);
    updateGeometry();
    paint(snapshot);
    if (oldFocus) (buttons.get(oldFocus) || edgeLabels.get(oldFocus))?.focus({preventScroll: true});
  }

  stage.addEventListener('click', event => {
    if (skipClick) return;
    const target = event.target.closest('[data-id]');
    const id = target?.dataset.id || null;
    if (connecting && id && buttons.has(id)) {
      if (origin && id !== origin) {
        const source = origin;
        origin = null;
        hooks.connect(source, id);
        if (connecting) render(state, selection, connecting);
      } else if (!origin) {
        origin = id;
        hooks.select(id);
        if (buttons.has(id)) {
          const button = buttons.get(id);
          button.dataset.origin = 'true';
          button.querySelector('.board-node-type').textContent = state.nodes.find(node => node.id === id).type.replaceAll('-', ' ') + ' · connect from';
        }
      }
      return;
    }
    if (connecting && !id) origin = null;
    hooks.select(id);
  });

  stage.addEventListener('keydown', event => {
    const directions = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
    if (event.key === 'Escape' && connecting && origin) {
      origin = null;
      render(state, selection, connecting);
      event.stopPropagation();
      return;
    }
    const offset = directions[event.key];
    const node = state.nodes.find(entry => entry.id === event.target.dataset.id);
    if (!offset || !node || connecting) return;
    event.preventDefault();
    const distance = event.shiftKey ? 32 : STEP;
    const to = point(node.x + offset[0] * distance, node.y + offset[1] * distance);
    hooks.move(node.id, to.x, to.y);
  });

  stage.addEventListener('pointerdown', event => {
    const node = state.nodes.find(entry => entry.id === event.target.closest('.board-node')?.dataset.id);
    if (!node || connecting || event.button !== 0 || !event.isPrimary) return;
    clearParticles();
    drag = {id: node.id, pid: event.pointerId, x: node.x, y: node.y, left: event.clientX + root.scrollLeft, top: event.clientY + root.scrollTop, position: null};
    buttons.get(node.id).setPointerCapture(event.pointerId);
  });

  stage.addEventListener('pointermove', event => {
    if (!drag || drag.pid !== event.pointerId) return;
    const dx = event.clientX + root.scrollLeft - drag.left;
    const dy = event.clientY + root.scrollTop - drag.top;
    if (!drag.position && Math.hypot(dx, dy) < STEP) return;
    drag.position = point(drag.x + dx, drag.y + dy);
    stage.dataset.dragging = 'true';
    updateGeometry({id: drag.id, ...drag.position});
  });

  function release(event) {
    if (!drag || drag.pid !== event.pointerId) return;
    const completed = drag;
    drag = null;
    stage.dataset.dragging = 'false';
    if (!completed.position) return;
    if (event.type !== 'pointerup') {
      updateGeometry();
      return;
    }
    skipClick = true;
    setTimeout(() => { skipClick = false; }, 0);
    hooks.move(completed.id, completed.position.x, completed.position.y);
  }
  stage.addEventListener('pointerup', release);
  stage.addEventListener('pointercancel', release);
  stage.addEventListener('lostpointercapture', release);
  stage.addEventListener('dragover', event => {
    if (event.dataTransfer.types.includes('text/plain')) {
      event.preventDefault();
      event.dataTransfer.dropEffect = 'copy';
    }
  });
  stage.addEventListener('drop', event => {
    const type = event.dataTransfer.getData('text/plain');
    if (!type) return;
    event.preventDefault();
    const bounds = stage.getBoundingClientRect();
    const to = point(event.clientX - bounds.left - CARD.width / 2, event.clientY - bounds.top - CARD.height / 2);
    hooks.add(type, to.x, to.y);
  });

  return {render, paint};
}
