"""Reproduce the local 2.2.0 build from pinned public sources. No game access."""
from pathlib import Path
import argparse
import hashlib
from io import BytesIO
import subprocess
from urllib.request import urlopen
from zipfile import ZipFile

CNO = '2008c4666057e86bc825d8f29166776f0039bf2e'
LIB = '2b983f5281bfadd26ee20787390d2513e8ffe38a'
VR = 'ebdea152f8aac77e9a6db29682b81d762159df7e'
HEADER = 'f945dbc1a1b1650c0ff6e45d7773294c51b6df8d'
VR_LICENSE = 'ee83337d7fcb726d14cc10f7dd2fda6799d8a135'
W = Path(__file__).resolve().parents[2]/'.local/cno'


def export(repo,commit,dest,paths):
    binary = subprocess.check_output(['git','-C',str(repo),'archive','--format=zip',commit,'--',*paths])
    with ZipFile(BytesIO(binary)) as files:
        for info in files.infolist():
            path = dest/info.filename
            if not path.resolve().is_relative_to(dest.resolve()):
                raise ValueError('Unexpected archive path')
            if not info.is_dir():
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(files.read(info))


def replace_once(source,old,new):
    if source.count(old)!=1:
        raise ValueError('Unexpected source revision')
    return source.replace(old,new)


def main(cno,lib):
    src=W/'upstream'
    if src.exists():
        raise FileExistsError(src)
    vr=urlopen(f'https://raw.githubusercontent.com/ValveSoftware/openvr/{VR}/headers/openvr.h',timeout=45).read()
    if hashlib.sha1(b'blob '+str(len(vr)).encode()+b'\0'+vr).hexdigest()!=HEADER:
        raise ValueError('Wrong OpenVR header')
    license_text=urlopen(f'https://raw.githubusercontent.com/ValveSoftware/openvr/{VR}/LICENSE',timeout=45).read()
    if hashlib.sha1(b'blob '+str(len(license_text)).encode()+b'\0'+license_text).hexdigest()!=VR_LICENSE:
        raise ValueError('Wrong OpenVR license')
    (W/'OpenVR-LICENSE.txt').write_bytes(license_text)
    export(cno,CNO,src/'plugin',['cmake','source','include','CMakeLists.txt','LICENSE','vcpkg.json'])
    export(lib,LIB,src/'common',[])
    vr_file=src/'common/extern/openvr/headers/openvr.h'
    vr_file.parent.mkdir(exist_ok=True,parents=True)
    vr_file.write_bytes(vr)
    plugin=src/'plugin'
    main=plugin/'source/main.cpp'
    # Keep the code change confined to a single statement.
    text=main.read_bytes()
    main.write_bytes(replace_once(text,b'std::this_thread::sleep_for(6s);',b''))
    cmake=plugin/'CMakeLists.txt'
    build=cmake.read_text(encoding='utf8').split('## Automatic plugin deployment')[0]
    build=replace_once(build,'find_package(CommonLibSSE CONFIG REQUIRED)','include(../common/cmake/CommonLibSSE.cmake)')
    if 'POST_BUILD' in build or 'copy ' in build:
        raise ValueError('Unexpected auto-deployment')
    cmake.write_text(build,encoding='utf8')
    (src/'CMakeLists.txt').write_text("""cmake_minimum_required(VERSION 3.21)
project(StartupTest LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 23)
set(BUILD_TESTS OFF CACHE BOOL "")
set(SKSE_SUPPORT_XBYAK ON CACHE BOOL "")
add_subdirectory(common)
add_subdirectory(plugin)
""",encoding='utf8')
    print('Prepared',CNO,LIB,VR)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('plugin_repo',type=Path)
    cli.add_argument('commonlib_repo',type=Path)
    args=cli.parse_args()
    main(args.plugin_repo,args.commonlib_repo)

