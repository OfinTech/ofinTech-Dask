import { useState, type ReactNode } from "react";
import { del, get, patch, post } from "../lib/api";
import { can, useApp, wsPath } from "../lib/app";
import { Confirm, Empty, ErrorBox, Field, Icon, Loading, PageHead, useAction, useLoad } from "../components/ui";
import { tr } from "../lib/i18n";

type Contact = { id: string; party: string; email: string | null; whatsapp: string | null; consent: boolean; note: string | null };
const BLANK = { party: "", email: "", whatsapp: "", consent: false, note: "" };

export function CustomersPage(): ReactNode {
  const { ws } = useApp();
  const data = useLoad(() => get<{ contacts: Contact[] }>(wsPath(ws, "/contacts")), [ws.id]);
  const [adding, setAdding] = useState(false);
  const mayEdit = can(ws, "editor");
  const contacts = data.data?.contacts || [];
  return (
    <div className="page" style={{ maxWidth: 980 }}>
      <PageHead title={tr("Customers")}
        sub={tr("Where each customer can be reached about an overdue invoice — e-mail or WhatsApp. The assistant uses these to address a reminder; the amounts always come from the ledger, and nothing is sent without your approval.")}
        actions={mayEdit ? <button className="btn primary" onClick={() => setAdding(true)}><Icon name="plus" />{tr("Add customer")}</button> : undefined} />
      {adding && <ContactForm onClose={() => setAdding(false)} onSaved={() => { setAdding(false); data.reload(); }} />}
      <ErrorBox error={data.error} />
      {data.loading && !data.data ? <Loading /> : contacts.length === 0 ? (
        <div className="panel"><Empty title={tr("No customer contacts yet")}>
          {tr("Add a customer's e-mail or WhatsApp number, keyed to the name as it appears in the ledger, and the assistant can draft a reminder to the right customer.")}</Empty></div>
      ) : (
        <div className="panel"><div className="wrap"><table className="table">
          <thead><tr><th>{tr("Customer")}</th><th>{tr("E-mail")}</th><th>{tr("WhatsApp")}</th><th>{tr("Consent")}</th>{mayEdit && <th />}</tr></thead>
          <tbody>{contacts.map((c) => <Row key={c.id} c={c} mayEdit={mayEdit} onChange={data.reload} />)}</tbody>
        </table></div></div>
      )}
    </div>
  );
}

function Row({ c, mayEdit, onChange }: { c: Contact; mayEdit: boolean; onChange: () => void }): ReactNode {
  const { ws } = useApp();
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const { run } = useAction();
  if (editing) return <tr><td colSpan={mayEdit ? 5 : 4} style={{ padding: 0 }}>
    <ContactForm contact={c} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); onChange(); }} /></td></tr>;
  return (
    <tr>
      <td dir="auto">{c.party}</td>
      <td dir="auto">{c.email || <span className="muted">—</span>}</td>
      <td dir="auto">{c.whatsapp || <span className="muted">—</span>}</td>
      <td>{c.consent ? <span className="tag green">{tr("Agreed")}</span> : <span className="tag">{tr("Not given")}</span>}</td>
      {mayEdit && <td className="num">
        <button className="btn small" onClick={() => setEditing(true)}><Icon name="edit" size={14} />{tr("Edit")}</button>
        <button className="btn small ghost" aria-label={tr("Delete")} onClick={() => setConfirm(true)}><Icon name="trash" size={14} /></button>
        {confirm && <Confirm text={tr("The customer {0} will be removed from the address book. Their ledger entries are not affected.", { 0: c.party })}
          yes={tr("Delete")} onClose={() => setConfirm(false)}
          onYes={() => run(() => del(wsPath(ws, `/contacts/${c.id}`)), tr("Deleted")).then(onChange)} />}
      </td>}
    </tr>
  );
}

function ContactForm({ contact, onClose, onSaved }: { contact?: Contact; onClose: () => void; onSaved: () => void }): ReactNode {
  const { ws } = useApp();
  const [f, setF] = useState(contact ? { party: contact.party, email: contact.email || "", whatsapp: contact.whatsapp || "", consent: contact.consent, note: contact.note || "" } : BLANK);
  const { busy, run } = useAction();
  const save = async () => {
    const body = { party: f.party.trim(), email: f.email.trim(), whatsapp: f.whatsapp.trim(), consent: f.consent, note: f.note.trim() };
    const ok = contact ? run(() => patch(wsPath(ws, `/contacts/${contact.id}`), body), tr("Saved"))
      : run(() => post(wsPath(ws, "/contacts"), body), tr("Customer added"));
    if (await ok) onSaved();
  };
  return (
    <div className="panel panel-pad stack" style={{ marginBottom: 16 }}>
      <Field label={tr("Customer name")} hint={tr("Exactly as it appears in the ledger, so a reminder reaches the right customer.")}>
        <input className="input" dir="auto" value={f.party} onChange={(e) => setF({ ...f, party: e.target.value })}
          placeholder={tr("e.g. Modern Construction Co.")} /></Field>
      <div className="row wrap" style={{ gap: 12 }}>
        <Field label={tr("E-mail")}><input className="input" type="email" autoComplete="off" value={f.email}
          onChange={(e) => setF({ ...f, email: e.target.value })} placeholder="name@example.com" /></Field>
        <Field label={tr("WhatsApp number")} hint={tr("International form, e.g. +9665XXXXXXXX.")}>
          <input className="input" inputMode="tel" value={f.whatsapp} onChange={(e) => setF({ ...f, whatsapp: e.target.value })}
            placeholder="+9665XXXXXXXX" /></Field>
      </div>
      <label className="check"><input type="checkbox" checked={f.consent} onChange={(e) => setF({ ...f, consent: e.target.checked })} />
        <span>{tr("This customer agreed to be contacted about invoices")}</span></label>
      <Field label={tr("Note (optional)")}><input className="input" dir="auto" value={f.note}
        onChange={(e) => setF({ ...f, note: e.target.value })} placeholder={tr("e.g. accounts payable contact")} /></Field>
      <div className="row">
        <span className="grow" />
        <button className="btn" onClick={onClose}>{tr("Cancel")}</button>
        <button className="btn primary" disabled={busy || !f.party.trim() || (!f.email.trim() && !f.whatsapp.trim())} onClick={save}>{tr("Save")}</button>
      </div>
    </div>
  );
}
