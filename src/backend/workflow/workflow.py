from src.backend.workflow.graph import build_graph


class Workflow:
    def __init__(self, model, saver):
        self.graph = build_graph(model, saver)
        self.saver = saver

    @staticmethod
    def config(thread_id):
        return {"configurable": {"thread_id": thread_id}}

    async def run(self, thread_id, role, rubric, facts, record):
        """심사를 시작한다. 중단됐거나 다시 시도하는 경우 마지막 저장 지점에서 이어간다."""
        config = self.config(thread_id)
        state = await self.graph.aget_state(config)
        if state.next:
            return await self._stream(None, config, record)
        if state.values.get("recommendation") is not None:
            return state.values
        return await self._stream({"role": role, "rubric": rubric, "facts": facts}, config, record)

    async def delete(self, thread_id):
        await self.saver.adelete_thread(thread_id)

    async def _stream(self, inputs, config, record):
        async for update in self.graph.astream(inputs, config, stream_mode="updates"):
            for node in update:
                await record(node)
        return (await self.graph.aget_state(self.config(config["configurable"]["thread_id"]))).values