"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Boxes,
  CheckCircle2,
  CreditCard,
  MapPin,
  MessageCircle,
  Play,
  PlayCircle,
  QrCode,
  Search,
  ShieldCheck,
  Star,
  Store,
  Users,
  Volume2,
  Wrench,
  X,
} from "lucide-react";

interface LandingVideoItem {
  badge: string;
  title: string;
  desc: string;
  src: string;
  poster: string;
  badgeClass: string;
}

const LANDING_VIDEOS: LandingVideoItem[] = [
  {
    badge: "Video 1 · 26 seg · Con voz",
    title: "¿Qué es y para qué sirve DondeCompro?",
    desc: "Resumen en 4 escenas: el problema diario, búsqueda de hasta 5 ítems en el mapa, los 3 públicos conectados y cierre.",
    src: "/videos/01_que_es_dondecompro.mp4?v=2",
    poster: "/videos/poster_01.png?v=2",
    badgeClass: "bg-orange-100 text-[var(--color-primary)]",
  },
  {
    badge: "Video 2 · 30 seg · Con voz",
    title: "Experiencia del Usuario Consumidor",
    desc: "Paso a paso: ubicación por GPS o calle/altura, hasta 5 productos juntos, filtros rápidos, WhatsApp y reseñas verificadas.",
    src: "/videos/02_experiencia_consumidor.mp4?v=2",
    poster: "/videos/poster_02.png?v=2",
    badgeClass: "bg-emerald-100 text-emerald-800",
  },
  {
    badge: "Video 3 · 28 seg · Con voz",
    title: "Todo lo que hace un Comerciante",
    desc: "Rubros y precios masivos, Caja POS + Kardex + Presupuestos, Mercado Pago QR/POSNET con tickets y equipo de 6 usuarios.",
    src: "/videos/03_portal_comerciante.mp4?v=2",
    poster: "/videos/poster_03.png?v=2",
    badgeClass: "bg-blue-100 text-[var(--color-secondary)]",
  },
];

export default function LandingHome() {
  const [activeVideo, setActiveVideo] = useState<LandingVideoItem | null>(null);

  useEffect(() => {
    if (!activeVideo) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setActiveVideo(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [activeVideo]);
  return (
    <div className="flex-1 flex flex-col bg-[var(--color-bg-main)]">
      {/* 1. HERO PRINCIPAL */}
      <section className="bg-[var(--color-secondary)] text-white relative overflow-hidden">
        <div className="max-w-7xl mx-auto px-4 py-12 lg:py-16 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-6">
            <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/10 border border-white/15 text-xs font-bold text-[var(--color-accent)]">
              <MapPin className="w-3.5 h-3.5" />
              Buscador Local Geolocalizado + Sistema Stock-Ventas
            </span>

            <h1 className="text-3xl sm:text-5xl font-extrabold leading-tight tracking-tight">
              Encontrá lo que buscás en comercios de tu ciudad{" "}
              <span className="text-[var(--color-primary)]">en un solo mapa</span>
            </h1>

            <p className="text-sm sm:text-base text-blue-100 leading-relaxed max-w-xl">
              <strong>DondeCompro</strong> conecta a vecinos con comercios y profesionales cercanos.
              Buscá hasta <strong>5 productos o servicios a la vez</strong>, compará cercanía,
              disponibilidad y reseñas, o administrá tu propio local con inventario, punto de venta
              POS y cobros con Mercado Pago.
            </p>

            <div className="flex flex-wrap gap-3 pt-1">
              <Link
                href="/login"
                className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl text-sm font-extrabold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-lg transition-colors"
              >
                Empezar gratis como Consumidor
                <ArrowRight className="w-4 h-4" />
              </Link>
              <Link
                href="/comercio"
                className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl text-sm font-extrabold bg-white text-[var(--color-secondary)] hover:bg-slate-100 shadow-sm transition-colors"
              >
                <Store className="w-4 h-4 text-[var(--color-primary)]" />
                Registrar mi Comercio
              </Link>
            </div>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-2 text-xs text-blue-200">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-[var(--color-accent)]" />
                100% gratis para Consumidores
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-[var(--color-accent)]" />
                Distancias exactas por calle y altura
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-[var(--color-accent)]" />
                POS + Mercado Pago QR y POSNET
              </span>
            </div>
          </div>

          <div className="lg:col-span-6">
            <div className="rounded-3xl overflow-hidden shadow-2xl border-2 border-white/15 bg-white/5">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/images/landing/hero-mapa.svg"
                alt="Mapa interactivo DondeCompro mostrando comercios con pines naranjas y coincidencias"
                className="w-full h-auto block"
              />
            </div>
          </div>
        </div>
      </section>

      {/* 2. VIDEOS ANIMADOS EXPLICATIVOS (QUÉ ES, CONSUMIDOR Y COMERCIANTE) */}
      <section className="max-w-7xl w-full mx-auto px-4 pt-14 pb-4 space-y-8">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[var(--color-primary)]">
            <PlayCircle className="w-4 h-4" />
            Recorrido animado en 1 minuto
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-[var(--color-secondary)]">
            Conocé DondeCompro en 3 videos rápidos
          </h2>
          <p className="text-sm text-[var(--color-text-muted)]">
            Mirá cómo funciona la plataforma para vecinos que buscan cerca de su casa y para
            comercios que quieren vender y ordenar su negocio.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {LANDING_VIDEOS.map((vid) => (
            <button
              key={vid.src}
              type="button"
              onClick={() => setActiveVideo(vid)}
              className="group text-left bg-[var(--color-surface)] border border-slate-200 hover:border-[var(--color-primary)] rounded-2xl overflow-hidden shadow-sm hover:shadow-lg transition-all flex flex-col cursor-pointer"
            >
              <div className="bg-[var(--color-secondary)] aspect-video relative overflow-hidden w-full">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={vid.poster}
                  alt={vid.title}
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                />
                <div className="absolute inset-0 bg-slate-950/30 group-hover:bg-slate-950/20 transition-colors flex items-center justify-center">
                  <div className="w-16 h-16 rounded-full bg-[var(--color-primary)] text-white flex items-center justify-center shadow-xl ring-4 ring-white/30 group-hover:scale-110 transition-transform">
                    <Play className="w-7 h-7 fill-white ml-1" />
                  </div>
                </div>
                <span className="absolute bottom-2.5 right-2.5 inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-950/75 text-white text-[10px] font-bold">
                  <Volume2 className="w-3 h-3 text-[var(--color-accent)]" />
                  Ver en grande (16:9)
                </span>
              </div>
              <div className="p-4 space-y-1.5 flex-1">
                <span
                  className={`inline-block px-2.5 py-0.5 rounded-full text-[11px] font-bold ${vid.badgeClass}`}
                >
                  {vid.badge}
                </span>
                <h3 className="font-extrabold text-base text-[var(--color-secondary)] group-hover:text-[var(--color-primary)] transition-colors">
                  {vid.title}
                </h3>
                <p className="text-xs text-[var(--color-text-muted)] leading-relaxed">{vid.desc}</p>
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* POPUP MODAL 16:9 PARA VER VIDEO EN GRANDE */}
      {activeVideo && (
        <div
          className="fixed inset-0 z-[9995] bg-slate-950/85 backdrop-blur-sm flex items-center justify-center p-4 sm:p-6"
          onClick={() => setActiveVideo(null)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label={activeVideo.title}
            className="w-full max-w-5xl bg-slate-900 border border-white/15 rounded-2xl overflow-hidden shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-3 px-4 py-3 bg-[var(--color-secondary)] text-white border-b border-white/10">
              <div className="min-w-0">
                <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--color-accent)]">
                  {activeVideo.badge} · 16:9 HD
                </span>
                <h3 className="font-extrabold text-sm sm:text-base truncate">
                  {activeVideo.title}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setActiveVideo(null)}
                aria-label="Cerrar video"
                className="w-9 h-9 rounded-xl bg-white/10 hover:bg-white/20 text-white flex items-center justify-center cursor-pointer shrink-0"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="w-full aspect-video bg-black">
              <video
                key={activeVideo.src}
                controls
                autoPlay
                playsInline
                poster={activeVideo.poster}
                className="w-full h-full object-contain"
              >
                <source src={activeVideo.src} type="video/mp4" />
                Tu navegador no soporta la reproducción de video HTML5.
              </video>
            </div>

            <div className="px-4 py-2.5 bg-slate-900 text-xs text-slate-300 flex flex-wrap items-center justify-between gap-2">
              <span>{activeVideo.desc}</span>
              <span className="text-[11px] text-slate-400">Presioná Esc para cerrar</span>
            </div>
          </div>
        </div>
      )}

      {/* 3. ¿A QUIÉN ESTÁ APUNTADO DONDECOMPRO? */}
      <section className="max-w-7xl w-full mx-auto px-4 py-14 space-y-8">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <span className="text-xs font-extrabold uppercase tracking-wider text-[var(--color-primary)]">
            Pensado para el ecosistema local
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-[var(--color-secondary)]">
            ¿A quién está apuntado DondeCompro?
          </h2>
          <p className="text-sm text-[var(--color-text-muted)]">
            Un mismo lugar donde los vecinos ahorran tiempo recorriendo menos y los comercios
            locales digitalizan su catálogo y su caja diaria sin complicaciones.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-6 shadow-xs space-y-3">
            <div className="w-12 h-12 rounded-2xl bg-orange-100 text-[var(--color-primary)] flex items-center justify-center">
              <Search className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-extrabold text-[var(--color-secondary)]">
              Consumidores y Vecinos
            </h3>
            <p className="text-sm text-[var(--color-text-muted)] leading-relaxed">
              Quienes necesitan conseguir varios productos o un oficio cerca de su casa sin perder
              horas llamando local por local. Buscan gratis, ven el mapa y consultan directo por
              WhatsApp.
            </p>
          </div>

          <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-6 shadow-xs space-y-3">
            <div className="w-12 h-12 rounded-2xl bg-blue-100 text-[var(--color-secondary)] flex items-center justify-center">
              <Store className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-extrabold text-[var(--color-secondary)]">
              Comercios y Pymes Locales
            </h3>
            <p className="text-sm text-[var(--color-text-muted)] leading-relaxed">
              Ferreterías, pinturerías, corralones, repuestos, librerías, bazares y locales de
              barrio que quieren aparecer en el mapa y además llevar su stock, ventas y cobros al
              día.
            </p>
          </div>

          <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-6 shadow-xs space-y-3">
            <div className="w-12 h-12 rounded-2xl bg-amber-100 text-amber-800 flex items-center justify-center">
              <Wrench className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-extrabold text-[var(--color-secondary)]">
              Profesionales y Oficios
            </h3>
            <p className="text-sm text-[var(--color-text-muted)] leading-relaxed">
              Electricistas, plomeros, técnicos de aire acondicionado, gasistas y talleres que
              ofrecen servicios a domicilio o con presupuesto rápido y quieren recibir consultas de
              su zona.
            </p>
          </div>
        </div>
      </section>

      {/* 3. BLOQUE EXPLICATIVO CON IMAGEN: PARA CONSUMIDORES */}
      <section className="bg-white border-y border-slate-200 py-14">
        <div className="max-w-7xl mx-auto px-4 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6">
            <div className="rounded-3xl overflow-hidden shadow-xl border border-slate-200">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/images/landing/consumidores-busqueda.jpg"
                alt="Consumidor buscando productos y servicios en comercios cercanos con DondeCompro"
                className="w-full h-auto block object-cover"
              />
            </div>
          </div>

          <div className="lg:col-span-6 space-y-5">
            <span className="inline-block px-3 py-1 rounded-full text-xs font-extrabold bg-orange-100 text-[var(--color-primary)]">
              Para Consumidores · 100% Gratis
            </span>
            <h2 className="text-2xl sm:text-3xl font-extrabold text-[var(--color-secondary)]">
              Buscá hasta 5 productos o servicios juntos y encontrá quién tiene todo
            </h2>
            <p className="text-sm text-[var(--color-text-muted)] leading-relaxed">
              ¿Necesitás cemento, cal, pintura y un electricista? Cargalos en una sola búsqueda y el
              mapa te muestra con pines naranjas cuántos ítems tiene cada comercio y a qué distancia
              exacta está de tu casa.
            </p>

            <ul className="space-y-3 text-sm">
              <li className="flex items-start gap-2.5">
                <MapPin className="w-5 h-5 text-[var(--color-primary)] shrink-0 mt-0.5" />
                <span>
                  <strong>Ubicación precisa:</strong> usá tu GPS o ingresá tu calle y altura exacta
                  para ordenar resultados por cercanía real.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <MessageCircle className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
                <span>
                  <strong>Precios claros o consulta por WhatsApp:</strong> mirá el precio al
                  instante o abrí un chat de WhatsApp prearmado con el local.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <Star className="w-5 h-5 text-[var(--color-accent)] shrink-0 mt-0.5" />
                <span>
                  <strong>Reseñas verificadas y filtros rápidos:</strong> filtrá por locales
                  abiertos, con precio visible o mejor puntuados.
                </span>
              </li>
            </ul>

            <div className="pt-2">
              <Link
                href="/login"
                className="inline-flex items-center gap-2 px-5 py-3 rounded-xl text-sm font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-sm"
              >
                Crear mi cuenta de Consumidor
                <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* 4. BLOQUE EXPLICATIVO CON IMAGEN: PARA COMERCIOS */}
      <section className="max-w-7xl w-full mx-auto px-4 py-14 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
        <div className="lg:col-span-6 space-y-5 order-2 lg:order-1">
          <span className="inline-block px-3 py-1 rounded-full text-xs font-extrabold bg-blue-100 text-[var(--color-secondary)]">
            Para Comercios · Directorio + Gestión POS
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-[var(--color-secondary)]">
            Mostrá tu catálogo en el mapa y gestioná tu caja diaria desde un solo lugar
          </h2>
          <p className="text-sm text-[var(--color-text-muted)] leading-relaxed">
            Elegí tus rubros, cargá tus artículos en segundos desde el catálogo maestro y decidí si
            querés usar DondeCompro solo como vidriera geolocalizada o como sistema completo de
            Stock, Presupuestos y Ventas POS.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-xl p-3.5 space-y-1">
              <Boxes className="w-4 h-4 text-[var(--color-primary)]" />
              <p className="font-extrabold text-sm text-[var(--color-secondary)]">
                Stock, Kardex y Precios Masivos
              </p>
              <p className="text-[var(--color-text-muted)]">
                Actualizá todos tus precios por porcentaje con redondeo automático y controlá cada
                movimiento de stock.
              </p>
            </div>

            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-xl p-3.5 space-y-1">
              <QrCode className="w-4 h-4 text-[#009EE3]" />
              <p className="font-extrabold text-sm text-[var(--color-secondary)]">
                Mercado Pago QR y POSNET
              </p>
              <p className="text-[var(--color-text-muted)]">
                Generá cobros con QR dinámico o envialos a tu lector Point, imprimí tickets o
                compartilos por WhatsApp.
              </p>
            </div>

            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-xl p-3.5 space-y-1">
              <Users className="w-4 h-4 text-[var(--color-secondary)]" />
              <p className="font-extrabold text-sm text-[var(--color-secondary)]">
                Hasta 6 Sub-usuarios
              </p>
              <p className="text-[var(--color-text-muted)]">
                1 Supervisor con acceso total y hasta 5 Vendedores con pantalla rápida de mostrador
                y permisos de ganancias configurables.
              </p>
            </div>

            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-xl p-3.5 space-y-1">
              <CreditCard className="w-4 h-4 text-emerald-600" />
              <p className="font-extrabold text-sm text-[var(--color-secondary)]">
                Membresía Mensual o Anual
              </p>
              <p className="text-[var(--color-text-muted)]">
                Configurá tu local primero y activá el débito automático con tarjeta o Mercado Pago
                cuando estés listo.
              </p>
            </div>
          </div>

          <div className="pt-2">
            <Link
              href="/comercio"
              className="inline-flex items-center gap-2 px-5 py-3 rounded-xl text-sm font-bold bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] text-white shadow-sm"
            >
              Ir al Portal del Comercio
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>

        <div className="lg:col-span-6 order-1 lg:order-2">
          <div className="rounded-3xl overflow-hidden shadow-xl border border-slate-200 bg-white">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/images/landing/comercios-pos.svg"
              alt="Interfaz POS, control de stock y cobro QR de Mercado Pago para comercios"
              className="w-full h-auto block"
            />
          </div>
        </div>
      </section>

      {/* 5. CÓMO FUNCIONA EN 3 PASOS + CTA FINAL */}
      <section className="bg-[var(--color-secondary)] text-white py-14">
        <div className="max-w-7xl mx-auto px-4 space-y-10">
          <div className="text-center max-w-2xl mx-auto space-y-2">
            <h2 className="text-2xl sm:text-3xl font-extrabold">
              Empezá en menos de 2 minutos
            </h2>
            <p className="text-sm text-blue-200">
              Cuentas validadas por correo, seguridad PCI-safe y acceso inmediato desde celular o PC.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {[
              {
                step: "1",
                title: "Creá tu cuenta",
                desc: "Ingresá con Google, Apple o correo electrónico validado con código de 6 dígitos.",
              },
              {
                step: "2",
                title: "Buscá o configurá tu local",
                desc: "Como consumidor indicás tu ubicación y buscás hasta 5 ítems. Como comercio elegís tus rubros y catálogo.",
              },
              {
                step: "3",
                title: "Conectá y vendé",
                desc: "Chateá por WhatsApp, acercate al comercio más conveniente o cobrá en mostrador con QR y POSNET.",
              },
            ].map((item) => (
              <div
                key={item.step}
                className="bg-white/10 border border-white/15 rounded-2xl p-6 space-y-2"
              >
                <span className="inline-flex w-9 h-9 rounded-xl bg-[var(--color-primary)] text-white font-extrabold items-center justify-center">
                  {item.step}
                </span>
                <h3 className="text-base font-extrabold">{item.title}</h3>
                <p className="text-xs text-blue-100 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Link
              href="/login"
              className="px-7 py-3.5 rounded-xl font-extrabold text-sm bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-lg"
            >
              Ingresar o Crear Cuenta
            </Link>
            <Link
              href="/terminos"
              className="inline-flex items-center gap-1.5 px-5 py-3.5 rounded-xl font-bold text-sm bg-white/10 hover:bg-white/20 text-white border border-white/15"
            >
              <ShieldCheck className="w-4 h-4 text-[var(--color-accent)]" />
              Leer Bases y Condiciones
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
