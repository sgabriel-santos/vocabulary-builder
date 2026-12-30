import { connectionTitle } from "./connection-title";
import { ConnectionArt } from "./ConnectionArt";

/** Falha de conexão dentro de uma tela que continua aberta. A ação fica com quem usa. */
export function ConnectionNotice({
  offline,
  title = connectionTitle(offline),
  text,
}: {
  offline: boolean;
  title?: string;
  text: string;
}) {
  return (
    <div role="alert" className="flex min-w-0 flex-1 items-center gap-3 lg:gap-4">
      <ConnectionArt offline={offline} className="size-15 lg:size-18" />
      <div className="min-w-0 flex-1">
        <p className="font-heading text-[1.0625rem] leading-[1.3] font-bold lg:text-[1.1875rem]">
          {title}
        </p>
        <p className="text-muted-foreground mt-0.5 text-sm leading-[1.45] text-pretty lg:text-[0.9375rem]">
          {text}
        </p>
      </div>
    </div>
  );
}
