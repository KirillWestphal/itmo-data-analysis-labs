#!/bin/sh
# Подготовка Superset при запуске контейнера: схема метаданных, администратор, роли.
set -e
superset db upgrade
superset fab create-admin --username "$ADMIN_USER" --firstname Admin --lastname Local \
    --email admin@localhost --password "$ADMIN_PASSWORD" || true
superset init
exec /usr/bin/run-server.sh
