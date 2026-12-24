# CodeViva on a server for several teachers. How to start it is in the README.

FROM node:22-slim AS page
WORKDIR /page
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build


FROM python:3.12-slim
RUN apt-get update \
    && apt-get install --yes --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /codeviva/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/codeviva ./codeviva
COPY --from=page /page/dist /codeviva/frontend/dist

# It reads what strangers have written, so it does not get to be root.
RUN useradd --create-home viva && mkdir /data && chown viva /data
USER viva

# The vivas and the marks. Without a volume here they are gone with the container.
VOLUME /data
ENV CODEVIVA_DATABASE=/data/codeviva.db CODEVIVA_HOST=0.0.0.0 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "-m", "codeviva"]
