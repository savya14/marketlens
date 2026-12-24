/** The film of the app. `id` names its caption, which describes it. */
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
        One minute with the app, without sound: a search, the receipt of a number, a comparison, a report,
        the same data from the API, and the command that installs it.
      </figcaption>
    </figure>
  );
}
