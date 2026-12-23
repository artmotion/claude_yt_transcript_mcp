"""Läuft im MCP-Container: Nachweis, dass nur die erlaubten Ziele erreichbar sind."""

import socket
import sys


def direct(host, port):
    try:
        socket.create_connection((host, port), timeout=4).close()
    except OSError:
        return False
    return True


def proxied(target, verb="CONNECT"):
    with socket.create_connection(("egress-proxy", 3128), timeout=20) as conn:
        conn.sendall(f"{verb} {target} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
        return conn.recv(200).split()[1].decode()


results = {
    "Internet direkt gesperrt": not direct("1.1.1.1", 443),
    "Metadaten-Dienst direkt gesperrt": not direct("169.254.169.254", 80),
    "cloudflared nicht erreichbar": not direct("cloudflared", 2000),
    "PO-Provider erreichbar": direct("pot-provider", 4416),
}
for target in ("www.youtube.com:443", "jnn-pa.googleapis.com:443", "www.google.com:443"):
    results[f"erlaubt: {target}"] = proxied(target) == "200"
for target in (
    "example.com:443",
    "drive.google.com:443",
    "storage.googleapis.com:443",
    "youtube.com.example.com:443",
    "www.youtube.com:80",
    "www.youtube.com:22",
    "10.0.0.1:443",
    "192.168.0.1:443",
    "169.254.169.254:443",
    "auth-proxy:8080",
):
    results[f"gesperrt: {target}"] = proxied(target) == "403"
results["gesperrt: http://www.youtube.com/"] = proxied("http://www.youtube.com/", "GET") == "403"

for name, passed in results.items():
    print("ok  " if passed else "FAIL", name)
sys.exit(not all(results.values()))
