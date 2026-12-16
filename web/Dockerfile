# Panel web. La dirección del gateway queda fija al compilar: la usa el navegador, no el contenedor.
FROM node:24-slim AS compilar
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_TELEMETRY_DISABLED=1
RUN npm run build && npm prune --omit=dev

FROM node:24-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=compilar --chown=node /app ./
USER node
EXPOSE 8090
CMD ["npx", "next", "start", "--hostname", "0.0.0.0", "--port", "8090"]
