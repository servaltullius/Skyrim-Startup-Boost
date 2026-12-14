# Run inside a Visual Studio x64 developer shell. Does not access a game.
$ErrorActionPreference = 'Stop'
python -X utf8 "$PSScriptRoot\prepare.py"
if ($LASTEXITCODE) { throw 'Source preparation failed' }
Push-Location "$PSScriptRoot\..\..\.local\loadOut"
try {
    foreach ($name in 'search_test','largeref_test','filelist_test') {
        cl.exe /nologo /std:c++latest /utf-8 /EHsc /O2 /DNOMINMAX "tests\$name.cpp" "/Fe$name.exe"
        if ($LASTEXITCODE) { throw "Cannot compile $name" }
        & ".\$name.exe"
        if ($LASTEXITCODE) { throw "$name failed" }
    }
} finally {
    Pop-Location
}
