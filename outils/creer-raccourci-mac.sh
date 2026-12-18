#!/bin/bash
# Crée l'application « Wiki Click.app » (un raccourci à double-cliquer) pour lancer le jeu sur ce Mac.
#
# Utilisation :  bash outils/creer-raccourci-mac.sh [dossier de destination]
#                (par défaut : le Bureau)
#
# L'application lance le serveur du jeu (server.py) s'il ne tourne pas déjà, puis ouvre le jeu
# dans le navigateur. Elle fonctionne même si l'hébergeur en ligne (Render) est en panne.
set -euo pipefail

JEU="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${1:-$HOME/Desktop}"
APP="$DEST/Wiki Click.app"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "Dossier du jeu : $JEU"

# 1) L'icône (.icns) à partir du dessin de outils/icone.swift
swiftc -O "$JEU/outils/icone.swift" -o "$TMP/icone"
mkdir "$TMP/AppIcon.iconset"
for sz in 16 32 128 256 512; do
  "$TMP/icone" mac "$sz" "$TMP/AppIcon.iconset/icon_${sz}x${sz}.png"
  "$TMP/icone" mac "$((sz * 2))" "$TMP/AppIcon.iconset/icon_${sz}x${sz}@2x.png"
done
iconutil -c icns "$TMP/AppIcon.iconset" -o "$TMP/AppIcon.icns"

# 2) La structure de l'application
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$TMP/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>             <string>Wiki Click</string>
  <key>CFBundleDisplayName</key>      <string>Wiki Click</string>
  <key>CFBundleIdentifier</key>       <string>local.wikiclick.lanceur</string>
  <key>CFBundleExecutable</key>       <string>WikiClick</string>
  <key>CFBundleIconFile</key>         <string>AppIcon</string>
  <key>CFBundlePackageType</key>      <string>APPL</string>
  <key>CFBundleVersion</key>          <string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSUIElement</key>              <true/>
</dict>
</plist>
PLIST

# 3) Le lanceur lui-même
cat > "$APP/Contents/MacOS/WikiClick" <<LANCEUR
#!/bin/bash
# Lanceur Wiki Click (généré par outils/creer-raccourci-mac.sh)
JEU="$JEU"
LANCEUR
cat >> "$APP/Contents/MacOS/WikiClick" <<'LANCEUR'
PY=/usr/bin/python3
LOG="$HOME/Library/Logs/WikiClick-serveur.log"

alerte() { osascript -e "display alert \"Wiki Click\" message \"$1\" as warning" >/dev/null 2>&1; }

# Le serveur tourne déjà ? (il choisit un port entre 8080 et 8099)
for port in $(seq 8080 8099); do
  if curl -s --max-time 0.3 "http://localhost:$port/api/ping" | grep -q '"ok"'; then
    open "http://localhost:$port/"
    exit 0
  fi
done

if [ ! -f "$JEU/server.py" ]; then
  alerte "Le dossier du jeu est introuvable : $JEU. Recrée le raccourci avec outils/creer-raccourci-mac.sh."
  exit 1
fi

# Sinon on le lance en arrière-plan, puis on attend qu'il affiche son adresse
cd "$JEU"
nohup "$PY" -u server.py 8080 > "$LOG" 2>&1 &
disown
URL=""
for i in $(seq 1 50); do
  URL=$(grep -o 'http://localhost:[0-9]*' "$LOG" 2>/dev/null | head -1)
  [ -n "$URL" ] && break
  sleep 0.2
done
if [ -z "$URL" ]; then
  alerte "Le serveur du jeu n'a pas démarré. Détails dans $LOG"
  exit 1
fi

open "$URL/"
LAN=$(grep -o 'http://[0-9][0-9.]*:[0-9]*' "$LOG" | head -1)
if [ -n "$LAN" ]; then
  osascript -e "display notification \"Pour jouer à plusieurs (même Wi-Fi) : $LAN\" with title \"Wiki Click est lancé\"" >/dev/null 2>&1
fi
LANCEUR
chmod +x "$APP/Contents/MacOS/WikiClick"

# Prévient le Finder que l'icône a changé
touch "$APP"
echo "Application créée : $APP"
