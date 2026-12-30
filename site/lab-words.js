// The words that a lab writes, in each language. An element keeps them all, and a change of the language only swaps them.
// The elements themselves stay, and with them what somebody has set up, the step of a run and the focus. See docs/DESIGN.md.
import {every, LANGUAGES, t} from './languages.js';
import {language, say} from './studio-state.js';

export {every, glue, numbers, t} from './languages.js';
export {count} from './studio-state.js';

const ready = words => typeof words === 'function' ? words() : words;

/** What the words say now. They are a text as in languages.js, a string for all languages, or a function that returns one of these. */
export const said = words => say(ready(words));

/** An error that says in each language what went wrong: fault('No file.', 'Keine Datei.'), or with a text. Its message is the English one. */
export function fault(...words) {
  const text = typeof words[0] === 'object' ? words[0] : t(...words);
  return Object.assign(Error(text.en), {words: text});
}

/** What an error says. A program that knows one language says the same in all. */
export const reason = error => error.words ?? {en: error.message};

/** Finds the twins of what a program says in English only. {} stands for a part that changes. A message without a twin stays as it is. */
export function reporter(twins) {
  const known = twins.map(words => [RegExp(`^${words.en.replace(/[.()?]/g, '\\$&').replaceAll('{}', '(.+)')}$`), words]);
  return message => {
    for (const [pattern, words] of known) {
      const parts = pattern.exec(message)?.slice(1);
      if (parts) return every(code => { let place = 0; return words[code]?.replaceAll('{}', () => parts[place++]); });
    }
    return {en: message};
  };
}

const kept = new WeakMap(); // Of each element: a map from "text" or the name of an attribute to its words.

function put(element, place, words) {
  const text = ready(words), now = say(text);
  if (place !== 'text') { element.setAttribute(place, now); return; }
  if (element.textContent !== now) element.textContent = now; // The same words again would be news for a screen reader.
  // What a program says in English only keeps its English voice on the page of another language.
  if (typeof text === 'object' && language() !== 'en' && !text[language()]) element.lang = 'en';
  else element.removeAttribute('lang');
}

/**
 * Gives an element its words, or an attribute like aria-label. Words with a number need a function, because the number changes its look too.
 * Whoever has written into an element once does it this way every time. Otherwise the old words come back with the next change of the language.
 */
export function write(element, words, place = 'text') {
  if (!kept.has(element)) kept.set(element, new Map());
  kept.get(element).set(place, words);
  element.dataset.words = '';
  // From now on the lab speaks here and not the page, see translate() in studio-shell.js.
  for (const code of Object.keys(LANGUAGES)) element.removeAttribute(`data-${code}${place === 'text' ? '' : '-' + place}`);
  put(element, place, words);
  return element;
}

/** Fills a box for the output of a program: first what the lab says, then what the program has printed. Only the words of the lab change with the language. */
export function report(box, words, printed = '') {
  const output = document.createElement('samp');
  output.textContent = printed && '\n' + printed;
  box.replaceChildren(write(document.createElement('span'), words), output);
}

globalThis.document?.addEventListener('studio-language', () => {
  for (const element of document.querySelectorAll('[data-words]')) for (const [place, words] of kept.get(element) ?? []) put(element, place, words);
});
