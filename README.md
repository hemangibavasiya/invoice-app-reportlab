# Trilok Precast Invoice Generator

A desktop GUI application for generating GST-compliant PDF invoices for Trilok Precast. Built with Tkinter, Jinja2, WeasyPrint, ReportLab, and PyPDF2. No internet required; all data and templates are local.

## Features

- Company details auto-filled from `data/config.json`
- Add unlimited invoice line items
- Invoice number auto-increments only after successful invoice generation (`data/counter.json`)
- Configurable CGST/SGST rates
- Amount-in-words (Indian format) via `num2words`
- Generates original, duplicate, and triplicate invoice copies in one PDF
- Pure Python stack, easy to package as Windows EXE

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```

## Build Windows `.exe`

```bash
pip install pyinstaller
pyinstaller main.py --onefile --noconsole --add-data "data;data"
```
The standalone EXE will appear in the `dist/` folder.

## Project Structure

```
invoice-app-reportlab/
├─ main.py
├─ requirements.txt
├─ README.md
├─ template.html
└─ data/
   ├─ config.json
   └─ counter.json
```

## Usage Flow

1. Launch the app (`python main.py` or run the EXE).
2. Fill invoice details and add line items.
3. Click "Generate PDF" to save the invoice.
4. Invoice number increases only after successful PDF generation.
5. Edit company/tax details in `data/config.json` as needed.

## Configuration

- **Company and tax details:** Edit `data/config.json`
- **Invoice number counter:** Managed in `data/counter.json` (auto-handled by app)

## Requirements

See `requirements.txt` for dependencies:
- reportlab
- num2words
- jinja2
- weasyprint
- PyPDF2

---

For any issues or suggestions, please contact the project

pyinstaller --onefile --noconsole --clean --icon="data/Triloklogo.ico" --add-data "template.html;." --add-data "data/config.json;data" invoice.py