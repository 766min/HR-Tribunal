from mcp.server.fastmcp import FastMCP


def salary_server(json_response: bool):
    server = FastMCP("salary-bands", json_response=json_response, stateless_http=True)

    @server.tool()
    def salary_band(years: int, desired_krw: int) -> dict:
        """희망 연봉을 원화 기준의 가상 연봉 범위와 비교해요."""
        if not 0 <= years <= 60 or not 0 <= desired_krw <= 2_000_000_000:
            raise ValueError("Salary input out of range")
        bands = [(35_000_000, 55_000_000), (50_000_000, 85_000_000), (70_000_000, 120_000_000)]
        low, high = bands[0 if years < 3 else 1 if years < 7 else 2]
        return {"minimum": low, "maximum": high, "above_band": desired_krw > high}

    return server
