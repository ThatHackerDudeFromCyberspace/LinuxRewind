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

history_providers = {
    ".bash_history": GetBashHistory,
    ".zsh_history": GetZSHHistory
}

# Overengineering go brrrrrrrrr
class Command():
    def __init__(self, command_str: str):
        self.is_sudo = False
        self.sudo_flags = []
        self.command = ""
        self.args = []
        self.vars = []

        command_str = command_str.strip()

        self.is_blank = len(command_str) == 0
        if (self.is_blank):
            return

        split = []
        current_str = None
        current_buf = ""
        for c in command_str:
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
        split.append(current_buf)

        while (len(split) > 0 and '=' in split[0]):
            self.vars.append(split[0].split('=')[0])
            split = split[1:]
        if (len(split) == 0):
            self.blank = True
            return

        self.is_sudo = (split[0].lower() == 'sudo' and len(split) > 1)
        self.sudo_flags = []
        
        actual_command_index = 0
        if (self.is_sudo):
            actual_command_index = 1
            while (actual_command_index < len(split) and split[actual_command_index][0] == '-'):
                self.sudo_flags.append(split[actual_command_index])
                actual_command_index += 1

        if (actual_command_index == len(split)):
            self.blank = True
            return
        
        self.command = split[actual_command_index].lower()
        self.args = split[actual_command_index+1:]

###
# Our rewind aggregators
###
def commands_executed(history: list[Command]):
    counts = {}
    for command in history:
        if (command.is_blank):
            continue

        if not command.command in counts:
            counts[command.command] = 1
            continue

        counts[command.command] += 1

    return counts

def commands_executed_targets(history: list[Command], targets: list[str]):
    counts = {}
    for command in history:
        if (command.is_blank):
            continue

        if not command.command in targets:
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
            while command.args[verb_index][0] == '-':
                verb_index += 1
            if (not command.args[verb_index] in ["kill", "stop"]):
                continue

            for name in command.args:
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
        while command.args[verb_index][0] == '-':
            verb_index += 1
        if (command.args[verb_index] != "restart"):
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
    "code": "I could escape Windows, I couldn't escape Microsoft",
    "zed": "Even my editors are memory safe!",
    "nvim": "I'm young but I wish I was old",
    "nano": "What is this? An editor for ANTS?",
    "vim": "How do I get out of here",
    "vi": "How do I get out of here",
    "notepad": "What is wrong with you"
}

def get_message(number: int, messages: dict[str, int]):
    final_message = None
    for message in sorted(messages.keys(), key=lambda message: messages[message]):
        if (number > messages[message]):
            final_message = message
    return final_message

# Hehe rewind go brrrr
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog='Rewind',
        description='Rewind your terminal',
        epilog='See what commands you ran, and more!'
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

    # Process history
    history: list[Command] = []
    for service in omni_history:
        history.append(Command(service))

    print(f"\n\nYour Linux Rewind!")
    print("Presented by hackerdude.tech\n")

    executed = commands_executed(history)
    forgot_sudo = commands_forgot_sudo(history)
    kills = commands_killed(history)
    sysrestarts = systemctl_restarts(history)
    shutdowns = count_command(history, "shutdown")
    failed_shutdowns = count_failed_shutdowns(history)
    reboots = count_command(history, "reboot")
    editors = commands_executed_targets(history, editor_messages.keys())

    if (get_message(sum(executed.values()), executed_messages)):
        print(get_message(sum(executed.values()), executed_messages))
    print(f"You executed {sum(executed.values())} ({len(executed)} unique) commands!")
    print("Your top 5 most executed commands:")
    top_5 = sorted(executed.keys(), key=lambda count: executed[count], reverse=True)[:5]
    for i in range(len(top_5)):
        print(f"    {i+1}. {top_5[i]} ({executed[top_5[i]]} times)")

    print(f"\nYou forgot to use sudo {len(forgot_sudo)} times!")
    print("Top 5 commands you'd keep forgetting to put sudo beforehand:")
    top_5 = sorted(forgot_sudo.keys(), key=lambda count: forgot_sudo[count], reverse=True)[:5]
    for i in range(len(top_5)):
        print(f"    {i+1}. {top_5[i]} ({forgot_sudo[top_5[i]]} times)")

    print()
    if (shutdowns + reboots > 10 or args.full):
        if (get_message(shutdowns + reboots, power_messages)):
            print(get_message(shutdowns + reboots, power_messages))
        print(f"You shutdown {shutdowns} times.")
        if (failed_shutdowns > 5 or args.full):
            print(f"  - You didn't put 'now' after shutdown {failed_shutdowns} times")
        print(f"You rebooted {reboots} times.")

    print()
    if (get_message(sum(kills.values()), kill_messages)):
        print(get_message(sum(kills.values()), kill_messages))
    print(f"You killed {sum(kills.values())} ({len(kills)} unique) processes/services!")
    print("Your top 5 most killed processes:")
    top_5 = sorted(kills.keys(), key=lambda count: kills[count], reverse=True)[:5]
    for i in range(len(top_5)):
        print(f"    {i+1}. {top_5[i]} ({kills[top_5[i]]} times)")

    print()
    if (get_message(sum(sysrestart_messages.values()), sysrestart_messages)):
        print(get_message(sum(sysrestarts.values()), sysrestart_messages))
    print(f"You restarted {sum(sysrestarts.values())} ({len(sysrestarts)} unique) services!")
    print("Your top 5 most restarted services:")
    services_sorted = sorted(sysrestarts.keys(), key=lambda count: sysrestarts[count], reverse=True)
    for i in range(len(services_sorted[:5])):
        print(f"    {i+1}. {services_sorted[i]} ({sysrestarts[services_sorted[i]]} times)")

    for service in services_sorted:
        if service in ["pipewire", "wireplumber", "pulseaudio"]:
            print(f"Audio on Linux is amazing! You restarted {service} {sysrestarts[service]} times")
            break

    for service in services_sorted:
        if service in ["bluetooth"]:
            print(f"Bluetooth on Linux is amazing!? You restarted {service} {sysrestarts[service]} times")
            break

    for service in services_sorted:
        if service in ["plasma-powerdevil"]:
            print(f"Is this a laptop? You restarted {service} {sysrestarts[service]} times")
            break

    print()
    top_editors = sorted(editors.keys(), key=lambda count: editors[count], reverse=True)
    if len(top_editors) > 0:
        print(f"Your top editor was: {top_editors[0]}")
        if (top_editors[0] in editor_messages):
            print(editor_messages[top_editors[0]])
        else:
            print("I'm afraid I don't recognise that one...")
        