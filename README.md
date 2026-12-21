# 📦 BratzCORE – O núcleo do seu mercado

API desenvolvida para a disciplina de Desenvolvimento Web III; O coração do seu mercado está conosco. Use já o sistema Bratz e automatize seu serviço.

## 📄 Documentação da API

- [`docs/contrato-venda.md`](docs/contrato-venda.md): contrato do registro de venda (fonte de verdade dos valores calculados no servidor).
- [`docs/openapi.yaml`](docs/openapi.yaml): especificação OpenAPI 3.1 do login e dos endpoints usados pelo BratzCAIXA.

## 🧱 Estrutura do projeto:
```bash
BratzCORE/
├── .github/workflows/      # CI: lint, testes e build da imagem Docker
├── docker/                 # Entrypoint da imagem e script de criação do banco de testes
├── docs/                   # Contrato da venda e especificação OpenAPI
├── migrations/             # Scripts de migração do banco de dados (Alembic)
├── models/                 # Modelos de dados (tabelas) com SQLAlchemy
│   ├── __init__.py
│   ├── client.py
│   ├── finances.py
│   ├── product.py
│   ├── stock.py
│   ├── supplier.py
│   └── user.py
├── routes/                 # Endpoints da API (Blueprints)
│   ├── __init__.py
│   ├── accounts.py
│   ├── auth.py
│   ├── clients.py
│   ├── finances.py
│   ├── products.py
│   ├── stocks.py
│   └── suppliers.py
├── services/               # Regras de negócio fora das rotas
│   ├── __init__.py
│   └── sales.py            # Registro de venda (contrato-venda.md)
├── tests/                  # Suíte pytest (roda contra Postgres real)
├── utils/                  # Utilidades (autenticação, respostas, erros, dinheiro etc.)
│   ├── __init__.py
│   ├── accounts.py
│   ├── auth.py
│   ├── db.py
│   ├── error_handling.py
│   ├── extensions.py
│   ├── jwt_manager.py
│   ├── money.py
│   └── responses.py
├── .env.example            # Modelo do .env (o .env NÃO é versionado)
├── app.py                  # Ponto de entrada da aplicação (Application Factory)
├── config.py               # Configurações (Config e TestConfig)
├── docker-compose.yml      # Postgres + API
├── Dockerfile              # Imagem da API (gunicorn)
├── pyproject.toml          # Configuração do ruff e do pytest
├── requirements.txt        # Dependências da aplicação (versões fixadas)
├── requirements-dev.txt    # Dependências de desenvolvimento (pytest, ruff...)
└── seeder.py               # Popula o banco com dados de teste (idempotente)
```

## ⚙️ Configuração
A API **se recusa a subir** sem `SECRET_KEY`, `JWT_SECRET_KEY` e `DATABASE_URL`. Copie o modelo e preencha os segredos:
```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"  # gere um valor para cada chave
```
O modo de depuração fica desligado; para ligá-lo no servidor de desenvolvimento, use `FLASK_DEBUG=1`.

## 🐳 Rodando com Docker
Requer Docker com o plugin `compose`.
```bash
cp .env.example .env            # preencha SECRET_KEY e JWT_SECRET_KEY
docker compose up -d --build    # sobe o Postgres e a API (as migrações rodam ao subir)
docker compose run --rm api python seeder.py   # opcional: dados de teste
```
A API fica em `http://localhost:5000/bratz`. No compose, o `DATABASE_URL` do `.env` é substituído pelo endereço do serviço `db`.
Se a porta 5432 do seu computador já estiver em uso, defina `POSTGRES_PORT` (ex.: `POSTGRES_PORT=55432`) no `.env`.

Usuários criados pelo seeder: `owner@market.com` / `StrongPass123!` e `caixa01@market.com` / `CaixaPass123!`.

## 🛠️ Rodando sem Docker
1. Clone o repositório
```bash
git clone https://github.com/4Before-ifc/BratzCORE.git
cd BratzCORE
```

2. Crie e ative o venv (Python 3.12)
```bash
python -m venv .venv
.venv\Scripts\activate     # Windows
source .venv/bin/activate  # Linux/macOS
```

3. Instale as dependências
```bash
pip install -r requirements.txt
```

4. Tenha um PostgreSQL 16 rodando (local, NeonDB ou só o banco do compose com `docker compose up -d db`) e aponte o `DATABASE_URL` do `.env` para ele.

5. Aplique as migrações, popule (opcional) e inicie:
```bash
flask --app app:create_app db upgrade
python seeder.py
python app.py
```

## 🧪 Testes
Os testes rodam contra um Postgres de verdade (banco `bratz_test`, criado automaticamente pelo compose), com as migrações aplicadas.
```bash
pip install -r requirements-dev.txt
docker compose up -d db
pytest -v
ruff check . && ruff format --check .
```
Para usar outro banco, defina `TEST_DATABASE_URL` (padrão: `postgresql+psycopg://bratz:bratz@localhost:5432/bratz_test`).

## 🗺️ Mapa de requisições

Todas as rotas são prefixadas com `/bratz`.

### Autenticação (`/auth`)
- `POST - /bratz/auth/register`: Registra um novo usuário básico.
- `POST - /bratz/auth/login`: Realiza login e obtém um token JWT.

### Contas de Usuário (`/accounts`)
- `GET    - /bratz/accounts`: Lista todas as contas de usuário.
- `POST   - /bratz/accounts`: Cria uma nova conta de usuário (requer privilégio).
- `GET    - /bratz/accounts/<id>`: Busca os dados de uma conta específica.
- `PATCH  - /bratz/accounts/<id>/profile`: Atualiza o perfil de uma conta.
- `PATCH  - /bratz/accounts/<id>/privileges`: Atualiza privilégios de uma conta do tipo `CUSTOM`.
- `DELETE - /bratz/accounts/<id>`: Deleta uma conta.

### Clientes (`/clients`)
- `GET    - /bratz/clients`: Lista ou busca por clientes.
- `POST   - /bratz/clients`: Cria um novo cliente.
- `GET    - /bratz/clients/<id>`: Busca um cliente específico.
- `PUT    - /bratz/clients/<id>`: Atualiza os dados de um cliente.
- `DELETE - /bratz/clients/<id>`: Deleta um cliente.
- `GET    - /bratz/clients/<id>/discounts`: Lista os descontos de um cliente.
- `POST   - /bratz/clients/<id>/discounts`: Adiciona ou atualiza um desconto para um cliente.
- `DELETE - /bratz/clients/<id>/discounts/<category>`: Remove um desconto específico de um cliente.

### Produtos (`/products`)
- `GET    - /bratz/products`: Lista ou busca produtos (com estoque e paginação).
- `POST   - /bratz/products`: Cria um novo produto.
- `GET    - /bratz/products/<id>`: Busca um produto específico (com estoque).
- `PUT    - /bratz/products/<id>`: Atualiza os dados de um produto.
- `DELETE - /bratz/products/<id>`: Deleta um produto.
- `GET    - /bratz/products/reports/low-stock`: Gera relatório de produtos com estoque baixo.
- `GET    - /bratz/products/reports/expiring`: Gera relatório de produtos próximos do vencimento.

### Fornecedores (`/suppliers`)
- `GET    - /bratz/suppliers`: Lista todos os fornecedores.
- `POST   - /bratz/suppliers`: Cria um novo fornecedor.
- `GET    - /bratz/suppliers/<id>`: Busca um fornecedor específico.
- `PUT    - /bratz/suppliers/<id>`: Atualiza os dados de um fornecedor.
- `DELETE - /bratz/suppliers/<id>`: Deleta um fornecedor.
- `GET    - /bratz/suppliers/<id>/products`: Lista todos os produtos de um fornecedor.

### Estoques (`/stocks`)
- `GET    - /bratz/stocks`: Lista todos os locais de armazenamento.
- `POST   - /bratz/stocks`: Cria um novo local de armazenamento.
- `GET    - /bratz/stocks/<id>`: Busca um local de armazenamento específico.
- `PUT    - /bratz/stocks/<id>`: Atualiza os dados de um local de armazenamento.
- `DELETE - /bratz/stocks/<id>`: Deleta um local de armazenamento.
- `GET    - /bratz/stocks/<id>/products`: Lista os produtos e suas quantidades em um estoque.
- `POST   - /bratz/stocks/<id>/products/<product_id>`: Adiciona ou incrementa um produto em um estoque.
- `PATCH  - /bratz/stocks/<id>/products/<product_id>/quantity`: Define a quantidade exata de um produto em um estoque.

### Finanças (`/finances`)
- `POST   - /bratz/finances/register-sell`: Registra uma nova venda (valores calculados no servidor; veja o [contrato](docs/contrato-venda.md)).
- `GET    - /bratz/finances/sells`: Lista o histórico de todas as vendas (admin).
- `GET    - /bratz/finances/specific/<cashier_id>/sells`: Lista o histórico de vendas de um caixa.
- `GET    - /bratz/finances/summary/daily`: Retorna um resumo financeiro consolidado para um dia.
- `GET    - /bratz/finances/summary/monthly`: Retorna um resumo financeiro consolidado para um mês.
- `GET    - /bratz/finances/reports/profit-margin`: Gera um relatório de margem de lucro em um período.
- `GET    - /bratz/finances/reports/sales-flow`: Retorna o faturamento diário em um período (para gráficos).
- `GET    - /bratz/finances/reports/payment-methods`: Agrupa o faturamento por método de pagamento.
- `GET    - /bratz/finances/reports/sales-by-category`: *(A Fazer)* Rankeia as categorias de produtos por faturamento.
- `GET    - /bratz/finances/reports/sales-by-operator`: *(A Fazer)* Mostra o desempenho de vendas por operador.
- `GET    - /bratz/finances/reports/top-clients`: *(A Fazer)* Lista os clientes que mais compraram.
- `POST   - /bratz/finances/entries`: *(A Fazer)* Registra uma nova despesa ou outra receita.

---

## 📜 Licença
[MIT](LICENSE) © 2025 4Before
