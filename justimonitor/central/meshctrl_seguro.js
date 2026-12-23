// Adaptador do meshctrl.js (cliente oficial do MeshCentral).
// 1. O meshctrl desliga a conferencia do certificado. Aqui ela volta a valer,
//    contra o certificado raiz do proprio servidor (JM_CA).
// 2. A senha chega por variavel de ambiente e nunca aparece na linha de comando
//    do processo, visivel no Gerenciador de Tarefas.
// Uso: node meshctrl_seguro.js <caminho do meshctrl.js> <comando> [opcoes]
'use strict';
const fs = require('fs');
const path = require('path');
const { createRequire } = require('module');

const meshctrl = path.resolve(process.argv[2]);
const exigir = createRequire(meshctrl);
const caminhoWs = exigir.resolve('ws');
const WebSocketOriginal = exigir('ws');
const ca = fs.readFileSync(process.env.JM_CA);

class WebSocketVerificado extends WebSocketOriginal {
    constructor(url, opcoes) {
        const limpas = Object.assign({}, opcoes);
        delete limpas.checkServerIdentity;
        limpas.rejectUnauthorized = true;
        limpas.ca = ca;
        super(url, limpas);
    }
}
require.cache[caminhoWs].exports = WebSocketVerificado;

const senha = process.env.JM_SENHA || '';
delete process.env.JM_SENHA;
process.argv = [process.argv[0], meshctrl].concat(process.argv.slice(3), ['--loginpass', senha]);

// O meshctrl so executa quando e o modulo principal.
require('module').runMain();
