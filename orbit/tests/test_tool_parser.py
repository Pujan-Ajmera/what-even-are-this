"""The forgiving fallback tool-call parser, fed deliberately messy model output."""

from __future__ import annotations

import pytest

from backend.agent.tool_parser import (
    extract_json_objects,
    loose_json_loads,
    looks_like_tool_call,
    parse_tool_calls,
    strip_tool_calls,
)

KNOWN = {"read_file", "write_file", "edit_file", "run_command", "list_dir"}


def test_clean_fenced_block() -> None:
    text = 'Sure, let me look.\n```json\n{"tool": "read_file", "args": {"path": "main.py"}}\n```'
    calls = parse_tool_calls(text, KNOWN)
    assert calls == [{"name": "read_file", "arguments": {"path": "main.py"}}]


def test_unfenced_json() -> None:
    calls = parse_tool_calls('I will list the directory {"tool":"list_dir","args":{"path":"."}}', KNOWN)
    assert calls[0]["name"] == "list_dir"


def test_trailing_commas() -> None:
    text = '```json\n{"tool": "read_file", "args": {"path": "a.py",}}\n```'
    assert parse_tool_calls(text, KNOWN)[0]["arguments"] == {"path": "a.py"}


def test_single_quotes_and_python_literals() -> None:
    text = "```json\n{'tool': 'write_file', 'args': {'path': 'x.py', 'content': 'print(1)'}}\n```"
    calls = parse_tool_calls(text, KNOWN)
    assert calls[0]["name"] == "write_file"
    assert calls[0]["arguments"]["content"] == "print(1)"


def test_python_dict_with_booleans() -> None:
    text = '```json\n{"tool": "run_command", "args": {"command": "ls", "timeout": True}}\n```'
    calls = parse_tool_calls(text, KNOWN)
    assert calls[0]["arguments"]["timeout"] is True


def test_nested_function_shape() -> None:
    text = '{"function": {"name": "read_file", "arguments": {"path": "a.py"}}}'
    calls = parse_tool_calls(text, KNOWN)
    assert calls == [{"name": "read_file", "arguments": {"path": "a.py"}}]


def test_arguments_as_json_string() -> None:
    text = '{"name": "read_file", "arguments": "{\\"path\\": \\"a.py\\"}"}'
    calls = parse_tool_calls(text, KNOWN)
    assert calls[0]["arguments"] == {"path": "a.py"}


def test_inline_arguments_without_args_key() -> None:
    text = '```json\n{"tool": "search_files", "pattern": "TODO"}\n```'
    calls = parse_tool_calls(text, KNOWN | {"search_files"})
    assert calls[0]["name"] == "search_files"
    assert calls[0]["arguments"] == {"pattern": "TODO"}


def test_prose_around_multiple_blocks() -> None:
    text = (
        "First I will read the file.\n\n"
        '```json\n{"tool":"read_file","args":{"path":"a.py"}}\n```\n\n'
        "Then I will run it.\n\n"
        '```json\n{"tool":"run_command","args":{"command":"python a.py"}}\n```\n\n'
        "Done."
    )
    calls = parse_tool_calls(text, KNOWN)
    assert [c["name"] for c in calls] == ["read_file", "run_command"]


def test_unknown_tool_is_ignored() -> None:
    text = '```json\n{"tool": "delete_everything", "args": {}}\n```'
    assert parse_tool_calls(text, KNOWN) == []


def test_tool_name_case_is_repaired() -> None:
    text = '```json\n{"tool": "READ_FILE", "args": {"path": "a.py"}}\n```'
    assert parse_tool_calls(text, KNOWN)[0]["name"] == "read_file"


def test_braces_inside_strings_do_not_confuse_extraction() -> None:
    text = '```json\n{"tool":"write_file","args":{"path":"a.py","content":"d = {\\"k\\": 1}"}}\n```'
    calls = parse_tool_calls(text, KNOWN)
    assert calls[0]["arguments"]["content"] == 'd = {"k": 1}'


def test_no_tool_call_returns_empty() -> None:
    assert parse_tool_calls("I have finished the task.", KNOWN) == []
    assert parse_tool_calls("", KNOWN) == []


def test_deduplicates_identical_calls() -> None:
    text = '{"tool":"read_file","args":{"path":"a.py"}}\n{"tool": "read_file", "args": {"path": "a.py"}}'
    assert len(parse_tool_calls(text, KNOWN)) == 1


def test_list_of_calls() -> None:
    text = '[{"tool":"read_file","args":{"path":"a.py"}}]'
    assert parse_tool_calls(text, KNOWN)[0]["name"] == "read_file"


def test_loose_json_loads_variants() -> None:
    assert loose_json_loads("{'a': 1,}") == {"a": 1}
    assert loose_json_loads('{"a": True}') == {"a": True}
    assert loose_json_loads("not json at all") is None
    assert loose_json_loads("") is None
    assert loose_json_loads('{"a": 1} trailing junk') == {"a": 1}


def test_extract_json_objects_finds_fenced_first() -> None:
    text = 'junk {"not": "a call"} more\n```json\n{"tool": "list_dir"}\n```'
    blobs = extract_json_objects(text)
    assert '{"tool": "list_dir"}' in blobs[0]


def test_looks_like_tool_call() -> None:
    assert looks_like_tool_call('```json\n{"tool": "read_file"}\n```')
    assert not looks_like_tool_call("just prose")
    assert not looks_like_tool_call("")


def test_strip_tool_calls_removes_blocks() -> None:
    text = 'Let me check.\n```json\n{"tool":"read_file","args":{"path":"a.py"}}\n```\nDone.'
    stripped = strip_tool_calls(text)
    assert "read_file" not in stripped
    assert "Let me check." in stripped
    assert "Done." in stripped


def test_fence_without_language_tag() -> None:
    text = "```\n{\"tool\": \"list_dir\", \"args\": {}}\n```"
    assert parse_tool_calls(text, KNOWN)[0]["name"] == "list_dir"


def test_unbalanced_input_does_not_raise() -> None:
    for broken in ('{"tool": "read_file"', '{{{{', '```json\n{"tool":\n```', '{"tool": "read_file", "args": {"path":}}'):
        parse_tool_calls(broken, KNOWN)  # must not raise
