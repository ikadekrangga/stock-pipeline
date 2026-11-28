File yang dibuat : /etc/ssh/sshd_config.d/00-hardening.conf

Rules :{permitrootlogin no
passwordauthentication no
kbdinteractiveauthentication no}

Reason : PermitRootLogin -> mencegah login melalui root
         PasswordAuthentication -> mencegah bruteforce dengan menolak login dengan Password
         KbdInteractive -> Mencegah celah melalui Interaktif Keyboard
