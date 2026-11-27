"use client";

import { useState } from "react";
import { MessageSquareHeart, Star, X } from "lucide-react";
import { useToast } from "@/components/ToastProvider";
import { apiFetch } from "@/lib/api";

export interface PendingSearchSession {
  terms: string[];
  scope: string;
  merchants: { id: string; name: string }[];
  latitude: number;
  longitude: number;
  timestamp: number;
}

interface SearchFeedbackModalProps {
  session: PendingSearchSession;
  onClose: () => void;
}

export default function SearchFeedbackModal({ session, onClose }: SearchFeedbackModalProps) {
  const { toastSuccess, toastError } = useToast();
  const [step, setStep] = useState<"ask" | "found" | "not_found">("ask");
  const [selectedMerchantId, setSelectedMerchantId] = useState<string>(
    session.merchants[0]?.id || ""
  );
  const [rating, setRating] = useState<number>(5);
  const [comment, setComment] = useState<string>("");
  const [unmetItem, setUnmetItem] = useState<string>(session.terms.join(", ").toUpperCase());
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (found: boolean) => {
    setSubmitting(true);
    try {
      const res = await apiFetch<{ message: string }>("/consumer/search-feedback", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({
          search_terms: session.terms,
          scope: session.scope,
          found,
          merchant_id: found && selectedMerchantId ? selectedMerchantId : null,
          rating: found ? rating : null,
          comment: comment.trim() || null,
          unmet_item_name: !found ? unmetItem.trim() || session.terms.join(", ") : null,
          latitude: session.latitude,
          longitude: session.longitude,
        }),
      });
      toastSuccess(res.message);
      onClose();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "No se pudo enviar tu respuesta.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white border border-slate-200 rounded-2xl max-w-md w-full p-5 shadow-2xl space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2">
            <div className="w-9 h-9 rounded-xl bg-[#F85B1A]/15 text-[#F85B1A] flex items-center justify-center shrink-0">
              <MessageSquareHeart className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-extrabold text-sm text-[#072083]">
                ¿Encontraste lo que buscabas?
              </h3>
              <p className="text-xs text-slate-500">
                Tu última búsqueda: <strong>{session.terms.join(", ")}</strong>
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-700 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {step === "ask" && (
          <div className="grid grid-cols-2 gap-3 pt-1">
            <button
              type="button"
              onClick={() => setStep("found")}
              className="py-3 px-4 rounded-xl font-extrabold text-xs bg-emerald-600 hover:bg-emerald-700 text-white cursor-pointer"
            >
              ¡Sí, lo encontré!
            </button>
            <button
              type="button"
              onClick={() => setStep("not_found")}
              className="py-3 px-4 rounded-xl font-extrabold text-xs bg-[#F5B700] hover:bg-amber-500 text-slate-950 cursor-pointer"
            >
              No lo encontré
            </button>
          </div>
        )}

        {step === "found" && (
          <div className="space-y-3">
            {session.merchants.length > 0 && (
              <div>
                <label className="block text-xs font-bold mb-1">¿En qué comercio lo conseguiste?</label>
                <select
                  value={selectedMerchantId}
                  onChange={(e) => setSelectedMerchantId(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white"
                >
                  {session.merchants.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div>
              <label className="block text-xs font-bold mb-1">Calificá al local</label>
              <div className="flex items-center gap-1.5">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setRating(n)}
                    className="p-1 cursor-pointer"
                  >
                    <Star
                      className={`w-6 h-6 ${
                        n <= rating ? "fill-[#F5B700] text-[#F5B700]" : "text-slate-300"
                      }`}
                    />
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">Contanos tu experiencia (opcional)</label>
              <textarea
                rows={3}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Buena atención, precio acorde..."
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <button
              type="button"
              disabled={submitting}
              onClick={() => handleSubmit(true)}
              className="w-full py-2.5 rounded-xl font-extrabold text-xs bg-[#F85B1A] hover:bg-[#e04c10] text-white cursor-pointer disabled:opacity-50"
            >
              {submitting ? "Guardando..." : "Publicar reseña del comercio"}
            </button>
          </div>
        )}

        {step === "not_found" && (
          <div className="space-y-3">
            <div>
              <label className="block text-xs font-bold mb-1">
                ¿Qué buscabas y nadie vende todavía?
              </label>
              <input
                type="text"
                value={unmetItem}
                onChange={(e) => setUnmetItem(e.target.value.toUpperCase())}
                placeholder="EJ. TORNILLOS DE ACERO INOXIDABLE"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">Comentario para el sistema (opcional)</label>
              <textarea
                rows={2}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Detalles de marca, medida o zona..."
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <button
              type="button"
              disabled={submitting}
              onClick={() => handleSubmit(false)}
              className="w-full py-2.5 rounded-xl font-extrabold text-xs bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer disabled:opacity-50"
            >
              {submitting ? "Enviando..." : "Enviar sugerencia al sistema"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
