from src.mcp.clients.salary import SalaryMCP


async def test_salary_adapter_preserves_won_and_years():
    class Session:
        async def call(self, tool, payload):
            assert tool == "salary_band"
            assert payload == {"years": 4, "desired_krw": 70_000_000}
            return {"above_band": False}

    assert await SalaryMCP(Session()).check(4, 70_000_000) == {"above_band": False}
