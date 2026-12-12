import Link from "next/link";

const links = [
  { href: "/ai/discovery", title: "Discovery & research", description: "Discover niche topics and verify claims" },
  { href: "/ai/studio", title: "Content Studio", description: "Turn researched topics into strategies, scripts, storyboards & metadata" },
  { href: "/ai/settings", title: "AI settings", description: "Provider status, models and usage" },
  { href: "/ai/playground", title: "AI playground", description: "Generate structured content ideas" },
];

export default function Home() {
  return (
    <main className="mx-auto max-w-5xl px-6 py-12">
      <h1 className="text-3xl font-semibold tracking-tight">CreatorOS</h1>
      <p className="mt-3 text-zinc-400">Content operating system — AI foundation.</p>
      <div className="mt-10 grid gap-4 sm:grid-cols-2">
        {links.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            className="rounded-lg border border-zinc-800 p-5 transition-colors hover:border-zinc-600"
          >
            <h2 className="font-medium">{link.title}</h2>
            <p className="mt-1 text-sm text-zinc-500">{link.description}</p>
          </Link>
        ))}
      </div>
    </main>
  );
}
