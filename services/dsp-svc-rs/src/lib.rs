//! KALKAN dsp-svc-rs kütüphane kökü: STFT/FFT, Inferno LUT PNG, MinIO SigV4 ve Protobuf.

pub mod proto {
    pub mod common_v1 {
        include!(concat!(env!("OUT_DIR"), "/kalkan.common.v1.rs"));
    }
    pub mod spectrum_v1 {
        include!(concat!(env!("OUT_DIR"), "/kalkan.spectrum.v1.rs"));
    }
}

pub mod s3;
pub mod stft;
