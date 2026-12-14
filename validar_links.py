#!/usr/bin/env python3
"""
Valida os links dos anuncios coletados.

Regra conservadora: somente 404/410 marcam um anuncio como encerrado. Qualquer outra
resposta (403, 429, timeout, 5xx) e classificada como "indeterminado" e nunca escondida
no painel -- inclusive porque portais como o VivaReal as vezes respondem 504 para
requisicoes automaticas em paginas que abrem normalmente no navegador.

Uso:
    python validar_links.py
    python validar_links.py --entrada dados/imoveis_filtrado.json --workers 4
"""

import argparse
import json
import os
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

import scraper

RAIZ = os.path.dirname(os.path.abspath(__file__))


def salvar(caminho, itens, entrada):
    """Grava o resultado parcial (chamado durante a execucao, nao so no fim)."""
    with open(caminho, "w", encoding="utf-8") as arq:
        json.dump({
            "verificado_em": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "entrada": os.path.basename(entrada),
            "itens": itens,
        }, arq, ensure_ascii=False, indent=1)


def _requisicao(url, metodo, timeout):
    headers = dict(scraper.HEADERS)
    headers.pop("Accept-Encoding", None)
    headers["Referer"] = f"{urlparse(url).scheme}://{urlparse(url).netloc}/"
    req = urllib.request.Request(url, headers=headers, method=metodo)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if metodo == "GET":
            resp.read(65536)  # nao baixa a pagina inteira
        return resp.status


def _tentar(url, timeout):
    """Uma tentativa: HEAD e, se recusado, GET parcial. Retorna o codigo HTTP."""
    codigo = None
    try:
        codigo = _requisicao(url, "HEAD", timeout)
    except urllib.error.HTTPError as exc:
        codigo = exc.code
    except Exception:
        codigo = None

    if codigo is None or codigo in (400, 403, 405, 501):
        try:
            codigo = _requisicao(url, "GET", timeout)
        except urllib.error.HTTPError as exc:
            codigo = exc.code
        except Exception:
            codigo = None
    return codigo


def checar(url, timeout=20, tentativas=2):
    """Retorna (status, http). status: ativo | encerrado | indeterminado.

    Em 429/5xx espera e tenta de novo: rate limit nao significa anuncio morto.
    """
    codigo = None
    for tentativa in range(tentativas):
        codigo = _tentar(url, timeout)
        if codigo is not None and 200 <= codigo < 400:
            break
        if codigo in (404, 410):
            break
        if codigo in (429, 500, 502, 503, 504) and tentativa < tentativas - 1:
            time.sleep(3)
            continue
        break

    if codigo is None:
        return "indeterminado", None
    if codigo in (404, 410):
        return "encerrado", codigo
    if 200 <= codigo < 400:
        return "ativo", codigo
    return "indeterminado", codigo


def validar(registros, workers, timeout, pausa, caminho_saida, nome_entrada,
            anteriores=None, reverificar=False):
    itens_unicos = {}
    for registro in registros:
        chave = f"{registro['fonte']}:{registro['id']}"
        if chave not in itens_unicos and registro.get("url"):
            itens_unicos[chave] = registro["url"]

    resultado = dict(anteriores or {})
    pendentes = [
        (chave, url) for chave, url in itens_unicos.items()
        if reverificar or chave not in resultado or resultado[chave].get("status") == "indeterminado"
    ]

    por_host = {}
    for chave, url in pendentes:
        por_host.setdefault(urlparse(url).netloc, []).append((chave, url))

    total = len(itens_unicos)
    print(f"{total} links no arquivo | {len(pendentes)} a verificar "
          f"({total - len(pendentes)} reaproveitados)")

    trava = threading.Lock()
    contador = {"n": 0}
    inicio = time.time()

    def processar_host(lista):
        ritmo = pausa
        for chave, url in lista:
            status, codigo = checar(url, timeout)
            with trava:
                resultado[chave] = {"status": status, "http": codigo}
                contador["n"] += 1
                feitos = contador["n"]
                if feitos % 5 == 0:
                    salvar(caminho_saida, resultado, nome_entrada)
            if codigo == 429:
                ritmo = min(ritmo * 1.6 + 0.4, 6.0)
            else:
                ritmo = max(pausa, ritmo * 0.9)
            if feitos % 10 == 0:
                print(f"  ... {feitos}/{len(pendentes)} (ritmo {ritmo:.1f}s)")
            time.sleep(ritmo)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futuros = [executor.submit(processar_host, lista) for lista in por_host.values()]
        for futuro in futuros:
            futuro.result()

    duracao = round(time.time() - inicio, 1)
    contagem = {"ativo": 0, "encerrado": 0, "indeterminado": 0}
    for item in resultado.values():
        contagem[item.get("status", "indeterminado")] += 1

    print(f"\n{len(pendentes)} links verificados em {duracao}s ({total} no total)")
    print(f"  ativo         {contagem['ativo']}")
    print(f"  encerrado     {contagem['encerrado']}")
    print(f"  indeterminado {contagem['indeterminado']}")
    return resultado


def main():
    parser = argparse.ArgumentParser(description="Valida os links dos anuncios coletados.")
    parser.add_argument("--entrada", default=os.path.join(RAIZ, "dados", "imoveis_filtrado.json"))
    parser.add_argument("--saida", default=os.path.join(RAIZ, "dados", "links_status.json"))
    parser.add_argument("--workers", type=int, default=2,
                        help="Hosts processados em paralelo (padrao: 2).")
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--pausa", type=float, default=0.6,
                        help="Pausa base entre requisicoes do mesmo host, em segundos.")
    parser.add_argument("--reverificar", action="store_true",
                        help="Revalida tudo, inclusive links ja marcados como ativos.")
    args = parser.parse_args()

    with open(args.entrada, encoding="utf-8") as arq:
        registros = json.load(arq)

    anteriores = {}
    if os.path.exists(args.saida) and not args.reverificar:
        try:
            with open(args.saida, encoding="utf-8") as arq:
                conteudo = json.load(arq)
            if conteudo.get("entrada") == os.path.basename(args.entrada):
                anteriores = conteudo.get("itens", {})
        except (json.JSONDecodeError, OSError):
            anteriores = {}

    os.makedirs(os.path.dirname(args.saida) or ".", exist_ok=True)
    resultado = validar(registros, args.workers, args.timeout, args.pausa,
                        args.saida, os.path.basename(args.entrada), anteriores)

    salvar(args.saida, resultado, args.entrada)
    print(f"  {args.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
