#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
project=$(dirname "$here")
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"

put() {
    install -D -m "$1" "$2" "$root/$3"
}

put 644 "$project/desktop/wallpaper.py" usr/share/pixel-lake/desktop/wallpaper.py
for file in "$project"/desktop/pixel_lake/*.{py,svg}; do
    put 644 "$file" "usr/share/pixel-lake/desktop/pixel_lake/${file##*/}"
done
for file in "$project"/shared/*.json; do
    put 644 "$file" "usr/share/pixel-lake/shared/${file##*/}"
done
put 755 "$here/pixel-lake" usr/bin/pixel-lake
put 644 "$here/pixel-lake.service" usr/lib/systemd/user/pixel-lake.service
put 644 "$here/pixel-lake.desktop" usr/share/applications/pixel-lake.desktop
put 644 "$here/pixel-lake.gschema.override" usr/share/glib-2.0/schemas/20_pixel-lake.gschema.override
put 644 "$project/desktop/pixel_lake/icon.svg" usr/share/icons/hicolor/scalable/apps/pixel-lake.svg
put 644 "$here/copyright" usr/share/doc/pixel-lake/copyright

(cd "$root" && find usr -type f -print0 | sort -z | xargs -0 md5sum) > "$root/md5sums"
put 644 "$root/md5sums" DEBIAN/md5sums
rm "$root/md5sums"
put 755 "$here/postinst" DEBIAN/postinst
put 755 "$here/prerm" DEBIAN/prerm
put 644 "$here/control" DEBIAN/control
echo "Installed-Size: $(du -sk "$root/usr" | cut -f1)" >> "$root/DEBIAN/control"

version=$(sed -n 's/^Version: //p' "$here/control")
dpkg-deb --root-owner-group --build "$root" "$here/pixel-lake_${version}_all.deb"
