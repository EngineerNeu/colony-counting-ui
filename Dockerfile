FROM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY src ./src
COPY vite.config.js jsconfig.json ./
RUN npm run build

FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements-web.txt ./
RUN python3 -m venv .venv && .venv/bin/pip install --no-cache-dir -r requirements-web.txt
COPY --from=frontend /app/build ./build
COPY --from=frontend /app/node_modules ./node_modules
COPY package.json inference.py model_management.py quality_checks.py report.py clinical_report.py model_admin.py web_bridge.py ./
COPY src/lib/reports/fields.json ./src/lib/reports/fields.json
RUN mkdir -p models/onnx && chown -R node:node /app
USER node
ENV HOST=0.0.0.0 PORT=3000 BODY_SIZE_LIMIT=21M
EXPOSE 3000
HEALTHCHECK --interval=30s CMD node -e "fetch('http://127.0.0.1:3000').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "build"]
