import { LocalServiceStatus } from "./LocalServiceStatus";

export function App() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center px-8 py-16">
      <p className="mb-5 text-sm font-medium uppercase tracking-widest text-emerald-300">
        Your media, remembered
      </p>
      <h1 className="mb-6 text-5xl font-semibold tracking-tight">MediaMark</h1>
      <p className="max-w-xl text-lg leading-relaxed text-zinc-300">
        A private place for what you watch and listen to.
      </p>
      <section aria-labelledby="setup-title" className="mt-12 rounded-2xl border border-white/15 p-6">
        <h2 id="setup-title" className="text-xl font-medium">Getting started</h2>
        <p className="mt-3 max-w-xl leading-relaxed text-zinc-300">
          Playback tracking is being built. No players are connected and no activity is being collected.
        </p>
        <LocalServiceStatus />
      </section>
    </main>
  );
}
