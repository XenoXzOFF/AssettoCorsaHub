// Lecture et modification de fichiers INI en conservant commentaires, ordre et
// clés inconnues. Les « ; » en fin de valeur sont gardés : CARS=a;b en utilise.
export class Ini {
  constructor(text) {
    this.bom = text.startsWith("\uFEFF");
    const clean = this.bom ? text.slice(1) : text;
    this.eol = clean.includes("\r\n") ? "\r\n" : "\n";
    this.sections = [{ name: null, lines: [] }];
    for (const line of clean.split(/\r?\n/)) {
      const header = line.match(/^\s*\[([^\]]+)\]/);
      if (header) this.sections.push({ name: header[1].trim(), header: line, lines: [] });
      else this.sections.at(-1).lines.push(line);
    }
  }

  section(name) {
    return this.sections.find((s) => s.name === name);
  }

  get(name, key) {
    const line = this.section(name)?.lines.find((l) => keyOf(l) === key);
    return line === undefined ? undefined : line.slice(line.indexOf("=") + 1).trim();
  }

  set(name, key, value) {
    const text = String(value);
    if (/[\r\n]/.test(text)) throw new Error("Retour à la ligne interdit dans une valeur INI");
    let section = this.section(name);
    if (!section) {
      section = { name, header: `[${name}]`, lines: [""] };
      this.sections.push(section);
    }
    const index = section.lines.findIndex((l) => keyOf(l) === key);
    if (index >= 0) {
      section.lines[index] = `${key}=${text}`;
      return;
    }
    let end = section.lines.length;
    while (end > 0 && section.lines[end - 1].trim() === "") end--;
    section.lines.splice(end, 0, `${key}=${text}`);
  }

  pairs(name) {
    const map = new Map();
    for (const line of this.section(name)?.lines ?? []) {
      const key = keyOf(line);
      if (key) map.set(key, line.slice(line.indexOf("=") + 1).trim());
    }
    return map;
  }

  toString() {
    const lines = this.sections.flatMap((s) => (s.header === undefined ? s.lines : [s.header, ...s.lines]));
    return (this.bom ? "\uFEFF" : "") + lines.join(this.eol);
  }
}

function keyOf(line) {
  return line.match(/^\s*([^;#=\s][^=]*?)\s*=/)?.[1];
}
