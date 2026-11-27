import DcErrorScreen from "@/components/DcErrorScreen";

export default function NotFoundPage() {
  return (
    <DcErrorScreen
      code="404"
      title="No encontramos la página que buscás"
      explanation="La dirección ingresada no existe o fue movida dentro de DondeCompro. Verificá el enlace o regresá al buscador principal."
    />
  );
}
