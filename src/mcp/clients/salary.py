class SalaryMCP:
    def __init__(self, client):
        self.client = client

    async def check(self, years, desired_krw):
        return await self.client.call("salary_band", {"years": years, "desired_krw": desired_krw})
