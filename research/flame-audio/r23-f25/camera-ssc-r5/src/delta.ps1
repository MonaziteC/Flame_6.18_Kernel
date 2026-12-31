if (!(Test-Path -LiteralPath $OldVendor -PathType Leaf)) {
 $OldVendor=(Read-Host 'Drag the ORIGINAL R4 vendor .img here and press Enter').Trim().Trim('"').Trim("'")
}
Verify-Exact $OldVendor $srcHash
if (!$Rollback) {
 $dest=Join-Path $Here 'vendor_Flame_R23-F25-Camera-SSC-R5.img'
 if (!(Test-Path -LiteralPath $dest)) {
  $temp=Join-Path $Here ([guid]::NewGuid().ToString('N')+'.tmp')
  try {
   [IO.File]::Copy($OldVendor,$temp,$false)
   $stream=[IO.File]::Open($temp,'Open','ReadWrite','None')
   try {
    $blocks=[IO.File]::ReadAllBytes((Join-Path $Here 'delta.bin'))
    if(($blocks.Length % 4100) -ne 0){throw 'Bad block layout'}
    for($i=0;$i -lt $blocks.Length;$i+=4100){
     $offset=[BitConverter]::ToUInt32($blocks,$i)
     if(($offset % 4096) -ne 0 -or ([long]$offset+4096) -gt $size){throw 'Block out of range'}
     $stream.Position=$offset
     $stream.Write($blocks,($i+4),4096)
    }
    $stream.Flush()
   }finally{$stream.Dispose()}
   Verify-Exact $temp $dstHash
   [IO.File]::Move($temp,$dest)
  }finally{if(Test-Path -LiteralPath $temp){Remove-Item -LiteralPath $temp -Force}}
 }
 Verify-Exact $dest $dstHash
 Write-Host 'R5 verified.'
 if($BuildOnly){return}
}
