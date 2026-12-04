"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Icon, type IconName } from "@/components/Icons";
import { PrivacyWarning } from "@/components/Privacy";
import { Shell } from "@/components/Shell";
import { SpaceCard } from "@/components/SpaceCard";
import { api, type Collection, type Doc, message } from "@/lib/api";
import { useDocuments } from "@/lib/documents";
import { acceptWarning, useSpaces } from "@/lib/spaces";

const MAX_MB = 10;
const STATUS: Record<Doc["status"], { label: string; style: string; icon: IconName | null }> = {
  processing: { label: "En cours", style: "bg-amber-50 text-amber-900 ring-amber-200", icon: null },
  ready: { label: "Prêt", style: "bg-emerald-50 text-emerald-900 ring-emerald-200", icon: "check" },
  error: { label: "Erreur", style: "bg-red-50 text-red-900 ring-red-200", icon: "alert" },
};
const TYPES: Record<string, string> = {
  pdf: "bg-red-50 text-red-800",
  docx: "bg-blue-50 text-blue-800",
  md: "bg-violet-50 text-violet-800",
  txt: "bg-slate-100 text-slate-700",
};

function FileBadge({ name }: { name: string }) {
  const extension = name.split(".").pop()?.toLowerCase() ?? "";
  return (
    <span
      aria-hidden="true"
      className={`grid size-12 shrink-0 place-items-center rounded-xl text-[0.7rem] font-bold uppercase ${TYPES[extension] ?? TYPES.txt}`}
    >
      {extension}
    </span>
  );
}

function Documents({ collection }: { collection: Collection }) {
  const slug = collection.slug;
  const editable = !collection.is_demo;
  const space = useSpaces().find((s) => s.id === slug);
  const accepted = space?.accepted ?? false;
  const { docs, loadError, refresh, base } = useDocuments(slug, true);
  const [problems, setProblems] = useState<string[]>([]);
  const [sending, setSending] = useState("");
  const [dragging, setDragging] = useState(false);
  const [confirming, setConfirming] = useState<number | null>(null);

  // Un fichier lâché à côté de la zone ne doit pas remplacer la page.
  useEffect(() => {
    const block = (e: DragEvent) => e.preventDefault();
    window.addEventListener("dragover", block);
    window.addEventListener("drop", block);
    return () => {
      window.removeEventListener("dragover", block);
      window.removeEventListener("drop", block);
    };
  }, []);

  async function upload(files: File[]) {
    if (sending || !files.length) return;
    if (!accepted) {
      setProblems(["Cochez d’abord la case de l’avertissement pour envoyer un document."]);
      return;
    }
    setProblems([]);
    for (const file of files) {
      setSending(file.name);
      try {
        if (file.size > MAX_MB * 1024 * 1024) {
          setProblems((p) => [...p, `${file.name} : fichier trop volumineux (max ${MAX_MB} Mo).`]);
          continue;
        }
        const form = new FormData();
        form.append("file", file);
        await api(base, { method: "POST", body: form });
        await refresh();
      } catch (e) {
        setProblems((p) => [...p, `${file.name} : ${message(e)}`]);
      }
    }
    setSending("");
  }

  async function remove(doc: Doc) {
    setProblems([]);
    try {
      await api(`/documents/${doc.id}`, { method: "DELETE" });
    } catch (e) {
      setProblems([`${doc.filename} : ${message(e)}`]);
    }
    setConfirming(null);
    await refresh();
  }

  const count = (status: Doc["status"]) => docs?.filter((d) => d.status === status).length ?? "–";
  const stats = [
    { label: "Prêts à interroger", value: count("ready") },
    { label: "En traitement", value: count("processing") },
    { label: "En erreur", value: count("error") },
  ];

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="mx-auto max-w-4xl space-y-6 px-4 py-6 md:px-8 md:py-10">
        <div>
          <h2 className="text-2xl font-bold">Base documentaire</h2>
          <p className="mt-1 text-slate-600">L’assistant ne répond qu’à partir des documents prêts.</p>
        </div>

        {!editable && (
          <p className="card flex flex-wrap items-center gap-3 p-4 text-sm">
            <Icon name="shield" className="size-5 text-brand-700" />
            <span className="min-w-0 flex-1">Collection de démonstration, en lecture seule.</span>
            <Link href="/" className="font-semibold text-brand-700 underline">
              Créer mon espace
            </Link>
          </p>
        )}
        {space && editable && <SpaceCard collection={collection} space={space} />}
        {space && editable && (
          <PrivacyWarning accepted={accepted} onChange={accepted ? undefined : () => acceptWarning(slug)} />
        )}

        <dl className="grid grid-cols-3 gap-3">
          {stats.map((stat) => (
            <div key={stat.label} className="card flex flex-col-reverse justify-end p-3 md:p-4">
              <dt className="text-xs font-medium text-slate-600 md:text-sm">{stat.label}</dt>
              <dd className="text-2xl font-bold text-slate-900 tabular-nums md:text-3xl">{stat.value}</dd>
            </div>
          ))}
        </dl>

        {editable && (
          <label
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              void upload([...e.dataTransfer.files]);
            }}
            className={`flex cursor-pointer flex-col items-center has-disabled:cursor-not-allowed has-disabled:opacity-60 rounded-2xl border-2 border-dashed p-8 text-center transition-colors duration-200 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-brand-600 ${dragging ? "border-brand-600 bg-brand-50" : "border-slate-300 bg-white hover:border-brand-600 hover:bg-brand-50/50"}`}
          >
            <span className="mb-3 grid size-14 place-items-center rounded-2xl bg-brand-50 text-brand-700">
              <Icon name="upload" className="size-7" />
            </span>
            <span className="block font-semibold text-slate-900">Glissez vos fichiers ici, ou cliquez pour les choisir</span>
            <span className="mt-1 block text-sm text-slate-600">
              PDF, DOCX, MD ou TXT — {MAX_MB} Mo maximum par fichier
            </span>
            <input
              type="file"
              multiple
              accept=".pdf,.docx,.md,.txt"
              disabled={!!sending || !accepted}
              className="sr-only"
              onChange={(e) => {
                void upload([...(e.target.files ?? [])]);
                e.target.value = "";
              }}
            />
          </label>
        )}

        <p role="status" className="animate-pulse text-sm font-medium break-all text-brand-700 empty:hidden">
          {sending && `Envoi de ${sending}…`}
        </p>

        {problems.length > 0 && (
          <ul role="alert" className="alert space-y-1 break-words">
            {problems.map((p) => (
              <li key={p} className="flex gap-2">
                <Icon name="alert" className="mt-0.5 size-4" />
                <span className="min-w-0">{p}</span>
              </li>
            ))}
          </ul>
        )}

        <section aria-labelledby="list-title" className="space-y-3">
          <h3 id="list-title" className="text-lg font-bold">
            Documents {docs && `(${docs.length}${collection.max_documents ? ` sur ${collection.max_documents}` : ""})`}
          </h3>
          {loadError && (
            <div role="alert" className="alert">
              {loadError}{" "}
              <button type="button" className="cursor-pointer font-semibold underline" onClick={() => void refresh()}>
                Réessayer
              </button>
            </div>
          )}
          {!docs ? (
            !loadError && (
              <div role="status" className="space-y-2">
                <span className="sr-only">Chargement des documents…</span>
                {[0, 1, 2].map((i) => (
                  <div key={i} className="card h-20 animate-pulse bg-slate-100" />
                ))}
              </div>
            )
          ) : docs.length === 0 ? (
            <p className="card p-10 text-center text-sm text-slate-600">
              {editable ? "Envoyez votre premier document pour commencer." : "Aucun document."}
            </p>
          ) : (
            <ul className="card divide-y divide-slate-100 overflow-hidden">
              {docs.map((doc) => (
                <li key={doc.id} className="space-y-3 p-4 transition-colors hover:bg-slate-50">
                  <div className="flex items-center gap-3">
                    <FileBadge name={doc.filename} />
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold break-all text-slate-900">{doc.filename}</p>
                      <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-600">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${STATUS[doc.status].style}`}
                        >
                          {STATUS[doc.status].icon ? (
                            <Icon name={STATUS[doc.status].icon!} className="size-3.5" />
                          ) : (
                            <span aria-hidden="true" className="size-3 animate-spin rounded-full border-2 border-amber-700 border-t-transparent" />
                          )}
                          <span>{STATUS[doc.status].label}</span>
                        </span>
                        {doc.pages ? `${doc.pages} page${doc.pages > 1 ? "s" : ""}` : null}
                      </p>
                    </div>
                    {editable && confirming !== doc.id && (
                      <button
                        type="button"
                        className="btn size-11 px-0 text-slate-600 hover:bg-red-50 hover:text-red-700"
                        aria-label={`Supprimer ${doc.filename}`}
                        title="Supprimer"
                        onClick={() => setConfirming(doc.id)}
                      >
                        <Icon name="trash" />
                      </button>
                    )}
                  </div>
                  {doc.error && <p className="text-sm text-red-800">{doc.error}</p>}
                  {confirming === doc.id && (
                    <div
                      role="group"
                      aria-label={`Confirmation de suppression de ${doc.filename}`}
                      className="flex animate-rise flex-wrap items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3"
                    >
                      <p className="mr-auto text-sm font-medium text-red-900">Supprimer définitivement ce document ?</p>
                      <button type="button" className="btn-secondary" autoFocus onClick={() => setConfirming(null)}>
                        Annuler
                      </button>
                      <button type="button" className="btn-danger" onClick={() => void remove(doc)}>
                        Oui, supprimer
                      </button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

export default function DocumentsPage() {
  const { slug } = useParams<{ slug: string }>();
  return (
    <Shell slug={slug}>{(collection) => <Documents key={slug} collection={collection} />}</Shell>
  );
}
