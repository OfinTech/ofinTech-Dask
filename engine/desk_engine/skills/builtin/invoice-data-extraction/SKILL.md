---
name: invoice-data-extraction
description: Extract structured data from invoices, bills or statements found in e-mail or files into a table ready for review or import. Use when the user asks to capture invoices from Gmail or documents.
version: 1.1.0
tags:
- ap
- automation
---

# Invoice data extraction

1. Find the documents: files attached to the message (read them with `read_document`), `gmail_search` (e.g. `has:attachment (invoice OR bill) newer_than:30d`) or Drive/dataset sources. A photo or scan has been read by OCR: its text can be out of order, and a figure you cannot find in it is unread, not zero.
2. For each document capture: supplier name, supplier tax ID, invoice number, invoice date, due date, currency, net, tax, total, payment method, purchase order, bank details if present, and the lines (description, quantity, unit price, amount) when the text holds them.
3. Never set a figure to make the arithmetic work. A tax invoice (one that names VAT, a tax number or a rate) has tax unless it says it is zero-rated or exempt; if you cannot read the tax, leave it empty.
4. Call `check_invoice` with the document id and the figures you read (net, tax, total, the date as YYYY-MM-DD, and each line's amount if you read the lines). Report its verdict as it returns it: **VERIFIED** or **NOT VERIFIED** with its reasons. Never write your own ✓ or "checked"; the check is the tool's, not yours.
5. When it says NOT VERIFIED, show the figures as unconfirmed, list its reasons, and give what it says the text does hold as candidates for the user to confirm — not as the answer.
6. Present a review table. Do not guess missing values; leave them empty and say which are missing.
7. Spreadsheet attachments can be imported directly with `gmail_import_attachment`.
8. Creating bills in the accounting system is a write action requiring approval.
