param([ValidateSet('private','public')][string]$Edition = 'private',[switch]$Headless)
$ErrorActionPreference='Stop'
$port=if($Edition -eq 'private'){8504}else{8503}
$script=if($Edition -eq 'private'){'private_app.py'}else{'app.py'}
$directory=Join-Path $PSScriptRoot $Edition
$address="http://127.0.0.1:$port"
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if(!(Test-Path -LiteralPath $python)){
    $python=Join-Path $env:TEMP 'radar08env\Scripts\python.exe'
}
if(!(Test-Path -LiteralPath $python)){
    $python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    python -m venv (Join-Path $PSScriptRoot '.venv')
    if($LASTEXITCODE){throw 'Install Python 3.13 with the Python command enabled.'}
}
& $python -B -c "import streamlit,openpyxl,plotly,pandas,numpy,defusedxml"
if($LASTEXITCODE){
    & $python -m pip install -r (Join-Path $PSScriptRoot 'public\requirements.txt')
    if($LASTEXITCODE){throw 'Could not install the application packages.'}
}
$env:PYTHONDONTWRITEBYTECODE='1'
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS='false'
$listener=Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
if($listener){
    $owner=Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
    if($listener.LocalAddress -ne '127.0.0.1' -or !$owner.CommandLine.Contains((Join-Path $directory $script))){throw "Port $port is occupied. Close the other service and retry."}
}else{
    $quoted='"'+(Join-Path $directory $script)+'"'
    Start-Process -FilePath $python -WindowStyle Hidden -WorkingDirectory $directory -ArgumentList @('-B','-m','streamlit','run',$quoted,"--server.port=$port",'--server.address=127.0.0.1','--server.headless=true')
}
for($i=0;$i -lt 35;$i++){
    try{$health=Invoke-RestMethod -Uri "$address/_stcore/health" -TimeoutSec 2}catch{$health=''}
    if($health -eq 'ok'){
        Write-Output "$Edition ready at $address"
        if(!$Headless){Start-Process $address}
        exit 0
    }
    Start-Sleep -Milliseconds 700
}
throw 'The local preview did not respond. Check the installation and retry.'
