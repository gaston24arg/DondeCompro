import Link from "next/link";
import { ArrowLeft, ShieldAlert, ShieldCheck } from "lucide-react";

export const metadata = {
  title: "Bases y Condiciones de Uso — DondeCompro",
  description:
    "Términos, Bases y Condiciones de Uso, Política de Privacidad y Limitación de Responsabilidad de la plataforma DondeCompro.",
};

export default function TerminosPage() {
  return (
    <div className="flex-1 bg-[var(--color-bg-main)] py-8 px-4">
      <article className="max-w-4xl mx-auto bg-[var(--color-surface)] border border-slate-200 rounded-2xl shadow-sm p-6 sm:p-10 space-y-6 text-sm text-[var(--color-text-main)] leading-relaxed">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-5">
          <div className="space-y-1">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold bg-[var(--color-secondary)]/10 text-[var(--color-secondary)]">
              <ShieldCheck className="w-3.5 h-3.5" />
              Versión 1.0 · Vigencia: Noviembre 2026
            </span>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[var(--color-secondary)]">
              Bases y Condiciones de Uso y Política de Privacidad
            </h1>
            <p className="text-xs text-[var(--color-text-muted)]">
              Aplicable a Consumidores, Comercios (Titulares, Supervisores y Vendedores) y
              visitantes de la plataforma <strong>DondeCompro</strong>.
            </p>
          </div>
          <Link
            href="/login"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold bg-slate-100 hover:bg-slate-200 text-[var(--color-secondary)]"
          >
            <ArrowLeft className="w-4 h-4" />
            Volver al ingreso
          </Link>
        </div>

        {/* Aviso destacado anti-fraude */}
        <div className="bg-orange-50 border-l-4 border-[var(--color-primary)] rounded-r-xl p-4 flex items-start gap-3">
          <ShieldAlert className="w-5 h-5 text-[var(--color-primary)] shrink-0 mt-0.5" />
          <div className="text-xs space-y-1">
            <p className="font-extrabold text-[var(--color-secondary)]">
              Aviso importante sobre intermediación y prevención de fraudes
            </p>
            <p className="text-slate-700">
              <strong>DondeCompro</strong> es exclusivamente una plataforma tecnológica de búsqueda
              geolocalizada y gestión interna (stock, presupuestos y punto de venta).{" "}
              <strong>No vendemos productos, no prestamos los servicios publicados</strong> ni
              custodiamos dinero de las operaciones entre Consumidores y Comercios. Verificá siempre
              la identidad del comercio antes de transferir dinero o retirar mercadería.
            </p>
          </div>
        </div>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            1. Objeto y Naturaleza del Servicio
          </h2>
          <p>
            Al registrarte, acceder o utilizar <strong>DondeCompro</strong> (en adelante, la{" "}
            <em>&ldquo;Plataforma&rdquo;</em>), declarás haber leído, comprendido y aceptado
            íntegramente las presentes Bases y Condiciones. La Plataforma brinda dos servicios
            tecnológicos diferenciados:
          </p>
          <ul className="list-disc pl-5 space-y-1 text-slate-700">
            <li>
              <strong>Portal del Consumidor:</strong> herramienta gratuita de búsqueda simultánea de
              hasta 5 productos o servicios en comercios geolocalizados, visualización de
              disponibilidad/precios, contacto directo por WhatsApp y reseñas.
            </li>
            <li>
              <strong>Portal del Comercio (SaaS):</strong> herramienta de gestión comercial
              (directorio, rubros, catálogo, inventario/Kardex, presupuestos, punto de venta POS,
              sub-usuarios e integración con cobros mediante Mercado Pago).
            </li>
          </ul>
          <p>
            La Plataforma actúa únicamente como proveedor de infraestructura tecnológica. No existe
            relación de sociedad, mandato, franquicia, representación comercial ni solidaridad
            entre el Titular de DondeCompro y los Comercios adheridos.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            2. Registro, Verificación de Identidad y Custodia de Cuentas
          </h2>
          <ul className="list-disc pl-5 space-y-1 text-slate-700">
            <li>
              <strong>Consumidores:</strong> deben ser mayores de 18 años (o contar con autorización
              de sus representantes legales) y validar su cuenta mediante código de verificación por
              correo electrónico o autenticación con Google / Apple.
            </li>
            <li>
              <strong>Comercios:</strong> el alta de un local queda sujeta a{" "}
              <strong>revisión y aprobación previa</strong> por parte del Administrador Global, así
              como al mantenimiento de la condición <code>Activo = Sí</code> y membresía vigente (
              <code>EnFuncionamiento = Sí</code>). La aprobación administrativa valida únicamente el
              alta técnica en la Plataforma y <strong>no implica auditoría fiscal, habilitación municipal ni garantía comercial</strong>{" "}
              sobre el comercio.
            </li>
            <li>
              <strong>Sub-usuarios del Comercio:</strong> cada comercio puede administrar hasta 6
              sub-usuarios (1 <em>Supervisor</em> y hasta 5 <em>Vendedores</em>). El Titular del
              Comercio es única y exclusivamente responsable por todas las operaciones, cargas de
              stock, ventas, modificaciones de precios y accesos realizados por sus sub-usuarios.
            </li>
            <li>
              El usuario es responsable por mantener la confidencialidad de su contraseña y notificar
              de inmediato cualquier acceso no autorizado.
            </li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            3. Operaciones entre Terceros y Exención de Responsabilidad ante Fraudes Externos
          </h2>
          <p>
            Toda compraventa, presupuesto, contratación de servicio, seña, entrega o garantía se
            celebra directa y exclusivamente entre el <strong>Consumidor</strong> y el{" "}
            <strong>Comercio</strong>. En consecuencia, DondeCompro <strong>no será responsable</strong>{" "}
            bajo ninguna circunstancia por:
          </p>
          <ul className="list-disc pl-5 space-y-1 text-slate-700">
            <li>
              Estafas, engaños, suplantación de identidad, cobros indebidos o incumplimientos
              cometidos por terceros, comercios o usuarios fuera o dentro de canales externos
              (incluyendo conversaciones de WhatsApp, llamadas telefónicas o transferencias
              bancarias directas).
            </li>
            <li>
              Falta de stock real en el local, diferencias entre el precio publicado y el cobrado en
              mostrador, demoras en envíos, defectos de calidad, vicios ocultos o garantías legales
              (Ley N° 24.240).
            </li>
            <li>
              Daños directos o indirectos derivados de servicios prestados a domicilio o en local por
              profesionales o comercios listados en la Plataforma.
            </li>
          </ul>
          <p className="text-xs text-slate-600">
            Ante cualquier sospecha de fraude o conducta irregular, el usuario podrá denunciar al
            comercio a través del correo de soporte para su investigación y eventual suspensión o
            baja definitiva de la Plataforma.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            4. Cobros con Mercado Pago (QR / POSNET) y Seguridad Financiera
          </h2>
          <ul className="list-disc pl-5 space-y-1 text-slate-700">
            <li>
              Los cobros que los Comercios realicen mediante <strong>QR Dinámico</strong>,{" "}
              <strong>POSNET / Point</strong> o transferencias se procesan directamente a través de{" "}
              <strong>Mercado Pago</strong> (u otras pasarelas externas) bajo los términos y
              comisiones de dichos proveedores.
            </li>
            <li>
              DondeCompro no recibe, retiene ni administra los fondos provenientes de las ventas de
              los Comercios, ni interviene en contracargos, desconocimientos de compra o bloqueos de
              cuentas de Mercado Pago.
            </li>
            <li>
              <strong>Estándar PCI-safe:</strong> DondeCompro <strong>nunca almacena</strong> números
              completos de tarjetas de débito/crédito (PAN) ni códigos de seguridad (CVV/CVC). Solo
              se guardan referencias no sensibles (marca, últimos 4 dígitos, titular y vencimiento)
              y tokens cifrados de autorización.
            </li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            5. Membresías de Comercios, Débito Automático y Suspensión
          </h2>
          <ul className="list-disc pl-5 space-y-1 text-slate-700">
            <li>
              Para aparecer en el buscador del Consumidor y utilizar las funciones de Stock, Ventas
              POS y Mercado Pago, el Comercio debe abonar la membresía <strong>Mensual</strong> o{" "}
              <strong>Anual</strong> vigente definida por el Administrador Global.
            </li>
            <li>
              Mientras la membresía no esté acreditada (<code>EnFuncionamiento = No</code>), el
              Comercio solo podrá acceder a su panel para configurar datos del local y catálogo.
            </li>
            <li>
              Al activar el <strong>débito automático</strong> mediante tarjeta de débito, tarjeta de
              crédito o cuenta Mercado Pago, el Comercio autoriza expresamente el cobro recurrente al
              inicio de cada período hasta que desactive la renovación o solicite la baja con al
              menos 48 horas de anticipación al próximo vencimiento.
            </li>
            <li>
              La falta de pago, rechazo del débito o incumplimiento de estas Bases faculta a
              DondeCompro a suspender la visibilidad y las funciones del Comercio sin derecho a
              indemnización.
            </li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            6. Catálogo, Obligaciones Fiscales y Reseñas
          </h2>
          <ul className="list-disc pl-5 space-y-1 text-slate-700">
            <li>
              Cada Comercio es único responsable de la veracidad de sus precios, descripciones,
              rubros asignados y del cumplimiento de sus obligaciones tributarias y de facturación
              electrónica ante ARCA (ex AFIP) y organismos provinciales/municipales.
            </li>
            <li>
              Queda prohibido publicar artículos ilícitos, falsificados, peligrosos o prohibidos por
              la legislación argentina.
            </li>
            <li>
              Las <strong>reseñas</strong> deben reflejar experiencias reales. DondeCompro se reserva
              el derecho de eliminar reseñas falsas, agraviantes, spam o provenientes de cuentas
              fraudulentas, así como suspender a los infractores.
            </li>
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            7. Geolocalización y Protección de Datos Personales (Ley N° 25.326)
          </h2>
          <p>
            Los datos personales (nombre, correo electrónico, teléfono y ubicación ingresada o por
            GPS) se recopilan únicamente para autenticar usuarios, mostrar comercios cercanos en el
            mapa y gestionar la relación contractual del servicio SaaS. DondeCompro no comercializa
            bases de datos personales a terceros.
          </p>
          <p>
            Conforme a la <strong>Ley N° 25.326 de Protección de Datos Personales</strong> de la
            República Argentina, el titular de los datos podrá ejercer en cualquier momento sus
            derechos de acceso, rectificación, actualización y supresión enviando una solicitud al
            correo de soporte oficial. La Agencia de Acceso a la Información Pública (AAIP) es el
            órgano de control competente.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            8. Disponibilidad, Servicios de Terceros y Limitación de Responsabilidad
          </h2>
          <p>
            La Plataforma se ofrece <em>&ldquo;tal cual&rdquo;</em> y{" "}
            <em>&ldquo;según disponibilidad&rdquo;</em>. DondeCompro no garantiza la ausencia total
            de interrupciones técnicas, mantenimientos programados ni fallas en servicios de
            terceros integrados (cartografía Argenmap/IGN, geocodificación Georef/OpenStreetMap,
            Mercado Pago, WhatsApp, Google o Apple). En todos los casos, la responsabilidad máxima
            acumulada de DondeCompro frente a un Comercio no excederá el importe efectivamente
            abonado por dicho Comercio en concepto de membresía durante los últimos tres (3) meses.
          </p>
        </section>

        <section className="space-y-2">
          <h2 className="text-base font-extrabold text-[var(--color-secondary)]">
            9. Modificaciones, Ley Aplicable y Jurisdicción
          </h2>
          <p>
            DondeCompro podrá actualizar estas Bases y Condiciones notificando los cambios en la
            Plataforma. El uso continuado del servicio implicará la aceptación de la versión vigente.
            Estas Bases se rigen por las leyes de la <strong>República Argentina</strong>. Para
            cualquier controversia derivada de su interpretación o cumplimiento, las partes se
            someten a la jurisdicción de los <strong>Tribunales Ordinarios de la Ciudad de Neuquén, Provincia del Neuquén</strong>,
            sin perjuicio de los derechos irrenunciables que correspondan a los consumidores conforme
            a la Ley N° 24.240.
          </p>
        </section>

        <div className="pt-4 border-t border-slate-200 text-[11px] text-[var(--color-text-muted)] flex flex-wrap items-center justify-between gap-2">
          <span>DondeCompro · Neuquén Capital, República Argentina · Bases y Condiciones v1.0</span>
          <Link href="/" className="text-[var(--color-primary)] font-bold hover:underline">
            Ir al inicio
          </Link>
        </div>
      </article>
    </div>
  );
}
