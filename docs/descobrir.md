# Descobrir a câmara de uma cidade

`descobrir/descobrir.py` encontra o código IBGE do município, o site da câmara e a plataforma usada. Só usa a biblioteca padrão do Python 3.10+.

```
python3 descobrir/descobrir.py "Cidade Exemplo MG"
python3 descobrir/descobrir.py "Cidade Exemplo/MG"
python3 descobrir/descobrir.py "Cidade Exemplo/MG" --url https://camara.exemplo.invalid
```

Maiúsculas, minúsculas e acentos não importam; a UF é a sigla.

## O que faz

1. Consulta a API de localidades do IBGE e compara os nomes sem acento. Se o nome for ambíguo ou só houver nomes parecidos, lista as opções e para.
2. Monta endereços candidatos com padrões comuns (`<slug>.<uf>.leg.br`, `www.` do mesmo, `camara<slug>.<uf>.gov.br`, `<slug>.cam.<uf>.gov.br`, `camaramunicipal<slug>.<uf>.gov.br`, `sapl.<slug>.<uf>.leg.br`) e testa um por vez, com pausa de 2 segundos.
3. Aceita só o site cujo título ou texto contém "Câmara Municipal" e o nome do município.
4. Identifica a plataforma: SAPL (quando `/api/parlamentares/legislatura/` responde JSON), Sistema Legislativo (quando a página tem links ou imagens em `*.sistemalegislativo.com.br`; imprime `plataforma: Sistema Legislativo`), SPLEGIS (quando a página tem links, imagens ou quadros para um host com "splegis" no nome; imprime `plataforma: SPLEGIS`), Câmara sem Papel (quando a página tem links ou imagens para um endereço `*camarasempapel.*`; imprime `plataforma: Câmara sem Papel` e o endereço da API), SAGL (quando a página tem a marca do portal ou um link para um host `e-processo.*` ou `sagl.*` e `/@@vereadores?op=init` responde JSON com `grupos`; nesse caso o bloco de config usa o portal como `url_base`), Ágape SPL (quando a página tem o crédito da Ágape Consultoria ou links `consulta-producao.aspx`/`consulta-tipo.aspx`; imprime `plataforma: Ágape SPL`), Exportação JSON (quando a página tem links para `/legislacao/projetos-de-lei` e `/legislativo/sessoes/pautas`; imprime `plataforma: Exportação JSON`), Rails com votações em CSV (quando a página liga `/sessoes_plenarias` e um subdomínio `votacoes.*`), HTML paginado (quando o menu traz `/projetos-leix` e `/sessoesx`; imprime `plataforma: HTML paginado`), Soluções Públicas (quando o rodapé tem link para `solucoespublicas.com`; imprime `plataforma: Soluções Públicas`), SUAP (quando a página liga à consulta pública de processos, `/camara/consulta_publica/`; imprime `plataforma: SUAP`) ou "desconhecida", listando os sinais encontrados.
5. Imprime o relatório e um bloco JSON com os campos que iriam para `cidade.config.json`. Quando a plataforma é reconhecida, o bloco traz o campo opcional `camara.plataforma` (`"sapl"`, `"sistema_legislativo"`, `"splegis"`, `"camara_sem_papel"`, `"sagl"`, `"agape_spl"`, `"exportacao_json"`, `"rails_votacoes"`, `"html_paginado"`, `"solucoes_publicas"` ou `"suap"`), que indica o conector a usar: [coletor-sapl.md](coletor-sapl.md), [coletor-sistema-legislativo.md](coletor-sistema-legislativo.md), [coletor-splegis.md](coletor-splegis.md), [coletor-camara-sem-papel.md](coletor-camara-sem-papel.md), [coletor-sagl.md](coletor-sagl.md), [coletor-agape-spl.md](coletor-agape-spl.md), [coletor-exportacao-json.md](coletor-exportacao-json.md), [coletor-rails-votacoes.md](coletor-rails-votacoes.md), [coletor-html-paginado.md](coletor-html-paginado.md), [coletor-solucoes-publicas.md](coletor-solucoes-publicas.md) ou [coletor-suap.md](coletor-suap.md). Para Câmara sem Papel, o bloco traz também `camara.camara_sem_papel_url`. O Ágape SPL costuma ficar em endereço diferente do site institucional: se o site da câmara só tem links para ele, rode de novo com `--url` apontando para o SPL. Para SUAP o bloco traz também `camara.suap_url`.

Com `--url`, o passo 2 é pulado: o endereço informado é só verificado e identificado.

## O que não faz

Não grava o `cidade.config.json`. A pessoa dona do projeto deve confirmar que o site é o oficial da câmara antes de seguir. Se nenhum candidato servir, informe a URL com `--url`.

## Testes

```
python3 -m unittest discover -s descobrir/teste
```

Os testes usam respostas simuladas e não acessam a rede.
