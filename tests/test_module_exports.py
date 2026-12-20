"""Tests for module-level exports."""


def test_prompt_llm_exported_from_main_module() -> None:
    """Test that prompt_llm can be imported from main module."""
    from mcp_coder import prompt_llm

    assert callable(prompt_llm)


def test_serialization_functions_exported() -> None:
    """Test that serialization functions are exported."""
    from mcp_coder import deserialize_llm_response, serialize_llm_response

    assert callable(serialize_llm_response)
    assert callable(deserialize_llm_response)


def test_llm_types_exported() -> None:
    """Test that LLM types are exported."""
    from mcp_coder import LLM_RESPONSE_VERSION, LLMResponseDict

    assert LLMResponseDict is not None
    assert isinstance(LLM_RESPONSE_VERSION, str)


def test_verify_claude_exported() -> None:
    """Test that verify_claude can be imported from main module."""
    from mcp_coder import verify_claude

    assert callable(verify_claude)


def test_verify_langchain_exported() -> None:
    """Test that verify_langchain can be imported from main module."""
    from mcp_coder import verify_langchain

    assert callable(verify_langchain)


def test_verify_mlflow_exported() -> None:
    """Test that verify_mlflow can be imported from main module."""
    from mcp_coder import verify_mlflow

    assert callable(verify_mlflow)


def test_generate_commit_message_exported() -> None:
    """Test that generate_commit_message_with_llm can be imported from main module."""
    from mcp_coder import generate_commit_message_with_llm

    assert callable(generate_commit_message_with_llm)


def test_collect_branch_status_exported() -> None:
    """Test that collect_branch_status can be imported from main module."""
    from mcp_coder import collect_branch_status

    assert callable(collect_branch_status)


def test_collect_branch_status_in_checks() -> None:
    """Test that collect_branch_status can be imported from checks package."""
    from mcp_coder.checks import collect_branch_status

    assert callable(collect_branch_status)


def test_all_contains_new_exports() -> None:
    """Test that __all__ includes new exports."""
    import mcp_coder

    required_exports = [
        "prompt_llm",
        "serialize_llm_response",
        "deserialize_llm_response",
        "LLMResponseDict",
        "LLM_RESPONSE_VERSION",
        "verify_claude",
        "verify_langchain",
        "verify_mlflow",
        "generate_commit_message_with_llm",
        "collect_branch_status",
    ]

    for export in required_exports:
        assert export in mcp_coder.__all__, f"{export} not in __all__"


def test_llm_interface_all_is_correct() -> None:
    """Test that llm.interface module exports correct items."""
    from mcp_coder.llm import interface

    expected = [
        "prompt_llm",
        "prompt_llm_stream",
        "LLMAuthError",
        "LLMTimeoutError",
    ]

    assert set(interface.__all__) == set(expected)


def test_llm_types_all_is_correct() -> None:
    """Test that llm.types module exports correct items."""
    from mcp_coder.llm import types

    expected = [
        "LLMAuthError",
        "LLMResponseDict",
        "LLM_RESPONSE_VERSION",
        "ResponseAssembler",
        "StreamEvent",
        "TRANSIENT_EVENT_TYPES",
        "UsageInfo",
    ]

    assert set(types.__all__) == set(expected)


def test_llm_serialization_all_is_correct() -> None:
    """Test that llm.serialization module exports correct items."""
    from mcp_coder.llm import serialization

    expected = [
        "to_json_string",
        "from_json_string",
        "serialize_llm_response",
        "deserialize_llm_response",
    ]

    assert set(serialization.__all__) == set(expected)


def test_import_all_from_mcp_coder() -> None:
    """Test that star import works correctly."""
    # Note: This is mainly for documentation, not recommended in practice
    import mcp_coder

    # Check that new functions are accessible
    assert hasattr(mcp_coder, "prompt_llm")
    assert hasattr(mcp_coder, "serialize_llm_response")
    assert hasattr(mcp_coder, "LLMResponseDict")


def test_lazy_map_matches_all() -> None:
    """Every public name is lazily mapped, and every mapped name resolves."""
    import mcp_coder

    assert set(mcp_coder._LAZY_IMPORTS) == set(mcp_coder.__all__)
    for name in mcp_coder.__all__:
        assert getattr(mcp_coder, name) is not None, name


def test_no_import_errors() -> None:
    """Test that importing mcp_coder doesn't raise errors."""
    import mcp_coder

    for name in (
        "LLM_RESPONSE_VERSION",
        "LLMResponseDict",
        "collect_branch_status",
        "deserialize_llm_response",
        "generate_commit_message_with_llm",
        "prompt_llm",
        "serialize_llm_response",
        "verify_claude",
        "verify_langchain",
        "verify_mlflow",
    ):
        assert hasattr(mcp_coder, name), name
