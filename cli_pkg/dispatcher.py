"""Command dispatcher: parse REPL input and route to handlers."""
from __future__ import annotations

from rich import box
from rich.table import Table
from rich.text import Text
from rich.theme import Theme

from cli_pkg.commands_ask import cmd_ask
from cli_pkg.commands_history import cmd_delete_chat, cmd_history, cmd_new, cmd_rename
from cli_pkg.commands_resume import cmd_close, cmd_resume
from cli_pkg.commands_scope import cmd_scope
from cli_pkg.commands_search import cmd_search
from cli_pkg.commands_sources import cmd_add, cmd_remove, cmd_sources
from cli_pkg.registry import load_registry
from cli_pkg.render import banner
from cli_pkg.theme import DEFAULT_THEME, save_theme


def cmd_theme(console, theme: dict[str, str], args: str) -> dict[str, str]:
    """View or change theme colours. Returns the (possibly updated) theme dict."""
    from cli_pkg.theme import _valid

    tokens = args.split(None, 1)
    if not tokens:
        table = Table(box=box.ROUNDED, border_style="accent", header_style="accent", title="Theme")
        table.add_column("Key")
        table.add_column("Style")
        table.add_column("Preview")
        for k, v in theme.items():
            table.add_row(k, v, Text("Vashist AI", style=v))
        console.print(table)
        console.print("[muted]Change: /theme <key> <rich style>   Reset: /theme reset[/]")
        return theme
    if tokens[0].lower() == "reset":
        theme = dict(DEFAULT_THEME)
        save_theme(theme)
        console.push_theme(Theme(theme))
        console.print("[success]Theme reset to defaults.[/]")
        return theme
    key = tokens[0]
    if key not in theme:
        console.print(f"[error]Unknown key '{key}'.[/] Run /theme to list keys.")
        return theme
    if len(tokens) < 2 or not _valid(tokens[1]):
        console.print("[error]Invalid or missing Rich style.[/] Example: bold #22D3EE")
        return theme
    theme[key] = tokens[1].strip()
    save_theme(theme)
    console.push_theme(Theme({key: theme[key]}))
    console.print(f"[success]Updated[/] [{key}]{key}[/] -> {theme[key]}")
    return theme


def cmd_help(console, _: str = "") -> None:
    """Print the command reference table."""
    table = Table(box=box.ROUNDED, border_style="accent", header_style="accent", title="Commands")
    table.add_column("Command", style="accent")
    table.add_column("Description")
    rows = [
        ("/add <file|dir|url> ...", "Index sources into the library and attach to this chat"),
        ("/sources  (/ls)", "List library sources and whether each is in this chat"),
        ("/scope \\[add|remove] <#...>", "List, attach, or detach sources for this chat"),
        ("/remove <#|path|url|dir|all>  (/rm)", "Delete sources from library, store, and all chats"),
        ("/ask <question>", "Ask a question using this chat's attached sources"),
        ("/history  (/hist)", "List past conversations with message and source counts"),
        ("/search <text>", "Full-text search across conversation history"),
        ("/resume <id>", "Continue a past conversation with its own source scope"),
        ("/new  (/close)", "Start a fresh conversation with no sources attached"),
        ("/rename <id> <title>", "Rename a conversation"),
        ("/delete-chat <id>", "Delete a conversation"),
        ("/theme \\[key style | reset]", "View or change colours"),
        ("/clear", "Clear the screen"),
        ("/quit  (/q)", "Exit"),
    ]
    for r in rows:
        table.add_row(*r)
    console.print(table)


def cmd_clear(console, _: str = "") -> None:
    """Clear the terminal and redisplay the banner."""
    console.clear()
    banner(console, len(load_registry()))


QUIT: frozenset[str] = frozenset({"quit", "exit", "q"})


def handle(console, theme: dict[str, str], line: str) -> tuple[bool, dict[str, str]]:
    """Parse one REPL line and dispatch to the appropriate handler."""
    line = line.strip()
    if not line:
        return True, theme
    if line.lower() in QUIT:
        return False, theme
    if not line.startswith("/"):
        cmd_ask(console, line)
        return True, theme

    name, _, rest = line[1:].partition(" ")
    name = name.lower()
    if name in QUIT:
        return False, theme
    rest = rest.strip()

    if name == "theme":
        return True, cmd_theme(console, theme, rest)
    routes = {
        "add": cmd_add,
        "ask": cmd_ask,
        "sources": cmd_sources,
        "ls": cmd_sources,
        "scope": cmd_scope,
        "remove": cmd_remove,
        "rm": cmd_remove,
        "history": cmd_history,
        "hist": cmd_history,
        "search": cmd_search,
        "resume": cmd_resume,
        "close": cmd_close,
        "new": cmd_new,
        "rename": cmd_rename,
        "delete-chat": cmd_delete_chat,
        "del-chat": cmd_delete_chat,
        "help": cmd_help,
        "clear": cmd_clear,
    }
    handler = routes.get(name)
    if handler:
        handler(console, rest)
    else:
        console.print(f"[error]Unknown command '/{name}'.[/] Type [accent]/help[/].")
    return True, theme
