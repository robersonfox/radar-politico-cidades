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
4. Identifica a plataforma: SAPL (quando `/api/parlamentares/legislatura/` responde JSON), Sistema Legislativo (quando a página tem links ou imagens em `*.sistemalegislativo.com.br`; imprime `plataforma: Sistema Legislativo`), SAGL (quando a página tem a marca do portal ou um link para um host `e-processo.*` ou `sagl.*` e `/@@vereadores?op=init` responde JSON com `grupos`; nesse caso o bloco de config usa o portal como `url_base`) ou "desconhecida", listando os sinais encontrados.
5. Imprime o relatório e um bloco JSON com os campos que iriam para `cidade.config.json`. Quando a plataforma é reconhecida, o bloco traz o campo opcional `camara.plataforma` (`"sapl"`, `"sistema_legislativo"` ou `"sagl"`), que indica o conector a usar: [coletor-sapl.md](coletor-sapl.md) ou [coletor-sistema-legislativo.md](coletor-sistema-legislativo.md) ou [coletor-sagl.md](coletor-sagl.md).

Com `--url`, o passo 2 é pulado: o endereço informado é só verificado e identificado.

## O que não faz

Não grava o `cidade.config.json`. A pessoa dona do projeto deve confirmar que o site é o oficial da câmara antes de seguir. Se nenhum candidato servir, informe a URL com `--url`.

## Testes

```
python3 -m unittest discover -s descobrir/teste
```

Os testes usam respostas simuladas e não acessam a rede.
