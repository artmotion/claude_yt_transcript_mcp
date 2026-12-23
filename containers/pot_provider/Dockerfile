# PO-Token-Provider (Brainicism/bgutil-ytdlp-pot-provider), Eigenbau auf Debian trixie.
# Führt fremdes BotGuard-JavaScript von Google aus: keine Secrets, keine Volumes.
# Version muss zum Python-Plugin bgutil-ytdlp-pot-provider in uv.lock passen.
FROM docker.io/library/node:25-trixie-slim@sha256:aabbe39553d15ede8a97cc60c9e1a97034ff772afcf696ea42b94e7f5f2ec71b AS source
# 2.0.2, voller Commit-Hash = Inhalt durch Git geprüft
ADD https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git#26475e9d3665b972c4aeb83b4dbaafcf64b88438:server /src

FROM source AS deps
# Eigenes Lockfile: wie Upstream, aber mit behobenen Schwachstellen (npm audit).
COPY package.json package-lock.json /src/
WORKDIR /src
RUN npm ci --omit=dev --no-audit --no-fund

FROM source AS build
COPY package.json package-lock.json /src/
WORKDIR /src
RUN npm ci --ignore-scripts --no-audit --no-fund && npx --no-install tsc

FROM docker.io/library/node:25-trixie-slim@sha256:aabbe39553d15ede8a97cc60c9e1a97034ff772afcf696ea42b94e7f5f2ec71b
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/* /usr/local/lib/node_modules /opt/yarn* \
           /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /usr/local/bin/yarn*
WORKDIR /app
COPY --from=deps /src/node_modules ./node_modules
COPY --from=deps /src/package.json ./
COPY --from=build /src/build ./build
ENV NODE_ENV=production
USER 10001
EXPOSE 4416
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:4416/ping').then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"]
ENTRYPOINT ["node", "build/main.js", "--host", "0.0.0.0"]
