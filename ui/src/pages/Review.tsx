import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { get } from "../lib/api";
import { useApp, wsPath } from "../lib/app";
import { Empty, ErrorBox, Icon, Loading, MONO, MONO_TRANSFORM, PageHead, WORDMARK, useLoad, useToast } from "../components/ui";
import { lang, tr } from "../lib/i18n";
import { CARD_FONTS, CARD_H, CARD_W, drawCard, type CardSpec } from "../lib/reviewDraw";
import { cardSpecs, leftOutReason, type Privacy, type Review } from "../lib/reviewSpec";
import { TryDemoCompany } from "./DemoCompany";

// The year in review: the year's figures as cards a person can save and post. The figures come from
// GET /review (engine: analysis/review.py); what a card says is decided in lib/reviewSpec.ts and how it looks in
// lib/reviewDraw.ts. This page only shows them, and hands over the picture.

const BRAND = { mono: MONO, monoTransform: MONO_TRANSFORM, wordmark: WORDMARK };

/** Counts up once the card fonts have arrived, so the cards are drawn again with them. */
function useCardFonts(): number {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    const fonts = (document as any).fonts;
    if (!fonts?.load) return;
    Promise.all(CARD_FONTS.map((f) => fonts.load(f, "0 a أ"))).catch(() => undefined).then(() => { if (live) setTick((t) => t + 1); });
    return () => { live = false; };
  }, []);
  return tick;
}

function pngOf(canvas: HTMLCanvasElement): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
}

function fileName(company: string | null | undefined, year: number, order: number, id: string): string {
  const who = (company || "").normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-+|-+$/g, "").slice(0, 40);
  return `${who ? `${who}-` : ""}${year}-${String(order).padStart(2, "0")}-${id.replace(/_/g, "-")}.png`;
}

function download(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function ReviewPage(): ReactNode {
  const { ws } = useApp();
  const toast = useToast();
  const [year, setYear] = useState<number | null>(null);
  const [privacy, setPrivacy] = useState<Privacy>({ hideAmounts: true, hideNames: true });
  const { data, error, loading, reload } = useLoad<Review>(() => get(wsPath(ws, `/review${year ? `?year=${year}` : ""}`)), [ws.id, year]);
  const fonts = useCardFonts();
  const language = lang();
  const specs = useMemo(() => (data ? cardSpecs(data, privacy) : []), [data, privacy, language]);
  const canvases = useRef(new Map<string, HTMLCanvasElement>());
  const [saving, setSaving] = useState(false);

  if (loading && !data) return <Loading />;
  if (error || !data) {
    return <div className="page"><PageHead title={tr("Year in review")} />
      {error && (error.includes("no_ledger") || /ledger/i.test(error))
        ? <Empty title={tr("No general ledger yet")} action={<><TryDemoCompany onLoaded={() => reload()} /> <a className="btn" href="#/data">{tr("Import a general ledger")}</a></>}>
            {tr("Connect QuickBooks, Zoho Books, Xero or Odoo, or import a general-ledger file under Data. The year in review is built from it.")}</Empty>
        : <ErrorBox error={error} />}
    </div>;
  }

  const nameOf = (spec: CardSpec) => fileName(privacy.hideNames ? null : data.company, data.year, specs.indexOf(spec) + 1, spec.id);
  const saveAll = async () => {
    setSaving(true);
    try {
      for (const spec of specs) {
        const canvas = canvases.current.get(spec.id);
        const blob = canvas && await pngOf(canvas);
        if (blob) download(blob, nameOf(spec));
        await new Promise((r) => setTimeout(r, 250));   // browsers drop downloads fired in the same instant
      }
      toast(tr("{n} images saved", { n: specs.length }));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="page">
      <PageHead title={tr("Year in review")}
        sub={tr("Your year as cards you can share. Every figure comes from the general ledger, with the number of lines behind it.")}
        actions={<>
          {data.years.length > 1 && (
            <select className="select" style={{ width: "auto" }} aria-label={tr("Year")} value={data.year}
              onChange={(e) => setYear(Number(e.target.value))}>
              {data.years.map((y) => <option key={y} value={y}>{y}</option>)}
            </select>)}
          <button className="btn primary" disabled={saving || specs.length === 0} onClick={saveAll}>
            <Icon name="download" />{tr("Save all")}</button>
        </>} />
      <div className="panel panel-pad review-privacy">
        <label className="check"><input type="checkbox" checked={privacy.hideAmounts}
          onChange={(e) => setPrivacy({ ...privacy, hideAmounts: e.target.checked })} /><span>{tr("Hide amounts")}</span></label>
        <label className="check"><input type="checkbox" checked={privacy.hideNames}
          onChange={(e) => setPrivacy({ ...privacy, hideNames: e.target.checked })} /><span>{tr("Hide names")}</span></label>
        <span className="muted grow">{tr("Amounts and names are hidden until you choose to show them, so a card is safe to share as it is.")}</span>
      </div>
      {data.provenance && data.provenance.kind !== "actual" && (
        <div className="notice warn" style={{ marginTop: 12 }}>
          {tr("Some account roles are not confirmed yet, or the ledger does not balance. Check the cards against your statements before you share them.")}
          {" "}<a href="#/ledger/validation">{tr("Review the ledger")}</a>
        </div>)}
      <div className="review-grid">
        {specs.map((spec) => (
          <ReviewCard key={spec.id} spec={spec} fonts={fonts} name={nameOf(spec)}
            register={(el) => { if (el) canvases.current.set(spec.id, el); else canvases.current.delete(spec.id); }} />
        ))}
      </div>
      {data.left_out.length > 0 && (
        <div className="panel panel-pad" style={{ marginTop: 16 }}>
          <strong>{tr("Not shown")}</strong>
          <ul className="review-left-out">
            {[...new Set(data.left_out.map((x) => leftOutReason(x.id, x.reason)).filter(Boolean))].map((text) => <li key={text}>{text}</li>)}
          </ul>
        </div>)}
    </div>
  );
}

function ReviewCard({ spec, fonts, name, register }: { spec: CardSpec; fonts: number; name: string;
  register: (el: HTMLCanvasElement | null) => void }): ReactNode {
  const ref = useRef<HTMLCanvasElement | null>(null);
  const toast = useToast();
  useEffect(() => { if (ref.current) drawCard(ref.current, spec, BRAND); }, [spec, fonts]);
  const canShare = typeof navigator !== "undefined" && typeof navigator.share === "function" && typeof navigator.canShare === "function";
  const save = async () => {
    const blob = ref.current && await pngOf(ref.current);
    if (blob) download(blob, name);
  };
  const share = async () => {
    const blob = ref.current && await pngOf(ref.current);
    if (!blob) return;
    const file = new File([blob], name, { type: "image/png" });
    if (!navigator.canShare({ files: [file] })) { download(blob, name); return; }
    try {
      await navigator.share({ files: [file], title: spec.title });
    } catch (e) {
      if ((e as Error)?.name === "AbortError") return;       // the person closed the share sheet
      toast(tr("This browser could not share the image. It was saved instead."), "error");
      download(blob, name);
    }
  };
  return (
    <figure className="review-card">
      <canvas ref={(el) => { ref.current = el; register(el); }} width={CARD_W} height={CARD_H} role="img" aria-label={spec.alt} />
      <figcaption className="row">
        <span className="grow">{spec.title}</span>
        {canShare && <button className="btn small" onClick={share}>{tr("Share image")}</button>}
        <button className="btn small" onClick={save}><Icon name="download" size={14} />{tr("Save image")}</button>
      </figcaption>
    </figure>
  );
}
