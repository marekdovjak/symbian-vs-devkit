<#
.SYNOPSIS
    Copies GCCE4Symbian's fixed SDK headers (e32cmn.h, gcce.h) into a work folder and corrects them there.

.DESCRIPTION
    GCC 14.2 for Symbian ships replacements for the Symbian SDK's e32cmn.h and gcce\gcce.h. As shipped they do not
    compile for the Belle SDK; this copy fixes them. The SDK itself is never written. Windows PowerShell 2.0 or
    later. Each fix must find its text as often as expected, or the script stops. Taken from su27-flanker-reborn
    (MIT, the same author); cmake/Symbian.cmake runs it when the build is configured.
      e32cmn.h: the "platform not set" check stops unless every SDK it knows is defined ("||" for "&&");
                __SYMBIAN3_ONWARD__ and __SYMBIAN2_ONWARD__ are defined empty and then tested with #if;
                an empty sized operator delete (twice) clashes with gcce.h's (which frees: kept).
      gcce.h:   __sync_synchronize is defined without "inline", so two source files define it twice.
#>
param(
    [Parameter(Mandatory = $true)] [string] $Source,
    [Parameter(Mandatory = $true)] [string] $Destination
)

$ErrorActionPreference = 'Stop'
$latin1 = [Text.Encoding]::GetEncoding(28591)   # the headers are ISO-8859-1 with LF line ends

function Repair-Text([string] $text, [string] $old, [string] $new, [string] $what, [int] $expected = 1) {
    $count = ([regex]::Matches($text, [regex]::Escape($old))).Count
    if ($count -ne $expected) { throw "$what`: expected $expected times, found $count" }
    return $text.Replace($old, $new)
}

New-Item -ItemType Directory -Force (Join-Path $Destination 'gcce') | Out-Null

$e32cmn = [IO.File]::ReadAllText((Join-Path $Source 'e32cmn.h'), $latin1)
$e32cmn = Repair-Text $e32cmn '#if !defined(__S60_5th_Edition_SDK_v1_0__) || !defined(__Nokia_Symbian_Belle_SDK_v1_0__) || !defined(__SYMBIAN_S3_SOURCES__)' '#if !defined(__S60_5th_Edition_SDK_v1_0__) && !defined(__Nokia_Symbian_Belle_SDK_v1_0__) && !defined(__SYMBIAN_S3_SOURCES__)' 'the platform check'
$e32cmn = Repair-Text $e32cmn "#define __SYMBIAN3_ONWARD__`n" "#define __SYMBIAN3_ONWARD__ 1`n" '__SYMBIAN3_ONWARD__'
$e32cmn = Repair-Text $e32cmn "#define __SYMBIAN2_ONWARD__`n" "#define __SYMBIAN2_ONWARD__ 1`n" '__SYMBIAN2_ONWARD__'
$e32cmn = Repair-Text $e32cmn 'inline void operator delete(TAny* aPtr, unsigned int) noexcept {}' '' 'the empty sized delete' 2
[IO.File]::WriteAllText((Join-Path $Destination 'e32cmn.h'), $e32cmn, $latin1)

$gcce = [IO.File]::ReadAllText((Join-Path $Source 'gcce.h'), $latin1)
$gcce = Repair-Text $gcce 'extern "C" void __sync_synchronize(void)' 'extern "C" inline void __sync_synchronize(void)' '__sync_synchronize'
[IO.File]::WriteAllText((Join-Path (Join-Path $Destination 'gcce') 'gcce.h'), $gcce, $latin1)

Write-Host "fixed headers in $Destination"
