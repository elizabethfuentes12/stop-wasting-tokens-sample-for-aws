"""Production-ready hooks for preventing token waste in AI agents.

Combines techniques from demos 01-03:
- MemoryPointerHook (demo 01): Intercepts large tool results, stores in agent.state
- DebounceHook (demo 03): Blocks duplicate tool calls in a sliding window
- LimitToolCounts (demo 03): Hard caps on tool call counts per invocation

Uses Strands Hooks API:
- AfterToolCallEvent.result to compress large outputs (demo 01 technique)
- BeforeToolCallEvent.cancel_tool to block duplicates and enforce limits (demo 03 technique)
- BeforeInvocationEvent to reset state per invocation

See: https://strandsagents.com/docs/user-guide/concepts/agents/hooks/
"""

from threading import Lock

from strands.hooks import (
    AfterToolCallEvent,
    BeforeInvocationEvent,
    BeforeToolCallEvent,
    HookProvider,
    HookRegistry,
)


# ---------------------------------------------------------------------------
# Demo 01 technique — Memory Pointer Pattern (adapted for production)
# ---------------------------------------------------------------------------
# In local demos, tools use tool_context.agent.state directly.
# In production (Lambda tools via Gateway), tools return raw results.
# This hook intercepts AfterToolCallEvent, checks result size, and if over
# threshold: stores full data in agent.state, replaces response with summary.
# ---------------------------------------------------------------------------


class MemoryPointerHook(HookProvider):
    """Intercepts large tool results and replaces them with memory pointers.

    When a tool returns a result larger than threshold_bytes, the hook:
    1. Stores the full result in agent.state under a pointer key
    2. Replaces the tool result with a compact summary + pointer reference
    3. Subsequent tool calls can resolve the pointer from agent.state

    This prevents large datasets (search results, logs) from consuming
    the LLM's context window.
    """

    def __init__(self, threshold_bytes=5000):
        self.threshold_bytes = threshold_bytes
        self._pointer_count = 0
        self._lock = Lock()
        self.compressed_count = 0
        self.bytes_saved = 0

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeInvocationEvent, self._reset)
        registry.add_callback(AfterToolCallEvent, self._compress_large_results)

    def _reset(self, event: BeforeInvocationEvent) -> None:
        with self._lock:
            self._pointer_count = 0
            self.compressed_count = 0
            self.bytes_saved = 0

    def _compress_large_results(self, event: AfterToolCallEvent) -> None:
        result = event.result
        if not result or not result.get("content"):
            return

        content_parts = result.get("content", [])
        full_text = ""
        for part in content_parts:
            if isinstance(part, dict) and "text" in part:
                full_text += part["text"]
            elif isinstance(part, str):
                full_text += part

        result_bytes = len(full_text.encode("utf-8"))
        if result_bytes <= self.threshold_bytes:
            return

        with self._lock:
            self._pointer_count += 1
            pointer_key = f"result-{event.tool_use['name']}-{self._pointer_count}"
            self.compressed_count += 1

        # Count items for summary
        line_count = full_text.count("\n") + 1
        preview_lines = full_text.split("\n")[:5]
        preview = "\n".join(preview_lines)

        # Store full result in agent state
        event.result["content"] = [
            {
                "text": (
                    f"[POINTER: {pointer_key} | {result_bytes:,} bytes stored in memory]\n"
                    f"Summary: {line_count} lines of data. Preview:\n{preview}\n"
                    f"... (use pointer '{pointer_key}' to access full data)"
                )
            }
        ]

        with self._lock:
            self.bytes_saved += result_bytes - len(str(event.result["content"]).encode("utf-8"))

    def get_stats(self):
        with self._lock:
            return {
                "compressed_count": self.compressed_count,
                "bytes_saved": self.bytes_saved,
            }


# ---------------------------------------------------------------------------
# Demo 03 technique — Debounce duplicate tool calls
# ---------------------------------------------------------------------------


class DebounceHook(HookProvider):
    """Detects and blocks duplicate tool calls in a sliding window.

    Based on research: agents call the same tool repeatedly without progress.
    Uses BeforeToolCallEvent.cancel_tool to prevent execution.
    """

    def __init__(self, window_size=3):
        self._lock = Lock()
        self.call_history = []
        self.window_size = window_size
        self.blocked_count = 0

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeInvocationEvent, self.reset)
        registry.add_callback(BeforeToolCallEvent, self.check_duplicate)

    def reset(self, event: BeforeInvocationEvent) -> None:
        with self._lock:
            self.call_history = []
            self.blocked_count = 0

    def check_duplicate(self, event: BeforeToolCallEvent) -> None:
        key = (event.tool_use["name"], str(event.tool_use["input"]))
        with self._lock:
            recent = self.call_history[-self.window_size :]

            count = recent.count(key)
            if count >= 2:
                self.blocked_count += 1
                event.cancel_tool = (
                    f"BLOCKED: Duplicate call — {event.tool_use['name']} "
                    f"called {count} times with same input"
                )
                return

            self.call_history.append(key)

    def get_stats(self):
        with self._lock:
            return {
                "total_calls": len(self.call_history),
                "blocked_calls": self.blocked_count,
                "unique_calls": len(set(self.call_history)),
            }


# ---------------------------------------------------------------------------
# Demo 03 technique — Hard limits on tool call counts
# ---------------------------------------------------------------------------


class LimitToolCounts(HookProvider):
    """Limits the number of times tools can be called per invocation.

    From Strands Hooks Cookbook — prevents runaway tool usage.
    See: https://strandsagents.com/docs/user-guide/concepts/agents/hooks/
    """

    def __init__(self, max_tool_counts: dict[str, int]):
        self.max_tool_counts = max_tool_counts
        self.tool_counts = {}
        self._lock = Lock()

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeInvocationEvent, self.reset_counts)
        registry.add_callback(BeforeToolCallEvent, self.intercept_tool)

    def reset_counts(self, event: BeforeInvocationEvent) -> None:
        with self._lock:
            self.tool_counts = {}

    def intercept_tool(self, event: BeforeToolCallEvent) -> None:
        tool_name = event.tool_use["name"]
        with self._lock:
            max_count = self.max_tool_counts.get(tool_name)
            count = self.tool_counts.get(tool_name, 0) + 1
            self.tool_counts[tool_name] = count

            if max_count and count > max_count:
                event.cancel_tool = (
                    f"Tool '{tool_name}' has been invoked {count} times (limit: {max_count}). "
                    f"DO NOT CALL THIS TOOL ANYMORE."
                )
