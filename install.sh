#!/data/data/com.termux/files/usr/bin/bash
# Stall-Tafel – Einrichtung auf dem Android-Tablet (Termux)
set -e
echo ""
echo "=== Stall-Tafel wird eingerichtet – bitte warten ==="
pkg update -y >/dev/null 2>&1 || true
pkg install -y python >/dev/null
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/stall-tafel.sh" <<'EOS'
#!/data/data/com.termux/files/usr/bin/sh
# startet die Stall-Tafel automatisch nach jedem Einschalten des Tablets
termux-wake-lock
cd "$HOME/stall-tafel"
while true; do
  python server.py >> "$HOME/stall-tafel/log.txt" 2>&1
  sleep 5   # falls etwas abstürzt: nach 5 Sekunden neu starten
done
EOS
chmod +x "$HOME/.termux/boot/stall-tafel.sh"
pkill -f "boot/stall-tafel.sh" 2>/dev/null || true
pkill -f "python server.py" 2>/dev/null || true
sleep 1
nohup "$HOME/.termux/boot/stall-tafel.sh" >/dev/null 2>&1 &
sleep 3
echo ""
if curl -s http://localhost:8080/api/data >/dev/null 2>&1 || python -c "import urllib.request;urllib.request.urlopen('http://localhost:8080/api/data')" 2>/dev/null; then
  echo "✓ FERTIG! Die Stall-Tafel läuft."
else
  echo "Die Stall-Tafel startet gerade … in 1 Minute im Browser prüfen."
fi
IP=$(ip -4 addr show wlan0 2>/dev/null | grep -o 'inet [0-9.]*' | cut -d' ' -f2)
echo ""
echo "Auf diesem Tablet:   http://localhost:8080/?kiosk"
[ -n "$IP" ] && echo "Vom Mac/PC im WLAN: http://$IP:8080"
echo ""
