<div align="center">

# 💊 TDM Helper

### AI-assisted Therapeutic Drug Monitoring for Digoxin

Turn a Digoxin blood level, its timing and the patient's lab results into a clear, rule-based assessment and a report you can download, with an AI explanation alongside.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.68-FF4B4B?logo=streamlit&logoColor=white)
![Groq](https://img.shields.io/badge/AI-Groq-F55036)
![Tests](https://img.shields.io/badge/tests-136%20passing-2EA44F?logo=pytest&logoColor=white)
![Status](https://img.shields.io/badge/status-educational%20prototype-orange)

</div>

> [!WARNING]
> **Educational hackathon prototype. Not a medical device.**
> Use **fictional patient data only**. TDM Helper does not diagnose, confirm toxicity, prescribe or recommend doses. Its clinical rules are **drafts pending Pharmacy review** ([rule register](docs/digoxin_rule_register.md)), and every result needs review by a qualified clinician.

---

## Contents

- [What it does](#what-it-does)
- [Features](#features)
- [How it works](#how-it-works)
- [Clinical rules](#clinical-rules)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Using the app](#using-the-app)
- [Deploying for free](#deploying-for-free-streamlit-community-cloud)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Sample lab reports](#sample-lab-reports)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Scope and limitations](#scope-and-limitations)

---

## What it does

**Therapeutic Drug Monitoring (TDM)** means measuring a drug's level in the blood to check whether it falls in a useful range. Digoxin is a heart-failure medicine with a narrow window between too little and too much. A Digoxin level only means something when you also know **when the sample was taken** relative to the last dose, and what the patient's **kidney function and electrolytes** look like.

TDM Helper brings these pieces together:

1. **Collects** patient, dose, sample timing and lab information. Lab values can be typed in or **read from an uploaded lab report**.
2. **Validates** every entry and explains each problem with a fix and an example.
3. **Applies deterministic Python rules** to sample timing, the proposed reference range, unit conversion and kidney function (CrCl).
4. **Calculates** educational pharmacokinetic values: clearance, volume of distribution, elimination rate and half-life.
5. **Explains** the results in plain language with an AI model (Groq). The AI only explains; it never calculates or makes decisions.
6. **Exports** a formatted **PDF or HTML report** with the rules that were applied.

**Supported population:** adults (18 or older) with **HFrEF** (heart failure with reduced ejection fraction) on **long-term oral Digoxin**.

---

## Features

| | Feature | Details |
|---|---|---|
| 🧮 | **Rule-based assessment** | Sample timing check, comparison against the proposed HFrEF range, and unit normalisation to ng/mL. All rules live in Python and are covered by tests. |
| 📄 | **Lab report import** | Choose the lab's **PDF** (the file chooser accepts `.pdf` only) to fill the lab fields automatically. Text PDFs are read **on the server** with no AI. **Scanned PDFs** are read by a Groq vision model when a key is set up. |
| 🔍 | **Field-by-field import status** | Each lab field is marked *Filled*, *Needs manual entry* or *Not in report*, with the reason and what to do. A value is never filled without a recognised unit. |
| 🛑 | **Clear form errors** | Each problem that blocks submission names the field, the reason, the fix and an example, such as *"Use a dot, e.g. `0.8`"*. Likely unit mix-ups get a non-blocking *"please double-check"* warning. |
| 💊 | **Pharmacokinetics** | Cockcroft-Gault CrCl, Digoxin clearance, volume of distribution, elimination rate constant and half-life, each with its formula and status. |
| 🤖 | **AI interpretation** | A Groq LLM writes a structured explanation of the Python results. Patient identifiers are removed before anything is sent. |
| 📑 | **PDF and HTML report** | A summary, the decision rules with the applied rule highlighted, the range bands, the CrCl inputs and the AI analysis. You can also preview it in the app. |
| 🔒 | **User-friendly errors** | Users see plain messages. Technical details such as missing API keys go to the server log and an optional developer view. |
| 🕘 | **History** | The assessments from the current session, with TXT and JSON downloads. |

---

## How it works

```mermaid
flowchart LR
    A[Lab report<br/>PDF] -->|optional| B[Lab extraction<br/>lab_extraction_service]
    B --> C[Assessment form<br/>app.py]
    U[User input] --> C
    C --> D{Form validation<br/>form_validation}
    D -->|problems| E[Error cards with<br/>reason, fix, example]
    D -->|valid| F[Assessment service<br/>assessment_service]
    F --> G[Rules<br/>calculations/digoxin*.py]
    F --> H[PK model<br/>pharmacokinetics.py]
    G --> I[Structured result]
    H --> I
    I --> J[AI explanation<br/>groq_service]
    I --> K[Results page]
    J --> K
    K --> L[PDF / HTML report<br/>result_report]
```

**Main idea: Python decides, the AI explains.** All clinical logic is deterministic and tested. The language model only receives the finished, de-identified results and is told not to invent calculations or doses. If the AI is unavailable, the assessment still completes.

### Lab report extraction

The file chooser accepts **PDF files only** (`.pdf`); pictures such as JPG or PNG can't be selected.

| PDF type | How it's read | Leaves the server? |
|---|---|---|
| PDF with selectable text (as sent by the lab) | Text layer read with `pypdfium2`, then a rule-based parser | No |
| Scanned PDF (no text) | Pages rendered to images, then a Groq vision model returns JSON | Yes, to Groq (needs a key) |

The parser handles layouts common in Pakistani lab reports:
- results grouped into panels
- **H/L flags**
- units printed **after** the reference range
- `18-Dec-2026 06:45 PM`-style dates, read as day/month/year

It also skips lines that look similar but are a different measurement: creatinine clearance, eGFR, urine values, ionised calcium and dose lines.

---

## Clinical rules

> These come from [`docs/digoxin_rule_register.md`](docs/digoxin_rule_register.md) and are **pending Pharmacy approval**.

### Sample timing (hours after the last dose)

| Elapsed time | Status | Range comparison |
|---|---|---|
| < 6 h | Too early | **Blocked**: the drug is still distributing |
| 6 to < 8 h | Minimum interval met | Allowed |
| 8 to 12 h | Preferred window | Allowed |
| > 12 h | Outside preferred window | Allowed, with a caution |
| Pre-dose sample (next dose time given) | Pre-dose, pending verification | Needs clinical verification |

### Proposed HFrEF reference range: **0.5 to < 0.9 ng/mL**
Source: 2022 AHA/ACC/HFSA Heart Failure Guideline, Table 14.

| Concentration | Result |
|---|---|
| < 0.5 ng/mL | Below proposed range |
| 0.5 to < 0.9 ng/mL | Within proposed range |
| ≥ 0.9 ng/mL | At or above proposed upper boundary |

### Equations

| Quantity | Formula |
|---|---|
| CrCl (Cockcroft-Gault) | `(140 − age) × weight / (72 × SCr mg/dL)`, × 0.85 if female (µmol/L ÷ 88.4 → mg/dL) |
| Digoxin clearance | `CL = 1.303 × CrCl + CLnr`, where CLnr = 40 mL/min, or 20 mL/min in moderate-to-severe HF |
| Volume of distribution | `Vd = 226 + (298 × CrCl) / (29.1 + CrCl)` |
| Elimination rate / half-life | `k = CL / Vd`, `t½ = 0.693 / k` |

**Units accepted:**
- Digoxin: ng/mL, µg/L or mcg/L (all 1 : 1 with ng/mL)
- Creatinine: mg/dL or µmol/L
- Magnesium: mmol/L or mg/dL
- Calcium: mmol/L or mg/dL
- Potassium: mmol/L, with mEq/L treated as the same

---

## Quick start

**Requires:** Python **3.12 or newer** (3.12 is what the project is built and deployed on) and Git.

```bash
# 1. Clone
git clone https://github.com/rizwan-ilyas/TDM-Assistant.git
cd TDM-Assistant

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. (Optional) add your Groq key for AI features, see Configuration
# 5. Run
streamlit run app.py
```

Open **http://localhost:8501**.

> [!TIP]
> **GitHub Codespaces:** the repo includes a [dev container](.devcontainer/devcontainer.json) with Python 3.12. Open it in Codespaces, wait for the dependencies to install, then run `streamlit run app.py`.

Without a Groq key the app still works fully, except for the AI explanation and reading scanned PDFs.

---

## Configuration

Settings are read from **Streamlit secrets**. Create `.streamlit/secrets.toml` for local use; it's git-ignored, so never commit it:

```toml
# Required for AI features. Free key: https://console.groq.com/keys
GROQ_API_KEY = "gsk_your_key_here"

# Optional: vision model for scanned PDFs.
# Current options: https://console.groq.com/docs/vision
GROQ_VISION_MODEL = "qwen/qwen3.8-27b"

# Optional: show technical error details on screen (developers only)
# SHOW_DEVELOPER_DETAILS = true
```

| Setting | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | For AI | Turns on the AI interpretation and scanned-PDF reading |
| `GROQ_VISION_MODEL` | No | Chooses the Groq vision model. Set it when Groq retires the default. |
| `SHOW_DEVELOPER_DETAILS` | No | Shows a *Developer details* box under errors. The environment variable `TDM_DEVELOPER_MODE=1` does the same. |

The text AI model is `openai/gpt-oss-20b`, set in [`services/groq_service.py`](services/groq_service.py).

---

## Using the app

The sidebar has four pages: **Home**, **Patient Assessment**, **History & Downloads** and **Scope & References**.

**Patient Assessment walkthrough**

1. **Patient Information:** fictional ID (e.g. `DEMO-001`), age, weight, sex and heart-failure severity.
2. **Medication Information:** Digoxin dose (mg or mcg) and frequency.
3. **Dose and Sample Timing:** last dose time and blood sample time, or a pre-dose sample with the next dose time.
4. **Laboratory Information:** open *Fill from a laboratory report (PDF)* and choose a PDF file (try [`samples/lab_reports/report_01_standard.pdf`](samples/lab_reports/report_01_standard.pdf)). Check the review table against the report, or type the values in.
5. **Clinical Observations:** symptoms, heart rate and blood pressure.
6. **Medical History and Other Medications:** free text that gives context.
7. Click **Validate and Assess**. You'll then see:
   - error cards if anything needs fixing
   - otherwise, the **results**: timing, range comparison, CrCl, PK values and the AI interpretation
   - **Download Report (PDF / HTML)** buttons and a *Preview report* panel

---

## Deploying for free (Streamlit Community Cloud)

1. Push the repository to GitHub.
2. Sign in at **[share.streamlit.io](https://share.streamlit.io)** with GitHub, then **Create app** → **Deploy a public app from GitHub**.
3. Fill in:
   - **Repository:** `rizwan-ilyas/TDM-Assistant`
   - **Branch:** `master`
   - **Main file path:** `app.py`
   - **App URL:** any free name, e.g. `digoxin-tdm-helper`
4. **Advanced settings:** choose Python **3.12**, then paste your secrets (same format as [Configuration](#configuration)).
5. Click **Deploy**. Later pushes to `master` redeploy automatically.

You can change secrets later under **Manage app → ⋮ → Settings → Secrets**. Logs are under **Manage app**; look for lines starting with `tdm_helper`. Free apps go to sleep when nobody visits and wake when someone opens the link.

---

## Project structure

```text
TDM-Assistant/
├── app.py                         # Streamlit UI: pages, form, results, downloads
├── calculations/
│   ├── digoxin.py                 # Sample-timing rules and thresholds
│   ├── digoxin_rules.py           # HFrEF reference-range comparison
│   └── pharmacokinetics.py        # CrCl, clearance, Vd, k, half-life
├── services/
│   ├── assessment_service.py      # Validates inputs and builds the assessment
│   ├── form_validation.py         # Field-level errors with fix and example
│   ├── lab_extraction_service.py  # PDF lab report reading
│   ├── groq_service.py            # AI interpretation (de-identified prompt)
│   ├── result_report.py           # PDF and HTML report builder
│   └── report_service.py          # TXT report and history export
├── models/assessment_data.py      # Structured assessment data model
├── utils/
│   ├── units.py                   # Unit conversion
│   └── validation.py              # Input validation helpers
├── docs/digoxin_rule_register.md  # Clinical rule register (draft)
├── samples/
│   ├── lab_reports/               # 12 fictional lab reports for testing
│   └── make_sample_reports.py     # Regenerates the sample reports
├── tests/                         # pytest suite (136 tests)
├── .streamlit/config.toml         # Theme
├── .devcontainer/                 # Codespaces / dev container setup
└── requirements.txt
```

**Tech stack:**
- Python and Streamlit for the app and interface
- pandas for tables
- Groq for the AI explanation and scanned-PDF reading
- pypdfium2 for reading PDFs
- Pillow for images
- ReportLab for the PDF report
- pytest for tests

---

## Testing

```bash
python -m pytest -q
```

> Use `python -m pytest`, not plain `pytest`, so that the project folder is on the import path.

| Test area | What it covers |
|---|---|
| Rules and calculations | Timing boundaries (6, 8, 12 h), range bands (0.5, 0.9), unit conversion, PK equations |
| Validation | Every form-error case, including comma decimals, units typed into number fields and future dates |
| Lab extraction | Units, unsupported values, excluded lines, dates and times, AI replies (mocked) |
| Reports | PDF and HTML rendering, Markdown formatting, escaping |
| App page | Runs the real Streamlit page headlessly and checks that users never see key or config details |
| **End-to-end** | Every sample report: read → validate → assess → PDF, compared against **hand-worked answers** |

Print the end-to-end comparison table:

```bash
python tests/test_sample_reports_e2e.py
```

---

## Sample lab reports

[`samples/lab_reports/`](samples/lab_reports/) holds **12 fictional reports**, each marked *"FICTIONAL TEST REPORT"*. They cover:

- **Standard reports, alternative units and edge cases**, including results below the detection limit
- **Pakistani-style layouts** with invented lab names
- **A scanned PDF** for AI reading, plus photo samples used by the extraction tests (the app's chooser accepts PDFs only)

What each file should produce is listed in [`samples/lab_reports/README.md`](samples/lab_reports/README.md). To regenerate them:

```bash
python samples/make_sample_reports.py
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError` when running tests | Use `python -m pytest` from the project root. |
| "AI interpretation is not available in this setup" | Add `GROQ_API_KEY` to your secrets and restart the app. |
| Can't select a JPG or PNG | By design: only `.pdf` files are accepted. Ask the lab for the PDF, or type the values in. |
| A scanned PDF fails to read | Add `GROQ_API_KEY`, and set `GROQ_VISION_MODEL` to a current vision model from [Groq's vision docs](https://console.groq.com/docs/vision). Turn on `SHOW_DEVELOPER_DETAILS` to see the exact error. |
| A value from the report wasn't filled | Expected when the unit is unsupported or missing, or the result is like `<0.2`. The review table says why; type the value in. |
| `venv` fails on Linux (`ensurepip` missing) | `sudo apt install python3-venv`, or use `pip install virtualenv && virtualenv .venv`. |

---

## Contributing

1. Create a branch from `master`, e.g. `feature/<short-name>`.
2. Keep clinical logic in `calculations/` and `services/`, not in `app.py`.
3. Add or update tests, then run `python -m pytest -q`.
4. Open a pull request into `master` with a clear description.

**Adding another drug:**
1. Add `calculations/<drug>.py` with its rules.
2. Add a `build_<drug>_assessment` function in `services/`.
3. Add its report sections.
4. Add a form page and sidebar entry in `app.py`.
5. Add a rule register in `docs/`, approved before the drug is turned on.

---

## Scope and limitations

**In scope:**
- adults with HFrEF on long-term oral Digoxin
- checking concentration and sample timing
- educational PK values
- AI-written explanations

**Out of scope:**
- loading or maintenance dose recommendations, or prescriptions
- acute overdose management
- children, pregnancy, dialysis or unstable kidney function

**Known limitations:**
- The rules are drafts pending Pharmacy approval.
- CrCl is an estimate, not a measured kidney function.
- Lab values from scanned PDFs are AI readings and must be checked against the report.
- History is kept only for the current browser session.
- The timezone is fixed to `Asia/Karachi`.

---

<div align="center">

Built for an educational hackathon · Python decides, AI explains · **Fictional data only**

</div>
