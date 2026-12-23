# OAuth 2.1 Gateway (sigbit/mcp-auth-proxy), Eigenbau auf Debian trixie.
FROM docker.io/library/golang:1.27-trixie@sha256:9e90ede802d84ae4c908cea5ebd9751386bd5c925d94e51c45b38844341e4e50 AS build
# v2.11.5, voller Commit-Hash = Inhalt durch Git geprüft
ADD https://github.com/sigbit/mcp-auth-proxy.git#54220d9811390a37f65104d2372a228cdb7b3fe2 /src
WORKDIR /src
# go.sum plus Go-Checksummen-Datenbank prüfen alle Module.
ENV CGO_ENABLED=0 GOTOOLCHAIN=local GOFLAGS=-mod=readonly
RUN go mod download && go mod verify
RUN go build -trimpath -ldflags "-w -s" -o /out/mcp-auth-proxy .
# Bricht ab, wenn eine bekannte Schwachstelle im Code wirklich erreichbar ist.
RUN go run golang.org/x/vuln/cmd/govulncheck@v1.10.0 ./...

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
