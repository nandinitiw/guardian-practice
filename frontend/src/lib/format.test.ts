import { describe, expect, it } from "vitest";
import { approxTokens, daysUntil, extractCodeBlocks, fmtClock, transcriptMarkdown } from "./format";

describe("format", () => {
  it("formats clocks", () => {
    expect(fmtClock(3130)).toBe("52:10");
    expect(fmtClock(-5)).toBe("00:00");
  });
  it("counts days until a date", () => {
    expect(daysUntil("2026-11-11", new Date(2026, 10, 9, 15))).toBe(2);
    expect(daysUntil("2026-11-11", new Date(2026, 10, 11))).toBe(0);
    expect(Number.isNaN(daysUntil("bad"))).toBe(true);
  });
  it("extracts code blocks", () => {
    const b = extractCodeBlocks("x\n```python\na = 1\n```\ny\n```\nb\n```");
    expect(b).toEqual([{ lang: "python", code: "a = 1\n" }, { lang: "", code: "b\n" }]);
  });
  it("approximates tokens", () => expect(approxTokens("abcdefgh")).toBe(2));
  it("exports transcript", () => {
    const md = transcriptMarkdown("S", [{ t_min: 1, channel: "interviewer", role: "assistant", content: "hi" }]);
    expect(md).toContain("**[1.0m] Interviewer:** hi");
  });
});
