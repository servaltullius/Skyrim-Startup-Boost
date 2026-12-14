"""Create a standalone test TU from the exact D3D job implementation, minus the SKSE entry points."""
from pathlib import Path
import sys


def generate(root, out):
    s=(root/'startup/shaders/StartupShaders.cpp').read_text(encoding='utf-8')
    prefix=s[s.index('    using namespace StartupShaders;'):s.index('    constexpr auto runtime=')]
    core=s[s.index('    constexpr char supported'):s.index('    HRESULT WINAPI utility(')]
    template=(root/'tests/ShaderInputs.cpp').read_text(encoding='utf-8')
    assert template.count('// READ_CLIENT')==1 and core.count('struct Job {')==1
    out.open('x',encoding='utf-8',newline='\n').write(template.replace('// READ_CLIENT',prefix+core))


if __name__=='__main__':
    generate(Path(__file__).resolve().parents[1],Path(sys.argv[1]))
