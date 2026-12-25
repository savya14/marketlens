import { deflateSync } from "node:zlib";

/**
 * A small writer of PDF files (ISO 32000-1), for the reports that are made with the pages: text in our own fonts, shapes and
 * links. Places are in points from the upper left corner, as on a page of the site.
 */

export const A4 = { width: 595.28, height: 841.89 };

/** What a PDF needs to know about a TrueType font: the drawing of each sign, and how wide it is. */
export class Font {
  readonly ascent: number;
  readonly descent: number;
  readonly box: number[];
  private readonly glyphs = new Map<number, number>();
  /** Its digits of equal width (`tnum`), by the usual ones: in a column they stand below each other. */
  private readonly equal = new Map<number, number>();
  private readonly widths: number[] = [];

  constructor(
    readonly name: string,
    readonly data: Buffer,
    /** What every space gets in addition, in thousandths of the size: the spaces of a headline font are narrow. */
    readonly gap = 0,
  ) {
    const tables = new Map<string, number>();
    for (let at = 0; at < data.readUInt16BE(4); at++) {
      const entry = 12 + at * 16;
      tables.set(data.toString("latin1", entry, entry + 4), data.readUInt32BE(entry + 8));
    }
    const table = (tag: string) => {
      const start = tables.get(tag);
      if (start === undefined) throw new Error(`${name} has no table ${tag}`);
      return start;
    };
    const head = table("head");
    const scale = 1000 / data.readUInt16BE(head + 18);
    this.box = [36, 38, 40, 42].map((at) => Math.round(data.readInt16BE(head + at) * scale));
    const hhea = table("hhea");
    this.ascent = Math.round(data.readInt16BE(hhea + 4) * scale);
    this.descent = Math.round(data.readInt16BE(hhea + 6) * scale);
    const hmtx = table("hmtx");
    const measured = data.readUInt16BE(hhea + 34);
    for (let glyph = 0; glyph < data.readUInt16BE(table("maxp") + 4); glyph++) {
      this.widths.push(data.readUInt16BE(hmtx + Math.min(glyph, measured - 1) * 4) * scale);
    }
    this.readSigns(table("cmap"));
    const rules = tables.get("GSUB");
    if (rules !== undefined) this.readDigits(rules);
  }

  /** The table of signs in format 4, which every font has for the usual ones. */
  private readSigns(cmap: number): void {
    const { data } = this;
    for (let at = 0; at < data.readUInt16BE(cmap + 2); at++) {
      const part = cmap + data.readUInt32BE(cmap + 4 + at * 8 + 4);
      if (data.readUInt16BE(part) !== 4) continue;
      const double = data.readUInt16BE(part + 6);
      for (let segment = 0; segment < double; segment += 2) {
        const last = data.readUInt16BE(part + 14 + segment);
        const first = data.readUInt16BE(part + 16 + double + segment);
        const delta = data.readUInt16BE(part + 16 + 2 * double + segment);
        const place = part + 16 + 3 * double + segment;
        const offset = data.readUInt16BE(place);
        for (let sign = first; sign <= last && sign < 0xffff; sign++) {
          const found = offset === 0 ? sign : data.readUInt16BE(place + offset + (sign - first) * 2);
          if (found !== 0) this.glyphs.set(sign, (found + delta) & 0xffff);
        }
      }
      return;
    }
    throw new Error(`${this.name} has no table of signs that can be read`);
  }

  /** The rule `tnum` of the font: one drawing in place of another. */
  private readDigits(rules: number): void {
    const word = (at: number) => this.data.readUInt16BE(at);
    const features = rules + word(rules + 6);
    const lookups = rules + word(rules + 8);
    for (let at = 0; at < word(features); at++) {
      const entry = features + 2 + at * 6;
      if (this.data.toString("latin1", entry, entry + 4) !== "tnum") continue;
      const lookup = lookups + word(lookups + 2 + word(features + word(entry + 4) + 4) * 2);
      if (word(lookup) !== 1) return;
      const table = lookup + word(lookup + 6);
      this.covered(table + word(table + 2)).forEach((glyph, place) => {
        this.equal.set(glyph, word(table) === 1 ? (glyph + word(table + 4)) & 0xffff : word(table + 6 + place * 2));
      });
      return;
    }
  }

  /** The drawings that a rule is about: a list, or parts of the font. */
  private covered(at: number): number[] {
    const word = (place: number) => this.data.readUInt16BE(place);
    const parts = Array.from({ length: word(at + 2) }, (_, part) => part);
    if (word(at) === 1) return parts.map((part) => word(at + 4 + part * 2));
    return parts.flatMap((part) => {
      const [first, last] = [word(at + 4 + part * 6), word(at + 6 + part * 6)];
      return Array.from({ length: last - first + 1 }, (_, more) => first + more);
    });
  }

  /** A sign that the font does not have is an error: it would be an empty box in the report. */
  glyph(sign: string, inColumn = false): number {
    const glyph = this.glyphs.get(sign.codePointAt(0)!);
    if (glyph === undefined) throw new Error(`${this.name} has no "${sign}"`);
    return (inColumn ? this.equal.get(glyph) : undefined) ?? glyph;
  }

  widthOf(glyph: number): number {
    return this.widths[glyph] ?? 0;
  }

  /** How wide a text is, in points. */
  measure(text: string, size: number, inColumn = false): number {
    const width = (sign: string) => this.widthOf(this.glyph(sign, inColumn)) + (sign === " " ? this.gap : 0);
    return ([...text].reduce((sum, sign) => sum + width(sign), 0) * size) / 1000;
  }

  /** The text in lines that are not wider than `width`. */
  wrap(text: string, size: number, width: number): string[] {
    const lines: string[] = [];
    let line = "";
    for (const word of text.split(" ")) {
      const longer = line ? `${line} ${word}` : word;
      if (line && this.measure(longer, size) > width) {
        lines.push(line);
        line = word;
      } else line = longer;
    }
    return [...lines, line];
  }
}

export type Words = {
  font: Font;
  size: number;
  /** "#rrggbb" */
  colour: string;
  align?: "left" | "right";
  /** With the digits of equal width. */
  inColumn?: boolean;
};

type Page = { drawn: string[]; links: { box: number[]; url: string }[] };

const n = (value: number) => String(Math.round(value * 1000) / 1000);
const paint = (colour: string) =>
  [1, 3, 5].map((at) => n(Number.parseInt(colour.slice(at, at + 2), 16) / 255)).join(" ");
const hex = (glyph: number) => glyph.toString(16).padStart(4, "0");
const inUtf16 = (text: string) => `<feff${Buffer.from(text, "utf16le").swap16().toString("hex")}>`;
const quoted = (text: string) => `(${text.replace(/[\\()]/g, "\\$&")})`;

export class Pdf {
  private readonly pages: Page[] = [];
  /** The signs that are used of each font. */
  private readonly used = new Map<Font, Map<number, string>>();

  constructor(private readonly about: { title: string; subject: string; made?: string }) {}

  get length(): number {
    return this.pages.length;
  }

  addPage(): void {
    this.pages.push({ drawn: [], links: [] });
  }

  private at(page = this.length - 1): Page {
    const found = this.pages[page];
    if (!found) throw new Error(`There is no page ${page + 1}`);
    return found;
  }

  /** One line of text; `y` is the line that it stands on. It returns how wide the text is. */
  text(text: string, x: number, y: number, look: Words, page?: number): number {
    const { font, size, colour, align = "left", inColumn = false } = look;
    const width = font.measure(text, size, inColumn);
    const used = this.used.get(font) ?? new Map<number, string>();
    this.used.set(font, used);
    const pieces = [...text].map((sign) => {
      const glyph = font.glyph(sign, inColumn);
      used.set(glyph, sign);
      return sign === " " && font.gap ? `<${hex(glyph)}>${n(-font.gap)}` : `<${hex(glyph)}>`;
    });
    const left = align === "right" ? x - width : x;
    this.at(page).drawn.push(
      `BT /${font.name} ${n(size)} Tf ${paint(colour)} rg ${n(left)} ${n(A4.height - y)} Td [${pieces.join("")}] TJ ET`,
    );
    return width;
  }

  box(x: number, y: number, width: number, height: number, colour: string, page?: number): void {
    this.at(page).drawn.push(`${paint(colour)} rg ${n(x)} ${n(A4.height - y - height)} ${n(width)} ${n(height)} re f`);
  }

  /** A shape from the `d` of an SVG path, with its upper left corner at (x, y). */
  shape(d: string, x: number, y: number, scale: number, colour: string): void {
    this.at().drawn.push(
      `q ${paint(colour)} rg ${n(scale)} 0 0 ${n(-scale)} ${n(x)} ${n(A4.height - y)} cm ${shapeOf(d)} f Q`,
    );
  }

  link(x: number, y: number, width: number, height: number, url: string): void {
    this.at().links.push({ box: [x, A4.height - y - height, x + width, A4.height - y], url });
  }

  finish(): Buffer {
    const parts: Buffer[] = [Buffer.from("%PDF-1.7\n%\xe2\xe3\xcf\xd3\n", "latin1")];
    const places: number[] = [];
    let length = parts[0]!.length;
    const push = (part: Buffer) => {
      parts.push(part);
      length += part.length;
    };
    let last = 0;
    const next = () => ++last;
    const write = (id: number, body: string, stream?: Buffer) => {
      places[id] = length;
      if (!stream) return push(Buffer.from(`${id} 0 obj\n${body}\nendobj\n`, "latin1"));
      const packed = deflateSync(stream, { level: 9 });
      push(
        Buffer.from(`${id} 0 obj\n<<${body}/Filter/FlateDecode/Length ${packed.length}>>\nstream\n`, "latin1"),
      );
      push(packed);
      push(Buffer.from("\nendstream\nendobj\n", "latin1"));
    };

    const [catalog, tree, info] = [next(), next(), next()];
    const fonts = [...this.used].map(([font, used]) => {
      const [id, below, descriptor, file, signs] = [next(), next(), next(), next(), next()];
      const glyphs = [...used].sort(([one], [other]) => one - other);
      write(id, `<</Type/Font/Subtype/Type0/BaseFont/${font.name}/Encoding/Identity-H/DescendantFonts[${below} 0 R]/ToUnicode ${signs} 0 R>>`);
      const widths = glyphs.map(([glyph]) => `${glyph}[${n(font.widthOf(glyph))}]`).join("");
      write(below, `<</Type/Font/Subtype/CIDFontType2/BaseFont/${font.name}/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>/FontDescriptor ${descriptor} 0 R/CIDToGIDMap/Identity/W[${widths}]>>`);
      write(descriptor, `<</Type/FontDescriptor/FontName/${font.name}/Flags 4/FontBBox[${font.box.join(" ")}]/ItalicAngle 0/Ascent ${font.ascent}/Descent ${font.descent}/CapHeight ${font.ascent}/StemV 90/FontFile2 ${file} 0 R>>`);
      write(file, `/Length1 ${font.data.length}`, font.data);
      write(signs, "", Buffer.from(signsOf(glyphs), "latin1"));
      return `/${font.name} ${id} 0 R`;
    });
    const pages = this.pages.map(({ drawn, links }) => {
      const [id, content] = [next(), next()];
      const notes = links.map(({ box, url }) => {
        const note = next();
        write(note, `<</Type/Annot/Subtype/Link/Rect[${box.map(n).join(" ")}]/Border[0 0 0]/A<</S/URI/URI${quoted(url)}>>>>`);
        return `${note} 0 R`;
      });
      write(id, `<</Type/Page/Parent ${tree} 0 R/MediaBox[0 0 ${A4.width} ${A4.height}]/Resources<</Font<<${fonts.join("")}>>>>/Contents ${content} 0 R/Annots[${notes.join(" ")}]>>`);
      write(content, "", Buffer.from(drawn.join("\n"), "latin1"));
      return `${id} 0 R`;
    });
    write(tree, `<</Type/Pages/Count ${pages.length}/Kids[${pages.join(" ")}]>>`);
    write(catalog, `<</Type/Catalog/Pages ${tree} 0 R/Lang(en-US)/ViewerPreferences<</DisplayDocTitle true>>>>`);
    const { title, subject, made } = this.about;
    const day = made ? `/CreationDate(D:${made.replaceAll("-", "")}000000Z)` : "";
    write(info, `<</Title${inUtf16(title)}/Subject${inUtf16(subject)}/Author(MarketLens)${day}>>`);

    const table = length;
    const entries = places.slice(1).map((place) => `${String(place).padStart(10, "0")} 00000 n \n`);
    push(
      Buffer.from(
        `xref\n0 ${last + 1}\n0000000000 65535 f \n${entries.join("")}trailer\n<</Size ${last + 1}/Root ${catalog} 0 R/Info ${info} 0 R>>\nstartxref\n${table}\n%%EOF\n`,
        "latin1",
      ),
    );
    return Buffer.concat(parts);
  }
}

/** Which sign each drawing stands for, so that text can be searched, copied and read aloud. */
function signsOf(glyphs: [number, string][]): string {
  const blocks: string[] = [];
  for (let at = 0; at < glyphs.length; at += 100) {
    const some = glyphs.slice(at, at + 100);
    const lines = some.map(([glyph, sign]) => `<${hex(glyph)}><${hex(sign.codePointAt(0)!)}>`);
    blocks.push(`${some.length} beginbfchar\n${lines.join("\n")}\nendbfchar`);
  }
  return `/CIDInit/ProcSet findresource begin 12 dict begin begincmap
/CIDSystemInfo<</Registry(Adobe)/Ordering(UCS)/Supplement 0>>def
/CMapName/Adobe-Identity-UCS def /CMapType 2 def
1 begincodespacerange <0000><ffff> endcodespacerange
${blocks.join("\n")}
endcmap CMapName currentdict/CMap defineresource pop end end`;
}

/** The commands of an SVG path that our mark uses (M, H, V, A and Z, all from the corner) as those of a PDF. */
export function shapeOf(d: string): string {
  let [x, y] = [0, 0];
  const drawn: string[] = [];
  for (const [, command, rest] of d.matchAll(/([A-Za-z])([^A-Za-z]*)/g)) {
    const numbers = (rest!.match(/-?\d*\.?\d+/g) ?? []).map(Number);
    if (command === "Z") drawn.push("h");
    else if (command === "M") {
      [x, y] = numbers as [number, number];
      drawn.push(`${n(x)} ${n(y)} m`);
    } else if (command === "H" || command === "V") {
      if (command === "H") x = numbers[0]!;
      else y = numbers[0]!;
      drawn.push(`${n(x)} ${n(y)} l`);
    } else if (command === "A") {
      for (let at = 0; at < numbers.length; at += 7) {
        const [radius, , , large, sweep, toX, toY] = numbers.slice(at, at + 7) as [
          number, number, number, number, number, number, number,
        ];
        drawn.push(...arc([x, y], [toX, toY], radius, large === 1, sweep === 1));
        [x, y] = [toX, toY];
      }
    } else throw new Error(`No drawing for "${command}" in a path`);
  }
  return drawn.join(" ");
}

/** A part of a circle as curves of at most a quarter each. */
function arc(from: [number, number], to: [number, number], radius: number, large: boolean, sweep: boolean): string[] {
  const [dx, dy] = [(to[0] - from[0]) / 2, (to[1] - from[1]) / 2];
  const half = Math.hypot(dx, dy);
  const r = Math.max(radius, half);
  const away = (Math.sqrt(r * r - half * half) / half) * (large === sweep ? -1 : 1);
  const [cx, cy] = [from[0] + dx - dy * away, from[1] + dy + dx * away];
  const start = Math.atan2(from[1] - cy, from[0] - cx);
  let turn = Math.atan2(to[1] - cy, to[0] - cx) - start;
  if (sweep && turn < 0) turn += 2 * Math.PI;
  if (!sweep && turn > 0) turn -= 2 * Math.PI;
  const count = Math.ceil(Math.abs(turn) / (Math.PI / 2) - 1e-9);
  const step = turn / count;
  const reach = (4 / 3) * Math.tan(step / 4) * r;
  return Array.from({ length: count }, (_, at) => {
    const [a, b] = [start + at * step, start + (at + 1) * step];
    const points = [
      cx + r * Math.cos(a) - reach * Math.sin(a),
      cy + r * Math.sin(a) + reach * Math.cos(a),
      cx + r * Math.cos(b) + reach * Math.sin(b),
      cy + r * Math.sin(b) - reach * Math.cos(b),
      cx + r * Math.cos(b),
      cy + r * Math.sin(b),
    ];
    return `${points.map(n).join(" ")} c`;
  });
}
