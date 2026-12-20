# Sample laboratory reports (fictional)

Test files for **Patient Assessment → 4. Laboratory Information →
Fill from a laboratory report**. Every name, ID and result is invented. Reports 08–12 copy the *layout* common to
Pakistani labs (MR/lab numbers, Collected On/Reported On, grouped panels, H/L flags,
unit after the range), but use made-up lab names and no real branding.

Regenerate with `.venv/bin/python samples/make_sample_reports.py`.

| File | Read by | What it should do |
|---|---|---|
| `report_01_standard.pdf` | Local text | Fills all 5 values in default units, plus a sample time of 18/12/2026 18:30 |
| `report_02_alternative_units.pdf` | Local text | Fills µg/L, µmol/L and mg/dL units. Notes that potassium in mEq/L equals mmol/L |
| `report_03_edge_cases.pdf` | Local text | Skips the dose line, creatinine clearance and ionised calcium. Warns about digoxin in nmol/L and magnesium in mEq/L |
| `report_04_below_detection.pdf` | Local text | Does not fill digoxin `<0.2`, and warns. Fills potassium and creatinine |
| `report_05_screenshot.png` | Groq vision | Same content as report 01 |
| `report_06_phone_photo.jpg` | Groq vision | Report 02 as a tilted phone photo |
| `report_07_scanned_no_text.pdf` | Groq vision | Report 01 as a scan with no text layer |
| `report_08_pk_panels.pdf` | Local text | Pakistani panel layout: electrolytes, RFTs, special chemistry. Units come after the range. Fills all 5 values, with a 06:45 PM collection read as 18:45. Skips sodium, chloride, urea, eGFR and the BUN ratio |
| `report_09_pk_hospital_si.pdf` | Local text | Hospital layout with SI units (ug/L, umol/L). Uses total calcium and skips ionised calcium |
| `report_10_pk_collection_centre.pdf` | Local text | Digoxin 2.4 H. Skips the urine potassium and creatinine above the serum values |
| `report_11_pk_phone_photo.jpg` | Groq vision | Report 08 as a tilted phone photo |
| `report_12_pk_whatsapp_forward.jpg` | Groq vision | Report 09 downscaled and heavily compressed, like a WhatsApp forward |

Files 05–07, 11 and 12 need `GROQ_API_KEY` in `.streamlit/secrets.toml`. Without a key, the app says so.
