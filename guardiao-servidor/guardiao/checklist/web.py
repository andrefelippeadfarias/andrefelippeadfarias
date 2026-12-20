"""Checklist WEB: pastas de upload, arquivos sensíveis nos sites e wp-config.php."""
from __future__ import annotations

from guardiao import higiene
from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


def _sem_config(id_, tipo, chave_cfg, esperado, verificar):
    """`nao_se_aplica` quando o config não lista nada para este item (nenhum site ou pasta)."""
    def corpo(foto, cfg, base):
        falta = fb.sem_dado(id_, foto, tipo)
        if falta:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        if not cfg["web"][chave_cfg]:
            return fb.resultado(id_, "nao_se_aplica", f"web.{chave_cfg} vazio", esperado)
        return verificar(foto, cfg, base)
    return _protegido(id_, esperado, corpo)


# O nome e o caminho do arquivo enviado são do invasor: só a pasta (do config) e a classe aparecem.
verificar_web_01 = _sem_config("WEB-01", "upload_suspeito", "pastas_upload",
                               "nenhum PHP, script ou executável nas pastas de upload",
                               fb.nenhum("WEB-01", "upload_suspeito", lambda d, c, b: True,
                                         "nenhum PHP, script ou executável nas pastas de upload",
                                         lambda f: f"{f.dados['classe']} em {f.dados['pasta']}"))


def _descreve_exposto(fato):
    aberto = ", legível por todos" if fato.dados["legivel_por_outros"] else ""
    return f"{fato.dados['classe']} em {fato.dados['site']}{aberto}"


verificar_web_02 = fb.nenhum("WEB-02", "web_exposto", lambda d, c, b: True,
                             "nenhum .env, .git, cópia de config, dump SQL ou chave dentro dos sites",
                             _descreve_exposto)

ESPERADO_WEB_03 = "wp-config.php sem leitura por outros (0640 ou 0600), DISALLOW_FILE_EDIT ligado, WP_DEBUG desligado"


def _problemas_wp(d):
    problemas = []
    if d["legivel_por_outros"] or int(d["modo"], 8) & 0o007:
        problemas.append(f"modo {d['modo']}")
    if d["edicao_desligada"] is None or d["depuracao_ligada"] is None:
        return None
    if not d["edicao_desligada"]:
        problemas.append("edição pelo painel ligada")
    if d["depuracao_ligada"]:
        problemas.append("WP_DEBUG ligado")
    return problemas


def _web_03(foto, cfg, base):
    fatos = {f.dados["site"]: f for f in foto.de("wp_config")}
    ruins, vistos = [], 0
    for site in cfg["web"]["sites_wordpress"]:
        caminho = higiene.caminho_seguro(site["caminho"])
        fato = fatos.get(caminho)
        if fato is None:
            return fb.resultado("WEB-03", "erro", esperado=ESPERADO_WEB_03,
                                detalhe=f"wp-config.php de {caminho} não encontrado")
        problemas = _problemas_wp(fato.dados)
        if problemas is None:
            return fb.resultado("WEB-03", "erro", esperado=ESPERADO_WEB_03,
                                detalhe=f"não deu para ler as constantes de {caminho}")
        vistos += 1
        if problemas:
            ruins.append(f"{caminho}: {', '.join(problemas)}")
    if ruins:
        return fb.resultado("WEB-03", "falhou", "; ".join(ruins[:fb.MAX_DESCRITOS]), ESPERADO_WEB_03)
    return fb.resultado("WEB-03", "passou", f"{vistos} conferidos", ESPERADO_WEB_03)


verificar_web_03 = _sem_config("WEB-03", "wp_config", "sites_wordpress", ESPERADO_WEB_03, _web_03)

VERIFICACOES = {
    "WEB-01": verificar_web_01,
    "WEB-02": verificar_web_02,
    "WEB-03": verificar_web_03,
}

CORRECOES = {
    "WEB-01": {
        "motivo": "Arquivo PHP ou executável numa pasta de upload costuma ser porta dos fundos deixada por "
                  "invasor. A pasta de upload só deve guardar imagens e documentos.",
        "passos": [
            "Liste o que há de suspeito: sudo find /var/www/SEU-SITE/wp-content/uploads -type f "
            "\\( -name '*.php*' -o -name '*.phtml' -o -name '.htaccess' -o -perm /111 \\) -ls",
            "Mova para fora do site, sem apagar, para análise: sudo mkdir -p /root/quarentena && "
            "sudo mv 'CAMINHO-DO-ARQUIVO' /root/quarentena/",
            "Impeça PHP na pasta (nginx): no bloco do site, acrescente "
            "location ~* /wp-content/uploads/.*\\.php$ { deny all; } e rode sudo nginx -t && sudo systemctl reload nginx",
            "Confira depois: repita o primeiro comando; ele não deve mostrar nada.",
        ],
        "aviso": "",
    },
    "WEB-02": {
        "motivo": "Arquivos como .env, .git, cópias de wp-config e dumps de banco dentro do site podem ser "
                  "baixados por qualquer pessoa e entregam senhas.",
        "passos": [
            "Ache os arquivos: sudo find /var/www \\( -name '.env' -o -name '.git' -o -name '*.sql' "
            "-o -name '*.bak' -o -name '*.old' -o -name '*~' -o -name 'phpinfo.php' -o -name '*.pem' \\) -ls",
            "Mova cada um para fora da raiz do site: sudo mkdir -p /root/fora-do-site && "
            "sudo mv 'CAMINHO-DO-ARQUIVO' /root/fora-do-site/",
            "Troque as senhas que estavam nesses arquivos (banco, chaves de API).",
            "Confira depois: repita o primeiro comando; ele não deve mostrar nada dentro de /var/www.",
        ],
        "aviso": "",
    },
    "WEB-03": {
        "motivo": "O wp-config.php guarda a senha do banco. Ele não deve ser lido por outros usuários, e a "
                  "edição de código pelo painel do WordPress deve ficar desligada.",
        "passos": [
            "Feche as permissões: sudo chown www-data:www-data /var/www/SEU-SITE/wp-config.php && "
            "sudo chmod 0640 /var/www/SEU-SITE/wp-config.php",
            "Desligue a edição pelo painel: sudo nano /var/www/SEU-SITE/wp-config.php e acrescente, antes de "
            "\"That's all, stop editing\", a linha define('DISALLOW_FILE_EDIT', true);",
            "No mesmo arquivo, deixe define('WP_DEBUG', false);",
            "Confira depois: sudo stat -c '%a %U' /var/www/SEU-SITE/wp-config.php && "
            "sudo grep -E 'DISALLOW_FILE_EDIT|WP_DEBUG' /var/www/SEU-SITE/wp-config.php",
        ],
        "aviso": "",
    },
}
