//! Faz 7 — Saf Rust STFT + Inferno PNG Benchmark'ı (Python `dsp_python_bench.py` ile birebir kıyas).
//! 200 blok x 65,536 complex64 örnek (toplam 100 MB ham IQ).

use std::f64::consts::PI;
use std::time::Instant;

use dsp_svc_rs::stft::{StftConfig, StftEngine};

fn main() {
    let n_samples = 65_536usize;
    let warmup = 10usize;
    let iterations = 200usize;
    let fs = 250_000.0;

    // Gerçekçi sentetik IQ bloğu (taşıyıcı + chirp + deterministik gürültü)
    let mut raw = Vec::with_capacity(n_samples * 8);
    let mut seed: u64 = 42;
    for n in 0..n_samples {
        let t = n as f64 / fs;
        let tone = (2.0 * PI * 35_000.0 * t).cos();
        let tone_q = (2.0 * PI * 35_000.0 * t).sin();
        // LCG gürültüsü
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
        let noise_i = ((seed >> 33) as f64 / (u32::MAX as f64) - 0.5) * 0.2;
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
        let noise_q = ((seed >> 33) as f64 / (u32::MAX as f64) - 0.5) * 0.2;
        raw.extend_from_slice(&((tone + noise_i) as f32).to_le_bytes());
        raw.extend_from_slice(&((tone_q + noise_q) as f32).to_le_bytes());
    }

    let engine = StftEngine::new(StftConfig::default()).expect("STFT config");

    for _ in 0..warmup {
        let _ = engine.iq_bytes_to_png(&raw).unwrap();
    }

    let mut latencies_ms = Vec::with_capacity(iterations);
    let mut last_png_size = 0usize;
    let total_t0 = Instant::now();
    for _ in 0..iterations {
        let t0 = Instant::now();
        let png = engine.iq_bytes_to_png(&raw).unwrap();
        latencies_ms.push(t0.elapsed().as_secs_f64() * 1000.0);
        last_png_size = png.len();
    }
    let total_sec = total_t0.elapsed().as_secs_f64();

    latencies_ms.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let mean_ms = latencies_ms.iter().sum::<f64>() / iterations as f64;
    let p50_ms = latencies_ms[iterations / 2];
    let p95_ms = latencies_ms[(iterations as f64 * 0.95) as usize];
    let blocks_per_sec = iterations as f64 / total_sec;
    let mb_per_sec = (iterations as f64 * (raw.len() as f64 / (1024.0 * 1024.0))) / total_sec;

    println!(
        "{{\n  \"impl\": \"rust-dsp-svc-rs\",\n  \"blocks\": {iterations},\n  \"total_mb\": 100.0,\n  \"total_sec\": {total_sec:.4},\n  \"blocks_per_sec\": {blocks_per_sec:.2},\n  \"mb_per_sec\": {mb_per_sec:.2},\n  \"mean_ms\": {mean_ms:.3},\n  \"p50_ms\": {p50_ms:.3},\n  \"p95_ms\": {p95_ms:.3},\n  \"png_bytes\": {last_png_size}\n}}"
    );
}
