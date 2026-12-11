STORE = {"/local/domain/5/memory/meminfo": "834000", "/local/domain/5/memory/target": "1519616",
         "/local/domain/5/memory/hotplug-max": "1536000"}


class xs:
    def read(self, _t, path):
        v = STORE.get(path)
        return v.encode() if v is not None else None

    def write(self, _t, path, value):
        STORE[path] = value
