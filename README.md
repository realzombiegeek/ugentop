# ugentop

Live terminal monitor for the ASUS UGen300 M2 (Hailo-10H) on Linux, inspired by btop and
[toparr](https://github.com/ajthom90/toparr). One file, Python standard library only, no root.

Shows NPU load, temperature and module RAM as graphs, plus the module's CPU, PCIe link and errors, versions, and which
programs are using the module. Tested on one UGen300 M2 with driver, firmware and HailoRT 5.5.0. Not affiliated with
ASUS or Hailo.

![ugentop during speech-to-text jobs: NPU load, temperature and module RAM graphs, device details, clients and recent jobs](docs/screenshot.png)

    ./ugentop              full screen (72x20 or larger)
    ./ugentop -i 0.5       faster samples (0.2 to 10 seconds)
    ./ugentop --once       one JSON sample; --json prints one per interval
    ./ugentop --help       all options

Keys: `q` quit, `p` pause, `z`/`Z` zoom the graphs, `f` °C/°F, `r` reset stats, `v` read the voltage, `c` show full client commands, `h` help.

**How it reads:** it needs HailoRT with its Python binding (`hailo_platform`). If that is installed on the host it is used
directly (not tested yet). Otherwise ugentop finds a running Docker container that was given the module (`/dev/h1x-*`)
and runs a small read-only helper there with `docker exec`; your user must be allowed to use Docker. The helper exits
with ugentop, and the container is found again after a restart.

**Speech jobs panel:** lists log lines of the form `11.0s of audio in 2.63s` from that container, if it prints any.

Link, error and interrupt figures come from the kernel on this host.

**Not shown:** power, clock speed and throttling. Firmware 5.5.0 does not report them on the Hailo-10H.
The 70/85 °C colour marks are display choices (`--warn`, `--crit`), not limits published by Hailo or ASUS.
If readings stop arriving, the load panel says STALE and the values turn grey.
"Clients" lists processes in the container being read; other containers given the module are only named.

**Module memory:** with firmware 5.5.0, every program that opens the module leaves about 5 MB of its 7 GB in use after
closing (measured 2026-12-22; Hailo's own `hailortcli monitor` does it too). ugentop therefore holds one connection and
reads voltage only on request. Leave one window open rather than starting `--once` from a frequent timer; use `--json`.

## Security

ugentop needs permission to use Docker when HailoRT is only in a container, and Docker access amounts to root on the
host. It opens no ports, writes no files and never needs sudo. Everything a container sends is checked, cleaned of
terminal codes and limited in size and rate. The client list shows only program and script names; `c` shows the full
command lines, which can contain passwords, so look before sharing a screenshot.

`python3 tests/test_security.py` replays the attacks this is meant to stop, using a fake `docker`. No module needed.

Versions before 1.2 are unsupported and have known flaws. See [SECURITY.md](SECURITY.md) for details and for how to
report a problem privately.

## License

[MIT](LICENSE)
