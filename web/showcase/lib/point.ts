/**
 * Marks the piece of a drawing under the pointer with `data-on`, together with the ones of the same `data-with`, and
 * writes its name below the drawing. The stylesheet does the rest: the piece comes out, and the others step back.
 * A finger has no place where it rests, so what it touched stays until it touches something else.
 */
export function namePieces(page: HTMLElement): () => void {
  let marked: Element[] = [];
  let current: Element | null = null;

  const point = (piece: Element | null) => {
    if (piece === current) return;
    current?.closest(".drawing")?.removeAttribute("data-pointed");
    for (const each of marked) each.removeAttribute("data-on");
    current = piece;
    marked = [];
    const drawing = piece?.closest(".drawing");
    if (!piece || !drawing) return;
    const group = piece.getAttribute("data-with");
    marked = group ? [...drawing.querySelectorAll(`[data-with="${group}"]`)] : [piece];
    for (const each of marked) each.setAttribute("data-on", "");
    const name = drawing.querySelector(".drawing-name");
    if (name) name.textContent = piece.getAttribute("data-name");
    drawing.setAttribute("data-pointed", "");
    if (piece.querySelector(".again")) piece.setAttribute("data-again", "");
  };

  const over = ({ target }: Event) => point(target instanceof Element ? target.closest(".drawing [data-name]") : null);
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
