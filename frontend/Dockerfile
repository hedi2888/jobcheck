# syntax=docker/dockerfile:1
# Interface JobCheck — image multi-stage (séance 7) : build Node, puis fichiers statiques servis par Nginx.

# ---------- Étape 1 : build Vite (TypeScript strict) ----------
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# ---------- Étape 2 : Nginx seul (pas de Node, pas de node_modules dans l'image finale) ----------
FROM nginx:1.27-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=5s --retries=3 CMD wget -qO /dev/null http://127.0.0.1/ || exit 1
