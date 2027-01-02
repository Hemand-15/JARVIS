#!/data/data/com.termux/files/usr/bin/bash
# Installs JARVIS on an Android phone inside Termux. Run once:  bash install_termux.sh
set -e
cd "$(dirname "$0")"
echo "== JARVIS phone setup =="
pkg update -y
pkg install -y python python-pillow termux-api
pip install pypdf || echo "(pypdf is optional; PDF reading will be off)"
termux-setup-storage || true      # asks you to allow access to the phone's files

[ -f .env ] || cp .env.example .env
grep -q '^JARVIS_MODE=' .env || echo 'JARVIS_MODE=phone' >> .env

# A "JARVIS" shortcut for the Termux:Widget home-screen widget, and autostart for Termux:Boot.
mkdir -p ~/.shortcuts ~/.termux/boot
HERE="$(pwd)"
cat > ~/.shortcuts/JARVIS <<SH
#!/data/data/com.termux/files/usr/bin/bash
cd "$HERE" && exec python serve.py
SH
cat > ~/.termux/boot/jarvis <<SH
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock
cd "$HERE" && mkdir -p data && nohup python serve.py --no-open > data/serve.log 2>&1 &
SH
chmod +x ~/.shortcuts/JARVIS ~/.termux/boot/jarvis

cat <<'DONE'

All set. Start JARVIS with:   python serve.py
Then in Chrome, open the menu and choose "Add to Home screen". That is the JARVIS app icon.
Open the last tab (Files, keys and memory) and paste the free Gemini key from aistudio.google.com/apikey.

Allow these when Android asks (Settings > Apps > Termux:API > Permissions):
Contacts, Phone, SMS, Location, Camera, Microphone, Notifications. Allow only what you want JARVIS to use.
Also set Termux to "Unrestricted" battery use so Android doesn't stop JARVIS in the background.
DONE
