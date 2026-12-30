// What the six missions of the local Studio share: the tabs, the picture with its question,
// and the way of a choice from the form through a real run on this computer into the picture. See docs/DESIGN.md.
import {show} from './scene-kit.js';
import {sign} from './stop-art.js';
import {arrive} from './studio-shell.js';
import {language, onChange, say, sayAll, state as progressOf} from './studio-state.js';
import {stops} from './stops.js';

const WORDS = {
  tabs: {en: 'Missions', de: 'Missionen', tr: 'Görevler'},
  covered: {en: 'Guess first. Then it is your turn: you choose here, and the pipeline on this computer runs it.',
    de: 'Tippe zuerst. Dann bist du dran: Du wählst hier, und die Pipeline auf diesem Rechner führt es aus.',
    tr: 'Önce tahmin et. Sonra sıra sende: burada seçersin, bu bilgisayardaki veri hattı çalıştırır.'},
  waits: {en: 'Your choice is set. Run it, and the picture shows what happens.', de: 'Deine Wahl steht. Starte den Lauf, und das Bild zeigt, was passiert.', tr: 'Seçimin hazır. Çalıştır, resim ne olduğunu göstersin.'},
  broken: {en: 'The picture did not load. The mission works without it.', de: 'Das Bild wurde nicht geladen. Die Mission funktioniert auch ohne.', tr: 'Resim yüklenemedi. Görev onsuz da çalışır.'},
};
const way = stops.filter(stop => stop.kind === 'mission');

/** A screen reader reads some of these places aloud, so they change only when there is something new. */
export const put = (element, words) => { if (element.textContent !== words) element.textContent = words; };

function drawTabs(here) {
  const tabs = document.querySelector('.mission-nav');
  tabs.setAttribute('aria-label', say(WORDS.tabs));
  tabs.replaceChildren(...way.map(stop => {
    const tab = document.createElement('a');
    tab.href = stop.mission === 'purchase' ? '/' : '/' + stop.mission;
    tab.dataset.station = stop.station;
    tab.innerHTML = sign('mission');
    tab.append(say(stop) + (progressOf(stop) === 'done' ? ' ✓' : ''));
    if (stop === here) tab.setAttribute('aria-current', 'page');
    return tab;
  }));
}

const call = (part, ...input) => typeof part === 'function' ? part(...input) : part;

/**
 * A new choice takes the picture back to its beginning. What happens next is up to the run, so the picture does not tell it.
 * An answer to the question shows the case of the question again, whatever stands in the form.
 */
const patient = (scene, begin) => ({
  ...scene,
  after: (state, more) => ({...scene.start, ...call(scene.after, state, more), waits: false}),
  draw(state, view) {
    if (!state.waits || begin) return scene.draw(state, view);
    const drawing = scene.draw(state, {...view, open: false});
    return {...drawing, label: scene.covered ?? drawing.label};
  },
  tell: (state, view) => state.waits ? WORDS.waits : scene.tell(state, view),
  controls: (state, more) => state.waits ? [] : call(scene.controls, state, more) ?? [],
});

/**
 * id: the mission. copy: the words of its page in each language. scene: a promise of its picture. api: the address of its run.
 * ask(values, button): what the run gets. As a rule these are the values of the form.
 * toPicture(values) and toForm(state): the same choice in the picture and in the form. Without toForm an answer leaves the form alone.
 * begin: where the picture stands while a choice waits for its run. Without it the picture looks as it did before the guess.
 * after(report, values, button): what else the picture shows after a run.
 * judge(report, words): whether the run has met its goal, and the sentence for it. draw(words, report): the rest of the page.
 * moved(state, playing): the picture shows another moment of the same run.
 */
export function mission({id, copy, scene, api, ask = values => values, toPicture, toForm, begin, after, judge, draw, moved}) {
  const stop = way.find(entry => entry.mission === id), form = document.querySelector('main form'), fieldset = form.querySelector('fieldset');
  const feedback = document.querySelector('#feedback'), covered = document.querySelector('#covered'), mount = document.querySelector('.st-scene');
  let picture, report, missing; // missing: the form cannot run yet, and the text of this name says why.
  let status = 'initial', runs = 0, broken = false;
  let filled = false; // There was a report before. Its place stays empty, so that the form does not move away under the pointer.
  let moment; // Without a picture the page keeps its own moment of the run.

  const values = () => Object.fromEntries(new FormData(form));

  function write() {
    const words = sayAll(copy), [passed, sentence] = report ? judge(report, words) : [false, words[missing ?? status]];
    document.documentElement.lang = language();
    for (const node of document.querySelectorAll('[data-copy]')) put(node, words[node.dataset.copy]);
    put(covered, say(WORDS.covered));
    if (broken) put(mount, say(WORDS.broken));
    put(feedback, sentence);
    if (report) feedback.dataset.outcome = passed ? 'correct' : 'retry';
    else if ([missing, status].some(word => ['missing', 'error'].includes(word))) feedback.dataset.outcome = 'error';
    else delete feedback.dataset.outcome;
    filled ||= Boolean(report);
    for (const part of document.querySelectorAll('[data-report]')) {
      part.hidden = !filled;
      part.toggleAttribute('data-away', !report);
    }
    draw?.(words, report);
    follow();
    drawTabs(stop);
  }

  /** The report stands at the same moment as the picture. */
  function follow() {
    const now = picture ? picture.state : moment;
    if (report && now && !now.waits) moved?.(now, Boolean(picture?.playing));
  }

  function busy(now) {
    fieldset.disabled = now;
    for (const button of form.querySelectorAll('button')) button.disabled = now || Boolean(missing);
  }

  /** The choice has changed. A report about the old one is no longer true, and a run on its way comes too late. */
  function forget() {
    runs++;
    report = undefined;
    status = 'initial';
    busy(false);
  }

  /* The choices and the report show the answer as well, so they open and close with the picture. */
  function uncover(open) {
    covered.hidden = open;
    for (const part of document.querySelectorAll('[data-lab]')) part.hidden = !open;
    if (open) return;
    filled = false;
    form.reset();
    forget();
  }

  /** The form makes the choice that the picture shows. */
  function copyChoice(state) {
    const news = Object.entries(toForm?.(state) ?? {}).filter(([name, value]) => form.elements[name].value !== value);
    if (!news.length) return;
    for (const [name, value] of news) form.elements[name].value = value;
    forget();
    write();
  }

  form.addEventListener('change', () => {
    const before = form.getBoundingClientRect().top;
    forget();
    picture?.set({...toPicture(values()), ...begin, waits: true});
    write();
    scrollBy({top: form.getBoundingClientRect().top - before, behavior: 'instant'}); // On a phone the picture above has got shorter.
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const chosen = values(), button = event.submitter?.value, held = document.activeElement;
    const address = `${api}?${new URLSearchParams(ask(chosen, button))}`;
    forget();
    const mine = runs;
    status = 'pending';
    busy(true);
    write();
    let answer;
    try {
      const response = await fetch(address);
      if (!response.ok) throw new Error(`${address}: ${response.status}`);
      answer = await response.json();
    } catch (error) {
      console.warn(error);
    }
    if (mine !== runs) return;
    busy(false);
    if (form.contains(held) && document.activeElement === document.body) held.focus({preventScroll: true}); // A disabled button loses the focus.
    report = answer;
    status = answer ? 'initial' : 'error';
    write();
    if (!answer || !picture) return;
    picture.set({waits: false, ...toPicture(chosen), ...after?.(answer, chosen, button)}, {replay: true});
    picture.reveal(); // On a phone the form stands below it.
  });

  arrive(stop);
  uncover(false);
  onChange(write);
  write();
  scene.then(found => {
    picture = show(mount, patient(found, begin), {
      onOpen() {
        forget(); // The picture returns to its question. The last run is about something else.
        uncover(true);
        write();
      },
      onState(state) {
        if (!picture) return;
        if (picture.open) {
          copyChoice(state);
          follow();
        } else {
          uncover(false);
          write();
        }
      },
    });
    uncover(picture.open);
    if (picture.open) copyChoice(picture.state);
  }).catch(error => {
    console.error(error);
    broken = true;
    uncover(true);
    write();
  });

  return {
    /** Shows another moment of the same run. */
    at(state) {
      moment = state;
      if (picture) picture.set(state);
      else follow();
    },
    /** The form still needs something: "loading" or "missing". Without a word it is complete. */
    needs(what) {
      missing = what;
      busy(false);
      write();
    },
  };
}
