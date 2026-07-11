# Use official Node.js image as base
FROM node:20-alpine AS builder
# Set working directory
WORKDIR /app
# Install dependencies
ARG NEXT_PUBLIC_API_BASE_URL
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}
COPY package.json package-lock.json ./
RUN npm config set registry https://registry.npmjs.org \
 && npm config set fetch-retries 5 \
 && npm config set fetch-retry-maxtimeout 120000 \
 && npm config set fetch-timeout 120000 \
 && npm install --legacy-peer-deps --no-audit --no-fund
# Copy source code
COPY . .
# Build Next.js app
RUN npm run build
# Production image
FROM node:20-alpine AS runner
WORKDIR /app
# Copy built files and production dependencies
ARG NEXT_PUBLIC_API_BASE_URL
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/package.json ./package.json
COPY --from=builder /app/package-lock.json ./package-lock.json
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/next.config.mjs ./next.config.mjs
COPY --from=builder /app/postcss.config.mjs ./postcss.config.mjs
COPY --from=builder /app/tailwind.config.ts ./tailwind.config.ts
COPY --from=builder /app/app ./app
COPY --from=builder /app/components ./components
COPY --from=builder /app/services ./services
COPY --from=builder /app/store ./store
COPY --from=builder /app/styles ./styles
COPY --from=builder /app/hooks ./hooks
COPY --from=builder /app/lib ./lib
# Expose port
EXPOSE 3000
# Start Next.js app
CMD ["npm", "start"]