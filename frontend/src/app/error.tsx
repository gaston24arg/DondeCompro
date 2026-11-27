"use client";

import DcErrorScreen from "@/components/DcErrorScreen";

export default function GlobalErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <DcErrorScreen
      code="500"
      title="Ocurrió un inconveniente inesperado"
      explanation="No pudimos completar esta operación en DondeCompro. Podés reintentar o volver a la pantalla principal."
      details={error.message || "Error interno de aplicación"}
      onRetry={reset}
    />
  );
}
