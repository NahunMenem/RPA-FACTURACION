# RPA Facturacion ARCA

Bot en Python para leer facturas pendientes desde Google Sheets y cargarlas en ARCA/AFIP con Selenium.

## Requisitos

- Python 3.11+ recomendado
- Google Chrome instalado
- Credenciales validas de ARCA/AFIP
- Una Service Account de Google con acceso al spreadsheet

## Instalacion

```bash
pip install -r requirements.txt
```

## Configuracion

1. Crear un archivo `.env` a partir de `.env.example`.
2. Completar las variables con tus datos locales.
3. Guardar el JSON de la Service Account como `credentials.json`.
4. Compartir tu Google Sheet con el email de esa Service Account.

## Ejecucion

```bash
python main.py
```

## Archivos sensibles excluidos del repo

El repositorio no incluye:

- `.env`
- `credentials.json`
- logs de `ejecuciones/`
- screenshots generados durante errores o modo demo
