import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Rekening Koranin",
  description: "Bank statement extraction workspace",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

