"""Fixtures compartilhadas da suíte de testes (Postgres real, migrações aplicadas)."""

from decimal import Decimal

import pytest
from flask_migrate import upgrade
from sqlalchemy import text

from app import create_app
from config import TestConfig
from models.client import Client
from models.product import Product
from models.stock import Stock, stock_item
from models.user import User
from utils.accounts import ACCOUNT_CAIXA, DEFAULT_PRIVILEGES
from utils.extensions import db
from utils.jwt_manager import generate_token

DATA_TABLES = ("sold_items", "sells", "stock_item", "stock", "products", "suppliers", "clients", "users")


@pytest.fixture(scope="session")
def app():
    app = create_app(TestConfig)
    with app.app_context():
        upgrade()
        yield app
        db.session.remove()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def _clean_db(request):
    """Esvazia as tabelas de dados antes de cada teste que usa o banco (alembic_version fica)."""
    if "app" in request.fixturenames:
        request.getfixturevalue("app")
        db.session.rollback()
        db.session.execute(text(f"TRUNCATE {', '.join(DATA_TABLES)} RESTART IDENTITY CASCADE"))
        db.session.commit()
    yield
    if "app" in request.fixturenames:
        db.session.rollback()


@pytest.fixture
def make_user(app):
    counter = {"n": 0}

    def _make_user(account_type=ACCOUNT_CAIXA, privileges=None, profile=None):
        counter["n"] += 1
        if account_type == ACCOUNT_CAIXA:
            if privileges is None:
                privileges = dict(DEFAULT_PRIVILEGES[ACCOUNT_CAIXA])
            if profile is None:
                profile = {"register_number": "CX001", "operator_name": "Caixa Padrão"}
        user = User(
            email=f"user{counter['n']}@teste.com",
            account_type=account_type,
            privileges=privileges or {},
            profile=profile or {},
        )
        user.set_password("SenhaTeste123!")
        db.session.add(user)
        db.session.commit()
        return user

    return _make_user


@pytest.fixture
def auth_header(app):
    def _auth_header(user):
        return {"Authorization": f"Bearer {generate_token(user)}"}

    return _auth_header


@pytest.fixture
def make_stock(app):
    def _make_stock(name="Geral"):
        stock = Stock.query.filter_by(name=name).one_or_none()
        if stock is None:
            stock = Stock(name=name)
            db.session.add(stock)
            db.session.commit()
        return stock

    return _make_stock


@pytest.fixture
def make_product(app, make_stock):
    def _make_product(item, sale_value, category=None, geral_qty=10):
        product = Product(item=item, sale_value=Decimal(str(sale_value)), category=category)
        db.session.add(product)
        db.session.flush()
        if geral_qty is not None:
            geral = make_stock("Geral")
            db.session.execute(
                db.insert(stock_item).values(stock_id=geral.id, product_id=product.id, quantity=geral_qty)
            )
        db.session.commit()
        return product

    return _make_product


@pytest.fixture
def make_client(app):
    counter = {"n": 0}

    def _make_client(discounts=None, cpf=None):
        counter["n"] += 1
        c = Client(cpf=cpf or f"{counter['n']:011d}", name=f"Cliente {counter['n']}", discounts=discounts or {})
        db.session.add(c)
        db.session.commit()
        return c

    return _make_client
