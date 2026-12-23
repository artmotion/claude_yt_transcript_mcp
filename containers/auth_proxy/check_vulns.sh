#!/bin/sh
# Bricht den Build ab, wenn govulncheck eine erreichbare Schwachstelle findet, die nicht
# unten begründet ist.
#
# go-jose v3, kein Fix verfügbar, nur Absturz (DoS): GO-2026-6810, -6812, -6813.
# Hier nicht auslösbar: fosite lehnt "request"-Objekte ab, bevor es sie parst, weil alle
# Clients vom Typ DefaultClient sind. "client_assertion" weist der Token-Endpunkt ab, und
# /.idp/introspect lässt der Tunnel nicht durch (cloudflared/config.yml).
set -u
accepted='GO-2026-6810|GO-2026-6812|GO-2026-6813'

go run golang.org/x/vuln/cmd/govulncheck@v1.10.0 ./... > /tmp/report.txt 2>&1
status=$?
case $status in
  0) exit 0 ;;
  1) grep -q '^Your code is affected' /tmp/report.txt || { cat /tmp/report.txt; exit 1; } ;;
  *) cat /tmp/report.txt; exit 1 ;;
esac
found=$(sed -n 's/^Vulnerability #[0-9]*: //p' /tmp/report.txt)
[ -n "$found" ] || { cat /tmp/report.txt; exit 1; }
new=$(echo "$found" | grep -vxE "$accepted")
if [ -n "$new" ]; then
  cat /tmp/report.txt
  echo "Neue Schwachstellen: $new"
  exit 1
fi
echo "Nur begründete Ausnahmen: $found"
