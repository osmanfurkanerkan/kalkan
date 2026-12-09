//! KALKAN sensor-ingest-rs kütüphane kökü: BlockAccumulator, MinIO SigV4 ve gRPC Protobuf.

pub mod proto {
    pub mod common_v1 {
        tonic::include_proto!("kalkan.common.v1");
    }
    pub mod spectrum_v1 {
        tonic::include_proto!("kalkan.spectrum.v1");
    }
}

pub mod accumulator;
pub mod s3;
