class DemoPublisher:
    def __init__(self):
        self.pages = {}

    async def create(self, key, dossier):
        self.pages[key] = f"https://example.invalid/reviews/{key}"
        return self.pages[key]

    async def find(self, key):
        return self.pages.get(key)
