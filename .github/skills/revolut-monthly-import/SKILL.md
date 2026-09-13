---
name: revolut-monthly-import
description: Transform a monthly Revolut account statement into the dashboard transaction CSV, classify transactions from historical examples, and append the matching payslip template row. Use when the user supplies a new Revolut export or asks to add a month of personal-finance data.
---

# Revolut Monthly Import

Use this skill to import a raw Revolut monthly statement into the finance dashboard data. The user may manually remove or edit transactions after the import; do not infer deletions from earlier months.

## Files

- Raw source: the Revolut statement supplied by the user, typically named `account-statement_YYYY-MM-DD_YYYY-MM-DD_*.csv`.
- Transaction destination: `csv_exports/Gastos totais.xlsx - Mov_sem_internas.csv`.
- Payslip destination: `csv_exports/Gastos totais.xlsx - Payslip.csv`.

Read the raw export and the full transaction destination before editing. The destination history is the source of truth for categories and must not be replaced, reformatted, or have old rows deleted.

## Transform Revolut Rows

Import completed rows into the exact destination schema and column order:

```text
Date,Month,Description,Amount,Direction,Categoria,TxnType,Source,mes,year
```

Mapping rules:

| Destination field | Rule |
| --- | --- |
| `Date` | Calendar date from `Completed Date`, in `YYYY-MM-DD`. Use this rather than `Started Date`; card payments can complete on the following day. |
| `Month` | `YYYY-MM` derived from `Date`. |
| `Description` | Exact raw `Description`, preserving its useful merchant text. |
| `Amount` | Exact numeric raw `Amount`, including its sign. |
| `Direction` | `DEBIT` for a negative amount; `CREDIT` for a positive amount. |
| `Categoria` | Use the categorization rules below. |
| `TxnType` | Raw `Type`, such as `Card Payment`, `Transfer`, or `Topup`. |
| `Source` | `Revolut`. |
| `mes` / `year` | Numeric month and year derived from `Date`. |

Only include rows whose raw `State` is `COMPLETED`. Keep credits too: for example, Bloomberg salary topups are categorized as `Salário`. The dashboard excludes credits from expense totals, but retaining them preserves the ledger. Do not silently omit transfers or transactions because a past CSV omitted them; flag likely internal transfers in the final summary so the user can remove them if desired.

Before appending, prevent accidental duplicate imports by checking for an existing row with the same `Date`, `Description`, `Amount`, `TxnType`, and `Source`.

## Categorization Rules

Always search the historical transaction CSV for the same or normalized merchant description first. Reuse its existing category when the merchant and context match. Merchant spelling, capitalization, and minor suffixes are not meaningful differences.

Use these established mappings when there is no exact historical row:

| Category | Examples and decision rule |
| --- | --- |
| `Academia` | PureGym, Walbrook, Canary Riverside gym charges. |
| `Aluguel` | Pinnacle Housing rent, Goodlord rent payments. Use `Caucao` instead only when the payment is explicitly a tenancy deposit or deposit. |
| `Amazon` | Amazon, AMZN, Amazon Prime purchases that are not the Prime subscription. |
| `Beleza` | Beauty services such as Ep Cuts when the service is not clearly a haircut. |
| `Cabelo` | Hairdressers, barbers, hair products/services such as Whocares Hair. |
| `Casa` | Household payments, council-related home costs, or transfers to Michele Messina. Do not use for ordinary supermarket shopping. |
| `Celular` | Vodafone, Voxi, Vodafone topups. |
| `Consulta` | DocTap, Hermitage Clinic, medical appointments. |
| `Dinheiro enviado` / `Dinheiro enviado (outra pessoa)` | Person-to-person transfers. Reuse the exact historical category for the same recipient; otherwise use `Dinheiro enviado` and flag it for review. |
| `Droga` | Transfers to Ali Naroozi and other clearly matching historical drug purchases. |
| `Energia` | LQ Group, IQ Group, electricity/energy bills. |
| `Farmácia` | Boots, chemists, pharmacy purchases. |
| `Home Box` | Homebox transfers or storage charges. |
| `Ingresso` | Cinema, clubs, museums, shows, attractions, tickets. |
| `Internet` | Virgin Media payments. |
| `Limpeza` | Laundryheap, dry cleaning, laundry services. |
| `Mercado` | Tesco, Sainsbury's, Lidl, Waitrose, Food Inn, supermarket and grocery merchants. |
| `Padel` | Padium or clearly identified padel charges. |
| `Restaurante` | Restaurants, cafes, bars, takeaways and food delivery: Pret A Manger, itsu, Shake Shack, Mamasons, The Anchor & Hope, Alanya, Pabellon, New Gourmet Kitchen. |
| `Salário` | `Payment from BLOOM LP WAGES` or other Bloomberg salary credits. |
| `Transporte` | Transport for London, TfL, tube/bus/train public transport. |
| `TV` | Amazon Prime subscription and comparable TV/streaming subscriptions. |
| `Uber` | Uber rides and Uber charges that are clearly transport. |
| `Viagem` | Flights, hotels, travel bookings, travel insurance, foreign-trip costs. |

Use `Outros` only when the merchant cannot be classified with sufficient confidence. Do not invent a new category without asking the user. Include uncertain rows in the final response with description, amount, proposed category, and a short reason.

Distinguish the following carefully:

- A supermarket is `Mercado`; prepared meals, cafes, restaurants and bars are `Restaurante`.
- `Amazon Prime` recurring subscription is `TV`; other Amazon charges are `Amazon`.
- `Transport for London` is `Transporte`; `Uber` stays its own `Uber` category.
- A rent payment is `Aluguel`; a clearly one-off tenancy deposit is `Caucao`.
- `To GBP Savings` is likely an internal savings transfer. Keep it unless the user asks to exclude it, but flag it as a review item rather than treating it as ordinary consumption.

## Append the Payslip Template

For every newly imported transaction month, add exactly one payslip row for that same month if it is not already present.

1. Copy the latest existing payslip row as the template.
2. Change only calendar fields:
   - `Date`: last calendar day of the imported month, for example `2026-09-30`.
   - `Month`: `YYYY-MM`.
   - `mes`: integer month.
   - `PaymentYear`: calendar year.
3. Keep every other payslip field exactly as the copied template, including salary, pension, tax, YTD, tax code, source file, and source page. Do not try to calculate future tax or YTD values without an actual payslip.
4. Preserve the destination CSV column order and do not add duplicate `Month` rows.

## Validate and Report

After editing:

1. Confirm transaction rows use the exact destination headers and no duplicate import keys were added.
2. Confirm the new month exists in both destination CSVs exactly once for payslip.
3. Keep historical rows unchanged and append only the new data.
4. Report the number of imported rows, debit total, credit total, category totals, any skipped non-completed rows, and transactions flagged for manual review.

Do not run the dashboard unless the user asks. Do not commit or push changes unless explicitly requested.