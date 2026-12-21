"""
Ponto de Entrada Principal da Aplicação (Application Factory)
--------------------------------------------------------------
Este módulo é o coração da API Bratz. Ele contém a "Application Factory",
um padrão de design do Flask que permite a criação de múltiplas instâncias
da aplicação com diferentes configurações, o que é essencial para testes e
escalabilidade.

A função `create_app` é responsável por:
1. Instanciar o objeto principal do Flask.
2. Carregar as configurações a partir do `config.py`.
3. Inicializar as extensões (como SQLAlchemy e Migrate).
4. Registrar todos os Blueprints (módulos de rotas) da aplicação.
5. Anexar os manipuladores de erro centralizados.
"""

import os

from flask import Flask
from flask_cors import CORS

from config import Config
from routes import accounts_bp, auth_bp, clients_bp, finances_bp, products_bp, stocks_bp, suppliers_bp
from utils.error_handling import register_error_handlers
from utils.extensions import db, migrate

# Uma lista centralizada de todos os blueprints da aplicação.
# Facilita o registro em massa e a organização.
ALL_BLUEPRINTS = [accounts_bp, products_bp, clients_bp, finances_bp, auth_bp, stocks_bp, suppliers_bp]

REQUIRED_SETTINGS = {
    "SECRET_KEY": "SECRET_KEY",
    "JWT_SECRET_KEY": "JWT_SECRET_KEY",
    "SQLALCHEMY_DATABASE_URI": "DATABASE_URL",
}


def _check_required_settings(app: Flask) -> None:
    """Recusa subir sem os segredos e o banco, exceto no modo de teste."""
    if app.config.get("TESTING"):
        return
    missing = [env for key, env in REQUIRED_SETTINGS.items() if not app.config.get(key)]
    if missing:
        raise RuntimeError(f"Variáveis de ambiente obrigatórias ausentes: {', '.join(missing)}")


def create_app(config_class: type = Config) -> Flask:
    """
    Cria e configura uma instância da aplicação Flask.

    Esta função segue o padrão Application Factory, o que permite criar
    a aplicação dinamicamente, facilitando testes e diferentes configurações
    de implantação.

    Args:
        config_class: a classe de configuração (padrão `Config`; os testes usam `TestConfig`).

    Returns:
        Flask: A instância da aplicação Flask configurada e pronta para rodar.

    Raises:
        RuntimeError: se faltar alguma variável de ambiente obrigatória fora do modo de teste.
    """
    # Cria a instância principal da aplicação
    app = Flask(__name__)

    # Carrega as configurações a partir da classe recebida (Config por padrão)
    app.config.from_object(config_class)
    _check_required_settings(app)

    # Inicializa as extensões, vinculando-as à instância da aplicação
    db.init_app(app)
    migrate.init_app(app, db)

    # Libera o acesso de outras origens (CORS) para que o BratzCAIXA rodando no
    # navegador (Flutter Web) consiga chamar a API. A autenticação é feita por
    # token no cabeçalho Authorization, sem cookies, então liberar qualquer
    # origem não expõe sessões. Apps desktop/mobile não são afetados pelo CORS.
    CORS(app, resources={r"/bratz/*": {"origins": "*"}})

    # Registra todos os blueprints definidos na lista ALL_BLUEPRINTS
    # O url_prefix garante que todas as rotas destes módulos comecem com /bratz
    for blueprint in ALL_BLUEPRINTS:
        app.register_blueprint(blueprint, url_prefix="/bratz")

    # Anexa os manipuladores de erro customizados à aplicação
    register_error_handlers(app)

    return app


# Este bloco só é executado quando o script é chamado diretamente (ex: `python app.py`)
# Não é executado quando a aplicação é servida por um servidor de produção como Gunicorn.
if __name__ == "__main__":
    app = create_app()
    # Inicia o servidor de desenvolvimento; o modo de depuração só liga com FLASK_DEBUG=1
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
