# Frontend image (decisions.md D-035): build the React app with Node, then serve the static files with nginx.
# Build context is frontend/ (see docker-compose.yml).

# --- stage 1: build ---
FROM node:24-alpine AS build
WORKDIR /app

# Install dependencies first: this layer is cached until package*.json changes. `npm ci` installs exactly
# what package-lock.json says.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
# Vite bakes VITE_* variables into the JavaScript at build time, so the API URL is a build argument.
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run lint && npm run build

# --- stage 2: serve ---
# nginx-unprivileged runs as a non-root user and listens on 8080.
FROM nginxinc/nginx-unprivileged:stable-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
