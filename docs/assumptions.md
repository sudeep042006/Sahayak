# Sahayak — Product & Engineering Assumptions

1. **Single Trusted Pharmacy Linkage (v1):**
   Each elder account is pre-linked to one trusted local licensed pharmacy (`Shree Gajanan Medical & General Stores`, Nagpur) during onboarding rather than competing across multiple marketplace pharmacies.

2. **Pre-Verified Chronic Regimen ("Usual Medicines"):**
   The elder's regular medications (`Telma 40`, `Glycomet-GP 2`, `Shelcal 500`) are pre-configured by the pharmacist/family with standard strip quantities and baseline pricing.

3. **Schedule Policy Authority:**
   `/server/data/drug_schedules.json` serves as the single source of truth for medicine catalog metadata and Indian drug schedule classifications (`OTC`, `Schedule H`, `Schedule H1`, `Schedule X`) in the prototype.

4. **Prescription Verification Workflow:**
   Orders containing `Schedule H` or `Schedule H1` items are flagged `requires_prescription=True`. In the prototype, the registered pharmacist verifies the prescription on file or inspects the physical prescription at/before delivery rather than running automated prescription OCR.

5. **Voice Fallback Simulation Parity:**
   When `SARVAM_API_KEY` is absent, the backend operates in `FALLBACK_SIMULATION` mode using deterministic bilingual NLU rules (supporting Marathi, Hindi, English, and code-mixed phrases) and returns a clear read-back transcript intended for browser Web Speech API TTS or visual display.

6. **Consent-Linked Family Model:**
   Family caregiver linkage (`Rohan Kulkarni` -> `Sushila Kulkarni`) is assumed pre-consented at onboarding (`consent_status="VERIFIED"`) and authorizes status visibility and substitution approvals (`POST /api/orders/{id}/approve-change`).

7. **Settlement at Doorstep:**
   All orders settle via `CASH_ON_DELIVERY` or `UPI_ON_DELIVERY` handled physically between the delivery rider and the elder/family; the prototype intentionally performs zero payment processing or financial ledgering.

8. **Authentication Scope (Prompt 1 Prototype):**
   Prototype APIs accept explicit actor identifiers (`elder_id`, `actor_id`, `actor_type`) and log them in `AuditLog`; production deployment requires OTP/passkey or caregiver SSO authentication and role-based authorization middleware.

