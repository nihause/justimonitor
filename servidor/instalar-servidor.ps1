<#
  Prepara o servidor do MeshCentral (ja baixado em C:\MeshCentral) de uma vez.
  Abrir por Instalar-Servidor.bat (pede a permissao de administrador).

  1. Protege a pasta e cria o servico, acessivel so neste computador.
  2. Abre o navegador para voce criar a conta de administrador e espera.
  3. Pede o login criado, cria o grupo Escritorio e publica o agente de tela
     para o botao "Baixar JustiMonitor" do site.
  4. So entao libera a rede do escritorio e o Tailscale. Antes de existir uma
     conta, o primeiro que acessasse viraria administrador.

  Pode ser rodado de novo sem estragar nada.
#>
param(
    [string]$Pasta = 'C:\MeshCentral',
    [int]$Porta = 443,
    [string]$DestinoAgente = 'C:\Apache24\conf\private\monitor_dados\instalador\MeshAgent.exe'
)
$ErrorActionPreference = 'Stop'

$identidade = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identidade)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Abra pelo Instalar-Servidor.bat e aceite a permissao de administrador.'
}
$configJson = Join-Path $Pasta 'meshcentral-data\config.json'
if (-not (Test-Path $configJson)) { throw "Nao encontrei $configJson" }

function Get-ServicoMesh { Get-Service -DisplayName 'MeshCentral' -ErrorAction SilentlyContinue }

Write-Host '1/4 Criando o servico...'
# A pasta guarda chaves privadas. Usuarios comuns nao podem ler nem alterar.
icacls $Pasta /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' "$($identidade.Name):(OI)(CI)RX" | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Falha ao ajustar as permissoes da pasta.' }
if (-not (Get-ServicoMesh)) {
    Push-Location $Pasta
    try { node node_modules\meshcentral --install } finally { Pop-Location }
    Start-Sleep -Seconds 10
}
$servico = Get-ServicoMesh
if (-not $servico) { throw 'O servico MeshCentral nao foi criado.' }
if ($servico.Status -ne 'Running') { Start-Service -InputObject $servico }

$banco = Join-Path $Pasta 'meshcentral-data\meshcentral.db'
function Test-ContaCriada { (Test-Path $banco) -and (Select-String -Path $banco -Pattern '"type":"user"' -Quiet) }

if (-not (Test-ContaCriada)) {
    Write-Host '2/4 Crie sua conta no navegador que vai abrir (aceite o aviso do certificado).'
    Start-Sleep -Seconds 10
    Start-Process "https://127.0.0.1:$Porta"
    $limite = (Get-Date).AddMinutes(20)
    while (-not (Test-ContaCriada)) {
        if ((Get-Date) -gt $limite) { throw 'Conta nao criada. Rode de novo quando quiser continuar.' }
        Start-Sleep -Seconds 5
    }
    Start-Sleep -Seconds 5
}

Write-Host '3/4 Entre com a conta do MeshCentral para preparar o agente de tela.'
$usuario = Read-Host 'Usuario do MeshCentral'
$segura = Read-Host 'Senha do MeshCentral' -AsSecureString
$ponteiro = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($segura)
try {
    $env:JM_SENHA = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ponteiro)
    node (Join-Path $PSScriptRoot 'publicar-agente-tela.js') $Pasta $usuario $Porta $DestinoAgente
    if ($LASTEXITCODE -ne 0) { throw 'Nao foi possivel publicar o agente de tela. Confira o login e rode de novo.' }
} finally {
    $env:JM_SENHA = $null
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ponteiro)
}

Write-Host '4/4 Liberando a rede do escritorio...'
$texto = [IO.File]::ReadAllText($configJson)
$novo = $texto -replace '(?m),\s*"portBind"\s*:\s*"127\.0\.0\.1"', ''
if ($novo -ne $texto) {
    Copy-Item $configJson "$configJson.antes-de-abrir-rede" -Force
    [IO.File]::WriteAllText($configJson, $novo)
}
# Rede local mais a faixa de enderecos do Tailscale. Nada vindo da internet.
$regra = 'JustiMonitor MeshCentral'
Get-NetFirewallRule -DisplayName $regra -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $regra -Direction Inbound -Action Allow -Protocol TCP `
    -LocalPort $Porta -RemoteAddress @('LocalSubnet', '100.64.0.0/10') -Profile Any | Out-Null
Restart-Service -InputObject (Get-ServicoMesh)

Write-Host ''
Write-Host 'Pronto. Agora o arquivo baixado no site tambem instala o Ver tela.'
