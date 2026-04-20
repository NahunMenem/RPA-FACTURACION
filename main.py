"""
main.py
Orquestador del bot RPA de facturacion ARCA.

Uso:
    python main.py

Flujo:
    1. Lee el Google Sheet y obtiene filas con Monto + Descripcion sin "facturado"
    2. Abre Chrome y hace login en ARCA
    3. Por cada fila emite una Factura C
    4. Marca la fila como "facturado" en el sheet
"""

import sys
import os
import datetime
from sheets_client import get_pending_invoices, mark_as_invoiced
from arca_bot import ArcaBot


class _Tee:
    """Escribe en stdout Y en un archivo de log, prefijando timestamp en cada linea."""
    def __init__(self, archivo):
        self._archivo = archivo
        self._stdout  = sys.stdout
        self._nueva_linea = True   # rastrear si estamos al inicio de una linea

    def write(self, msg):
        if not msg:
            return
        salida_consola = msg
        salida_archivo = ""
        for char in msg:
            if self._nueva_linea and char != "\n":
                ts = datetime.datetime.now().strftime("[%Y-%m-%d %H:%M:%S] ")
                salida_archivo += ts
                self._nueva_linea = False
            salida_archivo += char
            if char == "\n":
                self._nueva_linea = True
        self._stdout.write(salida_consola)
        self._archivo.write(salida_archivo)

    def flush(self):
        self._stdout.flush()
        self._archivo.flush()


def _abrir_log():
    carpeta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ejecuciones")
    os.makedirs(carpeta, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    ruta = os.path.join(carpeta, f"ejecucion_{timestamp}.txt")
    archivo = open(ruta, "w", encoding="utf-8")
    sys.stdout = _Tee(archivo)
    return archivo, ruta


def main():
    # ── Log de ejecucion ──────────────────────────────────────────────────────
    _log_file, _log_ruta = _abrir_log()

    # ── 1. Leer facturas pendientes del Sheet ─────────────────────────────────
    print("=" * 55)
    print("  BOT RPA - FACTURACION ARCA")
    print("=" * 55)

    print("\n[1] Leyendo Google Sheet...")
    try:
        pendientes = get_pending_invoices()
    except Exception as e:
        print(f"ERROR al leer el sheet: {e}")
        print("Verificar SHEET_ID, SHEET_NAME y el archivo credentials.json")
        sys.exit(1)

    if not pendientes:
        print("No hay facturas pendientes. Nada que hacer.")
        return

    print(f"  -> {len(pendientes)} factura(s) pendiente(s) encontrada(s)")
    for p in pendientes:
        doc = f" | Doc: {p['receptor_doc']}" if p.get("receptor_doc") else ""
        print(f"     Fila {p['row']}: ${p['monto']} | {p['descripcion']}{doc}")

    # ── 2. Iniciar el bot ─────────────────────────────────────────────────────
    # ── Modo demo: muestra el formulario completo pero NO confirma ────────────
    # Cambiar demo=False cuando quieras emitir facturas reales
    MODO_DEMO = True

    if MODO_DEMO:
        print("\n  *** MODO DEMO - Las facturas NO se van a confirmar ***")

    print("\n[2] Iniciando Chrome y haciendo login en ARCA...")
    bot = ArcaBot(headless=False, demo=MODO_DEMO)
    try:
        bot.start()
    except Exception as e:
        import traceback; traceback.print_exc()
        sys.exit(1)

    # ── 3. Emitir cada factura ────────────────────────────────────────────────
    print(f"\n[3] Emitiendo {len(pendientes)} factura(s)...\n")
    exitosas = 0
    fallidas  = 0

    for item in pendientes:
        fila = item["row"]
        monto = item["monto"]
        descripcion = item["descripcion"]

        receptor_doc = item.get("receptor_doc", "")
        print(f"--- Fila {fila}: ${monto} | {descripcion} ---")
        exito = bot.emitir_factura(monto=monto, descripcion=descripcion, receptor_doc=receptor_doc)

        if exito:
            # ── 4. Marcar como facturado en el Sheet ──────────────────────
            try:
                mark_as_invoiced(fila)
                accion = "mostrada (DEMO)" if MODO_DEMO else "emitida"
                print(f"  -> Fila {fila} marcada como 'facturado' en el sheet ({accion})")
                exitosas += 1
            except Exception as e:
                print(f"  ADVERTENCIA: No se pudo marcar en el sheet: {e}")
                exitosas += 1
        else:
            print(f"  FALLO: No se emitio la factura de la fila {fila}. Continua con la siguiente.")
            fallidas += 1

        print()

    # ── Resumen ───────────────────────────────────────────────────────────────
    modo_txt = "DEMO (sin confirmar)" if MODO_DEMO else "REAL (emitidas)"
    print("=" * 55)
    print(f"  RESUMEN [{modo_txt}]")
    print(f"  Procesadas: {exitosas} | Fallidas: {fallidas}")
    print("=" * 55)

    bot.stop()

    # ── Cerrar log ────────────────────────────────────────────────────────────
    sys.stdout = _log_file._stdout   # restaurar stdout original
    _log_file.close()
    print(f"\nLog guardado en: {_log_ruta}")


if __name__ == "__main__":
    main()
