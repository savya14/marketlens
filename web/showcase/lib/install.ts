/**
 * What the page about installing says, taken from ops/install.sh and docs/specs/launch.md 2. A test compares both with
 * the script.
 */

/** Where the script puts the app, and where the app answers. */
export const APP_FOLDER = "~/marketlens";
export const APP_ADDRESS = "http://localhost:8080";
/** Another port, for a computer on which 8080 is taken. */
export const OTHER_PORT = 9000;

export const NEEDS = [
  ["macOS or Linux", "on your own computer"],
  ["Docker", "it runs in containers"],
  ["2 GB of memory", "while it runs"],
  ["7 GB of disk", "with the data of 50 companies"],
] as const;

/** Without a command of its own, it is the one that installs. */
export type Care = { title: string; about: string; command?: string };

const inFolder = (command: string) => `cd ${APP_FOLDER} && ${command}`;

/** What one does with an app that is installed. */
export const CARE: Care[] = [
  {
    title: "Stop it",
    about: "Its data stays. Nothing runs until you start it again.",
    command: inFolder("docker compose stop"),
  },
  {
    title: "Start it",
    about: `Then open ${APP_ADDRESS.replace("http://", "")}. It does not start by itself with your computer.`,
    command: inFolder("docker compose up -d --wait"),
  },
  {
    title: "Update it",
    about: "Run the command at the top of this page again. Your data stays.",
  },
  {
    title: "Remove it",
    about: `This deletes the app and its data. Then delete the folder ${APP_FOLDER}. The images it downloaded stay in Docker until you delete them there.`,
    command: inFolder("docker compose down -v"),
  },
];
