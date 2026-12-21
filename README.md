# LinuxRewind
Silly idea based on https://x.com/atzrty/status/2130218683595391342

![Linux Rewind demo](assets/demo.gif)

Try it yourself:
```sh
curl https://raw.githubusercontent.com/ThatHackerDudeFromCyberspace/LinuxRewind/refs/heads/main/rewind.py | python
```

Cards play one at a time: any key for next, `b` to go back, `q` to quit. Use `--no-pause` to print them all at once (this happens automatically when output is piped).

## My Rewind (Laptop & Server):
### Server
```
Linux Rewind!
Presented by hackerdude.tech

Linux Savant!
You executed 13866 (447 unique) commands!
Your top 5 most executed commands:
    1. ls (1558 times)
    2. cd (1044 times)
    3. zpool (813 times)
    4. nano (729 times)
    5. lxc-attach (533 times)

You forgot to use sudo 104 times!
Top 5 commands you'd keep forgetting to put sudo beforehand:
    1. rm (84 times)
    2. mkdir (46 times)
    3. mv (35 times)
    4. pacman (23 times)
    5. nano (19 times)

That's neat
You shutdown 14 times.
You rebooted 60 times.

When CTRL+C fails...
You killed 24 (17 unique) processes/services!
Your top 5 most killed processes:
    1. dd (6 times)
    2. Xorg (2 times)
    3. python (2 times)
    4. nginx (1 time)
    5. lightdm (1 time)

It happens
You restarted 48 (18 unique) services!
Your top 5 most restarted services:
    1. nginx (22 times)
    2. sshd (3 times)
    3. postfix (3 times)
    4. smartd (3 times)
    5. zabbix-server-pgsql (2 times)
Audio on Linux is amazing! You restarted pipewire 2 times

What is this? An editor for ANTS?
Your top editor was: nano

Flow Free Master
You piped to 786 (23 unique) commands!
Your top 5 most piped-to commands:
    1. grep (611 times)
    2. less (36 times)
    3. tail (29 times)
    4. awk (29 times)
    5. sha256sum (15 times)

Now where did I leave that
You grepped 633 times across 313 unique patterns!
Your top 5 most grepped patterns:
    1. hackerdude (22 times)
    2. nvidia-smi (21 times)
    3. temperature (17 times)
    4. zfs (13 times)
    5. rsync (12 times)
```

### Laptop
```
Linux Rewind!
Presented by hackerdude.tech

Linux Savant!
You executed 11036 (593 unique) commands!
Your top 5 most executed commands:
    1. git (2427 times)
    2. cd (714 times)
    3. cp (539 times)
    4. python (373 times)
    5. meson (352 times)

You forgot to use sudo 36 times!
Top 5 commands you'd keep forgetting to put sudo beforehand:
    1. rm (6 times)
    2. rg (5 times)
    3. pacman (3 times)
    4. find (3 times)
    5. adb (2 times)

When CTRL+C fails...
You killed 63 (49 unique) processes/services!
Your top 5 most killed processes:
    1. localsearch-3 (3 times)
    2. java (3 times)
    3. screen (2 times)
    4. google-chrome-stable (2 times)
    5. arduino-ide (2 times)

It happens
You restarted 26 (8 unique) services!
Your top 5 most restarted services:
    1. pipewire (9 times)
    2. wireplumber (7 times)
    3. plasma-powerdevil (4 times)
    4. pulseaudio (2 times)
    5. udev (1 time)
Audio on Linux is amazing! You restarted pipewire 9 times
Bluetooth on Linux is amazing!? You restarted bluetooth 1 time
Is this a laptop? You restarted plasma-powerdevil 4 times

You can escape Windows, but you can't escape Microsoft
Your top editor was: code

Flow Free Master
You piped to 676 (34 unique) commands!
Your top 5 most piped-to commands:
    1. grep (523 times)
    2. less (42 times)
    3. gzip (11 times)
    4. tar (9 times)
    5. xz (9 times)

Now where did I leave that
You grepped 784 times across 584 unique patterns!
Your top 5 most grepped patterns:
    1. ssh (8 times)
    2. tar (7 times)
    3. firm (6 times)
    4. calvados (6 times)
    5. ffmpeg (6 times)
```
