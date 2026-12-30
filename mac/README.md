# The Mac app

A window, and a small Linux without a window that runs the same two containers as `./dev up`. It needs no Docker on the Mac and installs nothing.

- `linux/` makes the small Linux: Alpine with Docker's engine, on a disk that is only read. `start` is what it runs. What the agent makes is on a second disk, in `~/Library/Application Support/Novum/data.img`. An update replaces the first disk and keeps the second.
- `app/` is the window. It starts Linux with macOS's own Virtualization framework, passes on four ports of this Mac only, and turns Linux off when it quits. `NovumPage` in `Info.plist` is the first port. Novum also reaches Ollama on the Mac through it, without any setting in Ollama. When GitHub has a newer version, it says so.
- `build` builds it. To publish a version, push a tag such as `v0.1.0`.
