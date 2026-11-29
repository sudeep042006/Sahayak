# Sahayak — Legal & Regulatory Questions for Counsel

Before transitioning Sahayak from a local prototype to a production pilot in Maharashtra/India, the following legal and compliance questions must be resolved with healthcare & privacy counsel:

## 1. Drugs and Cosmetics Act, 1940 & Rules, 1945
1. **E-Pharmacy & Intermediary Classification:** Under current Central and Maharashtra FDA rules, does Sahayak qualify as a pure technology intermediary/communication tool for an existing brick-and-mortar licensed pharmacy (`MH-NGP-20-114892`), or does it trigger e-pharmacy registration requirements?
2. **Schedule H & H1 Prescription Retention (Rule 65):** When an elderly chronic-care patient says *"send my usual"*, can the neighborhood pharmacist rely on an already-verified, unexpired chronic prescription on file at the shop, or must a fresh digital copy/original physical prescription be sighted and stamped on every refill?
3. **Schedule H1 Register:** What exact fields (patient name, prescriber name/address, drug name, quantity dispensed) must Sahayak export to help the pharmacist maintain the mandatory separate Schedule H1 register for 3 years?
4. **Schedule X & NDPS Act, 1985:** Is completely blocking `Schedule X` items (`Alprazolam 0.5mg`, `Diazepam 5mg`) from voice/digital ordering sufficient to insulate the platform from NDPS liability, and should the block apply even to search results?

## 2. Registered Pharmacist & Substitution Liability
5. **Brand vs. Generic Substitution:** Under the Pharmacy Act, 1948 and Drugs & Cosmetics Rules, Rule 65(11A), when `Telma 40` is out of stock, may a registered pharmacist (`R. Deshmukh`) propose an equivalent generic/brand substitution with *patient/family approval* (`approve-change`), or does any substitution strictly require a fresh/amended medical practitioner's prescription?
6. **Voice Transcript Liability:** If ASR (`saaras:v4`) mishears a medicine strength (e.g., `20` vs `40`) and the elder taps Confirm after read-back, how is liability allocated between the elder, the pharmacy (`R. Deshmukh`), and the software provider?

## 3. Digital Personal Data Protection (DPDP) Act, 2023
7. **Consent & Elder Cognitive Accessibility:** How should verifiable informed consent be captured in Marathi/Hindi audio/UI for users aged 65+ (or users with visual/literacy barriers) before storing prescription history and order logs?
8. **Family Caregiver Proxy Access:** What formal authorization / consent withdrawal mechanism must exist between an elder (`Sushila Kulkarni`) and a family caregiver (`Rohan Kulkarni`) so family visibility and substitution approvals comply with DPDP Act fiduciary rules?
9. **Voice Audio Retention & Third-Party Processing:** When raw voice audio is transmitted to Sarvam AI (`saaras:v4`), what Data Processing Agreement (DPA), data localization guarantee (India servers), and audio purge SLA are required?

## 4. Consumer Protection & Delivery Regulations
10. **Cold-Chain & Tamper-Evident Packaging:** What SLA and physical seal requirements apply to local pharmacy runners delivering medicines (e.g., insulin or antibiotics) for Cash/UPI on delivery?

