# The lake in the browser

`bash web/build.sh` puts the page together in `web/site/`. To look at it:

```
python3 -m http.server --bind 127.0.0.1 --directory web/site 8000
```

Then open http://127.0.0.1:8000. The scene itself is the same Python code as on the desktop.

`wormhole.js` draws the flight at the start in JavaScript, because Python is still loading then. It does the same as `wormhole.py`, with
the dust from `dust.bin`: the two clouds of `wormhole.py` at half size, a value is byte / 32 - 4.

`build.sh` also paints the forest in advance (`valley.py`), so the page doesn't have to. This needs numpy on the computer that builds it.

Two workers run Python: `worker.js` draws the pictures. `helper.js` prepares the next steps of the leaves, snow and ice during a season
change and hands them over. If the helper is missing, `worker.js` prepares them itself.

Included from others, unchanged:

| Folder | What | Licence |
|---|---|---|
| `pyodide/` | [Pyodide](https://pyodide.org) 314.0.8, Python for the browser | MPL 2.0 |
| `pyodide/` | [numpy](https://numpy.org) 2.4.6, built by Pyodide | BSD |
| `astral/` | The sun times of [astral](https://github.com/sffjunkie/astral) 3.2, four of its files | Apache 2.0 |
| `zone.tab` | Places of the time zones, from the [tz database](https://www.iana.org/time-zones), with older names added | Public domain |
