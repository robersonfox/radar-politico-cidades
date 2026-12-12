export function lerArgumentos(argv) {
  const tem = (nome) => argv.includes(`--${nome}`);
  const valores = (nome) => argv.flatMap((a, i) => (a === `--${nome}` && argv[i + 1] !== undefined ? [argv[i + 1]] : []));
  const valor = (nome) => valores(nome)[0];
  const lista = (nome) => {
    const i = argv.indexOf(`--${nome}`);
    if (i < 0) return [];
    const itens = [];
    for (const a of argv.slice(i + 1)) {
      if (a.startsWith('--')) break;
      itens.push(a);
    }
    return itens;
  };
  return { tem, valor, valores, lista };
}

export function numeroPositivo(texto, padrao, nome) {
  if (texto === undefined) return padrao;
  const n = Number(texto);
  if (!Number.isFinite(n) || n < 0) throw new Error(`Valor inválido para --${nome}: ${texto}`);
  return n;
}
