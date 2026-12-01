import { GetObjectCommand, S3Client } from "@aws-sdk/client-s3";
import { NextRequest, NextResponse } from "next/server";

// [NEDEN] MinIO bucket'ı halka açık (public) yapılmaz; spektrogram PNG'leri
// yalnızca Next.js sunucu tarafı kimlik doğrulamalı S3 istemcisiyle çekilip aktarılır.
const s3 = new S3Client({
  endpoint: process.env.MINIO_ENDPOINT || "http://minio:9000",
  region: "us-east-1",
  forcePathStyle: true,
  credentials: {
    accessKeyId: process.env.MINIO_ROOT_USER || "kalkan_minio",
    secretAccessKey: process.env.MINIO_ROOT_PASS || "kalkan_minio_local_dev",
  },
});

export async function GET(req: NextRequest) {
  const key = req.nextUrl.searchParams.get("key");
  const bucket = req.nextUrl.searchParams.get("bucket") || "kalkan-spectrograms";

  if (!key || key.includes("..")) {
    return NextResponse.json({ error: "Gecersiz object key" }, { status: 400 });
  }

  try {
    const resp = await s3.send(new GetObjectCommand({ Bucket: bucket, Key: key }));
    const bytes = await resp.Body?.transformToByteArray();
    if (!bytes) {
      return NextResponse.json({ error: "Bos dosya" }, { status: 404 });
    }
    return new NextResponse(Buffer.from(bytes), {
      status: 200,
      headers: {
        "Content-Type": "image/png",
        "Cache-Control": "public, max-age=300",
      },
    });
  } catch (err) {
    return NextResponse.json(
      { error: `Spektrogram okunamadi: ${String(err)}` },
      { status: 502 }
    );
  }
}
