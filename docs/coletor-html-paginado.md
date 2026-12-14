# Coletor HTML paginado

`coletor/html_paginado.py` coleta, a partir das páginas HTML públicas, os dados de uma câmara com portal próprio, sem API, em que as listas são tabelas paginadas por `?pagina=N`. Grava os arquivos de `dados/tratado/` no formato de [formato-dos-dados.md](formato-dos-dados.md). Só biblioteca padrão do Python 3 (reaproveita o leitor de HTML e o cliente com cache de `coletor/sistema_legislativo.py`).

**Validação:** foi validado em **uma** câmara, com uma coleta limitada (5 requisições, ano corrente). Outras câmaras com o mesmo portal podem ter nomes de caminho ou layout diferentes; o coletor avisa quando não reconhece vereadores, proposições ou sessões.

Como reconhecer o portal: o menu do site tem os endereços `/projetos-leix` (projetos de lei em tramitação), `/sessoesx` (sessões) e `/vereadores-atuais`, e as listas trazem a paginação `pagina=N`. O `descobrir/descobrir.py` identifica o par `projetos-leix` + `sessoesx` no menu (veja [descobrir.md](descobrir.md)).

```
python3 coletor/html_paginado.py --config /caminho/para/cidade.config.json [--anos 2026] [--limite 200] [--limite-sessoes 15]
```

O config precisa de `camara.url_base` (ex.: `https://camara.exemplo.invalid`), `anos` e `data_coleta`. Os arquivos são gravados relativos à pasta do config: `dados/bruto/` (cache das páginas) e `dados/tratado/`.

## Coleta educada

Uma requisição por vez, pausa mínima de 2 s, User-Agent identificado e cache em disco (`dados/bruto/<sha1 da URL, 16 primeiros caracteres>.html`, igual ao Sistema Legislativo): repetir o comando não repete requisições já feitas. Há um teto de requisições (`--max-requisicoes`, padrão 100); ao atingi-lo, ou diante de erro de rede, resposta 4xx ou falha de certificado, a coleta para com mensagem. Com `--somente-cache` nada vai à rede.

## Opções de amostra

| Opção | Padrão | Efeito |
|---|---|---|
| `--anos` | todos do config | Subconjunto dos anos |
| `--limite` | 200 | Máximo de proposições |
| `--limite-sessoes` | 15 | Sessões passadas mais recentes e, separadamente, sessões futuras mais próximas |
| `--max-requisicoes` | 100 | Teto de requisições de rede |
| `--somente-cache` | desligado | Não acessa a rede; falha se faltar página |

Cada página de proposições traz 20 itens, do mais novo ao mais antigo. A coleta pagina até atingir o limite ou até uma página só com itens anteriores aos anos pedidos. `cobertura.json` registra `anos_coletados`, `limites` (`materias` e `sessoes`) e `amostra` (`true` quando `--anos` é só parte dos anos do config ou algum limite foi atingido).

## Mapeamento

- **vereadores**: página `/vereadores-atuais`. Só nome parlamentar, partido e link do perfil. O sufixo " - Licenciado/Licenciada" do nome é removido (a licença não é gravada).
- **proposicoes**: lista `/projetos-leix` (tipo "Projeto de Lei", `grupo` `projeto`). Título, número, ano, data de entrada (`data_protocolo`), autoria, ementa e status (`situacao`) como o site publica. Autoria igual ao nome parlamentar de um vereador vira `vereador`; "Prefeitura" ou "Poder Executivo" vira `executivo` (e `origem` `Executivo`); o resto vira `outro`. O portal não tem página por proposição: `url` aponta para a lista. `id` é o identificador interno da lista. A tramitação ("Movimentação") não é gravada porque o contrato não tem campo para ela.
- **sessoes**: lista `/sessoesx` (número, ano, data, categoria e link da ata em PDF). Só sessões plenárias; `tipo` é a categoria sem "Sessão" (ex.: "Ordinária"), `url` é o PDF da ata, `hora` e `video` ficam nulos.
- **presencas, pautas, comissoes, votos**: **listas vazias**. No portal esses dados existem só em PDF (frequência mensal, ordem do dia, atas) e o coletor não lê PDF. Nunca se deduz voto nem presença.

## Limitações e o que não foi validado

- Só são coletados os projetos de lei em tramitação. Leis, resoluções, decretos legislativos, atos da mesa, requerimentos, indicações e moções têm listas próprias no portal que **não foram lidas nem validadas**.
- O site mostra `Status` vazio na maioria dos projetos: nesses casos `situacao` fica vazia (a página gerada mostra "Situação oficial:" sem texto) e a localização atual não é usada no lugar.
- Alguns projetos (por exemplo, títulos honoríficos) vêm com o campo autor vazio no portal: `autores` fica vazia e eles não aparecem nas páginas dos vereadores.
- O filtro por ano do portal é um formulário POST e não é usado: o coletor lê as páginas em ordem até passar do ano pedido.
- Validado com dados reais: vereadores (29 no site e 29 coletados), 45 projetos de lei de 2026 (numeração contínua de 267 a 223, 3 páginas), 10 sessões plenárias mais recentes, geração da wiki e verificador. Não validado: coleta completa (214 páginas de projetos), páginas de sessões mais antigas, outros anos, sessões futuras e o endereço de paginação além das páginas lidas.

## Testes

```
python3 -m unittest discover -s coletor/teste
```

Os testes usam HTML fictício e não acessam a rede.
