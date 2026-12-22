# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 1.2 and later | Yes |
| 1.0 and 1.1 | No, do not use |

Version 1.0 (commit `ef6bb88`) has known security flaws: it can run Python files planted in the current folder, and it
trusts text and data sent by the container it reads. Check yours with `./ugentop --version` and use the
[latest release](https://github.com/realzombiegeek/ugentop/releases/latest). Version 1.1 was never published.

## Reporting a vulnerability

Please report it privately, not in a public issue:
[open a private report](https://github.com/realzombiegeek/ugentop/security/advisories/new).
Include the version, what an attacker needs, and steps to reproduce it. This is a hobby project, so replies are best effort.

## Known limits

- Permission to use Docker amounts to root on the host. ugentop needs it when HailoRT is only in a container.
- A hostile container can cost extra CPU time by flooding its own log.
- The `c` key shows full command lines, which can contain passwords.
