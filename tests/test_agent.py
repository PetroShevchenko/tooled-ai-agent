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


def test_run_command_adds_result_to_history(capsys):
    agent = make_agent()
    before = len(agent.messages)
    handle_command('/run calculator {"expression": "6 * 7"}', agent, session=None)
    assert "42" in capsys.readouterr().out
    last = agent.messages[-1]
    assert len(agent.messages) == before + 1
    assert last["role"] == "user"  # not "tool": the model made no tool_call
    assert "calculator" in last["content"] and "42" in last["content"]


def test_run_command_quiet_and_errors(capsys):
    agent = make_agent()
    before = len(agent.messages)
    handle_command('/run --quiet calculator {"expression": "1 + 1"}', agent, session=None)
    assert "2" in capsys.readouterr().out

    handle_command("/run nope", agent, session=None)
    assert "Unknown tool" in capsys.readouterr().out
    handle_command("/run calculator {bad json", agent, session=None)
    assert "JSON" in capsys.readouterr().out
    handle_command('/run calculator ["1 + 1"]', agent, session=None)
    assert "JSON object" in capsys.readouterr().out
    handle_command("/run calculator", agent, session=None)
    out = capsys.readouterr().out
    assert "Missing required parameter: expression" in out
    assert "Usage:" in out and '/run calculator {"expression": "<expression>"}' in out
    handle_command('/run calculator {"expr": "1"}', agent, session=None)
    assert "Missing required parameter" in capsys.readouterr().out
    handle_command('/run calculator {"expression": "1", "x": 1}', agent, session=None)
    assert "Unknown parameter: x" in capsys.readouterr().out
    assert len(agent.messages) == before  # nothing reached the history
