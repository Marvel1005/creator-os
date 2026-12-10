FROM node:20-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM node:20-alpine AS runner

WORKDIR /app
ENV NODE_ENV=production
ENV API_PROXY_TARGET=http://api:8000
COPY --from=builder /app ./

EXPOSE 3000

CMD ["npm", "run", "start"]
