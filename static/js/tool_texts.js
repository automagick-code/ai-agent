// What a built-in tool is called and what it does, for him. The description of a tool (core/agent_tools.py) is written for the model and stands on the tool's page, folded. The list shows one short line, the rest is behind the small i.
const TITLE = { phone: "Trusted connections" };
const PLAIN = {
  list_folder: "Lists what is in a folder.",
  read_file: "Reads a text file.",
  search_files: "Finds where something is written in your files.",
  find_files: "Finds files and folders by their names.",
  query_database: "Looks inside a SQLite database. It only reads.",
  code: ["Understands a project's code: what is where, what uses what.", "It does not have to read every file for that. It belongs to Coding help further down."],
  write_file: "Makes a new text file, or replaces a whole one.",
  edit_file: "Changes a part of a file.",
  delete: ["Deletes a file or folder.", "You can put it back for a while, under General, Storage."],
  undo: "Takes back what it changed or deleted.",
  run_command: "Runs a Windows command: programs, tests, git.",
  program: "Looks after programs it started that are still running.",
  copy_to_clipboard: "Puts text on your clipboard.",
  read_clipboard: "Reads the text on your clipboard.",
  web_search: "Searches the web.",
  web_fetch: "Reads a web page.",
  browser: ["Works on websites in your own browser.", "In tabs of its own, with your logins. It never sees a password."],
  computer: "Works in the windows of your programs: looks, clicks, types.",
  sandbox: "Runs things in a closed box, apart from your files.",
  video: ["Finds copies among your videos, sorts them, cuts clips.", "It can also say what a video is about. The originals are never changed."],
  lesson: "Keeps what it learned for the next time.",
  ask_for_help: ["Calls the role Helper when it is stuck.", "Who the Helper is, and when it is asked, is set up under Chat, Roles."],
  ask_contact: "Asks one of your contacts, when you say so or the job needs it.",
  roadmap: ["Keeps the big things for later, for each project."],
  note: ["Keeps a short note for every new chat.", "Say \"remember that \u2026\" in a chat."],
  timer: ["Does something later, or again and again.", "Say \"remind me at 5\" in a chat."],
  setting: ["Changes a setting of this app when you ask for it.", "You click Allow each time."],
  search_chats: "Looks something up in your older chats.",
  picture: "Looks again at a picture you put into the chat.",
  phone: ["Sends a message or a file to you, wherever you are.", "Over any trusted connection you switched on, and to nobody but you. Say \"send it to me on Telegram\" in a chat. The connections are set up under Security, Trusted connections."],
  tool: "Makes, looks up and uses tools of its own.",
};
export const titleOf = (name) => TITLE[name] || name;
const LONG = 90;
/** [one short line, everything else for the small i]. t: a tool as the server gives it. */
export function textsOf(t) {
  const known = t.kind === "built in" && PLAIN[t.name];
  if (known) return [known].flat();
  const first = (t.about.match(/^.*?[.!?](?=\s|$)/) || [t.about])[0], line = first.length > LONG ? first.slice(0, LONG).replace(/\s+\S*$/, "") + "\u2026" : first;
  return [line, line === t.about ? "" : t.about];
}
