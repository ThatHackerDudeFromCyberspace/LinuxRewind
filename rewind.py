import argparse
from datetime import datetime
import pathlib
import os
import re
import shutil
import sys
import textwrap
import time
import unicodedata

def GetBashHistory(path):
    result = []
    with open(path, 'rb') as file:
        for line in iter(file.readline, b''):
            result.append(line.decode("utf-8", "ignore").strip())
    return result

def GetZSHHistory(path):
    result = []
    with open(path, 'rb') as file:
        payload = None
        for line in iter(file.readline, b''):
            if payload is None:
                payload = b';'.join(line.split(b';')[1:]).decode("utf-8", "ignore").strip()
            else:
                payload = payload[:-1] + ' '
                payload += line.decode("utf-8", "ignore").strip()

            if len(payload) == 0 or payload[-1] != '\\':
                result.append(payload)
                payload = None
    return result

def GetFishHistory(path):
    result = []
    with open(path, 'rb') as file:
        payload = None
        for line in iter(file.readline, b''):
            if line.startswith(b"- cmd: "):
                result.append(line[len("- cmd: "):].decode("utf-8", "ignore").strip().replace("\\n", "\n"))
    return result

history_providers = {
    ".bash_history": GetBashHistory,
    ".zsh_history": GetZSHHistory,
    ".local/share/fish/fish_history": GetFishHistory,
}

# Overengineering go brrrrrrrrr
class Command():
    def __init__(self):
        self.is_sudo: bool = False
        self.sudo_flags: list[str] = []
        self.command: str = ""
        self.args: list[str] = []
        self.vars: list[str] = []
        self.parent = None # For pipes

###
# Our rewind aggregators
###
def commands_executed(history: list[Command]):
    counts = {}
    for command in history:
        if command.parent:
            continue # Don't count pipes!

        if not command.command in counts:
            counts[command.command] = 1
            continue

        counts[command.command] += 1

    return counts

def commands_executed_targets(history: list[Command], targets: list[str]):
    counts = {}
    for command in history:
        if command.parent or not command.command in targets:
            continue

        if not command.command in counts:
            counts[command.command] = 1
            continue

        counts[command.command] += 1

    return counts

def commands_forgot_sudo(history: list[Command]):
    counts = {}
    for i in range(len(history)-1):
        command = history[i]
        next_command = history[i+1]
        if command.command != next_command.command or command.is_sudo or not next_command.is_sudo:
            continue

        if not command.command in counts:
            counts[command.command] = 1
            continue

        counts[command.command] += 1

    return counts

def commands_killed(history: list[Command]):
    counts = {}
    for i in range(len(history)-1):
        command = history[i]
        if command.command == "killall":
            # eh good enuf
            for name in command.args:
                if not name or name.startswith('-'):
                    continue
                if not name in counts:
                    counts[name] = 1
                    continue
                counts[name] += 1
        elif command.command == "systemctl" and len(command.args) >= 2:
            verb_index = 0
            while verb_index < len(command.args) and command.args[verb_index].startswith('-'):
                verb_index += 1
            if verb_index >= len(command.args) or not command.args[verb_index] in ["kill", "stop"]:
                continue

            for name in command.args[verb_index+1:]:
                name = name.removesuffix(".service").removesuffix(".socket").removesuffix(".target")
                if not name or name.startswith('-'):
                    continue
                if not name in counts:
                    counts[name] = 1
                    continue


    return counts

def systemctl_restarts(history: list[Command]):
    counts = {}
    for i in range(len(history)-1):
        command = history[i]
        if command.command != "systemctl":
            continue

        verb_index = 0
        while verb_index < len(command.args) and command.args[verb_index].startswith('-'):
            verb_index += 1
        if verb_index >= len(command.args) or command.args[verb_index] != "restart":
            continue

        for name in command.args[verb_index+1:]:
            name = name.removesuffix(".service").removesuffix(".socket").removesuffix(".target")
            if not name or name.startswith('-'):
                continue
            if not name in counts:
                counts[name] = 1
                continue

            counts[name] += 1

    return counts

def count_command(history: list[Command], target: str):
    count = 0
    for command in history:
        if (command.command == target):
            count += 1
    return count

def count_failed_shutdowns(history: list[Command]):
    count = 0
    for command in history:
        if (command.command == "shutdown" and len(command.args) == 0):
            count += 1
    return count

def count_pipes(history: list[Command]):
    counts = {}
    for command in history:
        if not command.parent:
            continue

        if not command.command in counts:
            counts[command.command] = 1
            continue

        counts[command.command] += 1

    return counts

def count_greps(history: list[Command]):
    counts = {}
    for command in history:
        if (not command.command in ["grep", "rg", "ugrep"]) and (not "grep" in command.command): # Who would put "grep" in a command name, surely...
            continue

        pattern_index = len(command.args)-1
        while pattern_index >= 0 and command.args[pattern_index].startswith('-'):
            pattern_index -= 1
        if pattern_index == -1:
            continue
        pattern = command.args[pattern_index]

        if not pattern in counts:
            counts[pattern] = 1
            continue

        counts[pattern] += 1

    return counts

# Some messages:
sysrestart_messages = {
    "ARGH THE SERVICES": 1000,
    "This must be a server": 100,
    "It happens": 10,
    "Nothing ever happens": 0
}

kill_messages = {
    "IT'S NOT SHUTTING DOWN???": 1000,
    "Why isn't it stopping": 100,
    "When CTRL+C fails...": 10,
    "Nothing ever happens": 0
}

power_messages = {
    "What's a power button?": 1000,
    "I love servers!": 100,
    "That's neat": 1
}

executed_messages = {
    "OWO!?!?!?": 1000000,
    "Linus Torvalds??": 100000,
    "Linux Savant!": 10000,
    "arch btw": 1000,
    "man who?": 10,
    "Bill Gates": 0
}

editor_messages = {
    "code": "You can escape Windows, but you can't escape Microsoft",
    "zed": "Even your editors are memory safe",
    "nvim": "You're young but you wish you were old",
    "nano": "What is this? An editor for ANTS?",
    "vim": ":q!",
    "vi": ":q!",
    "notepad": "What is wrong with you",
    "emacs": "Your pedal raises your CPU temperature doesn't it",
    "helix": "You probably also use Rust"
}

pipe_messages = {
    "Flow Free Hacker": 1000,
    "Flow Free Master": 500,
    "Plumber": 250,
    "Pied Piper": 100,
    "|?": 2
}

grep_messages = {
    "WHERE IS IT I CAN'T FIND IT": 1000,
    "Now where did I leave that": 500,
    "That's what I'm looking for": 100,
    "There you are": 5
}

def get_message(number: int, messages: dict[str, int]):
    final_message = None
    for message in sorted(messages.keys(), key=lambda message: messages[message]):
        if (number >= messages[message]):
            final_message = message
    return final_message

def times(i: int):
    return "time" if i == 1 else "times"

def top(counts: dict[str, int], n: int = 5):
    return sorted(counts.items(), key=lambda item: item[1], reverse=True)[:n]

###
# Presentation: Wrapped-style cards in your terminal
###

# 5px tall bitmap font, rendered with half blocks so each glyph is 3 lines tall.
GLYPHS = {
    "0": ["###", "#.#", "#.#", "#.#", "###"],
    "1": ["##.", ".#.", ".#.", ".#.", "###"],
    "2": ["###", "..#", "###", "#..", "###"],
    "3": ["###", "..#", ".##", "..#", "###"],
    "4": ["#.#", "#.#", "###", "..#", "..#"],
    "5": ["###", "#..", "###", "..#", "###"],
    "6": ["###", "#..", "###", "#.#", "###"],
    "7": ["###", "..#", "..#", "..#", "..#"],
    "8": ["###", "#.#", "###", "#.#", "###"],
    "9": ["###", "#.#", "###", "..#", "###"],
    "A": ["###", "#.#", "###", "#.#", "#.#"],
    "B": ["##.", "#.#", "##.", "#.#", "##."],
    "C": ["###", "#..", "#..", "#..", "###"],
    "D": ["##.", "#.#", "#.#", "#.#", "##."],
    "E": ["###", "#..", "###", "#..", "###"],
    "F": ["###", "#..", "###", "#..", "#.."],
    "G": ["###", "#..", "#.#", "#.#", "###"],
    "H": ["#.#", "#.#", "###", "#.#", "#.#"],
    "I": ["###", ".#.", ".#.", ".#.", "###"],
    "J": ["..#", "..#", "..#", "#.#", "###"],
    "K": ["#.#", "#.#", "##.", "#.#", "#.#"],
    "L": ["#..", "#..", "#..", "#..", "###"],
    "M": ["#...#", "##.##", "#.#.#", "#...#", "#...#"],
    "N": ["#..#", "##.#", "#.##", "#..#", "#..#"],
    "O": ["###", "#.#", "#.#", "#.#", "###"],
    "P": ["###", "#.#", "###", "#..", "#.."],
    "Q": ["###", "#.#", "#.#", "###", "..#"],
    "R": ["###", "#.#", "##.", "#.#", "#.#"],
    "S": ["###", "#..", "###", "..#", "###"],
    "T": ["###", ".#.", ".#.", ".#.", ".#."],
    "U": ["#.#", "#.#", "#.#", "#.#", "###"],
    "V": ["#.#", "#.#", "#.#", "#.#", ".#."],
    "W": ["#...#", "#...#", "#.#.#", "#.#.#", ".#.#."],
    "X": ["#.#", "#.#", ".#.", "#.#", "#.#"],
    "Y": ["#.#", "#.#", "###", ".#.", ".#."],
    "Z": ["###", "..#", ".#.", "#..", "###"],
    "-": ["...", "...", "###", "...", "..."],
    ",": [".", ".", ".", ".", "#"],
    ".": [".", ".", ".", ".", "#"],
    " ": ["..", "..", "..", "..", ".."],
}
HALF_BLOCKS = {(True, True): "█", (True, False): "▀", (False, True): "▄", (False, False): " "}

PALETTES = {
    "green":  [34, 35, 41, 47, 83, 119, 155],
    "pink":   [161, 162, 198, 199, 205, 211, 217],
    "purple": [55, 56, 93, 99, 135, 141, 177],
    "orange": [202, 208, 214, 220, 226],
    "cyan":   [31, 37, 38, 44, 45, 51, 87],
    "red":    [124, 160, 196, 203, 209],
    "blue":   [19, 20, 27, 33, 39, 45],
    "yellow": [178, 184, 220, 221, 227, 228],
    "rainbow": [47, 48, 49, 50, 51, 45, 39, 33, 63, 99, 135, 171, 207, 205, 204],
}

USE_COLOR = False
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
BOLD, DIM = "1", "2"

def fg(color: int):
    return f"38;5;{color}"

def paint(text: str, *codes: str):
    if not USE_COLOR or not codes or not text:
        return text
    return f"\x1b[{';'.join(codes)}m{text}\x1b[0m"

def visible_width(text: str):
    width = 0
    for c in ANSI_ESCAPE.sub("", text):
        if unicodedata.combining(c):
            continue
        width += 2 if unicodedata.east_asian_width(c) in "WF" else 1
    return width

def truncate(text: str, width: int):
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    if visible_width(text) <= width:
        return text
    out = ""
    for c in text:
        if visible_width(out + c) > width - 1:
            break
        out += c
    return out + "…"

def pad(text: str, width: int):
    return text + " " * max(0, width - visible_width(text))

def big_text(text: str):
    glyphs = [GLYPHS[c] for c in text.upper() if c in GLYPHS]
    lines = ["", "", ""]
    for i, glyph in enumerate(glyphs):
        rows = glyph + ["." * len(glyph[0])]
        for k in range(3):
            lines[k] += "".join(HALF_BLOCKS[(t == "#", b == "#")] for t, b in zip(rows[2 * k], rows[2 * k + 1]))
            if i < len(glyphs) - 1:
                lines[k] += " "
    return lines

def gradient(lines: list[str], palette: list[int]):
    width = max(len(line) for line in lines) or 1
    return ["".join(
        paint(c, BOLD, fg(palette[i * len(palette) // width])) if c != " " else c
        for i, c in enumerate(line)
    ) for line in lines]

def bar(fraction: float, width: int):
    eighths = round(max(0.0, min(1.0, fraction)) * width * 8)
    full, part = divmod(eighths, 8)
    return "█" * full + (" ▏▎▍▌▋▊▉"[part] if part else "")

def ranked_rows(rows: list[tuple[str, int]], width: int, color: int, progress: float):
    if not rows:
        return []
    count_width = max(len(f"{count:,}") for _, count in rows)
    label_width = min(max(visible_width(truncate(label, 18)) for label, _ in rows), 18)
    bar_width = max(4, width - 3 - label_width - 2 - 1 - count_width)
    max_count = max(count for _, count in rows) or 1
    lines = []
    for rank, (label, count) in enumerate(rows, 1):
        filled = bar(count / max_count * progress, bar_width)
        lines.append(
            paint(str(rank), DIM) + "  "
            + pad(paint(truncate(label, label_width), BOLD), label_width) + "  "
            + pad(paint(filled, fg(color)), bar_width) + " "
            + paint(f"{round(count * progress):,}".rjust(count_width), DIM)
        )
    return lines

def wrap(text: str, width: int):
    return textwrap.wrap(text, width) or [""]

def render_card(card: dict, index: int, total: int, width: int, progress: float = 1.0):
    inner = width - 4
    palette = PALETTES[card.get("palette", "green")]
    accent = palette[len(palette) // 2]

    header_left = f"{index:02d} / {total:02d}"
    header_right = "LINUX REWIND"
    body = [paint(header_left, DIM) + " " * (inner - len(header_left) - len(header_right)) + paint(header_right, DIM), ""]

    if "lines" in card:
        body += card["lines"](inner, progress)
    else:
        for line in wrap(card["quip"], inner):
            body.append(paint(line, BOLD, fg(accent)))
        body.append("")

        big = card["big"]
        value = big if isinstance(big, str) else f"{round(big * progress):,}"
        glyph_lines = big_text(value)
        if glyph_lines[0] and max(len(line) for line in glyph_lines) <= inner:
            body += gradient(glyph_lines, palette)
        else:
            body.append(paint(value, BOLD, fg(accent)))
        caption, detail = card["caption"]
        body.append(paint(truncate(caption, inner), BOLD) + (paint(f" · {detail}", DIM) if detail else ""))

        if card.get("rows"):
            body.append("")
            if card.get("rows_title"):
                body.append(paint(card["rows_title"].upper(), DIM))
            body += ranked_rows(card["rows"], inner, accent, progress)

        for note in card.get("notes", []):
            body.append("")
            body += [paint(line, DIM) for line in wrap(note, inner)]

    border = lambda s: paint(s, fg(accent))
    return (
        [border("╭" + "─" * (width - 2) + "╮")]
        + [border("│") + " " + pad(line, inner) + " " + border("│") for line in body + [""]]
        + [border("╰" + "─" * (width - 2) + "╯")]
    )

def intro_lines(total_commands: int, shells: int):
    def lines(inner: int, progress: float):
        logo = gradient(big_text("LINUX"), PALETTES["rainbow"]) + [""] + gradient(big_text("REWIND"), PALETTES["rainbow"])
        return [""] + logo + [
            "",
            paint("Your terminal, rewound.", BOLD),
            paint(f"{total_commands:,} commands across {shells} shell {'history' if shells == 1 else 'histories'}.", DIM),
            "",
            paint("Presented by hackerdude.tech", DIM),
        ]
    return lines

def summary_lines(persona: str, executed: dict, stats: list[tuple[str, str]]):
    def lines(inner: int, progress: float):
        column = (inner - 2) // 2
        left = [paint("TOP COMMANDS", DIM)] + [
            paint(f"{rank}", DIM) + "  " + paint(truncate(name, column - 3), BOLD)
            for rank, (name, _) in enumerate(top(executed), 1)
        ]
        stat_width = max(len(label) for label, _ in stats) + 2
        right = [paint("THE NUMBERS", DIM)] + [
            paint(label.ljust(stat_width), DIM) + paint(truncate(value, column - stat_width), BOLD)
            for label, value in stats
        ]
        rows = max(len(left), len(right))
        left += [""] * (rows - len(left))
        right += [""] * (rows - len(right))
        persona_lines = [paint(line, BOLD) for line in wrap(persona, inner)]
        return (
            [paint("YOUR TERMINAL PERSONALITY", DIM)] + gradient(big_text("RECAP"), PALETTES["rainbow"]) + [""]
            + persona_lines + [""]
            + [pad(l, column) + "  " + r for l, r in zip(left, right)]
            + ["", paint("Presented by hackerdude.tech", DIM)]
        )
    return lines

class Presenter:
    """Shows cards one at a time (interactive) or prints them all (piped / --no-pause)."""

    def __init__(self, interactive: bool):
        self.console = None
        if interactive:
            try:
                self.console = open("/dev/tty", "rb", buffering=0)  # stdin may be `curl | python`
            except OSError:
                self.console = None

    def card_width(self):
        return max(40, min(64, shutil.get_terminal_size().columns - 2))

    def enter_cbreak(self):
        """Read keys one at a time without echo. Returns a restore function.

        Set once for the whole show (TCSANOW, not the default TCSAFLUSH) so keys
        pressed while a card animates are kept instead of discarded."""
        try:
            import termios, tty
            fd = self.console.fileno()
            old = termios.tcgetattr(fd)
            tty.setcbreak(fd, termios.TCSANOW)
            self.cbreak = True
            return lambda: termios.tcsetattr(fd, termios.TCSADRAIN, old)
        except (ImportError, OSError):
            self.cbreak = False
            return lambda: None

    def read_key(self):
        if self.cbreak:
            return os.read(self.console.fileno(), 8).decode("utf-8", "ignore")
        return self.console.readline().decode("utf-8", "ignore")

    def draw(self, lines: list[str], hint: str):
        columns, rows = shutil.get_terminal_size()
        width = max(visible_width(line) for line in lines)
        left = " " * max(0, (columns - width) // 2)
        top_pad = max(0, (rows - len(lines) - 2) // 2)
        frame = ["" for _ in range(top_pad)] + [left + line for line in lines] + ["", " " * max(0, (columns - visible_width(hint)) // 2) + hint]
        sys.stdout.write("\x1b[H" + "".join(line + "\x1b[K\n" for line in frame) + "\x1b[J")
        sys.stdout.flush()

    def present(self, cards: list[dict]):
        width = self.card_width()
        if self.console is None:
            for i, card in enumerate(cards, 1):
                print("\n".join(render_card(card, i, len(cards), width)))
                print()
            return

        hint = paint("any key", BOLD) + paint(" next   ", DIM) + paint("b", BOLD) + paint(" back   ", DIM) + paint("q", BOLD) + paint(" quit", DIM)
        sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[2J")  # alternate screen, hide cursor
        restore_terminal = self.enter_cbreak()
        i = 0
        try:
            while 0 <= i < len(cards):
                frames = 18
                for f in range(1, frames + 1):
                    progress = 1 - (1 - f / frames) ** 3  # ease out
                    self.draw(render_card(cards[i], i + 1, len(cards), self.card_width(), progress), hint)
                    time.sleep(0.025)
                # Several keys can arrive in one read when tapping fast: apply each.
                raw = self.read_key()
                keys = [raw] if raw.startswith("\x1b") else list(raw) or [""]
                for key in keys:
                    if key.lower() == "q":
                        i = len(cards)
                        break
                    i = max(0, i - 1) if key in ("b", "B", "\x1b[D") else i + 1
        except KeyboardInterrupt:
            pass
        finally:
            restore_terminal()
            sys.stdout.write("\x1b[?25h\x1b[?1049l")
            sys.stdout.flush()
        # Leave the recap in your scrollback, ready to screenshot.
        print("\n".join(render_card(cards[-1], len(cards), len(cards), width)))

# Hehe rewind go brrrr
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog='Rewind',
        description='Rewind your terminal',
        epilog="This script generates some fun stats about the commands you've ran over your entire shell history (works for zsh and bash)"
    )
    parser.add_argument("--full", help="Print all statistics regardless of threshold", default=False, action='store_true')
    parser.add_argument("--no-pause", help="Print every card at once instead of one at a time", default=False, action='store_true')
    args = parser.parse_args()

    USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


    # Yeah we can't just run the "history" command on all shells for a lot of reasons...
    omni_history = []
    shells_found = 0
    print(paint("Searching for shell histories...", DIM))
    for filename in history_providers:
        path = os.path.join(pathlib.Path.home(), filename)
        try:
            omni_history.extend(history_providers[filename](path))
            shells_found += 1
            print(paint(f"  ✓ ~/{filename}", DIM))
        except FileNotFoundError:
            pass
    print(paint("Processing...", DIM))

    # Process history (horrible code)
    history: list[Command] = []
    for command_str in omni_history:
        while command_str:
            if command_str.isnumeric():
                break

            test_str = command_str
            for i in range(10):
                test_str = test_str.replace(str(i), "") # THIS IS HORRIBLE I KNOW I KNOW I KNOW I KNOW
            valid_chars = 0
            for c in test_str:
                if c in [';', ']', '[', 'M']:
                    continue
                valid_chars += 1
            if valid_chars < 2:
                break

            command = Command()
            is_pipe = False
            if (command_str[0] in ['&', ';', '|', '>']):
                if command_str[0] in ['|', '>']:
                    is_pipe = True
                command_str = command_str[1:]
                
            command_str = command_str.strip()
            if len(command_str) == 0:
                command_str = None
                break

            split = []
            current_str = None
            current_buf = ""
            next_str = None
            for c in command_str:
                if not next_str is None:
                    next_str += c
                    continue

                if current_str is None and (c == '&' or c == ';' or c == '|'):
                    next_str = c
                    continue

                if c == ' ' and len(current_buf) > 0 and current_str is None:
                    split.append(current_buf)
                    current_buf = ""
                    continue
                if c in ['"', "'"]:
                    current_str = c
                    continue
                if c == current_str:
                    split.append(current_buf)
                    current_buf = ""
                    current_str = None
                    continue
                current_buf += c
            if len(current_buf) > 0:
                split.append(current_buf)
            if (next_str is None):
                command_str = None
            else:
                command_str = next_str

            while (len(split) > 0 and '=' in split[0]):
                command.vars.append(split[0].split('=')[0])
                split = split[1:]
            if (len(split) == 0):
                continue

            command.is_sudo = (split[0].lower() == 'sudo' and len(split) > 1)
            command.sudo_flags = []
            
            actual_command_index = 0
            if (command.is_sudo):
                actual_command_index = 1
                while (actual_command_index < len(split) and split[actual_command_index].startswith('-')):
                    command.sudo_flags.append(split[actual_command_index])
                    actual_command_index += 1

            if (actual_command_index == len(split)):
                continue
            
            command.command = split[actual_command_index].lower()
            command.args = split[actual_command_index+1:]
            if (is_pipe and len(history) > 0):
                command.parent = history[-1]
                history.append(command)
            else:
                history.append(command)

    executed = commands_executed(history)
    forgot_sudo = commands_forgot_sudo(history)
    kills = commands_killed(history)
    sysrestarts = systemctl_restarts(history)
    shutdowns = count_command(history, "shutdown")
    failed_shutdowns = count_failed_shutdowns(history)
    reboots = count_command(history, "reboot")
    editors = commands_executed_targets(history, editor_messages.keys())
    pipes = count_pipes(history)
    greps = count_greps(history)

    total_executed = sum(executed.values())
    total_sudo = sum(forgot_sudo.values())
    total_kills = sum(kills.values())
    total_restarts = sum(sysrestarts.values())
    total_pipes = sum(pipes.values())
    total_greps = sum(greps.values())
    persona = get_message(total_executed, executed_messages)

    cards = [{"palette": "rainbow", "lines": intro_lines(total_executed, shells_found)}]

    cards.append({
        "palette": "green",
        "quip": persona,
        "big": total_executed,
        "caption": ("commands executed", f"{len(executed):,} unique"),
        "rows_title": "Your top commands",
        "rows": top(executed),
    })

    cards.append({
        "palette": "red",
        "quip": "Do you receive sudo reports?" if total_sudo == 0 else "Permission denied.",
        "big": total_sudo,
        "caption": (f"{times(total_sudo)} you forgot sudo", None),
        "rows_title": "Commands you kept forgetting to sudo",
        "rows": top(forgot_sudo),
    })

    if shutdowns + reboots > 10 or args.full:
        notes = []
        if failed_shutdowns > 5 or args.full:
            notes.append(f"You didn't put 'now' after shutdown {failed_shutdowns:,} {times(failed_shutdowns)}.")
        cards.append({
            "palette": "yellow",
            "quip": get_message(shutdowns + reboots, power_messages) or "Uptime enjoyer",
            "big": shutdowns + reboots,
            "caption": ("power cycles", None),
            "rows": [("reboot", reboots), ("shutdown", shutdowns)],
            "notes": notes,
        })

    cards.append({
        "palette": "orange",
        "quip": get_message(total_kills, kill_messages),
        "big": total_kills,
        "caption": ("processes killed", f"{len(kills):,} unique"),
        "rows_title": "Your most killed",
        "rows": top(kills),
    })

    restart_notes = []
    for services, template in [
        (["pipewire", "wireplumber", "pulseaudio"], "Audio on Linux is amazing! You restarted {} {} {}."),
        (["bluetooth"], "Bluetooth on Linux is amazing!? You restarted {} {} {}."),
        (["plasma-powerdevil"], "Is this a laptop? You restarted {} {} {}."),
    ]:
        for service, count in top(sysrestarts, len(sysrestarts)):
            if service in services:
                restart_notes.append(template.format(service, count, times(count)))
                break
    cards.append({
        "palette": "purple",
        "quip": get_message(total_restarts, sysrestart_messages),
        "big": total_restarts,
        "caption": ("services restarted", f"{len(sysrestarts):,} unique"),
        "rows_title": "Your most restarted",
        "rows": top(sysrestarts),
        "notes": restart_notes,
    })

    top_editor = top(editors, 1)
    if top_editor:
        editor, opened = top_editor[0]
        cards.append({
            "palette": "cyan",
            "quip": editor_messages.get(editor, f"{editor}? Never heard of her"),
            "big": editor,
            "caption": ("was your editor of choice", f"opened {opened:,} {times(opened)}"),
            "rows_title": "The editor wars",
            "rows": top(editors),
        })

    if get_message(total_pipes, pipe_messages):
        cards.append({
            "palette": "blue",
            "quip": get_message(total_pipes, pipe_messages),
            "big": total_pipes,
            "caption": ("pipes", f"into {len(pipes):,} unique commands"),
            "rows_title": "Your most piped-to",
            "rows": top(pipes),
        })

    if get_message(total_greps, grep_messages):
        cards.append({
            "palette": "pink",
            "quip": get_message(total_greps, grep_messages),
            "big": total_greps,
            "caption": (f"{times(total_greps)} you grepped", f"{len(greps):,} unique patterns"),
            "rows_title": "What you were looking for",
            "rows": top(greps),
        })

    stats = [
        ("Commands", f"{total_executed:,}"),
        ("Unique", f"{len(executed):,}"),
        ("Editor", top_editor[0][0] if top_editor else "—"),
        ("Sudo slips", f"{total_sudo:,}"),
        ("Pipes", f"{total_pipes:,}"),
        ("Greps", f"{total_greps:,}"),
    ]
    cards.append({"palette": "rainbow", "lines": summary_lines(persona, executed, stats)})

    interactive = sys.stdout.isatty() and not args.no_pause
    Presenter(interactive).present(cards)
