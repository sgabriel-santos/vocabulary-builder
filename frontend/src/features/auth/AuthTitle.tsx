export function AuthTitle({ step, children }: { step?: 1 | 2 | 3; children: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      {step && <p className="text-primary text-sm font-bold">Passo {step} de 3</p>}
      <h1 className="font-heading text-2xl font-bold lg:text-[2rem]">{children}</h1>
    </div>
  );
}
