"""What a session has cost at API prices, and roughly how much of that the session brain added.

The session's total is exact: each request's token counts are in its transcript. The brain's share is an estimate,
because a request's tokens aren't broken down by part. It adds up, at that request's model's prices:

  1. the rule in CLAUDE.md, about RULE_TOKENS tokens: written to the cache once, then read on every request, for
     sessions that started after the rule was installed (CLAUDE.md is read when a session starts);
  2. each brain.py or open_page.py command Claude ran: the command it wrote (output), and the command plus its result
     written to the cache once;
  3. carry-over: that command and result read again from the cache on every later request in the session;
  4. Patrick's page changes, told to Claude by the prompt hook: written once, then read on every later request.

Tokens are counted as characters / CHARACTERS_PER_TOKEN, so the brain's share is good to roughly 10-20%. A session on
a subscription isn't billed per token: then the figures are what it would cost on the API.
"""

import glob
import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple

TRANSCRIPTS_GLOB = os.path.expanduser("~/.claude/projects/*/{session_id}.jsonl")
RULE_ADDED_AT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rule_added_at")
RULE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude_md_rule.md")

CHARACTERS_PER_TOKEN = 4
RULE_TOKENS_IF_NO_FILE = 650
BRAIN_COMMAND_MARKERS = ("brain/brain.py", "brain.py ", "open_page.py")
BRAIN_HOOK_CONTEXT_MARKER = "On the session brain page"

# US dollars per million tokens, from the claude-api skill (27 Nov 2026): input, output, cache read, 5-minute cache
# write (1.25x input), 1-hour cache write (2x input). Matched by the longest model id prefix.
PRICE_BY_MODEL_PREFIX: Dict[str, Tuple[float, float, float, float, float]] = {
    "claude-fable-5-2": (8.0, 40.0, 0.20, 10.0, 16.0),
    "claude-mythos-5-2": (8.0, 40.0, 0.20, 10.0, 16.0),
    "claude-fable-5-1": (10.0, 50.0, 0.25, 12.5, 20.0),
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0, 8.0),
    "claude-opus-5": (5.0, 25.0, 0.50, 6.25, 10.0),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5, 4.0),
    "claude-sonnet-5": (2.0, 10.0, 0.20, 2.5, 4.0),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125, 0.20),
}
FALLBACK_PRICE_MODEL = "claude-opus-5-5"


def price_of(model: Optional[str]) -> Tuple[float, float, float, float, float]:
    matches = [prefix for prefix in PRICE_BY_MODEL_PREFIX if (model or "").startswith(prefix)]
    if len(matches) == 0:
        return PRICE_BY_MODEL_PREFIX[FALLBACK_PRICE_MODEL]
    return PRICE_BY_MODEL_PREFIX[max(matches, key=len)]


def estimated_tokens(text: str) -> int:
    return len(text) // CHARACTERS_PER_TOKEN


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False)


class TranscriptCost:
    """One session's requests and brain items, read from its transcript incrementally: only new bytes on each call."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.read_up_to = 0
        self.first_timestamp: Optional[str] = None
        self.request_ids: List[str] = []                 # main-chain requests, in order
        self.index_by_request_id: Dict[str, int] = {}
        self.request_by_id: Dict[str, Dict] = {}         # request id -> {model, usage}
        self.brain_tool_ids: Dict[str, Dict] = {}        # tool_use id -> {request_index, model, command_tokens}
        self.brain_items: List[Dict] = []                # {request_index, model, tokens_in, tokens_generated}

    def read_new_lines(self) -> None:
        size = os.path.getsize(self.path)
        if size <= self.read_up_to:
            return
        with open(self.path, "rb") as transcript:
            transcript.seek(self.read_up_to)
            new_bytes = transcript.read()
        complete_up_to = new_bytes.rfind(b"\n") + 1
        self.read_up_to += complete_up_to
        for line in new_bytes[:complete_up_to].splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            self._take(record)

    def _take(self, record: Dict) -> None:
        if record.get("isSidechain"):
            return
        if self.first_timestamp is None and record.get("timestamp"):
            self.first_timestamp = record["timestamp"]
        if record.get("type") == "assistant":
            self._take_request(record)
        elif record.get("type") == "user":
            self._take_tool_results(record)
        elif record.get("type") == "attachment":
            attachment = record.get("attachment") or {}
            if attachment.get("type") == "hook_additional_context" and BRAIN_HOOK_CONTEXT_MARKER in _text_of(attachment.get("content")):
                self.brain_items.append({"request_index": len(self.request_ids), "model": self._last_model(),
                                         "tokens_in": estimated_tokens(_text_of(attachment.get("content"))), "tokens_generated": 0})

    def _last_model(self) -> Optional[str]:
        return self.request_by_id[self.request_ids[-1]]["model"] if len(self.request_ids) > 0 else None

    def _take_request(self, record: Dict) -> None:
        message = record.get("message") or {}
        request_id = record.get("requestId") or message.get("id")
        if request_id is None or message.get("usage") is None:
            return
        if request_id not in self.request_by_id:
            self.index_by_request_id[request_id] = len(self.request_ids)
            self.request_ids.append(request_id)
        self.request_by_id[request_id] = {"model": message.get("model"), "usage": message["usage"]}
        request_index = self.index_by_request_id[request_id]
        for block in message.get("content") or []:
            if block.get("type") != "tool_use" or block.get("name") != "Bash":
                continue
            command = str((block.get("input") or {}).get("command", ""))
            if any(marker in command for marker in BRAIN_COMMAND_MARKERS):
                self.brain_tool_ids[block["id"]] = {"request_index": request_index, "model": message.get("model"),
                                                    "command_tokens": estimated_tokens(json.dumps(block.get("input")))}

    def _take_tool_results(self, record: Dict) -> None:
        content = (record.get("message") or {}).get("content")
        if not isinstance(content, list):
            return
        for block in content:
            if block.get("type") != "tool_result" or block.get("tool_use_id") not in self.brain_tool_ids:
                continue
            call = self.brain_tool_ids.pop(block["tool_use_id"])
            result_tokens = estimated_tokens(_text_of(block.get("content")))
            self.brain_items.append({"request_index": call["request_index"] + 1, "model": call["model"],
                                     "tokens_in": call["command_tokens"] + result_tokens,
                                     "tokens_generated": call["command_tokens"]})

    def session_cost(self) -> float:
        total = 0.0
        for request_id in self.request_ids:
            request = self.request_by_id[request_id]
            usage = request["usage"]
            input_price, output_price, read_price, write_5m_price, write_1h_price = price_of(request["model"])
            cache_creation = usage.get("cache_creation") or {}
            written_1h = cache_creation.get("ephemeral_1h_input_tokens", 0)
            written_5m = cache_creation.get("ephemeral_5m_input_tokens", usage.get("cache_creation_input_tokens", 0) - written_1h)
            total += (usage.get("input_tokens", 0) * input_price + usage.get("output_tokens", 0) * output_price
                      + usage.get("cache_read_input_tokens", 0) * read_price
                      + written_5m * write_5m_price + written_1h * write_1h_price) / 1_000_000
        return total

    def brain_cost(self, rule_tokens: int, rule_loaded: bool) -> Dict[str, float]:
        request_count = len(self.request_ids)
        models = [self.request_by_id[request_id]["model"] for request_id in self.request_ids]
        rule_cost = 0.0
        if rule_loaded and request_count > 0:
            _, _, read_price, _, write_1h_price = price_of(models[0])
            rule_cost = rule_tokens * (write_1h_price + read_price * (request_count - 1)) / 1_000_000
        commands_cost = carry_over_cost = 0.0
        for item in self.brain_items:
            _, output_price, read_price, _, write_1h_price = price_of(item["model"])
            later_requests = max(0, request_count - item["request_index"] - 1)
            commands_cost += (item["tokens_generated"] * output_price + item["tokens_in"] * write_1h_price) / 1_000_000
            carry_over_cost += item["tokens_in"] * read_price * later_requests / 1_000_000
        return {"rule": rule_cost, "commands": commands_cost, "carry_over": carry_over_cost,
                "total": rule_cost + commands_cost + carry_over_cost}


_TRANSCRIPT_COSTS: Dict[str, TranscriptCost] = {}


def _rule_tokens() -> int:
    if os.path.exists(RULE_PATH):
        with open(RULE_PATH, encoding="utf-8") as rule_file:
            return estimated_tokens(rule_file.read())
    return RULE_TOKENS_IF_NO_FILE


def _rule_was_loaded(session_started_at: Optional[str]) -> bool:
    if session_started_at is None or not os.path.exists(RULE_ADDED_AT_PATH):
        return False
    with open(RULE_ADDED_AT_PATH, encoding="utf-8") as added_at_file:
        rule_added_at = datetime.fromisoformat(added_at_file.read().strip())
    return datetime.fromisoformat(session_started_at.replace("Z", "+00:00")) > rule_added_at


def cost_of_session(session_id: str) -> Optional[Dict]:
    paths = glob.glob(TRANSCRIPTS_GLOB.format(session_id=session_id))
    if len(paths) == 0:
        return None
    transcript_cost = _TRANSCRIPT_COSTS.setdefault(paths[0], TranscriptCost(paths[0]))
    transcript_cost.read_new_lines()
    rule_loaded = _rule_was_loaded(transcript_cost.first_timestamp)
    brain = transcript_cost.brain_cost(_rule_tokens(), rule_loaded)
    return {
        "session_total": round(transcript_cost.session_cost(), 2),
        "brain": {part: round(value, 3) for part, value in brain.items()},
        "brain_commands": len(transcript_cost.brain_items),
        "requests": len(transcript_cost.request_ids),
        "rule_loaded": rule_loaded,
    }


if __name__ == "__main__":
    import sys
    print(json.dumps(cost_of_session(sys.argv[1] if len(sys.argv) > 1 else os.environ["CLAUDE_CODE_SESSION_ID"]), indent=2))
