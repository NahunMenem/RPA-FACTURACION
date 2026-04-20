"""
sheets_client.py
Lee facturas pendientes desde Google Sheets y marca las procesadas.

Estructura esperada del Sheet:
  Columna A: Monto
  Columna B: Descripción
  Columna C: Estado (vacía = pendiente, "facturado" = ya procesada)
  Columna D: Documento del receptor (CUIT/DNI, opcional)
"""

import os
import gspread
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def get_sheet():
    """Autentica y devuelve la hoja de trabajo."""
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    credentials = Credentials.from_service_account_file(creds_file, scopes=SCOPES)
    client = gspread.authorize(credentials)
    sheet_id = os.getenv("SHEET_ID")
    sheet_name = os.getenv("SHEET_NAME", "Hoja1")
    spreadsheet = client.open_by_key(sheet_id)
    return spreadsheet.worksheet(sheet_name)


def get_pending_invoices():
    """
    Devuelve lista de dicts con las facturas pendientes (columna C vacía).
    Incluye el número de fila para poder actualizarla después.
    """
    sheet = get_sheet()
    all_rows = sheet.get_all_values()
    pending = []

    for i, row in enumerate(all_rows, start=1):
        # Saltar fila de encabezado si la primera celda no es numérica
        if i == 1 and not _is_numeric(row[0] if row else ""):
            continue

        monto = row[0].strip() if len(row) > 0 else ""
        descripcion = row[1].strip() if len(row) > 1 else ""
        estado = row[2].strip().lower() if len(row) > 2 else ""
        receptor_doc = row[3].strip() if len(row) > 3 else ""

        if monto and descripcion and estado != "facturado":
            pending.append({
                "row": i,
                "monto": monto,
                "descripcion": descripcion,
                "receptor_doc": receptor_doc,
            })

    return pending


def mark_as_invoiced(row_number: int):
    """Escribe 'facturado' en la columna C de la fila indicada."""
    sheet = get_sheet()
    # Columna C = columna 3
    sheet.update_cell(row_number, 3, "facturado")
    print(f"  ✓ Fila {row_number} marcada como 'facturado'")


def _is_numeric(value: str) -> bool:
    """Retorna True si el string puede interpretarse como número."""
    try:
        float(value.replace(",", ".").replace("$", "").strip())
        return True
    except ValueError:
        return False
