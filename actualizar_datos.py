import urllib.parse
from html.parser import HTMLParser
#!/usr/bin/env python3
"""Actualiza resultados y clasificaciones del Casademont Zaragoza."""

import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

AQUI = Path(__file__).parent
DATOS = AQUI / "datos.json"
CLASIFICACION = AQUI / "clasificacion.json"
MANUAL = AQUI / "manual.json"

URL_ACB = "https://www.acb.com/es/liga/equipos/casademont-zaragoza-16/partidos"
URL_CLAS_ACB = "https://as.com/resultados/baloncesto/acb/2026_2027/clasificacion/"
URL_LF = "https://www.feb.es/lfendesa/resultados.aspx"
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

                self.selects[self.select_actual].append(
                (self.option_actual, texto)
                )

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

            if directo:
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
    Primer filtro para Flashscore.
    Comprueba que la página contiene información de Zaragoza.
    Todavía no modifica datos.json.
    """
    texto = a_texto(html)

    nombres_zaragoza = (
        "Casademont Zaragoza",
        "Basket Zaragoza",
        "Zaragoza F",
        "Zaragoza"
    )

    if not any(nombre.lower() in texto.lower() for nombre in nombres_zaragoza):
        return None

    return {
        "estado": "detectado",
        "equipo": "Casademont Zaragoza",
        "texto_encontrado": True
    }
def a_texto(html):
    html = re.sub(
        r"(?is)<(script|style).*?</\1>",
        " ",
        html
    )
    html = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", unescape(html)).strip()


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
        hora = "00:00"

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

        inicio = max(0, encontrado.start() - 1000)

        if indice + 1 < len(coincidencias):
            final = coincidencias[indice + 1].start()
        else:
            final = min(
                len(contenido),
                encontrado.start() + 8000
            )

        fragmento = contenido[inicio:final]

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

        if en_directo:
            estado = "En vivo"
        elif (
            puntos_local is not None
            and puntos_visitante is not None
        ):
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

        ids_encontrados.add(partido_id)

        partidos.append({
            "id": partido_id,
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

def aplicar(partidos, competicion, resultados):
    cambios = 0

    # -----------------------------------------
    # LIGA FEMENINA - Fuente oficial FEB
    # Actualiza fecha, hora y resultado
    # -----------------------------------------
    if competicion == "LF":

        import unicodedata

        def normalizar_equipo(nombre):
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

        for partido in partidos:

            if partido.get("c") != "LF":
                continue

            local_esperado = partido.get("loc", "")
            visitante_esperado = partido.get("vis", "")
            fecha_esperada = partido.get("d")

            if (
                not local_esperado
                or not visitante_esperado
                or not fecha_esperada
            ):
                continue

            local_normalizado = normalizar_equipo(
                local_esperado
            )
            visitante_normalizado = normalizar_equipo(
                visitante_esperado
            )

            coincidencia_valida = None

            for dato in resultados:

                fecha_fuente = dato.get("d")
                bloque = dato.get("bloque", "")

                if not fecha_fuente or not bloque:
                    continue

                # VALIDACIÓN 1:
                # La fecha debe ser exactamente la del calendario 2026/27.
                # Así se impide utilizar el mismo enfrentamiento
                # de una temporada anterior.
                if fecha_fuente != fecha_esperada:
                    continue

                bloque_normalizado = normalizar_equipo(
                    bloque
                )

                # VALIDACIÓN 2:
                # Deben aparecer los dos equipos.
                if local_normalizado not in bloque_normalizado:
                    continue

                if visitante_normalizado not in bloque_normalizado:
                    continue

                # VALIDACIÓN 3:
                # Los equipos deben aparecer en el orden correcto:
                # primero local y después visitante.
                posicion_local = bloque_normalizado.find(
                    local_normalizado
                )
                posicion_visitante = bloque_normalizado.find(
                    visitante_normalizado
                )

                if posicion_local >= posicion_visitante:
                    continue

                # VALIDACIÓN 4:
                # Solo se considera válido un marcador con
                # dos valores numéricos y distinto de 0-0.
                marcador = dato.get("res")

                if marcador is not None:

                    if (
                        not isinstance(marcador, (tuple, list))
                        or len(marcador) != 2
                    ):
                        continue

                    try:
                        puntos_local = int(marcador[0])
                        puntos_visitante = int(marcador[1])
                    except (TypeError, ValueError):
                        continue

                    if (
                        puntos_local == 0
                        and puntos_visitante == 0
                    ):
                        marcador = None
                    else:
                        marcador = (
                            puntos_local,
                            puntos_visitante
                        )

                coincidencia_valida = {
                    "d": fecha_fuente,
                    "t": dato.get("t"),
                    "res": marcador,
                    "fuente": dato.get(
                        "fuente_resultado",
                        "FEB"
                    )
                }

                break

            if coincidencia_valida is None:
                print(
                    f"LF J{partido.get('j')}: "
                    f"sin coincidencia estricta para "
                    f"{local_esperado} - "
                    f"{visitante_esperado} "
                    f"el {fecha_esperada}"
                )
                continue

            nueva_hora = coincidencia_valida.get("t")

            if (
                nueva_hora
                and partido.get("t") != nueva_hora
            ):
                print(
                    f"LF J{partido.get('j')}: "
                    f"hora {partido.get('t')} -> "
                    f"{nueva_hora}"
                )
                partido["t"] = nueva_hora
                cambios += 1

            marcador = coincidencia_valida.get("res")

            if marcador is None:
                print(
                    f"LF J{partido.get('j')}: "
                    "partido localizado, pero sin "
                    "resultado oficial confirmado"
                )
                continue

            # No sobrescribir un resultado que ya existe.
            if partido.get("res"):
                continue

            puntos_local, puntos_visitante = marcador

            partido["res"] = (
                f"{puntos_local}-{puntos_visitante}"
            )

            if partido.get("cond") == "Local":
                gana = puntos_local > puntos_visitante
            else:
                gana = puntos_visitante > puntos_local

            partido["bal"] = (
                "Victoria" if gana else "Derrota"
            )

            partido["fuente_resultado"] = (
                coincidencia_valida["fuente"]
            )

            print(
                f"LF J{partido.get('j')}: "
                f"{local_esperado} "
                f"{puntos_local}-{puntos_visitante} "
                f"{visitante_esperado} "
                f"[{coincidencia_valida['fuente']}]"
            )

            cambios += 1

        return cambios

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

    fuentes_directo_flashscore = (
        ("Flashscore ACB", URL_FLASH_ACB, parse_flashscore_directo),
        ("Flashscore LF", URL_FLASH_LF, parse_flashscore_directo),
        ("Flashscore EU", URL_FLASH_EU, parse_flashscore_directo),
    )

    directo_prueba = buscar_directo_en_fuentes(
        fuentes_directo_flashscore
    )

    print(f"PRUEBA DIRECTO: {directo_prueba}")
        
    fuentes_resultados = (
        ("ACB", URL_ACB, parse_acb, "ACB"),
        ("LF", URL_LF, parse_lf, "LF"),
    )
    for nombre, url, parser, competicion in fuentes_resultados:
        try:
            if nombre == "LF":
                fuente_lf, texto_web = descargar_lf_multifuente()
                resultados = parser(texto_web, fuente_lf)

            if False and fuente_lf == "EL PAÍS":    
                try:
                    texto_feb = a_texto(
                        descargar(URL_LF)
                    )

                    resultados_feb = parse_lf_feb_respaldo(
                        texto_feb
                    )

                    completados_feb = 0

                    for dato in resultados:
                        if dato.get("res") is not None:
                            continue

                        jornada = dato.get("jornada")
                        bloque = dato.get("bloque", "").lower()

                        for respaldo in resultados_feb:
                            bloque_feb = respaldo.get(
                                "bloque", ""
                            ).lower()

                            if (
                                "casademont zaragoza" in bloque
                                and
                                "casademont zaragoza" in bloque_feb
                                and
                                respaldo.get("res") is not None
                            ):
                                dato["res"] = respaldo["res"]
                                dato["fuente_resultado"] = "FEB"
                                completados_feb += 1
                                break

                    print(
                        f"LF: {completados_feb} resultados "
                        "pendientes completados con FEB"
                    )

                except Exception as error:
                    print(
                        f"LF: respaldo FEB no disponible ({error})",
                        file=sys.stderr
                    )

            else:
                texto_web = a_texto(descargar(url))
                resultados = parser(texto_web)
    
            print(
                f"{nombre}: {len(resultados)} "
                "resultados leídos"
            )
    
            cambios += aplicar(
                partidos,
                competicion,
                resultados
            )
    
        except Exception as error:
            print(
                f"{nombre}: no se pudo actualizar ({error})",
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
        acb = parse_clas_acb(
            a_texto(descargar(URL_CLAS_ACB))
        )
        print(f"Clasificación ACB: {len(acb)} equipos")

        if acb:
            clasificacion["ACB"] = acb
            clasificacion_cambiada = True

    except Exception as error:
        print(
            f"Clasificación ACB: error ({error})",
            file=sys.stderr
        )

    try:
        lf = parse_clas_lf(
            a_texto(descargar(URL_CLAS_LF))
        )
        print(f"Clasificación LF: {len(lf)} equipos")

        if lf:
            clasificacion["LF"] = lf
            clasificacion_cambiada = True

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

        if eu:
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
            if p["codigo_local"] == "ZARAG" or p["codigo_visitante"] == "ZARAG":
                print(f"DEBUG ZARAG PARTIDO: {p}")
                partidos_zaragoza_eu = sorted(
            [
                p for p in partidos_eu
                if (
                    p["codigo_local"] == "ZARAG"
                    or p["codigo_visitante"] == "ZARAG"
                )
            ],
            key=lambda p: int(p["id"])
        )

        calendario_zaragoza_eu = sorted(
            [
                p for p in partidos
                if p.get("c") == "EU"
            ],
            key=lambda p: int(p.get("j", 0))
        )

        for partido_json, partido_fiba in zip(
            calendario_zaragoza_eu,
            partidos_zaragoza_eu
        ):
            puntos_local = partido_fiba["puntos_local"]
            puntos_visitante = partido_fiba["puntos_visitante"]

            if puntos_local is None or puntos_visitante is None:
                continue

            # PARTIDO EN DIRECTO
            if partido_fiba["estado"] == "En vivo":
                nuevo_directo = {
                    "activo": True,
                    "local": partido_fiba["local"],
                    "visitante": partido_fiba["visitante"],
                    "puntos_local": puntos_local,
                    "puntos_visitante": puntos_visitante,
                    "periodo": partido_fiba.get("periodo", ""),
                    "reloj": partido_fiba.get("reloj", "")
                }

                if partido_json.get("directo") != nuevo_directo:
                    partido_json["directo"] = nuevo_directo
                    cambios += 1

                    print(
                        "EU EN DIRECTO: "
                        f"{partido_fiba['periodo']} "
                        f"{partido_fiba['reloj']} "
                        f"{partido_fiba['local']} "
                        f"{puntos_local}-{puntos_visitante} "
                        f"{partido_fiba['visitante']}"
                    )

                continue

            # Ya no esta en directo
            if partido_json.get("directo"):
                partido_json.pop("directo", None)
                cambios += 1

            # Partido programado
            if partido_fiba["estado"] != "Finalizado":
                continue

            # Evitar el 0-0 provisional de FIBA
            if puntos_local == 0 and puntos_visitante == 0:
                if partido_json.get("res") == "0-0":
                    partido_json["res"] = None
                    partido_json["bal"] = None
                    partido_json["pr"] = False
                    cambios += 1
                    print(
                        "EU limpiado 0-0: "
                        f"J{partido_json.get('j')}"
                    )
                continue

            # Partido finalizado
            nuevo_resultado = (
                f"{puntos_local}-{puntos_visitante}"
            )

            if partido_fiba["codigo_local"] == "ZARAG":
                victoria = puntos_local > puntos_visitante
            else:
                victoria = puntos_visitante > puntos_local

            nuevo_balance = (
                "Victoria" if victoria else "Derrota"
            )

            nueva_prorroga = (
                partido_fiba["periodo"]
                .upper()
                .startswith("OT")
            )

            if (
                partido_json.get("res") != nuevo_resultado
                or partido_json.get("bal") != nuevo_balance
                or partido_json.get("pr") != nueva_prorroga
            ):
                partido_json["res"] = nuevo_resultado
                partido_json["bal"] = nuevo_balance
                partido_json["pr"] = nueva_prorroga

                cambios += 1

                print(
                    "EU actualizado: "
                    f"J{partido_json.get('j')} "
                    f"{partido_fiba['local']} "
                    f"{nuevo_resultado} "
                    f"{partido_fiba['visitante']} "
                    f"{nuevo_balance}"
                )


            

                print(
                    "EU actualizado: "
                    f"J{partido_json.get('j')} "
                    f"{partido_fiba['local']} "
                    f"{nuevo_resultado} "
                    f"{partido_fiba['visitante']}"
                )

                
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

        CLASIFICACION.write_text(
            json.dumps(
                clasificacion,
                ensure_ascii=False,
                indent=1
            ),
            encoding="utf8"
        )

        print("clasificacion.json actualizado")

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

        DATOS.write_text(
            json.dumps(
                datos,
                ensure_ascii=False,
                indent=1
            ),
            encoding="utf8"
        )

    else:
        print("Sin cambios en resultados")


if __name__ == "__main__":
    main()
