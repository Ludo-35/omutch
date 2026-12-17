"use client";

import React, { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type Mode = "home" | "vendeur" | "acheteur" | "pro";
type AcheteurTab = "verifier" | "conseiller";

interface OptionsMarque {
  modeles?: string[];
  energies?: string[];
  boites?: string[];
  familles_moteur?: string[];
}

interface EstimationResult {
  particulier?: {
    q15_rapide?: number;
    q50_ideal?: number;
    q85_patient?: number;
  };
  pro?: {
    q50_affiche?: number;
  };
  projection_3ans?: {
    prix_estime_dans_3ans?: number;
    decote_estimee_euros?: number;
  };
  marche_local?: {
    nb_comparables_nationaux?: number;
  };
  prix_revente_cible?: number;
  frais_remise_en_etat?: number;
  marge_estimee?: number;
  reprise_conseillee?: number;
}

interface AnnonceResult {
  titre: string;
  corps: string;
  prix_affiche: number;
  fourchette_nego: string;
}

interface Pepite {
  marque: string;
  modele: string;
  annee: number;
  kilometrage: number;
  energie: string;
  boite_vitesse: string;
  prix: number;
  dept: string;
  source: string;
  url?: string;
  ecart_euros?: number;
  ecart_pct?: number;
}

interface DeptStat {
  dept: string;
  nb_annonces: number;
  prix_median: number;
}

interface ConseilRec {
  marque: string;
  modele: string;
  nb_annonces: number;
  prix_median: number;
  prix_min: number;
  km_median: number;
  annee_moyenne: number;
  pourquoi: string;
}

function PriceRoller({ value }: { value: number }) {
  const [display, setDisplay] = useState(0);

  useEffect(() => {
    const duration = 700;
    const start = performance.now();
    let frame = 0;

    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplay(Math.round(value * eased));
      if (progress < 1) frame = requestAnimationFrame(tick);
    };

    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value]);

  return <span>{display.toLocaleString("fr-FR")} €</span>;
}

export default function HomePage() {
  const [mode, setMode] = useState<Mode>("home");
  const [acheteurTab, setAcheteurTab] = useState<AcheteurTab>("verifier");

  const [marques, setMarques] = useState<string[]>([]);
  const [options, setOptions] = useState<OptionsMarque>({});
  const [loading, setLoading] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [resultat, setResultat] = useState<EstimationResult | null>(null);

  const [annonce, setAnnonce] = useState<AnnonceResult | null>(null);
  const [loadingAnnonce, setLoadingAnnonce] = useState(false);
  const [copieOk, setCopieOk] = useState(false);

  const [pepites, setPepites] = useState<{ q15_reference: number; total_analyse: number; pepites: Pepite[] } | null>(null);
  const [loadingPepites, setLoadingPepites] = useState(false);

  const [depts, setDepts] = useState<{ total_depts: number; moins_chers: DeptStat[]; plus_chers: DeptStat[] } | null>(null);
  const [loadingDepts, setLoadingDepts] = useState(false);
  const [deptSelectionne, setDeptSelectionne] = useState<string | null>(null);
  const [annoncesDept, setAnnoncesDept] = useState<Pepite[]>([]);
  const [loadingAnnoncesDept, setLoadingAnnoncesDept] = useState(false);

  const [conseilForm, setConseilForm] = useState({
    budget_max: 12000,
    usage: "polyvalent",
    boite: "INDIFFERENT",
    energie: "INDIFFERENT",
    km_max: 150000,
    annee_min: 2016,
  });
  const [conseils, setConseils] = useState<ConseilRec[] | null>(null);
  const [loadingConseil, setLoadingConseil] = useState(false);

  const [form, setForm] = useState({
    marque: "",
    modele: "",
    annee: 2019,
    kilometrage: 85000,
    energie: "ESSENCE",
    boite: "MANUELLE",
    puissance_ch: 110,
    cylindree_l: 1.2,
    famille_moteur: "",
    code_postal: "35250",
    etat: "Très bon état",
    options_cles: "",
  });

  // Charger les marques au démarrage
  useEffect(() => {
    fetch(`${API_URL}/marques`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((data) => {
        const liste = Array.isArray(data) ? data : data?.marques || [];
        setMarques(liste);
        if (liste.length > 0 && !form.marque) {
          setForm((prev) => ({ ...prev, marque: liste[0] }));
        }
      })
      .catch(() => setErreur("Impossible de charger la liste des marques. Vérifiez que l'API tourne."));
  }, []);

  // Charger les options quand la marque change
  useEffect(() => {
    if (!form.marque) return;
    fetch(`${API_URL}/options/${encodeURIComponent(form.marque)}`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((data: OptionsMarque) => {
        setOptions(data);
        setForm((prev) => ({
          ...prev,
          modele: data.modeles?.includes(prev.modele) ? prev.modele : (data.modeles?.[0] || prev.modele),
          energie: data.energies?.includes(prev.energie) ? prev.energie : (data.energies?.[0] || prev.energie),
          boite: data.boites?.includes(prev.boite) ? prev.boite : (data.boites?.[0] || prev.boite),
          famille_moteur: data.familles_moteur?.[0] || prev.famille_moteur,
        }));
      })
      .catch(() => setOptions({}));
  }, [form.marque]);

  const updateField = (key: string, value: string | number) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const resetToMode = (nextMode: Mode) => {
    setMode(nextMode);
    setAcheteurTab("verifier");
    setResultat(null);
    setAnnonce(null);
    setPepites(null);
    setDepts(null);
    setDeptSelectionne(null);
    setAnnoncesDept([]);
    setConseils(null);
    setErreur(null);
    setCopieOk(false);
  };

  const buildPayload = (override?: Partial<typeof form>) => {
    const f = { ...form, ...override };
    return {
      marque: f.marque,
      modele: f.modele,
      annee: Number(f.annee),
      kilometrage: Number(f.kilometrage),
      energie: f.energie,
      boite: f.boite,
      puissance_ch: Number(f.puissance_ch),
      cylindree_l: Number(f.cylindree_l),
      famille_moteur: f.famille_moteur,
      code_postal: f.code_postal,
    };
  };

  const executerEstimation = async (override?: Partial<typeof form>) => {
    setLoading(true);
    setErreur(null);
    setResultat(null);
    setAnnonce(null);
    setPepites(null);
    setDepts(null);
    setDeptSelectionne(null);
    setAnnoncesDept([]);

    try {
      const endpoint = mode === "pro" ? "/pro/reprise" : "/estimer";
      const res = await fetch(`${API_URL}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload(override)),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail ? JSON.stringify(errData.detail) : `Erreur HTTP ${res.status}`); }  setResultat(await res.json()); } catch (err) { setErreur(err instanceof Error ? err.message : "Impossible de calculer l'estimation."); } finally { setLoading(false); } };  const lancerCalcul = async (e: React.FormEvent) => { e.preventDefault(); await executerEstimation(); };  const estimerDepuisConseil = async (rec: ConseilRec) => { const override = { marque: rec.marque, modele: rec.modele, annee: rec.annee_moyenne, kilometrage: rec.km_median, }; setForm((prev) => ({ ...prev, ...override })); setAcheteurTab("verifier"); await executerEstimation(override); };  const prixQ15 = Math.round(Number(resultat?.particulier?.q15_rapide ?? 0)); const prixQ50 = Math.round( Number( mode === "pro" ? (resultat?.reprise_conseillee ?? resultat?.pro?.q50_affiche ?? 0) : (resultat?.particulier?.q50_ideal ?? 0) ) ); const prixQ85 = Math.round(Number(resultat?.particulier?.q85_patient ?? 0)); const nbAnnonces = Number(resultat?.marche_local?.nb_comparables_nationaux ?? 0);  const genererAnnonce = async () => { if (!resultat) return; setLoadingAnnonce(true); setCopieOk(false); setErreur(null); try { const res = await fetch(`${API_URL}/generer-annonce`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...buildPayload(),
          prix_estime: prixQ50,
          prix_bas: prixQ15,
          prix_haut: prixQ85,
          nb_annonces_marche: nbAnnonces,
          etat: form.etat,
          options_cles: form.options_cles,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail ? JSON.stringify(errData.detail) : `Erreur HTTP ${res.status}`); } setAnnonce(await res.json()); } catch (err) { setErreur(err instanceof Error ? err.message : "Erreur lors de la génération de l'annonce."); } finally { setLoadingAnnonce(false); } };  const copierAnnonce = () => { if (!annonce) return; navigator.clipboard.writeText(`${annonce.titre}\n\n${annonce.corps}`); setCopieOk(true); setTimeout(() => setCopieOk(false), 2500); };  const chargerPepites = async () => { setLoadingPepites(true); setErreur(null); try { const res = await fetch(`${API_URL}/acheteur/pepites`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail ? JSON.stringify(errData.detail) : `Erreur HTTP ${res.status}`); } setPepites(await res.json()); } catch (err) { setErreur(err instanceof Error ? err.message : "Impossible de charger les pépites."); } finally { setLoadingPepites(false); } };  const chargerDepartements = async () => { setLoadingDepts(true); setDeptSelectionne(null); setAnnoncesDept([]); setErreur(null); try { const res = await fetch(`${API_URL}/pro/departements`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail ? JSON.stringify(errData.detail) : `Erreur HTTP ${res.status}`);
      }
      setDepts(await res.json());
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Impossible de charger les écarts par département.");
    } finally {
      setLoadingDepts(false);
    }
  };

  const chargerAnnoncesDept = async (dept: string) => {
    setDeptSelectionne(dept);
    setLoadingAnnoncesDept(true);
    setErreur(null);
    try {
      const res = await fetch(`${API_URL}/pro/departements/${encodeURIComponent(dept)}/annonces`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail ? JSON.stringify(errData.detail) : `Erreur HTTP ${res.status}`); } const data = await res.json(); setAnnoncesDept(data.annonces || []); } catch (err) { setErreur(err instanceof Error ? err.message : "Impossible de charger les annonces de ce département."); } finally { setLoadingAnnoncesDept(false); } };  const demanderConseil = async (e: React.FormEvent) => { e.preventDefault(); setLoadingConseil(true); setErreur(null); try { const res = await fetch(`${API_URL}/acheteur/conseiller`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(conseilForm),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail ? JSON.stringify(errData.detail) : `Erreur HTTP ${res.status}`);
      }
      const data = await res.json();
      setConseils(data.recommendations || []);
    } catch (err) {
      setErreur(err instanceof Error ? err.message : "Impossible de générer des recommandations.");
    } finally {
      setLoadingConseil(false);
    }
  };

  return (
    <main className="min-h-screen bg-[#FAF7F2] text-stone-900 px-4 py-12 md:py-16">
      <div className="mx-auto max-w-4xl">
        {/* En-tête */}
        <div className="text-center mb-10">
          <button
            onClick={() => resetToMode("home")}
            className="inline-flex items-center gap-2 rounded-full bg-amber-100/80 px-4 py-1.5 text-xs font-semibold uppercase tracking-wider text-amber-900 hover:bg-amber-200/80 transition"
          >
            Omutch · Cote IA
          </button>
          <h1 className="mt-4 text-3xl md:text-5xl font-bold tracking-tight text-stone-900">
            Le vrai prix de votre voiture, sans deviner.
          </h1>
        </div>

        <AnimatePresence mode="wait">
          {mode === "home" ? (
            <motion.div
              key="home"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              transition={{ duration: 0.25 }}
            >
              <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                <button
                  onClick={() => resetToMode("vendeur")}
                  className="group rounded-3xl border border-stone-200 bg-white p-7 text-left shadow-sm transition hover:-translate-y-1 hover:border-amber-300 hover:shadow-md"
                >
                  <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-amber-100 text-xl">
                    🏷️
                  </div>
                  <h2 className="text-xl font-semibold text-stone-900">Je vends ma voiture</h2>
                  <p className="mt-2 text-sm text-stone-600">
                    Fixez un prix juste et générez votre annonce prête à publier.
                  </p>
                </button>

                <button
                  onClick={() => resetToMode("acheteur")}
                  className="group rounded-3xl border border-stone-200 bg-white p-7 text-left shadow-sm transition hover:-translate-y-1 hover:border-amber-300 hover:shadow-md"
                >
                  <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-emerald-100 text-xl">
                    🔍
                  </div>
                  <h2 className="text-xl font-semibold text-stone-900">J&apos;achète un véhicule</h2>
                  <p className="mt-2 text-sm text-stone-600">
                    Vérifiez le juste prix, trouvez des pépites ou faites-vous conseiller.
                  </p>
                </button>

                <button
                  onClick={() => resetToMode("pro")}
                  className="group rounded-3xl border border-stone-200 bg-white p-7 text-left shadow-sm transition hover:-translate-y-1 hover:border-amber-300 hover:shadow-md"
                >
                  <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-stone-200 text-xl">
                    💼
                  </div>
                  <h2 className="text-xl font-semibold text-stone-900">Espace Pro</h2>
                  <p className="mt-2 text-sm text-stone-600">
                    Calculez votre reprise, votre marge et les écarts par département.
                  </p>
                </button>
              </div>

              <p className="mt-8 text-center text-base font-medium text-stone-600">
                Vendez plus vite. Achetez au juste prix.
              </p>
            </motion.div>
          ) : (
            <motion.div
              key={mode}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              transition={{ duration: 0.25 }}
              className="rounded-3xl border border-stone-200 bg-white p-6 md:p-8 shadow-sm"
            >
              <div className="flex items-center justify-between mb-6">
                <h2 className="text-2xl font-bold text-stone-900">
                  {mode === "vendeur" && "Estimation Vendeur"}
                  {mode === "acheteur" && "Espace Acheteur"}
                  {mode === "pro" && "Calcul de reprise Pro"}
                </h2>
                <button
                  onClick={() => resetToMode("home")}
                  className="rounded-xl px-3 py-1.5 text-sm font-medium text-stone-600 hover:bg-stone-100 transition"
                >
                  ← Retour
                </button>
              </div>

              {/* Onglets Acheteur */}
              {mode === "acheteur" && (
                <div className="mb-6 flex gap-2 rounded-2xl bg-stone-100 p-1">
                  <button
                    type="button"
                    onClick={() => {
                      setAcheteurTab("verifier");
                      setErreur(null);
                    }}
                    className={`flex-1 rounded-xl py-2.5 text-sm font-semibold transition ${
                      acheteurTab === "verifier"
                        ? "bg-white text-stone-900 shadow-sm"
                        : "text-stone-500 hover:text-stone-700"
                    }`}
                  >
                    J&apos;ai déjà un modèle en tête
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAcheteurTab("conseiller");
                      setErreur(null);
                    }}
                    className={`flex-1 rounded-xl py-2.5 text-sm font-semibold transition ${
                      acheteurTab === "conseiller"
                        ? "bg-white text-emerald-800 shadow-sm"
                        : "text-stone-500 hover:text-stone-700"
                    }`}
                  >
                    Conseille-moi
                  </button>
                </div>
              )}

              {mode === "acheteur" && acheteurTab === "conseiller" ? (
                <div className="space-y-6">
                  <form onSubmit={demanderConseil} className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">
                        Budget max (€)
                      </label>
                      <input
                        type="number"
                        step={500}
                        min={1500}
                        value={conseilForm.budget_max}
                        onChange={(e) => setConseilForm({ ...conseilForm, budget_max: Number(e.target.value) })}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">
                        Usage principal
                      </label>
                      <select
                        value={conseilForm.usage}
                        onChange={(e) => setConseilForm({ ...conseilForm, usage: e.target.value })}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none"
                      >
                        <option value="polyvalent">Polyvalent (un peu de tout)</option>
                        <option value="ville">Surtout en ville</option>
                        <option value="route">Surtout route / autoroute</option>
                        <option value="famille">Famille / grand coffre</option>
                        <option value="outsider">Outsider (voitures plus rares / originales)</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Énergie</label>
                      <select
                        value={conseilForm.energie}
                        onChange={(e) => setConseilForm({ ...conseilForm, energie: e.target.value })}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none"
                      >
                        <option value="INDIFFERENT">Peu importe</option>
                        <option value="ESSENCE">Essence</option>
                        <option value="DIESEL">Diesel</option>
                        <option value="HYBRIDE">Hybride</option>
                        <option value="ELECTRIQUE">Électrique</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Boîte</label>
                      <select
                        value={conseilForm.boite}
                        onChange={(e) => setConseilForm({ ...conseilForm, boite: e.target.value })}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none"
                      >
                        <option value="INDIFFERENT">Peu importe</option>
                        <option value="MANUELLE">Manuelle</option>
                        <option value="AUTOMATIQUE">Automatique</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">
                        Kilométrage max
                      </label>
                      <input
                        type="number"
                        step={10000}
                        value={conseilForm.km_max}
                        onChange={(e) => setConseilForm({ ...conseilForm, km_max: Number(e.target.value) })}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">
                        Année minimum
                      </label>
                      <input
                        type="number"
                        min={2000}
                        max={2026}
                        value={conseilForm.annee_min}
                        onChange={(e) => setConseilForm({ ...conseilForm, annee_min: Number(e.target.value) })}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div className="md:col-span-2 pt-2">
                      <button
                        type="submit"
                        disabled={loadingConseil}
                        className="w-full rounded-2xl bg-emerald-600 px-6 py-3.5 text-base font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-50"
                      >
                        {loadingConseil ? "Analyse du marché en cours..." : "Trouver les meilleurs modèles pour moi"}
                      </button>
                    </div>
                  </form>

                  {erreur && (
                    <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                      {erreur}
                    </div>
                  )}

                  {conseils && (
                    <div className="space-y-3">
                      {conseils.length === 0 ? (
                        <p className="text-sm text-stone-600 text-center">
                          Aucun modèle ne correspond à ces critères. Essayez d&apos;élargir le budget ou le kilométrage.
                        </p>
                      ) : (
                        conseils.map((rec, idx) => (
                          <div
                            key={`${rec.marque}-${rec.modele}`}
                            className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4 flex flex-wrap items-center justify-between gap-3"
                          >
                            <div>
                              <p className="text-base font-bold text-stone-900">
                                {idx + 1}. {rec.marque} {rec.modele}
                              </p>
                              <p className="text-xs text-stone-600 mt-0.5">{rec.pourquoi}</p>
                              <p className="text-xs text-stone-500 mt-1">
                                ~{rec.annee_moyenne} · {rec.km_median.toLocaleString("fr-FR")} km médian ·{" "}
                                {rec.nb_annonces} annonces
                              </p>
                            </div>
                            <div className="text-right space-y-1.5">
                              <p className="text-lg font-extrabold text-emerald-800">
                                {rec.prix_median.toLocaleString("fr-FR")} €
                              </p>
                              <p className="text-xs text-stone-500">
                                dès {rec.prix_min.toLocaleString("fr-FR")} €
                              </p>
                              <button
                                type="button"
                                onClick={() => estimerDepuisConseil(rec)}
                                className="rounded-lg bg-white px-3 py-1 text-xs font-semibold text-emerald-800 shadow-sm ring-1 ring-emerald-200 transition hover:bg-emerald-100"
                              >
                                Estimer ce modèle →
                              </button>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              ) : (
                <>
                  <form onSubmit={lancerCalcul} className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Marque</label>
                      <select
                        value={form.marque}
                        onChange={(e) => updateField("marque", e.target.value)}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                        required
                      >
                        {marques.map((m) => (
                          <option key={m} value={m}>
                            {m}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Modèle</label>
                      {options.modeles && options.modeles.length > 0 ? (
                        <select
                          value={form.modele}
                          onChange={(e) => updateField("modele", e.target.value)}
                          className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                          required
                        >
                          {options.modeles.map((m) => (
                            <option key={m} value={m}>
                              {m}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <input
                          type="text"
                          value={form.modele}
                          onChange={(e) => updateField("modele", e.target.value)}
                          className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                          required
                        />
                      )}
                    </div>

                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Année</label>
                      <input
                        type="number"
                        min={1995}
                        max={2026}
                        value={form.annee}
                        onChange={(e) => updateField("annee", Number(e.target.value))}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                        required
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Kilométrage</label>
                      <input
                        type="number"
                        min={0}
                        step={1000}
                        value={form.kilometrage}
                        onChange={(e) => updateField("kilometrage", Number(e.target.value))}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                        required
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Énergie</label>
                      <select
                        value={form.energie}
                        onChange={(e) => updateField("energie", e.target.value)}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                      >
                        {(options.energies?.length
                          ? options.energies
                          : ["ESSENCE", "DIESEL", "HYBRIDE", "ELECTRIQUE"]
                        ).map((en) => (
                          <option key={en} value={en}>
                            {en}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Boîte</label>
                      <select
                        value={form.boite}
                        onChange={(e) => updateField("boite", e.target.value)}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                      >
                        {(options.boites?.length ? options.boites : ["MANUELLE", "AUTOMATIQUE"]).map((b) => (
                          <option key={b} value={b}>
                            {b}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">
                        Puissance (ch)
                      </label>
                      <input
                        type="number"
                        min={40}
                        max={900}
                        value={form.puissance_ch}
                        onChange={(e) => updateField("puissance_ch", Number(e.target.value))}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">
                        Cylindrée (L)
                      </label>
                      <input
                        type="number"
                        step={0.1}
                        min={0}
                        max={8}
                        value={form.cylindree_l}
                        onChange={(e) => updateField("cylindree_l", Number(e.target.value))}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">Code postal</label>
                      <input
                        type="text"
                        value={form.code_postal}
                        onChange={(e) => updateField("code_postal", e.target.value)}
                        className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                        placeholder="35250"
                      />
                    </div>

                    {mode === "vendeur" && (
                      <div>
                        <label className="block text-xs font-semibold uppercase text-stone-500 mb-1">
                          Options clés (séparées par des virgules)
                        </label>
                        <input
                          type="text"
                          value={form.options_cles}
                          onChange={(e) => updateField("options_cles", e.target.value)}
                          className="w-full rounded-xl border border-stone-300 bg-stone-50 px-3 py-2.5 text-sm focus:border-amber-500 focus:outline-none"
                          placeholder="CarPlay, caméra de recul, attelage..."
                        />
                      </div>
                    )}

                    <div className="md:col-span-2 pt-2">
                      <button
                        type="submit"
                        disabled={loading}
                        className="w-full rounded-2xl bg-stone-900 px-6 py-3.5 text-base font-semibold text-white transition hover:bg-stone-800 disabled:opacity-50"
                      >
                        {loading
                          ? "Calcul en cours..."
                          : mode === "pro"
                          ? "Calculer la reprise"
                          : "Voir le juste prix"}
                      </button>
                    </div>
                  </form>

                  {erreur && (
                    <div className="mt-5 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                      {erreur}
                    </div>
                  )}

                  {resultat && (
                    <motion.div
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      className="mt-8 rounded-3xl border border-amber-200 bg-[#FFFDF8] p-6 text-center"
                    >
                      <p className="text-xs font-semibold uppercase tracking-wider text-amber-800">
                        {mode === "pro" ? "Reprise conseillée" : "Juste prix estimé"}
                      </p>
                      <div className="mt-2 text-4xl md:text-5xl font-extrabold text-stone-900">
                        <PriceRoller value={prixQ50} />
                      </div>

                      {mode !== "pro" && (prixQ15 > 0 || prixQ85 > 0) && (
                        <p className="mt-2 text-sm text-stone-600">
                          Fourchette marché : <strong>{prixQ15.toLocaleString("fr-FR")} €</strong> –{" "}
                          <strong>{prixQ85.toLocaleString("fr-FR")} €</strong>
                        </p>
                      )}

                      {mode === "pro" && (
                        <p className="mt-2 text-sm text-stone-600">
                          Revente cible :{" "}
                          <strong>{Number(resultat.prix_revente_cible ?? 0).toLocaleString("fr-FR")} €</strong> · Frais :{" "}
                          <strong>{Number(resultat.frais_remise_en_etat ?? 0).toLocaleString("fr-FR")} €</strong> · Marge
                          : <strong>{Number(resultat.marge_estimee ?? 0).toLocaleString("fr-FR")} €</strong>
                        </p>
                      )}

                      {nbAnnonces > 0 && (
                        <p className="mt-1 text-xs text-stone-500">
                          Basé sur {nbAnnonces} véhicules similaires analysés
                        </p>
                      )}

                      {/* --- Vendeur : Générateur d'annonce --- */}
                      {mode === "vendeur" && (
                        <div className="mt-6 space-y-4">
                          <button
                            type="button"
                            onClick={genererAnnonce}
                            disabled={loadingAnnonce}
                            className="w-full rounded-xl bg-amber-600 px-5 py-3 font-medium text-white transition hover:bg-amber-700 disabled:opacity-50"
                          >
                            {loadingAnnonce ? "Rédaction en cours..." : "Générer mon annonce prête à publier"}
                          </button>

                          {annonce && (
                            <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-5 text-left space-y-3">
                              <div className="flex items-center justify-between gap-2">
                                <span className="text-xs font-semibold uppercase tracking-wide text-amber-800">
                                  Annonce prête pour Leboncoin / La Centrale
                                </span>
                                <button
                                  type="button"
                                  onClick={copierAnnonce}
                                  className="rounded-lg bg-white px-3 py-1.5 text-xs font-medium text-amber-900 shadow-sm ring-1 ring-amber-200 transition hover:bg-amber-100"
                                >
                                  {copieOk ? "Copié ✓" : "Copier tout"}
                                </button>
                              </div>
                              <p className="font-semibold text-stone-900">{annonce.titre}</p>
                              <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-stone-700">
                                {annonce.corps}
                              </pre>
                              <p className="text-xs text-stone-500">
                                Fourchette de négociation conseillée : {annonce.fourchette_nego}
                              </p>
                            </div>
                          )}
                        </div>
                      )}

                      {/* --- Acheteur : Radar à Pépites --- */}
                      {mode === "acheteur" && (
                        <div className="mt-6 space-y-4">
                          <button
                            type="button"
                            onClick={chargerPepites}
                            disabled={loadingPepites}
                            className="w-full rounded-xl bg-emerald-600 px-5 py-3 font-medium text-white transition hover:bg-emerald-700 disabled:opacity-50"
                          >
                            {loadingPepites ? "Recherche des bonnes affaires..." : "Lancer le Radar à Pépites"}
                          </button>

                          {pepites && (
                            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/60 p-5 text-left space-y-3">
                              <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
                                {pepites.pepites.length} pépite(s) trouvée(s) sur {pepites.total_analyse} annonces
                                analysées (seuil Q15 : {pepites.q15_reference?.toLocaleString("fr-FR")} €)
                              </p>
                              {pepites.pepites.length === 0 ? (
                                <p className="text-sm text-stone-600">
                                  Aucune annonce sous la cote Q15 pour ce véhicule actuellement.
                                </p>
                              ) : (
                                <div className="space-y-2">
                                  {pepites.pepites.map((p, idx) => (
                                    <div
                                      key={idx}
                                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white p-3 shadow-sm ring-1 ring-emerald-100"
                                    >
                                      <div>
                                        <p className="text-sm font-semibold text-stone-900">
                                          {p.marque} {p.modele} ({p.annee}) ·{" "}
                                          {Number(p.kilometrage).toLocaleString("fr-FR")} km
                                        </p>
                                        <p className="text-xs text-stone-500">
                                          Dept {p.dept} · {p.energie} · {p.source}
                                        </p>
                                      </div>
                                      <div className="text-right">
                                        <p className="text-sm font-bold text-stone-900">
                                          {Number(p.prix).toLocaleString("fr-FR")} €
                                        </p>
                                        <p className="text-xs font-medium text-emerald-700">
                                          -{Number(p.ecart_euros ?? 0).toLocaleString("fr-FR")} € ({p.ecart_pct ?? 0}%)
                                        </p>
                                        {p.url && (
                                          <a
                                            href={p.url}
                                            target="_blank"
                                            rel="noreferrer"
                                            className="text-xs font-semibold text-amber-700 hover:underline"
                                          >
                                            Voir l&apos;annonce →
                                          </a>
                                        )}
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      )}

                      {/* --- Pro : Écarts par département cliquables --- */}
                      {mode === "pro" && (
                        <div className="mt-6 space-y-4">
                          <button
                            type="button"
                            onClick={chargerDepartements}
                            disabled={loadingDepts}
                            className="w-full rounded-xl bg-stone-800 px-5 py-3 font-medium text-white transition hover:bg-stone-700 disabled:opacity-50"
                          >
                            {loadingDepts ? "Analyse des départements..." : "Voir les écarts de prix par département"}
                          </button>

                          {depts && (
                            <div className="space-y-4">
                              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-left">
                                <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4">
                                  <p className="text-xs font-semibold uppercase tracking-wide text-emerald-800 mb-2">
                                    Top 5 moins chers (où acheter)
                                  </p>
                                  {depts.moins_chers.length === 0 ? (
                                    <p className="text-sm text-stone-500">Pas assez de données.</p>
                                  ) : (
                                    <ul className="space-y-1.5 text-sm">
                                      {depts.moins_chers.map((d) => (
                                        <li key={d.dept}>
                                          <button
                                            type="button"
                                            onClick={() => chargerAnnoncesDept(d.dept)}
                                            className={`w-full flex justify-between rounded-lg px-2 py-1.5 transition hover:bg-emerald-100/80 ${
                                              deptSelectionne === d.dept ? "bg-emerald-100 ring-1 ring-emerald-300" : ""
                                            }`}
                                          >
                                            <span>
                                              Dept <strong>{d.dept}</strong> ({d.nb_annonces} ann.)
                                            </span>
                                            <strong className="text-emerald-800">
                                              {Number(d.prix_median).toLocaleString("fr-FR")} €
                                            </strong>
                                          </button>
                                        </li>
                                      ))}
                                    </ul>
                                  )}
                                </div>

                                <div className="rounded-2xl border border-amber-200 bg-amber-50/50 p-4">
                                  <p className="text-xs font-semibold uppercase tracking-wide text-amber-800 mb-2">
                                    Top 5 plus chers (où revendre)
                                  </p>
                                  {depts.plus_chers.length === 0 ? (
                                    <p className="text-sm text-stone-500">Pas assez de données.</p>
                                  ) : (
                                    <ul className="space-y-1.5 text-sm">
                                      {depts.plus_chers.map((d) => (
                                        <li key={d.dept}>
                                          <button
                                            type="button"
                                            onClick={() => chargerAnnoncesDept(d.dept)}
                                            className={`w-full flex justify-between rounded-lg px-2 py-1.5 transition hover:bg-amber-100/80 ${
                                              deptSelectionne === d.dept ? "bg-amber-100 ring-1 ring-amber-300" : ""
                                            }`}
                                          >
                                            <span>
                                              Dept <strong>{d.dept}</strong> ({d.nb_annonces} ann.)
                                            </span>
                                            <strong className="text-amber-900">
                                              {Number(d.prix_median).toLocaleString("fr-FR")} €
                                            </strong>
                                          </button>
                                        </li>
                                      ))}
                                    </ul>
                                  )}
                                </div>
                              </div>

                              {deptSelectionne && (
                                <div className="rounded-2xl border border-stone-200 bg-white p-4 text-left space-y-3">
                                  <div className="flex items-center justify-between">
                                    <p className="text-xs font-semibold uppercase tracking-wide text-stone-700">
                                      Annonces du département {deptSelectionne} ({annoncesDept.length})
                                    </p>
                                    <button
                                      type="button"
                                      onClick={() => setDeptSelectionne(null)}
                                      className="text-xs font-medium text-stone-500 hover:text-stone-800"
                                    >
                                      Fermer
                                    </button>
                                  </div>

                                  {loadingAnnoncesDept ? (
                                    <p className="text-sm text-stone-500">Chargement des annonces...</p>
                                  ) : annoncesDept.length === 0 ? (
                                    <p className="text-sm text-stone-500">Aucune annonce trouvée.</p>
                                  ) : (
                                    <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                                      {annoncesDept.map((a, idx) => (
                                        <div
                                          key={idx}
                                          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-stone-100 bg-stone-50 p-3"
                                        >
                                          <div>
                                            <p className="text-sm font-semibold text-stone-900">
                                              {a.marque} {a.modele} ({a.annee}) ·{" "}
                                              {Number(a.kilometrage).toLocaleString("fr-FR")} km
                                            </p>
                                            <p className="text-xs text-stone-500">
                                              {a.energie} · {a.boite_vitesse} · {a.source}
                                            </p>
                                          </div>
                                          <div className="text-right">
                                            <p className="text-sm font-bold text-stone-900">
                                              {Number(a.prix).toLocaleString("fr-FR")} €
                                            </p>
                                            {a.url ? (
                                              <a
                                                href={a.url}
                                                target="_blank"
                                                rel="noreferrer"
                                                className="text-xs font-semibold text-amber-700 hover:underline"
                                              >
                                                Voir l&apos;annonce →
                                              </a>
                                            ) : (
                                              <span className="text-xs text-stone-400">Lien indisponible</span>
                                            )}
                                          </div>
                                        </div>
                                      ))}
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      )}
                    </motion.div>
                  )}
                </>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </main>
  );
}