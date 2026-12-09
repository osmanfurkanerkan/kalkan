# dsp-svc-rs (Rust — Faz 7)

## Ne İş Yapar?
Python `dsp-svc` servisinin **birebir aynı sözleşme** (`spectrum.iq.blocks.v1` → `spectrum.frames.v1`) ve **birebir aynı STFT + Inferno LUT matematiğiyle** Rust'ta yeniden yazılmış yüksek performanslı sürümüdür (**NFR-03: ≥ 3× hızlanma**).

- **Sıfır GC (Garbage Collector) & Zero-Copy:** `rustfft` (SIMD/NEON hızlandırmalı) ile önceden ayrılmış (pre-allocated) bellek tamponlarında çalışır.
- **Tak-Çıkar Uyum:** Sistemin geri kalan hiçbir servisine (`signal-sim`, `detector-svc`, `spectrum-query-svc`, `alert-svc`) dokunmadan Python `dsp-svc` yerine geçer.

## Test ve Benchmark
```bash
make test-dsp-rs
make bench-dsp-rs
```
