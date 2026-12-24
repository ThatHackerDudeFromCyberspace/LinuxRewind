import argparse
from datetime import datetime
import pathlib
import os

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
                if name[0] == '-':
                    continue
                if not name in counts:
                    counts[name] = 1
                    continue
                counts[name] += 1
        elif command.command == "systemctl" and len(command.args) >= 2:
            verb_index = 0
            while command.args[verb_index][0] == '-' and verb_index < len(command.args):
                verb_index += 1
            if verb_index == len(command.args):
                continue
            if (not command.args[verb_index] in ["kill", "stop"]):
                continue

            for name in command.args[verb_index+1:]:
                name = name.removesuffix(".service").removesuffix(".socket").removesuffix(".target")
                if name[0] == '-':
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
        while command.args[verb_index][0] == '-' and verb_index < len(command.args):
            verb_index += 1
        if verb_index == len(command.args):
            continue
        if command.args[verb_index] != "restart":
            continue

        for name in command.args[verb_index+1:]:
            name = name.removesuffix(".service").removesuffix(".socket").removesuffix(".target")
            if name[0] == '-':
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
        while pattern_index >= 0 and command.args[pattern_index][0] == '-':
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

# Hehe rewind go brrrr
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog='Rewind',
        description='Rewind your terminal',
        epilog="This script generates some fun stats about the commands you've ran over your entire shell history (works for zsh and bash)"
    )
    parser.add_argument("--full", help="Print all statistics regardless of threshold", default=False, action='store_true')
    args = parser.parse_args()


    # Yeah we can't just run the "history" command on all shells for a lot of reasons...
    omni_history = []
    print("Searching for shell histories...")
    for filename in history_providers:
        path = os.path.join(pathlib.Path.home(), filename)
        try:
            omni_history.extend(history_providers[filename](path))
            print(f"\t- Found history {path}")
        except FileNotFoundError:
            pass
    print("Processing...")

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
                while (actual_command_index < len(split) and split[actual_command_index][0] == '-'):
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

    print(f"\n\nLinux Rewind!")
    print("Presented by hackerdude.tech\n")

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

    print(get_message(sum(executed.values()), executed_messages))
    print(f"You executed {sum(executed.values())} ({len(executed)} unique) commands!")
    print("Your top 5 most executed commands:")
    top_5 = sorted(executed.keys(), key=lambda count: executed[count], reverse=True)[:5]
    for i in range(len(top_5)):
        print(f"    {i+1}. {top_5[i]} ({executed[top_5[i]]} {times(executed[top_5[i]])})")

    print()
    if len(forgot_sudo) == 0:
        print("Do you receive sudo reports?")
    print(f"You forgot to use sudo {len(forgot_sudo)} {times(len(forgot_sudo))}!")
    if len(forgot_sudo) > 0:
        print("Top 5 commands you'd keep forgetting to put sudo beforehand:")
        top_5 = sorted(forgot_sudo.keys(), key=lambda count: forgot_sudo[count], reverse=True)[:5]
        for i in range(len(top_5)):
            print(f"    {i+1}. {top_5[i]} ({forgot_sudo[top_5[i]]} {times(forgot_sudo[top_5[i]])})")

    if shutdowns + reboots > 10 or args.full:
        print()
        if (get_message(shutdowns + reboots, power_messages)):
            print(get_message(shutdowns + reboots, power_messages))
        print(f"You shutdown {shutdowns} {times(shutdowns)}.")
        if (failed_shutdowns > 5 or args.full):
            print(f"  - You didn't put 'now' after shutdown {failed_shutdowns} {times(failed_shutdowns)}")
        print(f"You rebooted {reboots} {times(reboots)}.")

    print()
    print(get_message(sum(kills.values()), kill_messages))
    print(f"You killed {sum(kills.values())} ({len(kills)} unique) processes/services!")
    if sum(kills.values()) > 0:
        print("Your top 5 most killed processes:")
        top_5 = sorted(kills.keys(), key=lambda count: kills[count], reverse=True)[:5]
        for i in range(len(top_5)):
            print(f"    {i+1}. {top_5[i]} ({kills[top_5[i]]} {times(kills[top_5[i]])})")

    print()
    if get_message(sum(sysrestart_messages.values()), sysrestart_messages):
        print(get_message(sum(sysrestarts.values()), sysrestart_messages))
    print(f"You restarted {sum(sysrestarts.values())} ({len(sysrestarts)} unique) services!")
    if sum(sysrestarts.values()) > 0:
        print("Your top 5 most restarted services:")
        services_sorted = sorted(sysrestarts.keys(), key=lambda count: sysrestarts[count], reverse=True)
        for i in range(len(services_sorted[:5])):
            print(f"    {i+1}. {services_sorted[i]} ({sysrestarts[services_sorted[i]]} {times(sysrestarts[services_sorted[i]])})")

        for service in services_sorted:
            if service in ["pipewire", "wireplumber", "pulseaudio"]:
                print(f"Audio on Linux is amazing! You restarted {service} {sysrestarts[service]} {times(sysrestarts[service])}")
                break

        for service in services_sorted:
            if service in ["bluetooth"]:
                print(f"Bluetooth on Linux is amazing!? You restarted {service} {sysrestarts[service]} {times(sysrestarts[service])}")
                break

        for service in services_sorted:
            if service in ["plasma-powerdevil"]:
                print(f"Is this a laptop? You restarted {service} {sysrestarts[service]} {times(sysrestarts[service])}")
                break

    top_editors = sorted(editors.keys(), key=lambda count: editors[count], reverse=True)
    if len(top_editors) > 0:
        print()
        if (top_editors[0] in editor_messages):
            print(editor_messages[top_editors[0]])
        else:
            print(f"{top_editors[0]}? Never heard of her")
        print(f"Your top editor was: {top_editors[0]}")

    if get_message(sum(pipes.values()), pipe_messages):
        print()
        print(get_message(sum(pipes.values()), pipe_messages))
        print(f"You piped to {sum(pipes.values())} ({len(pipes)} unique) commands!")
        print("Your top 5 most piped-to commands:")
        top_5 = sorted(pipes.keys(), key=lambda count: pipes[count], reverse=True)[:5]
        for i in range(len(top_5)):
            print(f"    {i+1}. {top_5[i]} ({pipes[top_5[i]]} {times(pipes[top_5[i]])})")

    if get_message(sum(greps.values()), grep_messages):
        print()
        print(get_message(sum(greps.values()), grep_messages))
        print(f"You grepped {sum(greps.values())} {times(sum(greps.values()))} across {len(greps)} unique patterns!")
        print("Your top 5 most grepped patterns:")
        top_5 = sorted(greps.keys(), key=lambda count: greps[count], reverse=True)[:5]
        for i in range(len(top_5)):
            print(f"    {i+1}. {top_5[i]} ({greps[top_5[i]]} {times(greps[top_5[i]])})")