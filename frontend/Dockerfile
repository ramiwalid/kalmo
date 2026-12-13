FROM node:24-slim AS build
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Next.js fixes the /api proxy address at build time.
ARG NEXT_PUBLIC_API_URL=http://backend:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL STANDALONE=1 NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:24-slim
WORKDIR /srv
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node /srv/.next/standalone ./
COPY --from=build --chown=node /srv/.next/static ./.next/static
COPY --from=build --chown=node /srv/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
