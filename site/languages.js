// The languages of the studio. A text is an object with one entry for each language that has it: {en, de, tr}.
// English is the language of the source. How to add a language stands in docs/DESIGN.md.

/** Its own name, and how it writes a number, an amount of money and a share. */
export const LANGUAGES = {
  en: {name: 'English', locale: 'en-US', point: '.', dollars: value => `$${value}`, percent: value => `${value}%`},
  de: {name: 'Deutsch', locale: 'de-DE', point: ',', dollars: value => `${value}\u00a0$`, percent: value => `${value}\u00a0%`},
  tr: {name: 'Türkçe', locale: 'tr-TR', point: ',', dollars: value => `${value}\u00a0$`, percent: value => `%${value}`},
};

/** The languages that a learner can choose in the bar, English first. A new one stays out of this list until its texts are ready. */
export const OFFERED = ['en', 'de', 'tr'];

/** A text in each language. One that is not offered may be missing. */
export const t = (en, de, tr) => ({en, de, tr});

/** A text that is built in the same way for each language: make gets "en", "de" and so on. */
export const every = make => Object.fromEntries(Object.keys(LANGUAGES).map(code => [code, make(code)]));

/** Puts texts together, one behind the other. A word that looks the same in each language may be a string. */
export const glue = (...parts) => every(code => parts.map(part => typeof part === 'object' ? part[code] ?? part.en : part).join(''));

/** A whole number in each language: 1,277 in English is 1.277 in German. */
export const numbers = value => every(code => value.toLocaleString(LANGUAGES[code].locale));
