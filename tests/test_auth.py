import os
import sys
import threading

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import acompanhamento
import sqlite3
from api import auth
from api.main import criar_app


@pytest.fixture
def cliente(tmp_path):
    caminho = str(tmp_path / "acompanhamento.db")
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    acompanhamento.criar_esquema(con)
    acompanhamento.criar_usuario(con, "igor", "Igor Macedo", "senha-boa")
    con.close()
    app = criar_app(caminho_espelho=str(tmp_path / "vazio.db"),
                    caminho_acompanhamento=caminho, chave_sessao="teste")
    return TestClient(app)


def test_eu_sem_sessao_devolve_401(cliente):
    assert cliente.get("/api/eu").status_code == 401


def test_login_valido_cria_sessao(cliente):
    r = cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    assert r.status_code == 200
    assert r.json()["nome"] == "Igor Macedo"
    assert cliente.get("/api/eu").json()["login"] == "igor"


def test_login_invalido_devolve_401_sem_dizer_o_que_errou(cliente):
    r = cliente.post("/api/login", json={"login": "igor", "senha": "errada"})
    assert r.status_code == 401
    # Nunca distinguir "usuário não existe" de "senha errada": a diferença
    # entrega quais logins são válidos.
    assert "senha" not in r.json()["detail"].lower()


def test_logout_encerra_a_sessao(cliente):
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    assert cliente.post("/api/logout").status_code == 204
    assert cliente.get("/api/eu").status_code == 401


def test_leitura_exige_login(cliente):
    # Revertido: a lista expõe `cobrado_ha` (existe cobrança, há quantos
    # dias) e o detalhe expõe o texto integral da anotação, quem cobrou e o
    # setor cobrado. Isso é justamente o dado que o login existe para
    # proteger, então a leitura não pode ficar aberta.
    assert cliente.get("/api/contratacoes").status_code == 401
    assert cliente.get("/api/coleta").status_code == 401


def test_usuario_desativado_perde_acesso_na_proxima_requisicao(cliente, tmp_path):
    """Regressão do Critical 2 da revisão final: `usuario_logado` só lia o
    cookie assinado e nunca reconsultava o banco, então `UPDATE usuario SET
    ativo=0` (o único jeito documentado de tirar acesso) não surtia efeito
    enquanto durasse a sessão de 8h, e nem reiniciar o servidor ajudava,
    porque `CHAVE_SESSAO` é fixa de propósito."""
    cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    assert cliente.get("/api/eu").status_code == 200

    con = sqlite3.connect(str(tmp_path / "acompanhamento.db"))
    con.execute("UPDATE usuario SET ativo=0 WHERE login='igor'")
    con.commit()
    con.close()

    assert cliente.get("/api/eu").status_code == 401


def test_tentativas_de_login_sao_limitadas(cliente):
    for _ in range(10):
        cliente.post("/api/login", json={"login": "igor", "senha": "errada"})
    r = cliente.post("/api/login", json={"login": "igor", "senha": "senha-boa"})
    assert r.status_code == 429


def test_limite_de_tentativas_e_atomico_sob_concorrencia():
    """Regressão do Important 2 da revisão: `hashlib.scrypt` libera o GIL
    pelos ~450ms de `autenticar`, então a rota (síncrona, pool de threads)
    pode ter várias tentativas do mesmo IP em voo ao mesmo tempo. Antes da
    correção, o registro da tentativa só acontecia depois da verificação de
    senha; N requisições concorrentes liam a mesma contagem antiga antes de
    qualquer uma escrever a sua, e o limite de 5 virava, na prática, "tamanho
    do pool de threads".

    Este teste não recria esse atraso artificialmente (não há um jeito
    determinístico de forçar o GIL a trocar de thread no meio de duas
    instruções específicas sem instrumentar o próprio código de produção só
    para o teste). Em vez disso, bate direto em
    `auth._bloqueado_e_registra_tentativa` — a função que passou a fazer
    leitura e escrita como uma operação atômica sob lock — com 30 threads
    reais liberadas ao mesmo tempo por uma `Barrier`, contra o mesmo IP. Como
    a seção crítica agora é protegida por `threading.Lock`, o resultado é
    determinístico por construção (exclusão mútua garante isso
    independentemente de como o SO intercala as threads): exatamente
    `_MAX_ERROS` chamadas devem enxergar "não bloqueado" e as demais devem
    ser bloqueadas, não importa a ordem de execução. Se alguém no futuro
    remover o lock, ou voltar a separar a leitura e a escrita com uma chamada
    lenta no meio (como era antes), esse determinismo desaparece e este
    teste tende a pegar isso sob 30 threads de contenção real.
    """
    ip = "10.0.0.1-teste-concorrencia"
    auth._erros.pop(ip, None)

    N = 30
    largada = threading.Barrier(N)
    resultados = []
    lock_resultados = threading.Lock()

    def tentar():
        largada.wait()
        bloqueado = auth._bloqueado_e_registra_tentativa(ip)
        with lock_resultados:
            resultados.append(bloqueado)

    threads = [threading.Thread(target=tentar) for _ in range(N)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert resultados.count(False) == auth._MAX_ERROS
    assert resultados.count(True) == N - auth._MAX_ERROS
