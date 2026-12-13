from dataclasses import dataclass, field


@dataclass(frozen=True)
class NodeEvent:
    node: str
    duration_seconds: float
    llm_calls: int
    input_tokens: int | None
    output_tokens: int | None


@dataclass(frozen=True)
class ToolEvent:
    agent: str
    name: str
    arguments: dict[str, object]
    result: str
    ok: bool


@dataclass
class EventLog:
    events: list[NodeEvent] = field(default_factory=list)
    tools: list[ToolEvent] = field(default_factory=list)

    def record_tool(
        self,
        *,
        agent: str,
        name: str,
        arguments: dict[str, object],
        result: str,
        ok: bool,
    ) -> None:
        self.tools.append(
            ToolEvent(
                agent=agent,
                name=name,
                arguments=arguments,
                result=result,
                ok=ok,
            )
        )

    def record(
        self,
        *,
        node: str,
        duration_seconds: float,
        llm_calls: int,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> None:
        self.events.append(
            NodeEvent(
                node=node,
                duration_seconds=duration_seconds,
                llm_calls=llm_calls,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
        )
