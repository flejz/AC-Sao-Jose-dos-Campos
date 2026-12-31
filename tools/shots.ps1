# Takes a picture of the game's own window every -Every seconds until it closes, also while another window covers it. Never takes focus and never photographs anything else.
# tools/shots.ps1 -Out FOLDER [-Process acs] [-Every 20] [-Max 180]
param([Parameter(Mandatory)]$Out,$Process='acs',$Every=20,$Max=180)
Add-Type -AssemblyName System.Drawing
Add-Type 'using System;using System.Runtime.InteropServices;public class W{[DllImport("user32.dll")]public static extern bool SetProcessDPIAware();[DllImport("user32.dll")]public static extern bool IsIconic(IntPtr h);[DllImport("user32.dll")]public static extern bool PrintWindow(IntPtr h,IntPtr dc,uint f);[DllImport("user32.dll")]public static extern bool GetWindowRect(IntPtr h,out R r);public struct R{public int L,T,Rt,B;}}'
[void][W]::SetProcessDPIAware(); [void](New-Item -ItemType Directory -Force $Out); $n=0; $black=0; $small=0
while(($p=Get-Process $Process -EA SilentlyContinue | Where-Object MainWindowHandle -ne 0 | Select-Object -First 1) -and $n -lt $Max){
  $h=$p.MainWindowHandle
  if([W]::IsIconic($h)){ $small++ } else {
    $r=New-Object W+R; [void][W]::GetWindowRect($h,[ref]$r); $w=$r.Rt-$r.L; $t=$r.B-$r.T
    if($w -gt 0 -and $t -gt 0){
      $b=New-Object Drawing.Bitmap $w,$t; $g=[Drawing.Graphics]::FromImage($b); $dc=$g.GetHdc(); $ok=[W]::PrintWindow($h,$dc,2); $g.ReleaseHdc($dc)   # 2: also what the graphics card draws
      $sum=0; foreach($i in 1..9){ foreach($j in 1..9){ $c=$b.GetPixel([int]($w*$i/10),[int]($t*$j/10)); $sum+=$c.R+$c.G+$c.B } }
      if($ok -and $sum -gt 0){ $s=New-Object Drawing.Bitmap $b,1920,([int](1920*$t/$w)); $s.Save("$Out\$('{0:d3}' -f $n)_$(Get-Date -f HHmmss).jpg",[Drawing.Imaging.ImageFormat]::Jpeg); $s.Dispose(); $n++ } else { $black++ }
      $g.Dispose(); $b.Dispose() } }
  if($n -lt $Max){ Start-Sleep $Every } }
"$n pictures in $Out; $black black ones thrown away, $small times minimised"
