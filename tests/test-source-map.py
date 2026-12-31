#!/usr/bin/env python3
"""Verify Carry's source navigation trees without executing indexed code."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('carry_source_map', root/'tools/source-map.py')
mapper = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mapper
spec.loader.exec_module(mapper)
# Actual source tree must be current; --check is a read-only operation.
subprocess.run([sys.executable, str(root/'tools/source-map.py'), '--check'],
               cwd=root, check=True)

index = (root/'SOURCE-MAP.md').read_text(encoding='utf-8')
for path in mapper.source_files(root):
    relative = path.relative_to(root).as_posix()
    assert f'### [{relative}](<{relative}>)' in index, relative
    actual = path.read_text(encoding='utf-8')
    expected, entries = mapper.map_source(path, root)
    assert actual == expected, relative
    if relative in mapper.INDEX_ONLY:
        assert mapper.BEGIN not in actual, relative
    else:
        assert mapper.BEGIN in actual, relative
    lines = actual.splitlines()
    for entry in entries:
        assert entry.summary and (entry.contract or relative in mapper.INDEX_ONLY), (relative, entry)
        assert f'[`{entry.name}`](<{relative}#L{entry.line}>)' in index, (relative, entry)
        assert 1 <= entry.line <= len(lines), (relative, entry)
        if not entry.name.startswith('('):
            # Constructors, method qualifiers and nested Python function scopes.
            name = entry.name.split('::')[-1].split('.')[-1]
            assert name in lines[entry.line-1], (relative, entry, lines[entry.line-1])
        if entry.contract:
            assert f'[contract L{entry.contract}](<{relative}#L{entry.contract}>)' in index, (relative, entry)
            assert 1 <= entry.contract <= len(lines), (relative, entry)
            assert lines[entry.contract-1].lstrip().startswith(
                ('///', '#', '"""', "'''")), (relative, entry, lines[entry.contract-1])

# Dropping a declared tool comparison must be detectable before publishing the index.
agent = (root/'src/agent.hpp').read_text()
assert '## Agent tools' in index and '[`fetch_url`](<src/agent.hpp#L' in index
try:
    mapper.tool_references(agent.replace('name=="fetch_url"', 'name=="missing_tool"'))
except ValueError as exc:
    assert 'missing_tool' in str(exc) and 'fetch_url' in str(exc)
else:
    raise AssertionError('Mismatched tool schema accepted')

# A scratch copy proves input code and exact install assets survive regeneration,
# repeated generation converges, and a stale map is detected without writing.
with tempfile.TemporaryDirectory() as working:
    copy = Path(working)
    original = {}
    for path in mapper.source_files(root):
        relative = path.relative_to(root)
        dest = copy/relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        prefix = '//' if path.suffix in {'.cpp','.hpp'} else '#'
        original[relative] = mapper.plain_source(path.read_text(encoding='utf-8'), prefix)
        dest.write_text(original[relative], encoding='utf-8')
    assert mapper.generate(copy) == 0
    assert mapper.generate(copy, check=True) == 0
    for relative,text in original.items():
        dest = copy/relative
        prefix = '//' if relative.suffix in {'.cpp','.hpp'} else '#'
        actual = dest.read_text(encoding='utf-8')
        assert mapper.plain_source(actual,prefix) == text, relative
        if relative.as_posix() in mapper.INDEX_ONLY:
            assert actual == text, relative
    path = copy/'Carry-benchmark.py'
    path.write_text(path.read_text()+'\n# Additional source line.\ndef source_map_fixture():\n    """Fixture contract."""\n    pass\n')
    before = path.read_bytes()
    assert mapper.generate(copy,check=True) == 1
    assert path.read_bytes() == before
    assert mapper.generate(copy) == 0
    assert mapper.generate(copy,check=True) == 0
    assert 'source_map_fixture' in (copy/'SOURCE-MAP.md').read_text()
print('PASS: source-map locations, comment-only generation, installed launcher bytes and stale detection.')
