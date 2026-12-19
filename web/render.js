// Turns an agent's message into HTML. Everything is escaped first, because messages quote text written by strangers.
const escape = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const inline = (s) =>
  escape(s)
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" rel="noopener nofollow" target="_blank">$1</a>')
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|\s)_([^_]+)_(?=\s|$)/g, "$1<em>$2</em>");

export function render(card) {
  const out = [];
  let list = "", table = null;
  const close = () => {
    if (list) out.push(`</${list}>`);
    if (table) out.push("</tbody></table></div>");
    list = ""; table = null;
  };
  for (const line of card.split("\n")) {
    const row = line.match(/^\|(.*)\|\s*$/), item = line.match(/^(?:(\d+)\.|-) (.*)/);
    if (row) {
      const cells = row[1].split("|").map((c) => c.trim());
      if (cells.every((c) => /^-+$/.test(c))) continue;
      if (!table) { close(); table = true; out.push(`<div class="scroll"><table><thead><tr>${cells.map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>`); }
      else out.push(`<tr>${cells.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`);
      continue;
    }
    if (item) {
      const kind = item[1] ? "ol" : "ul";
      if (list !== kind) { close(); list = kind; out.push(`<${kind}>`); }
      out.push(`<li>${inline(item[2])}</li>`);
      continue;
    }
    close();
    const heading = line.match(/^(#{1,3}) (.*)/);
    if (heading) out.push(`<h${heading[1].length + 1}>${inline(heading[2])}</h${heading[1].length + 1}>`);
    else if (line.startsWith("> ")) out.push(`<blockquote>${inline(line.slice(2))}</blockquote>`);
    else if (line.trim() && !line.startsWith("![")) out.push(`<p>${inline(line)}</p>`);
  }
  close();
  return out.join("\n");
}
