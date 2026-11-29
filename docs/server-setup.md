# Server Setup Notes

My notes on setting up the Ubuntu server for this project.
I'm learning Linux and server basics while building this pipeline,
so I wrote down what I did, why, and how I checked it.

## The setup

- Ubuntu Server 26.04 LTS running in VMware on my laptop
- VMware NAT network, so my laptop and the VM are on the same private network
- I connect from my laptop with SSH (PowerShell or VS Code Remote-SSH)

## 1. Logging in with an SSH key

I created an Ed25519 key on my laptop and copied the public key to the VM
(`~/.ssh/authorized_keys`). Now I log in with the key instead of a password.

Later I added a passphrase to the private key, so the key file can't be used
if someone copies it. To avoid typing the passphrase every time, I turned on
`ssh-agent` on Windows and added the key with `ssh-add`.

I also added an alias in `~/.ssh/config` on my laptop:

```
Host stockvm
    HostName <VM_IP>
    User <USER>
    IdentityFile ~/.ssh/id_ed25519
```

So now I can just type `ssh stockvm`.

**How I check:** `ssh-add -l` shows my key, and `ssh stockvm` logs in
without asking for anything.

**What I learned:** `authorized_keys` and `~/.ssh` need strict permissions
(600 and 700). If other users could write to `authorized_keys`, they could add
their own key and log in as me.

## 2. Turning off password login and root login

I don't want anyone to log in with a password, and I don't want direct
root login. Instead of editing the main `sshd_config`, I made my own file:

`/etc/ssh/sshd_config.d/00-hardening.conf`

```
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
```

I named it `00-...` because sshd uses the **first** value it reads,
and files in this folder are read in alphabetical order.

Before applying it, I checked the syntax and kept my SSH session open
in case something went wrong:

```bash
sudo sshd -t
sudo systemctl reload ssh
```

**How I check:**

```bash
sudo sshd -T | grep -E 'passwordauthentication|kbdinteractiveauthentication|permitrootlogin'
```

All three should say `no`. Then from my laptop I tried to force a password login:

```bash
ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive stockvm
```

It fails with `Permission denied (publickey)`, which is what I want.

## 3. Firewall with ufw

I set the firewall to block all incoming connections except SSH.

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw enable
```

The order matters: I allowed SSH **before** enabling the firewall,
otherwise I would lock myself out of the VM.

**How I check:** `sudo ufw status verbose` shows the firewall is active
and only OpenSSH is allowed. I also started a test server on the VM
(`python3 -m http.server 8000`) and tried to open it from my laptop.
It timed out, so the firewall is blocking it.

**Note for later:** Docker can bypass ufw for container ports. When I run
PostgreSQL in Docker, I need to publish the port as `127.0.0.1:5432:5432`
so it's only reachable from inside the VM.

## Problems I ran into

- **SSH from my laptop timed out at first.** The VMware network adapter on
  Windows had the IP `192.168.137.1`, but the VM was on `192.168.226.x`.
  This was caused by Windows Internet Connection Sharing (from Mobile Hotspot).
  I turned it off and set the adapter IP back to `192.168.226.1`.
- **I accidentally tested SSH from inside the VM.** The prompt
  (`user@host` vs `PS C:\...`) tells me which machine I'm on.
- **The SSH config on Windows was a folder, not a file.** `ls` showed it with
  mode `d-----`. I deleted it and created the file with VS Code.

  ## 4. Automatic security updates

I want security patches to be installed even if I forget to run
`apt upgrade`. Ubuntu Server already has `unattended-upgrades` installed
and turned on by default, so for this step I mostly checked that it works
and tried to understand what it does.

The on/off switch is in `/etc/apt/apt.conf.d/20auto-upgrades`:

```
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
```

`"1"` means it runs every day. If this file is missing or set to `"0"`,
it can be turned on with `sudo dpkg-reconfigure -plow unattended-upgrades`.

Two systemd timers run it every day:

- `apt-daily.timer` refreshes the package lists (like `apt update`)
- `apt-daily-upgrade.timer` installs the updates

**What gets updated automatically:** only security updates from Ubuntu.
The allowed sources are listed under `Allowed-Origins` in
`/etc/apt/apt.conf.d/50unattended-upgrades`. Normal (non-security) updates
and packages from other repositories, like Docker, are **not** included.

**What I still need to do manually:**

- Update Docker and other non-Ubuntu packages with `sudo apt update && sudo apt upgrade`
- Reboot when needed. Automatic reboot is off by default, so after a kernel
  update the server keeps running the old kernel until I reboot it.

**How I check:**

```bash
systemctl list-timers 'apt-daily*'                  # both timers are scheduled
sudo unattended-upgrade --dry-run --debug           # shows allowed origins, installs nothing
sudo tail -n 20 /var/log/unattended-upgrades/unattended-upgrades.log   # history
ls /var/run/reboot-required                         # if this file exists, a reboot is needed
```

**What I learned:** "installed" and "enabled" are not the same thing.
A tool can be on the system but switched off in its config, so I check
the config file and the timers, not just the package.
