import { cn } from "@/lib/utils";

/** Mesmo desenho de `icons/icon.svg`, com as letras em contornos para não depender das fontes. */
export function Logo({
  decorative = false,
  balloons = false,
  className,
}: {
  decorative?: boolean;
  /** Só os balões, para fundo claro (tela de abertura). */
  balloons?: boolean;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 64 64"
      className={cn("size-7 shrink-0", className)}
      {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": "Nexo" })}
    >
      {!balloons && <rect width="64" height="64" rx="16" fill="#5B4BDB" />}
      <path
        d="M7 14a6 6 0 0 1 6-6h20a6 6 0 0 1 6 6v14a6 6 0 0 1-6 6H20l-7 6v-6.3A6 6 0 0 1 7 28z"
        fill={balloons ? "#5B4BDB" : "#FFFFFF"}
      />
      <path
        d="M16.5 24.5V14.08H19.11V15.45H19.48Q19.74 14.9 20.43 14.41Q21.12 13.92 22.53 13.92Q23.75 13.92 24.66 14.47Q25.57 15.03 26.08 16.01Q26.58 16.98 26.58 18.28V24.5H23.94V18.49Q23.94 17.32 23.36 16.73Q22.78 16.14 21.71 16.14Q20.49 16.14 19.82 16.95Q19.15 17.76 19.15 19.21V24.5Z"
        fill={balloons ? "#FFFFFF" : "#5B4BDB"}
      />
      <path
        d="M58 32a6 6 0 0 0-6-6H31a6 6 0 0 0-6 6v14a6 6 0 0 0 6 6h13l7 6v-6.3a6 6 0 0 0 7-5.7z"
        fill="#FF7A59"
        stroke={balloons ? "#F7F7FB" : "#5B4BDB"}
        strokeWidth="2.5"
      />
      <path
        d="M47.84 32.76V41.75H45.66V32.76ZM42.47 37.53H39.77V35.66H42.47V32.98H44.59V41.56H42.47ZM41.47 40.68Q39.2 41.21 36.11 41.21H34.9V33.79H37.05V39.32Q39.26 39.3 41.19 38.84ZM37.44 42.53H47.84V48.65H45.6V44.45H37.44Z"
        fill="#FFFFFF"
      />
    </svg>
  );
}
