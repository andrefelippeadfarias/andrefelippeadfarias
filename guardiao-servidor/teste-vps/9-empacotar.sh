#!/usr/bin/env bash
# Fase 9: junta as saídas do teste num arquivo .tar.gz para entregar ao dono.
# Não muda nada no servidor: só lê. Roda a conferência final (3-conferir.sh) só com --conferir
# ou se ainda não há nenhuma pasta saidas/conferir-*.
# Antes de empacotar procura segredos nas saídas; se achar, para (a não ser com --mesmo-assim).
# Grava LEIA-ME.txt, possiveis-segredos.txt e resultado-guardiao-*.tar.gz em
# /root/guardiao-teste (ou na pasta de GUARDIAO_TESTE).
# Uso: sudo bash teste-vps/9-empacotar.sh [--mesmo-assim] [--conferir]
source "$(dirname "${BASH_SOURCE[0]}")/comum.sh"

ajuda() {
    sed -n '2,8p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

mesmo_assim=0
conferir=0
for opcao in "$@"; do
    case "$opcao" in
        --mesmo-assim) mesmo_assim=1 ;;
        --conferir) conferir=1 ;;
        --sem-conferir) ;;  # opção antiga: aceita e não faz nada
        --ajuda|-h) ajuda; exit 0 ;;
        *) ajuda; exit 2 ;;
    esac
done

exigir_root
if [ ! -d "$SAIDAS" ]; then
    echo "ERRO: não há saídas em $SAIDAS; rode as fases antes" >&2
    exit 2
fi

if [ "$conferir" -eq 0 ] && ! compgen -G "$SAIDAS/conferir-*" > /dev/null; then
    conferir=1
fi
if [ "$conferir" -eq 1 ]; then
    titulo "Conferência final"
    bash "$TESTE_VPS/3-conferir.sh"
fi

if [ -e "$GT/token.tmp" ]; then
    echo "ATENÇÃO: ainda existe $GT/token.tmp (arquivo do token do Telegram). Apague com: sudo shred -u $GT/token.tmp"
    exit 4
fi

versao="$(sed -n 's/^__version__ = ["'\'']\([^"'\'']*\)["'\''].*/\1/p' "$PACOTE/guardiao/__init__.py" 2>/dev/null | head -n 1)"
[ -n "$versao" ] || versao="?"

LEIAME="$GT/LEIA-ME.txt"
{
    echo "Resultado do teste do Guardião"
    echo "Data e hora: $(agora)"
    echo "Servidor: $(hostname 2>/dev/null || echo '?')"
    echo "Versão do pacote: $versao"
    echo
    echo "Conteúdo de saidas/:"
    ls -la --time-style=long-iso "$SAIDAS"
    echo "Pasta vazia quer dizer que a fase foi recusada ou pulada."
} > "$LEIAME"

titulo "Procura de segredos"
locais=("$SAIDAS" "$LEIAME")
[ -d "$GT/amostras" ] && locais+=("$GT/amostras")
LISTA="$GT/possiveis-segredos.txt"
: > "$LISTA"

# procurar TIPO OPÇÃO_EXTRA PADRÃO: grava só "arquivo:linha: tipo", nunca o trecho achado.
procurar() {
    local tipo="$1" extra="$2" padrao="$3"
    local opcoes=(-r -n -I -E)
    [ -z "$extra" ] || opcoes+=("$extra")
    grep "${opcoes[@]}" -e "$padrao" -- "${locais[@]}" 2>/dev/null \
        | cut -d: -f1,2 | sed "s/\$/: $tipo/" >> "$LISTA"
}
procurar "token do Telegram" "" '[0-9]{8,10}:[A-Za-z0-9_-]{35}'
procurar "chave privada" "" '-----BEGIN [A-Z ]*PRIVATE KEY-----'
procurar "chave da AWS" "" 'AKIA[0-9A-Z]{16}'
procurar "senha em endereço" "" '[a-z][a-z0-9+.-]*://[^/[:space:]:@]+:[^@/[:space:]*]{3,}@'
procurar "senha ou token em texto" "-i" "(senha|password|passwd|secret|token|api[_-]?key)[\"']?[[:space:]]*[=:][[:space:]]*[\"']?[^[:space:]\"'*/]{8,}"
procurar "linha de comando do auditd (em hexadecimal)" "" 'proctitle=[0-9A-F]{16,}'

achados="$(grep -c . "$LISTA")"
if [ "$achados" -gt 0 ]; then
    echo "POSSÍVEL SEGREDO em $achados lugar(es):"
    cat "$LISTA"
    echo "Abra cada arquivo na linha indicada. Se for segredo de verdade, apague o trecho e rode este script de novo. Se for alarme falso, rode de novo com --mesmo-assim e diga no relatório quais linhas eram."
    if [ "$mesmo_assim" -eq 0 ]; then
        exit 4
    fi
    echo "Seguindo mesmo assim (--mesmo-assim)."
else
    echo "Nenhum possível segredo encontrado."
fi

titulo "Pacote"
nome="resultado-guardiao-$(hostname -s 2>/dev/null || echo servidor)-$(date +%Y%m%d-%H%M).tar.gz"
pacote="$GT/$nome"
itens=(saidas LEIA-ME.txt)
[ -d "$GT/amostras" ] && itens+=(amostras)
if ! tar -czf "$pacote" -C "$GT" "${itens[@]}"; then
    echo "ERRO: não consegui criar $pacote" >&2
    exit 1
fi
chmod 600 "$pacote"

echo "Resultado: $pacote"
echo "Tamanho: $(du -h "$pacote" | cut -f1)"
echo "SHA-256: $(sha256sum "$pacote" | cut -d' ' -f1)"
echo "Copie este arquivo para fora do servidor e entregue ao dono, junto com o relatório."
exit 0
