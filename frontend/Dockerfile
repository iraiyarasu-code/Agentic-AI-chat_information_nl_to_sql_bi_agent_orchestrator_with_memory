# Frontend Dockerfile (multi-stage)

# Builder stage
FROM node:18-alpine AS builder
WORKDIR /app

# Copy manifest first for better caching
COPY package.json /app/package.json
# Skip lockfile copy if not present; npm ci will fallback to npm install

# Install deps
RUN npm ci || npm install

# Copy source and build
COPY index.html /app/index.html
COPY src /app/src
COPY public /app/public
RUN npm run build

# Production stage
FROM node:18-alpine AS production
WORKDIR /app

# Copy build artifacts
COPY --from=builder /app/dist /app/dist

# Lightweight static server
RUN npm install -g serve

EXPOSE 3000
CMD ["serve", "-s", "dist", "-l", "3000"]
