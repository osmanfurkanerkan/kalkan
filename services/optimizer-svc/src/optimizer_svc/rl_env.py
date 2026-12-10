"""Pekiştirmeli Öğrenme (RL) Röle Yerleşim Ortamı (Permutation-Invariant Feature Space)."""

from __future__ import annotations

import numpy as np

from optimizer_svc.algorithms import CoverageMatrix, score_selection

FEATURE_DIM = 9


class RelayPlacementEnv:
    """[ÖĞREN] Sıralamadan bağımsız (permutation-invariant) RL ortamı:
    Ajan sabit tepe indekslerini ezberlemek yerine her aday tepe için 8 boyutlu
    fiziksel/topolojik özellik vektörü görür. Böylece 6 tepeli senaryoda eğitilen
    politika ağı 12 veya 20 tepeli yeni bir sahaya doğrudan genellenebilir!
    Eylemler: 0..S-1 (tepe seç) + S (STOP — ek röle eklemeden bitir).
    """

    def __init__(
        self,
        matrix: CoverageMatrix,
        max_relays: int = 3,
        relay_penalty: float = 3.5,
    ) -> None:
        self.matrix = matrix
        self.n_sites = len(matrix.site_ids)
        self.n_units = len(matrix.unit_ids)
        self.max_relays = min(max(1, max_relays), max(1, self.n_sites))
        self.relay_penalty = relay_penalty

        self.conn_arr = np.asarray(matrix.connected, dtype=np.bool_)
        self.sinr_arr = np.asarray(matrix.sinr_db, dtype=np.float64)
        # Her birimi toplam kaç aday tepenin kapsayabildiği (nadir birimleri tanımak için)
        self.unit_degree = np.maximum(1, self.conn_arr.sum(axis=0)) if self.n_sites > 0 else np.ones(1)

        self.selected: list[int] = []
        self.covered_mask = np.zeros(self.n_units, dtype=np.bool_)
        self.best_sinr = np.full(self.n_units, -100.0, dtype=np.float64)
        self.current_score = 0.0
        self.done = False

    @property
    def stop_action(self) -> int:
        return self.n_sites

    def reset(self) -> tuple[np.ndarray, np.ndarray]:
        self.selected = []
        self.covered_mask = np.zeros(self.n_units, dtype=np.bool_)
        self.best_sinr = np.full(self.n_units, -100.0, dtype=np.float64)
        self.current_score = 0.0
        self.done = self.n_sites == 0 or self.n_units == 0
        return self._observe()

    def _observe(self) -> tuple[np.ndarray, np.ndarray]:
        """Her eylem için (n_sites + 1, 8) özellik matrisi ve geçerli eylem maskesi döner."""
        n_actions = self.n_sites + 1
        feats = np.zeros((n_actions, FEATURE_DIM), dtype=np.float64)
        mask = np.zeros(n_actions, dtype=np.bool_)

        if self.n_sites == 0 or self.n_units == 0:
            return feats, mask

        rem_budget = self.max_relays - len(self.selected)
        rem_budget_norm = rem_budget / float(self.max_relays)
        curr_cov_ratio = float(self.covered_mask.sum()) / float(self.n_units)
        curr_avg_sinr = float(np.mean(np.clip(self.best_sinr, -10.0, 40.0))) if self.selected else -10.0

        uncovered = ~self.covered_mask
        avail_sites = [i for i in range(self.n_sites) if i not in self.selected]

        # [ÖĞREN] Ön-hesap: her uygun tepe hangi kapsanmamış birimleri ekliyor?
        new_masks = {i: (self.conn_arr[i] & uncovered) for i in avail_sites}
        inv_degree = 1.0 / self.unit_degree

        for i in avail_sites:
            mask[i] = True
            nm = new_masks[i]
            marginal_cov = float(nm.sum()) / float(self.n_units)
            total_cov = float(self.conn_arr[i].sum()) / float(self.n_units)
            # Nadir (az tepenin gördüğü) birimleri kapsama skoru
            uniqueness = float(inv_degree[nm].sum()) / float(self.n_units)

            cand_sinr = np.maximum(self.best_sinr, self.sinr_arr[i])
            cand_avg_sinr = float(np.mean(np.clip(cand_sinr, -10.0, 40.0)))
            sinr_gain = max(0.0, (cand_avg_sinr - curr_avg_sinr) / 30.0)
            site_mean_sinr = float(np.clip(np.mean(self.sinr_arr[i]), -15.0, 35.0)) / 30.0

            # [NEDEN] 2 adımlık ileri görüş (lookahead synergy): kalan bütçe >= 2 ise
            #         bu tepeyi bir başka tepeyle eşleştirince ulaşılacak en iyi kapsama artışı.
            if rem_budget >= 2 and len(avail_sites) >= 2:
                best_pair = marginal_cov
                for j in avail_sites:
                    if j == i:
                        continue
                    pair_cov = float((nm | new_masks[j]).sum()) / float(self.n_units)
                    if pair_cov > best_pair:
                        best_pair = pair_cov
                lookahead = best_pair
            else:
                lookahead = marginal_cov

            feats[i] = [
                marginal_cov,
                total_cov,
                uniqueness,
                sinr_gain,
                site_mean_sinr,
                rem_budget_norm,
                curr_cov_ratio,
                lookahead,
                0.0,  # is_stop = 0 (gerçek aday tepe)
            ]

        # STOP eylemi yalnızca en az 1 röle seçildikten sonra geçerlidir
        if len(self.selected) >= 1:
            mask[self.stop_action] = True
            feats[self.stop_action] = [
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                rem_budget_norm,
                curr_cov_ratio,
                self.relay_penalty / 20.0,
                1.0,  # is_stop = 1 (ek röle eklemeden bitir)
            ]

        return feats, mask

    def step(self, action: int) -> tuple[np.ndarray, np.ndarray, float, bool]:
        if self.done:
            feats, mask = self._observe()
            return feats, mask, 0.0, True

        if action == self.stop_action:
            self.done = True
            feats, mask = self._observe()
            return feats, mask, 0.0, True

        if action < 0 or action >= self.n_sites or action in self.selected:
            raise ValueError(f"Invalid RL action={action} (selected={self.selected})")

        prev_score = self.current_score
        self.selected.append(action)
        self.covered_mask = self.covered_mask | self.conn_arr[action]
        self.best_sinr = np.maximum(self.best_sinr, self.sinr_arr[action])

        _, _, _, new_score = score_selection(
            self.matrix, self.selected, relay_penalty=self.relay_penalty
        )
        # [FORMÜL] Teleskopik adım ödülü: bölüm boyunca toplanan ödüller = nihai skor!
        reward = (new_score - prev_score) / 100.0
        self.current_score = new_score

        if len(self.selected) >= self.max_relays or len(self.selected) >= self.n_sites:
            self.done = True

        feats, mask = self._observe()
        return feats, mask, float(reward), self.done
