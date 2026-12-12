#!/usr/bin/env node
// node publicar/conferir.mjs [--relay wss://...] [--config caminho]
// Só lê dos relays, sem chave. Compara perfil, artigos e wiki locais com o que está publicado.
import { conferirTudo, contextoComum, falhar } from './lib/etapas.mjs';

async function principal() {
  const { cfg, relaysLeitura } = contextoComum(process.argv.slice(2));
  const limpo = await conferirTudo(cfg, relaysLeitura);
  console.log(limpo ? 'Conferência: tudo publicado e igual ao local.' : 'Conferência: há diferenças (veja acima).');
  if (!limpo) process.exitCode = 1;
}

principal().catch(falhar);
