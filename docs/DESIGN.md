# Design rules

The studio teaches with pictures. Whoever opens a page guesses first, then sees what really happens, and leaves with one idea.
These rules keep every page visual, consistent, friendly and instructive. They are binding for each change to `site/` and `web/`.
[`tests/test_design_rules.mjs`](../tests/test_design_rules.mjs), [`tests/design_smoke.py`](../tests/design_smoke.py) and [`tests/languages_smoke.py`](../tests/languages_smoke.py) check them and block the release.

## What every page has

| Part | Rule | Where it lives |
|---|---|---|
| Bar | The same bar on every page: map, Academy, missions, progress, language. | [`studio-shell.js`](../site/studio-shell.js) |
| Place on the map | Every page is a stop of one of the seven stations. The strip under the bar shows which one. | [`stops.js`](../site/stops.js) |
| Picture | Every stop has one picture of its own, and the picture starts with a question. It stands above the lab, and in a mission of the local Studio beside the choices. | [`scenes-learn.js`](../site/scenes-learn.js), [`scenes-home.js`](../site/scenes-home.js), [`scenes-labs.js`](../site/scenes-labs.js) |
| Next stop | Every page ends with the way to the next open stop. | [`studio-shell.js`](../site/studio-shell.js) |
| Look | One stylesheet has the colours, the type, the width and the shape of a picture. It loads last. | [`studio-look.css`](../site/studio-look.css) |

A page without a stop, a stop without a picture and a picture without a question do not get released.

## A good picture

1. **Ask first.** Two to four answers, one of them right, the wrong ones plausible. If an experienced engineer could defend a second answer, change the question. The picture opens after the guess. A learner may also skip the guess. Until then it shows the situation and nothing of the answer: no result, no verdict, and no colour, place, number of places or caption that belongs to it. The words above the picture do not answer its question either.
2. **Draw the mechanism.** Show the thing that moves, waits, breaks or gets lost. Do not decorate. If a part does not help to answer the question, leave it out.
3. **One picture, one idea.** Explain the answer in one to three short sentences, and claim no more than the data shows. The idea of the stop appears only after a guess, because it would give the answer away.
4. **Use the numbers of the project.** They come from the recorded evidence, from a simulation in this repository or from the same module that the page uses. Never type a result into a drawing. Teaching examples are allowed when they say so.
5. **Name the source.** Every picture says whether its numbers were recorded, computed, read from this browser, made up as an example or follow from a rule.
6. **Let the learner change something** wherever that shows the idea better than words: a slider, two designs side by side, another fault.
7. **Keep the scale.** A control never changes the scale of a chart. Otherwise different values look equal. If a scale has to grow, the chart names it.
8. **Never rely on colour alone.** A state always has a sign, a word or a shape as well.
9. **Tell it without the picture too.** The label of the drawing and the sentence below it carry the same content for people who do not see it. They follow every control. If the label would give the answer away before the guess, write another one as `covered`.
10. **Draw twice.** A scene gets a width of 640 or 330. The small drawing is a layout of its own and not a shrunken one.
11. **Keep picture and lab together.** If both offer the same choice, each follows the other: `fromLab` and `toLab` in a lesson, `lab` on the page of a lab. A lab may offer more choices than the picture can draw (`knows`), and it may keep its last choice by itself (`joins`). An answer leaves such a choice alone then, and the next choice in one of the two brings them together. The lab of a lesson, the result of a mission and the own try on the homepage belong to the same question. They open with the guess, and "Ask me again" covers them too. The text of a lesson and the labs on their own pages stay open.
12. **In a mission of the local Studio the run speaks first.** A new choice takes the picture back to its beginning. The run on the computer of the learner plays the picture and brings the report. Until then neither the picture nor one of its controls tells how the choice ends, and the picture never shows the end of another one.

## The missions of the local Studio

Each of the six missions has a page in [`web/`](../web), with the frame, the picture and the question of its stop on the public site. What it adds is the run: guess, choose, run the pipeline on your own computer, and see in the picture what it did.

- [`mission.js`](../web/mission.js) holds what the six pages share: tabs, picture, covered parts, the way of a choice into the run and back, late and failed runs. A page gives it its words, its picture, the address of its run, and how form and picture name the same choice.
- Parts with `data-lab` open with the guess, parts with `data-report` with a report. "Ask me again" closes both. The place of an old report stays empty until the next one, so that the form does not move away under the pointer.
- The pictures draw `/mission-fixtures.js`. The server computes it with the same pipeline, for every choice of every form. [`tests/test_missions.py`](../tests/test_missions.py) compares each case with the answer of its run.
- The bar, the strip and the map work here too. The map stands at `/map`, because the Studio opens with Purchase Replay. [`home.js`](../web/home.js) names the stops that run here, and next stop, question of the day and progress keep to them. The other stops have an arrow and lead to the public site, where the browser keeps another progress.

After a change to one of these pages run `python -m unittest discover -s tests -p browser_smoke.py` as well.

## Look

| Colour | Meaning |
|---|---|
| `--st-ok` green, ✓ | right, whole, done |
| `--st-wait` orange, clock | late, waiting, missing |
| `--st-stop` red, ✗ | wrong, lost, broken |
| `--st-twin` blue | the second thing in a comparison |
| `--st-rest` grey, dashed line | nothing here, not reached, not counted |
| `--st-sun` yellow | the thing to look at |
| `--st-plate` tint of the station | the place on the map, never the state of data |
| `--st-ok-ground`, `--st-wait-ground`, `--st-stop-ground` | the same three states behind dark words |

- Use these variables. Do not add a colour, a font, a radius or a shadow to a single page. Corners are `--st-corner` for a card, `--st-corner-small` for a thing inside it, and `--st-corner-round` for a bead. Older stylesheets still have their own, and `tests/test_design_rules.mjs` lists them. The list may only get shorter.
- A thing that is new, changed or gone wears `st-mark-ok`, `st-mark-wait` or `st-mark-stop`, and a right or wrong cell of a table wears `st-cell-ok` or `st-cell-stop`. The lab adds the sign or the word.
- Text has a contrast of at least 4.5:1. A button is at least 44 pixels high.
- Pages work at 1280, 390 and 320 pixels without a horizontal scroll bar, with the keyboard, offline after the first load, and with `prefers-reduced-motion`.
- Drawings stay readable in a high-contrast theme of the system.
- Words need room. A visitor may not have the font of your computer, and the words of a drawing do not wrap by themselves. The check gives them the width of DejaVu Sans and looks at every value of every control.
- Things move only after an action, for less than a second at a time, and never in a loop. They glide from the old place to the new one, so that the eye can follow. Only a small sign that a program is still running may repeat.
- No library, font, image or script from another server.

## Friendly and fun

- Speak to the learner. Short sentences, everyday words, one new term at a time.
- Everything is in each language that the bar offers, now English, German and Turkish: the frame, the pictures, and also the buttons, lists, results and labels of a lab. Names of tools, code, identifiers and the values behind a choice stay as they are.
- [`languages.js`](../site/languages.js) lists the languages, how each writes a number, and which ones the bar offers. A text has all its languages in one place: `t('Next', 'Weiter', 'Sonraki')`, English first and then the others in the order of that list.
- Fixed words of a lab carry their twins in `data-de` and `data-tr`, and an attribute has them beside it, as in `data-de-aria-label`. A lab writes all other words with `write()` from [`lab-words.js`](../site/lab-words.js), which keeps all languages. A change of the language then swaps the words and nothing else: what somebody has set up, the step of a run and the focus stay.
- What a program prints is no word of the lab. `report()` keeps the two apart, an error gets its languages from `fault()`, and [`runner-words.js`](../site/runner-words.js) has the twins of what the local server says. A table of data with English names says so with `lang="en"`.
- An English term may stand in brackets behind its translation, as in "Rückstand (Lag)" or "gecikme (lag)", because the learner will meet it in an interview.
- The list `ENGLISH` in [`stops.js`](../site/stops.js) names the labs that still speak English only. It may only get shorter.
- `evt-042`, the yellow bead, is curious before the guess, happy about a right one and surprised by a wrong one. It is the only mascot.
- A wrong guess costs nothing. The page explains the answer, and the question comes back on another day.
- Progress, the row of days and the question of the day invite the learner back. They stay in this browser. No account, no tracking, no pressure.

## Add a page or a picture

1. Add a stop to [`stops.js`](../site/stops.js): station, name and idea in each language, and the name of its scene.
2. Write the scene. It needs `id`, `source`, `ask`, `choices`, `right`, `start`, `draw` and `tell`. Take the shapes from [`scene-kit.js`](../site/scene-kit.js).
3. If the picture shows recorded numbers, collect them in [`scripts/pictures.py`](../scripts/pictures.py) under the name of the scene and set `recorded: true`.
4. Copy the frame from a page like [`streaming.html`](../site/streaming.html): `class="studio"`, the bar, the strip, `<div class="st-scene"></div>`, the next stop, `studio-shell.js`, `lab-scene.js`, and `studio-look.css` as the last stylesheet.
5. Write a walk through the lab in [`tests/languages_smoke.py`](../tests/languages_smoke.py). It uses each control once, and the test looks for English words on the page of every other language after every step.
6. Add the files to [`scripts/build_site.py`](../scripts/build_site.py), and to `ASSETS` in [`web/server.py`](../web/server.py) if the local Studio shows the page.
7. Run the checks:

   ```bash
   node --test tests/test_design_rules.mjs
   python -m unittest discover -s tests -p design_smoke.py
   python -m unittest discover -s tests -p languages_smoke.py
   ```

8. Then look at the page yourself: at 1280, 390 and 320 pixels, in each language, before and after the guess. Ask four questions. Does the closed picture keep the answer to itself? Do I see the answer without reading, once it is open? Would I guess wrong for a good reason? Do I want to open the next stop?

## Add a language

1. Describe the language in `LANGUAGES` in [`languages.js`](../site/languages.js): its name and how it writes numbers, money and a share. Give `t()` one more place at the end.
2. Add its code to `OFFERED`. The list in the bar then offers it, and a text without a twin shows the English one.
3. Run `node --test tests/test_design_rules.mjs`. One rule lists every text that lacks a twin, with file and line. It knows `t()`, `fault()`, objects like `{en: …, de: …}` and the fixed words of a page with `data-de`. Write texts until the list is empty.
4. Give the language three entries in [`tests/languages_smoke.py`](../tests/languages_smoke.py): in `TWINS` the words that look the same in English, in `POINT` how a number with an English point looks, and in `ENGLISH_ONLY` how a strip says that a lab is in English. Then run the walks. They name the English words that are left and the words without room.
5. Look at the pages. A long word may not fit into a drawing or a button.

## What the checks cannot see

They know whether a picture is there, fits the screen, speaks each language, gives its words room and draws the recorded numbers. They find an English word in a German lab and an English sentence on any other German page, but not a clumsy or wrong translation.
They do not know whether a picture is clear, whether a colour or a shape already hints at the answer, or whether the question is worth asking. That stays the job of whoever changes the page.

## Why it works this way

- What learners do with a picture matters more than what it shows. An overview of 24 experiments found that pictures helped mostly when learners had to predict, answer or build something. [Hundhausen, Douglas and Stasko, 2002](https://doi.org/10.1006/jvlc.2002.0237).
- Interesting additions that do not belong to the matter make learning worse. A review of 58 studies measured this effect of seductive details. [Sundararajan and Adesope, 2020](https://doi.org/10.1007/s10648-020-09522-4).
