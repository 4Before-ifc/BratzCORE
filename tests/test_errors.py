from app import create_app
from config import TestConfig


def test_erro_inesperado_responde_500_generico(app):
    # App próprio: o da sessão já atendeu requisições e não aceita rotas novas.
    boom_app = create_app(TestConfig)

    @boom_app.route("/bratz/_boom")
    def boom():
        raise RuntimeError("segredo-interno")

    r = boom_app.test_client().get("/bratz/_boom")
    assert r.status_code == 500
    assert r.get_json() == {"status": "error", "message": "Erro interno do servidor."}
    assert b"segredo-interno" not in r.data


def test_http_500_usa_mensagem_generica(app):
    from werkzeug.exceptions import InternalServerError

    boom_app = create_app(TestConfig)

    @boom_app.route("/bratz/_abort")
    def abort_500():
        raise InternalServerError(description="detalhe-interno")

    r = boom_app.test_client().get("/bratz/_abort")
    assert r.status_code == 500
    assert r.get_json() == {"status": "error", "message": "Erro interno do servidor."}


def test_cpf_duplicado_responde_409(client, make_user, auth_header):
    owner = make_user(account_type="OWNER", privileges={"ALL": True})
    body = {"cpf": "12345678900", "name": "Ana"}
    assert client.post("/bratz/clients", json=body, headers=auth_header(owner)).status_code == 201
    r = client.post("/bratz/clients", json=body, headers=auth_header(owner))
    assert r.status_code == 409


def test_cpf_duplicado_por_corrida_responde_409(client, make_user, auth_header, monkeypatch):
    """Se a checagem prévia não pegar (corrida), o IntegrityError do banco vira 409, e não 500."""
    from models.client import Client

    owner = make_user(account_type="OWNER", privileges={"ALL": True})
    body = {"cpf": "12345678900", "name": "Ana"}
    assert client.post("/bratz/clients", json=body, headers=auth_header(owner)).status_code == 201

    class _QueryVazia:
        def filter_by(self, **_):
            return self

        def first(self):
            return None

    monkeypatch.setattr(Client, "query", _QueryVazia())
    r = client.post("/bratz/clients", json=body, headers=auth_header(owner))
    assert r.status_code == 409
    assert r.get_json()["status"] == "error"
    assert "CPF" in r.get_json()["message"]


def _venda_gravada(client_id=None, product=None):
    from decimal import Decimal

    from models.finances import ItemSold, Sell
    from utils.extensions import db

    sell = Sell(
        id="00000000-0000-4000-8000-000000000001",
        id_caixa="CX001",
        operator="Caixa Padrão",
        total_value=Decimal("1.00"),
        payment_method="Pix",
        client_id=client_id,
    )
    db.session.add(sell)
    if product is not None:
        db.session.add(
            ItemSold(
                sell_id=sell.id,
                product_id=product.id,
                product_name=product.item,
                quantity=1,
                unit_value=Decimal("1.00"),
                total_value=Decimal("1.00"),
            )
        )
    db.session.commit()


def test_excluir_produto_com_vendas_responde_409(client, make_user, auth_header, make_product):
    owner = make_user(account_type="OWNER", privileges={"ALL": True})
    produto = make_product("Shampoo", "12.99")
    _venda_gravada(product=produto)
    r = client.delete(f"/bratz/products/{produto.id}", headers=auth_header(owner))
    assert r.status_code == 409
    assert "psycopg" not in r.get_json()["message"]
