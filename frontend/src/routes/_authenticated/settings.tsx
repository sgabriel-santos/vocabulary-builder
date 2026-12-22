import { createFileRoute } from "@tanstack/react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { LogoutButton } from "@/features/auth/LogoutButton";
import { SettingsForm } from "@/features/settings/SettingsForm";

export const Route = createFileRoute("/_authenticated/settings")({
  component: SettingsPage,
});

function SettingsPage() {
  return (
    <section className="space-y-6">
      <PageHeader title="Configurações" backTo="/" actions={<LogoutButton />} />
      <SettingsForm />
    </section>
  );
}
