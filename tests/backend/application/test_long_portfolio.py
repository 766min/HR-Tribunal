from src.backend.application.experiments import portfolio_experiment
from src.backend.adapters.outbound.fixed_model import FixedModel


async def test_retrieval_reduces_context_without_losing_fixture():
    results = await portfolio_experiment(FixedModel())
    for full, picked in zip(results[::2], results[1::2], strict=True):
        assert full["position"] == picked["position"]
        assert full["found"] and picked["found"]
        assert 0 < picked["input_characters"] < full["input_characters"]
