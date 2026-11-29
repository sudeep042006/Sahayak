# Sahayak — Business Requirements Document (BRD)

## 1. Business Context
India's senior citizen population (65+) is growing rapidly, with high prevalence of chronic non-communicable diseases (hypertension, diabetes, osteoporosis) requiring recurring monthly refills. Existing digital pharmacy platforms optimize for young, smartphone-fluent consumers via aggressive discounting, dark-store delivery, and complex app/payment flows—creating high abandonment and medication non-adherence among elders.

Meanwhile, local neighborhood chemists already have:
- High personal trust with elderly families
- Knowledge of the patient's chronic regimen and doctor prescriptions
- Hyperlocal last-mile delivery staff who collect cash or UPI at the doorstep

**Sahayak** bridges this gap without disintermediating the local pharmacist.

---

## 2. Two-Sided Value Proposition
### Elder & Family Side
- **Vernacular Dignity:** Seniors speak naturally in Marathi, Hindi, or English code-mix (`"Telma 40 ani Shelcal 500 pathva"`).
- **Anti-Error Safeguard:** Voice never triggers an irreversible purchase; a slow bilingual voice read-back paired with a single large **Confirm** button prevents accidental orders.
- **Family Peace of Mind:** Consent-linked caregivers (e.g., Rohan Kulkarni) have transparent visibility and can approve pharmacist-proposed substitutions.
- **Zero Digital Payment Friction:** Cash or UPI at the doorstep upon physical handover—no cards, CVVs, or OTP timeouts.

### Local Licensed Pharmacy Side
- **Retains Loyal Chronic Customers:** Prevents attrition to aggregator apps while offering modern voice convenience.
- **Pharmacist Authority & Compliance:** Registered pharmacist (`R. Deshmukh`, License `MH-NGP-20-114892`) retains full control to verify prescriptions (`Schedule H/H1`), refuse unsafe orders, and propose stock substitutions subject to patient/family approval.
- **Low Integration Overhead:** Zero hardware dependency; works via browser interface and local/cloud database.

---

## 3. Business Rules & Constraints
1. **Licensed Pharmacy Anchor:** Orders are fulfilled exclusively by a registered, license-verified neighborhood pharmacy linked to the elder.
2. **Controlled Substance Zero-Tolerance:** Schedule X narcotics/psychotropics cannot be ordered via voice or app under any workflow.
3. **Explicit Substitution Consent:** No pharmacy may unilaterally swap a prescribed medicine brand or strength without recorded elder/family approval.
4. **Compliance Auditability:** Every order lifecycle event is logged immutably for regulatory inspection and family trust.

---

## 4. Prototype Success Metrics
- Time from voice utterance to verified `DRAFT` order < 2 seconds (simulation) / < 4 seconds (Sarvam live).
- 100% enforcement of safety invariants (0 voice-placed orders, 0 Schedule X draft additions, 0 unapproved substitutions accepted).
- Zero-dependency local boot with no `.env` or secret keys required for demonstrations and field testing.

