param([string]$Cli = "kicad-cli")
$ErrorActionPreference='Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    New-Item -ItemType Directory -Force renders | Out-Null
    $pcb='ip2369_45w_charger.kicad_pcb'
    foreach ($view in @('top','bottom','iso')) {
        $config = @('--side',$view,'--zoom','1.27','--width','2470','--height','1620')
        if ($view -eq 'iso') {$config=@('--side','top','--rotate','-46,0,-29','--zoom','1.02','--width','2550','--height','1912')}
        & $Cli pcb render @config --quality high --background opaque --light-top 0.65 --light-side 0.43 --light-camera 0.18 -o "renders/3D_$view.png" $pcb
        if ($LASTEXITCODE -ne 0) {throw "Failed $view"}
    }
} finally { Pop-Location }