# Testa, compila e monta a versao do JustiMonitor. Sem -Publicar, so gera os arquivos em dist\.
#   .\ferramentas\Publicar-Versao.ps1 -Notas "Correcao X|Melhoria Y" [-Publicar]
# A versao vem de justimonitor\__init__.py. Com -Publicar: cria a Release no GitHub (de onde o
# instalador baixa o programa) e depois copia instalador e programa para o site da RODSOFT.
param(
    [string]$Notas = '',
    [string]$Repositorio = 'nihause/justimonitor',
    [string]$Site = '\\rodrigonchagas\htdocs\rodrigonchagas\download\items\justimonitor',
    [string]$Iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    [switch]$Publicar
)
$ErrorActionPreference = 'Stop'
$raiz = Split-Path $PSScriptRoot
Push-Location $raiz
try {
    $versao = (python -c "import justimonitor; print(justimonitor.__version__)").Trim()
    if ($versao -notmatch '^\d+\.\d+\.\d+$') { throw "Versao invalida: $versao" }

    # Pelo cmd, para o texto que o Python manda ao stderr nao virar erro no PowerShell 5.
    cmd /c "python -m unittest discover -s tests -t . 2>&1"
    if ($LASTEXITCODE) { throw 'Os testes falharam.' }
    cmd /c "python -m PyInstaller --noconfirm --log-level ERROR JustiMonitor.spec 2>&1"
    if ($LASTEXITCODE) { throw 'O PyInstaller falhou.' }
    # O termo mostrado pelo instalador e o mesmo texto do programa.
    python -c "from justimonitor import app; open(r'dist\termo.txt','w',encoding='ascii').write(app.TEXTO_CIENCIA)"
    if ($LASTEXITCODE) { throw 'Falha ao gerar o termo.' }

    $exe = Join-Path $raiz 'dist\JustiMonitor.exe'
    $setup = Join-Path $raiz 'dist\JustiMonitor-Instalador.exe'
    $sha = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
    & $Iscc /Qp "/DVersao=$versao" "/DSha256=$sha" "/DTermo=$raiz\dist\termo.txt" "/DSaida=$raiz\dist" 'instalador\JustiMonitor.iss'
    if ($LASTEXITCODE) { throw 'O Inno Setup falhou.' }
    $shaSetup = (Get-FileHash $setup -Algorithm SHA256).Hash.ToLower()
    Write-Host "JustiMonitor $versao`n  programa   $sha`n  instalador $shaSetup"
    if (-not $Publicar) { return }
    if (-not $Notas) { throw 'Informe -Notas para publicar.' }

    # GitHub, com a credencial ja guardada no Windows
    $env:GIT_TERMINAL_PROMPT = '0'
    $cred = "protocol=https`nhost=github.com`n`n" | git credential fill
    $token = ($cred | Where-Object { $_ -like 'password=*' }) -replace '^password=', ''
    if (-not $token) { throw 'Sem credencial do GitHub.' }
    [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
    $h = @{ Authorization = "Bearer $token"; Accept = 'application/vnd.github+json'; 'User-Agent' = 'JustiMonitor-Release' }
    $api = "https://api.github.com/repos/$Repositorio/releases"
    $corpo = @{ tag_name = "v$versao"; target_commitish = 'main'; name = "JustiMonitor $versao"; body = $Notas.Replace('|', "`n"); draft = $true } | ConvertTo-Json
    $r = Invoke-RestMethod $api -Method Post -Headers $h -Body ([Text.Encoding]::UTF8.GetBytes($corpo)) -ContentType 'application/json'
    $up = $r.upload_url -replace '\{.*$', ''
    $ProgressPreference = 'SilentlyContinue'
    foreach ($f in $exe, $setup) {
        $nome = Split-Path $f -Leaf
        Write-Host "Enviando $nome..."
        $a = Invoke-RestMethod "$($up)?name=$nome" -Method Post -Headers $h -InFile $f -ContentType 'application/octet-stream'
        $esperado = 'sha256:' + (Get-FileHash $f -Algorithm SHA256).Hash.ToLower()
        if ($a.digest -ne $esperado) { throw "O GitHub recebeu $nome diferente. A release ficou como rascunho." }
    }
    $r = Invoke-RestMethod "$api/$($r.id)" -Method Patch -Headers $h -Body '{"draft":false,"make_latest":"true"}' -ContentType 'application/json'
    Write-Host "GitHub: $($r.html_url)"

    # Site. O versao.json vai por ultimo: e ele que anuncia a versao aos computadores.
    New-Item -ItemType Directory -Force $Site | Out-Null
    foreach ($f in $exe, $setup) {
        $destino = Join-Path $Site (Split-Path $f -Leaf)
        Copy-Item $f "$destino.novo" -Force
        Move-Item "$destino.novo" $destino -Force
    }
    $json = @{ versao = $versao; sha256 = $sha; sha256_instalador = $shaSetup; data = (Get-Date -Format 'yyyy-MM-dd') } | ConvertTo-Json
    [IO.File]::WriteAllText((Join-Path $Site 'versao.json'), $json, (New-Object Text.UTF8Encoding $false))
    Write-Host "Site: $Site"
} finally { Pop-Location }
