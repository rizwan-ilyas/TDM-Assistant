
"""TDM Helper - educational Digoxin assessment prototype."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from services.assessment_service import (
    build_digoxin_assessment,
    build_structured_assessment,
)
from services.report_service import format_digoxin_report
from services.groq_service import (
    generate_ai_interpretation,
    GroqServiceError,
)
from services.form_validation import (
    CHECK,
    ERROR,
    FormValidationError,
    collect_form_issues,
    explain_service_error,
)
from services.result_report import (
    build_result_report,
    render_html,
    render_pdf,
)
from services.lab_extraction_service import (
    FILLED,
    NOT_IN_REPORT,
    DEFAULT_VISION_MODEL,
    LabExtractionError,
    SUPPORTED_TYPES as LAB_REPORT_TYPES,
    extract_lab_report,
)


# ==================================================
# 1. APPLICATION CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="TDM Helper",
    page_icon="💊",
    layout="wide",
)

APP_TIMEZONE = ZoneInfo("Asia/Karachi")

# Technical problems (missing API keys, service errors) are written
# here for developers instead of being shown to users.
logger = logging.getLogger("tdm_helper")

if not logger.handlers:  # The script reruns; add the handler once.
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

local_now = datetime.now(APP_TIMEZONE)
last_dose_default = local_now - timedelta(hours=10)


# ==================================================
# 2. SESSION STATE
# ==================================================

if "assessment_history" not in st.session_state:
    st.session_state.assessment_history = []

if "latest_assessment" not in st.session_state:
    st.session_state.latest_assessment = None

if "latest_structured_assessment" not in st.session_state:
    st.session_state.latest_structured_assessment = None

if "assessment_issues" not in st.session_state:
    st.session_state.assessment_issues = []

if "assessment_checks" not in st.session_state:
    st.session_state.assessment_checks = []

if "ai_interpretation" not in st.session_state:
    st.session_state.ai_interpretation = None

if "ai_interpretation_error" not in st.session_state:
    st.session_state.ai_interpretation_error = None

if "ai_unavailable" not in st.session_state:
    st.session_state.ai_unavailable = False

if "ai_developer_detail" not in st.session_state:
    st.session_state.ai_developer_detail = None

if "lab_extraction" not in st.session_state:
    st.session_state.lab_extraction = None

if "pending_lab_prefill" not in st.session_state:
    st.session_state.pending_lab_prefill = None


# ==================================================
# 3. HELPER FUNCTIONS
# ==================================================

def combine_date_time(date_value, time_value):
    """Combine a date and time into one datetime value."""
    return datetime.combine(date_value, time_value)


def parse_optional_datetime(value):
    """Convert an optional ISO datetime string into datetime."""
    if not value:
        return None

    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError(
            "Enter date and time in YYYY-MM-DD HH:MM format."
        ) from None


def datetime_json_serializer(value):
    """Serialize datetime values for JSON downloads."""
    if isinstance(value, datetime):
        return value.isoformat()

    raise TypeError(
        f"Object of type {type(value).__name__} "
        "is not JSON serializable"
    )


def display_pk_value(value, unit, decimal_places=2):
    """Format an optional PK result for display."""
    if value is None:
        return "Not calculated"

    try:
        return f"{float(value):.{decimal_places}f} {unit}"
    except (ValueError, TypeError):
        return "Not calculated"


def display_pk_section(
    title,
    value,
    unit,
    status,
    formula=None,
    message=None,
):
    """Display one PK result with its status and explanation."""

    st.markdown(f"**{title}**")

    st.metric(
        label=title,
        value=display_pk_value(value, unit),
    )

    if status:
        st.caption(f"Status: {status.replace('_', ' ').title()}")

    if formula:
        st.caption(f"Formula: {formula}")

    if message:
        st.info(message)


# ==================================================
# 4. HOME PAGE
# ==================================================

def get_optional_secret(name):
    """Read a Streamlit secret without failing when none are set."""
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def developer_mode():
    """Show technical details on screen only when a developer opts in.

    Turn on with SHOW_DEVELOPER_DETAILS = true in
    .streamlit/secrets.toml, or the TDM_DEVELOPER_MODE=1
    environment variable.
    """
    flag = get_optional_secret("SHOW_DEVELOPER_DETAILS")

    if flag is None:
        flag = os.environ.get("TDM_DEVELOPER_MODE", "")

    return str(flag).strip().casefold() in {"1", "true", "yes", "on"}


def ai_configured():
    """True when an AI service key is set up for this deployment."""
    return bool(get_optional_secret("GROQ_API_KEY"))


def log_technical_issue(context, detail):
    """Record a technical problem for developers."""
    if detail:
        logger.warning("%s: %s", context, detail)


def render_developer_detail(detail):
    """Technical detail, visible only in developer mode."""
    if detail and developer_mode():
        with st.expander("Developer details"):
            st.code(detail, language=None)


def apply_pending_lab_prefill():
    """Copy extracted lab values into the form before widgets render.

    Streamlit only allows a widget's value to be set through
    session state before that widget is drawn in the current run.
    """
    pending = st.session_state.pending_lab_prefill

    if not pending:
        return

    for key, value in pending.items():
        st.session_state[key] = value

    st.session_state.pending_lab_prefill = None


def render_lab_report_upload():
    """Upload a lab report and pre-fill the laboratory fields."""

    with st.expander(
        "Fill from a laboratory report (PDF or picture)",
        expanded=st.session_state.lab_extraction is not None,
    ):
        if ai_configured():
            st.caption(
                "PDFs with selectable text are read on this computer. "
                "Pictures and scanned PDFs are read by an AI service, so "
                "upload fictional reports only. Every filled value must "
                "be checked against the report."
            )
            accepted_types = sorted(LAB_REPORT_TYPES)
        else:
            st.caption(
                "Upload the lab's PDF report (one with selectable text). "
                "Reading photos and scanned reports is not enabled in "
                "this setup. Every filled value must be checked against "
                "the report."
            )
            accepted_types = ["pdf"]

        uploaded = st.file_uploader(
            "Laboratory report",
            type=accepted_types,
            key="lab_report_upload",
        )

        if st.button(
            "Read report and fill fields",
            disabled=uploaded is None,
            key="read_lab_report",
        ):
            try:
                with st.spinner("Reading the laboratory report..."):
                    extraction = extract_lab_report(
                        uploaded.getvalue(),
                        uploaded.name,
                        api_key=get_optional_secret("GROQ_API_KEY"),
                        vision_model=(
                            get_optional_secret("GROQ_VISION_MODEL")
                            or DEFAULT_VISION_MODEL
                        ),
                        today=local_now.date(),
                    )

            except LabExtractionError as exc:
                log_technical_issue("Lab report extraction", exc.developer_detail)
                st.session_state.lab_extraction = {
                    "error": str(exc),
                    "developer_detail": exc.developer_detail,
                }

            except Exception as exc:  # Never show a raw traceback to users.
                logger.exception("Unexpected lab report extraction error")
                st.session_state.lab_extraction = {
                    "error": (
                        "The report could not be read. Please try again, "
                        "or type the values into the form."
                    ),
                    "developer_detail": f"{type(exc).__name__}: {exc}",
                }

            else:
                statuses = extraction.field_statuses()
                st.session_state.lab_extraction = {
                    "file": uploaded.name,
                    "method": extraction.method,
                    "statuses": [asdict(row) for row in statuses],
                    "digoxin_missing": extraction.digoxin_missing,
                    "warnings": extraction.warnings,
                }
                st.session_state.pending_lab_prefill = (
                    extraction.form_updates(local_now.date())
                )

            st.rerun()

        summary = st.session_state.lab_extraction

        if not summary:
            return

        if "error" in summary:
            st.error(
                f"**The report could not be read.** {summary['error']}\n\n"
                "**What to do:** try a clearer, straight-on photo or the "
                "original PDF from the lab, or type the values into the "
                "form below."
            )
            render_developer_detail(summary.get("developer_detail"))
            return

        render_extraction_review(summary)



STATUS_ICONS = {
    FILLED: "\u2705",
    NOT_IN_REPORT: "\u2796",
}


def render_extraction_review(summary):
    """Show a status, reason and next step for every report field."""

    statuses = summary["statuses"]
    filled = sum(row["status"] == FILLED for row in statuses)
    manual = [row for row in statuses if row["status"] not in (FILLED, NOT_IN_REPORT)]
    missing = [row for row in statuses if row["status"] == NOT_IN_REPORT]

    st.markdown(
        f"**{summary['file']}** · read by {summary['method']}  \n"
        f"{filled} filled · {len(manual)} need manual entry · "
        f"{len(missing)} not in report"
    )

    if summary["digoxin_missing"]:
        digoxin = statuses[0]
        found = f" Found: `{digoxin['value']}`." if digoxin["value"] else ""
        st.error(
            "**The Digoxin concentration was not filled in**, and the "
            f"assessment cannot run without it.{found} {digoxin['detail']}  \n"
            f"**What to do:** {digoxin['action']}"
        )

    for row in manual:
        if row["field"] == statuses[0]["field"]:
            continue

        found = f" (found: `{row['value']}`)" if row["value"] else ""
        st.warning(
            f"**{row['field']}**{found}: {row['detail']}  \n"
            f"**What to do:** {row['action']}"
        )

    table = pd.DataFrame([
        {
            "": STATUS_ICONS.get(row["status"], "\u26a0\ufe0f"),
            "Field": row["field"],
            "Status": row["status"],
            "Value": row["value"],
            "Details": row["detail"],
            "What to do": row["action"],
        }
        for row in statuses
    ])

    st.dataframe(table, hide_index=True, width="stretch")

    if filled:
        st.caption(
            "Filled values are already in the form below. Compare each "
            "one with the report before submitting."
        )

    for warning in summary["warnings"]:
        st.info(warning)


def _md(text):
    """Escape user-entered text for st.markdown."""

    text = str(text)

    for char in "\\`*_[]<>#$|~":
        text = text.replace(char, "\\" + char)

    return text


def render_form_issues(issues):
    """List every blocking form problem with a fix and an example."""

    count = len(issues)
    st.error(
        f"**The assessment cannot be submitted yet.** "
        f"{count} problem{'s' if count != 1 else ''} must be fixed. "
        "Each one is listed below with how to fix it."
    )

    for number, issue in enumerate(issues, start=1):
        with st.container(border=True):
            st.markdown(
                f"**{number}. {_md(issue.field)}**  \n"
                f":gray[Section: {_md(issue.section)}]"
            )
            st.markdown(f"**Problem:** {_md(issue.problem)}")
            st.markdown(f"**How to fix:** {_md(issue.fix)}")

            if issue.example:
                st.markdown(f"**Example:** `{issue.example}`")


def render_form_checks(checks):
    """Non-blocking checks, such as a likely unit mix-up."""

    for issue in checks:
        st.warning(
            f"**Please double-check {_md(issue.field)}** "
            f"({_md(issue.section)}): {_md(issue.problem)}  \n"
            f"**If needed:** {_md(issue.fix)}"
            + (f" Example: `{issue.example}`" if issue.example else "")
        )


def render_home():

    st.title("💊 TDM Helper")

    st.subheader(
        "Therapeutic Drug Monitoring "
        "and Assessment Support System"
    )

    st.write(
        "An educational prototype that organizes fictional "
        "patient information, validates Digoxin-related data, "
        "calculates estimated renal function and educational "
        "pharmacokinetic parameters, checks sample timing, "
        "and prepares assessment reports with AI-assisted "
        "explanations."
    )

    st.warning(
        "EDUCATIONAL HACKATHON PROTOTYPE. "
        "Use fictional patient information only. "
        "This is not an approved clinical prescribing system."
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("Initial drug", "Digoxin")
    col2.metric("Initial population", "Adults 18+")
    col3.metric("Indication", "HFrEF only")

    st.markdown("### What this version can do")

    st.markdown(
        """
        - Collect patient and medication information.
        - Record laboratory values and clinical observations.
        - Normalize supported Digoxin concentration units.
        - Calculate elapsed time between the last dose and sample.
        - Validate sample timing.
        - Estimate creatinine clearance using Cockcroft–Gault.
        - Calculate educational Digoxin clearance when the required
          inputs are available.
        - Calculate educational volume of distribution.
        - Calculate elimination rate constant and half-life
          when sufficient PK inputs are available.
        - Organize information into a structured assessment.
        - Generate an AI-assisted explanation of supplied findings.
        - Maintain fictional assessment history.
        - Generate downloadable reports.
        """
    )

    st.markdown("### Current limitations")

    st.markdown(
        """
        - PK equations are educational and pending independent review.
        - Automated drug-interaction checking is not implemented.
        - Clinical concentration rules are not Pharmacy-approved.
        - AI interpretation is explanatory, not diagnostic.
        - No patient-specific next-dose recommendation is generated.
        - No clinical prescribing or treatment decisions are made.
        """
    )


# ==================================================
# 5. PATIENT ASSESSMENT
# ==================================================

def render_assessment():

    apply_pending_lab_prefill()

    st.title("Patient Assessment")

    st.caption(
        "Digoxin | Adult HFrEF | Chronic oral therapy"
    )

    st.info(
        "This version collects and validates information, "
        "normalizes supported units, checks sample timing, "
        "estimates creatinine clearance, and calculates "
        "educational pharmacokinetic parameters when sufficient "
        "information is available. Clinical diagnosis and dose "
        "recommendations are not provided."
    )

    # --------------------------------------------------
    # 1. PATIENT INFORMATION
    # --------------------------------------------------

    st.header("1. Patient Information")

    patient_col, age_col = st.columns(2)

    with patient_col:

        patient_id = st.text_input(
            "Fictional patient ID",
            placeholder="DEMO-001",
            help=(
                "Use fictional IDs only. Do not enter real "
                "patient names or hospital identification numbers."
            ),
            key="patient_id",
        )

    with age_col:

        age = st.number_input(
            "Age (years)",
            min_value=0,
            max_value=120,
            value=18,
            step=1,
            key="patient_age",
        )

    st.text_input(
        "Clinical indication",
        value="Heart failure with reduced ejection fraction (HFrEF)",
        disabled=True,
        key="clinical_indication",
    )

    st.text_input(
        "Route of administration",
        value="Oral",
        disabled=True,
        key="route_of_administration",
    )

    weight_enabled = st.checkbox(
        "Enter patient weight for estimated CrCl and PK calculations",
        key="weight_enabled",
    )

    weight_kg = st.number_input(
        "Weight (kg)",
        min_value=0.0,
        max_value=500.0,
        value=60.0,
        step=0.5,
        disabled=not weight_enabled,
        key="weight_kg",
    )

    sex_enabled = st.checkbox(
        "Enter sex factor for estimated CrCl",
        key="sex_enabled",
    )

    sex = st.selectbox(
        "Sex used for Cockcroft-Gault calculation",
        ["Female", "Male"],
        disabled=not sex_enabled,
        key="sex_for_cockcroft_gault",
    )

    st.caption(
        "The current educational calculation uses the entered "
        "weight directly and a traditional male/female factor. "
        "Weight selection and individual suitability have not "
        "been clinically validated."
    )

    # --------------------------------------------------
    # HEART FAILURE SEVERITY FOR PK MODEL
    # --------------------------------------------------

    st.subheader("Heart Failure Severity")

    hf_severity_choice = st.selectbox(
        "Heart failure severity for the educational PK model",
        [
            "Not recorded / unknown",
            "No moderate-to-severe heart failure reported",
            "Moderate-to-severe heart failure reported",
        ],
        help=(
            "This selection determines which non-renal clearance "
            "value the educational model uses. Do not infer severity "
            "from the HFrEF indication alone. Use only information "
            "documented in the fictional case."
        ),
        key="hf_severity_choice",
    )

    if hf_severity_choice == "Not recorded / unknown":
        moderate_to_severe_hf = None

    elif (
        hf_severity_choice
        == "No moderate-to-severe heart failure reported"
    ):
        moderate_to_severe_hf = False

    else:
        moderate_to_severe_hf = True

    st.caption(
        "Unknown severity means that Digoxin clearance will not "
        "be calculated by the current model. This avoids assuming "
        "a severity category from HFrEF alone."
    )

    st.divider()

    # --------------------------------------------------
    # 2. MEDICATION INFORMATION
    # --------------------------------------------------

    st.header("2. Medication Information")

    dose_col, unit_col, frequency_col = st.columns(3)

    with dose_col:

        dose_value = st.text_input(
            "Current Digoxin dose",
            placeholder="Example: 0.125",
            key="dose_value",
        )

    with unit_col:

        dose_unit = st.selectbox(
            "Dose unit",
            ["mg", "mcg"],
            key="dose_unit",
        )

    with frequency_col:

        frequency = st.selectbox(
            "Dosing frequency",
            [
                "Once daily",
                "Twice daily",
                "Other / not recorded",
            ],
            key="frequency",
        )

    dosage_form = st.selectbox(
        "Dosage form",
        [
            "Tablet",
            "Oral solution",
            "Not recorded",
        ],
        key="dosage_form",
    )

    treatment_date_enabled = st.checkbox(
        "Enter treatment start date",
        key="treatment_date_enabled",
    )

    treatment_start_date = st.date_input(
        "Treatment start date",
        value=local_now.date(),
        max_value=local_now.date(),
        format="DD/MM/YYYY",
        disabled=not treatment_date_enabled,
        key="treatment_start_date",
    )

    missed_doses_enabled = st.checkbox(
        "Enter missed doses information",
        key="missed_doses_enabled",
    )

    missed_doses = st.number_input(
        "Number of missed doses",
        min_value=0,
        max_value=100,
        value=0,
        step=1,
        disabled=not missed_doses_enabled,
        key="missed_doses",
    )

    recent_dose_change = st.selectbox(
        "Recent dose change",
        [
            "Not recorded",
            "No recent change",
            "Dose increased",
            "Dose decreased",
            "Dose temporarily withheld",
        ],
        key="recent_dose_change",
    )

    st.divider()

    # --------------------------------------------------
    # 3. DOSE AND SAMPLE TIMING
    # --------------------------------------------------

    st.header("3. Dose and Sample Timing")

    dose_date_col, dose_time_col = st.columns(2)

    with dose_date_col:

        last_dose_date = st.date_input(
            "Date of last dose",
            value=last_dose_default.date(),
            max_value=local_now.date(),
            format="DD/MM/YYYY",
            key="last_dose_date",
        )

    with dose_time_col:

        last_dose_clock = st.time_input(
            "Time of last dose",
            value=last_dose_default.time().replace(
                tzinfo=None,
                second=0,
                microsecond=0,
            ),
            step=timedelta(minutes=1),
            format="24h",
            key="last_dose_clock",
        )

    sample_date_col, sample_time_col = st.columns(2)

    with sample_date_col:

        sample_date = st.date_input(
            "Blood sample date",
            value=local_now.date(),
            max_value=local_now.date(),
            format="DD/MM/YYYY",
            key="sample_date",
        )

    with sample_time_col:

        sample_clock = st.time_input(
            "Blood sample time",
            value=local_now.time().replace(
                tzinfo=None,
                second=0,
                microsecond=0,
            ),
            step=timedelta(minutes=1),
            format="24h",
            key="sample_clock",
        )

    pre_dose_confirmed = st.checkbox(
        "A clinician has confirmed that this sample "
        "was collected immediately before the next "
        "scheduled dose.",
        key="pre_dose_confirmed",
    )

    next_dose_time_input = st.text_input(
        "Next scheduled dose date and time",
        placeholder="YYYY-MM-DD HH:MM",
        disabled=not pre_dose_confirmed,
        help=(
            "Only required when the pre-dose confirmation "
            "checkbox is selected."
        ),
        key="next_dose_time_input",
    )

    st.divider()

    # --------------------------------------------------
    # 4. LABORATORY INFORMATION
    # --------------------------------------------------

    st.header("4. Laboratory Information")

    render_lab_report_upload()

    concentration_col, unit_col = st.columns(2)

    with concentration_col:

        concentration = st.text_input(
            "Measured Digoxin concentration",
            placeholder="Example: 0.7",
            key="concentration",
        )

    with unit_col:

        concentration_unit = st.selectbox(
            "Concentration unit",
            ["ng/mL", "µg/L", "mcg/L"],
            key="concentration_unit",
        )

    st.caption(
        "The following laboratory values are collected "
        "as clinical context. Their interpretation requires "
        "appropriate reference ranges and clinical review."
    )

    potassium_col, magnesium_col = st.columns(2)

    with potassium_col:

        potassium = st.text_input(
            "Potassium (mmol/L)",
            placeholder="Optional",
            key="potassium",
        )

    with magnesium_col:

        magnesium = st.text_input(
            "Magnesium",
            placeholder="Optional",
            key="magnesium",
        )

        magnesium_unit = st.selectbox(
            "Magnesium unit",
            ["mmol/L", "mg/dL"],
            key="magnesium_unit",
        )

    creatinine_col, calcium_col = st.columns(2)

    with creatinine_col:

        creatinine = st.text_input(
            "Serum creatinine",
            placeholder="Optional",
            key="creatinine",
        )

        creatinine_unit = st.selectbox(
            "Creatinine unit",
            ["mg/dL", "µmol/L"],
            key="creatinine_unit",
        )

    with calcium_col:

        calcium = st.text_input(
            "Calcium",
            placeholder="Optional",
            key="calcium",
        )

        calcium_unit = st.selectbox(
            "Calcium unit",
            ["mmol/L", "mg/dL"],
            key="calcium_unit",
        )

    lab_date_enabled = st.checkbox(
        "Enter laboratory collection date",
        key="lab_date_enabled",
    )

    lab_collection_date = st.date_input(
        "Laboratory collection date",
        value=local_now.date(),
        max_value=local_now.date(),
        format="DD/MM/YYYY",
        disabled=not lab_date_enabled,
        key="lab_collection_date",
    )

    st.divider()

    # --------------------------------------------------
    # 5. CLINICAL OBSERVATIONS
    # --------------------------------------------------

    st.header("5. Clinical Observations")

    heart_rate_enabled = st.checkbox(
        "Enter heart rate",
        key="heart_rate_enabled",
    )

    heart_rate = st.number_input(
        "Heart rate (beats per minute)",
        min_value=0.0,
        max_value=300.0,
        value=70.0,
        step=1.0,
        disabled=not heart_rate_enabled,
        key="heart_rate",
    )

    blood_pressure = st.text_input(
        "Blood pressure",
        placeholder="Example: 120/80 mmHg",
        key="blood_pressure",
    )

    ecg_findings = st.text_area(
        "ECG findings",
        placeholder="Enter recorded ECG observations, if available.",
        max_chars=1000,
        key="ecg_findings",
    )

    symptoms = st.multiselect(
        "Reported symptoms (select all that apply)",
        [
            "Nausea or vomiting",
            "Loss of appetite",
            "Confusion",
            "Visual disturbance",
            "Unusual weakness",
            "Reported rhythm abnormality",
        ],
        key="symptoms",
    )

    symptom_severity = st.selectbox(
        "Symptom severity",
        [
            "Not recorded",
            "Mild",
            "Moderate",
            "Severe",
        ],
        key="symptom_severity",
    )

    symptom_onset = st.text_input(
        "When did symptoms start?",
        placeholder="Example: 2 days ago / Not known",
        key="symptom_onset",
    )

    st.divider()

    # --------------------------------------------------
    # 6. MEDICAL HISTORY AND OTHER MEDICATIONS
    # --------------------------------------------------

    st.header("6. Medical History and Other Medications")

    medical_history = st.text_area(
        "Relevant medical history",
        placeholder=(
            "Enter relevant fictional medical history "
            "for the assessment."
        ),
        max_chars=2000,
        key="medical_history",
    )

    other_medications = st.text_area(
        "Other medications / interaction notes",
        placeholder=(
            "Record other medicines for review. "
            "This version does not run an automated "
            "drug-interaction checker."
        ),
        max_chars=2000,
        key="other_medications",
    )

    st.divider()

    # --------------------------------------------------
    # 7. SUBMIT ASSESSMENT
    # --------------------------------------------------

    submitted = st.button(
        "Validate and Assess",
        type="primary",
        width="stretch",
        key="submit_assessment",
    )

    # ==================================================
    # PROCESS SUBMITTED ASSESSMENT
    # ==================================================

    if submitted:

        # Clear all previous results immediately.
        st.session_state.latest_assessment = None
        st.session_state.latest_structured_assessment = None
        st.session_state.assessment_issues = []
        st.session_state.assessment_checks = []
        st.session_state.ai_interpretation = None
        st.session_state.ai_interpretation_error = None
        st.session_state.ai_unavailable = False
        st.session_state.ai_developer_detail = None

        try:

            last_dose_datetime = combine_date_time(
                last_dose_date,
                last_dose_clock,
            )

            sample_datetime = combine_date_time(
                sample_date,
                sample_clock,
            )

            # ------------------------------------------
            # CHECK EVERY FIELD BEFORE ASSESSING
            # ------------------------------------------

            form_issues = collect_form_issues(
                {
                    "patient_id": patient_id,
                    "age": age,
                    "weight_enabled": weight_enabled,
                    "weight_kg": weight_kg,
                    "dose_value": dose_value,
                    "dose_unit": dose_unit,
                    "last_dose_time": last_dose_datetime,
                    "sample_time": sample_datetime,
                    "pre_dose_confirmed": pre_dose_confirmed,
                    "next_dose_text": next_dose_time_input,
                    "concentration": concentration,
                    "potassium": potassium,
                    "magnesium": magnesium,
                    "magnesium_unit": magnesium_unit,
                    "creatinine": creatinine,
                    "creatinine_unit": creatinine_unit,
                    "calcium": calcium,
                    "calcium_unit": calcium_unit,
                    "heart_rate_enabled": heart_rate_enabled,
                    "heart_rate": heart_rate,
                    "blood_pressure": blood_pressure,
                    "symptom_onset": symptom_onset,
                },
                now=datetime.now(APP_TIMEZONE).replace(tzinfo=None),
            )

            st.session_state.assessment_checks = [
                issue for issue in form_issues if issue.severity == CHECK
            ]

            blocking = [
                issue for issue in form_issues if issue.severity == ERROR
            ]

            if blocking:
                raise FormValidationError(blocking)

            next_dose_datetime = None

            if pre_dose_confirmed:

                if not next_dose_time_input.strip():

                    raise ValueError(
                        "Enter the next scheduled dose date "
                        "and time for pre-dose verification."
                    )

                next_dose_datetime = parse_optional_datetime(
                    next_dose_time_input
                )

            if not dose_value.strip():

                raise ValueError(
                    "Enter the current Digoxin dose."
                )

            try:
                dose_number = float(dose_value)
            except ValueError:
                raise ValueError(
                    "Enter a valid numeric Digoxin dose."
                ) from None

            if dose_number <= 0:
                raise ValueError(
                    "Digoxin dose must be greater than zero."
                )

            if dose_unit == "mcg":
                dose_mg_for_service = dose_number / 1000
            else:
                dose_mg_for_service = dose_number

            submitted_weight = (
                float(weight_kg) if weight_enabled else None
            )

            submitted_sex = (
                sex if sex_enabled else None
            )

            # ------------------------------------------
            # RUN EXISTING PYTHON ASSESSMENT
            # ------------------------------------------

            result = build_digoxin_assessment(
                patient_id=patient_id,
                age=age,

                dose_mg=str(dose_mg_for_service),
                dose_input=str(dose_number),
                dose_unit=dose_unit,

                weight_kg=submitted_weight,
                sex_for_cockcroft_gault=submitted_sex,

                # Explicit HF severity for PK calculations.
                moderate_to_severe_hf=moderate_to_severe_hf,

                frequency=frequency,
                concentration=concentration,
                concentration_unit=concentration_unit,

                last_dose_time=last_dose_datetime,
                sample_time=sample_datetime,

                pre_dose_confirmed=pre_dose_confirmed,
                next_dose_time=next_dose_datetime,

                potassium=potassium,

                magnesium=magnesium,
                magnesium_unit=magnesium_unit,

                creatinine=creatinine,
                creatinine_unit=creatinine_unit,

                calcium=calcium,
                calcium_unit=calcium_unit,

                symptoms=symptoms,
                other_medications=other_medications,
            )

            result["dosage_form"] = dosage_form
            result["hf_severity_choice"] = hf_severity_choice

            # ------------------------------------------
            # BUILD STRUCTURED ASSESSMENT
            # ------------------------------------------

            structured = build_structured_assessment(result)

            structured.medication.dosage_form = dosage_form

            if treatment_date_enabled:
                structured.medication.treatment_start_date = (
                    datetime.combine(
                        treatment_start_date,
                        datetime.min.time(),
                    )
                )

            if missed_doses_enabled:
                structured.medication.missed_doses = int(missed_doses)

            if recent_dose_change != "Not recorded":
                structured.medication.recent_dose_change = (
                    recent_dose_change
                )

            if lab_date_enabled:

                collection_datetime = datetime.combine(
                    lab_collection_date,
                    datetime.min.time(),
                )

                for lab in structured.laboratory_results:
                    lab.collected_at = collection_datetime

            if heart_rate_enabled:

                if heart_rate <= 0:
                    raise ValueError(
                        "Heart rate must be greater than zero "
                        "when entered."
                    )

                structured.clinical_observations.heart_rate = float(
                    heart_rate
                )

            structured.clinical_observations.blood_pressure = (
                blood_pressure.strip() or None
            )

            structured.clinical_observations.ecg_findings = (
                ecg_findings.strip() or None
            )

            structured.clinical_observations.symptoms = symptoms

            if symptom_severity != "Not recorded":
                structured.clinical_observations.symptom_severity = (
                    symptom_severity
                )

            structured.clinical_observations.symptom_onset = (
                symptom_onset.strip() or None
            )

            structured.medical_history = (
                medical_history.strip() or None
            )

            # ------------------------------------------
            # SYNCHRONIZE OPTIONAL INFORMATION
            # ------------------------------------------

            result.update({
                "dosage_form": structured.medication.dosage_form,

                "treatment_start_date": (
                    structured.medication.treatment_start_date.isoformat(sep=" ")
                    if structured.medication.treatment_start_date
                    else None
                ),

                "missed_doses": structured.medication.missed_doses,

                "recent_dose_change": (
                    structured.medication.recent_dose_change
                ),

                "lab_collection_date": (
                    structured.laboratory_results[0].collected_at.isoformat(sep=" ")
                    if (
                        structured.laboratory_results
                        and structured.laboratory_results[0].collected_at
                    )
                    else None
                ),

                "heart_rate": structured.clinical_observations.heart_rate,
                "blood_pressure": structured.clinical_observations.blood_pressure,
                "ecg_findings": structured.clinical_observations.ecg_findings,
                "symptoms": structured.clinical_observations.symptoms,
                "symptom_severity": (
                    structured.clinical_observations.symptom_severity
                ),
                "symptom_onset": structured.clinical_observations.symptom_onset,
                "medical_history": structured.medical_history,

                "moderate_to_severe_hf": moderate_to_severe_hf,
                "hf_severity_choice": hf_severity_choice,
            })

            # ------------------------------------------
            # STORE PYTHON ASSESSMENT
            # ------------------------------------------

            structured_dict = asdict(structured)

            st.session_state.latest_assessment = result

            st.session_state.latest_structured_assessment = (
                structured_dict
            )

            st.session_state.assessment_issues = []

            st.session_state.assessment_history.insert(
                0,
                result,
            )

            # ------------------------------------------
            # GENERATE GROQ INTERPRETATION
            # ------------------------------------------

            try:

                with st.spinner(
                    "Python assessment completed. "
                    "Generating AI interpretation..."
                ):

                    ai_report = generate_ai_interpretation(
                        structured_assessment=structured_dict,
                        calculation_findings=result,
                    )

                st.session_state.ai_interpretation = ai_report

            except GroqServiceError as exc:

                # Keep Python results even if the AI service fails.
                log_technical_issue("AI interpretation", exc.developer_detail)
                st.session_state.ai_interpretation_error = str(exc)
                st.session_state.ai_unavailable = exc.not_configured
                st.session_state.ai_developer_detail = exc.developer_detail

            except Exception as exc:

                # Unexpected AI errors must not erase the assessment.
                logger.exception("Unexpected AI interpretation error")
                st.session_state.ai_interpretation_error = (
                    "The AI interpretation could not be generated right "
                    "now. Please try again later."
                )
                st.session_state.ai_developer_detail = (
                    f"{type(exc).__name__}: {exc}"
                )

            st.success(
                "Python assessment validation completed successfully."
            )

        except FormValidationError as exc:

            st.session_state.assessment_issues = exc.issues

            st.session_state.latest_assessment = None

            st.session_state.latest_structured_assessment = None

        except ValueError as exc:

            # A rule only the assessment service checks.
            st.session_state.assessment_issues = [
                explain_service_error(str(exc))
            ]

            st.session_state.latest_assessment = None

            st.session_state.latest_structured_assessment = None

        except (TypeError, AttributeError) as exc:

            # A programming error: log it, show a plain message.
            logger.exception("Unexpected error while building the assessment")
            st.session_state.assessment_issues = [
                explain_service_error(
                    "Something went wrong while processing the assessment. "
                    "Check the entries and try again."
                )
            ]

            st.session_state.latest_assessment = None

            st.session_state.latest_structured_assessment = None

            st.session_state.ai_interpretation = None

            st.session_state.ai_interpretation_error = None

    # ==================================================
    # DISPLAY ERRORS
    # ==================================================

    if st.session_state.assessment_issues:

        render_form_issues(st.session_state.assessment_issues)

    if st.session_state.assessment_checks:

        render_form_checks(st.session_state.assessment_checks)

    # ==================================================
    # DISPLAY RESULTS
    # ==================================================

    latest = st.session_state.latest_assessment

    if latest:

        st.divider()

        st.header("Assessment Results")

        st.caption(
            "These are data-validation, sample-timing, estimated "
            "renal-function, and educational PK calculation results. "
            "They are not a clinical diagnosis or treatment decision."
        )

        metric1, metric2, metric3 = st.columns(3)

        metric1.metric(
            "Normalized concentration",
            f"{latest['concentration_ng_ml']} ng/mL",
        )

        metric2.metric(
            "Hours since last dose",
            f"{latest['hours_since_last_dose']:.2f}",
        )

        metric3.metric(
            "Timing status",
            latest["timing_status"].replace("_", " ").title(),
        )

        if latest["timing_status"] == "too_early":

            st.error(latest["timing_message"])

        elif latest["timing_status"] == "preferred_window":

            st.info(
                latest["timing_message"]
                + " This is a timing result only, "
                + "not clinical clearance."
            )

        else:

            st.warning(latest["timing_message"])

        # --------------------------------------------------
        # ESTIMATED RENAL FUNCTION
        # --------------------------------------------------

        st.divider()

        st.subheader("Estimated Renal Function")

        crcl_value = latest.get("estimated_crcl_ml_min")
        crcl_status = latest.get("crcl_status")
        crcl_message = latest.get("crcl_message")
        crcl_formula = latest.get("crcl_formula")

        if crcl_value is not None:

            crcl_col1, crcl_col2 = st.columns(2)

            crcl_col1.metric(
                "Estimated CrCl",
                display_pk_value(crcl_value, "mL/min"),
            )

            crcl_col2.metric(
                "Calculation status",
                crcl_status or "Calculated",
            )

            st.write(
                f"**Formula:** {crcl_formula or 'Cockcroft-Gault'}"
            )

            if crcl_message:
                st.info(crcl_message)

        else:

            st.info(
                "Estimated CrCl was not calculated. "
                "Patient weight, sex factor, and serum creatinine "
                "are required by the current calculation."
            )

            if crcl_status:
                st.write(f"**Status:** {crcl_status}")

            if crcl_message:
                st.write(crcl_message)

        st.warning(
            "CrCl is an estimated value calculated using the "
            "Cockcroft–Gault equation. The current prototype uses "
            "the entered weight directly. Weight selection, "
            "individual suitability, and clinical interpretation "
            "require qualified Pharmacy review. This value must "
            "not be used independently to select or change a dose."
        )

        # --------------------------------------------------
        # EDUCATIONAL PHARMACOKINETIC CALCULATIONS
        # --------------------------------------------------

        st.divider()

        st.header("Educational Pharmacokinetic Calculations")

        st.warning(
            "These PK calculations use educational equations "
            "that are pending independent Pharmacy and clinical "
            "review. Their outputs are not validated clinical "
            "parameters and must not be used to make dosing "
            "or treatment decisions."
        )

        st.write(
            "**Heart failure severity selected:** "
            f"{latest.get('hf_severity_choice', 'Not recorded / unknown')}"
        )

        pk_status = latest.get("pk_model_status")
        pk_message = latest.get("pk_model_message")

        if pk_status:
            st.caption(
                f"Overall PK model status: "
                f"{pk_status.replace('_', ' ').title()}"
            )

        if pk_message:
            st.info(pk_message)

        # Digoxin clearance
        st.subheader("1. Digoxin Clearance")

        cl_col1, cl_col2 = st.columns(2)

        with cl_col1:

            cl_ml_min = latest.get("digoxin_clearance_ml_min")

            st.metric(
                "Digoxin clearance",
                display_pk_value(cl_ml_min, "mL/min"),
            )

        with cl_col2:

            cl_l_hour = latest.get("digoxin_clearance_l_hour")

            st.metric(
                "Digoxin clearance",
                display_pk_value(cl_l_hour, "L/hour"),
            )

        cl_status = latest.get("clearance_status")
        cl_formula = latest.get("clearance_formula")
        cl_message = latest.get("clearance_message")

        if cl_status:
            st.caption(
                f"Status: {cl_status.replace('_', ' ').title()}"
            )

        if cl_formula:
            st.caption(f"Formula: {cl_formula}")

        non_renal_cl = latest.get("non_renal_clearance_ml_min")

        if non_renal_cl is not None:
            st.write(
                "**Non-renal clearance value used:** "
                f"{display_pk_value(non_renal_cl, 'mL/min')}"
            )

        if cl_message:
            st.info(cl_message)

        # Volume of distribution
        st.subheader("2. Volume of Distribution")

        vd_value = latest.get("volume_distribution_l")

        st.metric(
            "Estimated educational Vd",
            display_pk_value(vd_value, "L"),
        )

        vd_status = latest.get("volume_distribution_status")
        vd_formula = latest.get("volume_distribution_formula")
        vd_message = latest.get("volume_distribution_message")

        if vd_status:
            st.caption(
                f"Status: {vd_status.replace('_', ' ').title()}"
            )

        if vd_formula:
            st.caption(f"Formula: {vd_formula}")

        if vd_message:
            st.info(vd_message)

        # Elimination rate constant
        st.subheader("3. Elimination Rate Constant")

        elimination_rate = latest.get(
            "elimination_rate_constant_per_hour"
        )

        st.metric(
            "Elimination rate constant (k)",
            display_pk_value(elimination_rate, "h⁻¹", 4),
        )

        # Half-life
        st.subheader("4. Elimination Half-Life")

        half_life = latest.get("half_life_hours")

        st.metric(
            "Estimated educational half-life",
            display_pk_value(half_life, "hours"),
        )

        st.caption(
            "The elimination rate constant and half-life are "
            "calculated only when the required clearance and "
            "volume-of-distribution values are available."
        )

        with st.expander("View PK calculation inputs and statuses"):

            pk_details = {
                "Estimated CrCl (mL/min)": crcl_value,
                "Heart failure severity input": moderate_to_severe_hf
                if False else latest.get("moderate_to_severe_hf"),
                "Non-renal clearance (mL/min)": non_renal_cl,
                "Digoxin clearance (mL/min)": cl_ml_min,
                "Digoxin clearance (L/hour)": cl_l_hour,
                "Clearance formula": cl_formula,
                "Clearance status": cl_status,
                "Volume of distribution (L)": vd_value,
                "Volume of distribution formula": vd_formula,
                "Volume of distribution status": vd_status,
                "Elimination rate constant (h^-1)": elimination_rate,
                "Half-life (hours)": half_life,
                "Overall PK model status": pk_status,
                "Overall PK model message": pk_message,
            }

            st.json(pk_details)

        # --------------------------------------------------
        # GROQ AI INTERPRETATION
        # --------------------------------------------------

        st.divider()

        st.header("AI-Assisted Assessment Interpretation")

        st.caption(
            "Generated by Groq using the structured assessment "
            "and Python calculation findings."
        )

        st.warning(
            "AI-generated educational explanation only. "
            "It is not a diagnosis, toxicity confirmation, "
            "treatment order, or dose recommendation. "
            "All findings require qualified clinical review."
        )

        if st.session_state.ai_interpretation:

            st.markdown(
                st.session_state.ai_interpretation
            )

        elif st.session_state.ai_unavailable:

            st.info(
                "AI interpretation is not available in this setup. "
                "All calculated results above are complete and are "
                "included in the downloadable report."
            )

            render_developer_detail(st.session_state.ai_developer_detail)

        elif st.session_state.ai_interpretation_error:

            st.warning(
                st.session_state.ai_interpretation_error
                + " Your calculated results above are complete and saved."
            )

            render_developer_detail(st.session_state.ai_developer_detail)

        else:

            st.info(
                "No AI interpretation is available for this assessment."
            )

        # --------------------------------------------------
        # RECORDED ASSESSMENT INFORMATION
        # --------------------------------------------------

        st.subheader("Recorded Assessment Information")

        with st.expander("View medication and patient information"):

            st.write({
                "Patient ID": latest["patient_id"],
                "Age": latest["age_years"],
                "Weight (kg)": latest.get("weight_kg"),
                "Sex for Cockcroft-Gault calculation":
                    latest.get("sex_for_cockcroft_gault"),
                "Indication": latest["indication"],
                "Route": latest["route"],
                "Heart failure severity":
                    latest.get("hf_severity_choice"),
                "Entered dose": (
                    latest["dose_input"]
                    + " "
                    + latest["dose_unit_input"]
                ),
                "Frequency": latest["frequency"],
                "Dosage form": latest["dosage_form"],
            })

        with st.expander("View laboratory and clinical context"):

            st.write({
                "Potassium": latest["potassium"],
                "Magnesium": latest["magnesium"],
                "Serum creatinine": latest["creatinine"],
                "Creatinine unit": latest.get("creatinine_unit_input"),
                "Calcium": latest["calcium"],
                "Symptoms": latest["symptoms"],
                "Other medications": latest["other_medications"],
            })

        with st.expander("View complete structured assessment"):

            st.json(
                st.session_state.latest_structured_assessment
            )

        # --------------------------------------------------
        # FORMATTED REPORT (PDF / HTML)
        # --------------------------------------------------

        st.divider()

        st.header("Assessment Report")

        st.caption(
            "Includes the results, the decision rules applied, the "
            "provisional reference range, the CrCl calculation and the "
            "AI-assisted interpretation."
        )

        report_document = build_result_report(
            latest,
            ai_interpretation=st.session_state.ai_interpretation,
            ai_error=st.session_state.ai_interpretation_error,
            generated_at=datetime.now(APP_TIMEZONE),
        )

        report_html = render_html(report_document)

        pdf_col, html_col = st.columns(2)

        with pdf_col:

            try:
                report_pdf = render_pdf(report_document)
            except Exception as exc:
                logger.exception("PDF report rendering failed")
                st.error(
                    "The PDF could not be created. Use the HTML download, "
                    "which contains the same report."
                )
                render_developer_detail(f"{type(exc).__name__}: {exc}")
            else:
                st.download_button(
                    "Download Report (PDF)",
                    data=report_pdf,
                    file_name=f"{latest['patient_id']}_tdm_report.pdf",
                    mime="application/pdf",
                    type="primary",
                    width="stretch",
                    on_click="ignore",
                )

        with html_col:

            st.download_button(
                "Download Report (HTML)",
                help="Opens in any web browser and prints cleanly.",
                data=report_html.encode("utf-8"),
                file_name=f"{latest['patient_id']}_tdm_report.html",
                mime="text/html",
                width="stretch",
                on_click="ignore",
            )

        with st.expander("Preview report", expanded=False):

            components.html(report_html, height=900, scrolling=True)

        # --------------------------------------------------
        # DOWNLOAD TEXT REPORT
        # --------------------------------------------------

        report = format_digoxin_report(latest)

        st.download_button(
            "Download Assessment Report (.txt)",
            data=report.encode("utf-8"),
            file_name=(
                f"{latest['patient_id']}_digoxin_assessment.txt"
            ),
            mime="text/plain",
            width="stretch",
            on_click="ignore",
        )

        # --------------------------------------------------
        # DOWNLOAD AI INTERPRETATION
        # --------------------------------------------------

        if st.session_state.ai_interpretation:

            st.download_button(
                "Download AI Interpretation (.txt)",
                data=st.session_state.ai_interpretation.encode("utf-8"),
                file_name=(
                    f"{latest['patient_id']}_ai_interpretation.txt"
                ),
                mime="text/plain",
                width="stretch",
                on_click="ignore",
            )

        # --------------------------------------------------
        # DOWNLOAD STRUCTURED JSON
        # --------------------------------------------------

        structured_json = json.dumps(
            st.session_state.latest_structured_assessment,
            indent=4,
            default=datetime_json_serializer,
        )

        st.download_button(
            "Download Structured Assessment (.json)",
            data=structured_json.encode("utf-8"),
            file_name=(
                f"{latest['patient_id']}_structured_assessment.json"
            ),
            mime="application/json",
            width="stretch",
            on_click="ignore",
        )


# ==================================================
# 6. HISTORY AND DOWNLOADS
# ==================================================

def render_history():

    st.title("Assessment History")

    st.caption(
        "Records are stored only during the current browser session."
    )

    history = st.session_state.assessment_history

    if not history:

        st.info(
            "No assessments have been submitted in this session yet."
        )

        return

    display_columns = [
        "patient_id",
        "age_years",
        "concentration_ng_ml",
        "hours_since_last_dose",
        "timing_status",
        "created_at_utc",
    ]

    frame = pd.DataFrame(history)

    st.dataframe(
        frame[display_columns],
        width="stretch",
        hide_index=True,
    )

    csv_data = frame[display_columns].to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        "Download History (.csv)",
        data=csv_data,
        file_name="tdm_helper_assessment_history.csv",
        mime="text/csv",
        width="stretch",
        on_click="ignore",
    )

    if st.button("Clear Current Session History"):

        st.session_state.assessment_history = []

        st.session_state.latest_assessment = None

        st.session_state.latest_structured_assessment = None

        st.session_state.assessment_issues = []
        st.session_state.assessment_checks = []

        st.session_state.ai_unavailable = False

        st.session_state.ai_developer_detail = None

        st.session_state.ai_interpretation = None

        st.session_state.ai_interpretation_error = None

        st.rerun()


# ==================================================
# 7. SCOPE AND REFERENCES
# ==================================================

def render_scope():

    st.title("Scope, Safety and References")

    st.subheader("Current Supported Scope")

    st.write(
        "Adults aged 18 or older, chronic oral Digoxin therapy, "
        "HFrEF indication, and fictional demonstration data only."
    )

    st.subheader("Current Functionality")

    st.markdown(
        """
        - Patient and medication data collection.
        - Supported concentration unit normalization.
        - Sample timing validation.
        - Estimated creatinine clearance using Cockcroft–Gault.
        - Educational Digoxin clearance calculation.
        - Educational volume-of-distribution calculation.
        - Educational elimination rate constant and half-life.
        - Structured assessment data.
        - AI-assisted explanation of supplied assessment findings.
        - Assessment report generation.
        """
    )

    st.subheader("Not Implemented")

    st.markdown(
        """
        - Automated drug-interaction checking.
        - Pharmacy-approved clinical concentration interpretation.
        - Patient-specific dose recommendation.
        - Automated toxicity diagnosis.
        - Automated treatment or prescribing decisions.
        """
    )

    st.subheader("Clinical Approval Status")

    st.warning(
        "The CrCl calculation is an educational estimate. "
        "The current implementation uses entered body weight "
        "directly and has not been clinically validated. "
        "The additional Digoxin PK equations are also educational "
        "and pending independent Pharmacy and clinical review. "
        "No calculated value should be used independently to "
        "select, change, hold, or restart a Digoxin dose. "
        "This prototype must not be used to guide real patient treatment."
    )

    st.subheader("AI Interpretation Limitations")

    st.warning(
        "The Groq API generates explanatory text from supplied "
        "assessment information. Its output may be incomplete or "
        "incorrect. It does not diagnose toxicity, confirm safety, "
        "prescribe treatment, or recommend a patient-specific dose. "
        "Only fictional or appropriately de-identified data should "
        "be used with the external AI service."
    )

    st.subheader("Current Exclusions")

    st.markdown(
        """
        - Paediatric patients and pregnancy.
        - Dialysis or unstable kidney function.
        - Suspected acute overdose.
        - Automated dose calculation or prescribing.
        - Automatic drug-interaction decisions.
        """
    )

    st.subheader("References for Pharmacy Review")

    st.markdown(
        """
        - [NHS Specialist Pharmacy Service — Digoxin monitoring]
          (https://sps.nhs.uk/monitorings/digoxin-monitoring/)

        - [2022 AHA/ACC/HFSA Heart Failure Guideline]
          (https://professional.heart.org/en/science-news/2022-guideline-for-the-management-of-heart-failure/)

        - [DailyMed — Digoxin prescribing information]
          (https://dailymed.nlm.nih.gov/dailymed/)

        - [Andrews et al. (2023) — Digoxin toxicity]
          (https://pmc.ncbi.nlm.nih.gov/articles/PMC10599802/)
        """
    )

    st.caption(
        "Educational prototype. Clinical rules require review."
    )


# ==================================================
# 8. SIDEBAR NAVIGATION
# ==================================================

with st.sidebar:

    st.title("💊 TDM Helper")

    page = st.radio(
        "Navigation",
        [
            "Home",
            "Patient Assessment",
            "History & Downloads",
            "Scope & References",
        ],
    )

    st.divider()

    st.caption(
        "Educational prototype | Fictional data only"
    )


# ==================================================
# 9. PAGE ROUTING
# ==================================================

if page == "Home":

    render_home()

elif page == "Patient Assessment":

    render_assessment()

elif page == "History & Downloads":

    render_history()

else:

    render_scope()
