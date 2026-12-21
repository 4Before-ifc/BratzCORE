"""
Módulo de Configuração da Aplicação Flask
-----------------------------------------
Este arquivo centraliza a configuração da aplicação. Ele utiliza a biblioteca
python-dotenv para carregar variáveis de ambiente de um arquivo .env,
permitindo uma separação segura entre o código e os segredos da aplicação
(como chaves de API e strings de conexão de banco de dados).

Não há valores padrão para os segredos: se `SECRET_KEY`, `JWT_SECRET_KEY` ou
`DATABASE_URL` faltarem, `create_app` se recusa a subir (fora do modo de teste).
"""

import os

from dotenv import load_dotenv

# Carrega as variáveis de ambiente do arquivo .env localizado na raiz do projeto.
# Isso torna as variáveis definidas no .env acessíveis através de os.getenv().
load_dotenv()


def normalize_db_url(url: str | None) -> str | None:
    """
    Normaliza a string de conexão para o dialeto `postgresql+psycopg://` (psycopg v3).

    - `postgres://` (alias curto) vira `postgresql://`;
    - `postgresql://` ganha o driver `+psycopg`, já que o SQLAlchemy usaria o psycopg2 por padrão.
    """
    if not url or not url.startswith("postgres"):
        return url
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


class Config:
    """
    Classe de configuração que contém todas as variáveis utilizadas pelo Flask e suas extensões.
    """

    # Chave secreta usada pelo Flask para assinar dados, como cookies de sessão.
    SECRET_KEY = os.getenv("SECRET_KEY")

    # Chave secreta usada pela biblioteca PyJWT para assinar os tokens de acesso.
    # É uma boa prática que esta chave seja diferente da SECRET_KEY principal do Flask.
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

    # Desativa o sistema de eventos do SQLAlchemy, que não é necessário para a aplicação.
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # String de conexão lida do ambiente e normalizada para o driver psycopg (v3).
    SQLALCHEMY_DATABASE_URI = normalize_db_url(os.getenv("DATABASE_URL"))

    TESTING = False


class TestConfig(Config):
    """Configuração da suíte de testes: segredos fixos e banco `bratz_test`."""

    TESTING = True
    SECRET_KEY = "test-secret-key"
    JWT_SECRET_KEY = "test-jwt-secret-key-com-32-bytes-ou-mais"
    SQLALCHEMY_DATABASE_URI = normalize_db_url(
        os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://bratz:bratz@localhost:5432/bratz_test")
    )
