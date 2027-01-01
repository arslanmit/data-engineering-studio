// The rules of docs/DESIGN.md that need no browser. tests/design_smoke.py looks at the pages themselves.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {existsSync, mkdtempSync, readFileSync, readdirSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test, {after} from 'node:test';
import {fileURLToPath, pathToFileURL} from 'node:url';
import * as reach from './scene-states.mjs';
import {entries, texts} from './source-texts.mjs';

const root = fileURLToPath(new URL('..', import.meta.url)), read = path => readFileSync(join(root, path), 'utf8');

/* The scenes import data that the build writes. This makes just enough of the site to load them, with every choice of the local Studio. */
const site = mkdtempSync(join(tmpdir(), 'studio-rules-'));
after(() => rmSync(site, {recursive: true}));
const venv = join(root, '.venv/bin/python');
execFileSync(process.env.PYTHON ?? (existsSync(venv) ? venv : 'python3'), ['-c', `
import shutil, sys
from pathlib import Path
from scripts.build_site import FILES, modules
from scripts.pictures import encode
site = Path(sys.argv[1])
for name in FILES:
    shutil.copyfile(Path("site") / name, site / name)
for name, text in modules(every_choice=True).items():
    (site / name).write_text(text, encoding="utf-8")
(site / "pictures.json").write_bytes(encode())
(site / "package.json").write_text('{"type": "module"}')
`, site], {cwd: root});
const load = name => import(pathToFileURL(join(site, name)));
const {LANGUAGES, OFFERED: languages, glue, t} = await load('languages.js'), others = languages.filter(code => code !== 'en');
const {stations, stops, stopAt} = await load('stops.js');
const state = await load('studio-state.js');
const learn = await load('scenes-learn.js'), home = await load('scenes-home.js'), labs = await load('scenes-labs.js');
const pictures = JSON.parse(readFileSync(join(site, 'pictures.json'), 'utf8'));
const scenes = {...learn.scenes, ...home.scenes, ...labs.scenes};

const HUBS = ['index', 'learn', 'missions'];
const pages = Object.fromEntries([...readdirSync(join(root, 'site')).filter(name => name.endsWith('.html')).map(name => 'site/' + name), 'web/operations.html', 'web/reliability.html']
  .map(path => [path.split('/')[1].replace('.html', ''), read(path)]));
/* The local Studio has a page for each mission. It opens with Purchase Replay. */
const missions = Object.fromEntries(stops.filter(stop => stop.kind === 'mission').map(({mission}) => [mission, read(`web/${mission === 'purchase' ? 'index' : mission}.html`)]));
const everyPage = [...Object.entries(pages), ...Object.entries(missions).map(([name, html]) => ['local ' + name, html])];
const both = (words, where) => {
  for (const language of languages) assert.ok(typeof words?.[language] === 'string' && words[language].trim(), `${where} has no text in "${language}"`);
};

/* ---------- The map ---------- */

test('every stop has a station, a page, a name in each language and a picture of its own', () => {
  assert.equal(new Set(stops.map(stop => stop.id)).size, stops.length, 'two stops share an ID');
  assert.equal(new Set(stops.map(stop => stop.scene)).size, stops.length, 'two stops share a picture');
  for (const place of stations) {
    both(place, place.id);
    both(place.idea, place.id);
    assert.ok(stops.some(stop => stop.station === place.id), `no stop at ${place.id}`);
  }
  for (const stop of stops) {
    both(stop, stop.id);
    both(stop.idea, stop.id + ' idea');
    assert.ok(stations.some(place => place.id === stop.station), `${stop.id} has no station`);
    assert.ok(scenes[stop.scene], `${stop.id} has no picture`);
    const [page] = stop.href.replace('./', '').split(/[?#]/), name = page.replace('.html', '') || 'index';
    assert.ok(pages[name], `${stop.id} leads to the unknown page ${stop.href}`);
    if (stop.deeper) assert.ok(stops.some(other => other.kind === 'lab' && other.page === stop.deeper), `${stop.id} goes deeper into the unknown lab ${stop.deeper}`);
  }
  assert.deepEqual(Object.keys(scenes).filter(name => !stops.some(stop => stop.scene === name)), [], 'a picture belongs to no stop');
});

test('every page is a stop on the map', () => {
  for (const name of Object.keys(pages)) if (!HUBS.includes(name)) {
    assert.equal(stopAt(`/data-engineering-studio/${name}.html`)?.page, name, `${name}.html is missing in site/stops.js`);
    assert.equal(stopAt('/' + name)?.page, name, `the short address of the local Studio does not find ${name}`);
  }
});

/* ---------- The pages ---------- */

const count = (text, pattern) => [...text.matchAll(pattern)].length;

test('every page has the shared frame, and the shared look has the last word', () => {
  for (const [name, html] of everyPage) {
    assert.match(html, /<html[^>]*class="studio"/, `${name}: class="studio" is missing`);
    assert.equal(count(html, /id="studio-bar"/g), 1, `${name}: one bar`);
    assert.equal(count(html, /studio-shell\.js"/g), 1, `${name}: studio-shell.js`);
    const styles = [...html.matchAll(/<link[^>]*rel="stylesheet"[^>]*>|<style\b/g)].map(([tag]) => tag);
    assert.match(styles.at(-1), /studio-look\.css/, `${name}: studio-look.css is not the last stylesheet`);
    if (name === 'index') continue;
    assert.equal(count(html, /id="studio-strip"/g), 1, `${name}: the place on the map`);
    assert.equal(count(html, /id="studio-next"/g), 1, `${name}: the way to the next stop`);
    if (HUBS.includes(name)) continue;
    assert.equal(count(html, /class="st-scene"/g), 1, `${name}: one place for the picture`);
    assert.equal(count(html, /lab-scene\.js"/g), name.startsWith('local ') ? 0 : 1, `${name}: lab-scene.js`);
  }
});

test('a mission of the local Studio shows the picture of its stop, and nothing else opens before the guess', () => {
  for (const stop of stops.filter(({kind}) => kind === 'mission')) {
    const html = missions[stop.mission], [, name] = html.match(/<script type="module" src="\/(?!studio-shell)(\w+)\.js">/), script = read(`web/${name}.js`);
    assert.match(script, new RegExp(`id: '${stop.mission}'`), `${name}.js belongs to another mission`);
    assert.match(script, new RegExp(`scenes\\.${stop.scene}\\b`), `${name}.js shows another picture`);
    for (const [tag] of html.slice(html.indexOf('class="side"')).matchAll(/<(?:form|section class="(?:report|lineage)"|details class="lineage")[^>]*>/g))
      assert.match(tag, /data-(?:lab|report) hidden>/, `${stop.mission}: ${tag} shows the answer before the guess`);
  }
  const names = path => [...read(path).matchAll(/export const (\w+)/g)].map(([, name]) => name);
  assert.deepEqual(names('web/home.js'), names('site/home.js'), 'the local Studio replaces this file with one of its own');
});

test('fixed headings of a lab have a twin in each language', () => {
  // The atlas is an English document for print.
  for (const [name, html] of Object.entries(pages)) if (![...HUBS, 'atlas'].includes(name)) {
    for (const [, level, attributes, words] of html.slice(html.indexOf('<main')).matchAll(/<(h1|h2)\b([^>]*)>(.*?)<\/\1>/gs)) {
      if (!words.replace(/<[^>]+>/g, '').trim() || /id="exercise-title"/.test(attributes)) continue;
      for (const code of others) assert.match(attributes, RegExp(`data-${code}="[^"]+"`), `${name}: <${level}> "${words}" has no data-${code}`);
    }
    for (const code of others) for (const [, twin, inside] of html.matchAll(RegExp(`data-${code}="([^"]+)"[^>]*>(.*?)</(?:h1|h2|h3|p|summary)>`, 'gs')))
      for (const [, number] of twin.matchAll(/\{(\d)/g)) assert.ok(count(inside, /<(?!\/)/g) > Number(number), `${name}: "${twin}" asks for an element that is not there`);
  }
});

test('the twins of the local server belong to messages that it can say', async () => {
  const {TWINS, reported} = await load('runner-words.js');
  // A long text goes over several lines of the program, and a changing part has a name there.
  const said = ['lakehouse/runner/server.py', 'lakehouse/runner/programs.py', 'lakehouse/grading.py', 'workspace_runner/runs.py', 'workspace_runner/store.py', 'workspace_runner/lab.py', 'ingestion/lab.py', 'cluster/lab.py', 'cluster/runner.py', 'cluster/machine.py', 'cluster/story.py']
    .map(read).join('\n').replace(/"\s*\n\s*f?"/g, '');
  for (const words of TWINS) {
    for (const part of words.en.split('{}')) assert.ok(said.includes(part), `nobody says "${words.en}" any more`);
    for (const code of languages) {
      assert.equal(count(words[code], /\{\}/g), count(words.en, /\{\}/g), `"${words[code]}" loses a part`);
      assert.equal(reported(words.en.replaceAll('{}', '7'))[code], words[code].replaceAll('{}', '7'));
    }
  }
  assert.deepEqual(reported('Something new.'), {en: 'Something new.'});
});

test('nothing on a page comes from another server', () => {
  const files = ['site', 'web'].flatMap(folder => readdirSync(join(root, folder)).filter(name => /\.(css|js)$/.test(name)).map(name => [name, read(`${folder}/${name}`)]));
  for (const [name, html] of everyPage) {
    assert.doesNotMatch(html, /<(?:script|img|iframe|source|video|audio|embed)\b[^>]*\bsrc="(?:https?:)?\/\//, name);
    assert.doesNotMatch(html, /<link\b[^>]*\bhref="(?:https?:)?\/\//, name);
  }
  for (const [name, text] of [...files, ...everyPage]) {
    assert.doesNotMatch(text, /@import\s+(?:url\()?["']?(?:https?:)?\/\/|url\(["']?(?:https?:)?\/\//, name);
    assert.doesNotMatch(text, /\bimport\s*(?:\(|[^'"]*from)\s*["']https?:\/\//, name);
  }
});

test('words can be read on every colour that they stand on', () => {
  const css = read('site/studio-look.css'), hex = Object.fromEntries([...css.matchAll(/--st-([a-z-]+): (#[0-9a-f]{6})/g)].map(([, name, value]) => [name, value]));
  const fill = name => hex[css.match(new RegExp(`\\.b-${name} \\{ fill: var\\(--st-([a-z-]+)\\)`))[1]], word = name => css.match(new RegExp(`\\.t-${name} \\{ fill: (#[0-9a-f]{6}|var\\(--st-([a-z]+)\\))`));
  const plates = [...css.matchAll(/--st-plate: (#[0-9a-f]{6})/g)].map(([, value]) => value), signal = name => word(name)[2] ? hex[word(name)[2]] : word(name)[1];
  assert.equal(plates.length, stations.length, 'every station has a tint');
  const light = colour => {
    const [red, green, blue] = [1, 3, 5].map(at => parseInt(colour.slice(at, at + 2), 16) / 255).map(part => part <= .04045 ? part / 12.92 : ((part + .055) / 1.055) ** 2.4);
    return .2126 * red + .7152 * green + .0722 * blue;
  };
  const contrast = (one, other) => {
    const [bright, dark] = [light(one), light(other)].sort((a, b) => b - a);
    return (bright + .05) / (dark + .05);
  };
  const boxes = [hex.card, hex.field, hex.rest, hex.sun, fill('good'), fill('bad'), fill('late')];
  const pairs = [
    ...[hex.paper, hex.mint, ...plates, ...boxes].map(ground => ['ink', hex.ink, ground]),
    ...[hex.paper, ...boxes].map(ground => ['soft', hex.soft, ground]),
    ...['ok', 'wait', 'stop', 'twin', 'ink', 'deep'].map(name => ['white', '#ffffff', hex[name]]),
    ...['ok', 'wait', 'stop'].flatMap(name => [hex.card, hex.paper, hex.field, fill({ok: 'good', wait: 'late', stop: 'bad'}[name])].map(ground => [name, signal(name), ground])),
  ];
  for (const [name, one, ground] of pairs) assert.ok(contrast(one, ground) >= 4.5, `${name} ${one} on ${ground}: ${contrast(one, ground).toFixed(2)}`);
});

// Every name that CSS has for a colour.
const COLOURS = `aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan
  darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet
  deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender
  lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue
  lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose
  moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown royalblue
  saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen`.trim().split(/\s+/).join('|');

/** What a stylesheet sets by itself although the shared look has it: a colour, a font, a corner or a shadow. */
function own(css) {
  const colour = new RegExp(`#[0-9a-f]{3,8}\\b|\\b(?:rgb|hsl|hwb|lab|lch|oklab|oklch|color|color-mix|light-dark)a?\\(|(?<![\\w-])(?:${COLOURS})(?![\\w-])`, 'i');
  const rules = [
    [/^(?:--.*|color|background(?:-color|-image)?|border(?:-[a-z]+)*|outline(?:-color)?|(?:-webkit-text-)?(?:fill|stroke)(?:-color)?|(?:stop|flood|lighting|accent|caret)-color|text-(?:decoration|emphasis)(?:-color)?|column-rule(?:-color)?)$/, value => colour.test(value) || /var\(/.test(value)],
    [/^font-family$/, value => !/^(?:inherit$|shared\b)/.test(value)],
    [/^font$/, value => !/^(?:inherit|[^,"']*\sshared)$/.test(value)],
    [/^border(?:-[a-z]+)*-radius$/, value => /[1-9]/.test(value.replace(/\b(?:50|100)%/g, ''))],
    [/^(?:box|text)-shadow$/, value => value !== 'none'],
    [/filter$/, value => /drop-shadow\(/.test(value)],
  ];
  return [...css.replace(/\/\*.*?\*\//gs, '').matchAll(/([\w-]+)\s*:\s*([^;{}]+)(?=[;}])/g)].filter(([, name, raw]) => {
    const value = raw.trim().replace(/\s*!important$/, '').replace(/var\(--st-[a-z-]+\)/g, 'shared');
    return rules.some(([names, bad]) => names.test(name.toLowerCase()) && bad(value));
  }).map(([, name, value]) => `${name}: ${value.trim()}`);
}

test('a page gets its colours, its type and its corners from the shared look', () => {
  // These stylesheets are older than the rule. Take a name off the list when its page follows, and never add one.
  const older = ['analytics', 'architecture', 'board-canvas', 'delivery', 'execution', 'ingestion', 'interview', 'lakehouse', 'learn', 'metrics', 'notebook', 'release', 'release-flow',
    'resilience', 'sim-stage', 'simulator', 'site', 'spark-dag', 'streaming', 'technical', 'warehouse', 'whiteboard', 'workspace'];
  const found = Object.fromEntries(readdirSync(join(root, 'site')).filter(name => name.endsWith('.css') && name !== 'studio-look.css').map(name => [name.slice(0, -4), own(read(`site/${name}`))]));
  for (const [name, values] of Object.entries(found)) {
    if (older.includes(name)) assert.ok(values.length, `${name}.css follows the rule now. Take it off the list.`);
    else assert.deepEqual(values, [], `${name}.css brings its own look. Use the variables and the marks of studio-look.css.`);
  }
  assert.deepEqual(older.filter(name => !(name in found)), [], 'a stylesheet of the list is gone');
  // The check itself has to notice each kind, and to leave names, sizes and the shared variables alone.
  for (const value of ['color:#fff', 'background:rgb(0 0 0)', 'border:1px solid red', 'outline:2px solid crimson', 'background:whitesmoke', 'color:var(--mine,#123456)', 'fill:var(--ink)', '--mine:gold',
    'border-radius:4px', 'border-top-left-radius:var(--st-corner) 2px', 'box-shadow:0 0 1px var(--st-ink)', 'filter:drop-shadow(0 0 1px var(--st-ink))',
    '-webkit-text-stroke:1px red', 'stop-color:red', 'font-family:monospace', 'font:16px/1.4 Georgia,serif', 'font:16px/1.4 Georgia,var(--st-font)', 'font:700 .9em monospace']) assert.equal(own(`#fade{margin:0;${value}}`).length, 1, value);
  for (const value of ['color:var(--st-ink)', 'background:none', 'border:2px dashed var(--st-line)', 'color:currentColor', 'border-radius:0 var(--st-corner) 0 0', 'border-radius:50%', 'border-radius:100%',
    'box-shadow:none!important', 'font-family:inherit!important', 'font-family:var(--st-font),sans-serif', 'font:600 15px/1.3 var(--st-font)', 'font:inherit', 'grid-area:red', 'animation:blue 1s', 'margin:12px'])
    assert.deepEqual(own(`#bad .red{${value}}`), [], value);
});

/* ---------- The pictures ---------- */

const SOURCES = ['simulation', 'recorded', 'example', 'rule', 'yours'];
const call = (part, ...input) => typeof part === 'function' ? part(...input) : part;
const dataOf = scene => scene.recorded ? pictures[scene.id] : undefined;
const view = (scene, width, open, answer = null) => ({open, answer, right: answer === null ? undefined : true, data: dataOf(scene), width, small: width < 480, playing: false});

const openedState = scene => reach.openedState(scene, dataOf(scene)), statesOf = scene => reach.statesOf(scene, dataOf(scene), true);
const drawn = svg => [...svg.matchAll(/<text[^>]*>([^<]*)</g)].map(([, words]) => words).join(' | ');

test('every picture starts with a question that has one right answer', () => {
  for (const [name, scene] of Object.entries(scenes)) {
    const data = dataOf(scene), choices = call(scene.choices, scene.start, {data}), right = call(scene.right, scene.start, data);
    assert.equal(scene.id, name);
    both(call(scene.ask, scene.start, {data}), name + ' question');
    assert.ok(choices.length >= 2 && choices.length <= 4, `${name}: ${choices.length} answers`);
    choices.forEach((words, index) => both(words, `${name} answer ${index + 1}`));
    for (const language of languages) assert.equal(new Set(choices.map(words => words[language])).size, choices.length, `${name}: two answers are the same`);
    assert.ok(Number.isInteger(right) && right in choices, `${name}: the right answer is not one of the choices`);
    for (const now of statesOf(scene)) assert.ok(SOURCES.includes(call(scene.source, now, {data})), `${name}: unknown source`);
    if (scene.note) both(call(scene.note, scene.start, {data}), name + ' note');
    if (scene.recorded) assert.ok(data, `${name}: scripts/pictures.py has no data`);
  }
});

test('every picture draws each state, for screens and phones, in each language', () => {
  // A German sentence may speak of "null", because that is the number zero. The English one would show the same fault.
  const faults = /undefined|NaN|null|Infinity|\[object/, plural = /(?<!Type |Worker |Version |Partition )\b(?<![\d.,:–-])1 (?!is |was |has )[a-z]+s\b/;
  for (const [name, scene] of Object.entries(scenes)) for (const language of languages) {
    const broken = language === 'de' ? RegExp(faults.source.replace('null|', '')) : faults;
    state.setLanguage(language);
    for (const now of statesOf(scene)) for (const width of [640, 330]) for (const open of [false, true]) {
      const where = `${name} ${language} ${width} ${open ? 'open' : 'closed'} ${JSON.stringify(now)}`;
      const {svg, height, label} = scene.draw(now, view(scene, width, open));
      assert.ok(svg.length > 80 && Number.isFinite(height) && height > 40 && height < 1200, where);
      assert.doesNotMatch(svg, broken, where);
      both(label, where + ' label');
      assert.doesNotMatch(label[language], broken, where);
      if (language === 'en') for (const words of [drawn(svg), label.en, open ? scene.tell(now, view(scene, width, true)).en : '']) assert.doesNotMatch(words, plural, where);
      if (!open) continue;
      const told = scene.tell(now, view(scene, width, true));
      both(told, where + ' sentence');
      assert.doesNotMatch(told[language], broken, where);
      assert.ok(told[language].length < 420, `${where}: ${told[language].length} letters are too many to read`);
    }
  }
  state.setLanguage('en');
});

test('a note ends without a point, because the frame adds it', () => {
  for (const [name, scene] of Object.entries(scenes)) for (const note of [scene.note].flat().filter(Boolean)) {
    const words = call(note, {data: dataOf(scene)});
    for (const language of languages) assert.doesNotMatch(words[language], /[.:,]$/, `${name}: "${words[language]}"`);
  }
});

test('a control says what it has changed', () => {
  // Whoever does not see the drawing hears its label and the sentence below it.
  for (const [name, scene] of Object.entries(scenes)) for (const control of call(scene.controls, openedState(scene), {data: dataOf(scene)}) ?? []) {
    let before;
    for (const value of reach.valuesOf(control)) {
      const now = {...openedState(scene), [control.key]: value}, {svg, label} = scene.draw(now, view(scene, 640, true)), words = label.en + ' ' + scene.tell(now, view(scene, 640, true)).en;
      if (before && before.svg !== svg) assert.notEqual(words, before.words, `${name}: "${control.label.en}" at ${value} changes the drawing without a word`);
      before = {svg, words};
    }
  }
});

test('the sentence follows the slider of a play', () => {
  // At the first moment nobody has seen the end yet, so the sentence must not tell it as if it had happened.
  for (const [name, scene] of Object.entries(scenes)) if (scene.play) for (const now of statesOf(scene).filter(state => !state.waits)) {
    const {key} = scene.play, first = {...now, [key]: call(scene.play.from, now)}, last = {...now, [key]: call(scene.play.to, now, {data: dataOf(scene)})};
    if (first[key] === last[key] || !call(scene.controls, last, {data: dataOf(scene)})?.some(control => control.key === key)) continue;
    const [early, late] = [first, last].map(state => scene.tell(state, view(scene, 640, true)).en), drawing = [first, last].map(state => scene.draw(state, view(scene, 640, true)).svg);
    if (drawing[0] !== drawing[1]) assert.notEqual(early, late, `${name}: ${JSON.stringify(first)} says the same as ${JSON.stringify(last)}`);
  }
});

test('a phone gets a drawing of its own, and only the guess opens the answer', () => {
  for (const [name, scene] of Object.entries(scenes)) {
    const opened = openedState(scene);
    assert.notEqual(scene.draw(opened, view(scene, 640, true)).svg, scene.draw(opened, view(scene, 330, true)).svg, `${name} looks the same on a phone`);
    const before = scene.draw(scene.start, view(scene, 640, false)), after = scene.draw(opened, view(scene, 640, true));
    assert.notEqual(before.svg, after.svg, `${name} shows everything before the guess`);
    if (scene.covered) both(scene.covered, name + ' covered');
    // What the drawing hides, its label hides as well.
    const same = scene.draw(scene.start, view(scene, 640, true));
    if (before.svg !== same.svg) for (const language of languages) assert.notEqual((scene.covered ?? before.label)[language], same.label[language], `${name}: the drawing hides something that its label says`);
    assert.notEqual((scene.covered ?? before.label).en, after.label.en, `${name} tells everything before the guess`);
  }
});

test('the closed picture does not say the answer', () => {
  // Words of the question are no secret, and an answer may stand there if a wrong one stands beside it.
  for (const language of languages) {
    state.setLanguage(language);
    for (const [name, scene] of Object.entries(scenes)) for (const width of [640, 330]) {
      const {svg, label} = scene.draw(scene.start, view(scene, width, false)), choices = call(scene.choices, scene.start, {data: dataOf(scene)});
      const right = call(scene.right, scene.start, dataOf(scene)), split = text => text.toLocaleLowerCase(language).match(/[\p{L}\d]+(?:[.,:]\d+)*/gu) ?? [];
      for (const [place, text] of [['drawing', drawn(svg)], ['label', (scene.covered ?? label)[language]]]) {
        const asked = new Set(split(call(scene.ask, scene.start, {data: dataOf(scene)})[language])), there = new Set(split(text));
        const said = choices.map(words => split(words[language]).every(word => there.has(word))), known = split(choices[right][language]).every(word => asked.has(word));
        assert.ok(!said[right] || known || said.some((found, index) => found && index !== right), `${name}: the ${place} says "${choices[right][language]}" before the guess`);
      }
    }
  }
  state.setLanguage('en');
  // A card that only drops into the shelf below it was never a question.
  const places = open => [...scenes.kinds.draw(scenes.kinds.start, view(scenes.kinds, 640, open)).svg.matchAll(/data-key="card(\d)" data-x="([\d.]+)"/g)].map(([, card, x]) => card + ':' + x);
  assert.equal(new Set([...places(false), ...places(true)]).size, 6, 'kinds: a card stands above its shelf before the guess');
  // The number of places would be the number of sales, and a gate for twins would tell what happens to a twin.
  for (const width of [640, 330]) {
    const {svg} = scenes.receipts.draw(scenes.receipts.start, view(scenes.receipts, width, false));
    assert.equal(count(svg, /class="b-(?:free|good)"/g), 1, 'receipts: the closed picture shows how many sales there are');
    assert.doesNotMatch(drawn(svg), /ID|true|9\.98|0\.00/, 'receipts: the closed picture says what counts');
    assert.doesNotMatch(drawn(scenes.packets.draw(scenes.packets.start, view(scenes.packets, width, false)).svg), /twin/i, 'packets: the closed picture names the gate of the answer');
  }
});

test('a picture and its lab hold the same choices', async () => {
  const {default: fixtures} = await load('mission-fixtures.js');
  for (const [name, mission] of [['traffic', 'traffic'], ['tape', 'recovery'], ['drawers', 'revenue'], ['lamps', 'incident']])
    assert.deepEqual([...new Set(statesOf(scenes[name]).map(now => now.case))].sort(), Object.keys(fixtures[mission]).sort(), `${name}: tests/scene-states.mjs knows other cases than the mission`);
  const linked = Object.entries(scenes).filter(([, scene]) => scene.fromLab || scene.toLab);
  assert.ok(linked.length >= 10);
  for (const [name, scene] of linked) {
    assert.ok(scene.fromLab && scene.toLab, `${name}: only one of the two follows the other`);
    for (const now of statesOf(scene)) assert.deepEqual({...now, ...scene.fromLab(scene.toLab(now))}, now, `${name}: the lab understands something else`);
  }
  // On the page of a lab the picture names the control that makes the same choice.
  for (const [name, scene] of Object.entries(scenes)) for (const [key, place] of Object.entries(scene.lab ?? {})) {
    const {page} = stops.find(stop => stop.scene === name), [, id] = place.match(/^#([\w-]+)/) ?? [], [, group] = place.match(/\[name=(\w+)\]/) ?? [];
    assert.ok(key in scene.start && call(scene.controls, openedState(scene), {data: dataOf(scene)}).some(control => control.key === key), `${name}: the picture has no control for ${key}`);
    assert.ok(pages[page].includes(id ? `id="${id}"` : `name="${group}"`), `${page}: ${place} is missing`);
  }
});

test('the numbers in the questions are the numbers of the project', async () => {
  const {calculate, presets} = await load('sizing.js');
  const ask = name => scenes[name].ask.en, {players} = pictures.actives;
  assert.match(ask('actives'), new RegExp(`7 days and you get ${labs.daySum(players, 7)}\\b`));
  assert.equal(scenes.actives.choices[scenes.actives.right].en, String(labs.activeIn(players, 7)));
  assert.equal(scenes.offsets.choices[scenes.offsets.right].en, String(pictures.offsets.group_before));
  assert.match(ask('offsets'), new RegExp(`all ${pictures.offsets.events} events`));
  const [first, second] = pictures.runs.find(entry => entry.id === 'pruning').plans.map(({ms}) => ms.map(Math.round).sort((a, b) => a - b).join(', ').replace(/, (\d+)$/, ' and $1'));
  assert.equal(ask('runs'), `One plan took ${first} ms. The other took ${second} ms. Which one is faster?`);
  assert.equal(scenes.delta.choices[scenes.delta.right].en, String(pictures.delta.updated + pictures.delta.copied));
  assert.match(ask('delta'), new RegExp(`has ${pictures.delta.rows} rows`));
  assert.ok(pictures.kills.before_data.lost.some(names => names.length) && pictures.kills.after_data.lost.every(names => !names.length));
  assert.ok(pictures.swap.copy.some(({view}) => view === 'broken') && pictures.swap.pointer.every(({view}) => view !== 'broken'));
  assert.deepEqual([pictures.late.late.gate, pictures.late.missing.gate, pictures.late.corrupt.gate], ['archive', 'report', 'report']);
  assert.equal(pictures.drift.exits[2], 2);
  const [shared, own] = [pictures.lists.one_state, pictures.lists.own_state], things = ({moments}, room) => moments.map(({rooms}) => rooms[room].things.length);
  assert.deepEqual([things(shared, 'production'), things(shared, 'staging'), shared.planned], [[4, 0], [0, 4], [4, 0, 4]], 'lists: Terraform did not put staging in the place of production');
  assert.deepEqual([things(own, 'production'), own.planned, own.moments.map(({states}) => states.length)], [[4, 4], [4, 0, 0], [1, 2]], 'lists: a state of its own did not keep production safe');
  assert.ok(labs.catchUp(10).length - 11 > 80 && scenes.backlog.choices[scenes.backlog.right].en === 'More than 80 seconds');
  const {inputs} = presets.liveops;
  assert.match(ask('outage'), new RegExp(`after ${inputs.restoreMinutes} minutes, and the copy was ${inputs.replicationLagMinutes} minutes behind`));
  const peak = Math.round(calculate(inputs).peakEventsPerSecond).toLocaleString('en-US');
  assert.match(ask('kinds'), new RegExp(`shows ${pictures.kinds.events} events in the sink, a peak of ${peak} events`));
  assert.equal(ask('watermark').match(/second (\d+), so/)[1], String(Math.max(...pictures.watermark.batches[0])));
  assert.match(ask('watermark'), new RegExp(`${pictures.watermark.delay} seconds behind it, at ${pictures.watermark.behind}\\.`));
  assert.match(ask('teams'), new RegExp(`At ${pictures.teams.arrived} late news`));
});

test('pictures of code and rules follow the code', async () => {
  const needs = read('.github/workflows/ci.yml').match(/^ {2}release:\n(?:.*\n)*? {4}needs: \[([^\]]+)\]/m)[1].split(', ');
  assert.deepEqual(learn.JOBS, needs, 'the CI lesson shows other jobs than the workflow');
  assert.deepEqual(Object.keys(learn.JOB_NAMES).sort(), [...needs].sort());
  const interview = read('site/interview.js');
  assert.deepEqual(JSON.parse(interview.match(/\{15:.*?\}/)[0].replace(/(\d+):/g, '"$1":')), JSON.parse(JSON.stringify(labs.ASKED)), 'the interview asks another number of topics');
  const packets = read('pipeline/packets.py'), order = learn.GATES.map(([reason]) => packets.indexOf(`return "${reason}"`)).filter(at => at >= 0);
  assert.ok(order.length >= 3 && order.every((at, index) => !index || at > order[index - 1]), 'the gates stand in another order than the rules of the validator');
  const {default: {sql, recovery, incident}} = await load('mission-fixtures.js');
  // A packet that never arrived has a clock. One that got lost or was thrown away leaves a hole.
  for (const [name, run] of Object.entries(incident)) for (const width of [640, 330]) {
    const {svg} = scenes.lamps.draw({case: name, lamp: 4}, view(scenes.lamps, width, true)), lost = run.missing_ids.filter(sale => !run.late.includes(sale)).length;
    assert.deepEqual([count(svg, /class="l-wait"/g), count(svg, /class="b-hole"/g)], [run.late.length, lost + run.discarded], `lamps: ${name} draws other packets than the run`);
  }
  for (const [name, run] of Object.entries(recovery)) for (let step = 0; step <= 5 - run.resume_offset; step++) {
    const at = learn.checkpointAt(name, step);
    assert.ok(at >= run.checkpoint_before && at <= run.checkpoint_after, `${name}: the checkpoint stands at ${at} after ${step} sales`);
    if (step === 5 - run.resume_offset) assert.equal(at, run.checkpoint_after, `${name}: the checkpoint ends somewhere else than in pipeline/recovery.py`);
  }
  pictures.signals.simulations.slow_consumer.timeline.forEach(({lag}, second, all) => assert.equal(
    /pile up/.test(scenes.signals.tell({scenario: 'slow_consumer', second}, view(scenes.signals, 640, true)).en), lag > (all[second - 1]?.lag ?? 0), `second ${second}: ${lag} events wait`));
  for (const [strategy, {results}] of Object.entries(sql)) for (const [dataset, rows] of Object.entries(results)) {
    const drawn = learn.bucketsOf(strategy, dataset).reduce((sum, group) => sum + group.rows[0].cents, 0);
    assert.equal(drawn, rows.reduce((sum, [, cents]) => sum + cents, 0), `grouping by ${strategy} draws another revenue for ${dataset} than DuckDB computes`);
  }
  assert.deepEqual(['6', '"6"', '1000', '1.0', '{'].map(token => learn.readLevel(token).gate), [null, 'type', 'range', 'type', 'json']);
  assert.deepEqual([2, 25, 40, 50].map(minute => learn.knownAt(minute).why ?? learn.knownAt(minute).level), ['early', 4, 'stale', 8]);
  const {bank} = await load('interview-bank.js');
  assert.deepEqual(Object.keys(bank), labs.TOPICS, 'the interview has other topics, or another order');
  const rule = read('infra/modules/traffic/main.tf');
  assert.ok(rule.includes(`workers >= ${labs.WORKERS.min} && var.traffic.workers <= ${labs.WORKERS.max}`), 'Terraform allows other numbers of workers');
});

/* ---------- What the browser remembers ---------- */

test('the scan for texts sees each way to write one, and what is missing', () => {
  const script = `/** Like t('Map'), but in a comment. */
    write(box, t('Map', 'Karte', 'Harita')); write(box, t('Lost'));
    throw fault('No file, sorry.', '', undefined);
    const own = {id: 'a', en: {title: 'Map', list: ['a, b', 'c'], more: {rows: n => \`\${n} rows, {x}\`}}, // Don't stop here.
      de: {title: 'Karte', list: ['a, b'], more: {}}, tr: {title: 'Harita', list: ['a, b', ''], more: {rows: n => n}}};
    const twins = {de: {title: 'Karte', text: 'Text'}, tr: {title: 'Harita', more: 'Dahası'}};
    const error = {en: message}, sql = 'FROM (VALUES ' + rows + ') AS t(' + names + ')', number = format(3);
    const typed = {en: 'Nothing is here yet.'}, entry = {id: 'b', ...t('The map')};
    const box = { // The words of a box.
      en: {title: 'Map'}, de: {}, tr: {title: 'Harita'}};`;
  const faults = offered => texts(script, offered, ['en', 'de', 'tr']).map(({line, faults}) => `${line}: ${faults.join(' ')}`);
  assert.deepEqual(faults(['en', 'de']), ['2: ', '2: de', '3: de', '4: de.list, which has another length de.more.rows', '6: ', '8: de', '8: de', '10: de.title']);
  assert.deepEqual(faults(['en', 'tr']), ['2: ', '2: tr', '3: tr', '4: tr.list[1]', '6: ', '8: tr', '8: tr', '10: ']);
  assert.equal(faults(['en', 'de', 'tr'])[4], '6: de.more tr.text', 'what one of them has, the other one needs as well');
});

test('every text in the source has a twin in each language', () => {
  const found = [], scripts = new Map(['site', 'web'].flatMap(folder => readdirSync(join(root, folder)).filter(name => name.endsWith('.js')).map(name => [`${folder}/${name}`, read(`${folder}/${name}`)])));
  scripts.delete('site/languages.js');
  for (const [name, script] of scripts) for (const {line, words, faults} of texts(script, languages, Object.keys(LANGUAGES))) if (faults.length) found.push(`${name}:${line} ${words} lacks ${faults.join(', ')}`);
  for (const [name, html] of everyPage) for (const {index, 0: tag} of html.matchAll(/<[a-z][^>]*\sdata-[a-z]{2}(?:-[a-z-]+)?="[^>]*>/g)) for (const kind of new Set([...tag.matchAll(/\sdata-[a-z]{2}(-aria-label|-title|-placeholder)?="/g)].map(([, kind = '']) => kind)))
    for (const code of others) if (!RegExp(`\\sdata-${code}${kind}="[^"]`).test(tag)) found.push(`${name}.html:${html.slice(0, index).split('\n').length} ${tag.slice(0, 100)} lacks data-${code}${kind}`);
  // Two pages hold their English words themselves, and the twins stand in the script.
  for (const [page, script, start] of [['index', 'site/site.js', 'const TWINS = {'], ['missions', 'site/missions.js', 'const COPY = {']]) {
    const twins = entries(scripts.get(script), scripts.get(script).indexOf(start) + start.length - 1);
    for (const code of others) {
      const own = entries(twins.get(code) ?? '{}'), words = own.has('text') ? entries(own.get('text')) : own;
      for (const [, name] of pages[page].matchAll(/data-text="(\w+)"/g)) if (!words.has(name)) found.push(`${script}: "${name}" of the page lacks ${code}`);
    }
  }
  assert.deepEqual(found, []);
});

test('an amount does not break before its sign', () => {
  const found = [];
  for (const folder of ['site', 'web']) for (const name of readdirSync(join(root, folder)).filter(name => /\.(js|html)$/.test(name))) read(`${folder}/${name}`).split('\n').forEach((line, index) => {
    if (!/^\s*\/?[/*]/.test(line)) for (const [words] of line.matchAll(/.{0,20}\d [$%€](?!\{).{0,9}/g)) found.push(`${folder}/${name}:${index + 1} ${words}`);
  });
  assert.deepEqual(found, [], 'write 4,99\\u00a0$ in a script and 95&nbsp;% in a page');
});

test('a browser may remember a language that nobody offers any more', () => {
  assert.equal(languages[0], 'en', 'English is the language of the source, so it comes first');
  for (const code of languages) {
    assert.ok(LANGUAGES[code], `languages.js does not say how "${code}" writes a number`);
    state.setLanguage(code);
    assert.equal(state.language(), code);
  }
  state.setLanguage('xx');
  assert.equal(state.language(), 'en');
  assert.equal(state.say(t('Map', 'Karte', 'Harita')), 'Map');
  state.setLanguage('de');
  assert.equal(state.say(t('Map', 'Karte', 'Harita')), 'Karte');
  assert.equal(state.say({en: 'Map'}), 'Map', 'a text without a twin shows the English words');
  assert.equal(state.say(glue(t('Map', 'Karte'), ' · ', {en: 'evt-042'})), 'Karte · evt-042');
  for (const [code, look] of [['de', ['1.391,25', '4,99\u00a0$', '12,5\u00a0%']], ['tr', ['1.391,25', '4,99\u00a0$', '%12,5']], ['en', ['1,391.25', '$4.99', '12.5%']]]) {
    state.setLanguage(code);
    assert.deepEqual([state.count(1391.25), state.money(499), state.share(12.5, 1)], look, code);
  }
});

test('progress, guesses and the question of the day', () => {
  const [first, second, third] = stops, day = '2026-12-25';
  assert.equal(state.state(first), 'new');
  state.visit(first.id, day);
  assert.equal(state.state(first), 'open');
  assert.equal(state.learned(second), false, 'the idea would give the answer away');
  state.guess(second.scene, false, day);
  assert.equal(state.learned(second), true);
  assert.equal(state.state(second), 'open', 'a wrong guess does not finish a stop');
  state.guess(second.scene, true, day);
  assert.deepEqual(state.guessed(second.scene), {first: false, right: true, tries: 2, day}, 'the first guess stays');
  assert.equal(state.state(second), 'done');
  assert.equal(state.following(stops).id, first.id);
  const old = {[third.scene]: {first: false, right: false, tries: 1, day: '2026-12-24'}};
  assert.equal(state.choose(stops, old, day), third, 'a wrong answer comes back on another day');
  assert.notEqual(state.choose(stops, {[third.scene]: {...old[third.scene], day}}, day), third, 'but not on the same day');
  assert.equal(state.daily(stops, day), state.daily(stops, day));
  assert.equal(state.streak({days: ['2026-12-22', '2026-12-24', '2026-12-25']}, new Date(2026, 11, 25)), 2);
  assert.equal(state.streak({days: ['2026-12-23', '2026-12-24']}, new Date(2026, 11, 25)), 2, 'today is not over');
  assert.equal(state.streak({days: ['2026-12-22']}, new Date(2026, 11, 25)), 0);
});
