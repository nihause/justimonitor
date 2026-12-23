"""Le a conexao direto do banco_principal.ini do JustiSOFT.

Reimplementa o codec de uBancoConfig.pas (CodificarLinhaConexao /
DecodificarLinhaConexao): XOR com a chave 'JustiSOFTBancoConfig' e o termo
posicional (i*31) & 0xFFFF, 4 digitos hex por caractere, prefixo 'JSBC1:'.
A linha aberta e 'Database|Usuario|Senha'.

Assim o JustiMonitor usa a MESMA conexao que o JustiSOFT ja tem configurado na
maquina, sem o administrador redigitar nada no ini do monitor.
"""
from __future__ import annotations

import configparser
import os
from dataclasses import dataclass

CHAVE = "JustiSOFTBancoConfig"
PREFIXO = "JSBC1:"

INI_JUSTISOFT_PADRAO = r"C:\JustiSOFT\ini\banco_principal.ini"


@dataclass
class Conexao:
    database: str   # ja no formato dsn do fdb: HOST[/PORTA]:CAMINHO
    usuario: str
    senha: str


def codificar(texto: str) -> str:
    saida = []
    for i, ch in enumerate(texto, start=1):
        pos = (i - 1) % len(CHAVE)
        valor = (ord(ch) ^ ord(CHAVE[pos]) ^ ((i * 31) & 0xFFFF)) & 0xFFFF
        saida.append(f"{valor:04X}")
    return "".join(saida)


def decodificar(texto: str) -> str | None:
    if len(texto) % 4 != 0:
        return None
    saida = []
    for bloco in range(0, len(texto), 4):
        i = bloco // 4 + 1
        try:
            valor = int(texto[bloco:bloco + 4], 16)
        except ValueError:
            return None
        pos = (i - 1) % len(CHAVE)
        valor = valor ^ ord(CHAVE[pos]) ^ ((i * 31) & 0xFFFF)
        saida.append(chr(valor & 0xFFFF))
    return "".join(saida)


def _linha_para_leitura(linha: str) -> str | None:
    linha = linha.strip()
    if linha.upper().startswith(PREFIXO.upper()):
        return decodificar(linha[len(PREFIXO):])
    # linhas antigas em texto puro Database|Usuario|Senha
    return linha


def _quebrar(aberta: str) -> Conexao | None:
    if not aberta:
        return None
    partes = aberta.split("|")
    db = partes[0].strip() if len(partes) > 0 else ""
    usuario = partes[1].strip() if len(partes) > 1 else "SYSDBA"
    senha = partes[2] if len(partes) > 2 else ""
    if not db:
        return None
    return Conexao(database=db, usuario=usuario or "SYSDBA", senha=senha)


def _valor_chave(caminho: str, chave: str) -> str | None:
    """Varredura tolerante, como o TIniFile do Delphi: ignora linhas de
    separador e comentario, pega 'chave = valor' sem exigir ini valido."""
    for enc in ("utf-8-sig", "latin-1"):
        try:
            with open(caminho, encoding=enc) as fp:
                linhas = fp.readlines()
            break
        except UnicodeDecodeError:
            continue
    else:
        return None
    alvo = chave.strip().upper()
    for linha in linhas:
        bruta = linha.rstrip("\n")
        if "=" not in bruta:
            continue
        nome, _, valor = bruta.partition("=")
        if nome.strip().upper() == alvo:
            return valor.strip()
    return None


def ler_principal(caminho: str = INI_JUSTISOFT_PADRAO) -> Conexao | None:
    """Le a chave BancoPrincipal do banco_principal.ini e devolve a conexao
    decodificada. Devolve None se o arquivo ou a chave nao existirem."""
    if not os.path.exists(caminho):
        return None
    valor = _valor_chave(caminho, "BancoPrincipal")
    if not valor:
        return None
    aberta = _linha_para_leitura(valor)
    return _quebrar(aberta) if aberta else None
