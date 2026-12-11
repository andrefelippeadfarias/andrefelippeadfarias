#!/usr/bin/env bash
# Fase A (conferência): guarda a situação do Guardião depois da atualização.
# Não muda nada no servidor: só lê. Pode rodar quantas vezes quiser.
# Grava em /root/guardiao-teste/saidas/atualizacao-conferir-AAAAMMDD-HHMMSS
# (ou na pasta de GUARDIAO_TESTE), um arquivo U-01.txt a U-10.txt por item e RESUMO.txt.
# Uso: sudo bash teste-vps/8b-conferir-atualizacao.sh
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

ajuda() {
    sed -n '2,6p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

for opcao in "$@"; do
    case "$opcao" in
        --ajuda|-h) ajuda; exit 0 ;;
        *) ajuda; exit 2 ;;
    esac
done

exigir_root
preparar "atualizacao-conferir-$(date +%Y%m%d-%H%M%S)"

# GT_CONFIG só existe para testar este script fora de um servidor.
CONFIG="${GT_CONFIG:-/etc/guardiao/config.json}"
porta="$(/usr/bin/python3 -I -c '
import json, sys
try:
    p = json.load(open(sys.argv[1], encoding="utf-8")).get("painel", {}).get("porta", 8787)
except Exception:
    p = 8787
print(p if isinstance(p, int) and not isinstance(p, bool) else 8787)
' "$CONFIG" 2>/dev/null)"
[ -n "$porta" ] || porta=8787
export PORTA_PAINEL="$porta" GUARDIAO_CMD

declare -A resumo

anotar() {
    # anotar ID CÓDIGO "texto do resumo"
    resumo[$1]="$3 (código $2)"
}

registrar_sh U-01 "Versão instalada" 'sed -n "s/^__version__ = //p" /opt/guardiao/guardiao/__init__.py'
c=$?; anotar U-01 "$c" "versão: $(sed -n 's/^__version__ = ["'\'']\([^"'\'']*\)["'\''].*/\1/p' /opt/guardiao/guardiao/__init__.py 2>/dev/null | head -n 1)"

registrar_sh U-02 "Estado dos serviços" 'for u in guardiao.service guardiao-painel.service guardiao-noturno.timer; do printf "%s: %s, %s\n" "$u" "$(systemctl is-active "$u" 2>/dev/null)" "$(systemctl is-enabled "$u" 2>/dev/null)"; done'
c=$?; anotar U-02 "$c" "$(grep -E '^guardiao' "$DESTINO/U-02.txt" | tr '\n' ';' | sed 's/;$//')"

registrar_sh U-03 "Escuta do painel" 'ss -H -tlnp "sport = :$PORTA_PAINEL" | awk "{print \$4}"'
c=$?; anotar U-03 "$c" "porta $porta: $(grep -v '^#' "$DESTINO/U-03.txt" | tr '\n' ' ')"

registrar_sh U-04 "Pasta de troca do painel (nomes e tamanhos)" 'find /run/guardiao-painel/saida -maxdepth 2 -printf "%p %s bytes\n" | sort'
c=$?; anotar U-04 "$c" "$(grep -vc '^#' "$DESTINO/U-04.txt") linha(s)"

registrar U-05 "Iscas de IA (simulação, sem --confirmar)" "$GUARDIAO_CMD" iscas-ia
c=$?; anotar U-05 "$c" "simulação gravada"

LIMITE=600 registrar_sh U-06 "Checklist: IA-01 a IA-06" '"$GUARDIAO_CMD" checklist --json 2>/dev/null | /usr/bin/python3 -I -c "
import json, sys
try:
    itens = json.load(sys.stdin)
except ValueError:
    print(\"checklist sem JSON\")
    sys.exit(1)
for r in itens:
    if str(r.get(\"id\", \"\")).startswith(\"IA-0\"):
        print(r.get(\"id\"), r.get(\"veredito\"), \"gravidade\", r.get(\"gravidade\"), \"-\", r.get(\"encontrado\"))
"'
c=$?; anotar U-06 "$c" "$(grep -E '^IA-0' "$DESTINO/U-06.txt" | awk '{print $1 "=" $2}' | tr '\n' ' ')"

registrar_sh U-07 "Eventos dos detectores DIA" 'saida="$("$GUARDIAO_CMD" eventos -n 300 2>&1)"; c=$?; if printf "%s\n" "$saida" | grep "DIA-"; then :; else echo "nenhum evento DIA"; fi; exit "$c"'
c=$?; anotar U-07 "$c" "$(grep -v '^#' "$DESTINO/U-07.txt" | grep -c 'DIA-') linha(s) com DIA-"

LIMITE=600 registrar_sh U-08 "Erros de coleta dos tipos novos" 'saida="$("$GUARDIAO_CMD" diagnostico 2>&1)"; c=$?; if printf "%s\n" "$saida" | grep -E "cliente_ia|arquivo_agente|chave_ia|web_total"; then :; else echo "nenhum erro nos tipos novos"; fi; exit "$c"'
if grep -q '^nenhum erro nos tipos novos' "$DESTINO/U-08.txt"; then
    anotar U-08 0 "nenhum erro nos tipos novos"
else
    anotar U-08 1 "VEJA U-08.txt"
fi

registrar U-09 "Registro do painel (últimas 200 linhas)" journalctl -u guardiao-painel.service --no-pager -n 200 -o short-iso
c=$?; anotar U-09 "$c" "registro gravado"

registrar U-10 "Instalador dentro de /opt/guardiao" ls -l /opt/guardiao/instalacao/instalar.sh
c=$?; anotar U-10 "$c" "$(grep -v '^#' "$DESTINO/U-10.txt" | grep -q '^-.*instalar\.sh$' && echo existe || echo NÃO existe)"

{
    echo
    echo "RESUMO DA CONFERÊNCIA DA ATUALIZAÇÃO"
    for id in U-01 U-02 U-03 U-04 U-05 U-06 U-07 U-08 U-09 U-10; do
        echo "$id: ${resumo[$id]:-?}"
    done
    echo "Conferência gravada em: $DESTINO"
} | tee "$DESTINO/RESUMO.txt"

exit 0
