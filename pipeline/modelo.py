"""Quem volta a comprar e quanto vai valer: BG/NBD + Gama-Gama, escritos do zero.

BG/NBD (Fader, Hardie e Lee, 2005): cada cliente compra num ritmo próprio e, depois
de cada compra, pode ir embora de vez com uma probabilidade própria. Ninguém avisa que
foi embora; o modelo infere pelo silêncio: quem comprava toda semana e sumiu há três
meses provavelmente saiu, quem compra duas vezes por ano não.
Gama-Gama (Fader e Hardie, 2013): valor médio por compra, puxado para a média geral
quando o cliente tem pouca história.

Entradas por cliente, em semanas: x recompras, tx idade na última compra, T idade no corte.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize
from scipy.special import betaln, gammaln, hyp2f1


@dataclass(frozen=True)
class BGNBD:
    r: float
    alfa: float
    a: float
    b: float


def _logveross(p: BGNBD, x: np.ndarray, tx: np.ndarray, T: np.ndarray) -> np.ndarray:
    r, alfa, a, b = p.r, p.alfa, p.a, p.b
    comum = gammaln(r + x) - gammaln(r) + r * np.log(alfa)
    vivo = betaln(a, b + x) - betaln(a, b) - (r + x) * np.log(alfa + T)
    saiu = np.where(x > 0, betaln(a + 1, b + np.maximum(x, 1) - 1) - betaln(a, b) - (r + x) * np.log(alfa + tx), -np.inf)
    return comum + np.logaddexp(vivo, saiu)


def ajustar_bgnbd(x: np.ndarray, tx: np.ndarray, T: np.ndarray) -> BGNBD:
    def alvo(t: np.ndarray) -> float:
        return -_logveross(BGNBD(*np.exp(t)), x, tx, T).mean()

    # Mais de um ponto de partida: a superfície é achatada em (a, b).
    limites = [(-7, 7)] * 4
    melhor = min((minimize(alvo, np.log(i), method="L-BFGS-B", bounds=limites)
                  for i in ([1, 10, 1, 3], [0.5, 5, 0.3, 1], [2, 20, 0.1, 2])), key=lambda s: s.fun)
    if not np.isfinite(melhor.fun):
        raise RuntimeError("o BG/NBD não convergiu")
    return BGNBD(*(float(v) for v in np.exp(melhor.x)))


def prob_ativo(p: BGNBD, x: np.ndarray, tx: np.ndarray, T: np.ndarray) -> np.ndarray:
    razao = p.a / (p.b + np.maximum(x, 1) - 1) * ((p.alfa + T) / (p.alfa + tx)) ** (p.r + x)
    return np.where(x > 0, 1 / (1 + razao), 1.0)


def compras_esperadas(p: BGNBD, x: np.ndarray, tx: np.ndarray, T: np.ndarray, t: float) -> np.ndarray:
    r, alfa, a, b = p.r, p.alfa, p.a, p.b
    f = hyp2f1(r + x, b + x, a + b + x - 1, t / (alfa + T + t))
    topo = (a + b + x - 1) / (a - 1) * (1 - ((alfa + T) / (alfa + T + t)) ** (r + x) * f)
    return topo * prob_ativo(p, x, tx, T)


def ajustar_gamagama(n: np.ndarray, m: np.ndarray) -> tuple[float, float, float]:
    """n compras com valor médio m."""
    def alvo(z: np.ndarray) -> float:
        p, q, v = np.exp(z)
        return -np.mean(gammaln(p * n + q) - gammaln(p * n) - gammaln(q) + q * np.log(v)
                        + (p * n - 1) * np.log(m) + p * n * np.log(n) - (p * n + q) * np.log(v + n * m))

    s = min((minimize(alvo, np.log(i), method="L-BFGS-B", bounds=[(-7, 12)] * 3) for i in ([2, 3, 500], [1, 2, 100])), key=lambda s: s.fun)
    p, q, v = np.exp(s.x)
    if q <= 1:
        raise RuntimeError("Gama-Gama sem média finita (q ≤ 1)")
    return float(p), float(q), float(v)


def valor_esperado(g: tuple[float, float, float], n: np.ndarray, m: np.ndarray) -> np.ndarray:
    p, q, v = g
    return p * (v + n * m) / (p * n + q - 1)


def captura(ordem: np.ndarray, real: np.ndarray) -> np.ndarray:
    """Fração da receita futura real que está nos primeiros k clientes de uma lista."""
    acumulado = np.cumsum(real[np.argsort(-ordem, kind="stable")])
    return np.concatenate([[0.0], acumulado / acumulado[-1]])
