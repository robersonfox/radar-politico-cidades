import WebSocket from 'ws';

export const pausa = (ms) => new Promise((r) => setTimeout(r, ms));

function abrir(url, tempoMs) {
  return new Promise((resolver, rejeitar) => {
    const socket = new WebSocket(url, { handshakeTimeout: tempoMs });
    socket.once('open', () => resolver(socket));
    socket.once('error', (erro) => rejeitar(erro));
  });
}

export async function conectar(urls, { tempoMs = 10000, aoFalhar = () => {} } = {}) {
  const conexoes = [];
  for (const url of urls) {
    try {
      const socket = await abrir(url, tempoMs);
      socket.on('error', () => {});
      conexoes.push({ url, socket });
    } catch (erro) {
      aoFalhar(url, erro);
    }
  }
  return conexoes;
}

export function fechar(conexoes) {
  for (const { socket } of conexoes) socket.close();
}

function publicarEm({ socket }, evento, tempoMs) {
  return new Promise((resolver) => {
    const limite = setTimeout(() => finalizar({ aceito: false, motivo: 'tempo esgotado' }), tempoMs);
    const aoMensagem = (dados) => {
      let m;
      try {
        m = JSON.parse(dados.toString());
      } catch {
        return;
      }
      if (m[0] === 'OK' && m[1] === evento.id) {
        const motivo = String(m[3] ?? '');
        finalizar({ aceito: m[2] === true || motivo.startsWith('duplicate'), motivo });
      }
    };
    const aoFechar = () => finalizar({ aceito: false, motivo: 'conexão encerrada' });
    function finalizar(resultado) {
      clearTimeout(limite);
      socket.removeListener('message', aoMensagem);
      socket.removeListener('close', aoFechar);
      resolver(resultado);
    }
    socket.on('message', aoMensagem);
    socket.on('close', aoFechar);
    try {
      socket.send(JSON.stringify(['EVENT', evento]));
    } catch (erro) {
      finalizar({ aceito: false, motivo: erro.message });
    }
  });
}

export async function publicarEvento(conexoes, evento, { tempoMs = 10000 } = {}) {
  const resultados = await Promise.all(conexoes.map(async (c) => ({ url: c.url, ...(await publicarEm(c, evento, tempoMs)) })));
  return { aceites: resultados.filter((r) => r.aceito).length, total: conexoes.length, resultados };
}

export function consultar(url, filtros, { tempoMs = 30000 } = {}) {
  return new Promise((resolver) => {
    const eventos = [];
    let socket;
    const limite = setTimeout(() => encerrar(false), tempoMs);
    const id = `c${Math.random().toString(36).slice(2, 10)}`;
    function encerrar(respondeu) {
      clearTimeout(limite);
      try {
        socket?.close();
      } catch {
        // conexão já encerrada
      }
      resolver({ url, respondeu, eventos });
    }
    abrir(url, 10000).then((s) => {
      socket = s;
      s.on('error', () => {});
      s.on('close', () => encerrar(false));
      s.on('message', (dados) => {
        let m;
        try {
          m = JSON.parse(dados.toString());
        } catch {
          return;
        }
        if (m[0] === 'EVENT' && m[1] === id) eventos.push(m[2]);
        else if (m[0] === 'EOSE' && m[1] === id) encerrar(true);
      });
      s.send(JSON.stringify(['REQ', id, ...filtros]));
    }, () => encerrar(false));
  });
}

export async function consultarVarios(urls, filtros, opcoes) {
  const respostas = await Promise.all(urls.map((u) => consultar(u, filtros, opcoes)));
  const porId = new Map();
  for (const r of respostas) for (const e of r.eventos) porId.set(e.id, e);
  return { respostas, eventos: [...porId.values()], algumRespondeu: respostas.some((r) => r.respondeu) };
}
