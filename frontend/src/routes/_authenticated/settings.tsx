import { createFileRoute } from "@tanstack/react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { SettingsForm } from "@/features/settings/SettingsForm";

export const Route = createFileRoute("/_authenticated/settings")({
  component: SettingsPage,
});

function SettingsPage() {
  return (
    <section className="flex flex-col gap-3.5 lg:gap-4.5">
      <PageHeader title="Configurações" backTo="/" />
      <SettingsForm />
    </section>
  );
}
