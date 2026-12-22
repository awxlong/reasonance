import { describe, expect, it } from "vitest";
import { errorMessage } from "./api";

describe("errorMessage", () => {
  it("passes plain details through", () => {
    expect(errorMessage({ detail: "Only a failed song can be retried." }, 409)).toBe("Only a failed song can be retried.");
  });

  it("turns validation errors into readable text", () => {
    const body = { detail: [{ loc: ["body", "facts", 0, "key_term"], msg: "Value error, key_term must appear" }] };
    expect(errorMessage(body, 422)).toBe("facts › 0 › key_term: key_term must appear");
  });

  it("explains a missing server", () => {
    expect(errorMessage(null, 0)).toMatch(/backend running/);
  });
});
