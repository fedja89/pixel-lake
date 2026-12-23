# How the code works
The code has no comments. These are the things you cannot guess from it. All settings are in `shared/*.json`, where the
`_about` notes explain them.

## Picture and light

- The picture stores *slot* numbers such as `oak:L` (material and side), never colors. `Lighting.palette()` gives every slot
  its color for this moment. Sides: L left, R right, F flat, S shade, T lit top, D deep shade.
- Every slot exists 8 times: normal, reflected, reflected lighter, reflected darker, and the same 4 in shadow. Version `v`
  of a slot is `slot + v * slots.count`.
- `EMPTY` (-1) means "nothing painted here". Bare ground stays empty too, because it changes with the season: `ground`
  counts 1 plus the shadows on it, and `ground_z` is its row in the height map.
- `name~1` to `name~3` are hazier versions for the distance, `_snow` is the version under snow, `_early` and `_late` change
  color a week earlier or later.
- `EXTRA` are 60 rows of sky above row 0. The top `view_up` rows of the screen come from there, the rest only shows in
  the lake. All positions in `scene.json` count from row 0.

## Order of painting (`Scene`)

- `_paint` once, `_arrange` when the season changes the landscape, `_dress` every day (snow), `_compose` when light or clouds
  move, `_water` a few times per second, `_trees` when they sway, `picture` every frame (everything that lives or falls).

## Time and chance

- `seconds` only drives movement and must count from the start of the program, because very large numbers overflow the
  random generator. `hour` and `day` drive light and season.
- `hash01(x, y, seed)` always gives the same number for the same input, so nothing has to be stored. The bare numbers in the
  code (400, 613, ...) are seeds. Every event needs its own: lake 400-449, leaves 5xx, birds 530-549, fisherman 550-599,
  weather 600-649, fireworks 820-822, rain and snow 700-719, lightning 720-729, battleship 800-809, wormhole 900-902.
- `Scene.clock` is the real day and hour while the tray menu holds the season or the time. The weather follows it, otherwise
  it would stand still too. With a fixed time of day the battleship only comes when called.
- The fisherman, the weather and the battleship do remember their state. When the clock jumps, they skip ahead.

## Holidays

- `Season.festive` comes from `holidays` in `seasons.json` and is part of `season.stage`. `_paint_home` paints the cabin area twice, plain
  and festive, and `_arrange` picks one. `scene.year.celebrate("off")` switches them off.
- `fireworks.py`: the first 10 minutes of 1 and 14 January by the real clock, or one minute when called, only in the dark. Bursts must swell
  and fade slowly, for people who are sensitive to flashes.
- `Weather.flurry` is snow without a closed sky. It only exists in natural weather, during the holidays and in the cold. It snows about
  half of the time, usually for some hours.

## Smooth transition (`transition.py`)

- While the seasons pass, a few days and nights go by as well: about 5 for a whole year, each 4.5 seconds long, ending at the chosen time.
  Never make them much shorter, day and night would start to flicker. Changing only the time takes up to 8 seconds.
- Fluid at 25 pictures per second: while `Scene.unhurried` is set, a new state of leaves, snow and water (`_arrange`) is prepared in a
  thread and swapped in when ready, a moment late. Without it, `_place_ready` waits, so jumps are always exact. `_arrange` must therefore
  not change anything outside itself. Shadows are always calculated at the same time as the sky.
- Always forwards. Only a way back of less than 4% (two weeks, or one hour) is a direct jump. Falling asleep or pausing ends it at the goal.

## In the browser (`web/`)

- The page runs the same scene code with Pyodide. `director.py` turns the choices into day, hour and transition, and `choices.py` holds their
  names. Desktop and page share both.
- Browsers have no threads for Python, so `web/lake.py` replaces `Preparation` and `Steps` of `tools.py` before the scene is loaded.
  `_arrange` is a generator: every `yield` is a place where the page may draw a picture in between. The desktop runs it in one go.
- `helper.js` runs a second Python that calculates `_arrange` and sends the result over. Things both sides already have (`shared` in
  `web/lake.py`) are sent as names only. If no answer comes within 3 seconds, the page calculates it itself.
- `valley.py` stores the result of `_paint_valley` while building. Without `valley.npz` the page paints the forest itself, 6 seconds slower.
- `Scene.shadows_wait` lets the shadows move in larger steps during a season change. It is 0 on the desktop.
- `python.js`, `worker.js` and `helper.js` are module workers, because Pyodide needs that.

## Careful

- `desktop_window.py`: keep `sdl_window` in a variable until the end, otherwise pygame 2.6.1 crashes (`phase0-findings.md`).
- `SDL_FRAMEBUFFER_ACCELERATION="0"` saves 130 MB and more than half of the CPU time. `set_allow_screensaver(True)` is needed,
  otherwise pygame keeps the screen from locking.
- The service has no internet access. `AF_NETLINK` must stay allowed, because GTK opens images in a small sandbox that needs it.
  Without it the tick marks in the tray menu are missing.
- The program waits up to 15 seconds for `nemo-desktop` at the start, because Nemo may give up if our window is there first.
- Real sun times come from `sun.py` (system time zone). Without `begin_year` the scene uses the built-in times.
- Lightning must stay one soft glow, at least 20 seconds apart, for people who are sensitive to flashes.
