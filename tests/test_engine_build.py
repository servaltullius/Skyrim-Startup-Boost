"""Exercise the build checks without linking a second DLL or touching game files."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(os.name == 'nt' and shutil.which('pwsh'), 'PowerShell on Windows')
class EngineBuild(unittest.TestCase):
    def invoke(self, code):
        script = r"""
$ErrorActionPreference = 'Stop'
$ast = [Management.Automation.Language.Parser]::ParseFile(
    (Resolve-Path 'startup/trace/build-msvc.ps1'), [ref]$null, [ref]$null)
$ast.FindAll({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and
    $node.Name -in 'Assert-LocationNodeUnwind','Restore-SuiteFixtures'}, $true) |
    ForEach-Object { . ([scriptblock]::Create($_.Extent.Text)) }
""" + code + "\nexit 0"
        result = subprocess.run(['pwsh','-NoProfile','-NonInteractive','-Command',script],
                                cwd=Path(__file__).resolve().parents[1], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_location_node_frame_not_neighbor(self):
        self.invoke(r"""
$LASTEXITCODE = 0
function dumpbin.exe {
    if ($args -contains '/rawdata') { return "  00000000: 01 04 01 00 04 $op 00 00" }
    if ($args -contains 'node.obj') { return 'Function Table #3 (1)' }
    foreach ($symbol in 'LocationNode','Other') {
        $size = if ($symbol -eq 'LocationNode') { $alloc } else { '38' }
        "  000001EC 00001820 00001845 000D22C8  $symbol"
        '    Unwind version: 1'
        '    Unwind flags: None'
        '    Size of prologue: 0x04'
        '    Count of codes: 1'
        '    Unwind codes:'
        "      04: ALLOC_SMALL, size=0x$size"
    }
}
$op = '62'
$alloc = '38'
Assert-LocationNodeUnwind 'node.obj'
Assert-LocationNodeUnwind 'suite.dll'
$op = '42'
$alloc = '28'
foreach ($file in 'node.obj','suite.dll') {
    try { Assert-LocationNodeUnwind $file } catch {
        if ($_.Exception.Message -like 'Invalid LocationNode *') { continue }
        throw
    }
    throw "Bad frame accepted in $file"
}
""")

    def test_cleanup_continues_after_error(self):
        self.invoke(r"""
Add-Type -AssemblyName Microsoft.VisualBasic
$missing = [IO.Path]::Combine([IO.Path]::GetTempPath(),[guid]::NewGuid().ToString())
try {
    try { throw 'original test failure' }
    finally { $count = Restore-SuiteFixtures @("$missing\a","$missing\b") }
} catch {
    if ($_.Exception.Message -ne 'original test failure' -or $count -ne 2) { throw }
}
""")
