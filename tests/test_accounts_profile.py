"""register_number como texto no cadastro de caixa e no histórico de vendas."""

import pytest

from models.user import User

ACCOUNTS = "/bratz/accounts"


@pytest.fixture
def admin(make_user, auth_header):
    return auth_header(make_user(account_type="ADMIN", privileges={"ALL": True}))


def criar_caixa(http, admin, register_number, email="caixa@teste.com", operator_name="Operador"):
    return http.post(
        ACCOUNTS,
        json={
            "email": email,
            "password": "SenhaTeste123!",
            "account_type": "CAIXA",
            "profile": {"register_number": register_number, "operator_name": operator_name},
        },
        headers=admin,
    )


@pytest.mark.parametrize("enviado,gravado", [(7, "7"), ("CX099", "CX099"), ("  CX100  ", "CX100")])
def test_register_number_aceito_e_gravado_como_texto(client, admin, enviado, gravado):
    r = criar_caixa(client, admin, enviado)
    assert r.status_code == 201, r.get_json()
    assert User.query.filter_by(email="caixa@teste.com").one().profile["register_number"] == gravado


@pytest.mark.parametrize("enviado", [7, "CX099"])
def test_caixa_criado_pela_api_acessa_o_proprio_historico(client, admin, enviado):
    assert criar_caixa(client, admin, enviado).status_code == 201
    login = client.post("/bratz/auth/login", json={"email": "caixa@teste.com", "password": "SenhaTeste123!"})
    assert login.status_code == 200, login.get_json()
    token = login.get_json()["data"]["token"]
    r = client.get(
        f"/bratz/finances/specific/{enviado}/sells",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200, r.get_json()


@pytest.mark.parametrize("enviado", ["", "   ", "x" * 51])
def test_register_number_invalido_da_400(client, admin, enviado):
    r = criar_caixa(client, admin, enviado)
    assert r.status_code == 400
    assert User.query.filter_by(email="caixa@teste.com").first() is None


def test_register_number_duplicado_entre_inteiro_e_texto(client, admin):
    assert criar_caixa(client, admin, 7).status_code == 201
    r = criar_caixa(client, admin, "7", email="outro@teste.com")
    assert r.status_code == 400
    assert "já está em uso" in r.get_json()["message"]


def test_atualizar_perfil_com_o_proprio_register_number_nao_da_duplicado(client, admin):
    assert criar_caixa(client, admin, "CX555").status_code == 201
    user = User.query.filter_by(email="caixa@teste.com").one()
    r = client.patch(
        f"{ACCOUNTS}/{user.id}/profile",
        json={"register_number": "CX555", "operator_name": "Novo Nome"},
        headers=admin,
    )
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["data"]["profile"]["operator_name"] == "Novo Nome"


def test_atualizar_perfil_com_register_number_de_outro_caixa_da_400(client, admin):
    assert criar_caixa(client, admin, "CX1").status_code == 201
    assert criar_caixa(client, admin, "CX2", email="outro@teste.com").status_code == 201
    user = User.query.filter_by(email="outro@teste.com").one()
    r = client.patch(
        f"{ACCOUNTS}/{user.id}/profile",
        json={"register_number": "CX1", "operator_name": "X"},
        headers=admin,
    )
    assert r.status_code == 400
