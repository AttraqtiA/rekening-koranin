import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Rekening Koranin — AI Bank Statement Extractor",
  description:
    "Transform Indonesian bank statements (BCA, Mandiri, BRI) into structured CSV/XLSX spreadsheets using a custom YOLOv12 + PaddleOCR deep learning pipeline. All processing is done locally.",
  keywords: [
    "rekening koran",
    "bank statement extractor",
    "OCR",
    "YOLOv12",
    "PaddleOCR",
    "BCA",
    "Mandiri",
    "Indonesia",
  ],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="dark" style={{ scrollBehavior: "smooth" }}>
      <head>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </head>
      <body>{children}</body>
    </html>
  );
}
