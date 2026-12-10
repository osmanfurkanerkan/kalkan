"""Saf NumPy PPO (Proximal Policy Optimization — Clipped Actor-Critic + Adam) Röle Ajanı.

[NEDEN] Ağır GPU/PyTorch bağımlılığı olmadan CPU'da ~1-2 saniyede eğitilebilen,
        doğrusal skip + doğrusal-olmayan MLP (Wide&Deep) mimarili şeffaf PPO politika ağı.
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np

from optimizer_svc.algorithms import CoverageMatrix, OptimizationResult, _build_result
from optimizer_svc.rl_env import FEATURE_DIM, RelayPlacementEnv

DEFAULT_WEIGHTS_PATH = Path(__file__).resolve().parent / "weights" / "ppo_policy.npz"


def _masked_softmax(logits: np.ndarray, mask: np.ndarray) -> np.ndarray:
    masked = np.where(mask, logits, -1e9)
    shifted = masked - np.max(masked)
    exp = np.where(mask, np.exp(shifted), 0.0)
    total = float(np.sum(exp))
    if total <= 0.0:
        valid_count = max(1, int(np.sum(mask)))
        return np.where(mask, 1.0 / valid_count, 0.0)
    return exp / total


class PPOPolicyNetwork:
    """[ÖĞREN] Wide&Deep Actor-Critic ağı:
    - Actor: logits = feats @ w_lin + tanh(feats @ w1 + b1) @ w2 (9 -> 24 tanh -> 1 + doğrusal skip)
    - Critic: pooled state (mean+max, 18 boyut) -> 16 tanh -> 1 (V(s) değer tahmini)
    """

    def __init__(self, hidden_dim: int = 24, seed: int = 42) -> None:
        rng = np.random.default_rng(seed)
        self.w_lin = rng.normal(0.0, 0.1, size=(FEATURE_DIM, 1))
        self.w1 = rng.normal(0.0, 0.25 / math.sqrt(FEATURE_DIM), size=(FEATURE_DIM, hidden_dim))
        self.b1 = np.zeros(hidden_dim, dtype=np.float64)
        self.w2 = rng.normal(0.0, 0.25 / math.sqrt(hidden_dim), size=(hidden_dim, 1))

        c_in = FEATURE_DIM * 2
        c_hid = 16
        self.v1 = rng.normal(0.0, 1.0 / math.sqrt(c_in), size=(c_in, c_hid))
        self.bv1 = np.zeros(c_hid, dtype=np.float64)
        self.v2 = rng.normal(0.0, 1.0 / math.sqrt(c_hid), size=(c_hid, 1))
        self.bv2 = np.zeros(1, dtype=np.float64)

    def _state_summary(self, feats: np.ndarray, mask: np.ndarray) -> np.ndarray:
        valid = feats[mask]
        if len(valid) == 0:
            return np.zeros(FEATURE_DIM * 2, dtype=np.float64)
        return np.concatenate([np.mean(valid, axis=0), np.max(valid, axis=0)])

    def forward_actor(self, feats: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        h = np.tanh(feats @ self.w1 + self.b1)
        logits = (feats @ self.w_lin + h @ self.w2).squeeze(-1)
        probs = _masked_softmax(logits, mask)
        return probs, logits, h

    def forward_critic(self, feats: np.ndarray, mask: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
        s = self._state_summary(feats, mask)
        hv = np.tanh(s @ self.v1 + self.bv1)
        val = float((hv @ self.v2 + self.bv2)[0])
        return val, s, hv

    def select_action(
        self, feats: np.ndarray, mask: np.ndarray, rng: np.random.Generator | None = None, deterministic: bool = False
    ) -> tuple[int, float, float]:
        probs, _, _ = self.forward_actor(feats, mask)
        val, _, _ = self.forward_critic(feats, mask)
        if deterministic or rng is None:
            action = int(np.argmax(np.where(mask, probs, -1.0)))
        else:
            action = int(rng.choice(len(probs), p=probs))
        log_prob = float(math.log(max(float(probs[action]), 1e-12)))
        return action, log_prob, val

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            path,
            w_lin=self.w_lin,
            w1=self.w1,
            b1=self.b1,
            w2=self.w2,
            v1=self.v1,
            bv1=self.bv1,
            v2=self.v2,
            bv2=self.bv2,
        )

    @classmethod
    def load(cls, path: Path) -> PPOPolicyNetwork:
        data = np.load(path)
        net = cls(hidden_dim=data["w1"].shape[1])
        net.w_lin = data["w_lin"]
        net.w1 = data["w1"]
        net.b1 = data["b1"]
        net.w2 = data["w2"]
        net.v1 = data["v1"]
        net.bv1 = data["bv1"]
        net.v2 = data["v2"]
        net.bv2 = data["bv2"]
        return net


class _AdamState:
    """Saf NumPy Adam optimizatörü (PPO güncellemelerini kararlı ve hızlı yakınsatır)."""

    def __init__(self, params: dict[str, np.ndarray], lr: float = 0.025) -> None:
        self.lr = lr
        self.t = 0
        self.m = {k: np.zeros_like(v) for k, v in params.items()}
        self.v = {k: np.zeros_like(v) for k, v in params.items()}

    def step(self, params: dict[str, np.ndarray], grads: dict[str, np.ndarray], ascent: bool = True) -> None:
        self.t += 1
        sign = 1.0 if ascent else -1.0
        b1, b2, eps = 0.9, 0.999, 1e-8
        for k, g in grads.items():
            self.m[k] = b1 * self.m[k] + (1.0 - b1) * g
            self.v[k] = b2 * self.v[k] + (1.0 - b2) * (g * g)
            m_hat = self.m[k] / (1.0 - b1 ** self.t)
            v_hat = self.v[k] / (1.0 - b2 ** self.t)
            params[k] += sign * self.lr * m_hat / (np.sqrt(v_hat) + eps)


def _synthetic_training_matrix(rng: np.random.Generator, kind: str) -> tuple[CoverageMatrix, int]:
    """Çeşitli taktik topolojiler (temiz, jammer'lı ve Set Cover tuzaklı) üretir."""
    if kind == "trap":
        n_units = 18
        n_sites = 8
        conn = np.zeros((n_sites, n_units), dtype=np.bool_)
        conn[0, :10] = True
        conn[1, :5] = True
        conn[1, 10:14] = True
        conn[2, 5:10] = True
        conn[2, 14:18] = True
        for s in range(3, n_sites):
            chosen = rng.choice(n_units, size=rng.integers(2, 6), replace=False)
            conn[s, chosen] = True
        perm = rng.permutation(n_sites)
        conn = conn[perm]
        sinr = np.where(conn, rng.uniform(14.0, 26.0, size=conn.shape), rng.uniform(-14.0, 2.0, size=conn.shape))
        return (
            CoverageMatrix(
                site_ids=[f"S{i}" for i in range(n_sites)],
                unit_ids=[f"U{j}" for j in range(n_units)],
                sinr_db=sinr.tolist(),
                connected=conn.tolist(),
            ),
            2,
        )

    n_sites = int(rng.integers(6, 13))
    n_units = int(rng.integers(24, 51))
    site_xy = rng.uniform(0.0, 1.0, size=(n_sites, 2))
    unit_xy = rng.uniform(0.0, 1.0, size=(n_units, 2))
    dists = np.linalg.norm(site_xy[:, None, :] - unit_xy[None, :, :], axis=-1)

    sinr = 32.0 - 48.0 * dists + rng.normal(0.0, 2.5, size=dists.shape)
    if kind == "jammed":
        n_jam = int(rng.integers(1, 3))
        for _ in range(n_jam):
            j_xy = rng.uniform(0.15, 0.85, size=(1, 2))
            j_dist = np.linalg.norm(unit_xy - j_xy, axis=-1)
            jam_pen = np.maximum(0.0, 26.0 - 45.0 * j_dist)
            sinr = sinr - jam_pen[None, :]
    conn = sinr >= 6.0
    max_relays = int(rng.integers(2, 5))
    return (
        CoverageMatrix(
            site_ids=[f"S{i}" for i in range(n_sites)],
            unit_ids=[f"U{j}" for j in range(n_units)],
            sinr_db=sinr.tolist(),
            connected=conn.tolist(),
        ),
        max_relays,
    )


def train_ppo_policy(
    iterations: int = 45,
    episodes_per_iter: int = 16,
    ppo_epochs: int = 4,
    clip_eps: float = 0.2,
    lr_actor: float = 0.03,
    lr_critic: float = 0.03,
    entropy_coef: float = 0.015,
    gamma: float = 0.99,
    seed: int = 42,
    save_path: Path | None = None,
) -> tuple[PPOPolicyNetwork, dict[str, float]]:
    """[FORMÜL] PPO Clipped Surrogate + Adam eğitimi (saf NumPy):
    L^CLIP = min(r_t * A_t, clip(r_t, 1-eps, 1+eps) * A_t) + entropy_coef * H(pi)
    """
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    policy = PPOPolicyNetwork(hidden_dim=24, seed=seed)

    actor_params = {"w_lin": policy.w_lin, "w1": policy.w1, "b1": policy.b1, "w2": policy.w2}
    critic_params = {"v1": policy.v1, "bv1": policy.bv1, "v2": policy.v2, "bv2": policy.bv2}
    opt_actor = _AdamState(actor_params, lr=lr_actor)
    opt_critic = _AdamState(critic_params, lr=lr_critic)

    first_iter_scores: list[float] = []
    last_iter_scores: list[float] = []

    kinds = ("clean", "jammed", "trap")
    for it in range(iterations):
        batch: list[tuple[np.ndarray, np.ndarray, int, float, float, float]] = []
        iter_scores: list[float] = []

        for ep in range(episodes_per_iter):
            mat, max_r = _synthetic_training_matrix(rng, kinds[ep % len(kinds)])
            env = RelayPlacementEnv(mat, max_relays=max_r)
            feats, mask = env.reset()

            traj: list[tuple[np.ndarray, np.ndarray, int, float, float, float]] = []
            while not env.done:
                act, logp, val = policy.select_action(feats, mask, rng=rng, deterministic=False)
                n_feats, n_mask, reward, _ = env.step(act)
                traj.append((feats, mask, act, logp, val, reward))
                feats, mask = n_feats, n_mask

            iter_scores.append(env.current_score)
            ret = 0.0
            for feats_t, mask_t, act_t, logp_t, val_t, rew_t in reversed(traj):
                ret = rew_t + gamma * ret
                adv = ret - val_t
                batch.append((feats_t, mask_t, act_t, logp_t, ret, adv))

        if it == 0:
            first_iter_scores = iter_scores
        if it == iterations - 1:
            last_iter_scores = iter_scores

        if not batch:
            continue

        advs = np.array([b[5] for b in batch], dtype=np.float64)
        adv_std = float(np.std(advs)) + 1e-8
        adv_mean = float(np.mean(advs))

        for _ in range(ppo_epochs):
            gw_lin = np.zeros_like(policy.w_lin)
            gw1 = np.zeros_like(policy.w1)
            gb1 = np.zeros_like(policy.b1)
            gw2 = np.zeros_like(policy.w2)
            gv1 = np.zeros_like(policy.v1)
            gbv1 = np.zeros_like(policy.bv1)
            gv2 = np.zeros_like(policy.v2)
            gbv2 = np.zeros_like(policy.bv2)

            for feats_t, mask_t, act_t, old_logp, ret_t, raw_adv in batch:
                adv_norm = (raw_adv - adv_mean) / adv_std
                probs, _, h = policy.forward_actor(feats_t, mask_t)
                p_act = max(float(probs[act_t]), 1e-12)
                logp = math.log(p_act)
                ratio = math.exp(max(-10.0, min(10.0, logp - old_logp)))

                clipped = (adv_norm > 0.0 and ratio > 1.0 + clip_eps) or (
                    adv_norm < 0.0 and ratio < 1.0 - clip_eps
                )
                d_logits = np.zeros_like(probs)
                if not clipped:
                    one_hot = np.zeros_like(probs)
                    one_hot[act_t] = 1.0
                    d_logits += (ratio * adv_norm) * (one_hot - probs)

                log_p = np.where(mask_t, np.log(np.maximum(probs, 1e-12)), 0.0)
                ent = -float(np.sum(probs * log_p))
                d_logits += entropy_coef * np.where(mask_t, -probs * (log_p + ent), 0.0)

                gw_lin += feats_t.T @ d_logits[:, None]
                gw2 += h.T @ d_logits[:, None]
                dh = (d_logits[:, None] @ policy.w2.T) * (1.0 - h * h)
                gw1 += feats_t.T @ dh
                gb1 += np.sum(dh, axis=0)

                val, s_vec, hv = policy.forward_critic(feats_t, mask_t)
                err = val - ret_t
                gv2 += hv[:, None] * err
                gbv2 += err
                dhv = (err * policy.v2.squeeze(-1)) * (1.0 - hv * hv)
                gv1 += np.outer(s_vec, dhv)
                gbv1 += dhv

            inv_n = 1.0 / len(batch)
            opt_actor.step(
                actor_params,
                {"w_lin": gw_lin * inv_n, "w1": gw1 * inv_n, "b1": gb1 * inv_n, "w2": gw2 * inv_n},
                ascent=True,
            )
            opt_critic.step(
                critic_params,
                {"v1": gv1 * inv_n, "bv1": gbv1 * inv_n, "v2": gv2 * inv_n, "bv2": gbv2 * inv_n},
                ascent=False,
            )

    train_sec = round(time.perf_counter() - t0, 3)
    if save_path is not None:
        policy.save(save_path)

    stats = {
        "trainSeconds": train_sec,
        "episodes": float(iterations * episodes_per_iter),
        "initialAvgScore": round(float(np.mean(first_iter_scores)), 2) if first_iter_scores else 0.0,
        "finalAvgScore": round(float(np.mean(last_iter_scores)), 2) if last_iter_scores else 0.0,
    }
    return policy, stats


_CACHED_POLICY: PPOPolicyNetwork | None = None


def get_pretrained_policy() -> PPOPolicyNetwork:
    """Eğitilmiş ağırlık dosyasını yükler; yoksa CPU'da hızlıca eğitip bellekte önbellekler."""
    global _CACHED_POLICY
    if _CACHED_POLICY is not None:
        return _CACHED_POLICY
    if DEFAULT_WEIGHTS_PATH.exists():
        _CACHED_POLICY = PPOPolicyNetwork.load(DEFAULT_WEIGHTS_PATH)
        return _CACHED_POLICY
    policy, _ = train_ppo_policy(iterations=35, episodes_per_iter=16, seed=42)
    _CACHED_POLICY = policy
    return _CACHED_POLICY


def optimize_ppo(
    matrix: CoverageMatrix,
    max_relays: int,
    relay_penalty: float = 3.5,
    policy: PPOPolicyNetwork | None = None,
) -> OptimizationResult:
    """[ÖĞREN] Eğitilmiş PPO politikasıyla tek ileri geçişte (forward pass) röle seçimi yapar."""
    net = policy or get_pretrained_policy()
    t0 = time.perf_counter()
    env = RelayPlacementEnv(matrix, max_relays=max_relays, relay_penalty=relay_penalty)
    feats, mask = env.reset()
    while not env.done:
        action, _, _ = net.select_action(feats, mask, deterministic=True)
        feats, mask, _, _ = env.step(action)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return _build_result("ppo", matrix, env.selected, elapsed_ms, relay_penalty=relay_penalty)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Saf NumPy PPO politika egiticisi")
    parser.add_argument("--out", default=str(DEFAULT_WEIGHTS_PATH))
    parser.add_argument("--iterations", type=int, default=45)
    args = parser.parse_args()
    out_path = Path(args.out)
    _, summary = train_ppo_policy(iterations=args.iterations, save_path=out_path)
    print(f"Saved PPO weights to {out_path} ({out_path.stat().st_size} bytes)")
    print("Training summary:", summary)
