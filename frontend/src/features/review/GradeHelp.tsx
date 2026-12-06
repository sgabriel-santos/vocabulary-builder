import { RATINGS } from "./labels";

/** Critério de cada nota (RN-016). */
export function GradeHelp() {
  return (
    <dl className="text-muted-foreground grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
      {RATINGS.map(({ value, label, help }) => (
        <div key={value} className="contents">
          <dt className="text-foreground font-medium">{label}</dt>
          <dd>{help}</dd>
        </div>
      ))}
    </dl>
  );
}
