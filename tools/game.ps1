# Starts Assetto Corsa on one of our tracks. -Views waits for the view test and closes the game; otherwise the game stays open for the player.
# race.ini and video.ini are put back as they were. -Filter is the picture filter for this start only; without that file the player's own one stays. In a view test the steering wheel is switched off first (keyboard input, no force feedback) in controls.ini,
# because a wheel that moves by itself can hurt someone. -Dry shows that change without starting anything.
param([Parameter(Mandatory)]$Track,[Parameter(Mandatory)]$Mode,[Parameter(Mandatory)]$Game,$Car='hd_vwjettacup',$Skin='01',$Filter='pure_sjc',$Clouds='sol_03_scattered_clouds',$CloudType=17,[switch]$Views,[switch]$Dry,$Seconds=240)
$ErrorActionPreference='Stop'
if (Get-Process acs,iRacingSim* -ErrorAction SilentlyContinue) { 'FAILED: a sim is already open'; exit 1 }
if (-not (Get-Process steam -ErrorAction SilentlyContinue)) { 'FAILED: Steam is not running'; exit 1 }
$doc=[Environment]::GetFolderPath('MyDocuments')+'\Assetto Corsa'; $ini="$doc\cfg\race.ini"; $before=[IO.File]::ReadAllBytes($ini)
# the map is made for the Custom Shaders Patch with Pure: say so instead of starting with the plain look
if (-not (Test-Path "$Game\dwrite.dll")) { 'FAILED: the Custom Shaders Patch is not installed'; exit 1 }
if ($Filter -like 'pure*' -and -not ((Test-Path "$Game\system\cfg\ppfilters\pure.ini") -and (Select-String -Path "$doc\cfg\extension\weather_fx.ini" -Pattern '^IMPLEMENTATION=Pure' -Quiet))) { 'FAILED: Pure is not switched on (its filter file, or the weather style of the patch)'; exit 1 }
# pure_sjc is the player's Pure with a lower exposure (see pure_sjc.lua): made fresh from their own filter at each start. Without the linear version of Pure, plain pure is used.
$pp="$Game\system\cfg\ppfilters"
if ($Filter -eq 'pure_sjc') { if ((Test-Path "$pp\purelcs_scripts\pure.lua") -and (Select-String -Path "$doc\cfg\extension\weather_fx.ini" -Pattern '^IMPLEMENTATION=Pure LCS' -Quiet)) { if (-not $Dry) { Copy-Item "$pp\pure.ini" "$pp\pure_sjc.ini" -Force; Copy-Item "$PSScriptRoot\pure_sjc.lua" "$pp\purelcs_scripts\pure_sjc.lua" -Force } } else { $Filter='pure' } }
function Set-IniValue($text,$sec,$key,$val){ $m=[regex]::Match($text,"(?ms)^\[$sec\][^\r\n]*\r?\n.*?(?=^\[|\z)"); if(-not $m.Success){ return $text+"`r`n[$sec]`r`n$key=$val`r`n" }
  $b=$m.Value; if($b -match "(?m)^$key="){ $b=[regex]::Replace($b,"(?m)^$key=[^\r\n]*","$key=$val") } else { $b=[regex]::Replace($b,"^\[$sec\][^\r\n]*","[$sec]`r`n$key=$val") }
  $text.Substring(0,$m.Index)+$b+$text.Substring($m.Index+$m.Length) }
$r=[regex]::Replace([IO.File]::ReadAllText($ini),'(?ms)^\[(REMOTE|SESSION_\d+)\].*?(?=^\[|\z)','')
$r+="`r`n[REMOTE]`r`nACTIVE=0`r`n[SESSION_0]`r`nNAME=Practice`r`nTYPE=1`r`nDURATION_MINUTES=600`r`nSPAWN_SET=PIT`r`n"   # never join the last online server
foreach($kv in @(@('RACE','TRACK',$Track),@('RACE','CONFIG_TRACK',''),@('RACE','CARS','1'),@('RACE','MODEL',$Car),@('RACE','__CM_CUSTOM_MODE',$Mode),@('CAR_0','SKIN',$Skin),@('REPLAY','ACTIVE','0'),@('BENCHMARK','ACTIVE','0'),@('WEATHER','NAME',$Clouds),@('LIGHTING','__CM_WEATHER_TYPE',$CloudType))){ $r=Set-IniValue $r $kv[0] $kv[1] $kv[2] }
$vid="$doc\cfg\video.ini"; $look=[IO.File]::ReadAllBytes($vid); $v=[IO.File]::ReadAllText($vid)
if ($Filter -eq 'pure_sjc' -or (Test-Path "$pp\$Filter.ini")) { $v=Set-IniValue (Set-IniValue $v 'POST_PROCESS' 'ENABLED' '1') 'POST_PROCESS' 'FILTER' $Filter }
$ctl="$doc\cfg\controls.ini"; $kept="$ctl.sjc-before-test"
if (Test-Path $kept) { Copy-Item $kept $ctl -Force; Remove-Item $kept; 'wheel settings of an interrupted test put back' }
$c=[IO.File]::ReadAllText($ctl); foreach($kv in @(@('HEADER','INPUT_METHOD','KEYBOARD'),@('STEER','FF_GAIN','0'),@('FF_TWEAKS','MIN_FF','0'))){ $c=Set-IniValue $c $kv[0] $kv[1] $kv[2] }
foreach($s in 'FF_ENHANCEMENT'){ foreach($k in 'CURBS','ROAD','SLIPS','ABS'){ $c=Set-IniValue $c $s $k '0' } }
$safe=$c -match '(?m)^INPUT_METHOD=KEYBOARD\s*$' -and $c -notmatch '(?m)^(FF_GAIN|MIN_FF|CURBS|ROAD|SLIPS|ABS)=(?!0\s*$)'
if ($Dry) { "wheel off in a test: $safe"; "race.ini:"; Compare-Object ([IO.File]::ReadAllLines($ini)) ($r -split "\r?\n") | ForEach-Object { "$($_.SideIndicator) $($_.InputObject)" }; "video.ini:"; Compare-Object ([IO.File]::ReadAllLines($vid)) ($v -split "\r?\n") | ForEach-Object { "$($_.SideIndicator) $($_.InputObject)" }; "controls.ini:"; Compare-Object ([IO.File]::ReadAllLines($ctl)) ($c -split "\r?\n") | ForEach-Object { "$($_.SideIndicator) $($_.InputObject)" }; exit 0 }
if ($Views -and -not $safe) { 'FAILED: could not switch the wheel off, not starting'; exit 1 }
$log="$doc\logs\custom_shaders_patch.log"; $p=$null
try {
  if ($Views) { Copy-Item $ctl $kept; [IO.File]::WriteAllText($ctl,$c) }
  [IO.File]::WriteAllText($ini,$r); [IO.File]::WriteAllText($vid,$v); $p=Start-Process "$Game\acs.exe" -WorkingDirectory $Game -PassThru; Start-Sleep 25
  if ($Views) { for($i=25; $i -lt $Seconds; $i+=3){ Start-Sleep 3; $p.Refresh(); if($p.HasExited -or (Select-String -Path $log -Pattern 'SJCDONE' -Quiet)){break} } } else { Start-Sleep 15 }
  $p.Refresh(); if ($p.HasExited) { "FAILED: the game closed, code $($p.ExitCode)"; exit 1 }
  "running, peak memory $([int]($p.PeakWorkingSet64/1MB)) MB"
} finally {
  if ($Views -and $p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force; Start-Sleep 2 }
  [IO.File]::WriteAllBytes($ini,$before)
  if ($p -and -not $p.HasExited) {  # the game follows changes of video.ini while it runs, so the player's filter returns once it is closed
    $mine=[regex]::Match([Text.Encoding]::UTF8.GetString($look),'(?m)^FILTER=([^\r\n]*)').Groups[1].Value
    $back="Wait-Process -Id $($p.Id) -ErrorAction SilentlyContinue; Start-Sleep 3; `$t=[IO.File]::ReadAllText('$vid'); [IO.File]::WriteAllText('$vid',(`$t -replace '(?m)^FILTER=[^\r\n]*','FILTER=$mine'))"
    Start-Process pwsh -WindowStyle Hidden -ArgumentList '-NoProfile','-EncodedCommand',([Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($back)))
  } else { [IO.File]::WriteAllBytes($vid,$look) }
  if (Test-Path $kept) { Copy-Item $kept $ctl -Force; Remove-Item $kept }
}
if ($Views) { Select-String -Path $log -Pattern 'SJCFPS|SJCSHOT|SJCDONE|⛔|Lua.*error' | ForEach-Object { $_.Line.Substring([Math]::Min(28,$_.Line.Length)) } }
