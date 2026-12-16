# Núcleo: el programa Popepo-Bet. La misma imagen sirve para la API y para las tareas programadas (ver infra/docker-compose.yml).
FROM python:3.14-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 APUESTAS_VAR_DIR=/app/var
COPY pyproject.toml README.md LICENSE alembic.ini ./
COPY src ./src
COPY migrations ./migrations
# Editable: el código se lee de /app/src y las migraciones encuentran su carpeta
RUN pip install --no-cache-dir -e . \
 && useradd --create-home nucleo && mkdir -p var && chown -R nucleo var
USER nucleo
EXPOSE 8084
CMD ["sh", "-c", "alembic upgrade head && exec apuestas api --host 0.0.0.0 --port 8084"]
