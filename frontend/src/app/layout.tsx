import type { Metadata, Viewport } from "next";
import { GeistSans } from "geist/font/sans";
import { Providers } from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Kalmo", template: "%s · Kalmo" },
  description: "Calorie and macro tracking that learns your real energy expenditure.",
  applicationName: "Kalmo",
  appleWebApp: { capable: true, title: "Kalmo", statusBarStyle: "black-translucent" },
  formatDetection: { telephone: false },
  // Next only writes the standard name; older iPhones look for this one.
  other: { "apple-mobile-web-app-capable": "yes" },
};

export const viewport: Viewport = {
  themeColor: "#09090f",
  colorScheme: "dark",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  // Android shrinks the page for the keyboard rather than covering it. iOS ignores this; see
  // lib/viewport.ts for how it's handled there.
  interactiveWidget: "resizes-content",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${GeistSans.variable} antialiased`}>
      <body className="min-h-dvh">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
