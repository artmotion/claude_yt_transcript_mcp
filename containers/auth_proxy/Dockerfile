# OAuth 2.1 Gateway (sigbit/mcp-auth-proxy), Eigenbau auf Debian trixie.
FROM docker.io/library/golang:1.27-trixie@sha256:9e90ede802d84ae4c908cea5ebd9751386bd5c925d94e51c45b38844341e4e50 AS build
# v2.11.5, voller Commit-Hash = Inhalt durch Git geprüft
ADD https://github.com/sigbit/mcp-auth-proxy.git#54220d9811390a37f65104d2372a228cdb7b3fe2 /src
WORKDIR /src
ENV CGO_ENABLED=0 GOTOOLCHAIN=local
# v2.11.5 zieht golang.org/x/net mit sechs bekannten Schwachstellen. Sobald ein neues
# Release das selbst behebt, kann diese Zeile weg.
# Alle Module werden gegen go.sum bzw. die Go-Checksummen-Datenbank geprüft.
RUN go get golang.org/x/net@v0.64.0 && go mod tidy && go mod verify
RUN go build -trimpath -ldflags "-w -s" -o /out/mcp-auth-proxy .
# CGO nur für die Tests: sie prüfen auch SQLite, das wir nicht verwenden.
RUN CGO_ENABLED=1 go test ./pkg/auth/... ./pkg/idp/... ./pkg/proxy/... ./pkg/repository/... > /tmp/test.txt 2>&1 || { grep -A5 -e "--- FAIL" /tmp/test.txt; exit 1; }
COPY check_vulns.sh /tmp/check_vulns.sh
RUN sh /tmp/check_vulns.sh

FROM docker.io/library/debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir /data && chown 10001 /data
COPY --from=build /out/mcp-auth-proxy /usr/local/bin/mcp-auth-proxy
ENV DATA_PATH=/data LISTEN=:8080 NO_AUTO_TLS=true
USER 10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/8080 && printf 'GET /healthz HTTP/1.0\\r\\n\\r\\n' >&3 && grep -q '\"ok\"' <&3"]
ENTRYPOINT ["mcp-auth-proxy"]
