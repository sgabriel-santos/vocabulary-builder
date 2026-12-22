import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { buttonVariants } from "@/components/ui/button";
import { languagesQueryOptions } from "@/features/languages/useLanguages";

const STEPS = [
  { title: "Adicione um termo", text: "Uma palavra ou expressão que você viu por aí." },
  { title: "A IA prepara o resto", text: "Tradução, frases de exemplo e áudio, em instantes." },
  { title: "Revise um pouco por dia", text: "O app escolhe a hora certa de mostrar cada termo." },
];

/** Início de uma conta sem termos no idioma ativo (FRD §7.1). */
export function FirstSteps() {
  const languages = useQuery(languagesQueryOptions()).data;
  const name = languages?.studying.find(({ language }) => language === languages.active)?.name;

  return (
    <section className="bg-card flex flex-col gap-4 rounded-xl border p-5">
      <h2 className="font-heading text-[1.375rem] leading-tight font-bold">
        Vamos montar seu vocabulário{name && ` em ${name.toLowerCase()}`}
      </h2>
      <ol className="flex flex-col gap-3">
        {STEPS.map(({ title, text }, index) => (
          <li key={title} className="flex gap-3">
            <span
              aria-hidden="true"
              className="bg-secondary text-primary font-heading flex size-8 shrink-0 items-center justify-center rounded-full font-bold"
            >
              {index + 1}
            </span>
            <span>
              <span className="block font-bold">{title}</span>
              <span className="text-muted-foreground block text-sm">{text}</span>
            </span>
          </li>
        ))}
      </ol>
      <div className="flex flex-col gap-2.5 sm:flex-row">
        <Link to="/capture" className={buttonVariants({ size: "lg" })}>
          Adicionar primeiro termo
        </Link>
        <Link to="/import" className={buttonVariants({ variant: "outline", size: "lg" })}>
          Importar uma lista
        </Link>
      </div>
    </section>
  );
}
