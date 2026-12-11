"""Conferências estáticas da tela do painel (guardiao/painel/estatico/).

Lê os arquivos como texto, sem navegador: nada de HTML montado de texto, nada de href ou src
vindo de dado, nada embutido no index.html, nada buscado fora, e os módulos ligados entre si.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from guardiao.painel import contrato

PASTA = Path(__file__).resolve().parent.parent / "guardiao" / "painel" / "estatico"
MAX_BYTES = 300 * 1024

# Ocorrências de href/src aceitas sem literal na própria linha. Cada uma com o motivo.
EXCECOES_HREF_SRC = {
    # O valor sai da tabela fixa ICONES, cujos valores são todos literais "#i-..." (conferido abaixo).
    ("js/dom.js", "uso.setAttribute('href', Object.hasOwn(ICONES, nome) ? ICONES[nome] : ICONES.alerta);"),
}

_PROIBIDOS = ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "srcdoc"]
_TEMPORIZADOR_TEXTO = re.compile(r"""set(?:Timeout|Interval)\(\s*['"`]""")
_ATRIBUICAO_LINK = re.compile(r"""\.(?:href|src)\s*=(?!=)|setAttribute\(\s*['"](?:href|src)['"]""")
_LITERAL_ACEITO = re.compile(r"""['"](?:#i-|/estatico/)""")
_IMPORT = re.compile(r"""(?:import|export)\s[^'"]*?from\s+['"]([^'"]+)['"]|import\s+['"]([^'"]+)['"]""")


def _js() -> list:
    return sorted(PASTA.rglob("*.js"))


def _codigo(caminho: Path) -> str:
    """O texto do .js sem os comentários (que podem citar os nomes proibidos para explicar a regra)."""
    saida = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        limpa = linha.strip()
        if limpa.startswith(("//", "/*", "*")):
            continue
        saida.append(re.sub(r"\s//\s.*$", "", linha))
    return "\n".join(saida)


def _rel(caminho: Path) -> str:
    return caminho.relative_to(PASTA).as_posix()


class TestPainelEstatico(unittest.TestCase):
    def test_pasta_tem_os_arquivos(self):
        self.assertTrue((PASTA / "index.html").is_file())
        self.assertTrue((PASTA / "painel.css").is_file())
        self.assertTrue(_js())

    def test_1_sem_html_em_texto_nem_codigo_em_texto(self):
        for arq in _js():
            # A lista de negação de dom.js cita "srcdoc" para recusá-lo: é a única linha que pode citar.
            texto = re.sub(r"(?m)^const PROIBIDOS = /[^\n]*/i;$", "", _codigo(arq))
            for proibido in _PROIBIDOS:
                self.assertFalse(proibido in texto, f"{_rel(arq)} usa {proibido}")
            self.assertIsNone(_TEMPORIZADOR_TEXTO.search(texto), f"{_rel(arq)} passa texto a um temporizador")

    def test_2_href_e_src_so_literais(self):
        achadas = set()
        for arq in _js():
            for linha in _codigo(arq).splitlines():
                if not _ATRIBUICAO_LINK.search(linha):
                    continue
                if _LITERAL_ACEITO.search(linha):
                    continue
                chave = (_rel(arq), linha.strip())
                achadas.add(chave)
                self.assertIn(chave, EXCECOES_HREF_SRC, f"href/src montado com dado em {chave}")
        self.assertEqual(achadas, EXCECOES_HREF_SRC, "exceção listada que não existe mais")

    def test_2b_tabela_de_icones_so_tem_literais(self):
        texto = (PASTA / "js" / "dom.js").read_text(encoding="utf-8")
        bloco = re.search(r"const ICONES = \{(.*?)\};", texto, re.S)
        self.assertIsNotNone(bloco)
        pares = re.findall(r"(\w+):\s*([^,]+),", bloco.group(1) + ",")
        self.assertGreater(len(pares), 10)
        for nome, valor in pares:
            self.assertRegex(valor.strip(), r"^'#i-[a-z]+'$", nome)

    def test_3_index_sem_nada_embutido(self):
        html = (PASTA / "index.html").read_text(encoding="utf-8")
        for script in re.findall(r"<script\b[^>]*>", html, re.I):
            self.assertIn("src=", script, "script sem src")
        self.assertNotRegex(html, r"\sstyle\s*=", "atributo style no index.html")
        self.assertNotRegex(html, r"<[^>]*\son[a-z]+\s*=", "atributo de evento no index.html")
        sem_xmlns = html.replace('xmlns="http://www.w3.org/2000/svg"', "")
        self.assertNotIn("http://", sem_xmlns)
        self.assertNotIn("https://", sem_xmlns)
        for ref in re.findall(r"""(?:href|src)="(/estatico/[^"]+)\"""", html):
            self.assertTrue((PASTA / ref[len("/estatico/"):]).is_file(), ref)
        for ref in re.findall(r"""(?:href|src)="([^"#][^"]*)\"""", html):
            self.assertTrue(ref.startswith("/estatico/"), ref)

    def test_4_css_sem_nada_de_fora(self):
        css = (PASTA / "painel.css").read_text(encoding="utf-8")
        self.assertNotIn("@import", css)
        for alvo in re.findall(r"url\(\s*['\"]?([^)'\"]*)", css):
            self.assertFalse(re.match(r"^(?:[a-z]+:|//)", alvo, re.I) and not alvo.startswith("data:"), alvo)

    def test_5_imports_existem(self):
        for arq in _js():
            for m in _IMPORT.finditer(_codigo(arq)):
                alvo = m.group(1) or m.group(2)
                self.assertTrue(alvo.startswith("./") or alvo.startswith("../"), f"{_rel(arq)} importa {alvo}")
                self.assertTrue((arq.parent / alvo).resolve().is_file(), f"{_rel(arq)} importa {alvo}, que não existe")

    def test_6_indice_registra_as_oito_telas(self):
        texto = (PASTA / "js" / "telas" / "indice.js").read_text(encoding="utf-8")
        lista = re.search(r"export const TELAS = \[([^\]]*)\]", texto)
        self.assertIsNotNone(lista)
        nomes = [n.strip() for n in lista.group(1).split(",") if n.strip()]
        self.assertEqual(nomes, ["geral", "aovivo", "eventos", "acoes", "checklist", "base", "config", "sistema"])
        for nome in nomes:
            self.assertRegex(texto, rf"import {nome} from './{nome}\.js';")
            tela = (PASTA / "js" / "telas" / f"{nome}.js").read_text(encoding="utf-8")
            self.assertIn(f"id: '{nome}'", tela)
            self.assertIn("export default", tela)
            self.assertNotIn("Em construção", tela)

    def test_7_tamanho_dos_arquivos(self):
        for arq in PASTA.rglob("*"):
            if arq.is_file():
                self.assertLessEqual(arq.stat().st_size, MAX_BYTES, _rel(arq))

    def test_8_localstorage_so_com_a_chave_do_tema(self):
        for arq in _js():
            texto = _codigo(arq)
            for linha in texto.splitlines():
                if "localStorage" in linha:
                    self.assertRegex(linha, r"localStorage\.(?:get|set)Item\(CHAVE_TEMA[,)]", f"{_rel(arq)}: {linha.strip()}")
            if "localStorage" in texto:
                self.assertIn("const CHAVE_TEMA = 'guardiao-tema';", texto)


    # -- consertos da versão 1.1 (verificadores) -------------------------------------------------

    def test_9_css_quebra_texto_de_fora(self):
        """W-04: texto sem espaço vindo do servidor quebra linha em vez de esticar a página."""
        css = (PASTA / "painel.css").read_text(encoding="utf-8")
        bloco = re.search(r"\n([^{}]*\.item-tempo[^{}]*)\{([^}]*)\}", css.split("W-04", 1)[-1])
        self.assertIsNotNone(bloco, "falta o bloco W-04 no CSS")
        seletores, corpo = bloco.group(1), bloco.group(2)
        for classe in (".pendencia-texto", ".item-tempo", ".pastilha", ".verificacao", ".aviso-texto", ".msg",
                       ".caixa-invasor", ".mensagem"):
            self.assertIn(classe, seletores)
        for regra in ("overflow-wrap: anywhere", "word-break: break-word", "min-width: 0"):
            self.assertIn(regra, corpo)

    def test_10_conversa_confirma_comando_com_confirmacao(self):
        texto = (PASTA / "js" / "conversa.js").read_text(encoding="utf-8")
        self.assertIn("pedirComConfirmacao", texto)
        self.assertRegex(texto, r"c\.confirmacao === true")
        principal = (PASTA / "js" / "principal.js").read_text(encoding="utf-8")
        self.assertRegex(principal, r"criarConversa\(document\.body, \{[^}]*\bconfirmar\b")

    def test_11_versao_so_quando_houver(self):
        for nome in ("casca.js", "entrada.js", "telas/sistema.js"):
            linhas = (PASTA / "js" / nome).read_text(encoding="utf-8").splitlines()
            for n, linha in enumerate(linhas):
                if "versão ${" in linha and "sessao.versao" in linha:
                    trecho = (linhas[n - 1] if n else "") + linha
                    self.assertRegex(trecho, r"sessao\.versao\s*\?", f"{nome}: {linha.strip()}")

    def test_12_pendencia_mostra_duas_e_ver_tudo(self):
        texto = (PASTA / "js" / "casca.js").read_text(encoding="utf-8")
        self.assertIn("const MUDANCAS_VISIVEIS = 2;", texto)
        self.assertIn("ver tudo (${mudancas.length})", texto)
        self.assertNotIn(".slice(0, 6)", texto)
        config = (PASTA / "js" / "telas" / "config.js").read_text(encoding="utf-8")
        self.assertIn("O Guardião mandou no Telegram a lista do que muda. Confira item por item antes de '\n"
                      "  + 'responder com o código.'", config)

    def test_13_avisos_abaixo_da_barra_superior(self):
        css = (PASTA / "painel.css").read_text(encoding="utf-8")
        bloco = re.search(r"\n\.avisos \{([^}]*)\}", css).group(1)
        self.assertIn("top: var(--avisos-topo", bloco)
        self.assertIn("overflow-y: auto", bloco)
        self.assertIn("--avisos-topo", (PASTA / "js" / "casca.js").read_text(encoding="utf-8"))

    def test_14_quadro_ia_no_servidor(self):
        """1.2: o quadro lê o bloco "ia", diz os motivos em palavras e tem estado vazio claro."""
        texto = (PASTA / "js" / "telas" / "aovivo.js").read_text(encoding="utf-8")
        self.assertIn("titulo: 'IA no servidor'", texto)
        self.assertIn("bloco: 'ia'", texto)
        for frase in ("'texto invisível'", "'endereço de API trocado'", "'comando de rede'", "'pula confirmações'",
                      "'Nenhum serviço de IA exposto.'", "'desconhecido'", "'de fora'", "'aceito'", "'local'"):
            self.assertIn(frase, texto)
        for motivo in contrato.MOTIVOS_DE_AGENTE:
            self.assertIn(f"{motivo}: '", texto)


@unittest.skipIf(shutil.which("node") is None, "sem node")
class TestRotulosDosGraficos(unittest.TestCase):
    """Rótulos de valor de duas séries não se sobrepõem (roda graficos.js no node)."""

    REAL = True

    def _espalhar(self, desejados, minimo, maximo):
        url = (PASTA / "js" / "graficos.js").as_uri()
        codigo = (f"import {{ espalharRotulos, DISTANCIA_ROTULOS }} from '{url}';"
                  f"console.log(JSON.stringify([DISTANCIA_ROTULOS, espalharRotulos({json.dumps(desejados)}, "
                  f"{minimo}, {maximo}, DISTANCIA_ROTULOS)]));")
        saida = subprocess.run(["node", "--input-type=module", "-e", codigo], capture_output=True, text=True,
                               timeout=30, check=True)
        return json.loads(saida.stdout)

    def test_distancia_minima_e_dentro_do_quadro(self):
        for desejados in ([50, 50], [10, 10], [100, 99], [40, 45], [20, 80]):
            distancia, ys = self._espalhar(desejados, 14, 100)
            self.assertEqual(distancia, 14)
            self.assertGreaterEqual(abs(ys[0] - ys[1]), 14, desejados)
            for y in ys:
                self.assertTrue(14 <= y <= 100, (desejados, ys))
        _, ys = self._espalhar([20, 80], 14, 100)
        self.assertEqual(ys, [20, 80])


if __name__ == "__main__":
    unittest.main()
