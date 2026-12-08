from datetime import datetime
import os

home = os.environ["HOME"]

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
                payload += ' '
                payload += line.decode("utf-8", "ignore").strip()

            if len(payload) == 0 or payload[-1] != '\\':
                result.append(payload)
                payload = None
    return result

history_providers = {
    ".bash_history": GetBashHistory,
    ".zsh_history": GetZSHHistory
}

class Command():
    def __init__(self, command_str: str):
        self.is_blank = len(command_str) == 0
        if (self.is_blank):
            self.is_sudo = False
            self.sudo_flags = []
            self.command = ""
            self.args = []
        split = command_str.split(' ')
        self.is_sudo = (split[0].lower() == 'sudo' and len(split) > 1)
        self.sudo_flags = []
        
        actual_command_index = 0
        if (self.is_sudo):
            actual_command_index = 1
            while (split[actual_command_index][0] == '-'):
                self.sudo_flags.append(split[actual_command_index])
                actual_command_index += 1

        self.command = split[actual_command_index]
        self.args = split[actual_command_index:]

###
# Our rewind aggregators
###
def top_executed(history: list[Command], n=5):
    counts = {}
    for command in history:
        if (command.is_blank):
            continue

        if not command.command in counts:
            counts[command.command] = 1
            continue

        counts[command.command] += 1

    top_5 = sorted(counts.keys(), key=lambda count: counts[count], reverse=True)[:5]
    for i in range(len(top_5)):
        print(f"    {i+1}. {top_5[i]}")

def top_forgot_sudo(history: list[Command], n=5):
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

    top_5 = sorted(counts.keys(), key=lambda count: counts[count], reverse=True)[:5]
    for i in range(len(top_5)):
        print(f"    {i+1}. {top_5[i]}")

if __name__ == "__main__":
    # Yeah we can't just run the "history" command on all shells for a lot of reasons...
    omni_history = []
    print("Searching for shell histories...")
    for filename in history_providers:
        path = os.path.join(home, filename)
        try:
            omni_history.extend(history_providers[filename](path))
            print(f"\t- Found history {path}")
        except FileNotFoundError:
            pass

    # Process history
    history: list[Command] = []
    for item in omni_history:
        history.append(Command(item))

    print(f"Your Linux Rewind {datetime.today().strftime("%Y")}!")
    print("Presented by hackerdude.tech\n")

    print("Your top 5 most executed commands:")
    top_executed(history)

    print("\nTop 5 commands you'd keep forgetting to put sudo beforehand:")
    top_forgot_sudo(history)