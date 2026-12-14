# Buscador de Aluguel — Rio de Janeiro

**Versão 1.0 — primeira versão do projeto.**

Coletor de anúncios de aluguel residencial no Rio de Janeiro (VivaReal e QuintoAndar) com
normalização dos dados e um painel HTML interativo, gerado como arquivo único.

Este é o primeiro corte: o foco foi provar o pipeline ponta a ponta — coletar, normalizar,
salvar, filtrar e visualizar — com o mínimo de dependências.

---

## Arquitetura (alto nível)

```
   scraper.py                 validar_links.py
       │                            │
       │  HTTP + parsing            │  HEAD/GET em cada anúncio
       ▼                            ▼
  dados/imoveis*.json  ────────►  dados/links_status.json
  (contrato único)                (ativo / encerrado / indeterminado)
       │                            │
       └──────────┬─────────────────┘
                  ▼
          build_dashboard.py
                  ▼
     dashboard*.html (artefato único, offline)
```

### 1. Coleta — `scraper.py`

Em vez de raspar HTML por seletores CSS (frágil), o dado é lido de onde o frontend já o
serializa:

| Portal | De onde vem o dado |
|---|---|
| **VivaReal** | Payload RSC (`self.__next_f.push([1,"..."])`) → array `listings`, com `prices.rental.{value, condominium, iptu}`, `amenities.{usableAreas, bedrooms, bathrooms, parkingSpaces}`, `address.{street, streetNumber, neighborhood, coordinates}`. Fallback: JSON-LD `schema.org/ItemList`. |
| **QuintoAndar** | `__NEXT_DATA__` → `props.pageProps.initialState.houses`, com `rentPrice`, `condoIptu`, `area`, `bedrooms`, `bathrooms`, `parkingSpots`, `address`. |

Camada de rede: headers de browser, `Referer`, timeout e **retry com backoff**. Cada fonte tem
um **validador de resposta** (VivaReal exige `self.__next_f` e > 300 KB; QuintoAndar exige
`__NEXT_DATA__` e > 100 KB) para distinguir uma página real de uma resposta de throttle.

Paginação: VivaReal `?pagina=N` (30/página), QuintoAndar `?pag=N` (26/página). Duplicatas entre
páginas e entre bairros são removidas por `(fonte, id)`.

### 2. Normalização e higiene

- Schema único para as duas fontes (`fonte, tipo, bairro, zona, rua, numero, lat, lon, area_m2,
  quartos, suites, banheiros, vagas, aluguel, condominio, iptu, total, preco_m2, ...`).
- `total = aluguel + condomínio + IPTU`; `preco_m2 = aluguel / área`.
- Vocabulário de tipos unificado (`APARTMENT` e `Apartamento` → `Apartamento`) e tipos não
  residenciais (terreno, vaga, prédio inteiro, sala comercial) descartados.
- `registro_valido()` descarta erro grosseiro de anunciante (ex.: condomínio de R$ 1,8 milhão,
  imóvel de 8 m²).
- Nomes de bairro comparados sem acento (`gloria` = `Glória`).

### 3. Persistência

`dados/imoveis.json` é o contrato entre coleta e apresentação. O CSV (separador `;`, UTF-8 com
BOM) é uma projeção para Excel. Nada de banco nesta versão.

### 4. Validação de links — `validar_links.py`

Anúncios de aluguel saem do ar rápido. O validador checa cada URL e grava um sidecar
`dados/links_status.json`, sem alterar a base. Regra **deliberadamente conservadora**: só
`404`/`410` marcam `encerrado`; `403`, `429`, timeout e `5xx` viram `indeterminado` e nunca são
escondidos — o VivaReal responde 504 para requisição automática em páginas que abrem
normalmente no navegador. A execução é incremental e retomável, e o ritmo por host diminui
sozinho ao receber `429`.

### 5. Apresentação — `build_dashboard.py`

Gera um HTML **autocontido**: dados embutidos como JSON, gráficos em SVG escritos à mão e
zero dependências externas — abre offline e funciona em sandbox.

- Filtros por fonte, tipo, quartos, faixa de aluguel e bairro.
- Gráficos usam **mediana** por bairro (mais representativa que a média quando há imóveis de
  alto padrão).
- Coluna **Anúncio** com `abrir` e `copiar`; se o navegador bloquear a nova aba, aparece um
  modal com a URL pronta para copiar.

---

## O que é coletado

Uma linha por imóvel:

| Campo | Descrição |
|---|---|
| `fonte` | VivaReal ou QuintoAndar |
| `tipo` | Apartamento, Casa, Studio/Kitnet, Cobertura, Flat, Loft, Duplex |
| `bairro`, `zona` | bairro real do anúncio e zona da cidade |
| `rua`, `numero` | endereço informado pelo anunciante (pode vir parcial) |
| `lat`, `lon` | coordenadas (VivaReal) |
| `area_m2` | área útil |
| `quartos`, `suites`, `banheiros`, `vagas` | composição do imóvel |
| `aluguel`, `condominio`, `iptu` | valores separados |
| `total` | aluguel + condomínio + IPTU |
| `preco_m2` | aluguel ÷ área |
| `condominio_inclui_iptu` | `true` quando o portal informa condomínio e IPTU somados |
| `anunciante`, `url` | imobiliária/corretor e link do anúncio |

## Como usar

Sem dependências externas — só Python 3.8+.

```bash
# coleta padrão (17 bairros do Rio, 4 páginas por portal)
python scraper.py

# recorte por perfil: 2+ quartos, custo total até R$ 6.000
python scraper.py --bairros tijuca,maracana,flamengo,gloria \
  --paginas 8 --quartos 2 --total-max 6000 --sufixo filtrado

# um portal só
python scraper.py --fonte vivareal

# painel
python build_dashboard.py
python build_dashboard.py --entrada dados/imoveis_filtrado.json \
  --saida dashboard_filtrado.html --escopo "2+ quartos, total até R$ 6.000"

# validar se os anúncios continuam no ar
python validar_links.py --entrada dados/imoveis_filtrado.json
```

`--quartos` e `--total-max` são aplicados **localmente**, depois da coleta. Os filtros de URL do
VivaReal (`quartos=`, `precoMaximo=`) existem atrás da flag `--filtros-url`, **desligada por
padrão**, porque o `robots.txt` daquele site proíbe esses parâmetros.

### Para mudar os bairros

Edite a lista `BAIRROS` no topo de `scraper.py`. Cada item precisa de: nome, zona, caminho do
VivaReal (`zona/bairro`) e slug do QuintoAndar.

### Links dos anúncios

Cada linha do painel tem a coluna **Anúncio** com `abrir` e `copiar`. Abrindo o `.html` direto
no navegador (`file://`), os links funcionam normalmente; publicado como *artifact* (iframe
sandbox), o clique pode ser bloqueado e cai no modal com a URL pronta para copiar.

## Estrutura

```
scraper.py             coleta e normaliza (VivaReal + QuintoAndar)
validar_links.py       valida as URLs dos anúncios
build_dashboard.py     gera o painel HTML
README.md
dados/                 saídas geradas (não versionadas)
```

Arquivos gerados em `dados/`: `imoveis.json`, `imoveis_rio.csv`, `resumo_bairros.csv`,
`links_status.json` (e as variantes `_filtrado` quando se usa `--sufixo`). Os `dashboard*.html`
também são gerados e não vão para o repositório.

## Notas sobre os dados

- **QuintoAndar** informa condomínio e IPTU somados (`condoIptu`). Nesses registros o valor
  aparece em `condominio`, `iptu` fica vazio e `condominio_inclui_iptu` é `true`.
- **VivaReal** traz aluguel, condomínio e IPTU separados.
- Anúncios duplicados entre páginas são removidos por `(fonte, id)`.
- "Condomínio não informado" e "IPTU isento" aparecem como `0`.
- Bairros com menos de 3 imóveis ficam fora dos gráficos.
- Cada portal mostra no máximo ~30 imóveis por página; aumentar `--paginas` aumenta a cobertura.

## Coleta responsável

O coletor faz uma requisição por vez, com pausa configurável (`--pausa`) e backoff quando o
portal limita a taxa. Os caminhos usados são os de busca pública permitidos pelo `robots.txt`
de cada portal — os parâmetros de filtro proibidos pelo VivaReal ficaram fora do fluxo padrão.
Antes de coletar em volume, confira os termos de uso de cada site.
