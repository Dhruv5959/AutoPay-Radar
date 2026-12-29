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
$entry=[IO.Path]::GetFullPath((Join-Path $directory $script))
function Test-RadarListener($connection) {
    if (@($connection).Count -ne 1 -or $connection.LocalAddress -ne '127.0.0.1') {return $false}
    $owner=Get-CimInstance Win32_Process -Filter "ProcessId = $($connection.OwningProcess)"
    if ($owner.CommandLine -notmatch '(?i)streamlit(?:\.exe)?"?\s+run\s+(?:"([^"]+)"|(\S+))') {return $false}
    $path=($Matches[1]+$Matches[2]).Replace('/','\')
    if ([IO.Path]::IsPathRooted($path)) {
        return [IO.Path]::GetFullPath($path) -eq $entry
    }
    # A relative script name alone is shared by older editions. Require this
    # edition's static marker served from the launch directory as well.
    if ([IO.Path]::GetFileName($path) -ne $script) {return $false}
    try {
        $marker=Invoke-RestMethod -Uri "$address/app/static/radar-edition.txt" -TimeoutSec 3 -MaximumRedirection 0
        return $marker.Trim() -eq "AutoPayRadar-phase09-$Edition"
    } catch {return $false}
}
$listener=Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
if($listener){
    if(!(Test-RadarListener $listener)){throw "Port $port has a different or unverified server. Nothing was stopped or opened."}
}else{
    $quoted='"'+$entry+'"'
    Start-Process -FilePath $python -WindowStyle Hidden -WorkingDirectory $directory -ArgumentList @('-B','-m','streamlit','run',$quoted,"--server.port=$port",'--server.address=127.0.0.1','--server.headless=true')
}
for($i=0;$i -lt 35;$i++){
    try{$health=Invoke-RestMethod -Uri "$address/_stcore/health" -TimeoutSec 2}catch{$health=''}
    if($health -eq 'ok'){
        $current=Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
        if(!(Test-RadarListener $current)){throw 'Unexpected server. Refusing to open the local URL.'}
        Write-Output "$Edition ready at $address"
        if(!$Headless){Start-Process $address}
        exit 0
    }
    Start-Sleep -Milliseconds 700
}
throw 'The local preview did not respond. Check the installation and retry.'
