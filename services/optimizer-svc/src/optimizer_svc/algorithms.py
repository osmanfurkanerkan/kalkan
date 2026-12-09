"""Röle yerleşim optimizasyon algoritmaları: Random, Greedy ve Genetik Algoritma (GA)."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class CoverageMatrix:
    site_ids: list[str]
    unit_ids: list[str]
    sinr_db: list[list[float]]
    connected: list[list[bool]]


@dataclass(frozen=True)
class OptimizationResult:
    algorithm: str
    selected_site_ids: list[str]
    selected_indices: list[int]
    connected_units: int
    total_units: int
    connected_ratio: float
    avg_sinr_db: float
    relay_count: int
    score: float
    elapsed_ms: float


def score_selection(
    matrix: CoverageMatrix,
    selected_indices: list[int],
    relay_penalty: float = 3.5,
) -> tuple[int, float, float, float]:
    """[FORMÜL] Çok amaçlı röle yerleşim skoru:
    score = 100 * connected_ratio + 0.35 * clip(avg_sinr_db, -10, 40) - relay_penalty * relay_count
    Bağlı birim oranını en üst düzeye çıkarırken gereksiz röle kullanımını cezalandırır.
    """
    n_units = len(matrix.unit_ids)
    if n_units == 0 or not selected_indices:
        return 0, 0.0, -30.0, -100.0

    connected_count = 0
    sinr_sum = 0.0
    for u_idx in range(n_units):
        best_sinr = -100.0
        unit_conn = False
        for s_idx in selected_indices:
            s_val = matrix.sinr_db[s_idx][u_idx]
            if s_val > best_sinr:
                best_sinr = s_val
            if matrix.connected[s_idx][u_idx]:
                unit_conn = True
        if unit_conn:
            connected_count += 1
        sinr_sum += best_sinr

    ratio = connected_count / n_units
    avg_sinr = sinr_sum / n_units
    clipped_sinr = max(-10.0, min(40.0, avg_sinr))
    score = 100.0 * ratio + 0.35 * clipped_sinr - relay_penalty * len(selected_indices)
    return connected_count, ratio, avg_sinr, score


def _build_result(
    algorithm: str,
    matrix: CoverageMatrix,
    indices: list[int],
    elapsed_ms: float,
    relay_penalty: float = 3.5,
) -> OptimizationResult:
    ordered = sorted(set(indices))
    conn, ratio, avg_sinr, score = score_selection(matrix, ordered, relay_penalty=relay_penalty)
    return OptimizationResult(
        algorithm=algorithm,
        selected_site_ids=[matrix.site_ids[i] for i in ordered],
        selected_indices=ordered,
        connected_units=conn,
        total_units=len(matrix.unit_ids),
        connected_ratio=round(ratio, 4),
        avg_sinr_db=round(avg_sinr, 2),
        relay_count=len(ordered),
        score=round(score, 2),
        elapsed_ms=round(elapsed_ms, 3),
    )


def optimize_random(
    matrix: CoverageMatrix,
    max_relays: int,
    seed: int = 42,
    relay_penalty: float = 3.5,
) -> OptimizationResult:
    """[ÖĞREN] Rastgele taban çizgisi (baseline): zeki algoritmaların ne kadar değer kattığını
    kanıtlamak için körlemesine k <= max_relays aday tepe seçer.
    """
    t0 = time.perf_counter()
    rng = random.Random(seed)
    n_sites = len(matrix.site_ids)
    k = min(max(1, max_relays), n_sites)
    chosen = rng.sample(range(n_sites), k) if n_sites > 0 else []
    return _build_result("random", matrix, chosen, (time.perf_counter() - t0) * 1000.0, relay_penalty)


def optimize_greedy(
    matrix: CoverageMatrix,
    max_relays: int,
    relay_penalty: float = 3.5,
) -> OptimizationResult:
    """[ÖĞREN] Açgözlü (Greedy) algoritma: her adımda skoru en fazla artıran tepeyi ekler.
    Çok hızlıdır (O(K * S * U)), ancak ilk seçtiği tepeyi sonradan değiştirmediği için
    kombine tepe ikililerinde yerel optimumda (local optimum) takılabilir.
    """
    t0 = time.perf_counter()
    n_sites = len(matrix.site_ids)
    k_limit = min(max(1, max_relays), n_sites)
    selected: list[int] = []
    best_score = -1e9

    for _ in range(k_limit):
        best_candidate: int | None = None
        best_candidate_score = best_score

        for s_idx in range(n_sites):
            if s_idx in selected:
                continue
            _, _, _, cand_score = score_selection(matrix, selected + [s_idx], relay_penalty=relay_penalty)
            if cand_score > best_candidate_score:
                best_candidate_score = cand_score
                best_candidate = s_idx

        if best_candidate is None:
            break
        selected.append(best_candidate)
        best_score = best_candidate_score

    return _build_result("greedy", matrix, selected, (time.perf_counter() - t0) * 1000.0, relay_penalty)


def _repair_chromosome(bits: list[int], max_relays: int, rng: random.Random) -> list[int]:
    """Kromozomun 1 <= toplam_röle <= max_relays kısıtını korumasını sağlar."""
    ones = [i for i, b in enumerate(bits) if b == 1]
    if not ones and bits:
        bits[rng.randrange(len(bits))] = 1
        return bits
    if len(ones) > max_relays:
        rng.shuffle(ones)
        for drop_idx in ones[max_relays:]:
            bits[drop_idx] = 0
    return bits


def optimize_genetic(
    matrix: CoverageMatrix,
    max_relays: int,
    population_size: int = 40,
    generations: int = 35,
    mutation_rate: float = 0.12,
    seed: int = 42,
    relay_penalty: float = 3.5,
) -> OptimizationResult:
    """[ÖĞREN] Genetik Algoritma (GA): aday tepeleri ikili kromozom (0/1) olarak kodlar;
    turnuva seçimi + tek noktalı çaprazlama + bit çevirme mutasyonu + elitizm ile
    Greedy'nin takıldığı yerel optimumlardan çıkıp global tepe kombinasyonunu arar.
    """
    t0 = time.perf_counter()
    rng = random.Random(seed)
    n_sites = len(matrix.site_ids)
    if n_sites == 0:
        return _build_result("ga", matrix, [], (time.perf_counter() - t0) * 1000.0, relay_penalty)

    k_limit = min(max(1, max_relays), n_sites)

    def random_chrom() -> list[int]:
        k = rng.randint(1, k_limit)
        bits = [0] * n_sites
        for idx in rng.sample(range(n_sites), k):
            bits[idx] = 1
        return bits

    def fitness(bits: list[int]) -> float:
        idxs = [i for i, b in enumerate(bits) if b == 1]
        return score_selection(matrix, idxs, relay_penalty=relay_penalty)[3]

    pop = [random_chrom() for _ in range(population_size)]

    for _ in range(generations):
        scored = sorted(((fitness(ch), ch) for ch in pop), key=lambda x: x[0], reverse=True)
        # Elitizm: en iyi 2 bireyi doğrudan sonraki kuşağa aktar
        next_pop = [scored[0][1][:], scored[1][1][:]]

        while len(next_pop) < population_size:
            # Turnuva seçimi (k=3)
            p1 = max(rng.sample(scored, min(3, len(scored))), key=lambda x: x[0])[1]
            p2 = max(rng.sample(scored, min(3, len(scored))), key=lambda x: x[0])[1]

            if n_sites > 1:
                cut = rng.randint(1, n_sites - 1)
                child = p1[:cut] + p2[cut:]
            else:
                child = p1[:]

            for i in range(n_sites):
                if rng.random() < mutation_rate:
                    child[i] = 1 - child[i]

            next_pop.append(_repair_chromosome(child, k_limit, rng))

        pop = next_pop

    best_chrom = max(pop, key=fitness)
    best_indices = [i for i, b in enumerate(best_chrom) if b == 1]
    return _build_result("ga", matrix, best_indices, (time.perf_counter() - t0) * 1000.0, relay_penalty)
