export function OrDivider({ label = "ou" }: { label?: string }) {
  return (
    <div className="text-muted-foreground flex items-center gap-3 text-sm">
      <span aria-hidden="true" className="bg-border h-px flex-1" />
      {label}
      <span aria-hidden="true" className="bg-border h-px flex-1" />
    </div>
  );
}
