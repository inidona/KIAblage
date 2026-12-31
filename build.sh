#!/bin/sh
# Baut dist/KIAblage-<Version>.spk. Aufruf: ./build.sh <Ordner mit den Wheels aus requirements.txt>
set -e
cd "$(dirname "$0")"
WHEELS=$1; VERSION=0.7.25-0055
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/app/lib" "$T/spk" dist
cp -r src/ki_ablage "$T/app/lib/"
for w in "$WHEELS"/*.whl; do "${PYTHON:-python3}" -m zipfile -e "$w" "$T/app/lib"; done
"${PYTHON:-python3}" tools/noexecstack.py "$T/app/lib"
cp -r spk/ui "$T/app/ui"
find "$T/app" -name __pycache__ -prune -exec rm -rf {} +
chmod -R u=rwX,go=rX "$T/app"
tar --owner=0 --group=0 --format=ustar -C "$T/app" -czf "$T/spk/package.tgz" lib ui
cp -r spk/scripts spk/conf "$T/spk/"
chmod 755 "$T/spk/scripts" "$T/spk/scripts/"*
cp spk/ui/images/icon_64.png "$T/spk/PACKAGE_ICON.PNG"
cp spk/ui/images/icon_256.png "$T/spk/PACKAGE_ICON_256.PNG"
cat > "$T/spk/INFO" <<I
package="KIAblage"
version="$VERSION"
os_min_ver="7.0-40000"
displayname="KI-Ablage"
description="Klassifiziert, labelt und sortiert Dokumente in Synology Drive automatisch mit Claude Haiku."
arch="x86_64"
maintainer="Andreas Mueller (inidona)"
dsmuidir="ui"
dsmappname="KIAblage.AppInstance"
install_dep_packages="SynologyDrive"
thirdparty="yes"
extractsize="$(du -sk "$T/app" | cut -f1)"
checksum="$(md5sum "$T/spk/package.tgz" | cut -d' ' -f1)"
I
tar --owner=0 --group=0 --format=ustar -C "$T/spk" -cf "dist/KIAblage-$VERSION.spk" INFO package.tgz scripts conf PACKAGE_ICON.PNG PACKAGE_ICON_256.PNG
ls -l dist
