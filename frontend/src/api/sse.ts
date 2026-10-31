/** Minimal Server-Sent Events parser for streams read with fetch() (EventSource can't POST). */

export interface SseEvent {
  event: string;
  data: string;
}

/**
 * Feed decoded text in any pieces; complete events come out. Handles both "\n" and "\r\n"
 * line endings, multi-line `data:` fields, and comments. Call `flush()` when the stream ends
 * so a final event without a trailing blank line isn't lost (a real bug in the old project).
 */
export class SseParser {
  private buffer = "";

  push(text: string): SseEvent[] {
    this.buffer += text;
    const frames = this.buffer.split(/\r?\n\r?\n/);
    this.buffer = frames.pop() ?? "";
    return frames.flatMap((frame) => parseFrame(frame));
  }

  flush(): SseEvent[] {
    const rest = this.buffer;
    this.buffer = "";
    return rest.trim() ? parseFrame(rest) : [];
  }
}

function parseFrame(frame: string): SseEvent[] {
  let event = "message";
  const data: string[] = [];
  for (const line of frame.split(/\r?\n/)) {
    if (!line || line.startsWith(":")) continue; // blank or comment
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") event = value;
    else if (field === "data") data.push(value);
  }
  return data.length ? [{ event, data: data.join("\n") }] : [];
}
