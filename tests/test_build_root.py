"""Resolve build outputs on Windows without relying on a particular drive or user."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil
import subprocess
import unittest


ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name=='nt' and shutil.which('pwsh'),'PowerShell on Windows')
class BuildRoot(unittest.TestCase):
    def invoke(self,folder,command):
        env=os.environ.copy()
        env['SKYRIM_BUILD_ROOT']=str(folder)
        env['STARTUP_SOURCE']=str(ROOT)
        line=("$ErrorActionPreference='Stop';. (Join-Path $env:STARTUP_SOURCE 'startup/BuildRoot.ps1');"
              "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"+command)
        return subprocess.run(('pwsh','-NoProfile','-NonInteractive','-Command',line),
                              cwd=folder,env=env,text=True,encoding='utf8',capture_output=True)

    def test_scoped_components_and_override(self):
        with TemporaryDirectory(prefix='Skyrim test ') as temp:
            base=Path(temp).resolve()
            (base/'다른 경로').mkdir()
            (base/'다른 프로젝트').mkdir()
            sentinel=base/'다른 프로젝트/keep.txt'
            sentinel.write_bytes(b'untouched')
            r=self.invoke(base,"@((Get-SkyrimStartupBuildDirectory -Component native),"
                          "(Get-SkyrimStartupBuildDirectory -Component recordview144),"
                          "(Get-SkyrimStartupBuildDirectory -Component native -BuildRoot './다른 경로'),"
                          "(Get-SkyrimStartupBuildDirectory -Component native -LocalBuild)) | ConvertTo-Json -Compress")
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(list(map(Path,json.loads(r.stdout))),
                             [base/'SkyrimStartup/native',base/'SkyrimStartup/recordview144',
                              base/'다른 경로/SkyrimStartup/native',ROOT/'build'])
            self.assertEqual(sentinel.read_bytes(),b'untouched')

    def test_sdk_fallback_is_scoped_and_unambiguous(self):
        with TemporaryDirectory(prefix='SDK root ') as temp:
            folder=Path(temp).resolve()
            cfg=folder/'.xmake/windows/x64/cache/toolchain'
            cfg.parent.mkdir(parents=True)
            version='10.0.12345.0'
            sdk=folder/'다른 SDK'
            for header in ('ucrt','shared','um'):
                (sdk/'Include'/version/header).mkdir(parents=True)
            for lib in ('ucrt','um'):
                (sdk/'Lib'/version/lib/'x64').mkdir(parents=True)
            cached=('WindowsSdkDir = [['+str(sdk)+'\\]],\nWindowsSDKVersion = "'+version+'",\n')
            cfg.write_text(cached,encoding='utf8')
            cmd=("$env:INCLUDE='';$env:LIB='';$r=Get-SkyrimStartupSdkFlags -BuildDirectory $env:SKYRIM_BUILD_ROOT;"
                 "if($env:INCLUDE -or $env:LIB){throw 'changed shell'}; $r | ConvertTo-Json -Compress")
            run=self.invoke(folder,cmd)
            self.assertEqual(run.returncode,0,run.stderr)
            flags=json.loads(run.stdout)
            self.assertEqual(len(flags['Include']),3)
            self.assertEqual(len(flags['Library']),2)
            self.assertTrue(all(str(sdk) in x for row in flags.values() for x in row))
            cfg.write_text(cached+'WindowsSDKVersion = "10.0.98765.0",\n',encoding='utf8')
            self.assertNotEqual(self.invoke(folder,cmd).returncode,0)
            cfg.write_text('not an SDK',encoding='utf8')
            self.assertNotEqual(self.invoke(folder,cmd).returncode,0)

    def test_complete_shell_needs_no_cache(self):
        with TemporaryDirectory() as temp:
            folder=Path(temp).resolve()
            for name in ('crtdbg.h','Windows.h','winapifamily.h','ucrt.lib','kernel32.lib'):
                (folder/name).touch()
            run=self.invoke(folder,"$env:INCLUDE=$env:SKYRIM_BUILD_ROOT;$env:LIB=$env:SKYRIM_BUILD_ROOT;"
                            "Get-SkyrimStartupSdkFlags -BuildDirectory $env:SKYRIM_BUILD_ROOT|ConvertTo-Json -Compress")
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertEqual(json.loads(run.stdout),{'Include':[],'Library':[]})

    def test_non_directory_and_invalid_overrides(self):
        with TemporaryDirectory() as temp:
            base=Path(temp).resolve()
            sentinel=base/'SkyrimStartup'
            sentinel.write_bytes(b'preserve')
            r=self.invoke(base,"$failures=0;foreach($options in @(@{},@{BuildRoot=$PWD;LocalBuild=$true},"
                          "@{BuildRoot='./missing'},@{Component='..'})){"
                          "try{if(!$options.Contains('Component')){$options.Component='native'};"
                          "Get-SkyrimStartupBuildDirectory @options}catch{$failures++}}; $failures")
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(r.stdout.strip(),'4')
            self.assertEqual(sentinel.read_bytes(),b'preserve')
            self.assertFalse((base/'missing').exists())


if __name__=='__main__':unittest.main()
