import sys

path = sys.argv[1]
s = open(path).read()
old = """                unittest.mock.patch.object(ext, 'update_appmenus'), \\
                unittest.mock.patch('asyncio.ensure_future'):
            # preloaded disposable is marked as internal"""
new = """                unittest.mock.patch.object(ext, 'update_appmenus',
                    unittest.mock.Mock()), \\
                unittest.mock.patch('asyncio.ensure_future'):
            # preloaded disposable is marked as internal"""
assert s.count(old) == 1, s.count(old)
open(path, 'w').write(s.replace(old, new))
