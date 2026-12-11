"""Unit tests for `web_ui.cli`'s flag/env precedence and error paths (research.md R5/R6).

Mirrors `tests/unit/testset_runner/test_cli.py`'s pattern of monkeypatching the
underlying call and asserting on captured arguments — no real server is bound.
"""

import pytest

import web_ui.cli as cli_module
from web_ui.cli import build_parser, main


def _run(monkeypatch, argv: list[str]) -> tuple[int, list[str]]:
    """Run `main()` with `argv`, capturing the (model, base_url, api_key) `create_app` /
    `QaAgentQuestionAnswerer` was actually built with, and returns (exit_code, printed_lines).

    `uvicorn.run` is stubbed to a no-op so nothing actually binds a socket.
    """
    captured: dict[str, object] = {}

    def fake_answerer(
        model_name,
        base_url=None,
        *,
        api_key=None,
        prompt_version=None,
        history_char_limit=None,
        ambiguity_check=None,
    ):
        captured["model_name"] = model_name
        captured["ambiguity_check"] = ambiguity_check
        captured["base_url"] = base_url
        captured["api_key"] = api_key
        captured["prompt_version"] = prompt_version
        captured["history_char_limit"] = history_char_limit
        return object()

    def fake_create_app(answerer, host):
        captured["host"] = host
        return object()

    def fake_uvicorn_run(app, host, port):
        captured["run_host"] = host
        captured["run_port"] = port

    monkeypatch.setattr(cli_module, "QaAgentQuestionAnswerer", fake_answerer)
    monkeypatch.setattr(cli_module, "create_app", fake_create_app)
    monkeypatch.setattr(cli_module.uvicorn, "run", fake_uvicorn_run)
    monkeypatch.setattr(cli_module, "_port_in_use", lambda host, port: False)
    monkeypatch.setattr("sys.argv", ["web_ui", *argv])

    exit_code = 0
    try:
        main()
    except SystemExit as exc:
        exit_code = exc.code or 0

    return exit_code, captured


def test_explicit_flags_are_used_when_no_env_vars_are_set(monkeypatch) -> None:
    for var in ("QA_AGENT_MODEL", "QA_AGENT_BASE_URL", "QA_AGENT_API_KEY", "QA_WEB_HOST", "QA_WEB_PORT"):
        monkeypatch.delenv(var, raising=False)

    exit_code, captured = _run(
        monkeypatch,
        ["--model", "gpt-4o-mini", "--base-url", "http://localhost:8000/v1", "--api-key", "sk-test"],
    )

    assert exit_code == 0
    assert captured["model_name"] == "gpt-4o-mini"
    assert captured["base_url"] == "http://localhost:8000/v1"
    assert captured["api_key"] == "sk-test"


def test_env_vars_are_used_when_flags_are_omitted(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "env-model")
    monkeypatch.setenv("QA_AGENT_BASE_URL", "http://env-host/v1")
    monkeypatch.delenv("QA_AGENT_API_KEY", raising=False)

    exit_code, captured = _run(monkeypatch, [])

    assert exit_code == 0
    assert captured["model_name"] == "env-model"
    assert captured["base_url"] == "http://env-host/v1"
    assert captured["api_key"] is None


def test_flag_overrides_env_var_for_the_same_setting(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "env-model")

    exit_code, captured = _run(monkeypatch, ["--model", "flag-model"])

    assert exit_code == 0
    assert captured["model_name"] == "flag-model"


def test_missing_model_exits_1_and_never_builds_a_server(monkeypatch, capsys) -> None:
    monkeypatch.delenv("QA_AGENT_MODEL", raising=False)

    exit_code, captured = _run(monkeypatch, [])

    assert exit_code == 1
    assert "create_app" not in captured
    assert "Error: --model is required (or set QA_AGENT_MODEL)." in capsys.readouterr().err


def test_explicit_host_and_port_are_reflected_in_the_printed_url(monkeypatch, capsys) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.delenv("QA_WEB_HOST", raising=False)
    monkeypatch.delenv("QA_WEB_PORT", raising=False)

    exit_code, captured = _run(monkeypatch, ["--host", "0.0.0.0", "--port", "9000"])

    assert exit_code == 0
    assert captured["host"] == "0.0.0.0"
    assert captured["run_host"] == "0.0.0.0"
    assert captured["run_port"] == 9000
    assert "Chat UI available at: http://0.0.0.0:9000" in capsys.readouterr().out


def test_web_env_vars_are_used_when_host_and_port_flags_are_omitted(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("QA_WEB_HOST", "0.0.0.0")
    monkeypatch.setenv("QA_WEB_PORT", "9001")

    exit_code, captured = _run(monkeypatch, [])

    assert exit_code == 0
    assert captured["host"] == "0.0.0.0"
    assert captured["run_port"] == 9001


def test_port_in_use_prints_a_clear_error_and_exits_1(monkeypatch, capsys) -> None:
    # `uvicorn.run(...)` itself swallows a bind `OSError` and calls `sys.exit()` directly
    # (confirmed by reading `uvicorn/server.py`) — it never raises one for `cli.py` to
    # catch — so `main()` detects the conflict via its own pre-bind check (`_port_in_use`)
    # instead of wrapping `uvicorn.run(...)` in a try/except.
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.delenv("QA_WEB_HOST", raising=False)
    monkeypatch.delenv("QA_WEB_PORT", raising=False)

    def fake_answerer(model_name, base_url=None, **kwargs):
        return object()

    def fake_create_app(answerer, host):
        return object()

    def fake_uvicorn_run_should_not_be_called(app, host, port):
        raise AssertionError("uvicorn.run must not be reached when the port is already in use")

    def fake_port_in_use(host, port):
        assert (host, port) == ("127.0.0.1", 8000)
        return True

    monkeypatch.setattr(cli_module, "QaAgentQuestionAnswerer", fake_answerer)
    monkeypatch.setattr(cli_module, "create_app", fake_create_app)
    monkeypatch.setattr(cli_module.uvicorn, "run", fake_uvicorn_run_should_not_be_called)
    monkeypatch.setattr(cli_module, "_port_in_use", fake_port_in_use)
    monkeypatch.setattr("sys.argv", ["web_ui", "--port", "8000"])

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1
    assert "Error: 127.0.0.1:8000 is already in use." in capsys.readouterr().err


def test_port_in_use_is_detected_via_a_real_bind_attempt(monkeypatch) -> None:
    """Unlike the test above (which stubs `_port_in_use` to isolate `main()`'s branching),
    this exercises the real socket-bind check against an actual bound port — the scenario
    that motivated abandoning the `except OSError` approach around `uvicorn.run(...)`.
    """
    import socket as socket_module

    holder = socket_module.socket(socket_module.AF_INET, socket_module.SOCK_STREAM)
    holder.bind(("127.0.0.1", 0))
    holder.listen(1)
    bound_port = holder.getsockname()[1]
    try:
        assert cli_module._port_in_use("127.0.0.1", bound_port) is True
    finally:
        holder.close()


def test_build_parser_accepts_all_contract_flags() -> None:
    parser = build_parser()

    args = parser.parse_args(
        [
            "--model",
            "m",
            "--base-url",
            "http://x",
            "--api-key",
            "k",
            "--host",
            "0.0.0.0",
            "--port",
            "1234",
        ]
    )

    assert args.model == "m"
    assert args.base_url == "http://x"
    assert args.api_key == "k"
    assert args.host == "0.0.0.0"
    assert args.port == 1234


# --- 008 US4: --prompt-version ----------------------------------------------------------


def test_008_us4_web_ui_accepts_prompt_version(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.delenv("QA_AGENT_PROMPT_VERSION", raising=False)

    exit_code, captured = _run(monkeypatch, ["--prompt-version", "v1"])

    assert exit_code == 0
    assert captured["prompt_version"] == "v1"


def test_008_us4_web_ui_prompt_version_falls_back_to_env(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("QA_AGENT_PROMPT_VERSION", "v1")

    exit_code, captured = _run(monkeypatch, [])

    assert exit_code == 0
    assert captured["prompt_version"] == "v1"


def _chat_prompt_version(monkeypatch, argv: list[str]) -> str:
    """Starts `main()` with the real answerer (server stubbed out), sends one chat message
    through it with `answer_turn` stubbed, and returns the prompt version that turn used."""
    import qa_agent.answerer as answerer_module
    from qa_agent.conversation import ConversationContext

    built: dict[str, object] = {}
    used: dict[str, str] = {}

    def fake_create_app(answerer, host):
        built["answerer"] = answerer
        return object()

    def fake_answer_turn(message, *, settings, **kwargs):
        used["prompt_version"] = settings.prompt_version
        return object()

    monkeypatch.setattr(cli_module, "create_app", fake_create_app)
    monkeypatch.setattr(cli_module.uvicorn, "run", lambda app, host, port: None)
    monkeypatch.setattr(cli_module, "_port_in_use", lambda host, port: False)
    monkeypatch.setattr(answerer_module, "answer_turn", fake_answer_turn)
    monkeypatch.setattr("sys.argv", ["web_ui", *argv])
    main()

    answerer = built["answerer"]
    answerer.answer_turn("oi", ConversationContext(conversation_id="c", turn_index=1))  # type: ignore[attr-defined]
    assert answerer.prompt_version == used["prompt_version"]  # type: ignore[attr-defined]
    assert not hasattr(answerer, "conversation_prompt_version")
    return used["prompt_version"]


def test_012_web_ui_prompt_version_flag_governs_the_chat(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("QA_AGENT_PROMPT_VERSION", "v2")
    monkeypatch.setenv("QA_AGENT_CONVERSATION_PROMPT_VERSION", "v3")

    assert _chat_prompt_version(monkeypatch, ["--prompt-version", "v1"]) == "v1"


def test_012_web_ui_chat_falls_back_to_prompt_version_env(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("QA_AGENT_PROMPT_VERSION", "v2")
    monkeypatch.delenv("QA_AGENT_CONVERSATION_PROMPT_VERSION", raising=False)

    assert _chat_prompt_version(monkeypatch, []) == "v2"


def test_012_web_ui_chat_defaults_to_v4(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.delenv("QA_AGENT_PROMPT_VERSION", raising=False)
    monkeypatch.delenv("QA_AGENT_CONVERSATION_PROMPT_VERSION", raising=False)

    assert _chat_prompt_version(monkeypatch, []) == "v4"


def test_008_us4_3_web_ui_unknown_version_fails_fast(monkeypatch, capsys) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "gpt-4o-mini")
    monkeypatch.delenv("QA_AGENT_PROMPT_VERSION", raising=False)

    def must_not_be_called(*args, **kwargs):
        raise AssertionError("no port check or bind for an unknown prompt version")

    monkeypatch.setattr(cli_module, "_port_in_use", must_not_be_called)
    monkeypatch.setattr(cli_module.uvicorn, "run", must_not_be_called)
    monkeypatch.setattr("sys.argv", ["web_ui", "--prompt-version", "v9"])

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1
    assert "Error: unknown prompt version 'v9' (available: v1, v2, v3, v4)." in capsys.readouterr().err


# --- 008: --history-char-limit -------------------------------------------------------


def test_history_char_limit_defaults_to_16000_and_is_printed(monkeypatch, capsys) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    monkeypatch.delenv("QA_AGENT_HISTORY_CHAR_LIMIT", raising=False)
    monkeypatch.delenv("QA_WEB_HOST", raising=False)
    monkeypatch.delenv("QA_WEB_PORT", raising=False)

    exit_code, captured = _run(monkeypatch, [])

    assert exit_code == 0
    assert captured["history_char_limit"] == 16000
    lines = capsys.readouterr().out.splitlines()
    url_line = lines.index("Chat UI available at: http://127.0.0.1:8000")
    assert lines[url_line + 1] == "Conversation history limit: 16000 characters"


def test_history_char_limit_flag_wins_over_env(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    monkeypatch.setenv("QA_AGENT_HISTORY_CHAR_LIMIT", "500")

    _, captured = _run(monkeypatch, ["--history-char-limit", "0"])

    assert captured["history_char_limit"] == 0


def test_history_char_limit_falls_back_to_env(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    monkeypatch.setenv("QA_AGENT_HISTORY_CHAR_LIMIT", "500")

    _, captured = _run(monkeypatch, [])

    assert captured["history_char_limit"] == 500


@pytest.mark.parametrize("argv,env", [(["--history-char-limit=-1"], None), (["--history-char-limit", "abc"], None), ([], "-5")])
def test_invalid_history_char_limit_exits_1(monkeypatch, capsys, argv, env) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    if env is None:
        monkeypatch.delenv("QA_AGENT_HISTORY_CHAR_LIMIT", raising=False)
    else:
        monkeypatch.setenv("QA_AGENT_HISTORY_CHAR_LIMIT", env)

    exit_code, captured = _run(monkeypatch, argv)

    assert exit_code == 1
    assert "model_name" not in captured
    assert "Error: --history-char-limit must be an integer >= 0." in capsys.readouterr().err


# --- 012 US4: --no-ambiguity-check and QA_AGENT_AMBIGUITY_CHECK -----------------------------

from qa_agent.ambiguity import AmbiguityCheckConfig  # noqa: E402

_OFF = AmbiguityCheckConfig(enabled=False)
_ON = AmbiguityCheckConfig()


def _set_ambiguity_env(monkeypatch, env: str | None) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    for var in ("QA_AGENT_AMBIGUITY_CHECK", "QA_WEB_HOST", "QA_WEB_PORT"):
        monkeypatch.delenv(var, raising=False)
    if env is not None:
        monkeypatch.setenv("QA_AGENT_AMBIGUITY_CHECK", env)


def test_012_us4_web_ui_no_ambiguity_check_flag(monkeypatch, capsys) -> None:
    _set_ambiguity_env(monkeypatch, None)

    exit_code, captured = _run(monkeypatch, ["--no-ambiguity-check"])

    assert exit_code == 0
    assert captured["ambiguity_check"] == _OFF
    assert "Ambiguity check: off" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize(
    "env,expected,label",
    [
        ("0", _OFF, "off"),
        ("false", _OFF, "off"),
        ("off", _OFF, "off"),
        ("OFF", _OFF, "off"),
        ("1", _ON, "on"),
        ("true", _ON, "on"),
        ("on", _ON, "on"),
        ("TRUE", _ON, "on"),
        ("", _ON, "on"),
        (None, _ON, "on"),
    ],
    ids=["0", "false", "off", "OFF", "1", "true", "on", "TRUE", "empty", "unset"],
)
def test_012_us4_web_ui_ambiguity_check_env_fallback(
    monkeypatch, capsys, env: str | None, expected: AmbiguityCheckConfig, label: str
) -> None:
    _set_ambiguity_env(monkeypatch, env)

    exit_code, captured = _run(monkeypatch, [])

    assert exit_code == 0
    assert captured["ambiguity_check"] == expected
    assert f"Ambiguity check: {label}" in capsys.readouterr().out.splitlines()


def test_012_us4_web_ui_flag_wins_over_env(monkeypatch, capsys) -> None:
    _set_ambiguity_env(monkeypatch, "on")

    exit_code, captured = _run(monkeypatch, ["--no-ambiguity-check"])

    assert exit_code == 0
    assert captured["ambiguity_check"] == _OFF
    assert "Ambiguity check: off" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("env", ["yes", "2", "disabled"])
def test_012_us4_web_ui_unrecognized_ambiguity_check_env_exits_1(monkeypatch, capsys, env: str) -> None:
    _set_ambiguity_env(monkeypatch, env)

    exit_code, captured = _run(monkeypatch, [])

    assert exit_code == 1
    assert "model_name" not in captured  # the answerer was never built
    assert "host" not in captured and "run_port" not in captured
    assert (
        "Error: QA_AGENT_AMBIGUITY_CHECK must be one of 0, 1, false, true, off, on."
        in capsys.readouterr().err
    )


def test_012_us4_web_ui_real_answerer_receives_the_config(monkeypatch) -> None:
    _set_ambiguity_env(monkeypatch, None)
    built: dict[str, object] = {}

    def fake_create_app(answerer, host):
        built["answerer"] = answerer
        return object()

    monkeypatch.setattr(cli_module, "create_app", fake_create_app)
    monkeypatch.setattr(cli_module.uvicorn, "run", lambda app, host, port: None)
    monkeypatch.setattr(cli_module, "_port_in_use", lambda host, port: False)
    monkeypatch.setattr("sys.argv", ["web_ui", "--no-ambiguity-check"])
    main()

    assert built["answerer"].ambiguity_check == _OFF  # type: ignore[attr-defined]
