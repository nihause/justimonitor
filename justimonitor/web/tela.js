const $ = (id) => document.getElementById(id);
let codigo = location.hash.slice(1);
const assistir = Boolean(codigo);
let chave = "";
let pc;
let stream;
let timer;
let encerrada = false;
let falhas = 0;

$("orientacao").textContent = assistir
  ? "Abra o convite para assistir à tela compartilhada."
  : "Escolha a tela ou janela e envie o convite à pessoa que vai assistir.";
$("iniciar").textContent = assistir ? "Abrir transmissão" : "Compartilhar minha tela";
$("iniciar").hidden = false;

async function sinal(acao, sdp) {
  const resposta = await fetch("/sinal", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ acao, codigo, chave, sdp }),
    signal: AbortSignal.timeout(8000),
  });
  const dados = await resposta.json();
  if (!resposta.ok) {
    throw Object.assign(new Error(dados.erro), { status: resposta.status });
  }
  return dados;
}

function encerrar(mensagem = "Sessão encerrada.") {
  if (encerrada) return;
  encerrada = true;
  clearTimeout(timer);
  stream?.getTracks().forEach((track) => track.stop());
  pc?.close();
  $("video").srcObject = null;
  $("video").hidden = true;
  $("convite").hidden = true;
  $("parar").hidden = true;
  $("status").textContent = mensagem;
  if (chave) {
    navigator.sendBeacon("/sinal", new Blob(
      [JSON.stringify({ acao: "sair", codigo, chave })],
      { type: "application/json" },
    ));
  }
}

async function descricaoLocal(descricao) {
  await pc.setLocalDescription(descricao);
  if (pc.iceGatheringState !== "complete") {
    await new Promise((resolve, reject) => {
      const limite = setTimeout(() => {
        pc.removeEventListener("icegatheringstatechange", verificar);
        reject(new Error("A preparação da conexão demorou demais."));
      }, 10000);
      function verificar() {
        if (pc.iceGatheringState === "complete") {
          clearTimeout(limite);
          pc.removeEventListener("icegatheringstatechange", verificar);
          resolve();
        }
      }
      pc.addEventListener("icegatheringstatechange", verificar);
      verificar();
    });
  }
  return pc.localDescription.sdp;
}

async function acompanhar() {
  if (encerrada) return;
  try {
    const estado = await sinal("estado");
    if (encerrada) return;
    falhas = 0;
    if (assistir && estado.oferta && !pc.remoteDescription) {
      await pc.setRemoteDescription({ type: "offer", sdp: estado.oferta });
      await sinal("resposta", await descricaoLocal(await pc.createAnswer()));
    } else if (!assistir && estado.resposta && !pc.remoteDescription) {
      await pc.setRemoteDescription({ type: "answer", sdp: estado.resposta });
      $("convite").hidden = true;
    }
  } catch (erro) {
    if (erro.status || ++falhas >= 3 || erro instanceof DOMException && erro.name !== "TimeoutError") {
      encerrar(erro.message);
    }
  }
  if (!encerrada) timer = setTimeout(acompanhar, 1000);
}

$("iniciar").addEventListener("click", async () => {
  $("iniciar").hidden = true;
  try {
    if (!window.isSecureContext || !window.RTCPeerConnection) {
      throw new Error("Abra a página por HTTPS em um navegador compatível com WebRTC.");
    }
    if (!assistir) {
      if (!navigator.mediaDevices?.getDisplayMedia) {
        throw new Error("Este navegador não oferece captura de tela.");
      }
      stream = await navigator.mediaDevices.getDisplayMedia({
        video: { frameRate: { ideal: 15, max: 30 } },
        audio: false,
      });
      stream.getVideoTracks()[0].addEventListener("ended", () => encerrar());
    }
    pc = new RTCPeerConnection();
    pc.onconnectionstatechange = () => {
      if (pc.connectionState === "connected") {
        $("status").textContent = assistir ? "Transmitindo ao vivo." : "Sua tela está sendo compartilhada.";
      }
      if (pc.connectionState === "failed") encerrar("Não foi possível conectar os dois computadores.");
    };

    if (assistir) {
      ({ chave } = await sinal("entrar"));
      pc.ontrack = ({ streams }) => {
        $("video").srcObject = streams[0];
        $("video").hidden = false;
      };
      $("status").textContent = "Conectando à transmissão…";
    } else {
      ({ codigo, chave } = await sinal("criar"));
      if (encerrada) {
        await sinal("sair");
        return;
      }
      stream.getTracks().forEach((track) => pc.addTrack(track, stream));
      await sinal("oferta", await descricaoLocal(await pc.createOffer()));
      if (encerrada) return;
      $("link").value = location.origin + "/#" + codigo;
      $("convite").hidden = false;
      $("status").textContent = "Aguardando a pessoa convidada.";
    }
    $("parar").hidden = false;
    acompanhar();
  } catch (erro) {
    encerrar(erro.name === "NotAllowedError" ? "Compartilhamento cancelado." : erro.message);
    $("status").textContent += " Atualize a página para tentar novamente.";
  }
});

$("parar").addEventListener("click", () => encerrar());
$("copiar").addEventListener("click", async () => {
  $("link").select();
  try {
    await navigator.clipboard.writeText($("link").value);
    $("copiar").textContent = "Link copiado";
  } catch {
    $("copiar").textContent = "Copie o link selecionado";
  }
});
window.addEventListener("pagehide", () => encerrar());
