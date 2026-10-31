import { expect, test } from "vitest";
import { SseParser } from "./sse";

function parseInPieces(text: string, size: number) {
  const parser = new SseParser();
  const events = [];
  for (let i = 0; i < text.length; i += size) events.push(...parser.push(text.slice(i, i + size)));
  return [...events, ...parser.flush()];
}

const TEXT = 'event: day\ndata: {"a":1}\n\n: a comment\n\nevent: done\ndata: {"b":2}\n\n';

test.each([1, 2, 5, 1000])("parses events split into %i-char pieces", (size) => {
  expect(parseInPieces(TEXT, size)).toEqual([
    { event: "day", data: '{"a":1}' },
    { event: "done", data: '{"b":2}' },
  ]);
});

test("handles CRLF line endings", () => {
  expect(parseInPieces(TEXT.replaceAll("\n", "\r\n"), 3)).toHaveLength(2);
});

test("flush returns a final event that has no trailing blank line", () => {
  expect(parseInPieces('event: done\ndata: {"x":1}', 4)).toEqual([{ event: "done", data: '{"x":1}' }]);
});

test("joins multi-line data and defaults the event name", () => {
  expect(parseInPieces("data: line1\ndata: line2\n\n", 100)).toEqual([{ event: "message", data: "line1\nline2" }]);
});
