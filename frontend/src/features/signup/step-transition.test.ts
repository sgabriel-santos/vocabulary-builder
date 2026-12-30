import { signupTransition } from "./step-transition";

const invite = (search = {}) => ({ pathname: "/invite/abc", search });
const welcome = (search = {}) => ({ pathname: "/welcome", search });
const home = { pathname: "/", search: {} };

describe("signupTransition", () => {
  it.each([
    ["conta → curso", invite(), invite({ step: 2 }), ["signup-next"]],
    ["curso → conta", invite({ step: 2 }), invite(), ["signup-back"]],
    ["curso → interesses", invite({ step: 2 }), welcome(), ["signup-next"]],
    ["interesses → tela final", welcome(), welcome({ done: true }), ["signup-next"]],
    ["mesmo passo", invite(), invite({ google: "failed" }), false],
    ["saída para o início", welcome({ done: true }), home, false],
    ["fora do cadastro", home, { pathname: "/terms", search: {} }, false],
    ["primeira tela", undefined, invite(), false],
  ])("%s", (_name, fromLocation, toLocation, expected) => {
    expect(signupTransition({ fromLocation, toLocation })).toEqual(expected);
  });

  it("com reduzir movimento, não anima", () => {
    vi.spyOn(window, "matchMedia").mockReturnValue({ matches: true } as MediaQueryList);
    expect(signupTransition({ fromLocation: invite(), toLocation: invite({ step: 2 }) })).toBe(
      false,
    );
    vi.restoreAllMocks();
  });
});
