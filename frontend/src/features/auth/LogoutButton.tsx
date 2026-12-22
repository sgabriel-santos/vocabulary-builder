import { Button } from "@/components/ui/button";

import { useLogout } from "./useLogout";

export function LogoutButton() {
  const logout = useLogout();
  return (
    <Button
      variant="outline"
      size="sm"
      disabled={logout.isPending}
      onClick={() => {
        logout.mutate({});
      }}
    >
      Sair
    </Button>
  );
}
