# Sahayak — Product Requirements Document (PRD)

## 1. Vision & Problem Statement
Elderly Indians (65+) managing chronic conditions (hypertension, diabetes, bone health) frequently struggle with dense e-pharmacy apps, English-only search, complex checkout/OTP flows, and impersonal dark-store fulfillment. Meanwhile, their trusted neighborhood licensed pharmacy already knows their history, handles prescriptions, and delivers locally—but lacks an accessible voice-first intake workflow.

**Sahayak** is a two-sided, voice-first medicine ordering prototype connecting elderly patients (in Marathi, Hindi, and English) to their trusted local licensed pharmacy for safe home delivery, with optional consent-linked family visibility.

---

## 2. Target Users & Seed Personas
1. **Elder Patient (Primary User):**
   - **Sushila Kulkarni** (Age 68, Nagpur, preferred language: Marathi `mr-IN`, also understands Hindi/English).
   - Has a pre-verified chronic medication list ("Usual Medicines"): `Telma 40`, `Glycomet-GP 2`, and `Shelcal 500`.
   - Needs large-print visual clarity, slow bilingual voice read-back, and zero OTP/card checkout friction.
2. **Consent-Linked Family Caregiver (Secondary User):**
   - **Rohan Kulkarni** (Son, consent-linked to Sushila).
   - Receives visibility into placed orders, prescription holds, and pharmacist-proposed substitutions; can approve substitutions on elder's behalf.
3. **Trusted Local Licensed Pharmacy (Supply Side):**
   - **Shree Gajanan Medical & General Stores** (Nagpur; License `MH-NGP-20-114892`; Registered Pharmacist: `R. Deshmukh`).
   - Reviews incoming orders, verifies Schedule H/H1 prescriptions, proposes generic/brand substitutions when out of stock, and dispatches local delivery.

---

## 3. Core User Journeys
1. **Voice-to-Draft Refill ("Send my usual"):**
   - Elder speaks in Marathi (`"majhi regular aushadhi pathva"`), Hindi, or English (`"send my usual"`).
   - Sahayak creates/updates a `DRAFT` order with verified usual medicines and plays/displays a slow, clear bilingual read-back (`pace=0.85`).
   - **Safety Rule:** Voice can NEVER place an order.
2. **Visual Review & Explicit Confirm:**
   - Elder (or family) reviews the draft items, Schedule H flags, and Cash/UPI-on-delivery total on screen and taps the **Confirm Order** button (`POST /api/orders/{id}/confirm`), transitioning `DRAFT -> PLACED`.
3. **Specific Medicine Request & Schedule Safety:**
   - Elder requests specific drugs (e.g., `"Telma 40 ani Shelcal 500 pathva"`).
   - `Schedule X` narcotics/psychotropics (e.g., `Alprazolam 0.5mg`, `Diazepam 5mg`) are immediately blocked with a clear, gentle bilingual explanation.
   - `Schedule H` / `Schedule H1` medicines are flagged `requires_prescription=True`.
4. **Pharmacist Review & Substitution Approval:**
   - Pharmacist moves order `PLACED -> UNDER_REVIEW`.
   - If a stock substitution is needed, pharmacist proposes a change (`UNDER_REVIEW -> CHANGES_PROPOSED`).
   - Order cannot be accepted until elder/family approves (`CHANGES_PROPOSED -> APPROVED`), after which pharmacist accepts (`ACCEPTED`), dispatches (`OUT_FOR_DELIVERY`), and marks `DELIVERED` with Cash or UPI collected on delivery.
5. **Voice Order Status Check:**
   - Elder asks `"status kay aahe"` / `"what is my order status"` and receives a slow bilingual summary of their latest order.

---

## 4. Non-Negotiable Product Guardrails
- **Human-in-the-Loop Confirmation:** Voice NLU only creates/updates `DRAFT`; explicit UI confirmation is mandatory to place an order.
- **Data-Driven Drug Scheduling:** All schedule rules (`OTC`, `Schedule H`, `Schedule H1`, `Schedule X`) are loaded from `/server/data/drug_schedules.json`.
- **Zero In-App Payments:** Strictly `CASH_ON_DELIVERY` or `UPI_ON_DELIVERY`. No OTPs, cards, or payment gateways.
- **Full Auditability:** Every order state transition writes an immutable `AuditLog` record.

---

## 5. Out of Scope for Prototype (Prompt 1)
- Automated OCR/AI verification of uploaded prescription images (pharmacist verifies manually).
- Multi-pharmacy bidding/marketplace routing (1 elder -> 1 trusted local pharmacy).
- Live GPS delivery tracking or in-app online payment capture.

