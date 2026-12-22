import { useState } from "react";

import { Button } from "@/components/ui/button";
import { DiscardChangesDialog } from "@/features/settings/DiscardChangesDialog";
import { useUnsavedSettings } from "@/features/settings/unsaved-settings";

import { useLogout } from "./useLogout";

export function LogoutButton() {
  const logout = useLogout();
  const unsaved = useUnsavedSettings();
  const [confirming, setConfirming] = useState(false);

  return (
    <>
      <Button
        variant="outline"
        className="font-heading border-2 px-4.5 text-[0.9375rem]"
        disabled={logout.isPending}
        onClick={() => {
          if (unsaved) setConfirming(true);
          else logout.mutate({});
        }}
      >
        Sair
      </Button>
      <DiscardChangesDialog
        open={confirming}
        onCancel={() => {
          setConfirming(false);
        }}
        onConfirm={() => {
          setConfirming(false);
          logout.mutate({});
        }}
      />
    </>
  );
}
