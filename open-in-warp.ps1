# Opens this repository in Warp Terminal on Windows.
$repoPath = Split-Path -Parent $MyInvocation.MyCommand.Path
$encodedPath = [System.Uri]::EscapeDataString($repoPath)
Start-Process "warp://action/new_window?path=$encodedPath"
