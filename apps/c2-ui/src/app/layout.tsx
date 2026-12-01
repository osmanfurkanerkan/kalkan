import type { Metadata } from "next";
import "leaflet/dist/leaflet.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "KALKAN C2 — Spektrum İzleme ve Alarm Merkezi",
  description: "KALKAN-SPEKTRUM MVP-1 Canlı Taktik Komuta-Kontrol Arayüzü",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="tr">
      <body>{children}</body>
    </html>
  );
}
