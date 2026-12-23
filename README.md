# yt_transcript_mcp

MCP-Server: YouTube-URL rein, vollständiges Transkript raus. In der Originalsprache des Videos, nur Deutsch und Englisch.

```
Claude -> Cloudflare Tunnel -> auth-proxy (OAuth 2.1) -> yt-transcript-mcp
                                                          |-> pot-provider (PO-Token)
                                                          |-> egress-proxy (Squid) -> YouTube, Gemini
```

| Tool | Zweck |
|---|---|
| `get_transcript` | Transkript als `text`, `segments` oder `srt`, seitenweise über `next_cursor` |
| `list_transcript_tracks` | Vorhandene Untertitelspuren und erkannte Originalsprache |
| `get_video_info` | Titel, Kanal, Dauer, Datum, Kapitel, Beschreibung |

Quelle ist zuerst die Untertitelspur von YouTube (manuell vor automatisch, nie übersetzt). Gibt es keine und ist ein Gemini-Key gesetzt, transkribiert Gemini das öffentliche Video. Solche Antworten tragen `verbatim: false`.

## Einrichtung (Windows, Docker Desktop)

In PowerShell oder cmd, einmalig:

1. Repo holen, der Ordnername entspricht dem Compose-Projekt:
   ```
   cd /d D:\projects\claude_code
   git clone https://github.com/artmotion/claude_yt_transcript_mcp mcp_yt_transcript
   cd mcp_yt_transcript
   copy .env.example .env
   ```
   (In PowerShell `cd` ohne `/d`.)
2. Tunnel anlegen, `yt.example.com` durch den eigenen Hostnamen ersetzen:
   ```
   cloudflared tunnel login
   cloudflared tunnel create mcp_yt_transcript
   cloudflared tunnel route dns mcp_yt_transcript yt.example.com
   ```
3. Die beim `create` genannte Datei `<UUID>.json` als `cloudflared\credentials.json` in dieses Projekt kopieren.
4. `.env` ausfüllen: `PUBLIC_HOST`, `TUNNEL_ID` (die UUID), `PROXY_PASSWORD` (mindestens 32 zufällige Zeichen) und optional `GEMINI_API_KEY`.
5. `_build.bat` starten. Später genügt `_start.bat`.

Prüfen: `curl.exe -i https://<PUBLIC_HOST>/mcp` muss `401` liefern, `/health` muss `404` liefern.

### In Claude einbinden

- claude.ai: Einstellungen, Connectors, eigenen Connector hinzufügen, URL `https://<PUBLIC_HOST>/mcp`. Beim Verbinden das `PROXY_PASSWORD` eingeben.
- Claude Code: `claude mcp add --transport http yt-transcript https://<PUBLIC_HOST>/mcp`, danach `/mcp` zum Anmelden.

## Betrieb

- **Update:** Dependabot-PR mergen, `git pull`, `_build.bat`. Liefert YouTube plötzlich nur noch `bot_check` oder `upstream_error`, ist fast immer ein neues yt-dlp nötig.
- **Protokolle:** `docker compose logs egress-proxy` zeigt jede ausgehende Verbindung, auch abgelehnte (`TCP_DENIED`). `docker compose logs yt-transcript-mcp` zeigt, warum ein Abruf scheitert.
- **Sicherung:** `.env`, `cloudflared\credentials.json` und `data\proxy`. `data\cache` ist entbehrlich.
- **Alle Zugänge widerrufen:** Stack stoppen, `data\proxy` leeren, starten, in Claude neu verbinden.

Der Stand des Security-Audits samt Restrisiken steht in [docs/security_audit.md](docs/security_audit.md).

## Entwicklung

```
uv sync
uv run pytest
uv run ruff check .
```

Die CI baut zusätzlich alle Images, durchläuft den OAuth-Ablauf, prüft die Egress-Sperre und scannt auf Schwachstellen.
