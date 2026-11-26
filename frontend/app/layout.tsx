import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Instrument_Serif, Inter } from "next/font/google";

import { AppShell } from "@/components/shell/AppShell";
import { api } from "@/lib/api";
import type { EngineConfig } from "@/lib/types";

import "./globals.css";

const display = Instrument_Serif({
  subsets: ["latin"],
  weight: "400",
  style: ["normal", "italic"],
  variable: "--font-display-serif",
  display: "swap",
});

const sans = Inter({
  subsets: ["latin"],
  variable: "--font-sans-inter",
  display: "swap",
});

const mono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-mono-plex",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "Lullaroo — Audio Drama Studio",
    template: "%s · Lullaroo",
  },
  description:
    "A LangGraph multi-agent studio for daily audio drama: brief the room, hold the gates, ship to canon.",
  applicationName: "Lullaroo",
  authors: [{ name: "Lullaroo Studio" }],
  openGraph: {
    title: "Lullaroo — Audio Drama Studio",
    description:
      "Brief a room of specialist agents, review at every gate, and ship an episode of audio drama with picture.",
    type: "website",
  },
};

export const viewport: Viewport = {
  themeColor: "#0b0a09",
  colorScheme: "dark",
};

export const dynamic = "force-dynamic";

async function loadEngine(): Promise<EngineConfig | null> {
  try {
    const config = await api.config();
    return config.engine;
  } catch {
    return null;
  }
}

export default async function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const engine = await loadEngine();
  return (
    <html
      lang="en"
      className={`${display.variable} ${sans.variable} ${mono.variable}`}
      suppressHydrationWarning
    >
      <body className="min-h-screen antialiased">
        <AppShell engine={engine}>{children}</AppShell>
      </body>
    </html>
  );
}
