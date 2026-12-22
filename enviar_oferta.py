import re
import time
import urllib.parse
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

WEBHOOK_URL = "http://localhost:5678/webhook/evaluar-oferta"

# Todas las búsquedas a recorrer en una corrida (comentá con # las que no quieras)
BUSQUEDAS = [
    # --- Perfil Full Stack / Web ---
    "junior full stack",
    "full stack trainee",
    "react junior",
    "javascript junior",
    "frontend junior",
    "desarrollador web junior",
    "desarrollador software junior",
    # --- Perfil Backend / Python / Automatización / IA / Datos ---
    "python junior",
    "backend junior",
    "automatizacion n8n",
    "AI automation",
    "AI engineer junior",
    "desarrollador SQL",
    "analista de sistemas junior",
    "analista programador junior",
    # --- Oportunidades Trainee / Pasantías ---
    "programador trainee",
    "pasante sistemas",
    # --- Opcionales (descomentá si querés sumarlas) ---
    # "kotlin junior",
    # "desarrollador C junior",
    # "soporte tecnico IT",
]

UBICACION = "Argentina"
VENTANA_TIEMPO = "r604800"     # r86400 = últimas 24 h | r604800 = 7 días | r2592000 = 30 días
SOLO_REMOTO = False            # True si querés filtrar únicamente puestos remotos (f_WT=2)

MAX_OFERTAS_POR_BUSQUEDA = 5   # Ofertas NUEVAS por cada término de búsqueda
MAX_TOTAL_POR_CORRIDA = 40     # Tope global para cuidar la cuota de Gemini (None = sin tope)
MAX_SCROLLS = 6                # Veces que baja en LinkedIn buscando avisos no vistos
PAUSA_ENTRE_OFERTAS = 10       # Segundos entre envíos a n8n

VISTOS_FILE = Path(__file__).resolve().parent / "vistos.txt"


def normalizar_clave(url: str) -> str:
    """Extrae el ID numérico del aviso para evitar duplicados entre ar.linkedin y www.linkedin."""
    match = re.search(r"/jobs/view/(?:.*?-)?(\d{7,})(?:[/?#]|$)", url)
    if match:
        return match.group(1)
    return url.split("?")[0].rstrip("/")


def cargar_vistos() -> set[str]:
    if not VISTOS_FILE.exists():
        return set()
    claves = set()
    for linea in VISTOS_FILE.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea:
            claves.add(normalizar_clave(linea))
    return claves


def guardar_visto(url: str) -> None:
    with VISTOS_FILE.open("a", encoding="utf-8") as f:
        f.write(url.strip() + "\n")


def construir_url_busqueda(query: str, location: str) -> str:
    params = {
        "keywords": query,
        "location": location,
        "f_TPR": VENTANA_TIEMPO,
    }
    if SOLO_REMOTO:
        params["f_WT"] = "2"
    return f"https://www.linkedin.com/jobs/search/?{urllib.parse.urlencode(params)}"


def obtener_links_busqueda(
    page, query: str, location: str, limite: int, vistos: set[str]
) -> list[str]:
    url_busqueda = construir_url_busqueda(query, location)
    print(f"\n=== Buscando '{query}' ===\n{url_busqueda}")

    try:
        page.goto(url_busqueda, wait_until="domcontentloaded", timeout=30000)
    except Exception as e:
        print(f"  -> Error cargando la búsqueda '{query}': {e}")
        return []

    page.wait_for_timeout(3000)

    links_nuevos = []
    claves_locales = set()

    for _ in range(MAX_SCROLLS):
        hrefs = page.evaluate("""
            () => Array.from(document.querySelectorAll('a[href*="/jobs/view/"]'))
                .map(a => a.href)
        """)

        for href in hrefs:
            base = href.split("?")[0].rstrip("/")
            if "/jobs/view/" not in base:
                continue
            clave = normalizar_clave(base)
            if clave in vistos or clave in claves_locales:
                continue
            claves_locales.add(clave)
            links_nuevos.append(base)
            if len(links_nuevos) >= limite:
                return links_nuevos

        page.mouse.wheel(0, 2500)
        page.wait_for_timeout(2000)
        btn_mas = page.locator("button.infinite-scroller__show-more-button")
        if btn_mas.count() > 0 and btn_mas.first.is_visible():
            try:
                btn_mas.first.click()
                page.wait_for_timeout(2000)
            except Exception:
                pass

    return links_nuevos


def extraer_y_enviar(page, url: str) -> bool:
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(2000)
    except Exception as e:
        print(f"  -> Error abriendo la oferta: {e}")
        return False

    titulo = page.evaluate("""
        () => {
            const el = document.querySelector('h1.top-card-layout__title') || document.querySelector('h1');
            return el ? el.innerText.trim() : '';
        }
    """) or page.title().strip()

    empresa = page.evaluate("""
        () => {
            const el = document.querySelector('a.topcard__org-name-link') || document.querySelector('span.topcard__flavor');
            return el ? el.innerText.trim() : '';
        }
    """) or "A confirmar (ver descripción)"

    descripcion = page.evaluate("() => document.body.innerText").strip()[:6000]

    payload = {
        "titulo": titulo,
        "empresa": empresa,
        "descripcion": descripcion,
        "link": url,
    }

    try:
        resp = requests.post(WEBHOOK_URL, json=payload, timeout=60)
        print(f"  -> HTTP {resp.status_code} | {empresa} — {titulo[:55]}")
        return resp.ok
    except requests.exceptions.RequestException as e:
        print(f"  -> Error enviando a n8n: {e}")
        return False


def main():
    vistos = cargar_vistos()
    print(f"Ofertas ya registradas en {VISTOS_FILE.name}: {len(vistos)}")

    total_enviadas = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1366, "height": 900})
        page = context.new_page()

        try:
            for query in BUSQUEDAS:
                if MAX_TOTAL_POR_CORRIDA and total_enviadas >= MAX_TOTAL_POR_CORRIDA:
                    print(f"\nSe alcanzó el tope de {MAX_TOTAL_POR_CORRIDA} ofertas por corrida.")
                    break

                restantes = (
                    MAX_TOTAL_POR_CORRIDA - total_enviadas
                    if MAX_TOTAL_POR_CORRIDA
                    else MAX_OFERTAS_POR_BUSQUEDA
                )
                limite_actual = min(MAX_OFERTAS_POR_BUSQUEDA, restantes)

                links = obtener_links_busqueda(
                    page, query, UBICACION, limite_actual, vistos
                )
                print(f"  -> {len(links)} ofertas NUEVAS para '{query}'.")

                for i, url in enumerate(links, start=1):
                    print(f"\n[{i}/{len(links)}] ({total_enviadas + 1} total) {url}")
                    ok = extraer_y_enviar(page, url)
                    if ok:
                        guardar_visto(url)
                        vistos.add(normalizar_clave(url))
                        total_enviadas += 1
                    time.sleep(PAUSA_ENTRE_OFERTAS)

                time.sleep(3)
        except KeyboardInterrupt:
            print("\nCorrida interrumpida manualmente (Ctrl+C). Lo ya enviado quedó guardado en vistos.txt.")
        finally:
            browser.close()

    print(
        f"\nListo. Se enviaron {total_enviadas} ofertas nuevas. "
        "Revisá Executions en n8n y tu Google Sheet."
    )


if __name__ == "__main__":
    main()