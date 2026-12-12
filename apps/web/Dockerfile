FROM node:20-alpine AS builder

WORKDIR /app
ENV NEXT_OUTPUT_STANDALONE=true
# Next.js bakes rewrite destinations at build time; the runtime ENV alone is too late.
ENV API_PROXY_TARGET=http://api:8000

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM node:20-alpine AS runner

WORKDIR /app
ENV NODE_ENV=production
ENV HOSTNAME=0.0.0.0
ENV PORT=3000
ENV API_PROXY_TARGET=http://api:8000

COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

EXPOSE 3000

CMD ["node", "server.js"]
