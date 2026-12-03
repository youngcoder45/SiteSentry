import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SiteSentry | Construction Site Intelligence & Material Verification",
  description:
    "Evidence-backed multimodal verification connecting physical construction observations with digital project records.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
