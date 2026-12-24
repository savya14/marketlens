/** The drawing that a piece, or a row beside it, belongs to. */
const drawingOf = (piece: Element) => (piece.closest("[data-stage]") ?? piece).querySelector(".drawing") ?? piece.closest(".drawing");

/**
 * Marks the piece of a drawing under the pointer with `data-on`, together with the ones of the same `data-with`, and
 * writes its name below the drawing. The stylesheet does the rest: the piece comes out, and the others step back.
 * A list beside the drawing can belong to it (`data-stage` around both): a row with `data-points` and the piece of that
 * `data-with` are marked together, wherever the pointer is.
 * A finger has no place where it rests, so what it touched stays until it touches something else.
 */
export function namePieces(page: HTMLElement): () => void {
  let marked: Element[] = [];
  let current: Element | null = null;

  const point = (piece: Element | null) => {
    if (piece === current) return;
    if (current) drawingOf(current)?.removeAttribute("data-pointed");
    for (const each of marked) each.removeAttribute("data-on");
    current = piece;
    marked = [];
    const drawing = piece && drawingOf(piece);
    if (!piece || !drawing) return;
    const group = piece.getAttribute("data-with") ?? piece.getAttribute("data-points");
    const around = piece.closest("[data-stage]") ?? drawing;
    marked = group
      ? [...around.querySelectorAll(`[data-with="${group}"], [data-points="${group}"]`)]
      : [piece];
    for (const each of marked) each.setAttribute("data-on", "");
    const name = drawing.querySelector(".drawing-name");
    const named = marked.find((each) => each.matches("[data-name]"));
    if (name) name.textContent = named?.getAttribute("data-name") ?? "";
    drawing.setAttribute("data-pointed", "");
    if (piece.querySelector(".again")) piece.setAttribute("data-again", "");
  };

  const over = ({ target }: Event) => point(target instanceof Element ? target.closest(".drawing [data-name], [data-stage] [data-points]") : null);
  const leave = ({ pointerType }: PointerEvent) => {
    if (pointerType === "mouse") point(null);
  };
  // What runs once more may end, also if the pointer has left it.
  const ended = ({ target }: Event) => {
    if (target instanceof Element && target.matches(".again")) target.closest("[data-again]")?.removeAttribute("data-again");
  };
  page.addEventListener("pointerover", over);
  page.addEventListener("animationend", ended);
  page.addEventListener("pointerleave", leave);
  return () => {
    page.removeEventListener("pointerover", over);
    page.removeEventListener("animationend", ended);
    page.removeEventListener("pointerleave", leave);
    point(null);
  };
}
