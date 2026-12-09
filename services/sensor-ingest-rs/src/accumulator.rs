//! Sabit boyutlu IQ bloklayıcı (65,536 complex64 örnek = 512 KiB — FR-A01).
//!
//! [ÖĞREN] Rust'ta `Vec<u8>` tamponu tek sahibe aittir; `drain(..bytes)` sıfır GC ile
//! bloğu kesip sahiplenir ve kalan artıkları tamponda korur.

use prost_types::Timestamp;
use uuid::Uuid;

#[derive(Debug, Clone)]
pub struct IqBlock {
    pub sensor_id: String,
    pub session_id: String,
    pub block_id: String,
    pub start_ts: Option<Timestamp>,
    pub duration_ms: u32,
    pub center_freq_hz: f64,
    pub sample_rate_hz: f64,
    pub sample_count: u32,
    pub object_key: String,
    pub payload_bytes: Vec<u8>,
}

pub struct BlockAccumulator {
    sensor_id: String,
    session_id: String,
    center_freq_hz: f64,
    sample_rate_hz: f64,
    block_samples: usize,
    buffer: Vec<u8>,
    current_start_ts: Option<Timestamp>,
}

impl BlockAccumulator {
    pub fn new(
        sensor_id: String,
        session_id: String,
        center_freq_hz: f64,
        sample_rate_hz: f64,
        block_samples: usize,
    ) -> Self {
        Self {
            sensor_id,
            session_id,
            center_freq_hz,
            sample_rate_hz,
            block_samples: block_samples.max(1),
            buffer: Vec::with_capacity(block_samples * 8),
            current_start_ts: None,
        }
    }

    pub fn push(&mut self, bytes: &[u8], captured_at: Option<Timestamp>) -> Result<Vec<IqBlock>, String> {
        if bytes.len() % 8 != 0 {
            return Err(format!("Gecersiz IQ bayt uzunlugu: {} (8'in kati olmali)", bytes.len()));
        }
        if self.buffer.is_empty() && !bytes.is_empty() {
            self.current_start_ts = captured_at;
        }
        self.buffer.extend_from_slice(bytes);

        let block_bytes = self.block_samples * 8;
        let mut ready = Vec::new();
        while self.buffer.len() >= block_bytes {
            let chunk: Vec<u8> = self.buffer.drain(..block_bytes).collect();
            let ts = self.current_start_ts.take();
            ready.push(self.make_block(chunk, ts));
        }
        Ok(ready)
    }

    pub fn flush(&mut self) -> Option<IqBlock> {
        if self.buffer.is_empty() {
            return None;
        }
        let chunk = std::mem::take(&mut self.buffer);
        let ts = self.current_start_ts.take();
        Some(self.make_block(chunk, ts))
    }

    fn make_block(&self, payload_bytes: Vec<u8>, start_ts: Option<Timestamp>) -> IqBlock {
        let sample_count = (payload_bytes.len() / 8) as u32;
        let duration_ms = if self.sample_rate_hz > 0.0 {
            ((sample_count as f64 / self.sample_rate_hz) * 1000.0).round().max(1.0) as u32
        } else {
            1
        };
        let block_id = Uuid::new_v4().to_string();
        // [DİKKAT] Python sensor-ingest ile BİREBİR aynı MinIO anahtar biçimi (detector-svc DDC uyumu)
        let object_key = format!("sensors/{}/{}/{}.cf32", self.sensor_id, self.session_id, block_id);

        IqBlock {
            sensor_id: self.sensor_id.clone(),
            session_id: self.session_id.clone(),
            block_id,
            start_ts,
            duration_ms,
            center_freq_hz: self.center_freq_hz,
            sample_rate_hz: self.sample_rate_hz,
            sample_count,
            object_key,
            payload_bytes,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn splits_stream_into_fixed_blocks_and_flushes_tail() {
        let mut acc = BlockAccumulator::new("S1".into(), "sess-1".into(), 433_000_000.0, 250_000.0, 1000);
        // 2500 ornek = 2 tam blok + 500 ornek artik
        let data = vec![0u8; 2500 * 8];
        let ready = acc.push(&data, None).unwrap();
        assert_eq!(ready.len(), 2);
        assert_eq!(ready[0].sample_count, 1000);
        assert!(ready[0].object_key.starts_with("sensors/S1/sess-1/"));
        assert!(ready[0].object_key.ends_with(".cf32"));

        let tail = acc.flush().unwrap();
        assert_eq!(tail.sample_count, 500);
        assert!(acc.flush().is_none());
    }

    #[test]
    fn rejects_non_multiple_of_8_bytes() {
        let mut acc = BlockAccumulator::new("S1".into(), "sess-1".into(), 433e6, 250e3, 100);
        assert!(acc.push(&[1, 2, 3], None).is_err());
    }
}
