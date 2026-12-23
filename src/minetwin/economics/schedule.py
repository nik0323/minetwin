"""Plan minero: fases y programa anual (tarea 6.3, ADR-030).

El rajo se corta en **fases** (rajos anidados) y cada fase en bancos. Cada año se extrae por
prioridad: el banco `b` de la fase `p` tiene el turno `b + p · desfase`. Sin desfase se baja todo el
rajo parejo; con uno grande, fase por fase. Una fase espera si:

- las anteriores no han sacado todos los bancos de más arriba (el talud lo exige);
- ya bajó los bancos que puede bajar en un año;
- la planta está llena y su banco trae mineral.

Mientras una espera, las otras siguen. El año termina al topar la capacidad de mina o cuando ninguna
puede avanzar. No hay acopios: el mineral se procesa el año en que sale.
"""

from collections.abc import Sequence

import numpy as np
from numba import njit
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
_EPS = 1e-9


def split_phases(ore_t: FloatArray, final: int, phases: int) -> tuple[int, ...]:
    """Rajos anidados que cierran cada fase, con cantidades parecidas de mineral.

    Args:
        ore_t: mineral acumulado de cada rajo anidado (t), no decreciente.
        final: índice del rajo final.
        phases: fases pedidas.

    Returns:
        Índices crecientes; el último es `final`. Pueden ser menos que `phases` si no hay rajos
        intermedios distintos.
    """
    targets = ore_t[final] * np.arange(1, phases) / phases
    picks = {int(np.abs(ore_t[: final + 1] - target).argmin()) for target in targets}
    inner = sorted(k for k in picks if 0 < ore_t[k] < ore_t[final])
    return (*inner, final)


def phase_sums(values: FloatArray, bounds: Sequence[int]) -> FloatArray:
    """Suma los incrementos de los rajos anidados que forman cada fase.

    Args:
        values: cantidad por incremento de rajo `(rajos, ...)`.
        bounds: salida de `split_phases`.

    Returns:
        Cantidad por fase `(fases, ...)`; lo que está fuera del último rajo no cuenta.
    """
    starts = [0, *(b + 1 for b in bounds[:-1])]
    return np.asarray(np.add.reduceat(values[: bounds[-1] + 1], starts, axis=0), dtype=np.float64)


@njit(cache=True)
def _schedule(
    rock: FloatArray,
    ore: FloatArray,
    lag: int,
    prestrip: bool,
    rock_cap: float,
    ore_cap: float,
    max_benches: float,
) -> FloatArray:
    """Fracción de cada banco extraída cada año `(años, fases, bancos)`."""
    phases, benches = rock.shape
    left = np.where(rock > 0, 1.0, 0.0)
    current = np.zeros(phases, np.int64)  # primer banco con roca pendiente de cada fase
    for p in range(phases):
        while current[p] < benches and left[p, current[p]] == 0:
            current[p] += 1
    years = []
    while current.min() < benches:
        share = np.zeros((phases, benches))
        advanced = np.zeros(phases)
        rock_left, ore_left = rock_cap, ore_cap
        while rock_left > _EPS * rock_cap:
            # Prioridad: turno y, a igual turno, la fase anterior. `held` es la que espera planta.
            chosen, turn, held = -1, 0, -1
            lowest = benches  # hasta dónde bajaron todas las fases anteriores
            for p in range(phases):
                b = current[p]
                free = b <= lowest and b < benches and advanced[p] < max_benches - _EPS
                priority = (b + p * lag) * phases + p
                if free and ore[p, b] > 0 and ore_left <= _EPS * ore_cap:
                    held = priority if held < 0 else min(held, priority)
                elif free and (chosen < 0 or priority < turn):
                    chosen, turn = p, priority
                lowest = min(lowest, b)
            if chosen < 0 or (not prestrip and 0 <= held < turn):
                break
            b = current[chosen]
            part = min(left[chosen, b], max_benches - advanced[chosen], rock_left / rock[chosen, b])
            if ore[chosen, b] > 0:
                part = min(part, ore_left / ore[chosen, b])
            share[chosen, b] += part
            advanced[chosen] += part
            left[chosen, b] -= part
            rock_left -= part * rock[chosen, b]
            ore_left -= part * ore[chosen, b]
            if left[chosen, b] <= _EPS:
                left[chosen, b] = 0.0
                while current[chosen] < benches and left[chosen, current[chosen]] == 0:
                    current[chosen] += 1
        years.append(share)
    out = np.zeros((len(years), phases, benches))
    for t in range(len(years)):
        out[t] = years[t]
    return out


def yearly_shares(
    rock_t: FloatArray,
    ore_t: FloatArray,
    lag: int,
    prestrip: bool,
    mining_t_y: float,
    plant_t_y: float,
    max_benches_y: int,
) -> FloatArray:
    """Programa anual.

    Args:
        rock_t: roca por fase y banco `(fases, bancos)` (t); banco 0 = el más alto.
        ore_t: mineral por fase y banco (t).
        lag: desfase de prioridad entre fases consecutivas (bancos).
        prestrip: con la planta llena, adelantar estéril de fases con menos prioridad en vez de
            parar.
        mining_t_y: capacidad de mina (t/año).
        plant_t_y: capacidad de planta (t/año).
        max_benches_y: bancos que una fase puede bajar en un año.

    Returns:
        Fracción de cada banco extraída cada año `(años, fases, bancos)`; suma 1 donde hay roca.
    """
    shares: FloatArray = _schedule(
        rock_t, ore_t, lag, prestrip, mining_t_y, plant_t_y, float(max_benches_y)
    )
    return shares


def per_year(shares: FloatArray, amount: FloatArray) -> FloatArray:
    """Reparte una cantidad por fase y banco entre los años.

    Args:
        shares: salida de `yearly_shares`.
        amount: cantidad `(fases, bancos, ...)`.

    Returns:
        Cantidad por año `(años, ...)`.
    """
    return np.asarray(np.tensordot(shares, amount, axes=([1, 2], [0, 1])), dtype=np.float64)
