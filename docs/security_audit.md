# Security-Audit

Stand 2026-12-23, geprüft wurden Code, Abhängigkeiten, Images, OAuth-Ablauf und Egress. Offen ist alles, was erst im echten Betrieb geht, siehe unten.

## Ergebnis

| Bereich | Prüfung | Ergebnis |
|---|---|---|
| Eigener Code | ruff (inkl. Security-Regeln), bandit, semgrep (Python, OWASP Top 10, Dockerfile) | keine Funde |
| Python-Pakete | `pip-audit` auf `uv.lock`, nur Wheels mit Hash | keine bekannten Schwachstellen |
| PO-Provider | `npm audit` | Upstream-Lockfile hatte 12 Funde (5 high), mit eigenem Lockfile behoben |
| Auth-Proxy | `govulncheck` im Build | 6 Funde in `golang.org/x/net` behoben, 3 in `go-jose` begründet ausgenommen |
| cloudflared | Trivy | 2026.12.1 hatte 5 high, 2026.12.2 behebt sie |
| Images | Trivy, HIGH/CRITICAL mit verfügbarem Fix | bricht die CI ab |
| Secrets | gitleaks über die gesamte Historie | keine Funde |
| OAuth | `tests/smoke/oauth_flow.py` gegen den laufenden Stack | bestanden, inkl. Negativtests |
| Egress | `tests/smoke/egress.py` im MCP-Container | bestanden |

## Source-Review

**mcp-auth-proxy** (v2.11.5, `54220d9`): PKCE S256 ist Pflicht, Codes gelten einmal, Refresh-Token rotieren mit Erkennung von Wiederverwendung. Tokens sind RS256-signiert und an Aussteller und Audience gebunden, das Token wird nicht an den MCP-Server weitergereicht. Weiterleitungen nach dem Login werden geprüft, http-Callbacks sind nur für localhost erlaubt.

**bgutil-ytdlp-pot-provider** (2.0.2, `26475e9`): Lädt BotGuard-JavaScript von Google und führt es per `new Function` im Node-Prozess aus. Deshalb läuft er ohne Secrets, ohne Volumes, schreibgeschützt und nur mit Egress über Squid.

**Begründete Ausnahme `go-jose` v3** (GO-2026-6810, -6812, -6813, nur Absturz, kein Fix verfügbar): Der Proxy lehnt `request`-Objekte ab, bevor er sie parst, `client_assertion` weist der Token-Endpunkt ab, und `/.idp/introspect` sperrt der Tunnel. Jeder andere Fund bricht den Build ab (`containers/auth_proxy/check_vulns.sh`).

## Schutzmaßnahmen

- yt-dlp bekommt nie die eingegebene URL, sondern eine aus der geprüften Video-ID neu gebaute. Kein SSRF.
- yt-dlp läuft je Abruf in einem eigenen Prozess mit Timeout und ohne den Gemini-Key in der Umgebung.
- Fünf getrennte Netze. MCP-Server und PO-Provider erreichen weder Internet noch Heimnetz direkt, der Auth-Proxy hat gar keinen Internetzugang.
- Squid erlaubt nur `.youtube.com`, `www.google.com`, `jnn-pa.googleapis.com` und `generativelanguage.googleapis.com`. Breite Freigaben wie `.googleapis.com` fehlen bewusst: Darüber ließen sich Daten in fremden Cloud-Speicher schieben.
- Alle Container laufen ohne Root, ohne Capabilities, schreibgeschützt, mit Speicher- und Prozesslimit.
- Der Tunnel lässt nur `/mcp` und die nötigen OAuth-Pfade durch.
- Transkripte und Metadaten stehen in einem als fremd gekennzeichneten Block mit zufälliger Marke.

## Restrisiken

1. **Passwort-Login ohne Bremse.** Der Auth-Proxy begrenzt Rateversuche nicht. Gegenmittel: mindestens 32 zufällige Zeichen und zusätzlich eine Cloudflare-Regel (Security, WAF, Rate limiting rules) auf `/.auth/login` und `/.idp/register`.
2. **Access-Token gilt 24 Stunden**, Refresh-Token 30 Tage. Beides ist im Auth-Proxy fest eingebaut. Widerruf: `data/proxy` leeren.
3. **Offene Client-Registrierung.** Jeder kann einen Client mit beliebiger https-Callback-URL anmelden, eine Allowlist bietet der Proxy nicht. Ohne Passwort nützt das nichts, aber: Freigaben nur bestätigen, wenn man sie selbst gestartet hat, und auf der Freigabeseite das Ziel prüfen.
4. **Erlaubte Domains als Kanal.** Über YouTube oder die Gemini-API könnte ein übernommener Container theoretisch weiterhin Daten nach außen geben.
5. **Prompt-Injection.** Die Kennzeichnung hilft, verhindert aber nicht sicher, dass ein Modell Text aus einem Video als Anweisung liest.
6. **Ungeprüftes Binary.** Das npm-Paket `canvas` lädt beim Bauen eine fertige Bibliothek von GitHub ohne Hash. Sie landet nur im isolierten PO-Provider.
7. **Gemini Free Tier.** Google darf Anfragen zur Produktverbesserung nutzen. Übertragen wird nur die URL öffentlicher Videos samt festem Prompt.

## Noch offen, nur im Betrieb prüfbar

- [ ] Untertitel-Abruf über den Heimanschluss (GitHub-IPs sperrt YouTube)
- [ ] Gemini-Fallback mit echtem Key, vor allem die Zeitstempel bei Videos über 20 Minuten
- [ ] Anmeldung aus claude.ai und Claude Code über den echten Tunnel
- [ ] Von außen: `/` und `/health` liefern 404, `/mcp` liefert 401
