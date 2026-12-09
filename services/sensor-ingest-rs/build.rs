fn main() -> Result<(), Box<dyn std::error::Error>> {
    let proto_root = "../../contracts/proto";
    tonic_build::configure()
        .build_server(true)
        .build_client(false)
        .compile_protos(
            &[
                format!("{proto_root}/kalkan/common/v1/envelope.proto"),
                format!("{proto_root}/kalkan/spectrum/v1/ingest.proto"),
            ],
            &[proto_root],
        )?;
    println!("cargo:rerun-if-changed={proto_root}");
    Ok(())
}
