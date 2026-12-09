//! Sıfır-GC, SIMD/NEON hızlandırmalı Rust STFT/FFT ve Inferno PNG motoru (FR-A05, NFR-03).
//!
//! [DİKKAT] Tüm parametreler (Hann pencereleme, Parseval normalizasyonu, fftshift,
//! -45..+5 dB aralığı ve 8 duraklı Inferno LUT) Python `services/dsp-svc/src/dsp_svc/stft.py`
//! ile birebir aynıdır; böylece Faz 4'teki YOLO11n ONNX modeli Rust çıktısında sıfır kayma yaşar.

use std::f64::consts::PI;
use std::sync::Arc;

use rustfft::{num_complex::Complex, Fft, FftPlanner};

#[derive(Clone, Debug)]
pub struct StftConfig {
    pub fft_size: usize,
    pub hop_size: usize,
    pub db_min: f32,
    pub db_max: f32,
    pub image_width: usize,
    pub image_height: usize,
}

impl Default for StftConfig {
    fn default() -> Self {
        Self {
            fft_size: 1024,
            hop_size: 256,
            db_min: -45.0,
            db_max: 5.0,
            image_width: 512,
            image_height: 256,
        }
    }
}

impl StftConfig {
    pub fn validate(&self) -> Result<(), String> {
        if self.fft_size < 16 || !self.fft_size.is_power_of_two() {
            return Err(format!("fft_size 2'nin kuvveti ve >= 16 olmalidir: {}", self.fft_size));
        }
        if self.hop_size == 0 || self.hop_size > self.fft_size {
            return Err(format!("hop_size 0 < hop <= fft_size olmalidir: {}", self.hop_size));
        }
        if self.db_max <= self.db_min {
            return Err("db_max, db_min degerinden buyuk olmalidir".into());
        }
        if self.image_width == 0 || self.image_height == 0 {
            return Err("Gorsel boyutlari pozitif olmalidir".into());
        }
        Ok(())
    }
}

/// Python `stft.py` içindeki 8 duraklı Inferno renk tablosunun birebir kopyası.
const INFERNO_STOPS: [(f64, [f64; 3]); 8] = [
    (0.00, [0.0, 0.0, 4.0]),
    (0.14, [40.0, 11.0, 84.0]),
    (0.29, [101.0, 21.0, 110.0]),
    (0.43, [159.0, 42.0, 99.0]),
    (0.57, [212.0, 72.0, 66.0]),
    (0.71, [245.0, 125.0, 21.0]),
    (0.86, [250.0, 193.0, 39.0]),
    (1.00, [252.0, 255.0, 164.0]),
];

pub fn build_inferno_lut() -> [[u8; 3]; 256] {
    let mut lut = [[0u8; 3]; 256];
    for (idx, entry) in lut.iter_mut().enumerate() {
        let x = idx as f64 / 255.0;
        let mut seg = 0;
        while seg + 1 < INFERNO_STOPS.len() - 1 && x > INFERNO_STOPS[seg + 1].0 {
            seg += 1;
        }
        let (x0, c0) = INFERNO_STOPS[seg];
        let (x1, c1) = INFERNO_STOPS[seg + 1];
        let t = ((x - x0) / (x1 - x0)).clamp(0.0, 1.0);
        for ch in 0..3 {
            entry[ch] = (c0[ch] + t * (c1[ch] - c0[ch])).round().clamp(0.0, 255.0) as u8;
        }
    }
    lut
}

/// Önceden planlanmış (pre-planned) FFT ve yeniden kullanılabilir tamponlarla çalışan STFT motoru.
/// [ÖĞREN] Rust'ta `fft` planı, Hann penceresi ve Inferno LUT bir kez hesaplanır;
/// her blokta yeni bellek ayırmadan (zero allocation) doğrudan hesaplanır.
pub struct StftEngine {
    config: StftConfig,
    fft: Arc<dyn Fft<f32>>,
    window: Vec<f32>,
    inv_win_power: f32,
    lut: [[u8; 3]; 256],
}

impl StftEngine {
    pub fn new(config: StftConfig) -> Result<Self, String> {
        config.validate()?;
        let mut planner = FftPlanner::<f32>::new();
        let fft = planner.plan_fft_forward(config.fft_size);

        // [FORMÜL] np.hanning(N): w[n] = 0.5 - 0.5 * cos(2*pi*n / (N - 1))
        let denom = (config.fft_size - 1) as f64;
        let window: Vec<f32> = (0..config.fft_size)
            .map(|n| (0.5 - 0.5 * (2.0 * PI * (n as f64) / denom).cos()) as f32)
            .collect();
        let win_power: f64 = window.iter().map(|&w| (w as f64) * (w as f64)).sum();
        let inv_win_power = (1.0 / win_power) as f32;

        Ok(Self {
            config,
            fft,
            window,
            inv_win_power,
            lut: build_inferno_lut(),
        })
    }

    pub fn config(&self) -> &StftConfig {
        &self.config
    }

    /// Ham little-endian `complex64` (<c8) baytlarından 2B dB matrisi `[n_frames * fft_size]` üretir.
    pub fn compute_power_db(&self, raw_bytes: &[u8]) -> Result<(Vec<f32>, usize), String> {
        if raw_bytes.is_empty() || raw_bytes.len() % 8 != 0 {
            return Err(format!(
                "Gecersiz cf32 bayt uzunlugu: {} (8'in kati olmali)",
                raw_bytes.len()
            ));
        }
        let n_samples = raw_bytes.len() / 8;
        let fft_size = self.config.fft_size;
        let hop_size = self.config.hop_size;

        if n_samples < fft_size {
            return Err(format!(
                "IQ ornek sayisi ({n_samples}) fft_size ({fft_size}) degerinden kucuk olamaz"
            ));
        }

        // [ÖĞREN] Little-endian f32 çiftlerini doğrudan kompleks vektöre çevir
        let mut iq = Vec::with_capacity(n_samples);
        for chunk in raw_bytes.chunks_exact(8) {
            let re = f32::from_le_bytes([chunk[0], chunk[1], chunk[2], chunk[3]]);
            let im = f32::from_le_bytes([chunk[4], chunk[5], chunk[6], chunk[7]]);
            iq.push(Complex::new(re, im));
        }

        let n_frames = (n_samples - fft_size) / hop_size + 1;
        let half = fft_size / 2;
        let mut power_db = vec![0.0f32; n_frames * fft_size];
        let mut buf = vec![Complex::new(0.0f32, 0.0f32); fft_size];
        let mut scratch = vec![Complex::new(0.0f32, 0.0f32); self.fft.get_inplace_scratch_len()];

        for frame_idx in 0..n_frames {
            let start = frame_idx * hop_size;
            let src = &iq[start..start + fft_size];
            for i in 0..fft_size {
                let w = self.window[i];
                buf[i] = Complex::new(src[i].re * w, src[i].im * w);
            }

            self.fft.process_with_scratch(&mut buf, &mut scratch);

            // [FORMÜL] fftshift + Parseval güç (dB): P_dB = 10 * log10(|X|^2 / sum(w^2) + 1e-12)
            let row = &mut power_db[frame_idx * fft_size..(frame_idx + 1) * fft_size];
            for k in 0..fft_size {
                let c = buf[k];
                let p = (c.re * c.re + c.im * c.im) * self.inv_win_power + 1e-12;
                let shifted_k = if k < half { k + half } else { k - half };
                row[shifted_k] = 10.0 * p.log10();
            }
        }

        Ok((power_db, n_frames))
    }

    /// 2B dB matrisini sabit `[db_min, db_max]` ölçeğinde bilineer yeniden boyutlandırıp RGB PNG üretir.
    pub fn render_png(&self, power_db: &[f32], n_frames: usize) -> Result<Vec<u8>, String> {
        let src_w = self.config.fft_size;
        let src_h = n_frames;
        let dst_w = self.config.image_width;
        let dst_h = self.config.image_height;

        let db_min = self.config.db_min;
        let inv_span = 255.0 / (self.config.db_max - db_min);

        let mut rgb = vec![0u8; dst_w * dst_h * 3];

        // Yatay (frekans) örnekleme katsayılarını döngü dışında önceden hesapla
        let x_scale = src_w as f32 / dst_w as f32;
        let y_scale = src_h as f32 / dst_h as f32;

        let x_coords: Vec<(usize, usize, f32)> = (0..dst_w)
            .map(|dx| {
                let sx = ((dx as f32 + 0.5) * x_scale - 0.5).clamp(0.0, (src_w - 1) as f32);
                let x0 = sx.floor() as usize;
                let x1 = (x0 + 1).min(src_w - 1);
                (x0, x1, sx - x0 as f32)
            })
            .collect();

        for dy in 0..dst_h {
            let sy = ((dy as f32 + 0.5) * y_scale - 0.5).clamp(0.0, (src_h - 1) as f32);
            let y0 = sy.floor() as usize;
            let y1 = (y0 + 1).min(src_h - 1);
            let fy = sy - y0 as f32;
            let row0 = &power_db[y0 * src_w..(y0 + 1) * src_w];
            let row1 = &power_db[y1 * src_w..(y1 + 1) * src_w];
            let out_row = &mut rgb[dy * dst_w * 3..(dy + 1) * dst_w * 3];

            for (dx, &(x0, x1, fx)) in x_coords.iter().enumerate() {
                let top = row0[x0] + fx * (row0[x1] - row0[x0]);
                let bot = row1[x0] + fx * (row1[x1] - row1[x0]);
                let db = top + fy * (bot - top);
                let lut_idx = ((db - db_min) * inv_span).round().clamp(0.0, 255.0) as usize;
                let c = self.lut[lut_idx];
                let o = dx * 3;
                out_row[o] = c[0];
                out_row[o + 1] = c[1];
                out_row[o + 2] = c[2];
            }
        }

        let mut png_bytes = Vec::with_capacity(dst_w * dst_h);
        {
            let mut encoder = png::Encoder::new(&mut png_bytes, dst_w as u32, dst_h as u32);
            encoder.set_color(png::ColorType::Rgb);
            encoder.set_depth(png::BitDepth::Eight);
            encoder.set_compression(png::Compression::Fast);
            encoder.set_filter(png::FilterType::NoFilter);
            let mut writer = encoder.write_header().map_err(|e| format!("PNG baslik hatasi: {e}"))?;
            writer.write_image_data(&rgb).map_err(|e| format!("PNG yazma hatasi: {e}"))?;
        }
        Ok(png_bytes)
    }

    pub fn iq_bytes_to_png(&self, raw_bytes: &[u8]) -> Result<Vec<u8>, String> {
        let (power_db, n_frames) = self.compute_power_db(raw_bytes)?;
        self.render_png(&power_db, n_frames)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn make_tone_cf32(n_samples: usize, freq_hz: f64, fs_hz: f64) -> Vec<u8> {
        let mut out = Vec::with_capacity(n_samples * 8);
        for n in 0..n_samples {
            let phase = 2.0 * PI * freq_hz * (n as f64) / fs_hz;
            out.extend_from_slice(&(phase.cos() as f32).to_le_bytes());
            out.extend_from_slice(&(phase.sin() as f32).to_le_bytes());
        }
        out
    }

    #[test]
    fn tone_peak_lands_at_expected_fftshift_bin() {
        let engine = StftEngine::new(StftConfig::default()).unwrap();
        let fs = 250_000.0;
        // +62.5 kHz = +fs/4 -> fftshift sonrasi bin = 512 + 256 = 768
        let raw = make_tone_cf32(65_536, 62_500.0, fs);
        let (db, n_frames) = engine.compute_power_db(&raw).unwrap();
        assert_eq!(n_frames, (65_536 - 1024) / 256 + 1);

        let mid_row = &db[(n_frames / 2) * 1024..(n_frames / 2 + 1) * 1024];
        let (peak_bin, &peak_db) = mid_row
            .iter()
            .enumerate()
            .max_by(|a, b| a.1.partial_cmp(b.1).unwrap())
            .unwrap();
        assert!((peak_bin as isize - 768).abs() <= 1, "peak_bin={peak_bin}");
        assert!(peak_db > 20.0, "peak_db={peak_db}");
    }

    #[test]
    fn renders_valid_512x256_rgb_png_with_inferno_lut() {
        let engine = StftEngine::new(StftConfig::default()).unwrap();
        let raw = make_tone_cf32(65_536, -30_000.0, 250_000.0);
        let png_bytes = engine.iq_bytes_to_png(&raw).unwrap();

        // PNG sihirli baytlari
        assert_eq!(&png_bytes[..8], b"\x89PNG\r\n\x1a\n");

        let decoder = png::Decoder::new(png_bytes.as_slice());
        let reader = decoder.read_info().unwrap();
        assert_eq!(reader.info().width, 512);
        assert_eq!(reader.info().height, 256);
        assert_eq!(reader.info().color_type, png::ColorType::Rgb);
    }

    #[test]
    fn rejects_invalid_inputs_and_config() {
        let engine = StftEngine::new(StftConfig::default()).unwrap();
        assert!(engine.compute_power_db(&[1, 2, 3]).is_err());
        assert!(engine.compute_power_db(&vec![0u8; 512 * 8]).is_err());

        let bad = StftConfig { fft_size: 1000, ..Default::default() };
        assert!(StftEngine::new(bad).is_err());
    }
}
