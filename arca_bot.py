"""
arca_bot.py
Automatiza el login en ARCA y la emision de Facturas C (monotributo)
usando Selenium con Chrome.
"""

import os
import time

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from dotenv import load_dotenv

load_dotenv()

URL_LOGIN = "https://auth.afip.gob.ar/contribuyente_/login.xhtml"
TIPO_FACTURA_C = "2"    # valor en el select del RCEL para Factura C
WAIT = 20               # segundos de espera maxima para elementos


class ArcaBot:
    def __init__(self, headless: bool = False, demo: bool = True):
        self.cuit     = os.getenv("ARCA_CUIT", "")
        self.password = os.getenv("ARCA_PASSWORD", "")
        self.pdv      = os.getenv("PUNTO_DE_VENTA", "2")
        self.concepto = os.getenv("CONCEPTO", "2")   # 1=Productos 2=Servicios 3=P+S
        self.headless = headless
        self.demo     = demo   # True = NO confirma, solo muestra el resumen
        self.driver: webdriver.Chrome

    # ── Ciclo de vida ─────────────────────────────────────────────────────────

    def start(self):
        """Inicia Chrome y hace login en ARCA."""
        options = webdriver.ChromeOptions()
        if self.headless:
            options.add_argument("--headless=new")
        options.add_argument("--start-maximized")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=options)
        self._login()

    def stop(self):
        """Cierra el navegador."""
        if self.driver:
            self.driver.quit()

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _wait_for(self, by, selector, timeout=WAIT):
        return WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located((by, selector))
        )

    def _click(self, by, selector, timeout=WAIT):
        el = WebDriverWait(self.driver, timeout).until(
            EC.element_to_be_clickable((by, selector))
        )
        el.click()
        return el

    def _select_by_value(self, by, selector, value):
        el = self._wait_for(by, selector)
        Select(el).select_by_value(value)

    def _select_by_text(self, by, selector, text):
        el = self._wait_for(by, selector)
        Select(el).select_by_visible_text(text)

    def _fill(self, by, selector, text):
        el = self._wait_for(by, selector)
        el.clear()
        el.send_keys(text)

    def _pause(self, seconds: float = 1):
        time.sleep(seconds)

    def _click_continuar(self):
        """Avanza al siguiente paso.
        Intenta submit del form; si no hay form, hace click nativo en el boton Continuar."""
        try:
            self.driver.execute_script("document.querySelector('form').submit();")
        except Exception:
            # No hay form — hacer click nativo en el boton
            btn = self.driver.find_element(By.XPATH, "//input[@value='Continuar >'] | //button[contains(text(),'Continuar')]")
            btn.click()
        # Esperar que la pagina cambie o cargue
        WebDriverWait(self.driver, WAIT).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

    # ── Login ─────────────────────────────────────────────────────────────────

    def _login(self):
        print("-> Abriendo ARCA / AFIP...")
        self.driver.get(URL_LOGIN)

        # Paso 1: CUIT
        self._fill(By.ID, "F1:username", self.cuit)
        self._click(By.ID, "F1:btnSiguiente")

        # Paso 2: Clave Fiscal
        self._fill(By.ID, "F1:password", self.password)
        self._click(By.ID, "F1:btnIngresar")

        # Esperar que salga de la pagina de login (redirige al portal)
        WebDriverWait(self.driver, WAIT).until(
            lambda d: "login.xhtml" not in d.current_url and "auth.afip" not in d.current_url
        )
        print("OK Login exitoso - URL:", self.driver.current_url)

    # ── Navegar a Comprobantes en Linea ───────────────────────────────────────

    def _ir_a_comprobantes(self):
        print("-> Navegando a Comprobantes en Linea...")

        # Volver al portal principal (tab original)
        self.driver.switch_to.window(self.driver.window_handles[0])
        self.driver.get("https://portalcf.cloud.afip.gob.ar/portal/app/")
        # Esperar que cargue la card en vez de sleep fijo
        self._wait_for(By.XPATH, "//a[contains(@class,'full-width') and .//h3[contains(text(),'omprobantes')]]")

        # Click en la card "Comprobantes en Linea" — abre nueva tab
        tabs_antes = len(self.driver.window_handles)
        link = self.driver.find_element(
            By.XPATH,
            "//a[contains(@class,'full-width') and .//h3[contains(text(),'omprobantes')]]"
        )
        link.click()

        # Esperar que aparezca la nueva tab en vez de sleep fijo
        WebDriverWait(self.driver, WAIT).until(
            lambda d: len(d.window_handles) > tabs_antes
        )
        self.driver.switch_to.window(self.driver.window_handles[-1])
        WebDriverWait(self.driver, WAIT).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

        print("  URL RCEL:", self.driver.current_url)

        # Pantalla "Seleccione la Empresa a representar" -> click en el boton con el nombre
        try:
            btn = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, "//input[contains(@class,'btn_empresa')]"))
            )
            print("  -> Seleccionando empresa:", btn.get_attribute("value"))
            btn.click()
            # Esperar que desaparezca la pantalla de empresa
            WebDriverWait(self.driver, WAIT).until(
                lambda d: d.execute_script("return document.readyState") == "complete"
            )
        except TimeoutException:
            pass

    # ── Emision de Factura C ──────────────────────────────────────────────────

    def emitir_factura(self, monto: str, descripcion: str, receptor_doc: str = "") -> bool:
        """
        Emite una Factura C.
        Retorna True si se confirmo correctamente, False si hubo error.
        """
        try:
            # Solo navegar a RCEL la primera vez; despues ya estamos en la pagina correcta
            if not getattr(self, "_rcel_ready", False):
                self._ir_a_comprobantes()
            self._click_generar()
            self._paso1_pdv_y_tipo()
            self._paso2_concepto()
            self._paso3_receptor(receptor_doc)
            self._paso4_detalle(monto, descripcion)
            self._confirmar()
            return True
        except Exception as e:
            print(f"  ERROR: {e}")
            # Si hay una alerta del browser abierta, cerrarla para no bloquear la siguiente factura
            try:
                alert = self.driver.switch_to.alert
                print(f"  Alerta cerrada: {alert.text[:80]}")
                alert.dismiss()
            except Exception:
                pass
            try:
                self.driver.save_screenshot(f"error_{int(time.time())}.png")
                print("  Screenshot guardado para diagnostico.")
            except Exception:
                pass
            self._rcel_ready = False   # forzar re-navegacion en el siguiente intento
            return False

    def _click_generar(self):
        self._click(By.ID, "btn_gen_cmp")
        # Esperar que el formulario del paso 1 este listo
        WebDriverWait(self.driver, WAIT).until(
            EC.presence_of_element_located((By.NAME, "puntoDeVenta"))
        )

    def _paso1_pdv_y_tipo(self):
        """Punto de venta y Tipo: Factura C."""
        print(f"  -> Seleccionando PDV...")
        self._select_by_value(By.NAME, "puntoDeVenta", self.pdv)

        print(f"  -> Esperando opciones de Tipo...")
        WebDriverWait(self.driver, WAIT).until(
            lambda d: len(Select(d.find_element(By.NAME, "universoComprobante")).options) > 1
        )
        print(f"  -> Seleccionando Factura C...")
        self._select_by_value(By.NAME, "universoComprobante", TIPO_FACTURA_C)

        print(f"  -> Haciendo clic en Continuar...")
        self._click_continuar()
        print(f"  -> Paso 1 OK")

    def _paso2_concepto(self):
        """Fecha, concepto y periodo del comprobante."""
        import datetime
        hoy = datetime.date.today()
        # Primer y ultimo dia del mes actual
        primer_dia = hoy.replace(day=1).strftime("%d/%m/%Y")
        import calendar
        ultimo_dia = hoy.replace(day=calendar.monthrange(hoy.year, hoy.month)[1]).strftime("%d/%m/%Y")

        print(f"  -> Concepto: Servicios | Periodo: {primer_dia} - {ultimo_dia}")

        # Concepto: usar valor directo (2=Servicios)
        self._select_by_value(By.NAME, "idConcepto", self.concepto)

        # Periodo facturado Desde / Hasta (requerido para servicios)
        campo_desde = self.driver.find_element(By.NAME, "periodoFacturadoDesde")
        campo_desde.clear()
        campo_desde.send_keys(primer_dia)

        campo_hasta = self.driver.find_element(By.NAME, "periodoFacturadoHasta")
        campo_hasta.clear()
        campo_hasta.send_keys(ultimo_dia)

        self._click_continuar()
        print("  -> Paso 2 OK")

    def _paso3_receptor(self, receptor_doc: str = ""):
        """
        Datos del receptor usando XPaths absolutos provistos por el usuario.
        Secuencia:
          1. Si hay receptor_doc (col D): seleccionar option[2] y llenar el campo
             Si no hay receptor_doc: seleccionar Consumidor Final (value='5')
          2. Marcar checkbox de condicion de venta (fila 8 = Contado)
          3. Click en Continuar (input[2] del form)
        """
        print("  -> Paso 3: Datos del receptor...")

        select_xpath = "/html/body/div[2]/form/div/div/table[1]/tbody/tr[1]/td/select"
        select_el = self._wait_for(By.XPATH, select_xpath)

        if receptor_doc:
            # Receptor con documento -> option[2] del select
            Select(select_el).select_by_index(1)
            # Esperar que el campo de doc aparezca (AJAX del select)
            input_xpath = "/html/body/div[2]/form/div/div/table[1]/tbody/tr[2]/td/input"
            campo = WebDriverWait(self.driver, WAIT).until(
                EC.visibility_of_element_located((By.XPATH, input_xpath))
            )
            campo.clear()
            campo.send_keys(receptor_doc)
            # Tab dispara el lookup de AFIP (autocompleta Razón Social y Domicilio)
            from selenium.webdriver.common.keys import Keys
            campo.send_keys(Keys.TAB)
            self._pause(1.5)  # espera el AJAX de busqueda del CUIT en AFIP
            print(f"  -> Receptor con doc: {receptor_doc}")
        else:
            # Sin receptor -> Consumidor Final (value='5')
            Select(select_el).select_by_value("5")
            print("  -> Receptor: Consumidor Final")

        # Marcar checkbox de condicion de venta (Contado)
        checkbox_xpath = "/html/body/div[2]/form/div/div/table[2]/tbody/tr[8]/th/input"
        self._click(By.XPATH, checkbox_xpath)

        # Click en Continuar
        continuar_xpath = "/html/body/div[2]/form/input[2]"
        self._click(By.XPATH, continuar_xpath)
        WebDriverWait(self.driver, WAIT).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        print("  -> Paso 3 OK")

    def _paso4_detalle(self, monto: str, descripcion: str):
        """
        Descripcion e importe usando XPaths absolutos provistos por el usuario.
        Secuencia:
          1. Llenar textarea de descripcion (columna B)
          2. Llenar input de importe (columna A)
          3. Click en Continuar (input[8] del form)
        """
        # Normalizar monto: acepta "1234", "1.234,56", "$1.234,56"
        monto_str = monto.replace("$", "").strip()
        if "." in monto_str and "," in monto_str:
            monto_str = monto_str.replace(".", "").replace(",", ".")
        elif "," in monto_str:
            monto_str = monto_str.replace(",", ".")

        print(f"  -> Paso 4: ${monto_str} | {descripcion}")

        # 1. Descripcion en el textarea
        textarea_xpath = "/html/body/div[2]/form/div[1]/div/table/tbody/tr[2]/td[2]/textarea"
        campo_desc = self._wait_for(By.XPATH, textarea_xpath)
        campo_desc.clear()
        campo_desc.send_keys(descripcion)

        # 2. Importe en el input
        importe_xpath = "/html/body/div[2]/form/div[1]/div/table/tbody/tr[2]/td[5]/input"
        campo_monto = self._wait_for(By.XPATH, importe_xpath)
        campo_monto.clear()
        campo_monto.send_keys(monto_str)

        # 3. Click en Continuar
        continuar_xpath = "/html/body/div[2]/form/input[8]"
        self._click(By.XPATH, continuar_xpath)
        WebDriverWait(self.driver, WAIT).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        print("  -> Paso 4 OK")

    def _confirmar(self):
        """
        Modo DEMO: muestra el resumen, toma screenshot y hace click en
                   'Generar Nuevo Comprobante' para volver al ciclo sin confirmar.
        Modo REAL: hace clic en Confirmar y verifica la emision.
        """
        if self.demo:
            # ── DEMO: mostrar resumen, NO emitir ──────────────────────────
            # El modal "¿Confirma la Operación?" aparece porque _paso4 hizo
            # click en "Confirmar Datos" como ultimo Continuar. Hay que cerrarlo
            # ANTES de poder interactuar con cualquier otra cosa en la pagina.
            print("  [DEMO] Resumen de factura en pantalla. NO se confirma.")
            screenshot = f"demo_factura_{int(time.time())}.png"
            self.driver.save_screenshot(screenshot)
            print(f"  [DEMO] Screenshot: {screenshot}")

            # Esperar y cerrar el modal (siempre aparece en este flujo)
            for intento in range(3):
                try:
                    btn_cancelar = WebDriverWait(self.driver, 8).until(
                        EC.presence_of_element_located((By.XPATH,
                            "/html/body/div[4]/div[3]/div/button[1]"
                        ))
                    )
                    self._pause(0.5)
                    try:
                        btn_cancelar.click()
                    except Exception:
                        self.driver.execute_script("arguments[0].click();", btn_cancelar)
                    print(f"  [DEMO] Modal cancelado (intento {intento+1}) - factura NO emitida.")
                    break
                except TimeoutException:
                    if intento == 0:
                        print("  [DEMO] Modal no detectado, continuando...")
                    break

            # Navegar directo al inicio de RCEL para limpiar cualquier estado residual
            self.driver.get("https://fe.afip.gob.ar/rcel/jsp/index_bis.jsp")
            WebDriverWait(self.driver, WAIT).until(
                lambda d: d.execute_script("return document.readyState") == "complete"
            )
            self._rcel_ready = False  # forzar re-seleccion de empresa en proximo ciclo
            print("  [DEMO] Listo para la siguiente factura.")
            return

        # ── REAL: confirmar la emision ─────────────────────────────────────
        print("  -> Confirmando...")
        for texto in ("Confirmar Datos", "Confirmar", "Emitir"):
            try:
                btn = self.driver.find_element(
                    By.XPATH,
                    f"//input[contains(@value,'{texto}')]",
                )
                btn.click()
                break
            except NoSuchElementException:
                continue

        self._pause(3)

        src = self.driver.page_source
        if any(kw in src for kw in ["Comprobante Nro", "generado exitosamente", "nroComprobante", "fue generado"]):
            print("  OK Factura C emitida correctamente")
            # Volver al ciclo para la siguiente factura
            volver_xpath = "/html/body/div[2]/form/div[5]/input[2]"
            try:
                btn = WebDriverWait(self.driver, WAIT).until(
                    EC.element_to_be_clickable((By.XPATH, volver_xpath))
                )
                btn.click()
                WebDriverWait(self.driver, WAIT).until(
                    lambda d: d.execute_script("return document.readyState") == "complete"
                )
                self._rcel_ready = True
            except Exception:
                self._rcel_ready = False
        else:
            raise RuntimeError(
                "No se pudo confirmar la emision. Revisar en ARCA o ver screenshot."
            )
