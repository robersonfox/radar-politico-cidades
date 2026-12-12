import readline from 'node:readline';

export function perguntar(pergunta, { entrada = process.stdin, saida = process.stdout } = {}) {
  return new Promise((resolver) => {
    const rl = readline.createInterface({ input: entrada, output: saida });
    rl.question(pergunta, (resposta) => {
      rl.close();
      resolver(resposta.trim());
    });
  });
}
