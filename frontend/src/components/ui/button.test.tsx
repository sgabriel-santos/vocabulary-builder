import { buttonVariants } from "./button";

describe("buttonVariants", () => {
  it("o contorno mantém a borda visível também em links", () => {
    const classes = buttonVariants({ variant: "outline", size: "lg" }).split(" ");

    expect(classes).toEqual(expect.arrayContaining(["border-border", "border-2"]));
    expect(classes).not.toContain("border-transparent");
  });
});
