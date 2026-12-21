# Contribuindo com o BratzCORE

## Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Python 3.12
pip install -r requirements-dev.txt
cp .env.example .env                                 # preencha SECRET_KEY e JWT_SECRET_KEY
docker compose up -d db                              # Postgres 16 (cria também o banco bratz_test)
flask --app app:create_app db upgrade
python seeder.py                                     # opcional
python app.py
```

Ou suba tudo com `docker compose up -d --build` (veja o README).

## Antes de abrir um PR

```bash
ruff check . && ruff format --check .
pytest -v
```

- Os testes rodam contra o Postgres do compose (`TEST_DATABASE_URL` muda o banco).
- Mudou o esquema do banco? Gere uma migração com `flask --app app:create_app db migrate -m "descrição"` e revise o arquivo gerado.
- Mudou um endpoint usado pelo BratzCAIXA? Atualize `docs/openapi.yaml` (e `docs/contrato-venda.md`, se for a venda).
- Dinheiro é `Numeric(10, 2)` no banco e número no JSON (use `utils/money.py`).

## Padrão de commit

Uma linha, em português, no padrão conventional commits, sem corpo:

```
tipo(core): descrição curta
```

Tipos comuns: `feat`, `fix`, `chore`, `docs`, `test`, `refactor`. Ex.: `fix(core): venda recusa item repetido`.
