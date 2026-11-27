"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Barcode,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Database,
  Edit3,
  FolderTree,
  Plus,
  Search,
  Tag,
  Trash2,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { UNIT_TYPE_OPTIONS } from "@/lib/types";
import { useToast } from "@/components/ToastProvider";

interface TaxonomyNode {
  id: string;
  slug: string;
  name: string;
  sort_order: number;
}

interface TaxonomyCategory extends TaxonomyNode {
  subcategories: TaxonomyNode[];
}

interface TaxonomyRubro extends TaxonomyNode {
  icon: string | null;
  is_active: boolean;
  categories: TaxonomyCategory[];
}

interface TaxonomyTree {
  rubros: TaxonomyRubro[];
  total_rubros: number;
  total_categories: number;
  total_subcategories: number;
}

interface GlobalProduct {
  id: string;
  barcode: string | null;
  canonical_name: string;
  brand: string | null;
  presentation: string | null;
  unit_type: string;
  image_url: string | null;
  source: string;
  is_verified: boolean;
  rubro: TaxonomyNode | null;
  category: TaxonomyNode | null;
  subcategory: TaxonomyNode | null;
}

interface GlobalProductList {
  total: number;
  verified_total: number;
  items: GlobalProduct[];
}

interface BrandSummary {
  brand: string;
  products_count: number;
  verified_count: number;
}

type SubTab = "articles" | "brands" | "taxonomy";

export default function MaintenanceTab() {
  const { toastSuccess, toastError } = useToast();
  const [subTab, setSubTab] = useState<SubTab>("articles");

  const [taxonomy, setTaxonomy] = useState<TaxonomyTree | null>(null);
  const [productsData, setProductsData] = useState<GlobalProductList>({
    total: 0,
    verified_total: 0,
    items: [],
  });
  const [brands, setBrands] = useState<BrandSummary[]>([]);
  const [loading, setLoading] = useState(false);

  // Filtros de artículos
  const [searchQ, setSearchQ] = useState("");
  const [filterRubroId, setFilterRubroId] = useState("");
  const [filterCategoryId, setFilterCategoryId] = useState("");
  const [filterBrand, setFilterBrand] = useState("");
  const [filterUnitType, setFilterUnitType] = useState("");
  const [filterVerified, setFilterVerified] = useState<"ALL" | "TRUE" | "FALSE">("ALL");

  // Modal / formulario alta rápida o edición de artículo
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [editingProd, setEditingProd] = useState<GlobalProduct | null>(null);
  const [fBarcode, setFBarcode] = useState("");
  const [fName, setFName] = useState("");
  const [fBrand, setFBrand] = useState("");
  const [fPres, setFPres] = useState("");
  const [fUnitType, setFUnitType] = useState<string>("UNIDAD");
  const [fRubroId, setFRubroId] = useState("");
  const [fCatId, setFCatId] = useState("");
  const [fSubId, setFSubId] = useState("");
  const [fImage, setFImage] = useState("");
  const [fVerified, setFVerified] = useState(true);
  const [saving, setSaving] = useState(false);

  // Marcas
  const [brandSearch, setBrandSearch] = useState("");
  const [renamingBrand, setRenamingBrand] = useState<string | null>(null);
  const [renameTarget, setRenameTarget] = useState("");

  // Taxonomía (Rubros / Categorías / Subrubros)
  const [expandedRubros, setExpandedRubros] = useState<Record<string, boolean>>({});
  const [newRubroName, setNewRubroName] = useState("");
  const [newCatRubroId, setNewCatRubroId] = useState("");
  const [newCatName, setNewCatName] = useState("");
  const [newSubCatId, setNewSubCatId] = useState("");
  const [newSubName, setNewSubName] = useState("");

  const loadTaxonomy = useCallback(async () => {
    try {
      const t = await apiFetch<TaxonomyTree>("/catalog/taxonomy", { merchantId: null });
      setTaxonomy(t);
      if (t.rubros.length > 0) {
        setExpandedRubros((prev) =>
          Object.keys(prev).length === 0 ? { [t.rubros[0].id]: true } : prev
        );
      }
    } catch (e) {
      toastError(e instanceof Error ? e.message : "No se pudo cargar la taxonomía.");
    }
  }, [toastError]);

  const loadBrands = useCallback(async () => {
    try {
      const b = await apiFetch<BrandSummary[]>("/catalog/admin/brands", { merchantId: null });
      setBrands(b);
    } catch {
      setBrands([]);
    }
  }, []);

  const loadProducts = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("limit", "200");
      if (searchQ.trim()) params.set("q", searchQ.trim());
      if (filterRubroId) params.set("rubro_id", filterRubroId);
      if (filterCategoryId) params.set("category_id", filterCategoryId);
      if (filterBrand) params.set("brand", filterBrand);
      if (filterUnitType) params.set("unit_type", filterUnitType);
      if (filterVerified === "TRUE") params.set("verified", "true");
      if (filterVerified === "FALSE") params.set("verified", "false");

      const data = await apiFetch<GlobalProductList>(
        `/catalog/admin/global-products?${params.toString()}`,
        { merchantId: null }
      );
      setProductsData(data);
    } catch (e) {
      toastError(e instanceof Error ? e.message : "Error cargando artículos globales.");
    } finally {
      setLoading(false);
    }
  }, [searchQ, filterRubroId, filterCategoryId, filterBrand, filterUnitType, filterVerified, toastError]);

  useEffect(() => {
    void loadTaxonomy();
    void loadBrands();
  }, [loadTaxonomy, loadBrands]);

  useEffect(() => {
    const t = setTimeout(() => {
      void loadProducts();
    }, 180);
    return () => clearTimeout(t);
  }, [loadProducts]);

  const filterCategories = useMemo(() => {
    if (!taxonomy || !filterRubroId) return [];
    return taxonomy.rubros.find((r) => r.id === filterRubroId)?.categories ?? [];
  }, [taxonomy, filterRubroId]);

  const formCategories = useMemo(() => {
    if (!taxonomy || !fRubroId) return [];
    return taxonomy.rubros.find((r) => r.id === fRubroId)?.categories ?? [];
  }, [taxonomy, fRubroId]);

  const formSubcategories = useMemo(() => {
    if (!fCatId) return [];
    return formCategories.find((c) => c.id === fCatId)?.subcategories ?? [];
  }, [formCategories, fCatId]);

  const allCategoriesFlat = useMemo(() => {
    if (!taxonomy) return [];
    return taxonomy.rubros.flatMap((r) =>
      r.categories.map((c) => ({ ...c, rubroName: r.name }))
    );
  }, [taxonomy]);

  const openCreateModal = () => {
    setEditingProd(null);
    setFBarcode("");
    setFName("");
    setFBrand("");
    setFPres("");
    setFUnitType("UNIDAD");
    setFRubroId("");
    setFCatId("");
    setFSubId("");
    setFImage("");
    setFVerified(true);
    setShowCreateForm(true);
  };

  const openEditModal = (p: GlobalProduct) => {
    setEditingProd(p);
    setFBarcode(p.barcode || "");
    setFName(p.canonical_name);
    setFBrand(p.brand || "");
    setFPres(p.presentation || "");
    setFUnitType(p.unit_type || "UNIDAD");
    setFRubroId(p.rubro?.id || "");
    setFCatId(p.category?.id || "");
    setFSubId(p.subcategory?.id || "");
    setFImage(p.image_url || "");
    setFVerified(p.is_verified);
    setShowCreateForm(true);
  };

  const handleSaveProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editingProd) {
        await apiFetch(`/catalog/admin/global-products/${editingProd.id}`, {
          method: "PATCH",
          merchantId: null,
          body: JSON.stringify({
            barcode: fBarcode.trim() || null,
            canonical_name: fName,
            brand: fBrand || null,
            presentation: fPres || null,
            unit_type: fUnitType,
            rubro_id: fRubroId || null,
            category_id: fCatId || null,
            subcategory_id: fSubId || null,
            image_url: fImage || null,
            is_verified: fVerified,
          }),
        });
        toastSuccess("Artículo actualizado en el Catálogo Maestro Global.");
      } else {
        await apiFetch("/catalog/admin/global-products", {
          method: "POST",
          merchantId: null,
          body: JSON.stringify({
            barcode: fBarcode.trim() || null,
            canonical_name: fName,
            brand: fBrand || null,
            presentation: fPres || null,
            unit_type: fUnitType,
            rubro_id: fRubroId || null,
            category_id: fCatId || null,
            subcategory_id: fSubId || null,
            image_url: fImage || null,
            source: "manual_verified",
            is_verified: fVerified,
          }),
        });
        toastSuccess("Artículo dado de alta en el Catálogo Maestro Global.");
      }
      setShowCreateForm(false);
      await Promise.all([loadProducts(), loadBrands()]);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "No se pudo guardar el artículo.");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleVerified = async (p: GlobalProduct) => {
    try {
      await apiFetch(`/catalog/admin/global-products/${p.id}`, {
        method: "PATCH",
        merchantId: null,
        body: JSON.stringify({ is_verified: !p.is_verified }),
      });
      toastSuccess(
        !p.is_verified
          ? `"${p.canonical_name}" marcado como verificado.`
          : `"${p.canonical_name}" marcado como sin verificar.`
      );
      await Promise.all([loadProducts(), loadBrands()]);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error actualizando verificación.");
    }
  };

  const handleDeleteProduct = async (p: GlobalProduct) => {
    if (!confirm(`¿Eliminar "${p.canonical_name}" (${p.barcode}) del Catálogo Global?`)) return;
    try {
      await apiFetch(`/catalog/admin/global-products/${p.id}`, {
        method: "DELETE",
        merchantId: null,
      });
      toastSuccess("Artículo eliminado del Catálogo Global.");
      await Promise.all([loadProducts(), loadBrands()]);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error eliminando artículo.");
    }
  };

  const handleRenameBrand = async (oldBrand: string) => {
    if (!renameTarget.trim() || renameTarget.trim() === oldBrand) {
      setRenamingBrand(null);
      return;
    }
    try {
      const res = await apiFetch<{ updated_count: number }>("/catalog/admin/brands/rename", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({ old_brand: oldBrand, new_brand: renameTarget.trim() }),
      });
      toastSuccess(`Marca unificada en ${res.updated_count} artículo(s).`);
      setRenamingBrand(null);
      setRenameTarget("");
      await Promise.all([loadBrands(), loadProducts()]);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error renombrando marca.");
    }
  };

  const handleCreateRubro = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newRubroName.trim()) return;
    try {
      await apiFetch("/catalog/admin/taxonomy/rubros", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({ name: newRubroName.trim() }),
      });
      setNewRubroName("");
      toastSuccess("Rubro creado en la taxonomía.");
      await loadTaxonomy();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error creando rubro.");
    }
  };

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCatRubroId || !newCatName.trim()) return;
    try {
      await apiFetch("/catalog/admin/taxonomy/categories", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({ rubro_id: newCatRubroId, name: newCatName.trim() }),
      });
      setNewCatName("");
      toastSuccess("Categoría creada en la taxonomía.");
      await loadTaxonomy();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error creando categoría.");
    }
  };

  const handleCreateSubcategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSubCatId || !newSubName.trim()) return;
    try {
      await apiFetch("/catalog/admin/taxonomy/subcategories", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({ category_id: newSubCatId, name: newSubName.trim() }),
      });
      setNewSubName("");
      toastSuccess("Subrubro creado en la taxonomía.");
      await loadTaxonomy();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error creando subrubro.");
    }
  };

  const handleDeleteSubcategory = async (subId: string, name: string) => {
    if (!confirm(`¿Eliminar el subrubro "${name}"? Los artículos asociados quedarán sin subrubro.`)) {
      return;
    }
    try {
      await apiFetch(`/catalog/admin/taxonomy/subcategories/${subId}`, {
        method: "DELETE",
        merchantId: null,
      });
      toastSuccess("Subrubro eliminado.");
      await loadTaxonomy();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error eliminando subrubro.");
    }
  };

  const filteredBrands = useMemo(() => {
    const q = brandSearch.trim().toLowerCase();
    if (!q) return brands;
    return brands.filter((b) => b.brand.toLowerCase().includes(q));
  }, [brands, brandSearch]);

  return (
    <div className="space-y-5">
      {/* Encabezado + KPIs de Mantenimiento */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Artículos Globales</p>
          <p className="text-2xl font-extrabold text-[#072083] mt-1">{productsData.total}</p>
          <p className="text-[11px] text-emerald-700 font-semibold mt-0.5">
            {productsData.verified_total} verificados
          </p>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Marcas Activas</p>
          <p className="text-2xl font-extrabold text-[#F85B1A] mt-1">{brands.length}</p>
          <p className="text-[11px] text-slate-500 mt-0.5">Normalizadas y unificables</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Rubros / Categorías</p>
          <p className="text-2xl font-extrabold text-[#072083] mt-1">
            {taxonomy?.total_rubros ?? 0}{" "}
            <span className="text-base font-bold text-slate-400">/</span>{" "}
            {taxonomy?.total_categories ?? 0}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">Taxonomía comercial AR</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Subrubros (Nivel 3)</p>
          <p className="text-2xl font-extrabold text-amber-600 mt-1">
            {taxonomy?.total_subcategories ?? 0}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">Autocompletado POS y filtros</p>
        </div>
      </div>

      {/* Sub-navegación de Mantenimiento */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-2xl p-2 shadow-2xs">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              { id: "articles", label: `Artículos (${productsData.total})`, icon: Barcode },
              { id: "brands", label: `Marcas (${brands.length})`, icon: Tag },
              {
                id: "taxonomy",
                label: `Rubros y Subrubros (${taxonomy?.total_subcategories ?? 0})`,
                icon: FolderTree,
              },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setSubTab(item.id)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold transition-colors cursor-pointer ${
                  subTab === item.id
                    ? "bg-[#F85B1A] text-white shadow-xs"
                    : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>

        {subTab === "articles" && (
          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            Nuevo Artículo Global
          </button>
        )}
      </div>

      {/* ================= SUB-TAB 1: ARTÍCULOS GLOBALES ================= */}
      {subTab === "articles" && (
        <div className="space-y-4">
          {/* Barra de búsqueda y filtros */}
          <div className="bg-white border border-slate-200 rounded-2xl p-4 grid grid-cols-1 md:grid-cols-12 gap-3 shadow-2xs">
            <div className="md:col-span-4 relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                placeholder="Buscar por nombre, marca o código EAN..."
                className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#072083]"
              />
            </div>

            <select
              value={filterRubroId}
              onChange={(e) => {
                setFilterRubroId(e.target.value);
                setFilterCategoryId("");
              }}
              className="md:col-span-2 px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white"
            >
              <option value="">Todos los rubros</option>
              {taxonomy?.rubros.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>

            <select
              value={filterCategoryId}
              onChange={(e) => setFilterCategoryId(e.target.value)}
              disabled={!filterRubroId}
              className="md:col-span-2 px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white disabled:opacity-50"
            >
              <option value="">Todas las categorías</option>
              {filterCategories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>

            <select
              value={filterBrand}
              onChange={(e) => setFilterBrand(e.target.value)}
              className="md:col-span-2 px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white"
            >
              <option value="">Todas las marcas</option>
              {brands.map((b) => (
                <option key={b.brand} value={b.brand}>
                  {b.brand} ({b.products_count})
                </option>
              ))}
            </select>

            <select
              value={filterUnitType}
              onChange={(e) => setFilterUnitType(e.target.value)}
              className="md:col-span-2 px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white"
            >
              <option value="">Unidad: Todas</option>
              {UNIT_TYPE_OPTIONS.map((u) => (
                <option key={u} value={u}>
                  {u}
                </option>
              ))}
            </select>

            <select
              value={filterVerified}
              onChange={(e) => setFilterVerified(e.target.value as "ALL" | "TRUE" | "FALSE")}
              className="md:col-span-2 px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white"
            >
              <option value="ALL">Estado: Todos</option>
              <option value="TRUE">Solo Verificados</option>
              <option value="FALSE">Sin verificar</option>
            </select>
          </div>

          {/* Tabla de artículos */}
          <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-2xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-bold">Código EAN</th>
                    <th className="px-4 py-3 font-bold">Artículo Canónico</th>
                    <th className="px-4 py-3 font-bold">Marca</th>
                    <th className="px-4 py-3 font-bold">Rubro / Categoría / Subrubro</th>
                    <th className="px-4 py-3 font-bold">Origen</th>
                    <th className="px-4 py-3 font-bold text-center">Estado</th>
                    <th className="px-4 py-3 font-bold text-right">Acciones</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {loading && productsData.items.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                        Cargando catálogo maestro global...
                      </td>
                    </tr>
                  ) : productsData.items.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                        No se encontraron artículos con esos filtros.
                      </td>
                    </tr>
                  ) : (
                    productsData.items.map((p) => (
                      <tr key={p.id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 font-mono font-bold text-[#072083]">
                          {p.barcode || <span className="text-slate-400 font-sans font-normal">Sin código</span>}
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-bold text-slate-900">{p.canonical_name}</div>
                          <div className="flex flex-wrap items-center gap-1.5 mt-0.5">
                            {p.presentation && (
                              <span className="text-[11px] text-slate-500">{p.presentation}</span>
                            )}
                            <span className="px-1.5 py-0.5 rounded bg-slate-100 text-[#072083] text-[10px] font-bold">
                              {p.unit_type || "UNIDAD"}
                            </span>
                          </div>
                        </td>
                        <td className="px-4 py-3 font-semibold text-slate-700">
                          {p.brand || <span className="text-slate-400">—</span>}
                        </td>
                        <td className="px-4 py-3 text-[11px] text-slate-600">
                          {p.rubro ? (
                            <div className="flex flex-wrap items-center gap-1">
                              <span className="font-bold text-[#072083]">{p.rubro.name}</span>
                              {p.category && (
                                <>
                                  <span className="text-slate-400">›</span>
                                  <span>{p.category.name}</span>
                                </>
                              )}
                              {p.subcategory && (
                                <>
                                  <span className="text-slate-400">›</span>
                                  <span className="px-1.5 py-0.5 rounded bg-orange-50 text-[#F85B1A] font-semibold">
                                    {p.subcategory.name}
                                  </span>
                                </>
                              )}
                            </div>
                          ) : (
                            <span className="text-amber-600 font-semibold">Sin clasificar</span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-600">
                            {p.source}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-center">
                          <button
                            type="button"
                            onClick={() => handleToggleVerified(p)}
                            title="Cambiar estado de verificación"
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold cursor-pointer ${
                              p.is_verified
                                ? "bg-emerald-100 text-emerald-700"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            <CheckCircle2 className="w-3 h-3" />
                            {p.is_verified ? "Verificado" : "Pendiente"}
                          </button>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => openEditModal(p)}
                              title="Editar artículo"
                              className="p-1.5 rounded-lg text-slate-600 hover:bg-blue-50 hover:text-[#072083] cursor-pointer"
                            >
                              <Edit3 className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteProduct(p)}
                              title="Eliminar artículo"
                              className="p-1.5 rounded-lg text-slate-500 hover:bg-red-50 hover:text-red-600 cursor-pointer"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ================= SUB-TAB 2: MARCAS ================= */}
      {subTab === "brands" && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="relative flex-1 min-w-[240px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={brandSearch}
                onChange={(e) => setBrandSearch(e.target.value)}
                placeholder="Filtrar marcas..."
                className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#072083]"
              />
            </div>
            <p className="text-xs text-slate-500">
              Podés renombrar o unificar marcas duplicadas en todos los artículos con un clic.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {filteredBrands.map((b) => (
              <div
                key={b.brand}
                className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col justify-between gap-3 shadow-2xs"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-extrabold text-sm text-[#072083]">{b.brand}</h3>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {b.products_count} artículo(s) · {b.verified_count} verificado(s)
                    </p>
                  </div>
                  <span className="px-2 py-0.5 rounded-full text-[11px] font-extrabold bg-orange-50 text-[#F85B1A]">
                    {b.products_count}
                  </span>
                </div>

                {renamingBrand === b.brand ? (
                  <div className="flex items-center gap-1.5">
                    <input
                      type="text"
                      value={renameTarget}
                      onChange={(e) => setRenameTarget(e.target.value)}
                      className="flex-1 px-2.5 py-1.5 rounded-lg border border-[#072083] text-xs"
                      placeholder="Nuevo nombre de marca"
                    />
                    <button
                      type="button"
                      onClick={() => handleRenameBrand(b.brand)}
                      className="px-2.5 py-1.5 rounded-lg bg-[#072083] text-white text-xs font-bold cursor-pointer"
                    >
                      OK
                    </button>
                    <button
                      type="button"
                      onClick={() => setRenamingBrand(null)}
                      className="p-1.5 rounded-lg bg-slate-100 text-slate-600 cursor-pointer"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setFilterBrand(b.brand);
                        setSubTab("articles");
                      }}
                      className="flex-1 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold cursor-pointer"
                    >
                      Ver artículos
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setRenamingBrand(b.brand);
                        setRenameTarget(b.brand);
                      }}
                      className="px-3 py-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 text-[#072083] text-xs font-bold cursor-pointer"
                    >
                      Renombrar
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ================= SUB-TAB 3: RUBROS Y SUBRUBROS ================= */}
      {subTab === "taxonomy" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Árbol interactivo de 3 niveles */}
          <div className="lg:col-span-8 space-y-3">
            {taxonomy?.rubros.map((r) => {
              const isOpen = Boolean(expandedRubros[r.id]);
              return (
                <div
                  key={r.id}
                  className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-2xs"
                >
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedRubros((prev) => ({ ...prev, [r.id]: !prev[r.id] }))
                    }
                    className="w-full px-4 py-3 flex items-center justify-between gap-3 bg-slate-50/80 hover:bg-slate-100/80 cursor-pointer"
                  >
                    <div className="flex items-center gap-2">
                      {isOpen ? (
                        <ChevronDown className="w-4 h-4 text-[#072083]" />
                      ) : (
                        <ChevronRight className="w-4 h-4 text-slate-400" />
                      )}
                      <span className="font-extrabold text-sm text-[#072083]">{r.name}</span>
                      <span className="text-[11px] font-mono text-slate-400">({r.slug})</span>
                    </div>
                    <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-blue-50 text-[#072083]">
                      {r.categories.length} cat. ·{" "}
                      {r.categories.reduce((acc, c) => acc + c.subcategories.length, 0)} subrubros
                    </span>
                  </button>

                  {isOpen && (
                    <div className="p-4 space-y-3 divide-y divide-slate-100">
                      {r.categories.length === 0 ? (
                        <p className="text-xs text-slate-400">Sin categorías cargadas.</p>
                      ) : (
                        r.categories.map((c) => (
                          <div key={c.id} className="pt-2 first:pt-0">
                            <div className="flex items-center justify-between mb-2">
                              <h4 className="font-bold text-xs text-slate-800">{c.name}</h4>
                              <span className="text-[10px] text-slate-400">
                                {c.subcategories.length} subrubros
                              </span>
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {c.subcategories.map((s) => (
                                <span
                                  key={s.id}
                                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-orange-50 text-[#F85B1A] border border-orange-200/70"
                                >
                                  {s.name}
                                  <button
                                    type="button"
                                    onClick={() => handleDeleteSubcategory(s.id, s.name)}
                                    title="Eliminar subrubro"
                                    className="hover:text-red-700 cursor-pointer"
                                  >
                                    <X className="w-3 h-3" />
                                  </button>
                                </span>
                              ))}
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Formularios de alta rápida en taxonomía */}
          <div className="lg:col-span-4 space-y-4">
            <form
              onSubmit={handleCreateRubro}
              className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2.5 shadow-2xs"
            >
              <h3 className="font-extrabold text-xs uppercase text-[#072083]">
                1. Nuevo Rubro (Nivel 1)
              </h3>
              <input
                type="text"
                value={newRubroName}
                onChange={(e) => setNewRubroName(e.target.value)}
                placeholder="Ej. Farmacia y Salud"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs"
                required
              />
              <button
                type="submit"
                className="w-full py-2 rounded-xl bg-[#072083] hover:bg-[#04134D] text-white text-xs font-bold cursor-pointer"
              >
                Agregar Rubro
              </button>
            </form>

            <form
              onSubmit={handleCreateCategory}
              className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2.5 shadow-2xs"
            >
              <h3 className="font-extrabold text-xs uppercase text-[#072083]">
                2. Nueva Categoría (Nivel 2)
              </h3>
              <select
                value={newCatRubroId}
                onChange={(e) => setNewCatRubroId(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white"
                required
              >
                <option value="">Elegí un Rubro...</option>
                {taxonomy?.rubros.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                value={newCatName}
                onChange={(e) => setNewCatName(e.target.value)}
                placeholder="Ej. Congelados y Helados"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs"
                required
              />
              <button
                type="submit"
                className="w-full py-2 rounded-xl bg-[#072083] hover:bg-[#04134D] text-white text-xs font-bold cursor-pointer"
              >
                Agregar Categoría
              </button>
            </form>

            <form
              onSubmit={handleCreateSubcategory}
              className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2.5 shadow-2xs"
            >
              <h3 className="font-extrabold text-xs uppercase text-[#F85B1A]">
                3. Nuevo Subrubro (Nivel 3)
              </h3>
              <select
                value={newSubCatId}
                onChange={(e) => setNewSubCatId(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white"
                required
              >
                <option value="">Elegí una Categoría...</option>
                {allCategoriesFlat.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.rubroName} › {c.name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                value={newSubName}
                onChange={(e) => setNewSubName(e.target.value)}
                placeholder="Ej. Alfajores Sin TACC"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs"
                required
              />
              <button
                type="submit"
                className="w-full py-2 rounded-xl bg-[#F85B1A] hover:bg-[#D9480F] text-white text-xs font-bold cursor-pointer"
              >
                Agregar Subrubro
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Modal Alta / Edición de Artículo Global */}
      {showCreateForm && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleSaveProduct}
            className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full p-5 space-y-3"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-extrabold text-base text-[#072083] flex items-center gap-2">
                <Database className="w-4 h-4 text-[#F85B1A]" />
                {editingProd ? "Editar Artículo Global" : "Nuevo Artículo en Catálogo Global"}
              </h3>
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="p-1 rounded-lg hover:bg-slate-100 cursor-pointer"
              >
                <X className="w-4 h-4 text-slate-500" />
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="font-bold text-slate-700 block mb-1">
                  Código de Barras (opcional · único si se informa)
                </label>
                <input
                  type="text"
                  value={fBarcode}
                  onChange={(e) => setFBarcode(e.target.value)}
                  placeholder="Dejar vacío si no tiene EAN"
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 font-mono"
                />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">Marca</label>
                <input
                  type="text"
                  value={fBrand}
                  onChange={(e) => setFBrand(e.target.value)}
                  placeholder="Ej. Guaymallén"
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">
                  Nombre Canónico (Tipo + Marca + Variedad + Presentación)
                </label>
                <input
                  type="text"
                  value={fName}
                  onChange={(e) => setFName(e.target.value)}
                  placeholder="Ej. Alfajor Guaymallén Dulce de Leche 38g"
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                  required
                />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">Presentación</label>
                <input
                  type="text"
                  value={fPres}
                  onChange={(e) => setFPres(e.target.value)}
                  placeholder="Ej. 38G, 500ML, A4 X 84 HOJAS"
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">Tipo de unidad</label>
                <select
                  value={fUnitType}
                  onChange={(e) => setFUnitType(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white font-semibold"
                >
                  {UNIT_TYPE_OPTIONS.map((u) => (
                    <option key={u} value={u}>
                      {u}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">URL Imagen (opcional)</label>
                <input
                  type="url"
                  value={fImage}
                  onChange={(e) => setFImage(e.target.value)}
                  placeholder="https://..."
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">Rubro</label>
                <select
                  value={fRubroId}
                  onChange={(e) => {
                    setFRubroId(e.target.value);
                    setFCatId("");
                    setFSubId("");
                  }}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white"
                >
                  <option value="">Sin rubro</option>
                  {taxonomy?.rubros.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">Categoría</label>
                <select
                  value={fCatId}
                  onChange={(e) => {
                    setFCatId(e.target.value);
                    setFSubId("");
                  }}
                  disabled={!fRubroId}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white disabled:opacity-50"
                >
                  <option value="">Sin categoría</option>
                  {formCategories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">Subrubro</label>
                <select
                  value={fSubId}
                  onChange={(e) => setFSubId(e.target.value)}
                  disabled={!fCatId}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white disabled:opacity-50"
                >
                  <option value="">Sin subrubro</option>
                  {formSubcategories.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 pt-1">
              <input
                type="checkbox"
                checked={fVerified}
                onChange={(e) => setFVerified(e.target.checked)}
                className="rounded border-slate-300"
              />
              Marcar como verificado (protegido frente a importaciones automáticas)
            </label>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-slate-100 text-slate-700 cursor-pointer"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="px-5 py-2 rounded-xl text-xs font-bold bg-[#F85B1A] hover:bg-[#D9480F] text-white disabled:opacity-50 cursor-pointer"
              >
                {saving ? "Guardando..." : "Guardar Artículo"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
