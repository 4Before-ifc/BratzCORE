#!/bin/sh
# Aplica as migrações e sobe a API com gunicorn.
# Com argumentos (ex.: `docker compose run --rm api python seeder.py`), roda o comando no lugar do gunicorn.
set -e

flask --app app:create_app db upgrade

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

exec gunicorn -b 0.0.0.0:5000 "app:create_app()"
