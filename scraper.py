#!/usr/bin/env python3
"""
Coletor de anuncios de aluguel residencial no Rio de Janeiro.

Fontes: VivaReal e QuintoAndar.
Dependencias: nenhuma (apenas biblioteca padrao do Python 3.8+).

Uso:
    python scraper.py
    python scraper.py --bairros copacabana,tijuca --paginas 2
    python scraper.py --fonte vivareal
"""

import argparse
import csv
import gzip
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip",
    "sec-ch-ua": '"Chromium";v="131", "Not_A Brand";v="24", "Google Chrome";v="131"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}

# Bairros: "vivareal" e a parte final da URL apos /aluguel/rj/rio-de-janeiro/
# (zona/bairro). "qa" e o slug usado pelo QuintoAndar.
BAIRROS = [
    {"nome": "Copacabana",              "zona": "Zona Sul",    "vivareal": "zona-sul/copacabana",            "qa": "copacabana"},
    {"nome": "Ipanema",                 "zona": "Zona Sul",    "vivareal": "zona-sul/ipanema",               "qa": "ipanema"},
    {"nome": "Leblon",                  "zona": "Zona Sul",    "vivareal": "zona-sul/leblon",                "qa": "leblon"},
    {"nome": "Botafogo",                "zona": "Zona Sul",    "vivareal": "zona-sul/botafogo",              "qa": "botafogo"},
    {"nome": "Flamengo",                "zona": "Zona Sul",    "vivareal": "zona-sul/flamengo",              "qa": "flamengo"},
    {"nome": "Laranjeiras",             "zona": "Zona Sul",    "vivareal": "zona-sul/laranjeiras",           "qa": "laranjeiras"},
    {"nome": "Tijuca",                  "zona": "Zona Norte",  "vivareal": "zona-norte/tijuca",              "qa": "tijuca"},
    {"nome": "Méier",                   "zona": "Zona Norte",  "vivareal": "zona-norte/meier",               "qa": "meier"},
    {"nome": "Vila Isabel",             "zona": "Zona Norte",  "vivareal": "zona-norte/vila-isabel",         "qa": "vila-isabel"},
    {"nome": "Maracanã",                "zona": "Zona Norte",  "vivareal": "zona-norte/maracana",            "qa": "maracana"},
    {"nome": "São Cristóvão",           "zona": "Zona Norte",  "vivareal": "zona-norte/sao-cristovao",       "qa": "sao-cristovao"},
    {"nome": "Barra da Tijuca",         "zona": "Zona Oeste",  "vivareal": "zona-oeste/barra-da-tijuca",     "qa": "barra-da-tijuca"},
    {"nome": "Recreio dos Bandeirantes", "zona": "Zona Oeste", "vivareal": "zona-oeste/recreio-dos-bandeirantes", "qa": "recreio-dos-bandeirantes"},
    {"nome": "Jacarepaguá",             "zona": "Zona Oeste",  "vivareal": "zona-oeste/jacarepagua",         "qa": "jacarepagua"},
    {"nome": "Centro",                  "zona": "Centro",      "vivareal": "zona-central/centro",            "qa": "centro"},
    {"nome": "Glória",                  "zona": "Centro",      "vivareal": "zona-sul/gloria",                "qa": "gloria"},
    {"nome": "Santa Teresa",            "zona": "Centro",      "vivareal": "zona-central/santa-teresa",      "qa": "santa-teresa"},
]

RAIZ = os.path.dirname(os.path.abspath(__file__))
DIR_DADOS = os.path.join(RAIZ, "dados")

CAMPOS = [
    "fonte", "id", "tipo", "bairro", "zona", "rua", "numero", "lat", "lon",
    "area_m2", "quartos", "suites", "banheiros", "vagas",
    "aluguel", "condominio", "iptu", "total", "preco_m2",
    "condominio_inclui_iptu", "anunciante", "url", "coletado_em",
]


# ---------------------------------------------------------------- rede

def http_get(url, referer=None, validador=None, tentativas=5):
    """Baixa uma pagina com retry e backoff. Retorna None se falhar."""
    headers = dict(HEADERS)
    if referer:
        headers["Referer"] = referer

    for tentativa in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                bruto = resp.read()
                if "gzip" in (resp.headers.get("Content-Encoding") or "").lower():
                    bruto = gzip.decompress(bruto)
                html = bruto.decode("utf-8", "replace")
            if validador and not validador(html):
                raise ValueError("conteudo incompleto (throttle?)")
            return html
        except urllib.error.HTTPError as exc:
            if exc.code not in (403, 429, 500, 502, 503, 504):
                print(f"    ! HTTP {exc.code} em {url}")
                return None
            espera = min(2 ** tentativa, 15)
        except Exception as exc:  # timeout, conexao, validacao
            espera = min(2 ** tentativa, 15)
        if tentativa < tentativas - 1:
            time.sleep(espera)
    print(f"    ! desisti de {url}")
    return None


# ---------------------------------------------------------------- VivaReal

def _rsc_buffer(html):
    partes = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html)
    pedacos = []
    for parte in partes:
        try:
            pedacos.append(json.loads('"' + parte + '"'))
        except json.JSONDecodeError:
            continue
    return "".join(pedacos)


def _primeiro(lista):
    if isinstance(lista, list) and lista:
        return lista[0]
    return None


def _parse_vivareal_ld(html, bairro, zona, coletado_em):
    """Fallback: extrai do JSON-LD (menos campos, mas presente quando o RSC falha)."""
    registros = []
    for bloco in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        if '"ItemList"' not in bloco:
            continue
        try:
            lista = json.loads(bloco)
        except json.JSONDecodeError:
            continue
        for elemento in lista.get("itemListElement", []):
            item = elemento.get("item") or {}
            tipo_schema = item.get("additionalType") or ""
            if not tipo_schema.endswith(("Apartment", "House", "Condominium", "Unit")):
                continue
            oferta = item.get("offers") or {}
            aluguel = oferta.get("price")
            if not aluguel:
                continue
            adicional = oferta.get("additionalProperty") or {}
            condominio = adicional.get("value") if adicional.get("name") == "Condominium Fee" else 0
            ender = item.get("address") or {}
            area = ((item.get("floorSize") or {}).get("value"))
            aluguel = int(aluguel)
            condominio = int(condominio or 0)
            registros.append({
                "fonte": "VivaReal",
                "id": str(item.get("@id") or ""),
                "tipo": tipo_schema.rsplit("/", 1)[-1].upper(),
                "bairro": bairro,
                "zona": zona,
                "rua": ender.get("streetAddress") or "",
                "numero": "",
                "lat": None,
                "lon": None,
                "area_m2": area,
                "quartos": item.get("numberOfBedrooms"),
                "suites": None,
                "banheiros": item.get("numberOfBathroomsTotal"),
                "vagas": None,
                "aluguel": aluguel,
                "condominio": condominio,
                "iptu": 0,
                "total": aluguel + condominio,
                "preco_m2": round(aluguel / area, 2) if area else None,
                "condominio_inclui_iptu": False,
                "anunciante": "",
                "url": oferta.get("url") or item.get("url") or "",
                "coletado_em": coletado_em,
            })
    return registros


def _extrair_listings(buf):
    """Varre o buffer RSC e devolve o primeiro array de dicionarios sob 'listings'."""
    marcador = '"listings":['
    decodificador = json.JSONDecoder()
    inicio = 0
    while True:
        idx = buf.find(marcador, inicio)
        if idx < 0:
            return None
        pos = idx + len(marcador) - 1  # aponta para o '['
        try:
            valor, _ = decodificador.raw_decode(buf[pos:])
        except json.JSONDecodeError:
            inicio = idx + len(marcador)
            continue
        if isinstance(valor, list) and valor and isinstance(valor[0], dict):
            return valor
        inicio = idx + len(marcador)


def parse_vivareal(html, bairro, zona, coletado_em):
    anuncios = _extrair_listings(_rsc_buffer(html))
    if not anuncios:
        return _parse_vivareal_ld(html, bairro, zona, coletado_em)

    registros = []
    for anuncio in anuncios:
        if not isinstance(anuncio, dict):
            continue
        if anuncio.get("usageType") != "RESIDENTIAL":
            continue
        aluguel = ((anuncio.get("prices") or {}).get("rental") or {}).get("value")
        if not aluguel:
            continue

        amen = anuncio.get("amenities") or {}
        ender = anuncio.get("address") or {}
        coord = ender.get("coordinates") or {}
        condominio = ((anuncio.get("prices") or {}).get("rental") or {}).get("condominium")
        iptu = ((anuncio.get("prices") or {}).get("rental") or {}).get("iptu")

        area = _primeiro(amen.get("usableAreas"))
        total = aluguel + (condominio or 0) + (iptu or 0)

        registros.append({
            "fonte": "VivaReal",
            "id": str(anuncio.get("id") or ""),
            "tipo": anuncio.get("unitType") or "",
            "bairro": ender.get("neighborhood") or bairro,
            "zona": zona,
            "rua": ender.get("street") or "",
            "numero": ender.get("streetNumber") or "",
            "lat": coord.get("latitude"),
            "lon": coord.get("longitude"),
            "area_m2": area,
            "quartos": _primeiro(amen.get("bedrooms")),
            "suites": _primeiro(amen.get("suites")),
            "banheiros": _primeiro(amen.get("bathrooms")),
            "vagas": _primeiro(amen.get("parkingSpaces")),
            "aluguel": aluguel,
            "condominio": condominio if condominio is not None else 0,
            "iptu": iptu if iptu is not None else 0,
            "total": total,
            "preco_m2": round(aluguel / area, 2) if area else None,
            "condominio_inclui_iptu": False,
            "anunciante": (anuncio.get("advertiser") or {}).get("name") or "",
            "url": anuncio.get("href") or "",
            "coletado_em": coletado_em,
        })
    return registros


# ---------------------------------------------------------------- QuintoAndar

def parse_quintoandar(html, bairro, zona, coletado_em):
    match = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
        html, re.S,
    )
    if not match:
        return []
    try:
        dados = json.loads(match.group(1))
        casas = dados["props"]["pageProps"]["initialState"]["houses"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return []

    registros = []
    for casa in casas.values():
        if not isinstance(casa, dict):
            continue
        if not casa.get("forRent") or casa.get("forSale"):
            continue
        aluguel = casa.get("rentPrice")
        if not aluguel:
            continue

        # condoIptu combina condominio + IPTU; nao vem separado.
        condominio = casa.get("condoIptu") or 0
        area = casa.get("area")
        ender = casa.get("address") or {}

        registros.append({
            "fonte": "QuintoAndar",
            "id": str(casa.get("id") or ""),
            "tipo": casa.get("type") or "",
            "bairro": casa.get("neighbourhood") or casa.get("regionName") or bairro,
            "zona": zona,
            "rua": ender.get("address") or "",
            "numero": "",
            "lat": None,
            "lon": None,
            "area_m2": area,
            "quartos": casa.get("bedrooms"),
            "suites": None,
            "banheiros": casa.get("bathrooms"),
            "vagas": casa.get("parkingSpots"),
            "aluguel": aluguel,
            "condominio": condominio,
            "iptu": None,
            "total": aluguel + condominio,
            "preco_m2": round(aluguel / area, 2) if area else None,
            "condominio_inclui_iptu": True,
            "anunciante": "QuintoAndar",
            "url": f"https://www.quintoandar.com.br/imovel/{casa.get('id')}/alugar",
            "coletado_em": coletado_em,
        })
    return registros


# ---------------------------------------------------------------- coleta

def url_vivareal(bairro, pagina, quartos=0, aluguel_max=0):
    """Monta a URL de busca do VivaReal.

    Atencao: o robots.txt do VivaReal proibe os parametros `quartos=` e `precoMaximo=`
    (Disallow: *quartos=*, Disallow: *precoMaximo=*). Por isso esses filtros so entram
    na URL quando o usuario pede explicitamente (--filtros-url). O padrao e coletar a
    busca "crua" (permitida) e aplicar o filtro localmente.
    """
    base = f"https://www.vivareal.com.br/aluguel/rj/rio-de-janeiro/{bairro['vivareal']}/"
    params = []
    if quartos:
        params.append(f"quartos={quartos}")
    if aluguel_max:
        params.append(f"precoMaximo={int(aluguel_max)}")
    if pagina > 1:
        params.append(f"pagina={pagina}")
    return base + ("?" + "&".join(params) if params else "")


def url_quintoandar(bairro, pagina):
    # O QuintoAndar ignora quartos/precoMaximo na URL; o filtro e aplicado depois.
    base = f"https://www.quintoandar.com.br/alugar/imovel/{bairro['qa']}-rio-de-janeiro-rj-brasil"
    return base if pagina == 1 else f"{base}?pag={pagina}"


def coletar(bairros, paginas, fontes, pausa, quartos=0, aluguel_max=0):
    coletado_em = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    vistos = set()
    registros = []

    for bairro in bairros:
        print(f"[{bairro['nome']}]")

        if "vivareal" in fontes:
            for pagina in range(1, paginas + 1):
                html = http_get(
                    url_vivareal(bairro, pagina, quartos, aluguel_max),
                    referer="https://www.vivareal.com.br/",
                    validador=lambda h: "self.__next_f" in h and len(h) > 300_000,
                )
                novos = parse_vivareal(html, bairro["nome"], bairro["zona"], coletado_em) if html else []
                qtd = _acrescentar(registros, vistos, novos)
                print(f"  VivaReal pag {pagina}: {qtd} novos")
                if html is None:
                    break
                time.sleep(pausa)

        if "quintoandar" in fontes:
            for pagina in range(1, paginas + 1):
                html = http_get(
                    url_quintoandar(bairro, pagina),
                    referer="https://www.quintoandar.com.br/",
                    validador=lambda h: "__NEXT_DATA__" in h and len(h) > 100_000,
                )
                novos = parse_quintoandar(html, bairro["nome"], bairro["zona"], coletado_em) if html else []
                qtd = _acrescentar(registros, vistos, novos)
                print(f"  QuintoAndar pag {pagina}: {qtd} novos")
                if html is None:
                    break
                time.sleep(pausa)

    return registros


TIPOS_DESCARTADOS = {
    "land", "residential_allotment_land", "parking_space", "business",
    "building", "residential_building", "office", "store", "warehouse",
    "galpao", "ponto_comercial", "sala_comercial", "garagem",
}


def normalizar_tipo(tipo):
    """Unifica o vocabulario de tipos. Retorna None para tipos nao residenciais."""
    if not tipo:
        return None
    chave = str(tipo).strip().lower().replace(" ", "_")
    if chave in TIPOS_DESCARTADOS:
        return None
    mapa = {
        "apartment": "Apartamento", "apartamento": "Apartamento",
        "penthouse": "Cobertura", "cobertura": "Cobertura",
        "home": "Casa", "house": "Casa", "casa": "Casa",
        "casa_condominio": "Casa", "casacondominio": "Casa",
        "casa-de-condominio": "Casa", "sobrado": "Casa", "cottage": "Casa",
        "village_house": "Casa", "two_story_house": "Casa",
        "single_storey_house": "Casa", "condominium": "Casa",
        "studio": "Studio/Kitnet", "studiooukitchenette": "Studio/Kitnet",
        "studio/kitnet": "Studio/Kitnet", "studio/kitchenette": "Studio/Kitnet",
        "kitnet": "Studio/Kitnet", "kitchenette": "Studio/Kitnet",
        "flat": "Flat", "loft": "Loft", "duplex": "Duplex",
    }
    return mapa.get(chave, str(tipo).strip().capitalize())


def _txt(valor):
    if valor is None:
        return ""
    texto = str(valor).strip()
    return "" if texto.lower() in {"undefined", "null", "none", "$undefined"} else texto


def sanitizar(registro):
    """Normaliza campos de texto que os portais as vezes enviam como 'undefined'."""
    for campo in ("rua", "numero", "anunciante", "bairro", "tipo"):
        registro[campo] = _txt(registro.get(campo))
    return registro


def registro_valido(registro):
    """Descarta anuncios com valores claramente inconsistentes (erro do anunciante)."""
    aluguel = registro.get("aluguel")
    if not aluguel or aluguel <= 0:
        return False
    condominio = registro.get("condominio") or 0
    iptu = registro.get("iptu") or 0
    if condominio > 20_000 or condominio > 3 * aluguel + 2_000:
        return False
    if iptu > 15_000:
        return False
    if (registro.get("total") or 0) > 200_000:
        return False
    area = registro.get("area_m2")
    if area is not None and area < 8:
        return False
    return True


def _acrescentar(registros, vistos, novos):
    adicionados = 0
    for registro in novos:
        chave = (registro["fonte"], registro["id"])
        if chave in vistos:
            continue
        if not registro_valido(registro):
            continue
        sanitizar(registro)
        tipo = normalizar_tipo(registro["tipo"])
        if tipo is None:
            continue
        registro["tipo"] = tipo
        vistos.add(chave)
        registros.append(registro)
        adicionados += 1
    return adicionados


# ---------------------------------------------------------------- saida

def salvar_csv(registros, caminho):
    with open(caminho, "w", newline="", encoding="utf-8-sig") as arq:
        escritor = csv.DictWriter(arq, fieldnames=CAMPOS, delimiter=";")
        escritor.writeheader()
        for registro in registros:
            escritor.writerow({campo: registro.get(campo) for campo in CAMPOS})


def _media(valores):
    valores = [v for v in valores if v is not None]
    return round(sum(valores) / len(valores), 2) if valores else None


def _mediana(valores):
    valores = sorted(v for v in valores if v is not None)
    if not valores:
        return None
    meio = len(valores) // 2
    if len(valores) % 2:
        return round(valores[meio], 2)
    return round((valores[meio - 1] + valores[meio]) / 2, 2)


def resumo_por_bairro(registros):
    grupos = {}
    for registro in registros:
        grupos.setdefault(registro["bairro"], []).append(registro)

    linhas = []
    for bairro, itens in sorted(grupos.items()):
        linhas.append({
            "bairro": bairro,
            "zona": itens[0]["zona"],
            "imoveis": len(itens),
            "aluguel_medio": _media([i["aluguel"] for i in itens]),
            "aluguel_mediano": _mediana([i["aluguel"] for i in itens]),
            "condominio_medio": _media([i["condominio"] for i in itens]),
            "total_medio": _media([i["total"] for i in itens]),
            "preco_m2_medio": _media([i["preco_m2"] for i in itens]),
            "quartos_medio": _media([i["quartos"] for i in itens]),
            "area_media_m2": _media([i["area_m2"] for i in itens]),
        })
    return linhas


def salvar_csv_resumo(linhas, caminho):
    campos = list(linhas[0].keys()) if linhas else ["bairro"]
    with open(caminho, "w", newline="", encoding="utf-8-sig") as arq:
        escritor = csv.DictWriter(arq, fieldnames=campos, delimiter=";")
        escritor.writeheader()
        escritor.writerows(linhas)


def _slug(texto):
    """Minusculas sem acentos, para comparar nomes de bairro digitados pelo usuario."""
    decomposto = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return sem_acento.lower().strip()


def aplicar_filtros(registros, quartos_min=0, total_max=0):
    """Aplica os filtros de perfil: minimo de quartos e teto de custo total mensal."""
    filtrados = []
    for registro in registros:
        if quartos_min and (registro.get("quartos") is None or registro["quartos"] < quartos_min):
            continue
        if total_max and (registro.get("total") is None or registro["total"] > total_max):
            continue
        filtrados.append(registro)
    return filtrados


def main():
    parser = argparse.ArgumentParser(description="Coleta anuncios de aluguel no Rio de Janeiro.")
    parser.add_argument("--bairros", help="Lista de bairros separados por virgula (padrao: todos).")
    parser.add_argument("--paginas", type=int, default=3, help="Paginas por bairro (padrao: 3).")
    parser.add_argument("--fonte", choices=["vivareal", "quintoandar", "ambos"], default="ambos")
    parser.add_argument("--pausa", type=float, default=1.0, help="Pausa entre requisicoes em segundos.")
    parser.add_argument("--quartos", type=int, default=0, help="Minimo de quartos (padrao: sem filtro).")
    parser.add_argument("--total-max", type=float, default=0,
                        help="Custo total mensal maximo (aluguel + condominio + IPTU).")
    parser.add_argument("--sufixo", default="", help="Sufixo para os arquivos de saida.")
    parser.add_argument("--filtros-url", action="store_true",
                        help="Envia quartos/precoMaximo na URL do VivaReal. Desligado por "
                             "padrao porque o robots.txt do VivaReal proibe esses parametros.")
    args = parser.parse_args()

    if args.bairros:
        desejados = {_slug(n) for n in args.bairros.split(",")}
        bairros = [b for b in BAIRROS if _slug(b["nome"]) in desejados]
        faltando = desejados - {_slug(b["nome"]) for b in bairros}
        if faltando:
            print(f"Bairros nao reconhecidos: {', '.join(sorted(faltando))}")
            print("Disponiveis:")
            for b in BAIRROS:
                print("  -", b["nome"])
        if not bairros:
            return 1
    else:
        bairros = BAIRROS

    fontes = ["vivareal", "quintoandar"] if args.fonte == "ambos" else [args.fonte]

    os.makedirs(DIR_DADOS, exist_ok=True)
    inicio = time.time()
    registros = coletar(
        bairros, args.paginas, fontes, args.pausa,
        quartos=args.quartos if args.filtros_url else 0,
        aluguel_max=args.total_max if args.filtros_url else 0,
    )

    if not registros:
        print("\nNenhum registro coletado.")
        return 1

    total_bruto = len(registros)

    # Os portais mostram imoveis de bairros vizinhos nas paginas de busca;
    # aqui mantemos apenas os bairros efetivamente pedidos.
    if args.bairros:
        alvo = {_slug(b["nome"]) for b in bairros}
        antes = len(registros)
        registros = [r for r in registros if _slug(r.get("bairro", "")) in alvo]
        if antes != len(registros):
            print(f"Bairros vizinhos removidos: {antes - len(registros)} registros")

    registros = aplicar_filtros(registros, args.quartos, args.total_max)
    if not registros:
        print("\nNenhum imovel passou pelos filtros de perfil.")
        return 1

    sufixo = f"_{args.sufixo}" if args.sufixo else ""
    caminho_json = os.path.join(DIR_DADOS, f"imoveis{sufixo}.json")
    with open(caminho_json, "w", encoding="utf-8") as arq:
        json.dump(registros, arq, ensure_ascii=False, indent=1)

    caminho_csv = os.path.join(DIR_DADOS, f"imoveis_rio{sufixo}.csv")
    salvar_csv(registros, caminho_csv)

    caminho_resumo = os.path.join(DIR_DADOS, f"resumo_bairros{sufixo}.csv")
    salvar_csv_resumo(resumo_por_bairro(registros), caminho_resumo)

    duracao = round(time.time() - inicio, 1)
    if total_bruto != len(registros):
        print(f"\nFiltros de perfil: {total_bruto} coletados -> {len(registros)} mantidos")
    print(f"{len(registros)} imoveis em {len({r['bairro'] for r in registros})} bairros ({duracao}s)")
    print(f"  {caminho_json}")
    print(f"  {caminho_csv}")
    print(f"  {caminho_resumo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
