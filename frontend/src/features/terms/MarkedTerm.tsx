/** Marca no texto a primeira forma do termo que aparecer nele. */
export function MarkedTerm({ text, forms }: { text: string; forms: string[] }) {
  const pattern = forms
    .filter(Boolean)
    .sort((a, b) => b.length - a.length)
    .map((form) => {
      const escaped = form.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      // Sem a fronteira, "ring" marcaria dentro de "bring"; o coreano cola partículas no termo.
      return /^\p{Script=Latin}/u.test(form) ? `(?<!\\p{L})${escaped}` : escaped;
    })
    .join("|");
  const match = new RegExp(pattern || "(?!)", "iu").exec(text);
  if (!match) return text;

  return (
    <>
      {text.slice(0, match.index)}
      <mark className="bg-highlight rounded-[4px] px-[3px] text-inherit">{match[0]}</mark>
      {text.slice(match.index + match[0].length)}
    </>
  );
}
