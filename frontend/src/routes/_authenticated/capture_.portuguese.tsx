import { createFileRoute } from "@tanstack/react-router";

import { PortugueseCaptureScreen } from "@/features/portuguese-capture/PortugueseCaptureScreen";

export const Route = createFileRoute("/_authenticated/capture_/portuguese")({
  component: PortugueseCaptureScreen,
});
