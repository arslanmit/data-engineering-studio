// The words that a lab writes, in English and Turkish. An element keeps both, and a change of the language only swaps them.
// The elements themselves stay, and with them what somebody has set up, the step of a run and the focus. See docs/DESIGN.md.
import {language, say} from './studio-state.js';

export const t = (en, tr) => ({en, tr});

/** 1,391.25 in English is 1.391,25 in Turkish. */
export const count = (value, digits = 2) => value.toLocaleString(language() === 'tr' ? 'tr-TR' : 'en-US', {maximumFractionDigits: digits});

/** What the words say now. They are {en, tr}, one text for both languages, or a function that returns one of these. */
export const said = words => say(typeof words === 'function' ? words() : words);

/** An error that says in both languages what went wrong. */
export const fault = (en, tr) => Object.assign(Error(en), {words: t(en, tr)});

/** What an error says, as {en, tr}. A program that knows one language says the same in both. */
export const reason = error => error.words ?? t(error.message, error.message);

const kept = new WeakMap(); // Of each element: a map from "text" or the name of an attribute to its words.

function put(element, place, words) {
  const now = said(words);
  if (place !== 'text') element.setAttribute(place, now);
  else if (element.textContent !== now) element.textContent = now; // The same words again would be news for a screen reader.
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
  element.removeAttribute(place === 'text' ? 'data-tr' : 'data-tr-' + place);
  if (place === 'text') element.removeAttribute('lang');
  put(element, place, words);
  return element;
}

/** Fills a box for the output of a program: first what the lab says, then what the program has printed. Only the words of the lab have two languages. */
export function report(box, words, printed = '') {
  const output = document.createElement('samp');
  output.textContent = printed && '\n' + printed;
  box.replaceChildren(write(document.createElement('span'), words), output);
}

globalThis.document?.addEventListener('studio-language', () => {
  for (const element of document.querySelectorAll('[data-words]')) for (const [place, words] of kept.get(element) ?? []) put(element, place, words);
});
