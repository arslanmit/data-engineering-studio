"""The files that the pages of the studio share. The public build and the local Studio both read this list."""

# The bar, the map, the frame of the pictures and the look. Every page needs them. See docs/DESIGN.md.
LOOK = ("studio-look.css", "studio-shell.js", "home.js", "languages.js", "studio-state.js", "stops.js", "stop-art.js", "scene-kit.js")
# The pictures themselves.
SCENES = ("scenes-learn.js", "scenes-home.js", "scenes-labs.js")
# The labs load their picture with lab-scene.js and write their words with lab-words.js. Some pictures draw the numbers of pictures.json, see scripts/pictures.py.
LABS = ("lab-scene.js", "lab-words.js", "scenes-labs.js", "flow-model.js", "lakehouse-batches.js", "sizing.js")
