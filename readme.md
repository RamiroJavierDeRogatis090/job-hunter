# Job Hunter Automation

Pipeline automatizado para buscar ofertas laborales en LinkedIn, evaluar su afinidad contra un CV usando IA y guardar los mejores resultados en Google Sheets.

## Cómo funciona

```text
LinkedIn (búsquedas múltiples)
        │
        ▼
enviar_oferta.py (Python + Playwright)
        │  POST /webhook/evaluar-oferta
        ▼
n8n (Basic LLM Chain + Google Gemini API)
        │  Limpieza JSON + filtro (match_score >= 70)
        ▼
Google Sheets (Tracker de Postulaciones)
```

![Workflow en n8n](./capturas/workflow-hunter.png)

*(Si subís la imagen suelta en la raíz del repo, cambiá la ruta por `./workflow-hunter.png`.)*

## Qué incluye

- **`enviar_oferta.py`**: recorre varias búsquedas en LinkedIn, filtra duplicados usando `vistos.txt` (por ID numérico del aviso), extrae título, empresa y descripción, y envía cada oferta al webhook de n8n respetando pausas para no saturar cuotas.
- **`hunter_workflow.json`**: workflow de n8n listo para importar, con evaluación via Google Gemini API, parseo seguro de JSON (con fallback por regex), filtro por puntaje (`>= 70`) y carga automática en Google Sheets.

## Requisitos previos

- Python 3.10+
- Una instancia de [n8n](https://n8n.io/) corriendo (por ejemplo en Docker en `http://localhost:5678`)
- Una API Key de Google Gemini
- Una planilla de Google Sheets con las columnas en `Hoja 1`:
  `Fecha | Score | Titulo | Empresa | CV Recomendado | Motivo | Mensaje Reclutador | Link`

## Instalación y uso

1. Cloná este repositorio y entrá a la carpeta:

   ```bash
   git clone https://github.com/RamiroJavierDeRogatis090/job-hunter-automation.git
   cd job-hunter-automation
   ```

   *(Cambiá `job-hunter-automation` por el nombre del repo si usaste otro.)*

2. Creá el entorno virtual e instalá las dependencias:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   playwright install chromium
   ```

3. Configurá el workflow en n8n:

   - Importá `hunter_workflow.json`.
   - En **Google Gemini Chat Model**, cargá tus credenciales de la API.
   - En **Basic LLM Chain**, reemplazá el bloque `Mi CV` por tu perfil, stack y proyectos.
   - En **Append row in sheet**, conectá tu cuenta de Google Sheets y reemplazá `TU_GOOGLE_SHEET_ID` por el ID de tu planilla.
   - Publicá/activá el workflow.

4. Ejecutá el script:

   ```bash
   python enviar_oferta.py
   ```

   Las búsquedas, la ubicación, la ventana de tiempo y el tope de ofertas se configuran arriba en `enviar_oferta.py`. El archivo `vistos.txt` se crea solo al correrlo.

## Stack

- Python · Playwright · Requests
- n8n · JavaScript
- Google Gemini API
- Google Sheets API