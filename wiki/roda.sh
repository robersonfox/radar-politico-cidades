#!/usr/bin/env bash
# Regera a wiki e os artigos da cidade a partir de dados/tratado e cidade.config.json, e verifica tudo. Sem rede, sem assinatura.
# Uso: bash wiki/roda.sh            (dados/tratado + cidade.config.json)
#      bash wiki/roda.sh --exemplo  (exemplo/dados/tratado + exemplo/cidade.config.json; grava em saida/)
# Variáveis opcionais: CIDADE_CONFIG, DADOS_TRATADO, SAIDA_DIR.
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
if [ "${1:-}" = "--exemplo" ]; then
    export CIDADE_CONFIG="$RAIZ/exemplo/cidade.config.json"
    export DADOS_TRATADO="$RAIZ/exemplo/dados/tratado"
elif [ -n "${1:-}" ]; then
    echo "uso: bash wiki/roda.sh [--exemplo]" >&2
    exit 2
fi
cd "$RAIZ/wiki"
python3 gerar_comissoes_sessoes.py
python3 gerar_wiki.py
python3 gerar_prefeito.py
python3 ../artigos/gerar_artigos.py
python3 verificar.py
