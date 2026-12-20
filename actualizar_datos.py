import urllib.parse
from html.parser import HTMLParser
#!/usr/bin/env python3
"""Actualiza resultados y clasificaciones del Casademont Zaragoza."""
import os

import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone, timedelta
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

AQUI = Path(__file__).parent
DATOS = AQUI / "datos.json"
CLASIFICACION = AQUI / "clasificacion.json"
MANUAL = AQUI / "manual.json"

URL_ACB = "https://www.acb.com/es/liga/equipos/casademont-zaragoza-16/partidos"
URL_ACB_LIVE = "https://live.acb.com/es/partidos/casademont-zaragoza-vs-rio-breogan-105458/resumen"
URL_CLAS_ACB = "https://as.com/resultados/baloncesto/acb/2026_2027/clasificacion/"
URL_CLAS_ACB_ELPAIS = "https://elpais.com/deportes/resultados/baloncesto/acb/clasificacion/"
URL_LF = "https://www.feb.es/lfendesa/resultados.aspx"
URL_LF_FEB_2026 = (
    "https://www.feb.es/competiciones/"
    "resultados/lfendesa/4/2026"
)

URL_LF_ELPAIS = (
    "https://elpais.com/deportes/resultados/"
    "baloncesto/liga_femenina/2026_2027/"
    "calendario/"
)

URL_LF_AS = (
    "https://as.com/resultados/baloncesto/"
    "liga_femenina/"
)
URL_LF_ELPAIS = (
    "https://elpais.com/deportes/resultados/"
    "baloncesto/liga_femenina/2026_2027/calendario/"
)

URL_LF_FLASHSCORE = (
    "https://www.flashscore.es/baloncesto/"
    "espana/liga-femenina/resultados/"
)
URL_CLAS_LF = "https://www.feb.es/lfendesa/clasificacion.aspx"
URL_CLAS_EU = "https://www.fiba.basketball/es/events/euroleague-women-26-27/standings"
URL_PARTIDOS_EU = "https://www.fiba.basketball/es/events/euroleague-women-26-27/games"
URL_FLASH_ACB = "https://www.flashscore.es/baloncesto/espana/liga-endesa/"
URL_FLASH_LF = "https://www.flashscore.es/baloncesto/espana/liga-femenina/"
URL_FLASH_EU = "https://www.flashscore.es/baloncesto/europa/euroliga-femenina/"

EQ = "Casademont Zaragoza"


def descargar(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req, timeout=30) as respuesta:
        return respuesta.read().decode("utf-8", "replace")
def consultar_directo_sportsapi():
    key = os.environ.get("SPORTS_API_KEY")

    if not key:
        print("SPORTSAPI: falta SPORTS_API_KEY")
        return None

    url = "https://api.sportsapi.app/v2/livescores?sport=basketball"

    req = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + key,
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as respuesta:
            datos = json.loads(
                respuesta.read().decode("utf-8")
            )
    except Exception as e:
        print("SPORTSAPI ERROR:", repr(e))
        return None

    ids_casademont = {
        300284,  # Casademont Zaragoza
        300862,  # Casademont Zaragoza Femenino
    }

    eventos = datos.get("data", []) if isinstance(datos, dict) else []
    if not isinstance(eventos, list):
        return None
    for partido in eventos:
        if not isinstance(partido, dict):
            continue
        local = partido.get("home") or {}
        visitante = partido.get("away") or {}

        if (
            local.get("id") not in ids_casademont
            and visitante.get("id") not in ids_casademont
        ):
            continue

        marcador_local = (partido.get("homeScore") or {}).get("current")
        marcador_visitante = (partido.get("awayScore") or {}).get("current")

        if marcador_local is None or marcador_visitante is None:
            continue
        # Un evento finalizado no debe publicarse como marcador en directo.
        estado_api = str((partido.get("status") or {}).get("type", "")).lower() if isinstance(partido.get("status"), dict) else str(partido.get("status") or "").lower()
        if estado_api in ("finished", "final", "ended", "completed", "notstarted", "scheduled"):
            continue
        try:
            marca = int(partido.get("startTimestamp"))
            if marca > 10**12:
                marca //= 1000
            if abs(datetime.now(timezone.utc).timestamp() - marca) > 6 * 3600:
                continue
            if not (0 <= int(marcador_local) <= 250 and 0 <= int(marcador_visitante) <= 250):
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        resultado = {
            "estado": "directo",
            "equipo": "Casademont Zaragoza",
            "local": local.get("name"),
            "visitante": visitante.get("name"),
            "puntos_local": marcador_local,
            "puntos_visitante": marcador_visitante,
            "periodo": partido.get("period"),
            "reloj": partido.get("clock"),
            "id_partido": partido.get("id"),
            "fecha": marca,
            "competicion": partido.get("league", {}).get("name"),
            "fuente": "SportsAPI",
        }

        print("SPORTSAPI DIRECTO:", resultado)
        return resultado

    print("SPORTSAPI DIRECTO: no hay partido de Casademont")
    return None

def consultar_directo_sofascore():
    hoy = datetime.now(
        ZoneInfo("Europe/Madrid")
    ).strftime("%Y-%m-%d")

    url = (
        "https://www.sofascore.com/api/v1/"
        f"sport/basketball/scheduled-events/{hoy}"
    )

    try:
        respuesta = descargar(url)
        datos_sofascore = json.loads(respuesta)

        eventos = datos_sofascore.get("events", [])

        encontrados = []

        for evento in eventos:
            local = (
                evento.get("homeTeam", {})
                .get("name", "")
            )

            visitante = (
                evento.get("awayTeam", {})
                .get("name", "")
            )

            nombres = (
                f"{local} {visitante}"
            ).lower()

            if not any(
                nombre in nombres
                for nombre in (
                    "casademont",
                    "zaragoza",
                    "stadium casablanca"
                )
            ):
                continue

            estado = evento.get(
                "status", {}
            )

            marcador_local = evento.get(
                "homeScore", {}
            ).get("current")

            marcador_visitante = evento.get(
                "awayScore", {}
            ).get("current")

            periodo = evento.get(
                "lastPeriod"
            )

            partido = {
                "id": evento.get("id"),
                "local": local,
                "visitante": visitante,
                "estado": estado.get("type"),
                "descripcion_estado":
                    estado.get("description"),
                "local_puntos": marcador_local,
                "visitante_puntos":
                    marcador_visitante,
                "periodo": periodo
            }

            encontrados.append(partido)

        print(
            "SOFASCORE DIRECTO:",
            encontrados
        )

        return encontrados

    except Exception as error:
        print(
            f"SOFASCORE: prueba no disponible "
            f"({error})",
            file=sys.stderr
        )

        return []        
class FormularioJornadasFEB(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ocultos = {}
        self.selects = {}
        self.select_actual = None
        self.option_actual = None
        self.texto_option = []

    def handle_starttag(self, tag, attrs):
        atributos = dict(attrs)

        if tag == "input":
            nombre = atributos.get("name")
            tipo = atributos.get("type", "").lower()

            if nombre and tipo == "hidden":
                self.ocultos[nombre] = atributos.get("value", "")

        elif tag == "select":
            self.select_actual = atributos.get("name")

            if self.select_actual:
                self.selects.setdefault(self.select_actual, [])

        elif tag == "option" and self.select_actual:
            self.option_actual = atributos.get("value", "")
            self.texto_option = []

    def handle_data(self, data):
        if self.option_actual is not None:
            self.texto_option.append(data)

    def handle_endtag(self, tag):
        if tag == "option" and self.select_actual:
            texto = " ".join(self.texto_option).strip()
            self.selects[self.select_actual].append((self.option_actual, texto))
            self.option_actual = None
            self.texto_option = []
        elif tag == "select":
            self.select_actual = None


def descargar_lf_multifuente():
    """
    Obtiene el calendario completo de Liga Femenina.

    Orden:
    1. EL PAÍS: fuente principal.
    2. Flashscore: fuente de respaldo.

    ACB y FEB no se modifican.
    """
    fuentes_lf = (
        (
            "EL PAÍS",
            URL_LF_ELPAIS,
            (
                "Jornada 1",
                "Casademont Zaragoza",
            ),
        ),
        (
            "Flashscore",
            URL_LF_FLASHSCORE,
            (
                "Jornada",
                "Zaragoza",
            ),
        ),
    )

    errores = []

    for nombre_fuente, url, comprobaciones in fuentes_lf:
        try:
            html = descargar(url)
            texto = a_texto(html)

            texto_comprobacion = texto.lower()

            contenido_valido = all(
                comprobacion.lower() in texto_comprobacion
                for comprobacion in comprobaciones
            )

            if not contenido_valido:
                errores.append(
                    f"{nombre_fuente}: contenido incompleto"
                )
                continue

            cantidad_jornadas = len(
                set(
                    re.findall(
                        r"\bJornada\s+(\d+)\b",
                        texto,
                        re.IGNORECASE
                    )
                )
            )

            print(
                f"LF: fuente seleccionada: {nombre_fuente}; "
                f"{cantidad_jornadas} jornadas detectadas"
            )

            return nombre_fuente, texto

        except Exception as error:
            errores.append(
                f"{nombre_fuente}: {error}"
            )

            print(
                f"LF: error consultando {nombre_fuente}: "
                f"{error}",
                file=sys.stderr
            )

    raise RuntimeError(
        "No se pudo obtener Liga Femenina. "
        + " | ".join(errores)
    )
def buscar_directo_en_fuentes(fuentes):
    """
    Prueba las fuentes en orden y devuelve el primer marcador válido.

    Cada elemento de fuentes debe contener:
    (nombre_fuente, url, funcion_parser)
    """
    for nombre_fuente, url, parser in fuentes:
        try:
            html = descargar(url)
            directo = parser(html)

            if isinstance(directo, dict):
                directo["fuente"] = nombre_fuente
                return directo

            print(
                f"Directo: {nombre_fuente} no encontró "
                f"un partido válido de Casademont Zaragoza"
            )

        except Exception as error:
            print(
                f"Directo: error consultando {nombre_fuente}: {error}",
                file=sys.stderr
            )

    return None

def parse_flashscore_directo(html):
    """
    Prueba aislada de directo desde Flashscore.

    Devuelve marcador, estado, periodo y reloj cuando puede
    identificarlos con suficiente seguridad.

    No modifica datos.json.
    """

    texto = a_texto(html)

    nombres_zaragoza = (
        "Casademont Zaragoza",
        "Basket Zaragoza",
        "Zaragoza F",
        "Stadium Casablanca"
    )

    nombre_detectado = next(
        (
            nombre
            for nombre in nombres_zaragoza
            if nombre.casefold() in texto.casefold()
        ),
        None
    )

    if nombre_detectado is None:
        return None

    # Extraer una zona limitada alrededor de Zaragoza.
    # Así evitamos utilizar otro marcador de la página.
    posicion = texto.casefold().find(
        nombre_detectado.casefold()
    )

    inicio = max(0, posicion - 300)
    final = min(len(texto), posicion + 500)
    bloque = texto[inicio:final]
    
    print(
        "DEBUG FLASHSCORE BLOQUE:",
        repr(bloque)
    )
    # Estados posibles encontrados en el texto.
    bloque_minusculas = bloque.casefold()

    if any(
        estado in bloque_minusculas
        for estado in (
            "finalizado",
            "final",
            "finished",
            "after overtime"
        )
    ):
        estado = "finalizado"

    elif any(
        estado in bloque_minusculas
        for estado in (
            "en directo",
            "live",
            "in progress",
            "1er cuarto",
            "2º cuarto",
            "3er cuarto",
            "4º cuarto",
            "q1",
            "q2",
            "q3",
            "q4"
        )
    ):
        estado = "directo"

    else:
        estado = "detectado"

    # Periodo del partido.
    periodo = None

    patrones_periodo = (
        (r"\bQ1\b|1(?:er|º|\.?)\s*cuarto", "Q1"),
        (r"\bQ2\b|2(?:º|\.?)\s*cuarto", "Q2"),
        (r"\bQ3\b|3(?:er|º|\.?)\s*cuarto", "Q3"),
        (r"\bQ4\b|4(?:º|\.?)\s*cuarto", "Q4"),
        (r"\bOT\b|pr[oó]rroga", "PRÓRROGA")
    )

    for patron, nombre_periodo in patrones_periodo:
        if re.search(
            patron,
            bloque,
            re.IGNORECASE
        ):
            periodo = nombre_periodo
            break

    # Reloj del periodo, por ejemplo 06:24.
    reloj_encontrado = re.search(
        r"(?<!\d)(?:[0-9]|10):[0-5][0-9](?!\d)",
        bloque
    )

    reloj = (
        reloj_encontrado.group(0)
        if reloj_encontrado
        else None
    )

    # Marcador con separador explícito:
    # 52-47, 52 - 47, 52:47.
    marcadores = re.findall(
        r"(?<!\d)(\d{1,3})\s*[-:]\s*(\d{1,3})(?!\d)",
        bloque
    )

    marcadores_validos = []

    for puntos_local, puntos_visitante in marcadores:
        puntos_local = int(puntos_local)
        puntos_visitante = int(puntos_visitante)

        if (
            0 <= puntos_local <= 250
            and 0 <= puntos_visitante <= 250
            and not (
                puntos_local == 0
                and puntos_visitante == 0
            )
        ):
            marcador = (
                puntos_local,
                puntos_visitante
            )

            if marcador not in marcadores_validos:
                marcadores_validos.append(marcador)

    # Por seguridad, solo aceptar el marcador si hay
    # exactamente uno en la zona del partido.
    if len(marcadores_validos) == 1:
        puntos_local, puntos_visitante = (
            marcadores_validos[0]
        )
    else:
        puntos_local = None
        puntos_visitante = None
        
    # Evitar falsos "EN DIRECTO" o "FINAL"
    # cuando no hemos conseguido extraer un marcador.
    if (
        estado == "directo"
        and (
            puntos_local is None
            or puntos_visitante is None
        )
    ):
        estado = "detectado"

    if (
        estado == "finalizado"
        and (
            puntos_local is None
            or puntos_visitante is None
        )
    ):
        estado = "detectado"
    resultado = {
        "estado": estado,
        "equipo": "Casademont Zaragoza",
        "nombre_detectado": nombre_detectado,
        "puntos_local": puntos_local,
        "puntos_visitante": puntos_visitante,
        "periodo": periodo,
        "reloj": reloj,
        "texto_encontrado": True
    }

    print(
        "FLASHSCORE DIRECTO:",
        resultado
    )

    return resultado

def a_texto(html):
    html = re.sub(
        r"(?is)<(script|style).*?</\1>",
        " ",
        html
    )
    html = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", unescape(html)).strip()

def normalizar_lf(nombre):
    import unicodedata

    nombre = unicodedata.normalize(
        "NFKD",
        nombre or ""
    )

    nombre = "".join(
        caracter
        for caracter in nombre
        if not unicodedata.combining(caracter)
    )

    nombre = nombre.casefold()
    nombre = re.sub(r"[^a-z0-9]+", " ", nombre)
    nombre = re.sub(r"\s+", " ", nombre).strip()

    alias = {
        "casademont zaragoza femenino":
            "casademont zaragoza",
        "zaragoza f":
            "casademont zaragoza",
        "stadium casablanca":
            "casademont zaragoza",
        "stadium casablanca zaragoza":
            "casademont zaragoza",
        "cb stadium casablanca":
            "casademont zaragoza",
        
        "hozono jairis f":
            "hozono global jairis",
        "hozono jairis":
            "hozono global jairis",
                "cb jairis":
            "hozono global jairis",

        "idk gipuzkoa f":
            "mirai euskotren",
        "idk euskotren":
            "mirai euskotren",

        "ensino f":
            "duran maquinaria ensino",
        "duran maquinaria ensino":
            "duran maquinaria ensino",

        "leganes basket fem":
            "innova tsn leganes",
        "leganes f":
            "innova tsn leganes",

        "estudiantes femenino":
            "movistar estudiantes",
        "estudiantes f":
            "movistar estudiantes",

        "perfumerias avenida":
            "meins avenida",

        "lointek gernika bizkaia":
            "inversus gernika bizkaia",
        "gernika bizkaia f":
            "inversus gernika bizkaia",

        "cab estepona":
            "impulso 360 estepona",
        "union estepona f":
            "impulso 360 estepona",

        "spar girona":
            "spar girona",
        "uni girona f":
            "spar girona",

        "cadi la seu":
            "cadi la seu",
        "cadi la seu f":
            "cadi la seu",

        "kutxabank araski":
            "kutxabank araski",
        "araski f":
            "kutxabank araski",

        "baxi ferrol f":
            "baxi ferrol",

        "celta f":
            "celta femxa zorka",

        "valencia basket f":
            "valencia basket"
    }

    return alias.get(nombre, nombre)


def fecha_temporada_lf(dia, mes):
    dia = int(dia)
    mes = int(mes)

    # Temporada 2026/27:
    # octubre-diciembre pertenecen a 2026;
    # enero-junio pertenecen a 2027.
    ano = 2026 if mes >= 7 else 2027

    return f"{ano:04d}-{mes:02d}-{dia:02d}"


def marcador_lf_valido(local, visitante):
    try:
        local = int(local)
        visitante = int(visitante)
    except (TypeError, ValueError):
        return None

    if local == 0 and visitante == 0:
        return None

    if (
        local < 20
        or visitante < 20
        or local > 200
        or visitante > 200
    ):
        return None

    return local, visitante


def crear_candidato_lf(
    fecha,
    hora,
    local,
    visitante,
    puntos_local,
    puntos_visitante,
    fuente
):
    marcador = marcador_lf_valido(
        puntos_local,
        puntos_visitante
    )

    if marcador is None:
        return None

    local_normalizado = normalizar_lf(local)
    visitante_normalizado = normalizar_lf(
        visitante
    )

    if (
        "casademont zaragoza"
        not in (
            local_normalizado,
            visitante_normalizado
        )
    ):
        return None

    return {
        "d": fecha,
        "t": hora,
        "loc": local_normalizado,
        "vis": visitante_normalizado,
        "res": marcador,
        "bloque": (
            f"{local_normalizado} "
            f"{visitante_normalizado}"
        ),
        "fuente_resultado": fuente
    }


def parse_lf_feb_2026(texto):
    candidatos = []

    patron = re.compile(
        r"([A-ZÁÉÍÓÚÜÑ0-9 .()'/-]+?)\s*-\s*"
        r"([A-ZÁÉÍÓÚÜÑ0-9 .()'/-]+?)\s+"
        r"(\d{1,3})\s*-\s*(\d{1,3})\s+"
        r"(\d{2})/(\d{2})/(\d{4})\s+"
        r"(\d{1,2}:\d{2})",
        re.IGNORECASE
    )

    for encontrado in patron.finditer(texto):
        # Fecha y hora deben ser válidas y de la temporada actual.
        try:
            fecha_comprobada = datetime.strptime(
                f"{encontrado.group(7)}-{encontrado.group(6)}-{encontrado.group(5)}",
                "%Y-%m-%d"
            ).date()
        except ValueError:
            continue
        if not (datetime(2026, 7, 1).date() <= fecha_comprobada <= datetime(2027, 6, 30).date()):
            continue
        candidato = crear_candidato_lf(
            fecha=(
                f"{encontrado.group(7)}-"
                f"{encontrado.group(6)}-"
                f"{encontrado.group(5)}"
            ),
            hora=encontrado.group(8),
            local=encontrado.group(1).strip(),
            visitante=encontrado.group(2).strip(),
            puntos_local=encontrado.group(3),
            puntos_visitante=encontrado.group(4),
            fuente="FEB"
        )

        if candidato is not None and fecha_comprobada <= datetime.now(ZoneInfo("Europe/Madrid")).date():
            candidatos.append(candidato)

    return candidatos


def parse_lf_secundaria(texto, fuente):
    """No inferir resultados de texto plano sin fecha y equipos verificables.

    Las paginas secundarias cambian de formato; un marcador aislado
    puede pertenecer a otro encuentro. Se omite hasta disponer de
    un extractor estructurado y comprobado.
    """
    print(f"LF {fuente}: formato secundario no validado; se omite")
    return []


def descargar_resultados_lf():
    fuentes = (
        (
            "FEB",
            URL_LF_FEB_2026,
            parse_lf_feb_2026
        ),
        (
            "EL PAÍS",
            URL_LF_ELPAIS,
            lambda texto: parse_lf_secundaria(
                texto,
                "EL PAÍS"
            )
        ),
        (
            "AS",
            URL_LF_AS,
            lambda texto: parse_lf_secundaria(
                texto,
                "AS"
            )
        )
    )

    resultados_por_fuente = []

    for nombre, url, parser in fuentes:
        try:
            texto = a_texto(descargar(url))
            candidatos = parser(texto)

            print(
                f"LF {nombre}: "
                f"{len(candidatos)} candidatos"
            )

            resultados_por_fuente.append(
                (nombre, candidatos)
            )

        except Exception as error:
            print(
                f"LF {nombre}: "
                f"fuente no disponible ({error})",
                file=sys.stderr
            )

    return resultados_por_fuente


def buscar_resultado_lf(
    partido,
    resultados_por_fuente
):
    fecha_esperada = partido.get("d")
    local_esperado = normalizar_lf(
        partido.get("loc", "")
    )
    visitante_esperado = normalizar_lf(
        partido.get("vis", "")
    )

    if (
        not fecha_esperada
        or not local_esperado
        or not visitante_esperado
    ):
        return None

    fecha_base = convertir_fecha(fecha_esperada)
    if fecha_base is None or fecha_base > datetime.now(ZoneInfo("Europe/Madrid")).date():
        return None

    for fuente, candidatos in resultados_por_fuente:
        coincidencias = []

        for candidato in candidatos:
            if candidato.get("loc") != local_esperado:
                continue

            if (
                candidato.get("vis")
                != visitante_esperado
            ):
                continue

            try:
                fecha_candidata = datetime.strptime(
                    candidato["d"],
                    "%Y-%m-%d"
                ).date()
            except (KeyError, ValueError):
                continue

            diferencia = abs(
                (fecha_candidata - fecha_base).days
            )

            if diferencia > 1:
                continue

            if marcador_lf_valido(
                *candidato.get("res", ())
            ) is None:
                continue

            coincidencias.append(candidato)

        # Solo se acepta una coincidencia inequívoca.
        unicos = {(c["d"], tuple(c["res"]), c["loc"], c["vis"]): c for c in coincidencias}
        if len(unicos) == 1:
            resultado = next(iter(unicos.values()))

            print(
                f"LF J{partido.get('j')}: "
                f"validado en {fuente}: "
                f"{resultado['loc']} "
                f"{resultado['res'][0]}-"
                f"{resultado['res'][1]} "
                f"{resultado['vis']}"
            )

            return resultado

        if len(coincidencias) > 1:
            print(
                f"LF J{partido.get('j')}: "
                f"{len(coincidencias)} coincidencias "
                f"en {fuente}; resultado rechazado"
            )

    print(
        f"LF J{partido.get('j')}: "
        "resultado pendiente, ninguna fuente "
        "lo ha confirmado de forma inequívoca"
    )

    return None
    
def parse_acb(texto):
    """Resultados ACB: {jornada: (local, visitante)}."""
    resultados = {}

    trozos = re.split(
        r"(?<=\s)(?=\d{1,2} Liga Regular)",
        texto
    )

    for trozo in trozos:
        partido = re.match(
            r"(\d{1,2}) Liga Regular\s*LR\s+.*?"
            r"\s(\d{1,3}) - (\d{1,3})\s",
            trozo + " "
        )

        if partido:
            jornada = int(partido.group(1))
            local = int(partido.group(2))
            visitante = int(partido.group(3))
            resultados[jornada] = (local, visitante)

    return resultados

def parse_lf(texto, fuente="EL PAÍS"):
    """
    Extrae un único partido de Casademont Zaragoza por jornada.

    Compatible con:
    - EL PAÍS como fuente principal.
    - Flashscore como fuente de respaldo.

    No modifica ACB, FEB ni EuroLeague Women.
    """
    texto = re.sub(r"\s+", " ", texto).strip()

    nombres_casademont = (
        "Casademont Zaragoza Femenino",
        "Casademont Zaragoza",
        "Zaragoza F",
    )

    meses = {
        "ene": 1,
        "feb": 2,
        "mar": 3,
        "abr": 4,
        "may": 5,
        "jun": 6,
        "jul": 7,
        "ago": 8,
        "sep": 9,
        "oct": 10,
        "nov": 11,
        "dic": 12,
    }

    patron_jornadas = re.compile(
        r"\bJornada\s+(\d{1,2})\b"
        r"(.*?)"
        r"(?=\bJornada\s+\d{1,2}\b|$)",
        re.IGNORECASE | re.DOTALL
    )

    partidos_por_jornada = {}

    for coincidencia_jornada in patron_jornadas.finditer(texto):
        numero_jornada = int(coincidencia_jornada.group(1))

        if numero_jornada < 1 or numero_jornada > 30:
            continue

        bloque_jornada = coincidencia_jornada.group(2)

        apariciones_casademont = []

        for nombre_equipo in nombres_casademont:
            for coincidencia_equipo in re.finditer(
                re.escape(nombre_equipo),
                bloque_jornada,
                re.IGNORECASE
            ):
                apariciones_casademont.append(
                    (
                        coincidencia_equipo.start(),
                        coincidencia_equipo.end()
                    )
                )

        if not apariciones_casademont:
            continue

        marcadores = list(
            re.finditer(
                r"(?<!\d)"
                r"(\d{1,3})\s*-\s*(\d{1,3})"
                r"(?!\d)",
                bloque_jornada
            )
        )

        mejor_marcador = None
        mejor_aparicion = None
        mejor_distancia = None

        for marcador in marcadores:
            centro_marcador = (
                marcador.start() + marcador.end()
            ) // 2

            for inicio_equipo, final_equipo in apariciones_casademont:
                centro_equipo = (
                    inicio_equipo + final_equipo
                ) // 2

                distancia = abs(
                    centro_marcador - centro_equipo
                )

                if (
                    mejor_distancia is None
                    or distancia < mejor_distancia
                ):
                    mejor_distancia = distancia
                    mejor_marcador = marcador
                    mejor_aparicion = (
                        inicio_equipo,
                        final_equipo
                    )

        if mejor_marcador is not None:
            inicio_contexto = max(
                0,
                min(
                    mejor_marcador.start(),
                    mejor_aparicion[0]
                ) - 140
            )

            final_contexto = min(
                len(bloque_jornada),
                max(
                    mejor_marcador.end(),
                    mejor_aparicion[1]
                ) + 140
            )

            bloque_partido = bloque_jornada[
                inicio_contexto:final_contexto
            ]

            resultado = (
                int(mejor_marcador.group(1)),
                int(mejor_marcador.group(2))
            )

        else:
            inicio_equipo, final_equipo = (
                apariciones_casademont[0]
            )

            inicio_contexto = max(
                0,
                inicio_equipo - 180
            )

            final_contexto = min(
                len(bloque_jornada),
                final_equipo + 180
            )

            bloque_partido = bloque_jornada[
                inicio_contexto:final_contexto
            ]

            resultado = None

        fecha_iso = None
        hora = None

        coincidencia_fecha = re.search(
            r"\b(\d{1,2})"
            r"(?:\s*-\s*\d{1,2})?"
            r"\s+"
            r"(Ene|Feb|Mar|Abr|May|Jun|Jul|Ago|Sep|Oct|Nov|Dic)"
            r"\b",
            bloque_jornada,
            re.IGNORECASE
        )

        if coincidencia_fecha:
            dia = int(coincidencia_fecha.group(1))
            clave_mes = coincidencia_fecha.group(2)[
                :3
            ].lower()
            numero_mes = meses.get(clave_mes)

            if numero_mes:
                if numero_mes >= 9:
                    ano = 2026
                else:
                    ano = 2027

                fecha_iso = (
                    f"{ano}-"
                    f"{numero_mes:02d}-"
                    f"{dia:02d}"
                )

        coincidencia_hora = re.search(
            r"\b([01]?\d|2[0-3]):([0-5]\d)\b",
            bloque_partido
        )

        if coincidencia_hora:
            hora = (
                f"{int(coincidencia_hora.group(1)):02d}:"
                f"{coincidencia_hora.group(2)}"
            )

        partido = {
            "d": fecha_iso,
            "t": hora,
            "res": resultado,
            "bloque": bloque_partido,
            "jornada": numero_jornada,
            "fuente": fuente,
        }

        partido_anterior = partidos_por_jornada.get(
            numero_jornada
        )

        if partido_anterior is None:
            partidos_por_jornada[
                numero_jornada
            ] = partido

        elif (
            partido_anterior.get("res") is None
            and partido.get("res") is not None
        ):
            partidos_por_jornada[
                numero_jornada
            ] = partido

        elif (
            partido_anterior.get("d") is None
            and partido.get("d") is not None
        ):
            partidos_por_jornada[
                numero_jornada
            ] = partido

    partidos_lf = [
        partidos_por_jornada[numero_jornada]
        for numero_jornada in sorted(
            partidos_por_jornada
        )
    ]

    print(
        f"LF: {len(partidos_lf)} partidos únicos "
        f"de Casademont extraídos desde {fuente}"
    )

    return partidos_lf

def parse_lf_feb_respaldo(texto):
    """
    Extrae de FEB los resultados de Casademont Zaragoza
    de la jornada que FEB muestra actualmente.
    """
    resultados_feb = []

    texto = re.sub(r"\s+", " ", texto).strip()

    patron_partidos = re.compile(
        r"D[ií]a:\s*(\d{2}/\d{2}/\d{4})"
        r"\s*/\s*Hora:\s*(\d{1,2}:\d{2})"
        r"(.*?)"
        r"(?=D[ií]a:\s*\d{2}/\d{2}/\d{4}"
        r"\s*/\s*Hora:|$)",
        re.IGNORECASE | re.DOTALL
    )

    for coincidencia in patron_partidos.finditer(texto):
        fecha_feb = coincidencia.group(1)
        hora_feb = coincidencia.group(2)
        bloque = coincidencia.group(3)

        if "casademont zaragoza" not in bloque.lower():
            continue

        marcador = re.search(
            r"(?<!\d)"
            r"(\d{1,3})\s*-\s*(\d{1,3})"
            r"(?!\d)",
            bloque
        )

        if marcador is None:
            continue

        puntos_local = int(marcador.group(1))
        puntos_visitante = int(marcador.group(2))

        dia, mes, ano = fecha_feb.split("/")

        partido = {
            "d": f"{ano}-{mes}-{dia}",
            "t": hora_feb,
            "res": (
                puntos_local,
                puntos_visitante
            ),
            "bloque": bloque,
            "fuente": "FEB",
        }

        resultados_feb.append(partido)

    print(
        f"LF: {len(resultados_feb)} resultados "
        "de Casademont encontrados en FEB"
    )

    return resultados_feb
def parse_clas_acb(texto):
    """Clasificación completa de Liga ACB desde AS."""
    equipos = []

    nombres = [
        "Real Madrid",
        "Valencia Basket",
        "La Laguna Tenerife",
        "Barça",
        "Baskonia",
        "Unicaja",
        "Río Breogán",
        "Casademont Zaragoza",
        "Surne Bilbao",
        "UCAM Murcia",
        "FIATC Girona",
        "Joventut Badalona",
        "Monbus Obradoiro",
        "Leyma Coruña",
        "Baxi Manresa",
        "Recoletas Salud Burgos",
        "Morabanc Andorra",
        "Ilerna Lleida"
    ]

    # Limitar la lectura a la clasificacion total; la pagina tambien
    # incluye tablas de casa/fuera que no deben confundirse.
    corte = re.search(r"Clasificaci[oó]n en casa|ACB 2026/2027 - Casa", texto, re.I)
    if corte:
        texto = texto[:corte.start()]

    for nombre in nombres:
        patron = re.compile(
            r"(?<!\d)(\d{1,2})\s+"
            + re.escape(nombre) +
            r"(?:\s+\d+)?\s+"
            r"(\d{1,2})\s+"
            r"(\d{1,2})\s+"
            r"(\d{1,2})\s+"
            r"(\d{2,4})\s+"
            r"(\d{2,4})"
        )

        encontrado = patron.search(texto)

        if not encontrado:
            continue

        pf = int(encontrado.group(5))
        pc = int(encontrado.group(6))

        pj = int(encontrado.group(2))
        pg = int(encontrado.group(3))
        pp = int(encontrado.group(4))
        if pj != pg + pp or pj > 45 or pf < 0 or pc < 0:
            continue

        equipos.append({
            "pos": int(encontrado.group(1)),
            "equipo": nombre,
            "pj": int(encontrado.group(2)),
            "pg": int(encontrado.group(3)),
            "pp": int(encontrado.group(4)),
            "pf": pf,
            "pc": pc,
            "dif": pf - pc
        })

    equipos.sort(key=lambda equipo: equipo["pos"])
    return equipos
    
def seleccionar_clasificacion_acb(anterior):
    """Compara AS y EL PAIS sin retroceder partidos jugados.

    Solo admite tablas completas y coherentes. Si ninguna supera a la
    guardada, mantiene la anterior. No mezcla filas de distintas fechas.
    """
    fuentes = (("AS", URL_CLAS_ACB), ("EL PAIS", URL_CLAS_ACB_ELPAIS))
    opciones = []
    anterior = anterior if isinstance(anterior, list) else []
    prev = {e.get("equipo"): e for e in anterior if isinstance(e, dict)}
    for nombre, url in fuentes:
        try:
            html = descargar(url)
            equipos = parse_clas_acb(a_texto(html))
            if len(equipos) != 18:
                print(f"ACB CLAS {nombre}: descartada, {len(equipos)}/18 equipos")
                continue
            if set(e["pos"] for e in equipos) != set(range(1, 19)):
                print(f"ACB CLAS {nombre}: posiciones invalidas")
                continue
            if any(e["equipo"] in prev and e["pj"] < int(prev[e["equipo"]].get("pj", 0))
                   for e in equipos):
                print(f"ACB CLAS {nombre}: descartada, retrocede PJ")
                continue
            total = sum(e["pj"] for e in equipos)
            zaragoza = next(e for e in equipos if e["equipo"] == "Casademont Zaragoza")
            print(f"ACB CLAS {nombre}: valida, total PJ={total}, Zaragoza PJ={zaragoza['pj']}")
            opciones.append((total, -len(opciones), nombre, equipos))
        except Exception as error:
            print(f"ACB CLAS {nombre}: error {error!r}", file=sys.stderr)
    if not opciones:
        print("ACB CLAS: ninguna fuente valida; se conserva la clasificacion")
        return anterior, None
    mejor = max(opciones, key=lambda x: (x[0], x[1]))
    nombre, equipos = mejor[2], mejor[3]
    print(f"ACB CLAS: seleccionada {nombre}, total PJ={mejor[0]}")
    if anterior and sum(e.get("pj", 0) for e in anterior) > mejor[0]:
        print("ACB CLAS: datos guardados mas avanzados; se conservan")
        return anterior, None
    return equipos, nombre


def parse_clas_lf(texto):
    """Clasificación completa de Liga Femenina Endesa."""
    equipos = []

    nombres = [
        "CASADEMONT ZARAGOZA",
        "VALENCIA B.C.",
        "AZULMARINO MALLORCA PALMA",
        "HOZONO GLOBAL JAIRIS",
        "MIRAI EUSKOTREN",
        "BAXI FERROL",
        "IMPULSO 360 ESTEPONA",
        "CADI LA SEU",
        "INVERSUS GERNIKA BIZKAIA",
        "MEINS AVENIDA",
        "INNOVA-TSN LEGANÉS",
        "MOVISTAR ESTUDIANTES",
        "SPAR GIRONA",
        "CELTA FEMXA ZORKA",
        "DURÁN MAQUINARIA ENSINO",
        "KUTXABANK ARASKI"
    ]

    for nombre in nombres:
        patron = re.compile(
            r"(?<!\d)(\d{1,2})\s+"
            + re.escape(nombre) +
            r"\s+(\d{1,2})\s+"
            r"(\d{1,2})\s+"
            r"(\d{1,2})\s+"
            r"(\d{2,4})\s+"
            r"(\d{2,4})\s+"
            r"([+-]?\d+)\s+"
            r"\d{1,3}(?:[.,]\d+)?%"
        )

        encontrado = patron.search(texto)

        if not encontrado:
            continue

        equipos.append({
            "pos": int(encontrado.group(1)),
            "equipo": nombre,
            "pj": int(encontrado.group(2)),
            "pg": int(encontrado.group(3)),
            "pp": int(encontrado.group(4)),
            "pf": int(encontrado.group(5)),
            "pc": int(encontrado.group(6)),
            "dif": int(encontrado.group(7))
        })

    equipos.sort(key=lambda equipo: equipo["pos"])
    return equipos

# Horarios comprobados en fichas individuales (Europe/Madrid).
# No asignar horas a los demas encuentros sin confirmacion.
HORAS_EU_VERIFICADAS = {
    "135208": ("2027-01-06", "18:00"),  # Galatasaray - Zaragoza; calendario Scores TV facilitado
    "135221": ("2027-01-13", "20:00"),  # Zaragoza - Schio
    "135220": ("2027-01-20", "18:00"),  # Estrella Roja - Zaragoza
    "135217": ("2027-01-27", "20:00"),  # Zaragoza - Galatasaray
    "135212": ("2027-02-02", "20:00"),  # Schio - Zaragoza
}


def corregir_metadatos_eu(partidos):
    """Normaliza exclusivamente segunda ronda y horas de Euroliga."""
    cambios = 0
    for partido in partidos:
        if partido.get("c") != "EU":
            continue
        fid = str(partido.get("fiba_id") or "")
        if fid in {"135211", "135208", "135221", "135220", "135217", "135212"}:
            for campo, valor in (("fase", "Segunda ronda"), ("grupo", "E")):
                if partido.get(campo) != valor:
                    partido[campo] = valor
                    cambios += 1
        confirmado = HORAS_EU_VERIFICADAS.get(fid)
        if confirmado and not partido.get("res"):
            if fid == "135208" and partido.get("d") != confirmado[0]:
                print("EU AVISO: fecha FIBA difiere del calendario Scores TV para 135208")
                partido["d"] = confirmado[0]
                cambios += 1
            if partido.get("d") != confirmado[0]:
                continue
            if partido.get("t") != confirmado[1]:
                partido["t"] = confirmado[1]
                cambios += 1
                print(f"EU HORA VERIFICADA ID={fid}: {confirmado[1]}")
        elif partido.get("t") == "00:00" and not partido.get("res"):
            partido["t"] = None
            cambios += 1
            print(f"EU HORA PENDIENTE ID={fid}: se elimina 00:00 no confirmado")
    return cambios


def consultar_hora_fiba(partido):
    """Consulta la ficha FIBA del encuentro; nunca presupone 00:00."""
    codigo_a = partido.get("codigo_local")
    codigo_b = partido.get("codigo_visitante")
    identificador = str(partido.get("id", ""))
    fecha = partido.get("fecha")
    if not (identificador.isdigit() and codigo_a and codigo_b and fecha):
        return None
    url = ("https://www.fiba.basketball/en/events/euroleague-women-26-27/games/"
           f"{identificador}-{codigo_a}-{codigo_b}")
    try:
        html = descargar(url)
        texto = a_texto(html)
        # FIBA presenta la hora local junto con su desplazamiento GMT.
        # Ejemplo: Local Time: 08:00 PM (GMT + 1)
        opciones = re.findall(
            r"Local Time\s*:\s*(\d{1,2}):(\d{2})\s*(AM|PM)\s*"
            r"\(GMT\s*([+-])\s*(\d{1,2})(?::(\d{2}))?\)",
            texto, re.I
        )
        if len(opciones) != 1:
            print(f"EU HORA: ficha sin hora inequívoca ID={identificador}")
            return None
        hora, minuto, ampm, signo, zona_h, zona_m = opciones[0]
        hora = int(hora) % 12 + (12 if ampm.upper() == "PM" else 0)
        minutos_offset = (int(zona_h) * 60 + int(zona_m or 0)) * (1 if signo == "+" else -1)
        fecha_local = datetime.strptime(fecha, "%Y-%m-%d").date()
        origen = datetime(fecha_local.year, fecha_local.month, fecha_local.day,
                          hora, int(minuto), tzinfo=timezone(timedelta(minutes=minutos_offset)))
        madrid = origen.astimezone(ZoneInfo("Europe/Madrid"))
        if abs((madrid.date() - fecha_local).days) > 1:
            return None
        print(f"EU HORA FIBA ID={identificador}: {madrid:%Y-%m-%d %H:%M} Madrid")
        return madrid.strftime("%H:%M")
    except Exception as error:
        print(f"EU HORA: ficha no disponible ID={identificador}: {error}")
        return None


URL_SCORES_EU = "https://www.scorestv.com/es/liga/euroleague-women-2790/calendario"

SCORES_EQUIPOS_EU = {
    "ZARAG": ("zaragoza-womens",),
    "GALA": ("galatasaray-women",),
    "SCH": ("famila-wuber-schio-women",),
    "KKZCZ": ("crvena-zvezda-red-star-women",),
}


def enlaces_scores_eu(html):
    """Extrae URLs de fichas del calendario, sin deducir horas de la lista."""
    enlaces = set()
    for url in re.findall(r'(?:https?://www\.scorestv\.com)?/es/partido/[a-z0-9-]+-\d{4,12}',
                          unescape(html).replace('\\/', '/'), re.I):
        enlaces.add('https://www.scorestv.com' + url if url.startswith('/') else url)
    return enlaces


def hora_scores_ficha(html, fecha_esperada):
    """Lee solo la cabecera de la ficha, no los encuentros recomendados."""
    texto = a_texto(html)
    cabecera = texto[:min(1000, len(texto))]
    # Ej.: Sin comenzar13/1 ... 20:00GMT+1 hora de Europa central
    patron = (r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)\s*'
              r'GMT\s*([+-])\s*(\d{1,2})(?::(\d{2}))?')
    coincidencias = list(re.finditer(patron, cabecera, re.I))
    if len(coincidencias) != 1:
        return None
    m = coincidencias[0]
    fecha = convertir_fecha(fecha_esperada)
    if fecha is None:
        return None
    # Exigir el dia/mes de la ficha cerca del horario.
    zona = cabecera[:m.start()]
    fechas = re.findall(r'(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)', zona)
    if not fechas or (int(fechas[-1][0]), int(fechas[-1][1])) != (fecha.day, fecha.month):
        return None
    offset = (int(m.group(4))*60 + int(m.group(5) or 0)) * (1 if m.group(3) == '+' else -1)
    origen = datetime(fecha.year, fecha.month, fecha.day, int(m.group(1)), int(m.group(2)),
                      tzinfo=timezone(timedelta(minutes=offset)))
    madrid = origen.astimezone(ZoneInfo('Europe/Madrid'))
    if madrid.date() != fecha:
        return None
    return madrid.strftime('%H:%M')


def consultar_horarios_scores_eu(partidos):
    """Obtiene horarios solo para encuentros identificados por equipos y fecha."""
    # Mantener enlaces conocidos incluso si Scores TV bloquea el calendario.
    enlaces = {
        'https://www.scorestv.com/es/partido/galatasaray-women-zaragoza-womens-2788334',
        'https://www.scorestv.com/es/partido/zaragoza-womens-famila-wuber-schio-women-2788331',
    }
    try:
        enlaces.update(enlaces_scores_eu(descargar(URL_SCORES_EU)))
    except Exception as error:
        print('EU SCORES: calendario bloqueado; probando fichas conocidas:', repr(error))
    resultados = {}
    for partido in partidos:
        if partido.get('codigo_local') != 'ZARAG' and partido.get('codigo_visitante') != 'ZARAG':
            continue
        fecha = convertir_fecha(partido.get('fecha'))
        if not fecha or fecha < datetime.now(ZoneInfo('Europe/Madrid')).date():
            continue
        alias_local = SCORES_EQUIPOS_EU.get(partido.get('codigo_local'), ())
        alias_visitante = SCORES_EQUIPOS_EU.get(partido.get('codigo_visitante'), ())
        candidatos = []
        for url in enlaces:
            slug = url.rsplit('/', 1)[-1]
            if any(slug.startswith(a + '-') and ('-' + b + '-') in slug[len(a):]
                   for a in alias_local for b in alias_visitante):
                candidatos.append(url)
        if len(candidatos) != 1:
            print(f"EU SCORES ID={partido['id']}: {len(candidatos)} fichas candidatas")
            continue
        try:
            html = descargar(candidatos[0])
            hora = hora_scores_ficha(html, partido['fecha'])
            if hora and hora != '00:00':
                resultados[str(partido['id'])] = hora
                print(f"EU SCORES HORARIO ID={partido['id']}: {partido['fecha']} {hora} Madrid")
            else:
                print(f"EU SCORES ID={partido['id']}: hora/fecha no verificadas")
        except Exception as error:
            print(f"EU SCORES ID={partido['id']}: ficha no disponible {error}")
    return resultados


def parse_partidos_eu(html):
    """Extrae partidos de EuroLeague Women del payload RSC de FIBA."""

    partidos = []
    ids_encontrados = set()

    nombres = {
        "ZARAG": "Casademont Zaragoza",
        "KIB": "Kibirkstis-TOKS",
        "BLA": "Basket Landes",
        "ATHIN": "Athinaikos Qualco",
        "SCH": "Beretta Famila Schio",
        "KKZCZ": "KKZ Crvena Zvezda",
        "GALA": "Galatasaray Cagdas Faktoring",
        "MEC": "Kangoeroes Basket Mechelen",
        "FENER": "Fenerbahce",
        "VBC": "Valencia Basket Club",
        "FCB": "Flammes Carolo Basket",
        "RAPID": "CS Rapid Bucuresti",
        "USK": "ZVVZ USK Praha",
        "TBB": "Tango Bourges Basket",
        "EKSK": "Emlak Konut",
        "UMCS": "Lotto AZS UMCS Lublin",
    }

    contenido = unescape(html)
    contenido = contenido.replace("\\/", "/")
    contenido = contenido.replace("\\u002F", "/")
    contenido = contenido.replace('\\"', '"')

    coincidencias = list(
        re.finditer(
            r'"gameId"\s*:\s*(\d+)',
            contenido,
            re.IGNORECASE
        )
    )

    for indice, encontrado in enumerate(coincidencias):
        partido_id = encontrado.group(1)

        if partido_id in ids_encontrados:
            continue

        inicio = encontrado.start()

        if indice + 1 < len(coincidencias):
            final = min(coincidencias[indice + 1].start(), encontrado.start() + 8000)
        else:
            final = min(len(contenido), encontrado.start() + 8000)

        fragmento = contenido[inicio:final]
        # Evitar mezclar campos de dos partidos: exigir que el bloque
        # comience en el ID del encuentro que estamos procesando.
        if not fragmento.startswith('"gameId"'):
            continue

        equipo_a = re.search(
            r'"teamA"\s*:\s*\{.*?'
            r'"code"\s*:\s*"([^"]+)".*?'
            r'"officialName"\s*:\s*"([^"]+)"',
            fragmento,
            re.IGNORECASE | re.DOTALL
        )

        equipo_b = re.search(
            r'"teamB"\s*:\s*\{.*?'
            r'"code"\s*:\s*"([^"]+)".*?'
            r'"officialName"\s*:\s*"([^"]+)"',
            fragmento,
            re.IGNORECASE | re.DOTALL
        )

        if not equipo_a or not equipo_b:
            continue

        local_codigo = equipo_a.group(1).upper()
        visitante_codigo = equipo_b.group(1).upper()

        if (
            local_codigo not in nombres
            or visitante_codigo not in nombres
        ):
            continue

        puntos_local_encontrados = re.search(
            r'"teamAScore"\s*:\s*(null|\d+)',
            fragmento,
            re.IGNORECASE
        )

        puntos_visitante_encontrados = re.search(
            r'"teamBScore"\s*:\s*(null|\d+)',
            fragmento,
            re.IGNORECASE
        )

        puntos_local = None
        puntos_visitante = None

        if (
            puntos_local_encontrados
            and puntos_local_encontrados.group(1).lower() != "null"
        ):
            puntos_local = int(
                puntos_local_encontrados.group(1)
            )

        if (
            puntos_visitante_encontrados
            and puntos_visitante_encontrados.group(1).lower() != "null"
        ):
            puntos_visitante = int(
                puntos_visitante_encontrados.group(1)
            )

        directo_encontrado = re.search(
            r'"isLive"\s*:\s*(true|false)',
            fragmento,
            re.IGNORECASE
        )

        en_directo = (
            directo_encontrado is not None
            and directo_encontrado.group(1).lower() == "true"
        )

        periodo_encontrado = re.search(
            r'"currentPeriod"\s*:\s*"([^"]*)"',
            fragmento,
            re.IGNORECASE
        )

        reloj_encontrado = re.search(
            r'"chrono"\s*:\s*"([^"]*)"',
            fragmento,
            re.IGNORECASE
        )

        periodo = (
            periodo_encontrado.group(1)
            if periodo_encontrado
            else ""
        )

        reloj = (
            reloj_encontrado.group(1)
            if reloj_encontrado
            else ""
        )

        # FIBA utiliza gameResultStatusCode=VALID tambien para otros estados.
        # Confirmar el final mediante estado explicito, o bien marcador,
        # periodo final, reloj agotado y fecha ya pasada.
        estado_explicito = re.search(
            r'"(?:liveGameStatus|gameStatus|status)"\s*:\s*"([^"\\]*)"',
            fragmento, re.I
        )
        estado_codigo = (estado_explicito.group(1).upper() if estado_explicito else "")
        final_explicito = estado_codigo in (
            "FINAL", "FINISHED", "FINALIZED", "COMPLETED", "ENDED", "FT"
        )
        # El final inferido se valida despues de extraer la fecha.
        if en_directo:
            estado = "En vivo"
        elif final_explicito and puntos_local is not None and puntos_visitante is not None:
            estado = "Finalizado"
        else:
            estado = "Programado"

        texto_fragmento = a_texto(fragmento)

        grupo_encontrado = re.search(
            r"(?:Grupo|Group|#)\s*([A-F])",
            texto_fragmento,
            re.IGNORECASE
        )

        grupo = (
            grupo_encontrado.group(1).upper()
            if grupo_encontrado
            else ""
        )

        if re.search(
            r"Semi-Final Play-Ins",
            texto_fragmento,
            re.IGNORECASE
        ):
            fase = "Semi-Final Play-Ins"

        elif re.search(
            r"Quarter-Final Play-Ins",
            texto_fragmento,
            re.IGNORECASE
        ):
            fase = "Quarter-Final Play-Ins"

        elif re.search(
            r"Play-Ins",
            texto_fragmento,
            re.IGNORECASE
        ):
            fase = "Play-Ins"

        elif re.search(
            r"Final Six",
            texto_fragmento,
            re.IGNORECASE
        ):
            fase = "Final Six"

        elif grupo in ("E", "F"):
            fase = "Segunda ronda"

        elif grupo in ("A", "B", "C", "D"):
            fase = "Primera ronda"

        else:
            fase = ""

        # Fecha y hora: solo campos identificados del propio evento.
        fecha_iso = None
        hora_local = None
        patrones_fecha = (
            r'"(?:startTime|startDate|gameDateTime|dateTime|scheduledAt|tipOff|tipoff|utcDate)"\s*:\s*"(\d{4}-\d{2}-\d{2}T[^"\s]+)"',
            r'"(?:gameDate|startDate|date)"\s*:\s*"(\d{4}-\d{2}-\d{2})"',
        )
        for patron_fecha in patrones_fecha:
            fecha_match = re.search(patron_fecha, fragmento, re.IGNORECASE)
            if not fecha_match:
                continue
            valor_fecha = fecha_match.group(1)
            try:
                if "T" in valor_fecha:
                    dt = datetime.fromisoformat(valor_fecha.replace("Z", "+00:00"))
                    if dt.tzinfo is None:
                        # Sin zona horaria: no inferir una hora local.
                        fecha_iso = dt.date().isoformat()
                    else:
                        dt = dt.astimezone(ZoneInfo("Europe/Madrid"))
                        fecha_iso = dt.date().isoformat()
                        hora_local = dt.strftime("%H:%M")
                else:
                    fecha_iso = datetime.strptime(valor_fecha, "%Y-%m-%d").date().isoformat()
                break
            except ValueError:
                continue

        if estado == "Programado" and not en_directo and fecha_iso:
            try:
                fecha_juego = datetime.strptime(fecha_iso, "%Y-%m-%d").date()
                marcador_real = (puntos_local is not None and puntos_visitante is not None
                                 and puntos_local >= 20 and puntos_visitante >= 20)
                periodo_final = bool(re.fullmatch(r"(?:Q4|OT\d*|P4|4)", periodo.strip(), re.I))
                reloj_final = reloj.strip() in ("00:00", "0:00", "00:00.0", "0")
                if (fecha_juego < datetime.now(ZoneInfo("Europe/Madrid")).date()
                        and marcador_real and periodo_final and reloj_final):
                    estado = "Finalizado"
            except ValueError:
                pass

        if hora_local is None and fecha_iso and (local_codigo == "ZARAG" or visitante_codigo == "ZARAG"):
            print(f"EU HORA PENDIENTE FIBA ID={partido_id}: no se encontro hora verificable")
        ids_encontrados.add(partido_id)
        if local_codigo == "ZARAG" or visitante_codigo == "ZARAG":
            print(f"EU FIBA ID={partido_id} {local_codigo}-{visitante_codigo} "
                  f"marcador={puntos_local}-{puntos_visitante} "
                  f"estado={estado} fecha={fecha_iso} hora={hora_local} "
                  f"periodo={periodo}")

        partidos.append({
            "id": partido_id,
            "fecha": fecha_iso,
            "hora": hora_local,
            "fase": fase,
            "grupo": grupo,
            "local": nombres.get(
                local_codigo,
                equipo_a.group(2)
            ),
            "visitante": nombres.get(
                visitante_codigo,
                equipo_b.group(2)
            ),
            "codigo_local": local_codigo,
            "codigo_visitante": visitante_codigo,
            "puntos_local": puntos_local,
            "puntos_visitante": puntos_visitante,
            "estado": estado,
            "periodo": periodo,
            "reloj": reloj
        })

    return partidos

def parse_clas_eu(texto):
    """Clasificación EuroLeague Women.

    Detecta automáticamente los grupos publicados por FIBA
    y obtiene posición, victorias, derrotas y puntos.
    """

    equipos = []

    patron = re.compile(
        r"(\d{1,2})\s*\.\s*"
        r"([A-ZÀ-Ü0-9]+)"
        r"(?:\s*\(\s*\d+\s*\))?"
        r"\s+(\d+)\s*/\s*(\d+)\s+(\d+)",
        re.IGNORECASE
    )

    nombres = {
        "ZARAG": "Casademont Zaragoza",
        "KIB": "Kibirkstis-TOKS",
        "BLA": "Basket Landes",
        "ATHIN": "Athinaikos Qualco",
        "SCH": "Beretta Famila Schio",
        "KKZCZ": "KKZ Crvena Zvezda",
        "GALA": "Galatasaray Cagdas Faktoring",
        "MEC": "Kangoeroes Basket Mechelen",
        "FENER": "Fenerbahce",
        "VBC": "Valencia Basket Club",
        "FCB": "Flammes Carolo Basket",
        "RAPID": "CS Rapid Bucuresti",
        "USK": "ZVVZ USK Praha",
        "TBB": "Tango Bourges Basket",
        "EKSK": "Emlak Konut",
        "UMCS": "Lotto AZS UMCS Lublin",
    }

    for encontrado in patron.finditer(texto):
        pos = int(encontrado.group(1))
        codigo = encontrado.group(2).strip()
        pg = int(encontrado.group(3))
        pp = int(encontrado.group(4))
        pts = int(encontrado.group(5))

        texto_anterior = texto[:encontrado.start()]

        grupos_encontrados = re.findall(
            r"Grupo\s+([A-F])",
            texto_anterior,
            re.IGNORECASE
        )

        if not grupos_encontrados:
            continue

        grupo = grupos_encontrados[-1].upper()

        if grupo in ("A", "B", "C", "D"):
            fase = "Primera ronda"
        elif grupo in ("E", "F"):
            fase = "Segunda ronda"
        else:
            continue

        if any(
            e["fase"] == fase
            and e["grupo"] == grupo
            and e["equipo"].lower()
            == nombres.get(codigo, codigo).lower()
            for e in equipos
        ):
            continue

        equipos.append({
            "fase": fase,
            "grupo": grupo,
            "pos": pos,
            "equipo": nombres.get(codigo, codigo),
            "pj": pg + pp,
            "pg": pg,
            "pp": pp,
            "pts": pts,
            "pf": 0,
            "pc": 0,
            "dif": 0
        })

    orden_fases = {
        "Primera ronda": 1,
        "Segunda ronda": 2
    }

    equipos.sort(
        key=lambda equipo: (
            orden_fases.get(equipo["fase"], 99),
            equipo["grupo"],
            equipo["pos"]
        )
    )

    return equipos
def normalizar_nombre(nombre):
    import unicodedata

    nombre = unicodedata.normalize(
        "NFKD",
        nombre or ""
    )

    nombre = "".join(
        caracter
        for caracter in nombre
        if not unicodedata.combining(caracter)
    )

    nombre = nombre.casefold()
    nombre = re.sub(r"[^a-z0-9]+", " ", nombre)

    return re.sub(r"\s+", " ", nombre).strip()


def convertir_fecha(fecha):
    if not fecha:
        return None

    for formato in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y"
    ):
        try:
            return datetime.strptime(
                fecha,
                formato
            ).date()
        except ValueError:
            continue

    return None


def marcador_valido(marcador):
    if (
        not isinstance(marcador, (tuple, list))
        or len(marcador) != 2
    ):
        return None

    try:
        puntos_local = int(marcador[0])
        puntos_visitante = int(marcador[1])
    except (TypeError, ValueError):
        return None

    if puntos_local < 1 and puntos_visitante < 1:
        return None

    if puntos_local > 250 or puntos_visitante > 250:
        return None

    return puntos_local, puntos_visitante


def buscar_coincidencia_estricta(
    partido,
    candidatos,
    fuente,
    tolerancia_dias=1
):
    local_esperado = normalizar_nombre(
        partido.get("loc", "")
    )
    visitante_esperado = normalizar_nombre(
        partido.get("vis", "")
    )
    fecha_esperada = convertir_fecha(
        partido.get("d")
    )

    if (
        not local_esperado
        or not visitante_esperado
        or fecha_esperada is None
    ):
        return None

    coincidencias = []

    for candidato in candidatos:
        fecha_candidata = convertir_fecha(
            candidato.get("d")
        )

        if fecha_candidata is None:
            continue

        diferencia_dias = abs(
            (fecha_candidata - fecha_esperada).days
        )

        if diferencia_dias > tolerancia_dias:
            continue

        bloque = normalizar_nombre(
            candidato.get("bloque", "")
        )

        if local_esperado not in bloque:
            continue

        if visitante_esperado not in bloque:
            continue

        posicion_local = bloque.find(
            local_esperado
        )
        posicion_visitante = bloque.find(
            visitante_esperado
        )

        if posicion_local >= posicion_visitante:
            continue

        marcador = marcador_valido(
            candidato.get("res")
        )

        if marcador is None:
            continue

        coincidencias.append({
            "d": fecha_candidata.isoformat(),
            "t": candidato.get("t"),
            "res": marcador,
            "fuente": fuente,
            "diferencia_dias": diferencia_dias,
            "bloque": candidato.get("bloque", "")
        })

    # Si hay más de una coincidencia válida,
    # no se elige ninguna automáticamente.
    if len(coincidencias) != 1:
        if len(coincidencias) > 1:
            print(
                f"{partido.get('c')} "
                f"J{partido.get('j')}: "
                f"{len(coincidencias)} coincidencias "
                f"en {fuente}; resultado rechazado"
            )

        return None

    return coincidencias[0]


def buscar_por_prioridad(
    partido,
    fuentes
):
    """
    fuentes:
    [
        ("FEB", candidatos_feb),
        ("FIBA", candidatos_fiba),
        ("FLASHSCORE", candidatos_flashscore)
    ]
    """

    for nombre_fuente, candidatos in fuentes:
        if not candidatos:
            continue

        coincidencia = buscar_coincidencia_estricta(
            partido,
            candidatos,
            nombre_fuente,
            tolerancia_dias=1
        )

        if coincidencia is not None:
            print(
                f"{partido.get('c')} "
                f"J{partido.get('j')}: "
                f"resultado validado en "
                f"{nombre_fuente}"
            )

            return coincidencia

    print(
        f"{partido.get('c')} "
        f"J{partido.get('j')}: "
        "sin resultado confirmado"
    )

    return None
def aplicar(partidos, competicion, resultados):
    cambios = 0

    if competicion == "LF":
        raise ValueError("LF debe actualizarse mediante buscar_resultado_lf")

    # -----------------------------------------
    # ACB
    # Mantener funcionamiento actual
    # -----------------------------------------
    for partido in partidos:

        if partido["c"] != competicion:
            continue

        if partido.get("res"):
            continue

        if not partido.get("riv"):
            continue

        if partido["j"] not in resultados:
            continue

        if EQ not in (
            partido["loc"],
            partido["vis"]
        ):
            continue

        local, visitante = resultados[partido["j"]]

        if partido["cond"] == "Local":
            gana = local > visitante
        else:
            gana = visitante > local

        partido["res"] = f"{local}-{visitante}"
        partido["bal"] = (
            "Victoria" if gana else "Derrota"
        )

        cambios += 1

        print(
            f"{competicion} J{partido['j']}: "
            f"{partido['loc']} {local}-{visitante} "
            f"{partido['vis']}"
        )

    return cambios


def aplicar_manual(partidos):
    if not MANUAL.exists():
        return 0

    cambios = 0
    manuales = json.loads(
        MANUAL.read_text(encoding="utf8")
    )

    for entrada in manuales:
        for partido in partidos:
            coincide = (
                partido["c"] == entrada["c"]
                and partido["j"] == entrada["j"]
                and not partido.get("res")
                and (
                    not entrada.get("riv")
                    or partido["riv"] == entrada["riv"]
                )
            )

            if not coincide:
                continue

            numeros = re.findall(r"\d+", entrada["res"])[:2]

            if len(numeros) < 2:
                continue

            local, visitante = map(int, numeros)

            if partido["cond"] == "Local":
                gana = local > visitante
            else:
                gana = visitante > local

            partido["res"] = entrada["res"]
            partido["bal"] = "Victoria" if gana else "Derrota"
            cambios += 1

            print(
                f"  + manual {entrada['c']} "
                f"J{entrada['j']}: {entrada['res']}"
            )

    return cambios

def estado_directo_eu(partido):
    """
    Genera el estado visual del partido de EuroLeague Women.
    No modifica datos.json.
    """

    ahora = datetime.now(
        ZoneInfo("Europe/Madrid")
    )

    es_directo = partido.get("estado") == "En vivo"

    periodo = partido.get("periodo")
    reloj = partido.get("reloj")

    local = partido.get("local", "")
    visitante = partido.get("visitante", "")

    puntos_local = partido.get("puntos_local")
    puntos_visitante = partido.get("puntos_visitante")

    estado_fiba = str(
        partido.get("estado", "")
    ).casefold()

    # =========================
    # EN DIRECTO
    # =========================
    if (
        es_directo
        and puntos_local is not None
        and puntos_visitante is not None
    ):
        return {
            "tipo": "directo",
            "texto": "🔴 EN DIRECTO",
            "periodo": periodo,
            "reloj": reloj,
            "local": local,
            "visitante": visitante,
            "puntos_local": puntos_local,
            "puntos_visitante": puntos_visitante
        }

    # =========================
    # FINAL
    # =========================
    
    if (
        estado_fiba in (
            "final",
            "finalizado",
            "finished"
        )
        and puntos_local is not None
        and puntos_visitante is not None
        and not (
            puntos_local == 0
            and puntos_visitante == 0
        )
    ):
        return {
            "tipo": "final",
            "texto": "✅ FINAL",
            "periodo": periodo,
            "reloj": reloj,
            "local": local,
            "visitante": visitante,
            "puntos_local": puntos_local,
            "puntos_visitante": puntos_visitante
        }

    # =========================
    # HOY
    # =========================
    fecha = partido.get("fecha")
    hora = partido.get("hora")

    if fecha:
        try:
            fecha_partido = datetime.strptime(
                fecha,
                "%Y-%m-%d"
            ).date()

            if fecha_partido == ahora.date():
                return {
                    "tipo": "hoy",
                    "texto": (
                        f"🕒 HOY · {hora}"
                        if hora
                        else "🕒 HOY"
                    ),
                    "local": local,
                    "visitante": visitante
                }

        except ValueError:
            pass

    return None


def actualizar_acb_live(partidos):
    """Consulta ACB Live y empareja fecha y equipos antes de actualizar."""
    from urllib.parse import urljoin
    paginas = [URL_ACB, "https://live.acb.com"]
    enlaces = set()
    patron = re.compile(
        r'(?:https?://(?:live\.|www\.)?acb\.com)?'
        r'/(?:es/)?partidos/[a-z0-9-]*casademont-zaragoza[a-z0-9-]*-\d{4,8}'
        r'(?:/(?:resumen|previa|estadisticas))?', re.IGNORECASE
    )
    for pagina in paginas:
        try:
            html = unescape(descargar(pagina)).replace('\\/', '/')
            for m in patron.finditer(html):
                enlace = m.group(0).split('?', 1)[0].rstrip('/')
                if not re.search(r'/(?:resumen|previa|estadisticas)$', enlace, re.I):
                    enlace += '/resumen'
                enlaces.add(urljoin('https://live.acb.com', enlace))
        except Exception as error:
            print('ACB LIVE: calendario no disponible:', repr(error))
    print('ACB LIVE: enlaces candidatos:', len(enlaces))
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    coincidencias = {}
    for url in sorted(enlaces)[:35]:
        try:
            html = unescape(descargar(url)).replace('\\"', '"').replace('\\/', '/')
            pos = html.find('initialMatchHeader')
            if pos < 0:
                continue
            bloque = html[pos:pos + 4500]
            def campo(patron):
                m = re.search(patron, bloque, re.I | re.S)
                return m.group(1) if m else None
            identificador = campo(r'"matchId"\s*:\s*(\d+)')
            fecha_hora = campo(r'"start"\s*:\s*"([^"\s]+)"')
            estado = campo(r'"status"\s*:\s*"([A-Z_]+)"')
            puntos_local = campo(r'"currentHomeScore"\s*:\s*(\d+)')
            puntos_visitante = campo(r'"currentAwayScore"\s*:\s*(\d+)')
            cuarto = campo(r'"currentQuarter"\s*:\s*(\d+)')
            reloj = campo(r'"timeLeft"\s*:\s*"([^"\s]*)"')
            equipos = re.findall(r'"fullName"\s*:\s*"([^"]+)"', bloque)
            if not (identificador and fecha_hora and estado and len(equipos) >= 2):
                continue
            inicio = datetime.fromisoformat(fecha_hora.replace('Z', '+00:00'))
            if inicio.tzinfo is None:
                continue
            fecha = inicio.astimezone(ZoneInfo('Europe/Madrid')).date()
            if abs((fecha - hoy).days) > 1:
                continue
            local, visitante = equipos[:2]
            if not any('casademont zaragoza' in normalizar_nombre(n) for n in (local, visitante)):
                continue
            candidatos = [p for p in partidos if p.get('c') == 'ACB'
                          and p.get('d') == fecha.isoformat()
                          and normalizar_nombre(p.get('loc')) == normalizar_nombre(local)
                          and normalizar_nombre(p.get('vis')) == normalizar_nombre(visitante)]
            if len(candidatos) != 1:
                continue
            coincidencias.setdefault(id(candidatos[0]), []).append((
                candidatos[0], identificador, estado, puntos_local, puntos_visitante, cuarto, reloj))
        except Exception as error:
            print('ACB LIVE: enlace rechazado:', repr(error))
    cambios = 0
    for opciones in coincidencias.values():
        if len({x[1] for x in opciones}) != 1:
            continue
        partido, identificador, estado, local, visitante, cuarto, reloj = opciones[0]
        if local is None or visitante is None:
            continue
        pl, pv = int(local), int(visitante)
        if not (0 <= pl <= 250 and 0 <= pv <= 250):
            continue
        if estado in ('LIVE', 'IN_PROGRESS', 'INPLAY', 'PLAYING', 'ONGOING'):
            if partido.get('res'):
                continue
            nuevo = {'activo': True, 'puntos_local': pl, 'puntos_visitante': pv,
                     'periodo': cuarto, 'reloj': reloj, 'fuente': 'ACB Live'}
            if partido.get('directo') != nuevo:
                partido['directo'] = nuevo
                cambios += 1
        elif estado == 'FINALIZED':
            if partido.pop('directo', None) is not None:
                cambios += 1
            if not partido.get('res') and (pl or pv):
                partido['res'] = f'{pl}-{pv}'
                gana = pl > pv if partido.get('cond') == 'Local' else pv > pl
                partido['bal'] = 'Victoria' if gana else 'Derrota'
                partido['fuente_resultado'] = 'ACB Live'
                cambios += 1
    return cambios



def normalizar_equipo_eu(nombre):
    nombre = normalizar_nombre(nombre)
    alias = {
        "kibirkstis mru": "kibirkstis", "kibirkstis toks": "kibirkstis",
        "athinaikos": "athinaikos", "athinaikos qualco": "athinaikos",
    }
    return alias.get(nombre, nombre)


def eliminar_duplicados_eu(partidos):
    """Conserva un partido por fecha, equipos y resultado, sin inferir duplicados dudosos."""
    grupos = {}
    for p in partidos:
        if p.get("c") != "EU":
            continue
        clave = (p.get("d"), normalizar_equipo_eu(p.get("loc")),
                 normalizar_equipo_eu(p.get("vis")))
        if not all(clave):
            continue
        grupos.setdefault(clave, []).append(p)

    quitar = set()
    for clave, grupo in grupos.items():
        if len(grupo) < 2:
            continue
        # Solo deduplicar si ambos marcadores son iguales, o ambos sin resultado.
        # Si hay discrepancia, no tocar nada y avisar.
        marcadores = {p.get("res") for p in grupo}
        if len(marcadores) != 1:
            print("EU DUPLICADO CONFLICTIVO, revisar:", clave, marcadores)
            continue
        # Preferir la jornada original más baja para conservar el orden de la V5.
        principal = min(grupo, key=lambda p: (int(p.get("j") or 999), not bool(p.get("fiba_id"))))
        for duplicado in grupo:
            if duplicado is principal:
                continue
            if not principal.get("fiba_id") and duplicado.get("fiba_id"):
                principal["fiba_id"] = duplicado["fiba_id"]
            if not principal.get("estado_visual") and duplicado.get("estado_visual"):
                principal["estado_visual"] = duplicado["estado_visual"]
            if not principal.get("fase") and duplicado.get("fase"):
                principal["fase"] = duplicado["fase"]
            if not principal.get("grupo") and duplicado.get("grupo"):
                principal["grupo"] = duplicado["grupo"]
            quitar.add(id(duplicado))
            print("EU DUPLICADO ELIMINADO:", clave, "jornada", duplicado.get("j"))
    if quitar:
        partidos[:] = [p for p in partidos if id(p) not in quitar]
    return len(quitar)


class FilasCalendarioFEB(HTMLParser):
    """Lee las celdas de cada fila de la tabla oficial FEB."""
    def __init__(self):
        super().__init__()
        self.filas = []
        self.fila = None
        self.celda = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.fila = []
        elif tag in ("td", "th") and self.fila is not None:
            self.celda = []

    def handle_data(self, data):
        if self.celda is not None:
            self.celda.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.celda is not None:
            self.fila.append(" ".join(" ".join(self.celda).split()))
            self.celda = None
        elif tag == "tr" and self.fila is not None:
            if self.fila:
                self.filas.append(self.fila)
            self.fila = None
            self.celda = None


def calendario_lf_feb(html):
    """Devuelve solo partidos Casademont con fecha y hora explícitas en FEB."""
    lector = FilasCalendarioFEB()
    lector.feed(html)
    encontrados = []
    for celdas in lector.filas:
        texto = " | ".join(celdas)
        fecha = re.search(r"(?<!\d)(\d{2})/(\d{2})/(20\d{2})(?!\d)", texto)
        hora = re.search(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)", texto)
        if not fecha or not hora:
            continue
        equipos = []
        for celda in celdas:
            # La celda de equipos contiene 'LOCAL - VISITANTE'.
            if " - " not in celda:
                continue
            partes = celda.split(" - ", 1)
            if len(partes) == 2 and all(re.search(r"[A-Za-zÁÉÍÓÚÜÑ]", x) for x in partes):
                equipos = partes
                break
        if len(equipos) != 2:
            continue
        local, visitante = map(str.strip, equipos)
        if "casademont zaragoza" not in (normalizar_nombre(local), normalizar_nombre(visitante)):
            continue
        try:
            fecha_iso = datetime.strptime(fecha.group(0), "%d/%m/%Y").date().isoformat()
        except ValueError:
            continue
        encontrados.append({"d": fecha_iso, "t": f"{int(hora.group(1)):02d}:{hora.group(2)}",
                           "loc": local, "vis": visitante})
    return encontrados


def actualizar_horarios_lf(partidos):
    """Actualiza exclusivamente fechas/horas de LF; nunca marcadores."""
    try:
        candidatos = calendario_lf_feb(descargar(URL_LF_FEB_2026))
    except Exception as error:
        print("LF HORARIOS: FEB no disponible:", repr(error), file=sys.stderr)
        return 0
    print("LF HORARIOS: candidatos oficiales:", len(candidatos))
    cambios = 0
    hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
    for partido in partidos:
        if partido.get("c") != "LF" or partido.get("res"):
            continue
        fecha_actual = convertir_fecha(partido.get("d"))
        if fecha_actual is None or fecha_actual < hoy:
            continue
        local = normalizar_lf(partido.get("loc"))
        visitante = normalizar_lf(partido.get("vis"))
        iguales = [c for c in candidatos if normalizar_lf(c["loc"]) == local
                  and normalizar_lf(c["vis"]) == visitante
                  and abs((convertir_fecha(c["d"]) - fecha_actual).days) <= 14]
        # Una sola coincidencia, para evitar confundir ida/vuelta o jornadas.
        if len(iguales) != 1:
            continue
        dato = iguales[0]
        for campo in ("d", "t"):
            if partido.get(campo) != dato[campo]:
                print("LF HORARIO J", partido.get("j"), campo,
                      partido.get(campo), "->", dato[campo], "[FEB]")
                partido[campo] = dato[campo]
                cambios += 1
    return cambios

def main():
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument(
        "--pos",
        nargs=3,
        metavar=("ACB", "LF", "EU")
    )
    args = argumentos.parse_args()

    datos = json.loads(
        DATOS.read_text(encoding="utf8")
    )

    partidos = datos["partidos"]
    cambios = 0
    
    # ============================================================
    # MARCADOR EN DIRECTO
    # Prioridad:
    # 1. SportsAPI
    # 2. Sofascore
    # 3. Flashscore
    # ============================================================

    directo_sportsapi = consultar_directo_sportsapi()
    directo_sofascore = None
    directo_prueba = None

    if directo_sportsapi:
        directo_prueba = directo_sportsapi
    else:
        directo_sofascore = consultar_directo_sofascore()

        if directo_sofascore:
            directo_prueba = directo_sofascore
        else:
            fuentes_directo_flashscore = (
                ("flashscore ACB", URL_FLASH_ACB, parse_flashscore_directo),
                ("flashscore LF", URL_FLASH_LF, parse_flashscore_directo),
                ("flashscore EU", URL_FLASH_EU, parse_flashscore_directo),
            )

            directo_prueba = buscar_directo_en_fuentes(
                fuentes_directo_flashscore
            )

    print(f"PRUEBA DIRECTO (diagnostico; no garantiza marcador): {directo_prueba}")
    directo_valido = bool(isinstance(directo_prueba, dict) and directo_prueba.get("puntos_local") is not None and directo_prueba.get("puntos_visitante") is not None) 
    print(f"MARCADOR DIRECTO VALIDO: {directo_valido}")

    
 # Guardar marcador en directo de SportsAPI
    if directo_sportsapi and str(directo_sportsapi.get("estado", "")).lower() == "directo":
        fecha_api = directo_sportsapi.get("fecha")
        local_api = str(directo_sportsapi.get("local") or "").casefold()
        visitante_api = str(directo_sportsapi.get("visitante") or "").casefold()

        if fecha_api:
            fecha_partido = datetime.fromtimestamp(
                fecha_api, timezone.utc
            ).astimezone(
                ZoneInfo("Europe/Madrid")
            ).strftime("%Y-%m-%d")

            candidatos = []

            for partido in partidos:
                if partido.get("res"):
                    continue

                if partido.get("d") != fecha_partido:
                    continue

                local = partido.get("loc", "").casefold()
                visitante = partido.get("vis", "").casefold()

                # Exigir coincidencia de ambos equipos y orden local/visitante.
                if (normalizar_nombre(local) == normalizar_nombre(local_api)
                        and normalizar_nombre(visitante) == normalizar_nombre(visitante_api)):
                    candidatos.append(partido)

            if len(candidatos) == 1:
                partido = candidatos[0]

                nuevo_directo = {
                    "activo": True,
                    "puntos_local": directo_sportsapi["puntos_local"],
                    "puntos_visitante": directo_sportsapi["puntos_visitante"],
                    "periodo": directo_sportsapi.get("periodo"),
                    "reloj": directo_sportsapi.get("reloj"),
                    "fuente": "SportsAPI",
                }

                if partido.get("directo") != nuevo_directo:
                    partido["directo"] = nuevo_directo
                    cambios += 1
                print("DIRECTO GUARDADO:", partido.get("loc"), partido.get("vis"))
            else:
                print("DIRECTO: partido no identificado de forma única")

    # ==========================================
    # ACB
    # Fuente oficial ACB
    # ==========================================

    try:
        texto_web = a_texto(
            descargar(URL_ACB)
        )

        resultados_acb = parse_acb(
            texto_web
        )

        print(
            f"ACB: {len(resultados_acb)} "
            "resultados leídos"
        )

        # No aplicar por jornada solamente: puede corresponder a otro partido.
        # ACB Live valida fecha y los dos equipos antes de escribir.
        print("ACB: marcadores generales solo diagnostico; escritura mediante ACB Live")

    except Exception as error:
        print(
            f"ACB: no se pudo actualizar ({error})",
            file=sys.stderr
        )

    # ACB Live: actualizacion solo con coincidencia inequívoca.
    try:
        cambios += actualizar_acb_live(partidos)
    except Exception as error:
        print("ACB LIVE: consulta no disponible:", repr(error))

    # Calendario oficial FEB, independiente de los resultados.
    cambios += actualizar_horarios_lf(partidos)

    # =====================================================
    # LIGA FEMENINA
    # Prioridad:
    # 1. FEB oficial
    # 2. EL PAÍS
    # 3. AS
    # =====================================================

    try:
        resultados_lf_por_fuente = (
            descargar_resultados_lf()
        )

        for partido in partidos:

            if partido.get("c") != "LF":
                continue

            # No sobrescribir resultados ya confirmados.
            if partido.get("res"):
                continue

            resultado = buscar_resultado_lf(
                partido,
                resultados_lf_por_fuente
            )

            if resultado is None:
                continue

            marcador = resultado.get("res")

            if (
                not isinstance(marcador, (tuple, list))
                or len(marcador) != 2
            ):
                continue

            try:
                local = int(marcador[0])
                visitante = int(marcador[1])
            except (TypeError, ValueError):
                continue

            if local == 0 and visitante == 0:
                continue

     

                        # PROTECCIÓN DE FECHA
            # La búsqueda de resultados NO modifica la fecha
            # almacenada en datos.json.
            #
            # La fecha de la fuente se utiliza únicamente
            # para validar que corresponde al mismo partido.
            fecha_calendario = partido.get("d")
            fecha_fuente = resultado.get("d")

            if fecha_fuente and fecha_calendario:
                diferencia_fecha = abs(
                    (
                        datetime.strptime(
                            fecha_fuente,
                            "%Y-%m-%d"
                        ).date()
                        -
                        datetime.strptime(
                            fecha_calendario,
                            "%Y-%m-%d"
                        ).date()
                    ).days
                )

                if diferencia_fecha > 1:
                    print(
                        f"LF J{partido.get('j')}: "
                        f"fecha de fuente rechazada "
                        f"{fecha_fuente}; "
                        f"se conserva {fecha_calendario}"
                    )
                    continue

            partido["res"] = (
                f"{local}-{visitante}"
            )

            if partido.get("cond") == "Local":
                gana = local > visitante
            else:
                gana = visitante > local

            partido["bal"] = (
                "Victoria"
                if gana
                else "Derrota"
            )
            
            # La hora se actualiza por calendario FEB, no por un resultado.

            partido["fuente_resultado"] = (
                resultado.get(
                    "fuente_resultado",
                    "DESCONOCIDA"
                )
            )

            cambios += 1

            print(
                f"LF J{partido.get('j')}: "
                f"{partido.get('loc')} "
                f"{local}-{visitante} "
                f"{partido.get('vis')} "
                f"[{partido['fuente_resultado']}]"
            )

    except Exception as error:
        print(
            f"LF: no se pudo actualizar ({error})",
            file=sys.stderr
        )
    
    cambios += aplicar_manual(partidos)

    if CLASIFICACION.exists():
        clasificacion = json.loads(
            CLASIFICACION.read_text(encoding="utf8")
        )
    else:
        clasificacion = {
            "actualizado": "",
            "ACB": [],
            "LF": [],
            "EU": []
        }

    clasificacion_cambiada = False

    try:
        anterior_acb = clasificacion.get("ACB", [])
        acb, fuente_acb = seleccionar_clasificacion_acb(anterior_acb)
        print(f"Clasificacion ACB: {len(acb)} equipos")
        print("DEBUG ACB CASADEMONT:",
              [e for e in acb if "Casademont" in e.get("equipo", "")])
        if fuente_acb and acb != anterior_acb:
            clasificacion["ACB"] = acb
            clasificacion_cambiada = True
    except Exception as error:
        print(f"Clasificacion ACB: error ({error})", file=sys.stderr)

    try:
        lf = parse_clas_lf(
            a_texto(descargar(URL_CLAS_LF))
        )
        print(f"Clasificación LF: {len(lf)} equipos")

        if len(lf) == 16 and set(e["pos"] for e in lf) == set(range(1, 17)) and all(e["pj"] == e["pg"] + e["pp"] for e in lf):
            if lf != clasificacion.get("LF", []):
                clasificacion["LF"] = lf
                clasificacion_cambiada = True
        else:
            print("LF CLAS: tabla incompleta o incoherente; se conserva anterior")

    except Exception as error:
        print(
            f"Clasificación LF: error ({error})",
            file=sys.stderr
        )
    try:
        html_eu = descargar(URL_CLAS_EU)
        texto_eu = a_texto(html_eu)
        print(f"DEBUG EU: html={len(html_eu)} texto={len(texto_eu)} ZARAG={'ZARAG' in texto_eu}")
        print(f"DEBUG ZARAG: {texto_eu[max(0, texto_eu.find('ZARAG')-100):texto_eu.find('ZARAG')+150]}")
        eu = parse_clas_eu(texto_eu)
        print(f"Clasificación EU: {len(eu)} equipos")

        if eu and all(e["pj"] == e["pg"] + e["pp"] for e in eu):
            if eu != clasificacion.get("EU", []):
                clasificacion["EU"] = eu
                clasificacion_cambiada = True

    except Exception as error:
        print(
            f"Clasificación EU: error ({error})",
            file=sys.stderr
        )
    try:
        html_partidos_eu = descargar(URL_PARTIDOS_EU)
        partidos_eu = parse_partidos_eu(html_partidos_eu)
        print(f"Partidos EU detectados: {len(partidos_eu)}")



        for p in partidos_eu:
            if (
                p.get("codigo_local") == "ZARAG"
                or p.get("codigo_visitante") == "ZARAG"
            ):
                estado_visual = estado_directo_eu(p)

                if estado_visual:
                    print(
                        "ESTADO EU:",
                        estado_visual
                    )
                    
        # Identificación por ID FIBA; nunca emparejar por posición de lista.
        # Los encuentros nuevos solo se incorporan si la fecha es verificable.
        europeos = [p for p in partidos_eu if
                     p.get("codigo_local") == "ZARAG" or
                     p.get("codigo_visitante") == "ZARAG"]
        horarios_scores = {}  # Scores TV devuelve HTTP 403 en GitHub Actions
        for partido_fiba in europeos:
            if not partido_fiba.get("hora"):
                verificada = HORAS_EU_VERIFICADAS.get(str(partido_fiba["id"]))
                if verificada:
                    partido_fiba["hora"] = verificada[1]
            # Solo consultar fichas sin hora y de partidos futuros.
            fecha_fiba = convertir_fecha(partido_fiba.get("fecha"))
            if (not partido_fiba.get("hora") and fecha_fiba
                    and fecha_fiba >= datetime.now(ZoneInfo("Europe/Madrid")).date()):
                partido_fiba["hora"] = consultar_hora_fiba(partido_fiba)
            partido_id = str(partido_fiba["id"])
            fecha = partido_fiba.get("fecha")
            local = normalizar_nombre(partido_fiba["local"])
            visitante = normalizar_nombre(partido_fiba["visitante"])
            candidatos_id = [p for p in partidos if p.get("c") == "EU"
                             and str(p.get("fiba_id", "")) == partido_id]
            candidatos_nombre = [p for p in partidos if p.get("c") == "EU"
                                 and not p.get("fiba_id")
                                 and normalizar_nombre(p.get("loc")) == local
                                 and normalizar_nombre(p.get("vis")) == visitante
                                 and fecha is not None and p.get("d") == fecha]
            if len(candidatos_id) == 1:
                partido_json = candidatos_id[0]
                if fecha and partido_json.get("d") and abs((convertir_fecha(fecha) - convertir_fecha(partido_json["d"])).days) > 30:
                    print("EU ID: fecha discrepante, no se modifica", partido_id)
                    continue
            elif not candidatos_id and len(candidatos_nombre) == 1:
                partido_json = candidatos_nombre[0]
                partido_json["fiba_id"] = partido_id
                cambios += 1
            elif not candidatos_id and not candidatos_nombre and fecha:
                # Si el encuentro ya existe con estos equipos pero otra fecha,
                # evitar crear duplicados sin poder verificar el cambio.
                similares = [p for p in partidos if p.get("c") == "EU"
                             and normalizar_equipo_eu(p.get("loc")) == normalizar_equipo_eu(partido_fiba["local"])
                             and normalizar_equipo_eu(p.get("vis")) == normalizar_equipo_eu(partido_fiba["visitante"])
                             and not p.get("fiba_id")]
                if similares:
                    print("EU SIN ASOCIAR: posible cambio de fecha:", partido_id)
                    continue
                # No crear sin fecha, ni si el identificador ya está en uso.
                if any(str(p.get("fiba_id", "")) == partido_id for p in partidos):
                    print("EU: ID duplicado rechazado", partido_id)
                    continue
                jornadas = [int(p.get("j") or 0) for p in partidos if p.get("c") == "EU"]
                partido_json = {
                    "d": fecha, "t": partido_fiba.get("hora"),
                    "loc": partido_fiba["local"], "vis": partido_fiba["visitante"],
                    "cond": "Local" if partido_fiba["codigo_local"] == "ZARAG" else "Visitante",
                    "riv": partido_fiba["visitante"] if partido_fiba["codigo_local"] == "ZARAG" else partido_fiba["local"],
                    "c": "EU", "j": max(jornadas, default=0) + 1,
                    "res": None, "bal": None, "pr": False,
                    "fiba_id": partido_id, "fase": partido_fiba.get("fase"),
                    "grupo": partido_fiba.get("grupo"),
                }
                partidos.append(partido_json)
                cambios += 1
                print("EU NUEVO PARTIDO:", fecha, partido_json["loc"], partido_json["vis"])
            else:
                print("EU SIN ASOCIAR (fecha o identidad insuficiente):",
                      partido_id, partido_fiba["local"], partido_fiba["visitante"], fecha)
                continue

            # Actualizar fecha/hora solo con dato FIBA verificable y partido identificado.
            if not partido_json.get("res"):
                nueva_fecha = partido_fiba.get("fecha")
                nueva_hora = partido_fiba.get("hora")
                if nueva_fecha and partido_id != "135208" and partido_json.get("d") != nueva_fecha:
                    partido_json["d"] = nueva_fecha
                    cambios += 1
                if nueva_hora and nueva_hora != "00:00" and partido_json.get("t") != nueva_hora:
                    partido_json["t"] = nueva_hora
                    cambios += 1

            puntos_local = partido_fiba.get("puntos_local")
            puntos_visitante = partido_fiba.get("puntos_visitante")
            en_vivo = partido_fiba.get("estado") == "En vivo"
            if en_vivo and puntos_local is not None and puntos_visitante is not None:
                nuevo_directo = {
                    "activo": True, "local": partido_fiba["local"],
                    "visitante": partido_fiba["visitante"],
                    "puntos_local": puntos_local, "puntos_visitante": puntos_visitante,
                    "periodo": partido_fiba.get("periodo"),
                    "reloj": partido_fiba.get("reloj"), "fuente": "FIBA",
                }
                if partido_json.get("directo") != nuevo_directo:
                    partido_json["directo"] = nuevo_directo
                    cambios += 1
                nuevo_estado = {"tipo": "directo", "texto": "EN DIRECTO",
                                "periodo": partido_fiba.get("periodo"),
                                "reloj": partido_fiba.get("reloj")}
                if partido_json.get("estado_visual") != nuevo_estado:
                    partido_json["estado_visual"] = nuevo_estado
                    cambios += 1
            else:
                if partido_json.pop("directo", None) is not None:
                    cambios += 1
                if (partido_json.get("estado_visual") or {}).get("tipo") == "directo":
                    partido_json.pop("estado_visual", None)
                    cambios += 1

            # No alterar resultados anteriores ni aceptar parciales como finales.
            finalizado = partido_fiba.get("estado") == "Finalizado"
            valido = (puntos_local is not None and puntos_visitante is not None
                      and not (puntos_local == 0 and puntos_visitante == 0))
            if finalizado and valido and not partido_json.get("res"):
                resultado = f"{puntos_local}-{puntos_visitante}"
                gana = (puntos_local > puntos_visitante if
                        partido_fiba["codigo_local"] == "ZARAG" else
                        puntos_visitante > puntos_local)
                partido_json["res"] = resultado
                partido_json["bal"] = "Victoria" if gana else "Derrota"
                partido_json["pr"] = str(partido_fiba.get("periodo") or "").upper().startswith("OT")
                partido_json["estado_visual"] = {"tipo": "final", "texto": "FINAL",
                                                 "periodo": None, "reloj": None}
                cambios += 1
                print("EU FINAL:", partido_id, resultado)

        texto_partidos_eu = a_texto(html_partidos_eu)

        print(
            f"DEBUG PARTIDOS EU: "
            f"html={len(html_partidos_eu)} "
            f"texto={len(texto_partidos_eu)} "
            f"ZARAG={'ZARAG' in texto_partidos_eu} "
            f"Play-Ins={'Play-Ins' in texto_partidos_eu}"
        )
        print(f"DEBUG TEXTO PARTIDOS EU: {texto_partidos_eu[:1000]}")
        
        print(f"DEBUG RSC EU: self.__next_f.push={'self.__next_f.push' in html_partidos_eu} id135158={'135158' in html_partidos_eu}")
        pos_135158 = html_partidos_eu.find("135158")
        print(f"DEBUG 135158: {html_partidos_eu[max(0,pos_135158-250):pos_135158+500]}")
    except Exception as error:
        print(
            f"Partidos EU: error ({error})",
            file=sys.stderr
        )
    if clasificacion_cambiada:
        clasificacion["actualizado"] = datetime.now(
            ZoneInfo("Europe/Madrid")
        ).strftime("%d/%m/%Y %H:%M")

        temporal = CLASIFICACION.with_suffix(".json.tmp")
        temporal.write_text(json.dumps(clasificacion, ensure_ascii=False, indent=1), encoding="utf8")
        temporal.replace(CLASIFICACION)

        print("clasificacion.json actualizado")

    # Limpiar duplicados ya guardados, aunque no haya resultados nuevos.
    cambios += eliminar_duplicados_eu(partidos)
    cambios += corregir_metadatos_eu(partidos)

    if args.pos:
        datos["posiciones"] = [
            ["Liga ACB", args.pos[0]],
            ["Liga Femenina", args.pos[1]],
            ["EuroLeague W. (Gr. A)", args.pos[2]]
        ]
        cambios += 1

    if cambios:
        datos["actualizado"] = datetime.now(
            ZoneInfo("Europe/Madrid")
        ).strftime("%d/%m/%Y %H:%M")

        temporal = DATOS.with_suffix(".json.tmp")
        temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf8")
        temporal.replace(DATOS)

    else:
        print("Sin cambios en resultados")


if __name__ == "__main__":
    main()
