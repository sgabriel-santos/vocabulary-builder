import { createFileRoute } from "@tanstack/react-router";

import { SettingsForm } from "@/features/settings/SettingsForm";

export const Route = createFileRoute("/_authenticated/settings")({
  component: SettingsPage,
});

function SettingsPage() {
  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">Configurações</h1>
      <SettingsForm />
    </section>
  );
}
