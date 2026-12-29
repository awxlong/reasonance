import { describe, expect, it } from "vitest";
import { href, parseRoute } from "./route";

describe("routes", () => {
  it.each(["", "#/", "#/nonsense"])("%s is the create screen", (h) => expect(parseRoute(h)).toEqual({ screen: "create" }));
  it("parses song and quiz", () => {
    expect(parseRoute("#/song/abc123")).toEqual({ screen: "song", id: "abc123" });
    expect(parseRoute("#/song/abc123/quiz")).toEqual({ screen: "quiz", id: "abc123" });
  });
  it("parses progress", () => expect(parseRoute("#/progress")).toEqual({ screen: "progress" }));
  it("round-trips", () => expect(parseRoute(href({ screen: "quiz", id: "x1" }))).toEqual({ screen: "quiz", id: "x1" }));
  it("round-trips progress", () => expect(parseRoute(href({ screen: "progress" }))).toEqual({ screen: "progress" }));
});
