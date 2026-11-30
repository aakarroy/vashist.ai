"""Command dispatcher: parse REPL input and route to handlers."""
from __future__ import annotations

from rich import box
from rich.table import Table
from rich.theme import Theme

from cli_pkg.commands_ask import cmd_ask
from cli_pkg.commands_history import cmd_history, cmd_new, cmd_rename, cmd_delete_chat
from cli_pkg.commands_resume import cmd_resume, cmd_close
from cli_pkg.commands_search import cmd_search
from cli_pkg.commands_sources import cmd_add, cmd_remove, cmd_sources
from cli_pkg.render import banner
from cli_pkg.registry import load_registry
from cli_pkg.theme import DEFAULT_THEME, load_theme, save_theme
from cli_pkg.view_state import is_in_view


def cmd_theme(console, theme: dict[str, str], args: str) -> dict[str, str]:
    """View or change theme colours. Returns the (possibly updated) theme dict."""
    from cli_pkg.theme import _valid
    tokens = args.split(None, 1)
    if not tokens:
        table = Table(box=box.ROUNDED, border_style="accent", header_style="accent", title="Theme")
        table.add_column("Key")
        table.add_column("Style")
        from rich.text import Text
        table.add_column("Preview")
        for k, v in theme.items():
            table.add_row(k, v, Text("Vashist AI", style=v))
        console.print(table)
        console.print("[muted]Change: /theme <key> <rich style>   e.g. /theme accent bold magenta\n"
                      "Hex works too: /theme banner bold #FF8800   Reset: /theme reset[/]")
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
    from rich.text import Text
    console.print(f"[success]Updated[/] [{key}]{key}[/] -> {theme[key]}")
    return theme


def cmd_help(console, _: str = "") -> None:
    """Print the command reference table."""
    table = Table(box=box.ROUNDED, border_style="accent", header_style="accent", title="Commands")
    table.add_column("Command", style="accent")
    table.add_column("Description")
    rows = [
        ("/add <file|dir|url> ...", "Index files, whole directories (recursive PDF/PPTX) or URLs"),
        ("/sources  (/ls)", "List indexed sources"),
        ("/remove <#|path|url|dir|all>  (/rm)", "Delete sources and their vectors"),
        ("/ask <question>", "Ask a question (typing text without a slash does the same)"),
        ("/history  (/hist)", "List past conversations"),
        ("/search <text>", "Full-text search across conversation history"),
        ("/resume <id>", "View a past conversation read-only"),
        ("/close", "Leave the current read-only view"),
        ("/new", "Start a fresh conversation"),
        ("/rename <id> <title>", "Rename a conversation"),
        ("/delete-chat <id>", "Delete a conversation"),
        ("/theme [key style | reset]", "View or change colours"),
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
    """Parse one REPL line and dispatch to the appropriate handler.

    Returns (keep_running, theme).
    """
    line = line.strip()
    if not line:
        return True, theme
    if line.lower() in QUIT:
        return False, theme
    
    # Check if we're in a read-only view
    in_view = is_in_view()
    if not line.startswith("/"):
        if in_view:
            console.print("[warn]Read-only view. Use /close to leave.[/]")
            return True, theme
        cmd_ask(console, line)
        return True, theme
    
    name, _, rest = line[1:].partition(" ")
    name = name.lower()
    if name in QUIT:
        return False, theme
    rest = rest.strip()
    
    # Commands that work in read-only view
    if name in ("history", "hist", "sources", "ls", "theme", "help", "clear", "close", "search"):
        if name == "close":
            cmd_close(console, rest)
        elif name in ("history", "hist"):
            cmd_history(console, rest)
        elif name in ("sources", "ls"):
            cmd_sources(console, rest)
        elif name == "theme":
            theme = cmd_theme(console, theme, rest)
        elif name == "help":
            cmd_help(console, rest)
        elif name == "clear":
            cmd_clear(console, rest)
        elif name == "search":
            cmd_search(console, rest)
        return True, theme
    
    # Commands that leave the view
    if name == "new":
        cmd_new(console, rest)
        return True, theme
    if name in ("delete-chat", "del-chat"):
        cmd_delete_chat(console, rest)
        return True, theme
    if name == "resume":
        cmd_resume(console, rest)
        return True, theme
    
    # Commands that are refused in read-only view
    if in_view:
        console.print("[warn]Read-only view. Use /close to leave.[/]")
        return True, theme
    
    # Normal commands
    if name == "add":
        cmd_add(console, rest)
    elif name == "ask":
        cmd_ask(console, rest)
    elif name in ("remove", "rm"):
        cmd_remove(console, rest)
    elif name == "rename":
        cmd_rename(console, rest)
    else:
        console.print(f"[error]Unknown command '/{name}'.[/] Type [accent]/help[/].")
    return True, theme
