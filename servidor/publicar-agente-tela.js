// Garante o grupo "Escritorio" no MeshCentral e publica o instalador do agente
// de tela na pasta de onde o site de Produtividade o entrega.
// Uso: node publicar-agente-tela.js <PastaMeshCentral> <usuario> <porta> <destino> [certificado]
// A senha vem em JM_SENHA e nunca vai para a linha de comando.
'use strict';
const fs = require('fs');
const path = require('path');
const https = require('https');
const { execFileSync } = require('child_process');

const [pasta, usuario, porta, destino, certificado] = process.argv.slice(2);
const meshctrl = path.join(pasta, 'node_modules', 'meshcentral', 'meshctrl.js');
const caArquivo = certificado || path.join(pasta, 'meshcentral-data', 'root-cert-public.crt');
const adaptador = path.join(__dirname, '..', 'justimonitor', 'central', 'meshctrl_seguro.js');
const GRUPO = 'Escritorio';

function falhar(mensagem) {
    console.error(mensagem);
    process.exit(1);
}

function ctl(...argumentos) {
    return execFileSync(process.execPath, [adaptador, meshctrl, ...argumentos,
        '--url', `wss://127.0.0.1:${porta}`, '--loginuser', usuario],
        { env: Object.assign({}, process.env, { JM_CA: caArquivo }), encoding: 'utf8', timeout: 60000 }).trim();
}

function grupos() {
    const saida = ctl('listdevicegroups', '--json');
    try { return JSON.parse(saida); } catch (ex) { return falhar(saida || 'O MeshCentral nao respondeu.'); }
}

let grupo = grupos().find((g) => g.name === GRUPO);
if (!grupo) {
    ctl('adddevicegroup', '--name', GRUPO);
    grupo = grupos().find((g) => g.name === GRUPO);
}
if (!grupo) falhar('Nao foi possivel criar o grupo ' + GRUPO + '.');

const id = encodeURIComponent(grupo._id.split('/').pop());
https.get({
    host: '127.0.0.1', port: Number(porta), ca: fs.readFileSync(caArquivo),
    path: `/meshagents?id=4&meshid=${id}&installflags=0`,
}, (resposta) => {
    const partes = [];
    resposta.on('data', (p) => partes.push(p));
    resposta.on('end', () => {
        const corpo = Buffer.concat(partes);
        if (resposta.statusCode !== 200 || corpo.length < 100000 || corpo.slice(0, 2).toString() !== 'MZ') {
            falhar('O MeshCentral nao entregou o instalador do agente (HTTP ' + resposta.statusCode + ').');
        }
        // Agente sem endereco fixo (modo LANonly) nao serve para esta implantacao.
        if (!corpo.includes('MeshServer=wss://')) {
            falhar('O agente saiu sem o endereco do servidor. Retire LANonly do config.json.');
        }
        fs.mkdirSync(path.dirname(destino), { recursive: true });
        fs.writeFileSync(destino + '.tmp', corpo);
        fs.renameSync(destino + '.tmp', destino);
        console.log('Agente de tela publicado em ' + destino);
    });
}).on('error', (erro) => falhar('Falha ao baixar o agente: ' + erro.message));
