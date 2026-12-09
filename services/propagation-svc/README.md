# propagation-svc (Python 3.12 — Radyo Yayılım ve Görüş Hattı Motoru)

KALKAN Modül B (`RÖLE-İKİZ`) için 433 MHz UHF taktik bandında radyo dalgası yayılımını hesaplar ([ADR-009](../../docs/adr/ADR-009-radyo-yayilim-modeli.md)):
- **FSPL + Log-Distance** yol kaybı
- **Sentetik Ankara DEM + ITU-R P.526 Knife-Edge** arazi engel kırınım kaybı
- **Jammer SINR** (Sinyal / Gürültü + Karıştırma Oranı) hesabı

## Uç Noktalar (`:8006`)
- `GET /health`, `GET /metrics`
- `POST /api/propagation/evaluate` — Seçili röle yerleşimi için birim bazında SINR ve bağlılık oranı
- `POST /api/propagation/matrix` — Tüm aday tepeler × birimler için ön-hesaplanmış kapsama ve SINR matrisi
