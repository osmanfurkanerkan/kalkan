# optimizer-svc (Python 3.12 — Röle Yerleşim Optimizasyon Motoru)

KALKAN Modül B (`RÖLE-İKİZ`) için `propagation-svc`'den alınan SINR/kapsama matrisine göre en iyi röle yerleşimini hesaplar:
- **`random`:** En kötü taban çizgisi (rastgele seçim)
- **`greedy`:** Açgözlü marjinal kazanç seçimi
- **`ga`:** Genetik Algoritma (turnuva seçimi, çaprazlama, mutasyon, elitizm)
- **`ppo`:** Pekiştirmeli Öğrenme — Saf NumPy PPO (Wide&Deep Actor-Critic + Adam, `6.5 KB` ağırlık)

## Uç Noktalar (`:8007`)
- `GET /health`, `GET /metrics`
- `POST /api/optimize` — Verilen senaryo için `random`, `greedy`, `ga`, `ppo` veya `all` (dördünü kıyasla)
