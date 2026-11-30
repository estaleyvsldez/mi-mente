<#
  STANLEY IA - BLOQUE 1 - Diagnostico de SOLO LECTURA

  Que hace:
    - Solo CONSULTA informacion del sistema (CIM/WMI, registro de eventos, versiones).
    - NO instala, NO borra, NO cambia configuraciones, NO ejecuta pruebas de carga.
    - Lo unico que escribe es el informe de texto, y solo si usas -OutFile.

  Como ejecutarlo (PowerShell normal; algunos datos piden "Ejecutar como administrador"):
    powershell -NoProfile -ExecutionPolicy Bypass -File .\diagnostico-stanley.ps1 -OutFile .\diagnostico.txt

  "-ExecutionPolicy Bypass" solo afecta a ESTA ejecucion; no cambia la politica del sistema.
  Nota: el texto esta sin tildes a proposito (compatibilidad con PowerShell 5.1).
#>
param(
  [string]$OutFile = ""
)

$ErrorActionPreference = "SilentlyContinue"
$script:lines = New-Object System.Collections.Generic.List[string]

function Out-Line([string]$text) {
  $script:lines.Add($text)
  Write-Host $text
}
function Section([string]$title) {
  Out-Line ""
  Out-Line ("=" * 70)
  Out-Line ("  " + $title)
  Out-Line ("=" * 70)
}
function Show($obj) {
  if ($null -eq $obj) { Out-Line "  DESCONOCIDO (sin datos o sin permisos)"; return }
  ($obj | Format-List | Out-String -Width 200).Trim().Split("`n") | ForEach-Object { Out-Line ("  " + $_.TrimEnd()) }
}

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

Section "0. CONTEXTO DE LA EJECUCION"
Out-Line ("  Fecha: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))
Out-Line ("  PowerShell: " + $PSVersionTable.PSVersion.ToString() + " (" + $PSVersionTable.PSEdition + ")")
Out-Line ("  Administrador: " + $isAdmin)

# ---------------------------------------------------------------- HARDWARE
Section "1. EQUIPO Y BIOS"
Show (Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer, Model, SystemType, NumberOfProcessors, @{n="RAM_total_GB";e={[math]::Round($_.TotalPhysicalMemory/1GB,2)}})
Show (Get-CimInstance Win32_BIOS | Select-Object Manufacturer, SMBIOSBIOSVersion, ReleaseDate, SerialNumber)

Section "2. PROCESADOR"
Show (Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed, CurrentClockSpeed, L2CacheSize, L3CacheSize, VirtualizationFirmwareEnabled, LoadPercentage)

Section "3. MEMORIA RAM"
$os = Get-CimInstance Win32_OperatingSystem
Out-Line ("  RAM visible por Windows (GB): " + [math]::Round($os.TotalVisibleMemorySize/1MB,2))
Out-Line ("  RAM libre ahora (GB):         " + [math]::Round($os.FreePhysicalMemory/1MB,2))
# SMBIOSMemoryType: 26=DDR4, 34=DDR5, 24=DDR3
Show (Get-CimInstance Win32_PhysicalMemory | Select-Object BankLabel, DeviceLocator, Manufacturer, PartNumber, @{n="GB";e={[math]::Round($_.Capacity/1GB,0)}}, Speed, ConfiguredClockSpeed, SMBIOSMemoryType, FormFactor)
Out-Line "  (SMBIOSMemoryType 26 = DDR4, 34 = DDR5. Dos modulos = doble canal, mejor para la GPU integrada)"
Show (Get-CimInstance Win32_PhysicalMemoryArray | Select-Object @{n="Max_GB";e={[math]::Round($_.MaxCapacity/1MB,0)}}, MemoryDevices)

Section "4. GPU"
Show (Get-CimInstance Win32_VideoController | Select-Object Name, AdapterCompatibility, DriverVersion, DriverDate, VideoProcessor, @{n="AdapterRAM_MB(no fiable en integradas)";e={[math]::Round($_.AdapterRAM/1MB,0)}}, CurrentHorizontalResolution, CurrentVerticalResolution)
$nvsmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($nvsmi) { Out-Line "  nvidia-smi encontrado:"; (& nvidia-smi --query-gpu=name,memory.total,driver_version,temperature.gpu --format=csv) | ForEach-Object { Out-Line ("    " + $_) } }
else { Out-Line "  nvidia-smi: NO encontrado (no hay GPU NVIDIA o no hay driver NVIDIA)" }

Section "5. ALMACENAMIENTO"
Show (Get-PhysicalDisk | Select-Object FriendlyName, MediaType, BusType, @{n="GB";e={[math]::Round($_.Size/1GB,0)}}, HealthStatus, OperationalStatus)
if ($isAdmin) {
  Show (Get-PhysicalDisk | Get-StorageReliabilityCounter | Select-Object DeviceId, Temperature, TemperatureMax, Wear, ReadErrorsTotal, WriteErrorsTotal, PowerOnHours)
} else { Out-Line "  Contadores de fiabilidad (desgaste/temperatura del SSD): requieren administrador" }
Show (Get-Volume | Where-Object DriveLetter | Select-Object DriveLetter, FileSystemLabel, FileSystem, HealthStatus, @{n="Total_GB";e={[math]::Round($_.Size/1GB,1)}}, @{n="Libre_GB";e={[math]::Round($_.SizeRemaining/1GB,1)}}, @{n="Libre_%";e={if($_.Size){[math]::Round(100*$_.SizeRemaining/$_.Size,1)}}})
Show (Get-BitLockerVolume -MountPoint "C:" | Select-Object MountPoint, VolumeStatus, ProtectionStatus, EncryptionMethod)

Section "6. SISTEMA OPERATIVO"
$cv = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion"
Show ([pscustomobject]@{
  Caption = $os.Caption; Version = $os.Version; Build = $os.BuildNumber; UBR = $cv.UBR
  DisplayVersion = $cv.DisplayVersion; Arquitectura = $os.OSArchitecture
  Instalado = $os.InstallDate; UltimoArranque = $os.LastBootUpTime
})

Section "7. BATERIA"
$bat = Get-CimInstance Win32_Battery
if ($bat) {
  Show ($bat | Select-Object Name, EstimatedChargeRemaining, BatteryStatus, EstimatedRunTime)
  $design = (Get-CimInstance -Namespace root\wmi -ClassName BatteryStaticData | Select-Object -First 1).DesignedCapacity
  $full   = (Get-CimInstance -Namespace root\wmi -ClassName BatteryFullChargedCapacity | Select-Object -First 1).FullChargedCapacity
  $cycles = (Get-CimInstance -Namespace root\wmi -ClassName BatteryCycleCount | Select-Object -First 1).CycleCount
  if ($design -and $full) { Out-Line ("  Capacidad diseno/actual (mWh): " + $design + " / " + $full + "  -> salud aprox. " + [math]::Round(100*$full/$design,1) + " %") }
  else { Out-Line "  Capacidad de diseno/actual: DESCONOCIDA" }
  if ($cycles) { Out-Line ("  Ciclos: " + $cycles) }
} else { Out-Line "  No se detecta bateria" }

Section "8. TERMICA Y ENERGIA (solo lectura, sin carga)"
$tz = Get-CimInstance -Namespace root\wmi -ClassName MSAcpi_ThermalZoneTemperature
if ($tz) {
  $tz | ForEach-Object { Out-Line ("  Zona " + $_.InstanceName + ": " + [math]::Round(($_.CurrentTemperature/10)-273.15,1) + " C (critica: " + [math]::Round(($_.CriticalTripPoint/10)-273.15,1) + " C)") }
  Out-Line "  Aviso: las zonas ACPI no siempre son la temperatura real del nucleo."
} else { Out-Line "  Temperatura ACPI: DESCONOCIDA (requiere admin o el firmware no la expone)" }
Show (Get-CimInstance Win32_Processor | Select-Object @{n="Carga_CPU_%";e={$_.LoadPercentage}}, CurrentClockSpeed, MaxClockSpeed)
Out-Line "  Plan de energia activo:"
(& powercfg /getactivescheme) | ForEach-Object { Out-Line ("    " + $_) }

Section "9. EVENTOS: APAGADOS INESPERADOS Y LIMITACION TERMICA (ultimos 90 dias)"
$since = (Get-Date).AddDays(-90)
$ev = @(
  @{ L="System"; P="Microsoft-Windows-Kernel-Power"; I=41;  D="Reinicio sin apagado limpio (Kernel-Power 41)" },
  @{ L="System"; P="EventLog"; I=6008; D="Apagado anterior inesperado (6008)" },
  @{ L="System"; P="Microsoft-Windows-Kernel-Processor-Power"; I=37; D="CPU limitada por firmware/termica (37)" },
  @{ L="System"; P="Microsoft-Windows-WHEA-Logger"; I=$null; D="Errores de hardware WHEA" },
  @{ L="System"; P="Microsoft-Windows-Kernel-Power"; I=86; D="Apagado por temperatura critica / fallo de energia (86)" }
)
foreach ($e in $ev) {
  $f = @{ LogName=$e.L; ProviderName=$e.P; StartTime=$since }
  if ($e.I) { $f.Id = $e.I }
  $items = @(Get-WinEvent -FilterHashtable $f -MaxEvents 200)
  Out-Line ("  " + $e.D + ": " + $items.Count + " eventos")
  $items | Select-Object -First 5 | ForEach-Object { Out-Line ("     " + $_.TimeCreated + "  id=" + $_.Id) }
}
Out-Line ("  Fallos de aplicacion/pantallazos (BugCheck 1001): " + @(Get-WinEvent -FilterHashtable @{LogName="System"; ProviderName="Microsoft-Windows-WER-SystemErrorReporting"; StartTime=$since}).Count)

# ---------------------------------------------------------------- SOFTWARE
Section "10. INVENTARIO DE SOFTWARE"
function Ver([string]$label, [string]$cmd, [string[]]$cmdArgs) {
  $c = Get-Command $cmd -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $c) { Out-Line ("  {0,-16} NO INSTALADO (no esta en PATH)" -f $label); return }
  $out = (& $c.Source @cmdArgs 2>&1 | Select-Object -First 2) -join " | "
  Out-Line ("  {0,-16} {1}   [{2}]" -f $label, $out.Trim(), $c.Source)
}
Out-Line ("  {0,-16} {1}" -f "PowerShell", $PSVersionTable.PSVersion.ToString())
Ver "pwsh (7.x)"   "pwsh"    @("-NoProfile","-Command","`$PSVersionTable.PSVersion.ToString()")
Ver "Python"       "python"  @("--version")
Ver "py launcher"  "py"      @("--list")
Ver "pip"          "pip"     @("--version")
Ver "Git"          "git"     @("--version")
Ver "Node.js"      "node"    @("--version")
Ver "npm"          "npm"     @("--version")
Ver "VS Code"      "code"    @("--version")
Ver "Docker"       "docker"  @("--version")
Ver "PostgreSQL"   "psql"    @("--version")
Ver "CUDA (nvcc)"  "nvcc"    @("--version")
Ver "winget"       "winget"  @("--version")
Ver "Rust (rustc)" "rustc"   @("--version")
Ver "cargo"        "cargo"   @("--version")
Ver "C++ (cl)"     "cl"      @()
Ver "gcc"          "gcc"     @("--version")
Ver "Java"         "java"    @("-version")
Ver "dotnet"       "dotnet"  @("--version")
Ver "Ollama"       "ollama"  @("--version")
Ver "uv"           "uv"      @("--version")
Ver "conda"        "conda"   @("--version")
Ver "gh (GitHub)"  "gh"      @("--version")
Ver "ffmpeg"       "ffmpeg"  @("-version")
Ver "Tailscale"    "tailscale" @("version")

Out-Line ""
Out-Line "  Servicios de PostgreSQL instalados:"
$pg = Get-Service | Where-Object { $_.Name -like "postgresql*" }
if ($pg) { $pg | ForEach-Object { Out-Line ("    " + $_.Name + " -> " + $_.Status) } } else { Out-Line "    ninguno" }

Out-Line ""
Out-Line "  WSL:"
$wsl = Get-Command wsl -ErrorAction SilentlyContinue
if ($wsl) {
  (& wsl --status 2>&1)  | ForEach-Object { Out-Line ("    " + ($_ -replace "`0","")) }
  (& wsl -l -v 2>&1)     | ForEach-Object { Out-Line ("    " + ($_ -replace "`0","")) }
} else { Out-Line "    wsl.exe no encontrado" }

Out-Line ""
Out-Line "  Programas instalados relevantes (registro, solo lectura):"
$keys = "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*","HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*","HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*"
Get-ItemProperty $keys | Where-Object { $_.DisplayName -match "Python|Git|Node|Visual Studio|Docker|PostgreSQL|CUDA|NVIDIA|Intel.*Graphics|Dell|WSL|Ubuntu|Rust|Ollama|OBS|DaVinci|Premiere|CapCut|Antivirus|Defender|Tailscale|MetaTrader|TradingView" } |
  Sort-Object DisplayName -Unique | ForEach-Object { Out-Line ("    " + $_.DisplayName + "  " + $_.DisplayVersion) }

Section "11. SEGURIDAD BASICA"
Show (Get-MpComputerStatus | Select-Object AMServiceEnabled, AntivirusEnabled, RealTimeProtectionEnabled, AntivirusSignatureLastUpdated)
Show (Get-NetFirewallProfile | Select-Object Name, Enabled)
Out-Line ("  Arranque seguro (Secure Boot): " + (Confirm-SecureBootUEFI 2>$null))
Show (Get-CimInstance -Namespace root\cimv2\Security\MicrosoftTpm -ClassName Win32_Tpm | Select-Object IsEnabled_InitialValue, IsActivated_InitialValue, SpecVersion)

Section "FIN"
Out-Line "  Diagnostico completado. No se ha modificado nada del sistema."

if ($OutFile) {
  $script:lines | Out-File -FilePath $OutFile -Encoding utf8
  Write-Host ""
  Write-Host ("Informe guardado en: " + (Resolve-Path $OutFile))
}
