import { createFileRoute } from "@tanstack/react-router";

import { CaptureForm } from "@/features/terms/CaptureForm";

export const Route = createFileRoute("/_authenticated/capture")({
  component: CapturePage,
});

function CapturePage() {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Capturar termo</h1>
      <CaptureForm />
    </section>
  );
}
