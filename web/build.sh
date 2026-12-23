#!/bin/bash
set -euo pipefail
web=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
site=$web/site
rm -rf "$site"
mkdir -p "$site"
cp "$web"/{index.html,style.css,page.js,wormhole.js,worker.js,python.js,helper.js,dust.bin} "$site"
cp -r "$web/pyodide" "$web/../desktop/pixel_lake/icon.svg" "$site"
valley=$(mktemp -d)
trap 'rm -rf "$valley"' EXIT
python3 "$web/valley.py" "$web" "$web/../desktop" "$valley/valley.npz"
python3 - "$web" "$site" "$valley/valley.npz" <<'END'
import json
import runpy
import sys
import zipfile
from pathlib import Path

web, site = Path(sys.argv[1]), Path(sys.argv[2])
project = web.parent
files = {web / "lake.py": "lake.py", web / "valley.py": "valley.py", Path(sys.argv[3]): "valley.npz",
         web / "zone.tab": "usr/share/zoneinfo/zone.tab"}
for folder, kinds in (("desktop/pixel_lake", "*.py"), ("shared", "*.json"), ("web/astral", "*")):
    for file in (project / folder).glob(kinds):
        if file.is_file():
            files[file] = f"{folder.removeprefix('web/')}/{file.name}"
with zipfile.ZipFile(site / "lake.zip", "w", zipfile.ZIP_DEFLATED) as archive:
    for file in sorted(files):
        archive.write(file, files[file])

names = runpy.run_path(str(project / "desktop/pixel_lake/choices.py"))
wormhole = json.loads((project / "shared/scene.json").read_text(encoding="utf-8"))["wormhole"]
page = {"choices": names["CHOICES"], "calls": names["CALLS"], "wormhole": wormhole}
(site / "page.json").write_text(json.dumps(page), encoding="utf-8")
END
echo "The page is in $site"
