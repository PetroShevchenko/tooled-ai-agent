from tooled_ai_agent.commands import handle_command
from tooled_ai_agent.core import Agent, Config, ToolRegistry
from tooled_ai_agent.core.config import AgentConfig, LLMConfig
from tooled_ai_agent.tools import CalculatorTool


def make_agent() -> Agent:
    # mock_response: LiteLLM returns this text without calling any API.
    llm = LLMConfig(
        name="mock",
        model="openai/gpt-4o-mini",
        extra={"mock_response": "Hello!", "api_key": "sk-secret"},
    )
    config = Config(models={"mock": llm}, default_model="mock", agent=AgentConfig())
    return Agent(config, ToolRegistry([CalculatorTool()]))


def test_debug_off_by_default(capsys):
    agent = make_agent()
    assert agent.run("Hi") == "Hello!"
    assert "request" not in capsys.readouterr().out


def test_debug_prints_request_and_response(capsys):
    agent = make_agent()
    handle_command("/debug", agent, session=None)
    assert agent.debug

    assert agent.run("Hi") == "Hello!"
    out = capsys.readouterr().out
    assert "→ request (step 1)" in out
    assert "← response (step 1)" in out
    assert '"calculator"' in out  # tool schemas are part of every request
    assert "sk-secret" not in out  # secrets are hidden

    handle_command("/debug off", agent, session=None)
    assert not agent.debug
