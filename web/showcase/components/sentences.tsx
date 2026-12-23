/** What others do and what we do. Each sentence lights up in its half of the way (lib/follow.ts). */
export function Sentences() {
  return (
    <section data-follows="sentences" aria-label="Why it exists" className="sentences">
      <div data-part="stage" className="sentences-stage">
        <p className="mx-auto max-w-5xl font-display text-sentence text-balance">
          <span data-sentence>Most stock tools give you an answer and ask you to trust it.</span>{" "}
          <span data-sentence>
            MarketLens gives you the number and the filing it came from.
          </span>
        </p>
      </div>
    </section>
  );
}
