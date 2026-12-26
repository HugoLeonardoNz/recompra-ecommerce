import numpy as np
import pytest

from pipeline import modelo as M
from pipeline.ingestao import FonteMudou, conferir

VERDADE = M.BGNBD(r=0.7, alfa=9.0, a=0.6, b=2.5)


def _simular(p: M.BGNBD, clientes: int, T: float, extra: float, semente: int):
    """Gera clientes pelas próprias premissas do modelo: ritmo sorteado, chance de sair a cada recompra."""
    rng = np.random.default_rng(semente)
    ritmo, sai = rng.gamma(p.r, 1 / p.alfa, clientes), rng.beta(p.a, p.b, clientes)
    x, tx, futuro = np.zeros(clientes), np.zeros(clientes), np.zeros(clientes)
    for i in range(clientes):
        t = 0.0
        while True:
            t += rng.exponential(1 / ritmo[i])
            if t > T + extra:
                break
            if t <= T:
                x[i] += 1
                tx[i] = t
            else:
                futuro[i] += 1
            if rng.random() < sai[i]:
                break
    return x, tx, np.full(clientes, T), futuro


def test_recupera_o_comportamento_de_clientes_simulados():
    x, tx, T, futuro = _simular(VERDADE, 12_000, 60, 26, 1)
    p = M.ajustar_bgnbd(x, tx, T)
    assert p.r / p.alfa == pytest.approx(VERDADE.r / VERDADE.alfa, rel=0.1)
    assert p.a / (p.a + p.b) == pytest.approx(VERDADE.a / (VERDADE.a + VERDADE.b), rel=0.15)
    assert M.compras_esperadas(p, x, tx, T, 26).sum() == pytest.approx(futuro.sum(), rel=0.05)


def test_silencio_pesa_mais_para_quem_comprava_muito():
    x, T = np.array([1.0, 20.0]), np.array([52.0, 52.0])
    pouco, muito = M.prob_ativo(VERDADE, x, np.array([26.0, 26.0]), T)
    assert muito < pouco


def test_quem_nunca_recomprou_conta_como_ativo():
    assert M.prob_ativo(VERDADE, np.array([0.0]), np.array([0.0]), np.array([50.0]))[0] == 1


def test_mais_tempo_nunca_da_menos_compra():
    um = np.array([3.0]), np.array([20.0]), np.array([30.0])
    v = [M.compras_esperadas(VERDADE, *um, t)[0] for t in (1, 10, 26, 52)]
    assert v == sorted(v) and v[0] > 0


def test_valor_esperado_fica_entre_o_cliente_e_a_media():
    g = (2.0, 4.0, 400.0)
    geral = g[0] * g[2] / (g[1] - 1)
    pouca, muita = M.valor_esperado(g, np.array([1.0, 50.0]), np.array([900.0, 900.0]))
    assert geral < pouca < muita < 900


def test_captura_vai_de_zero_a_um_e_a_ordem_certa_ganha():
    real = np.array([0.0, 5.0, 1.0, 4.0])
    boa, ruim = M.captura(real, real), M.captura(-real, real)
    assert boa[0] == 0 and boa[-1] == pytest.approx(1) and (boa >= ruim).all()


def test_fonte_diferente_da_conferida_para_a_carga():
    with pytest.raises(FonteMudou):
        conferir(b"outra coisa")
