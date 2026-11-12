// Turn local SRT/VTT into bounded, plain-text cues. Never preserve styling/URLs.
export function subtitleVtt(text: string): string {
  if (new TextEncoder().encode(text).length > 1024 * 1024) throw new Error("Subtitles too large");
  const lines = text.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n").split("\n");
  const cues: string[] = [];
  const timestamp = "(?:\\d{2,}:)?\\d{2}:\\d{2}[.,]\\d{3}";
  const timing = new RegExp(`^(${timestamp})\\s+-->\\s+(${timestamp})(?:\\s.*)?$`);
  for (let i = 0; i < lines.length; i++) {
    const match = timing.exec(lines[i].trim()); if (!match) continue;
    const body: string[] = [];
    while (++i < lines.length && lines[i].trim()) body.push(lines[i]);
    const plain = body.join("\n").replace(/<[^>]*>/g, "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
    if (plain) cues.push(`${match[1].replace(",", ".")} --> ${match[2].replace(",", ".")}\n${plain}`);
    if (cues.length > 10000) throw new Error("Too many subtitles");
  }
  if (!cues.length) throw new Error("No subtitle cues found");
  return `WEBVTT\n\n${cues.join("\n\n")}\n`;
}
