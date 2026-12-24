import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { APP_ADDRESS, APP_FOLDER, CARE, NEEDS } from "@/showcase/lib/install";

const script = readFileSync("../ops/install.sh", "utf8");
const numberOf = (name: string) => Number(new RegExp(`^${name}=(\\d+)`, "m").exec(script)?.[1]);

describe("the page about installing", () => {
  it("has the commands that the script prints at its end", () => {
    const commands = CARE.flatMap(({ command }) => command ?? []);
    expect(commands).toHaveLength(3);
    for (const command of commands) {
      const [folder, told] = command.split(" && ");
      expect(folder).toBe(`cd ${APP_FOLDER}`);
      expect(script).toContain(`  ${told}`);
    }
    expect(script).toContain("Update it with the command that installed it.");
  });

  it("names the folder and the port that the script takes by itself", () => {
    expect(script).toContain(`folder="\${MARKETLENS_DIR:-$HOME/${APP_FOLDER.slice(2)}}"`);
    expect(script).toContain(`port="\${port:-${new URL(APP_ADDRESS).port}}"`);
  });

  it("asks for as much as the script does", () => {
    const needs = NEEDS.map(([need]) => need);
    expect(needs).toContain(`${numberOf("MEMORY_BYTES") / 1e9} GB of memory`);
    expect(needs).toContain(`${numberOf("DISK_KILOBYTES") / 1e6} GB of disk`);
  });
});
