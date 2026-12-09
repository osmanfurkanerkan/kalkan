fn main() -> Result<(), Box<dyn std::error::Error>> {
    // [NEDEN] Tek doğru kaynak olan contracts/proto/ dosyalarından derleme zamanında
    //         tip-güvenli Rust Protobuf yapıları üretir (Python/Java/C# ile %100 uyumlu).
    let proto_root = "../../contracts/proto";
    prost_build::Config::new().compile_protos(
        &[
            format!("{proto_root}/kalkan/common/v1/envelope.proto"),
            format!("{proto_root}/kalkan/spectrum/v1/ingest.proto"),
            format!("{proto_root}/kalkan/spectrum/v1/spectrum.proto"),
        ],
        &[proto_root],
    )?;
    println!("cargo:rerun-if-changed={proto_root}");
    Ok(())
}
