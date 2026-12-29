$ErrorActionPreference='Stop'
. "$PSScriptRoot/preflight.ps1"
function Phone {return @{Out='Starting'}}
function Mark {}
function Start-Sleep {}
function Read-Tone {return $script:fixture}
foreach($case in @('10 25 1 7 0 0','8 25 2 7 0 1','9 25 1 7 0 0','1 25 1 7 0 1','0 25 1 7 0 0','1 25 3 7 0 0','1 25 1 7 7 0','1 25 1 7 1 0')){
    $m,$mm,$r,$rm,$done,$expected=$case.Split(' ')
    $script:fixture=" begin=3 volume=$m max=$mm ring=$r ringMax=$rm done=$done"
    $got=0
    try {Confirm-ToneLevels;$got=1} catch {Write-Host $_}
    if ($got -ne [int]$expected -or $script:token){throw $case}
}
Write-Host '8 preflight cases passed'
