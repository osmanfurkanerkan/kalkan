//! Hafif, saf-Rust AWS SigV4 MinIO (S3) istemcisi (OpenSSL yok, sıfır şişkin SDK bağımlılığı).

use chrono::Utc;
use hmac::{Hmac, Mac};
use reqwest::Client;
use sha2::{Digest, Sha256};

type HmacSha256 = Hmac<Sha256>;

#[derive(Clone)]
pub struct MinioClient {
    endpoint: String,
    host_header: String,
    access_key: String,
    secret_key: String,
    region: String,
    http: Client,
}

impl MinioClient {
    pub fn new(endpoint: impl Into<String>, access_key: impl Into<String>, secret_key: impl Into<String>) -> Self {
        let endpoint = endpoint.into().trim_end_matches('/').to_string();
        let host_header = endpoint
            .trim_start_matches("http://")
            .trim_start_matches("https://")
            .to_string();
        Self {
            endpoint,
            host_header,
            access_key: access_key.into(),
            secret_key: secret_key.into(),
            region: "us-east-1".to_string(),
            http: Client::new(),
        }
    }

    pub async fn get_bytes(&self, bucket: &str, key: &str) -> Result<Vec<u8>, String> {
        let path = format!("/{}/{}", bucket, key.trim_start_matches('/'));
        let url = format!("{}{}", self.endpoint, path);
        let (amz_date, payload_hash, auth) = self.sign_request("GET", &path, &[]);

        let resp = self
            .http
            .get(&url)
            .header("host", &self.host_header)
            .header("x-amz-date", amz_date)
            .header("x-amz-content-sha256", payload_hash)
            .header("authorization", auth)
            .send()
            .await
            .map_err(|e| format!("MinIO GET ag hatasi: {e}"))?;

        if !resp.status().is_success() {
            return Err(format!("MinIO GET HTTP {} ({path})", resp.status()));
        }
        resp.bytes()
            .await
            .map(|b| b.to_vec())
            .map_err(|e| format!("MinIO GET govde hatasi: {e}"))
    }

    pub async fn put_bytes(&self, bucket: &str, key: &str, data: &[u8], content_type: &str) -> Result<(), String> {
        let path = format!("/{}/{}", bucket, key.trim_start_matches('/'));
        let url = format!("{}{}", self.endpoint, path);
        let (amz_date, payload_hash, auth) = self.sign_request("PUT", &path, data);

        let resp = self
            .http
            .put(&url)
            .header("host", &self.host_header)
            .header("content-type", content_type)
            .header("x-amz-date", amz_date)
            .header("x-amz-content-sha256", payload_hash)
            .header("authorization", auth)
            .body(data.to_vec())
            .send()
            .await
            .map_err(|e| format!("MinIO PUT ag hatasi: {e}"))?;

        if !resp.status().is_success() {
            let status = resp.status();
            let body = resp.text().await.unwrap_or_default();
            return Err(format!("MinIO PUT HTTP {status} ({path}): {body}"));
        }
        Ok(())
    }

    fn sign_request(&self, method: &str, canonical_uri: &str, payload: &[u8]) -> (String, String, String) {
        let now = Utc::now();
        let amz_date = now.format("%Y%m%dT%H%M%SZ").to_string();
        let date_stamp = now.format("%Y%m%d").to_string();
        let payload_hash = sha256_hex(payload);

        let canonical_headers = format!(
            "host:{}\nx-amz-content-sha256:{}\nx-amz-date:{}\n",
            self.host_header, payload_hash, amz_date
        );
        let signed_headers = "host;x-amz-content-sha256;x-amz-date";
        let canonical_request = format!(
            "{method}\n{canonical_uri}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
        );

        let credential_scope = format!("{date_stamp}/{}/s3/aws4_request", self.region);
        let string_to_sign = format!(
            "AWS4-HMAC-SHA256\n{amz_date}\n{credential_scope}\n{}",
            sha256_hex(canonical_request.as_bytes())
        );

        let k_date = hmac_sha256(format!("AWS4{}", self.secret_key).as_bytes(), date_stamp.as_bytes());
        let k_region = hmac_sha256(&k_date, self.region.as_bytes());
        let k_service = hmac_sha256(&k_region, b"s3");
        let k_signing = hmac_sha256(&k_service, b"aws4_request");
        let signature = hex::encode(hmac_sha256(&k_signing, string_to_sign.as_bytes()));

        let authorization = format!(
            "AWS4-HMAC-SHA256 Credential={}/{credential_scope}, SignedHeaders={signed_headers}, Signature={signature}",
            self.access_key
        );
        (amz_date, payload_hash, authorization)
    }
}

fn sha256_hex(data: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(data);
    hex::encode(hasher.finalize())
}

fn hmac_sha256(key: &[u8], data: &[u8]) -> Vec<u8> {
    let mut mac = HmacSha256::new_from_slice(key).expect("HMAC anahtar uzunlugu gecerli");
    mac.update(data);
    mac.finalize().into_bytes().to_vec()
}
