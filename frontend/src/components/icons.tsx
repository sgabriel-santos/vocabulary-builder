import { createLucideIcon } from "lucide-react";

// Desenhos dos mockups aprovados onde o Lucide destoa; o resto dos ícones é do Lucide.

export const FlameIcon = createLucideIcon("nexo-flame", [
  [
    "path",
    {
      d: "M12 3c1 3 4 4.5 4 9a4 4 0 0 1-8 0c0-2 1-3 1.5-4 .5 1.5 1.5 2 1.5 2 0-3 0-5 1-7z",
      key: "flame",
    },
  ],
]);

export const CardsIcon = createLucideIcon("nexo-cards", [
  ["rect", { x: "4", y: "6", width: "13", height: "14", rx: "2", key: "front" }],
  ["path", { d: "M8 3h10a2 2 0 0 1 2 2v12", key: "back" }],
]);

export const PencilIcon = createLucideIcon("nexo-pencil", [
  ["path", { d: "M4 20l4-1 11-11-3-3L5 16z", key: "pencil" }],
]);

/** Só a interrogação, sem o círculo do Lucide. */
export const QuestionIcon = createLucideIcon("nexo-question", [
  [
    "path",
    {
      d: "M8.5 8.5a3.5 3.5 0 1 1 5 3.2c-1 .5-1.5 1.2-1.5 2.3M12 18.5h.01",
      key: "question",
    },
  ],
]);
