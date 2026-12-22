import { isSafeRedirect } from "./safe-redirect";

describe("isSafeRedirect", () => {
  it.each(["/", "/words?page=2", "/a/b#c", "/login-help"])("aceita caminho interno %s", (path) => {
    expect(isSafeRedirect(path)).toBe(true);
  });

  it.each([
    "https://evil.example",
    "//evil.example",
    "/\\evil.example",
    "words",
    "",
    "/login",
    "/login/",
    "/login?redirect=%2F",
    "/login#x",
  ])("recusa %s", (path) => {
    expect(isSafeRedirect(path)).toBe(false);
  });
});
