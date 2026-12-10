import type { Metadata } from "next";
import ApiProvider from "@/components/ApiProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "CreatorOS",
    template: "%s | CreatorOS",
  },
  description: "AI content operating system: discover, research, generate, render, approve and publish original content.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-zinc-950 text-zinc-100 antialiased">
        <ApiProvider>{children}</ApiProvider>
      </body>
    </html>
  );
}
