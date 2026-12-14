#!/usr/bin/env python3
"""
Gera dashboard.html (arquivo unico, self-contained) a partir de dados/imoveis.json.

Uso:
    python build_dashboard.py
    python build_dashboard.py --entrada dados/imoveis.json --saida dashboard.html
"""

import argparse
import html as html_lib
import json
import os
from datetime import datetime

RAIZ = os.path.dirname(os.path.abspath(__file__))

CAMPOS = [
    "fonte", "tipo", "bairro", "zona", "rua", "numero",
    "area_m2", "quartos", "suites", "banheiros", "vagas",
    "aluguel", "condominio", "iptu", "total", "preco_m2",
    "condominio_inclui_iptu", "anunciante", "url",
]


def carregar(caminho):
    with open(caminho, encoding="utf-8") as arq:
        registros = json.load(arq)
    return [{campo: registro.get(campo) for campo in CAMPOS} for registro in registros]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--entrada", default=os.path.join(RAIZ, "dados", "imoveis.json"))
    parser.add_argument("--saida", default=os.path.join(RAIZ, "dashboard.html"))
    parser.add_argument("--escopo", default="", help="Texto extra no cabecalho descrevendo o filtro.")
    parser.add_argument("--links-status", default="",
                        help="JSON gerado por validar_links.py (padrao: dados/links_status.json).")
    args = parser.parse_args()

    registros = carregar(args.entrada)
    if not registros:
        print("Nenhum registro para gerar o dashboard.")
        return 1

    caminho_status = args.links_status or os.path.join(RAIZ, "dados", "links_status.json")
    status = {}
    if os.path.exists(caminho_status):
        with open(caminho_status, encoding="utf-8") as arq:
            status = json.load(arq).get("itens", {})

    dados_json = json.dumps(registros, ensure_ascii=False, separators=(",", ":"))
    gerado = datetime.now().strftime("%d/%m/%Y %H:%M")

    sub = ("VivaReal e QuintoAndar · coletado em " + gerado +
           " · aluguel, condomínio e IPTU por anúncio")
    if args.escopo:
        sub += f'<br><span class="escopo">{html_lib.escape(args.escopo)}</span>'

    html_out = (MODELO.replace("/*__DADOS__*/[]", dados_json)
                .replace("/*__STATUS__*/{}", json.dumps(status, ensure_ascii=False, separators=(",", ":")))
                .replace("/*__GERADO__*/", gerado)
                .replace("/*__SUB__*/", sub))

    with open(args.saida, "w", encoding="utf-8") as arq:
        arq.write(html_out)

    print(f"Dashboard gerado: {args.saida} ({len(registros)} imoveis)")
    if status:
        print(f"  status de links aplicado: {len(status)} registros verificados")
    return 0


MODELO = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Aluguel no Rio de Janeiro — painel de imóveis</title>
<style>
  :root{
    --bg:#0d1117; --panel:#151b24; --panel2:#1b2430; --border:#26303d;
    --txt:#e6edf3; --muted:#8b98a8; --accent:#4cc2a0; --accent2:#6aa6ff;
    --warm:#e8a33d; --red:#e06c6c; --grid:#212b37;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--txt);
    font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
    font-size:14px;line-height:1.5;-webkit-font-smoothing:antialiased}
  .wrap{max-width:1280px;margin:0 auto;padding:32px 24px 80px}
  header h1{margin:0 0 6px;font-size:26px;letter-spacing:-.02em;font-weight:650}
  header p{margin:0;color:var(--muted);font-size:13px}
  .escopo{display:inline-block;margin-top:4px;color:var(--accent);font-size:12.5px}
  .dica{font-size:11.5px;color:var(--muted);margin-top:10px}
  .dica strong{color:var(--txt);font-weight:600}
  .sep{height:1px;background:var(--border);margin:24px 0}

  .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
  .kpi{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:14px 16px}
  .kpi .lbl{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}
  .kpi .val{font-size:22px;font-weight:650;margin-top:4px;letter-spacing:-.02em}
  .kpi .sub{font-size:11px;color:var(--muted);margin-top:2px}

  .filtros{display:flex;flex-direction:column;gap:14px;
    background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:16px}
  .filtros-linha{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-end}
  .filtros-bairros{border-top:1px solid var(--border);padding-top:12px}
  .campo{display:flex;flex-direction:column;gap:5px}
  .campo label{font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted)}
  select,button,input[type=range]{background:var(--panel2);color:var(--txt);
    border:1px solid var(--border);border-radius:7px;padding:7px 10px;font:inherit;font-size:13px}
  select{min-width:150px}
  button{cursor:pointer;transition:border-color .15s,background .15s}
  button:hover{border-color:var(--accent)}
  #chips{display:flex;flex-wrap:wrap;gap:6px}
  .chip{padding:5px 10px;border-radius:999px;border:1px solid var(--border);
    background:var(--panel2);font-size:12px;cursor:pointer;user-select:none;color:var(--muted)}
  .chip.on{background:rgba(76,194,160,.14);border-color:var(--accent);color:var(--accent)}
  .chips-lbl{font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);margin-bottom:8px}
  #contagem{font-size:12px;color:var(--muted);margin-left:auto}

  section{margin-top:28px}
  h2{font-size:15px;font-weight:600;margin:0 0 4px}
  .hint{font-size:12px;color:var(--muted);margin:0 0 14px}
  .painel{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:18px}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  @media(max-width:900px){.grid2{grid-template-columns:1fr}}

  text{font-family:inherit}
  .barlabel{fill:var(--muted);font-size:11px}
  .barval{fill:var(--txt);font-size:11px;font-weight:600}
  .axis{stroke:var(--grid);stroke-width:1}

  .tabela-wrap{overflow:auto;max-height:620px;border:1px solid var(--border);border-radius:10px}
  table{border-collapse:collapse;width:100%;font-size:12px}
  th,td{padding:7px 8px;text-align:left;white-space:nowrap;border-bottom:1px solid var(--border)}
  th{position:sticky;top:0;background:var(--panel2);font-size:10.5px;text-transform:uppercase;
    letter-spacing:.04em;color:var(--muted);cursor:pointer;z-index:2}
  th:hover{color:var(--txt)}
  tbody tr:hover{background:var(--panel2)}
  td.num{text-align:right;font-variant-numeric:tabular-nums}
  td.rua{max-width:230px;overflow:hidden;text-overflow:ellipsis}
  .fonte{font-size:10px;padding:2px 5px;border-radius:4px;border:1px solid var(--border);color:var(--muted)}
  a{color:var(--accent2);text-decoration:none}
  a:hover{text-decoration:underline}
  .nulo{color:#4a5666}
  .nota{font-size:11.5px;color:var(--muted);line-height:1.6;margin-top:10px}
  .vazio{padding:28px;text-align:center;color:var(--muted)}

  /* células de link */
  .acao{display:inline-flex;align-items:center;gap:6px}
  .acao a, .acao button{font-size:11px;padding:3px 7px;border-radius:5px;line-height:1.3}
  .acao a{border:1px solid var(--border);background:var(--panel2);color:var(--accent2)}
  .acao a:hover{border-color:var(--accent2);text-decoration:none}
  .acao button{color:var(--muted)}
  .acao button:hover{color:var(--txt);border-color:var(--accent)}
  .selo{font-size:9.5px;padding:1px 5px;border-radius:4px;text-transform:uppercase;
    letter-spacing:.04em;font-weight:600}
  .selo.encerrado{background:rgba(224,108,108,.15);color:var(--red);border:1px solid rgba(224,108,108,.35)}
  .selo.indeterminado{background:rgba(232,163,61,.13);color:var(--warm);border:1px solid rgba(232,163,61,.3)}
  .check{display:flex;align-items:center;gap:7px;font-size:12.5px;color:var(--muted);
    padding-bottom:7px;cursor:pointer;user-select:none}
  .check input{width:15px;height:15px;accent-color:var(--accent);cursor:pointer}

  /* modal de link (fallback quando o popup é bloqueado) */
  #modal{position:fixed;inset:0;background:rgba(5,8,12,.72);display:none;
    align-items:center;justify-content:center;padding:24px;z-index:50}
  #modal.aberto{display:flex}
  .modal-card{background:var(--panel);border:1px solid var(--border);border-radius:12px;
    padding:20px;max-width:620px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,.5)}
  .modal-card h3{margin:0 0 4px;font-size:14px;font-weight:600}
  .modal-card p{margin:0 0 12px;font-size:12px;color:var(--muted);line-height:1.5}
  .modal-card input{width:100%;background:var(--bg);color:var(--txt);border:1px solid var(--border);
    border-radius:7px;padding:9px 10px;font:inherit;font-size:12px;margin-bottom:12px}
  .modal-acoes{display:flex;gap:8px;justify-content:flex-end}
  .modal-acoes button{padding:7px 12px;font-size:12.5px}
  .modal-acoes .primario{background:rgba(76,194,160,.14);border-color:var(--accent);color:var(--accent)}
  #copiado{font-size:11.5px;color:var(--accent);margin-right:auto;align-self:center}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Aluguel no Rio de Janeiro</h1>
    <p>/*__SUB__*/</p>
    <p class="dica">Para abrir os anúncios, use <strong>abrir</strong> na coluna “Anúncio”.
      Se o navegador bloquear a nova aba, o painel mostra a URL pronta para copiar.
      Abrindo este arquivo direto no navegador, os links funcionam normalmente.</p>
  </header>

  <div class="sep"></div>

  <div class="kpis" id="kpis"></div>

  <section>
    <div class="filtros">
      <div class="filtros-linha">
        <div class="campo">
          <label>Fonte</label>
          <select id="fonte">
            <option value="">Todas</option>
            <option>VivaReal</option>
            <option>QuintoAndar</option>
          </select>
        </div>
        <div class="campo">
          <label>Tipo</label>
          <select id="tipo"><option value="">Todos</option></select>
        </div>
        <div class="campo">
          <label>Quartos (mín.)</label>
          <select id="quartos">
            <option value="0">Qualquer</option>
            <option value="1">1+</option>
            <option value="2">2+</option>
            <option value="3">3+</option>
            <option value="4">4+</option>
          </select>
        </div>
        <div class="campo">
          <label>Aluguel até</label>
          <select id="preco">
            <option value="0">Sem limite</option>
            <option value="1500">R$ 1.500</option>
            <option value="2000">R$ 2.000</option>
            <option value="3000">R$ 3.000</option>
            <option value="5000">R$ 5.000</option>
            <option value="8000">R$ 8.000</option>
          </select>
        </div>
        <label class="check"><input type="checkbox" id="ocultarEncerrados">
          ocultar anúncios encerrados</label>
        <div id="contagem"></div>
        <button id="limpar">Limpar filtros</button>
      </div>
      <div class="filtros-bairros">
        <div class="chips-lbl">Bairros <span id="chipsInfo" style="text-transform:none;letter-spacing:0"></span></div>
        <div id="chips"></div>
      </div>
    </div>
  </section>

  <div class="grid2">
    <section>
      <h2>Custo mensal mediano por bairro</h2>
      <p class="hint">Mediana do aluguel (verde) + mediana do condomínio (azul). Ordenado pelo total. Bairros com menos de 3 imóveis ficam de fora.</p>
      <div class="painel"><div id="chartCusto"></div></div>
    </section>
    <section>
      <h2>Preço mediano do m² por bairro</h2>
      <p class="hint">Mediana do aluguel por m² — não inclui condomínio nem IPTU.</p>
      <div class="painel"><div id="chartM2"></div></div>
    </section>
  </div>

  <div class="grid2">
    <section>
      <h2>Distribuição do custo total</h2>
      <p class="hint">Quantidade de imóveis por faixa de aluguel + condomínio + IPTU.</p>
      <div class="painel"><div id="chartHist"></div></div>
    </section>
    <section>
      <h2>Composição do custo</h2>
      <p class="hint">Quanto do custo mensal médio é aluguel, condomínio e IPTU.</p>
      <div class="painel"><div id="chartComp"></div></div>
    </section>
  </div>

  <section>
    <h2>Imóveis</h2>
    <p class="hint">Clique nos cabeçalhos para ordenar. <span id="tabelaInfo"></span></p>
    <div class="tabela-wrap">
      <table id="tabela">
        <thead><tr>
          <th data-k="bairro">Bairro</th>
          <th data-k="rua">Rua</th>
          <th data-k="tipo">Tipo</th>
          <th data-k="area_m2" class="num">m²</th>
          <th data-k="quartos" class="num">Qts</th>
          <th data-k="banheiros" class="num">Banh.</th>
          <th data-k="vagas" class="num">Vagas</th>
          <th data-k="aluguel" class="num">Aluguel</th>
          <th data-k="condominio" class="num">Cond.</th>
          <th data-k="iptu" class="num">IPTU</th>
          <th data-k="total" class="num">Total</th>
          <th data-k="preco_m2" class="num">R$/m²</th>
          <th data-k="fonte">Fonte</th>
          <th>Anúncio</th>
        </tr></thead>
        <tbody id="corpo"></tbody>
      </table>
    </div>
    <p class="nota">
      QuintoAndar informa condomínio e IPTU somados (<em>condoIptu</em>); esses valores aparecem
      na coluna Cond. com o IPTU em branco. VivaReal traz os três separados.
      “Total” = aluguel + condomínio + IPTU. Anúncios duplicados entre páginas foram removidos por id.
    </p>
  </section>
</div>

<div id="modal" role="dialog" aria-modal="true" aria-labelledby="modalTitulo">
  <div class="modal-card">
    <h3 id="modalTitulo">Abrir anúncio</h3>
    <p>O navegador bloqueou a nova aba. Copie o endereço abaixo e cole no navegador.</p>
    <input id="modalUrl" readonly onclick="this.select()">
    <div class="modal-acoes">
      <span id="copiado"></span>
      <button type="button" id="fecharModal">Fechar</button>
      <button type="button" class="primario" id="copiarModal">Copiar link</button>
    </div>
  </div>
</div>

<script>
const IMOVEIS = /*__DADOS__*/[];
const STATUS = /*__STATUS__*/{};

const fmt = v => v == null ? '—' : 'R$ ' + Math.round(v).toLocaleString('pt-BR');
const fmt1 = v => v == null ? '—' : Number(v).toLocaleString('pt-BR', {maximumFractionDigits:1});
const media = arr => { const v = arr.filter(x => x != null); return v.length ? v.reduce((a,b)=>a+b,0)/v.length : null; };
const mediana = arr => { const v = arr.filter(x=>x!=null).sort((a,b)=>a-b);
  if(!v.length) return null; const m = Math.floor(v.length/2);
  return v.length%2 ? v[m] : (v[m-1]+v[m])/2; };

const estado = { fonte:'', tipo:'', quartos:0, preco:0, bairros:new Set(), ocultarEncerrados:false };

const bairrosTodos = [...new Set(IMOVEIS.map(i => i.bairro).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'pt-BR'));
const tiposTodos = [...new Set(IMOVEIS.map(i => i.tipo).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'pt-BR'));

// chips de bairro
const chips = document.getElementById('chips');
bairrosTodos.forEach(b => {
  const el = document.createElement('span');
  el.className = 'chip'; el.textContent = b; el.dataset.bairro = b;
  el.onclick = () => {
    if (estado.bairros.has(b)) { estado.bairros.delete(b); el.classList.remove('on'); }
    else { estado.bairros.add(b); el.classList.add('on'); }
    render();
  };
  chips.appendChild(el);
});

// select de tipos
const selTipo = document.getElementById('tipo');
tiposTodos.forEach(t => { const o = document.createElement('option'); o.value = t; o.textContent = t; selTipo.appendChild(o); });

['fonte','tipo','quartos','preco'].forEach(id => {
  document.getElementById(id).addEventListener('change', e => {
    estado[id] = (id === 'quartos' || id === 'preco') ? Number(e.target.value) : e.target.value;
    render();
  });
});
document.getElementById('limpar').onclick = () => {
  estado.fonte=''; estado.tipo=''; estado.quartos=0; estado.preco=0; estado.bairros.clear();
  estado.ocultarEncerrados = false;
  document.getElementById('fonte').value=''; selTipo.value='';
  document.getElementById('quartos').value='0'; document.getElementById('preco').value='0';
  document.getElementById('ocultarEncerrados').checked = false;
  document.querySelectorAll('.chip.on').forEach(c=>c.classList.remove('on'));
  render();
};

document.getElementById('ocultarEncerrados').addEventListener('change', e => {
  estado.ocultarEncerrados = e.target.checked;
  render();
});

// ---------- links dos anúncios ----------
const modal = document.getElementById('modal');
const modalInput = document.getElementById('modalUrl');

function mostrarModal(url){
  modalInput.value = url;
  document.getElementById('copiado').textContent = '';
  modal.classList.add('aberto');
  modalInput.focus();
  modalInput.select();
}

function fecharModal(){
  modal.classList.remove('aberto');
}

function copiarTexto(texto, aviso){
  const confirmar = () => { if (aviso) aviso.textContent = 'Copiado.'; };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(texto).then(confirmar).catch(() => copiarFallback(texto, confirmar));
  } else {
    copiarFallback(texto, confirmar);
  }
}

function copiarFallback(texto, confirmar){
  const campo = document.createElement('textarea');
  campo.value = texto;
  campo.style.position = 'fixed';
  campo.style.opacity = '0';
  document.body.appendChild(campo);
  campo.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
  document.body.removeChild(campo);
  if (ok) confirmar();
  else mostrarModal(texto);
}

document.addEventListener('click', e => {
  const link = e.target.closest('a[data-url]');
  if (link) {
    e.preventDefault();
    const url = link.dataset.url;
    let janela = null;
    try { janela = window.open(url, '_blank'); } catch (err) { janela = null; }
    if (janela) { try { janela.opener = null; } catch (err) {} }
    else mostrarModal(url);
    return;
  }

  const botao = e.target.closest('button[data-copiar]');
  if (botao) {
    e.preventDefault();
    copiarTexto(botao.dataset.copiar, null);
    return;
  }

  if (e.target === modal) fecharModal();
});

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') fecharModal();
});

document.getElementById('copiarModal').addEventListener('click', () => {
  copiarTexto(modalInput.value, document.getElementById('copiado'));
});
document.getElementById('fecharModal').addEventListener('click', fecharModal);

function filtrar(){
  return IMOVEIS.filter(i => {
    if (estado.fonte && i.fonte !== estado.fonte) return false;
    if (estado.tipo && i.tipo !== estado.tipo) return false;
    if (estado.quartos && (i.quartos == null || i.quartos < estado.quartos)) return false;
    if (estado.preco && (i.aluguel == null || i.aluguel > estado.preco)) return false;
    if (estado.bairros.size && !estado.bairros.has(i.bairro)) return false;
    if (estado.ocultarEncerrados) {
      const st = STATUS[i.fonte + ':' + i.id];
      if (st && st.status === 'encerrado') return false;
    }
    return true;
  });
}

function agruparPorBairro(rows){
  const map = new Map();
  rows.forEach(i => {
    const k = i.bairro || '—';
    if (!map.has(k)) map.set(k, []);
    map.get(k).push(i);
  });
  return [...map.entries()].map(([bairro, itens]) => ({
    bairro,
    n: itens.length,
    aluguel: mediana(itens.map(x=>x.aluguel)),
    condominio: mediana(itens.map(x=>x.condominio)),
    iptu: mediana(itens.map(x=>x.iptu)),
    total: mediana(itens.map(x=>x.total)),
    preco_m2: mediana(itens.map(x=>x.preco_m2)),
    area: mediana(itens.map(x=>x.area_m2)),
  }));
}

function svg(w, h, conteudo){
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" role="img">${conteudo}</svg>`;
}

function barrasHorizontais(grupos, modo){
  const dados = grupos.filter(g => g.n >= 3)
    .sort((a,b)=> (b.total||0)-(a.total||0)).slice(0, 14);
  if (!dados.length) return '<div class="vazio">Sem dados suficientes com os filtros atuais (mínimo 3 imóveis por bairro).</div>';
  const padL = 132, padR = 74, padT = 8, gap = 10;
  const altBarra = 22, h = dados.length * (altBarra + gap) + padT + 8;
  const larguraUtil = 760 - padL - padR;
  const max = Math.max(...dados.map(d => modo === 'm2' ? (d.preco_m2||0) : (d.total||0)), 1);
  let out = '';
  dados.forEach((d, i) => {
    const y = padT + i * (altBarra + gap);
    const val = modo === 'm2' ? d.preco_m2 : d.total;
    const wTotal = ((val||0) / max) * larguraUtil;
    out += `<text x="0" y="${y+15}" class="barlabel">${d.bairro}</text>`;
    if (modo === 'm2') {
      out += `<rect x="${padL}" y="${y}" width="${Math.max(wTotal,1)}" height="${altBarra}" rx="3" fill="var(--accent)"/>`;
    } else {
      const aluguel = d.aluguel || 0, cond = d.condominio || 0;
      const wAluguel = (aluguel / max) * larguraUtil;
      const wCond = (cond / max) * larguraUtil;
      out += `<rect x="${padL}" y="${y}" width="${Math.max(wAluguel,1)}" height="${altBarra}" rx="3" fill="var(--accent)"/>`;
      if (wCond > 0.5) out += `<rect x="${padL + wAluguel}" y="${y}" width="${Math.max(wCond,1)}" height="${altBarra}" rx="3" fill="var(--accent2)" opacity=".78"/>`;
    }
    const rotulo = modo === 'm2' ? fmt(val) : fmt(val);
    out += `<text x="${padL + Math.max(wTotal,1) + 8}" y="${y+15}" class="barval">${rotulo}</text>`;
    out += `<text x="${padL}" y="${y+altBarra+0.5}" class="barlabel" font-size="9" opacity="0">${d.n}</text>`;
  });
  return svg(760, h, out);
}

function histograma(rows){
  if (!rows.length) return '<div class="vazio">Sem dados com os filtros atuais.</div>';
  const faixas = [0,1500,2500,3500,5000,7000,10000,15000,Infinity];
  const nomes = ['<1,5k','1,5–2,5k','2,5–3,5k','3,5–5k','5–7k','7–10k','10–15k','15k+'];
  const cont = new Array(faixas.length-1).fill(0);
  rows.forEach(i => {
    const v = i.total; if (v == null) return;
    for (let k=0;k<faixas.length-1;k++) if (v >= faixas[k] && v < faixas[k+1]) { cont[k]++; break; }
  });
  const max = Math.max(...cont, 1);
  const W = 760, H = 230, padB = 34, padT = 12, padL = 8;
  const larguraBarra = (W - padL*2) / cont.length;
  let out = '';
  cont.forEach((c,i) => {
    const hb = (c/max) * (H - padB - padT);
    const x = padL + i*larguraBarra + larguraBarra*0.14;
    const w = larguraBarra*0.72;
    const y = H - padB - hb;
    out += `<rect x="${x}" y="${y}" width="${w}" height="${Math.max(hb,1)}" rx="3" fill="var(--accent)" opacity=".85"/>`;
    if (c) out += `<text x="${x+w/2}" y="${y-5}" class="barval" text-anchor="middle">${c}</text>`;
    out += `<text x="${x+w/2}" y="${H-14}" class="barlabel" text-anchor="middle">${nomes[i]}</text>`;
  });
  out += `<line x1="${padL}" y1="${H-padB}" x2="${W-padL}" y2="${H-padB}" class="axis"/>`;
  return svg(W, H, out);
}

function composicao(rows){
  if (!rows.length) return '<div class="vazio">Sem dados com os filtros atuais.</div>';
  const aluguel = media(rows.map(x=>x.aluguel)) || 0;
  const cond = media(rows.map(x=>x.condominio)) || 0;
  const iptu = media(rows.map(x=>x.iptu)) || 0;
  const total = aluguel + cond + iptu;
  const W = 760, H = 220;
  const partes = [
    {rot:'Aluguel', val:aluguel, cor:'var(--accent)'},
    {rot:'Condomínio', val:cond, cor:'var(--accent2)'},
    {rot:'IPTU', val:iptu, cor:'var(--warm)'},
  ];
  const barraY = 44, barraH = 26, pad = 8;
  let x = pad; let out = '';
  partes.forEach(p => {
    const w = total ? (p.val/total) * (W - pad*2) : 0;
    if (w > 0.5) {
      out += `<rect x="${x}" y="${barraY}" width="${w}" height="${barraH}" fill="${p.cor}"/>`;
      if (w > 54) out += `<text x="${x+8}" y="${barraY+18}" fill="#0d1117" font-size="11" font-weight="700">${Math.round(p.val/total*100)}%</text>`;
    }
    x += w;
  });
  partes.forEach((p,i) => {
    const y = 110 + i*30;
    out += `<rect x="${pad}" y="${y-10}" width="12" height="12" rx="3" fill="${p.cor}"/>`;
    out += `<text x="${pad+20}" y="${y}" class="barlabel" font-size="12">${p.rot}</text>`;
    out += `<text x="${pad+130}" y="${y}" class="barval">${fmt(p.val)}</text>`;
    out += `<text x="${pad+240}" y="${y}" class="barlabel" font-size="11">${total?Math.round(p.val/total*100):0}% do custo</text>`;
  });
  out += `<text x="${pad}" y="${H-6}" class="barlabel" font-size="11">Custo mensal médio: ${fmt(total)}</text>`;
  return svg(W, H, out);
}

function renderKPIs(rows){
  const kpi = (lbl, val, sub) => `<div class="kpi"><div class="lbl">${lbl}</div><div class="val">${val}</div><div class="sub">${sub||''}</div></div>`;
  const aluguel = media(rows.map(x=>x.aluguel));
  const cond = media(rows.map(x=>x.condominio));
  const total = media(rows.map(x=>x.total));
  const m2 = media(rows.map(x=>x.preco_m2));
  const qts = mediana(rows.map(x=>x.quartos));
  document.getElementById('kpis').innerHTML =
    kpi('Imóveis', rows.length.toLocaleString('pt-BR'), `${new Set(rows.map(x=>x.bairro)).size} bairros`) +
    kpi('Aluguel médio', fmt(aluguel), `mediana ${fmt(mediana(rows.map(x=>x.aluguel)))}`) +
    kpi('Condomínio médio', fmt(cond), cond==null?'':'média declarada') +
    kpi('Custo total médio', fmt(total), 'aluguel + cond. + IPTU') +
    kpi('R$/m² médio', m2?('R$ '+fmt1(m2)):'—', 'só aluguel') +
    kpi('Quartos (mediana)', qts==null?'—':fmt1(qts), 'por imóvel');
}

let ordenacao = { k:'total', asc:true };
function renderTabela(rows){
  const dados = rows.slice().sort((a,b)=>{
    const va = a[ordenacao.k], vb = b[ordenacao.k];
    if (va == null && vb == null) return 0;
    if (va == null) return 1;
    if (vb == null) return -1;
    if (typeof va === 'number' && typeof vb === 'number') return ordenacao.asc ? va-vb : vb-va;
    return ordenacao.asc ? String(va).localeCompare(String(vb),'pt-BR') : String(vb).localeCompare(String(va),'pt-BR');
  });
  const limite = 2000;
  document.getElementById('tabelaInfo').textContent = `exibindo ${Math.min(dados.length,limite)} de ${dados.length}`;
  document.getElementById('corpo').innerHTML = dados.slice(0, limite).map(i => {
    const chave = i.fonte + ':' + i.id;
    const st = STATUS[chave] && STATUS[chave].status;
    const selo = st === 'encerrado' ? '<span class="selo encerrado">encerrado</span>'
               : st === 'indeterminado' ? '<span class="selo indeterminado">instável</span>' : '';
    const acoes = i.url
      ? `<span class="acao">
           <a href="${i.url}" target="_blank" rel="noopener noreferrer" data-url="${i.url}"
              title="${i.url}">abrir ↗</a>
           <button type="button" data-copiar="${i.url}" title="Copiar link">copiar</button>
         </span> ${selo}`
      : '<span class="nulo">—</span>';
    return `
    <tr>
      <td>${i.bairro||'—'}</td>
      <td class="rua">${i.rua||'—'}${i.numero?', '+i.numero:''}</td>
      <td>${i.tipo||'—'}</td>
      <td class="num">${i.area_m2?fmt1(i.area_m2):'—'}</td>
      <td class="num">${i.quartos??'—'}</td>
      <td class="num">${i.banheiros??'—'}</td>
      <td class="num">${i.vagas??'—'}</td>
      <td class="num">${fmt(i.aluguel)}</td>
      <td class="num">${fmt(i.condominio)}</td>
      <td class="num">${i.iptu ? fmt(i.iptu) : '<span class="nulo">n/d</span>'}</td>
      <td class="num"><strong>${fmt(i.total)}</strong></td>
      <td class="num">${i.preco_m2?fmt(i.preco_m2):'—'}</td>
      <td><span class="fonte">${i.fonte}</span></td>
      <td>${acoes}</td>
    </tr>`;
  }).join('');
}

document.querySelectorAll('#tabela th').forEach(th => {
  th.onclick = () => {
    const k = th.dataset.k;
    if (!k) return;
    if (ordenacao.k === k) ordenacao.asc = !ordenacao.asc;
    else { ordenacao.k = k; ordenacao.asc = false; }
    renderTabela(filtrar());
  };
});

function render(){
  const rows = filtrar();
  document.getElementById('contagem').textContent = `${rows.length} de ${IMOVEIS.length} imóveis`;
  document.getElementById('chipsInfo').textContent = estado.bairros.size ? `(${estado.bairros.size} selecionado${estado.bairros.size>1?'s':''})` : '(todos)';
  renderKPIs(rows);
  const grupos = agruparPorBairro(rows);
  document.getElementById('chartCusto').innerHTML = barrasHorizontais(grupos, 'total');
  document.getElementById('chartM2').innerHTML = barrasHorizontais(grupos, 'm2');
  document.getElementById('chartHist').innerHTML = histograma(rows);
  document.getElementById('chartComp').innerHTML = composicao(rows);
  renderTabela(rows);
}

render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    raise SystemExit(main())
