# CLI Commands Reference

Vashist AI runs as an interactive terminal REPL (`vashist-ai`) or in one-shot command mode (`vashist-ai <command> <args>`). Inside the REPL, any line that does not start with `/` is automatically treated as `/ask <question>`.

---

## Quick Command Summary

| Command | Aliases | Purpose |
|---|---|---|
| `/add <file\|dir\|url> ...` | — | Index local PDFs, `.pptx` files, directories, or URLs and attach to active chat |
| `/sources` | `/ls` | List indexed sources in the shared library and show which are in this chat |
| `/scope [add\|remove] <#\|path\|url...>` | — | View, attach, or detach sources for the active conversation |
| `/remove <#\|path\|url\|dir\|all>` | `/rm` | Delete sources from the library, ChromaDB, and every chat's scope |
| `/ask <question>` | *(plain text)* | Ask a question scoped to the current chat's attached sources |
| `/history` | `/hist` | List saved non-empty conversations with message and source counts |
| `/search <text>` | — | Full-text search across conversation history (SQLite FTS5) |
| `/resume <id-prefix>` | — | Make a past conversation active, print messages, and continue chatting |
| `/new` | `/close` | Start a fresh conversation with no sources attached |
| `/rename <id-prefix> <title>` | — | Rename a saved conversation |
| `/delete-chat <id-prefix>` | `/del-chat` | Delete a conversation (cascading messages, refs, and scopes) |
| `/theme [key style \| reset]` | — | Inspect or customize Rich terminal colors |
| `/clear` | — | Clear the terminal screen and re-print the ASCII startup banner |
| `/help` | — | Show the built-in command table |
| `/quit` | `/exit`, `/q`, `quit`, `exit`, `q` | Exit Vashist AI |

---

## One-Shot CLI Usage

You can pass any slash command (without the leading `/`) directly on startup:

```bash
vashist-ai add "D:\notes\lecture1.pdf" https://example.com/article
vashist-ai help
vashist-ai sources
```

---

## Source & Scope Management

### `/add <file | dir | url> ...`

Indexes one or more local `.pdf` / `.pptx` files, folders (scanned recursively), or `http(s)://` URLs and attaches them to the active conversation:

- Quoted paths with spaces are supported via `shlex`-like argument splitting (`cli_pkg/inputs.py`).
- If a file path is unchanged since its recorded `mtime` in `sources.json`, indexing is skipped and the existing source is attached immediately.
- If a file changed on disk, old Chroma vector IDs are deleted and the updated file is re-indexed.

### `/sources` (`/ls`)

Displays the global library table with `#` (index number), `In chat` (`yes` or `-`), `Type`, `Source` path/URL, indexed chunk/caption `Entries`, and `Added` timestamp.

### `/scope [add | remove] <# | path | url ...>`

Manages which library sources are visible to the **current chat** without touching other conversations or deleting vectors:

```text
vashist > /scope add 1 3
Attached 2 source(s) to this chat (2 new)

vashist > /scope remove 3
Detached 1 source(s) from this chat.

vashist > /scope
```

### `/remove <# | path | url | dir | all>` (`/rm`)

Permanently deletes matching sources from `sources.json`, removes their vector entries from ChromaDB, and detaches them from every conversation's scope (reporting how many chats were updated). Running `/remove all` prompts for confirmation first.

---

## Asking Questions

### `/ask <question>` (or plain text)

1. Scans the query for PII (`PIIDetector`) and masks sensitive tokens before retrieval, caching, or persistence.
2. Checks the active conversation's attached sources:
   - **No sources attached:** Skips Chroma/BM25 retrieval completely, prints a hint (`No sources attached to this chat...`), and answers using fallback LLM knowledge without attaching stale references.
   - **Cache hit:** Renders the cached Markdown response immediately without re-running Ollama.
   - **Streaming response:** Shows a `Thinking...` spinner during query expansion, retrieval, reranking, and persona generation, stops the spinner cleanly on the first token, streams into a transient height-clipped `Live` panel (`height - 6`), and settles into one final Markdown panel with Unicode math and deduplicated references.
3. Pressing ++ctrl+c++ mid-stream cancels cleanly without saving partial output to cache or SQLite.

---

## Conversation History & Search

| Command | Example | Notes |
|---|---|---|
| `/history` (`/hist`) | `/history` | Lists chats with 8-character ID prefixes, titles, message counts, and source counts (hiding empty 0-message chats). |
| `/search <text>` | `/search softmax` | Queries SQLite `messages_fts` across active (non-deleted, non-archived) chats and highlights snippets. |
| `/resume <id>` | `/resume a3f9c120` | Displays past messages (with math rendered), switches the active conversation ID, and restores its source scope. |
| `/new` (`/close`) | `/new` | Resets active conversation ID so your next `/add` or `/ask` lazily creates a fresh chat. |
| `/rename <id> <title>` | `/rename a3f9 Exam Prep` | Updates conversation title in `vashist.db`. |
| `/delete-chat <id>` | `/delete-chat a3f9` | Prompts for confirmation; clears active ID if you deleted the active chat. |

---

## Terminal Theming (`/theme`)

Customize any of the 16 keys in `DEFAULT_THEME` (`cli_pkg/theme.py`), saved automatically to `theme.json`:

| Key | Default Style | Used For |
|---|---|---|
| `banner` | `bold red` | Startup `VASHIST` ASCII art |
| `accent` | `bold #22D3EE` | Panel titles, headings, command accents |
| `prompt` | `bold #22D3EE` | Prompt and query panel border |
| `answer` | `#E5E7EB` | Streamed and final answer body |
| `answer_border` | `#7C3AED` | Answer panel border |
| `math` | `italic #67E8F9` | Rendered Unicode math spans |
| `persona` | `italic #F472B6` | `Acting as <role>` line |
| `refs` | `#34D399` | Reference and visual reference lines |
| `success`, `error`, `warn`, `info`, `file`, `url`, `dir`, `muted` | Rich colors | Status feedback and source paths |

```text
vashist > /theme math bold cyan
vashist > /theme reset
```

---

## Common Troubleshooting

- **Prompt says "No sources attached to this chat":** `/new` starts with an empty scope by design. Run `/sources` to see library numbers, then `/scope add 1 2` (or `/add <path>`).
- **Prefix matches multiple conversations:** `/resume`, `/rename`, and `/delete-chat` accept unique ID prefixes—type 6–8 characters from `/history` to disambiguate.
- **`Error in fetching url`:** Set `JINA_API_KEY` in `.env` and ensure internet connectivity for Jina Reader URL ingestion.
- **`Vashist AI must be installed in editable mode`:** Reinstall inside your repo checkout using `pip install -e .` instead of `pip install .`.
