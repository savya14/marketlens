/** The film about MarketLens. It has sound, so it plays only when somebody asks. `id` names its caption. */
export function Tour({ id }: { id: string }) {
  return (
    <figure className="min-w-0">
      {/* Next adds the folder of the site to links, but not to these two addresses. */}
      <video
        controls
        playsInline
        preload="none"
        width={1920}
        height={1080}
        poster="/marketlens/tour.avif"
        src="/marketlens/tour.mp4"
        aria-describedby={id}
        className="h-auto w-full rounded-window bg-card shadow-window"
      />
      <figcaption id={id} className="mt-4 max-w-text text-caption text-ink-2">
        45 seconds, with a voice and music: one number, the page it comes from, and how you get from one to the other.
        Then a comparison, the dashboard, a sector, and the command that installs the app.
      </figcaption>
    </figure>
  );
}
