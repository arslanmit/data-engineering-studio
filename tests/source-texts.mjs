// Finds the texts in a script without running it: t('Map', 'Karte'), {en: 'Map', de: 'Karte'} and whole dictionaries such as {en: {title: 'Map'}, de: {title: 'Karte'}}.
// A text without a twin shows the English words, so nobody would miss it on the page. This also sees the texts that no walk reaches.
const ENDS = {'(': ')', '[': ']', '{': '}'}, QUOTES = ["'", '"', '`'];

/** What stands between two brackets, cut at the commas of the first level. from: the place of the opening bracket. */
export function parts(source, from = 0) {
  const found = [''], open = [ENDS[source[from]]], keep = words => { found[found.length - 1] += words; };
  for (let at = from + 1; open.length; at++) {
    const letter = source[at], inside = open.at(-1);
    if (letter === undefined) throw Error(`The bracket at ${source.slice(from, from + 60)} has no end`);
    if (QUOTES.includes(inside)) {
      if (letter === '\\') { keep(letter + source[++at]); continue; }
      if (inside === '`' && letter === '$' && source[at + 1] === '{') { open.push('}'); keep('${'); at++; continue; }
      if (letter === inside) open.pop();
    } else if (source.startsWith('//', at)) { at = source.indexOf('\n', at); continue; }
    else if (letter === inside) open.pop();
    else if (ENDS[letter]) open.push(ENDS[letter]);
    else if (QUOTES.includes(letter)) open.push(letter);
    else if (letter === ',' && open.length === 1) { found.push(''); continue; }
    if (open.length) keep(letter);
  }
  return found.map(part => part.trim()).filter(Boolean);
}

/** The entries of an object: each name with its source. What the object takes from another one with ... is left out. */
export const entries = (source, from = 0) => new Map(parts(source, from).map(part => /^(?:'([^']+)'|"([^"]+)"|(\w+))\s*:\s*([^]*)$/.exec(part)).filter(Boolean)
  .map(([, single, double, plain, value]) => [single ?? double ?? plain, value]));

/** Where a text or a dictionary lacks something that its model has. path: how to call the place. */
export function lacks(model, twin, path = '') {
  const empty = words => /^(['"`])\1$/.test(words);
  if (['undefined', 'null'].includes(String(twin)) || empty(twin) && !empty(model)) return [path];
  if (model.startsWith('{') && twin.startsWith('{')) {
    const own = entries(twin);
    return [...entries(model)].flatMap(([name, words]) => lacks(words, own.get(name), `${path}.${name}`));
  }
  if (model.startsWith('[') && twin.startsWith('[')) {
    const own = parts(twin), wanted = parts(model);
    return wanted.length === own.length ? wanted.flatMap((words, index) => lacks(words, own[index], `${path}[${index}]`)) : [`${path}, which has another length`];
  }
  return [];
}

/** Every text of a script: its line, how it begins and what the languages lack. offered: the languages to look for. known: all of them, in the order of t(). */
export function texts(script, offered, known) {
  const source = script.replace(/^\s*\/\*\*[^]*?\*\//gm, comment => comment.replace(/./g, ' ')); // An example in a comment is no text.
  const found = [], gap = '\\s*(?:\\/\\/[^\\n]*\\s*)*'; // Between a bracket and the first language may stand a comment.
  const note = (at, words, faults) => found.push({line: source.slice(0, at).split('\n').length, words: words.replace(/\s+/g, ' ').slice(0, 70), faults: [...new Set(faults)]});
  // What one language says, the others have to say as well, so each of them is the model once. Some English words stand in the page instead.
  const compare = (at, own) => {
    const models = offered.filter(code => own.has(code));
    if (!models.length) models.push(known.find(code => own.has(code)));
    note(at, own.get(models[0]), offered.slice(1).flatMap(code => models.flatMap(model => lacks(own.get(model), own.get(code), code))));
  };
  for (const {index, 0: call} of source.matchAll(/(?<![\w$]|AS |(?<!\.\.)\.)(?:t|fault)\((?!\.\.\.|\))/g)) { // In SQL, AS t(id) names a table.
    const words = parts(source, index + call.length - 1);
    if (words.length === 1 && !QUOTES.includes(words[0][0])) continue; // fault() may get a text that is ready.
    note(index, words[0], offered.flatMap(code => lacks(words[0], words[known.indexOf(code)], code)));
  }
  for (const {index} of source.matchAll(RegExp(`(?<=[{,]${gap})["']?${known[0]}["']?\\s*:`, 'g'))) {
    const own = entries('{' + source.slice(index));
    if (own.size === 1 && !QUOTES.includes(own.get(known[0])[0])) continue; // {en: message} is what a program says that knows English only.
    compare(index, own);
  }
  for (const {index} of source.matchAll(RegExp(`\\{${gap}["']?(?:${known.slice(1).join('|')})["']?\\s*:`, 'g'))) compare(index, entries(source, index));
  return found.sort((one, two) => one.line - two.line);
}
