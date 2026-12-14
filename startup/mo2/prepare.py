"""Prepare the private alpha.9 checkout, never the installed MO2 instance."""
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / '.local' / 'usvfs'
PIN = '5f803d57295c6e485ca094e225b4bc03ab18d48a'
VERSION = '-pr99-alpha.9-tkl.1'


def git(*args):
    return subprocess.check_output(['git', '-C', SOURCE, *args]).decode('utf8')


def put(target, value, clean=None):
    if target.exists():
        current = target.read_text(encoding='utf8')
        if current == value:
            return
        if current != clean:
            raise ValueError(f'Refusing to overwrite edited file {target}')
    target.write_text(value, encoding='utf8', newline='\n')


def patch(relative, transform):
    clean = git('show', 'HEAD:' + relative)
    put(SOURCE / relative, transform(clean), clean)


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected source at {old}')
    return text.replace(old, new)


def optimize_tree(text):
    put(SOURCE / 'src/shared/stock_tree_container.h', text)
    begin = text.index('    if (!path.peekNext()) {')
    end = text.index('  /**', begin)
    # The owned string never changes. Only the two integer offsets move.
    part = text[begin:end].replace('path.current()', 'component')
    part = replace_once(part, '    if (!path.peekNext()) {',
                        '    // Keep the current view while advancing the cursor once.\n'
                        '    const auto component = path.current();\n'
                        '    if (!path.next()) {')
    part = replace_once(part, '      path.next();\n\n', '')
    text = text[:begin] + part + text[end:]
    return replace_once(text, '      newSHM = createSHM(SHMName, size);',
        '      newSHM = createSHM(SHMName, size);\n'
        '      // If the large first reservation fails, keep the stock growth path.\n'
        '      if (!newSHM && size == 256u * 1024u * 1024u) {\n'
        '        newSHM = createSHM(SHMName, 4u * 1024u * 1024u);\n'
        '      }')


def size_tree(text):
    start = text.index('             4 * 1024 * 1024)')
    end = text.index('      m_InverseTree(', start)
    # Leave the inverse table, ABI, layout, rules and lock policy unchanged.
    return text[:start] + '             256u * 1024u * 1024u),  // large-list build\n' + text[end:]


def version(text):
    for token, prefix in [('USVFS_BUILD_STRING', ''), ('USVFS_BUILD_WSTRING', 'L')]:
        text = replace_once(text, f'#define {token} {prefix}""',
                            f'#define {token} {prefix}"{VERSION}"')
    return text


def bench_targets(text):
    return text + '''
# Private build-only benchmark, kept outside the installed component.
if(USVFS_TREE_TRIAL)
    foreach(variant IN ITEMS stock candidate)
        add_executable(tree_${variant} "${USVFS_TREE_TRIAL}/Replay.cpp")
        target_link_libraries(tree_${variant} PRIVATE shared shlwapi)
        target_include_directories(tree_${variant} PRIVATE src/usvfs_dll)
        target_compile_definitions(tree_${variant} PRIVATE TREE_${variant})
    endforeach()
endif()
'''


if __name__ == '__main__':
    if git('rev-parse', 'HEAD').strip() != PIN:
        raise ValueError('Incorrect upstream revision')
    patch('src/shared/tree_container.h', optimize_tree)
    patch('src/usvfs_dll/hookcontext.cpp', size_tree)
    patch('include/usvfs/usvfs_version.h', version)
    patch('CMakeLists.txt', bench_targets)
