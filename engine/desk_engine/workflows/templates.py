"""Ready-made workflows for common finance routines. Each one is saved as a draft (switched off) so the person reviews
the prompts, picks files or connections, and switches it on. Only tools that exist are referenced; agent steps do the
work that depends on the workspace's own systems."""

from __future__ import annotations

from typing import Any

TEMPLATES: list[dict[str, Any]] = [
    {
        "key": "month_end_pack",
        "name": "Month-end pack",
        "description": "On the 2nd of each month: build the actual-vs-budget workbook for last month, have the reviewer "
                       "check it, ask a controller to approve, then tell the team where it is.",
        "category": "Close",
        "definition": {
            "trigger": {"type": "schedule", "cron": "0 7 2 * *"},
            "steps": [
                {"id": "pack", "type": "agent", "name": "Build the pack", "prompt":
                    "Build last month's management pack as a workbook: profit and loss actual against budget by "
                    "account, variance and variance %, with a short commentary on the five largest variances. Use the "
                    "accounting system or the imported datasets; every figure must come from a query. Today is "
                    "{{today}}."},
                {"id": "approve", "type": "approval", "name": "Controller approval", "message":
                    "Check the month-end pack and its open review findings before it is shared."},
                {"id": "tell", "type": "notify", "name": "Tell the team", "recipients": "editors",
                 "channels": ["in_app", "email"], "message":
                    "The month-end pack for {{workspace.name}} is approved.\n\n{{steps.pack.output}}"},
            ],
        },
    },
    {
        "key": "close_overnight",
        "name": "Close while you sleep",
        "description": "At 2 a.m. on the 1st of each month: prepare last month's close from the general ledger "
                       "(missing accruals and depreciation proposed, the bank matched if a statement was added, large "
                       "variances and customers not invoiced listed), then tell the finance team it is ready to "
                       "review. Nothing is posted to the accounting system.",
        "category": "Close",
        "definition": {
            "trigger": {"type": "schedule", "cron": "0 2 1 * *"},
            "steps": [
                {"id": "close", "type": "tool", "name": "Prepare the close", "tool": "prepare_month_end_close",
                 "arguments": {}, "retries": 2, "retry_delay": 300},
                {"id": "tell", "type": "notify", "name": "Tell the finance team", "recipients": "editors",
                 "channels": ["in_app", "email"], "message":
                    "Last month's close is ready to review: {{steps.close.data.link}}\n\n{{steps.close.output}}"},
            ],
        },
    },
    {
        "key": "weekly_ar",
        "name": "Weekly receivables follow-up",
        "description": "Every Monday: list overdue customer invoices by age, draft polite reminder e-mails for the "
                       "largest ones (drafts only, nothing is sent), and post the summary.",
        "category": "Receivables",
        "definition": {
            "trigger": {"type": "schedule", "cron": "30 7 * * 1"},
            "steps": [
                {"id": "aging", "type": "agent", "name": "Overdue invoices", "prompt":
                    "List customer invoices that are overdue as of {{today}}, grouped by customer with 1–30, 31–60, "
                    "61–90 and over 90 days buckets and the total per bucket. Then create Gmail drafts (do not send) "
                    "reminding the five largest overdue customers, quoting invoice numbers, amounts and due dates."},
                {"id": "any", "type": "condition", "name": "Anything overdue?", "left": "{{steps.aging.output}}",
                 "op": "not_empty", "right": ""},
                {"id": "post", "type": "notify", "name": "Post the summary", "recipients": "editors",
                 "channels": ["in_app"], "message": "Receivables this week:\n{{steps.aging.output}}"},
            ],
        },
    },
    {
        "key": "weekly_dunning",
        "name": "Weekly reminders to overdue customers",
        "description": "Every Monday: write a polite reminder in each overdue customer's language, quoting the "
                       "invoice numbers, amounts and due dates from the ledger, for customers who have a saved "
                       "e-mail and agreed to be contacted. A reviewer sees every message and its recipient and "
                       "approves; only then are they sent by e-mail, and the team is told what went out. Fill in "
                       "the customers' e-mails under Customers first, and connect Gmail.",
        "category": "Receivables",
        "definition": {
            "trigger": {"type": "schedule", "cron": "0 8 * * 1"},
            "steps": [
                {"id": "compose", "type": "agent", "name": "Write the reminders", "prompt":
                    "List customer invoices overdue as of {{today}}, by customer, with each invoice's number, amount "
                    "and due date — every figure from the receivables report, never your own. Then look the "
                    "customers up in the address book (the customer_contacts tool). For each overdue customer that "
                    "has a saved e-mail and is marked as agreed to be contacted, write the full reminder e-mail — "
                    "the recipient address, a subject, and a short, polite body in that customer's language quoting "
                    "their overdue invoices, amounts and due dates and the total owed. Do not send anything yet; set "
                    "it all out clearly for a reviewer. List separately any overdue customer with no saved contact "
                    "or not marked as agreed, and write no message for them."},
                {"id": "any", "type": "condition", "name": "Anything to send?",
                 "left": "{{steps.compose.output}}", "op": "not_empty", "right": ""},
                {"id": "approve", "type": "approval", "name": "Approve the reminders",
                 "message": "Below are the reminder e-mails and their recipients. The amounts come from the ledger. "
                            "Approve to send them; reject to send nothing."},
                {"id": "send", "type": "agent", "name": "Send the approved reminders", "prompt":
                    "The reminder e-mails below were approved. Send each one with gmail_send, exactly as written, to "
                    "the recipient shown — one e-mail per customer, nothing to anyone not listed, and change no "
                    "amount. Report who each was sent to.\n\n{{steps.compose.output}}"},
                {"id": "tell", "type": "notify", "name": "Tell the team", "recipients": "editors",
                 "channels": ["in_app"], "message":
                    "This week's overdue-customer reminders were sent:\n\n{{steps.send.output}}"},
            ],
        },
    },
    {
        "key": "ap_due",
        "name": "Supplier bills due this week",
        "description": "Every Thursday: list supplier bills due in the next seven days with the cash needed, and ask "
                       "for approval of the payment run list.",
        "category": "Payables",
        "definition": {
            "trigger": {"type": "schedule", "cron": "0 8 * * 4"},
            "steps": [
                {"id": "due", "type": "agent", "name": "Bills due", "prompt":
                    "List supplier bills due between {{today}} and seven days later: supplier, bill number, due date, "
                    "amount, and the total cash needed. Flag any bill already overdue and any supplier with more than "
                    "one bill due."},
                {"id": "approve", "type": "approval", "name": "Approve payment list", "message":
                    "Approve the list of bills to pay this week."},
                {"id": "tell", "type": "notify", "name": "Confirm", "recipients": "me", "channels": ["in_app"],
                 "message": "Payment list approved:\n{{steps.due.output}}"},
            ],
        },
    },
    {
        "key": "bank_statement_mail",
        "name": "Bank statements from e-mail",
        "description": "When the bank e-mails a statement: save the attachment to the documents and summarise opening "
                       "balance, closing balance and unusual items.",
        "category": "Cash",
        "definition": {
            "trigger": {"type": "email", "query": "from:(bank) subject:(statement) has:attachment"},
            "steps": [
                {"id": "read", "type": "agent", "name": "Read the statement", "prompt":
                    "A bank statement arrived: “{{trigger.subject}}” from {{trigger.from}} (message "
                    "{{trigger.message_id}}). Save its attachment to the documents, then report the opening balance, "
                    "the closing balance, the number of transactions and any single transaction above 10,000 or with "
                    "an unfamiliar counterparty. Cite the statement."},
                {"id": "tell", "type": "notify", "name": "Share", "recipients": "editors", "channels": ["in_app"],
                 "message": "{{steps.read.output}}"},
            ],
        },
    },
    {
        "key": "erp_webhook",
        "name": "Event from another system",
        "description": "Another system (an ERP, a payment provider, a form) posts an event; the assistant checks it "
                       "and asks for approval when something needs a person.",
        "category": "Integrations",
        "definition": {
            "trigger": {"type": "webhook"},
            "steps": [
                {"id": "check", "type": "agent", "name": "Check the event", "prompt":
                    "This event arrived from another system:\n{{trigger.text}}\n\nExplain in three sentences what it "
                    "is and whether anything needs a person's decision (amounts above the approval limit, new "
                    "suppliers, changed bank details). Start the answer with ACTION if a decision is needed."},
                {"id": "needs", "type": "condition", "name": "Needs a decision?", "left": "{{steps.check.output}}",
                 "op": "contains", "right": "ACTION"},
                {"id": "approve", "type": "approval", "name": "Decide", "message": "{{steps.check.output}}"},
            ],
        },
    },
    {
        "key": "refresh_file",
        "name": "Refresh a workbook every morning",
        "description": "Re-run the queries behind an evidence-linked workbook each working day and tell you when the "
                       "new version is ready. Choose the workbook before switching it on.",
        "category": "Files",
        "definition": {
            "trigger": {"type": "schedule", "cron": "0 6 * * 1-5"},
            "steps": [
                {"id": "refresh", "type": "file", "name": "Refresh the workbook", "action": "refresh", "file_id": "",
                 "retries": 2, "retry_delay": 60},
                {"id": "tell", "type": "notify", "name": "Tell me", "recipients": "me", "channels": ["in_app"],
                 "message": "{{steps.refresh.output}} {{steps.refresh.data.link}}"},
            ],
        },
    },
    {
        # The shortest workflow there is, and the one most people want first: one question, a timetable, the answer
        # sent to the person who asked. `scheduled_question` below fills it in from a question and a rhythm.
        "key": "scheduled_question",
        "name": "A question on a timetable",
        "description": "Every Monday at 8: the assistant answers one question about the books and sends you the "
                       "answer in the app, and by e-mail when Gmail is connected. Write your own question and "
                       "choose how often.",
        "category": "Reporting",
        "definition": {
            "trigger": {"type": "schedule", "cron": "0 8 * * 1"},
            "steps": [
                {"id": "ask", "type": "agent", "name": "Ask the question", "prompt":
                    "As of {{today}}: what changed in cash, receivables and payables over the last week? Give the "
                    "three largest movements with their amounts, and say where each figure comes from."},
                {"id": "tell", "type": "notify", "name": "Send the answer", "recipients": "me",
                 "channels": ["in_app", "email"], "message": "{{steps.ask.output}}"},
            ],
        },
    },
]

# How often a scheduled question is asked, as the cron line for it at a given hour. Monday and the 1st are the
# days a weekly and a monthly question are asked; the person changes the line in the editor for another day.
RHYTHMS = {"day": "0 {hour} * * *", "weekday": "0 {hour} * * 1-5", "week": "0 {hour} * * 1", "month": "0 {hour} 1 * *"}


def scheduled_question(template: dict[str, Any], question: str | None, every: str | None, hour: int | None,
                       email: bool | None) -> dict[str, Any]:
    """The scheduled-question template with the person's own question, rhythm and hour in it. What is left out
    stays as the template has it. The workflow is named after the question, so a list of several reads as what
    each one asks."""
    import copy

    t = copy.deepcopy(template)
    ask, tell = t["definition"]["steps"]
    text = " ".join((question or "").split())
    if text:
        ask["prompt"] = f"As of {{{{today}}}}: {text}"
        t["name"] = text if len(text) <= 80 else text[:77].rstrip() + "…"
    if every or hour is not None:
        t["definition"]["trigger"]["cron"] = RHYTHMS[every or "week"].format(hour=8 if hour is None else hour)
    if email is not None:
        tell["channels"] = ["in_app", "email"] if email else ["in_app"]
    return t


def get_template(key: str) -> dict[str, Any] | None:
    return next((t for t in TEMPLATES if t["key"] == key), None)


# Names, descriptions and step names in the interface languages (the assistant's instructions stay in English; it
# answers in each person's language).
LOCALIZED: dict[str, dict[str, dict[str, Any]]] = {
    "ar": {
        "close_overnight": {"name": "الإقفال وأنت نائم", "category": "الإقفال", "description": "الساعة 2 فجراً في أول كل شهر: إعداد إقفال الشهر الماضي من دفتر الأستاذ (اقتراح المستحقات والإهلاك الناقصة، ومطابقة البنك إن أُضيف كشف الحساب، وعرض الانحرافات الكبيرة والعملاء الذين لم تصدر لهم فواتير)، ثم إبلاغ الفريق المالي بأنه جاهز للمراجعة. لا يُرحَّل شيء إلى النظام المحاسبي.", "steps": ["إعداد الإقفال", "إبلاغ الفريق المالي"]},
        "month_end_pack": {"name": "حزمة نهاية الشهر", "category": "الإقفال", "description": "في اليوم الثاني من كل شهر: إعداد مصنف الفعلي مقابل الموازنة للشهر الماضي، ومراجعته من المراجع، ثم طلب موافقة المراقب المالي، ثم إبلاغ الفريق بمكانه.", "steps": ["إعداد الحزمة", "موافقة المراقب المالي", "إبلاغ الفريق"]},
        "weekly_ar": {"name": "متابعة الذمم المدينة أسبوعياً", "category": "الذمم المدينة", "description": "كل يوم إثنين: عرض فواتير العملاء المتأخرة حسب العمر، وصياغة رسائل تذكير مهذبة لأكبرها (مسودات فقط، لا يُرسل شيء)، ونشر الملخص.", "steps": ["الفواتير المتأخرة", "هل هناك متأخرات؟", "نشر الملخص"]},
        "ap_due": {"name": "فواتير الموردين المستحقة هذا الأسبوع", "category": "الذمم الدائنة", "description": "كل يوم خميس: عرض فواتير الموردين المستحقة خلال الأيام السبعة القادمة مع النقد المطلوب، وطلب الموافقة على قائمة الدفعات.", "steps": ["الفواتير المستحقة", "الموافقة على قائمة الدفع", "تأكيد"]},
        "bank_statement_mail": {"name": "كشوف الحساب البنكية من البريد", "category": "النقد", "description": "عندما يرسل البنك كشف حساب بالبريد: حفظ المرفق في المستندات وتلخيص الرصيد الافتتاحي والختامي والبنود غير المعتادة.", "steps": ["قراءة الكشف", "مشاركة"]},
        "erp_webhook": {"name": "حدث من نظام آخر", "category": "التكاملات", "description": "يرسل نظام آخر (ERP أو مزوّد مدفوعات أو نموذج) حدثاً؛ فيفحصه المساعد ويطلب الموافقة عندما يحتاج الأمر إلى قرار بشري.", "steps": ["فحص الحدث", "هل يحتاج إلى قرار؟", "القرار"]},
        "refresh_file": {"name": "تحديث مصنف كل صباح", "category": "الملفات", "description": "إعادة تشغيل استعلامات مصنف مرتبط بالأدلة كل يوم عمل وإبلاغك عندما يجهز الإصدار الجديد. اختر المصنف قبل التفعيل.", "steps": ["تحديث المصنف", "إبلاغي"]},
        "scheduled_question": {"name": "سؤال في موعد ثابت", "category": "التقارير", "description": "كل يوم إثنين الساعة 8: يجيب المساعد عن سؤال واحد عن الدفاتر ويرسل لك الجواب داخل التطبيق، وبالبريد الإلكتروني عند ربط Gmail. اكتب سؤالك واختر التكرار.", "steps": ["طرح السؤال", "إرسال الجواب"]},
    },
    "es": {
        "close_overnight": {"name": "Cierre mientras duermes", "category": "Cierre", "description": "A las 2 de la madrugada del día 1 de cada mes: prepara el cierre del mes anterior desde el libro mayor (propone devengos y amortizaciones que faltan, concilia el banco si se añadió el extracto, lista variaciones grandes y clientes sin facturar) y avisa al equipo financiero de que está listo para revisar. No se contabiliza nada en el sistema contable.", "steps": ["Preparar el cierre", "Avisar al equipo financiero"]},
        "month_end_pack": {"name": "Paquete de cierre mensual", "category": "Cierre", "description": "El día 2 de cada mes: crea el libro de real frente a presupuesto del mes anterior, lo revisa el revisor, pide la aprobación del controller y avisa al equipo de dónde está.", "steps": ["Crear el paquete", "Aprobación del controller", "Avisar al equipo"]},
        "weekly_ar": {"name": "Seguimiento semanal de cobros", "category": "Cobros", "description": "Cada lunes: lista las facturas de clientes vencidas por antigüedad, redacta recordatorios corteses para las mayores (solo borradores, no se envía nada) y publica el resumen.", "steps": ["Facturas vencidas", "¿Hay algo vencido?", "Publicar el resumen"]},
        "ap_due": {"name": "Facturas de proveedores de esta semana", "category": "Pagos", "description": "Cada jueves: lista las facturas de proveedores que vencen en los próximos siete días con la caja necesaria y pide aprobación de la remesa de pagos.", "steps": ["Facturas que vencen", "Aprobar la remesa", "Confirmar"]},
        "bank_statement_mail": {"name": "Extractos bancarios por correo", "category": "Tesorería", "description": "Cuando el banco envía un extracto por correo: guarda el adjunto en Documentos y resume saldo inicial, saldo final y partidas inusuales.", "steps": ["Leer el extracto", "Compartir"]},
        "erp_webhook": {"name": "Evento de otro sistema", "category": "Integraciones", "description": "Otro sistema (un ERP, una pasarela de pago, un formulario) envía un evento; el asistente lo revisa y pide aprobación cuando hace falta una persona.", "steps": ["Revisar el evento", "¿Requiere decisión?", "Decidir"]},
        "refresh_file": {"name": "Actualizar un libro cada mañana", "category": "Archivos", "description": "Vuelve a ejecutar las consultas de un libro con evidencias cada día laborable y te avisa cuando la nueva versión está lista. Elige el libro antes de activarlo.", "steps": ["Actualizar el libro", "Avisarme"]},
        "scheduled_question": {"name": "Una pregunta con horario", "category": "Informes", "description": "Cada lunes a las 8: el asistente responde una pregunta sobre los libros y le envía la respuesta en la aplicación, y por correo cuando Gmail está conectado. Escriba su pregunta y elija la frecuencia.", "steps": ["Hacer la pregunta", "Enviar la respuesta"]},
    },
    "fr": {
        "close_overnight": {"name": "La clôture pendant votre sommeil", "category": "Clôture", "description": "À 2 h le 1er de chaque mois : prépare la clôture du mois précédent depuis le grand livre (charges à payer et dotations manquantes proposées, banque rapprochée si un relevé a été ajouté, écarts importants et clients non facturés listés), puis prévient l’équipe finance qu’elle est prête à être revue. Rien n’est comptabilisé dans le logiciel comptable.", "steps": ["Préparer la clôture", "Prévenir l’équipe finance"]},
        "month_end_pack": {"name": "Dossier de clôture mensuelle", "category": "Clôture", "description": "Le 2 de chaque mois : construit le classeur réel vs budget du mois précédent, le fait contrôler par le réviseur, demande l’approbation du contrôleur, puis indique à l’équipe où il se trouve.", "steps": ["Construire le dossier", "Approbation du contrôleur", "Prévenir l’équipe"]},
        "weekly_ar": {"name": "Suivi hebdomadaire des créances", "category": "Créances", "description": "Chaque lundi : liste les factures clients échues par ancienneté, rédige des relances courtoises pour les plus importantes (brouillons uniquement, rien n’est envoyé) et publie la synthèse.", "steps": ["Factures échues", "Des retards ?", "Publier la synthèse"]},
        "ap_due": {"name": "Factures fournisseurs de la semaine", "category": "Dettes fournisseurs", "description": "Chaque jeudi : liste les factures fournisseurs à échéance dans les sept jours avec la trésorerie nécessaire, et demande l’approbation de la liste de paiements.", "steps": ["Factures à échéance", "Approuver la liste", "Confirmer"]},
        "bank_statement_mail": {"name": "Relevés bancaires par e-mail", "category": "Trésorerie", "description": "Quand la banque envoie un relevé par e-mail : enregistre la pièce jointe dans les documents et résume solde d’ouverture, solde de clôture et opérations inhabituelles.", "steps": ["Lire le relevé", "Partager"]},
        "erp_webhook": {"name": "Événement d’un autre système", "category": "Intégrations", "description": "Un autre système (ERP, prestataire de paiement, formulaire) envoie un événement ; l’assistant le vérifie et demande une approbation quand une personne doit décider.", "steps": ["Vérifier l’événement", "Décision nécessaire ?", "Décider"]},
        "refresh_file": {"name": "Actualiser un classeur chaque matin", "category": "Fichiers", "description": "Relance chaque jour ouvré les requêtes d’un classeur justifié et vous prévient quand la nouvelle version est prête. Choisissez le classeur avant de l’activer.", "steps": ["Actualiser le classeur", "Me prévenir"]},
        "scheduled_question": {"name": "Une question à heure fixe", "category": "Rapports", "description": "Chaque lundi à 8 h : l’assistant répond à une question sur les comptes et vous envoie la réponse dans l’application, et par e-mail quand Gmail est connecté. Écrivez votre question et choisissez la fréquence.", "steps": ["Poser la question", "Envoyer la réponse"]},
    },
}


def localized(lang: str | None) -> list[dict[str, Any]]:
    """The catalogue with names, descriptions and step names in ``lang`` (English when unknown)."""
    import copy

    table = LOCALIZED.get(lang or "", {})
    out = []
    for t in TEMPLATES:
        t = copy.deepcopy(t)
        loc = table.get(t["key"])
        if loc:
            t["name"], t["description"], t["category"] = loc["name"], loc["description"], loc["category"]
            for step, name in zip(t["definition"]["steps"], loc["steps"], strict=False):
                step["name"] = name
        out.append(t)
    return out
